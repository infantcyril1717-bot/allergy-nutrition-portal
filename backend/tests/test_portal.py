r"""Comprehensive backend integration tests using an isolated temporary SQLite database.

Never modifies PostgreSQL or existing user records.
Run from backend/ directory:
    .\.venv\Scripts\python.exe -m unittest tests/test_portal.py -v
"""
from datetime import date
import os
import tempfile
import unittest

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# Ensure JWT secret exists for isolated unit tests without printing/leaking real .env secrets
os.environ.setdefault("JWT_SECRET_KEY", "test-only-isolated-jwt-secret-key-for-unit-tests")
os.environ["SKIP_STARTUP_DB_INIT"] = "1"

from app.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models import ClientProfile, User  # noqa: E402
from app.security import hash_password  # noqa: E402


class PortalIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.TemporaryDirectory()
        db_path = os.path.join(cls.tmpdir.name, "test_portal.db")
        cls.engine = create_engine(
            f"sqlite:///{db_path}", connect_args={"check_same_thread": False}
        )
        cls.TestingSessionLocal = sessionmaker(
            bind=cls.engine, autoflush=False, autocommit=False
        )
        Base.metadata.create_all(bind=cls.engine)

        def override_get_db():
            db = cls.TestingSessionLocal()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_get_db

        # Seed two trainers in the isolated test DB
        with cls.TestingSessionLocal() as db:
            for email, name in (
                ("trainer1@test.local", "Trainer One"),
                ("trainer2@test.local", "Trainer Two"),
            ):
                t = User(
                    name=name,
                    email=email,
                    password_hash=hash_password("TrainerPass123!"),
                    role="trainer",
                    is_active=True,
                )
                db.add(t)
                db.flush()
                db.add(ClientProfile(user_id=t.id, diet="omnivore", allergies_declared=True))
            db.commit()

        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls):
        app.dependency_overrides.clear()
        cls.engine.dispose()
        cls.tmpdir.cleanup()

    def _register_and_login(self, name: str, email: str, password: str = "ClientPass123!"):
        r = self.client.post(
            "/auth/register", json={"name": name, "email": email, "password": password}
        )
        self.assertEqual(r.status_code, 201, r.text)
        login_res = self.client.post(
            "/auth/login",
            data={"username": email, "password": password},
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        self.assertEqual(login_res.status_code, 200, login_res.text)
        data = login_res.json()
        return {"Authorization": f"Bearer {data['access_token']}"}, data["user"]

    def _login(self, email: str, password: str):
        login_res = self.client.post(
            "/auth/login",
            data={"username": email, "password": password},
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        self.assertEqual(login_res.status_code, 200, login_res.text)
        return {"Authorization": f"Bearer {login_res.json()['access_token']}"}

    def test_01_health_and_auth_guards(self):
        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertEqual(self.client.get("/health").status_code, 200)
        self.assertEqual(self.client.get("/auth/me").status_code, 401)
        self.assertEqual(self.client.get("/allergies").status_code, 401)
        self.assertEqual(self.client.get("/trainer/clients").status_code, 401)

    def test_02_duplicate_registration_and_rbac(self):
        headers_a, user_a = self._register_and_login("Client Alpha", "alpha@test.local")
        dup = self.client.post(
            "/auth/register",
            json={"name": "Dup", "email": "alpha@test.local", "password": "ClientPass123!"},
        )
        self.assertEqual(dup.status_code, 409)
        self.assertEqual(user_a["role"], "client")
        self.assertEqual(self.client.get("/auth/me", headers=headers_a).status_code, 200)
        # Client cannot hit trainer routes
        self.assertEqual(self.client.get("/trainer/clients", headers=headers_a).status_code, 403)

    def test_03_allergy_crud_validation_and_isolation(self):
        headers_a, _ = self._register_and_login("Allergy A", "alg_a@test.local")
        headers_b, _ = self._register_and_login("Allergy B", "alg_b@test.local")

        # Unknown allergen must be rejected (422)
        bad = self.client.post(
            "/allergies",
            headers=headers_a,
            json={"name": "kryptonite_spice", "severity": "Severe"},
        )
        self.assertEqual(bad.status_code, 422)

        # Alias mapping works (groundnut -> peanut)
        created = self.client.post(
            "/allergies",
            headers=headers_a,
            json={"name": "groundnut", "severity": "Severe", "reaction": "Hives"},
        )
        self.assertEqual(created.status_code, 201, created.text)
        alg_id = created.json()["id"]
        self.assertEqual(created.json()["allergen_key"], "peanut")

        # Client B cannot modify or delete Client A's allergy
        self.assertEqual(
            self.client.put(f"/allergies/{alg_id}", headers=headers_b, json={"severity": "Mild"}).status_code,
            403,
        )
        self.assertEqual(
            self.client.delete(f"/allergies/{alg_id}", headers=headers_b).status_code,
            403,
        )
        self.assertEqual(len(self.client.get("/allergies", headers=headers_b).json()), 0)

        # Update & delete by owner succeed
        upd = self.client.put(
            f"/allergies/{alg_id}", headers=headers_a, json={"severity": "Moderate"}
        )
        self.assertEqual(upd.status_code, 200)
        self.assertEqual(upd.json()["severity"], "Moderate")

    def test_04_food_tracking_and_usda_nutrition_calculations(self):
        headers, _ = self._register_and_login("Tracker User", "track@test.local")
        today = date.today().isoformat()

        # Search offline USDA dataset (7,793 foods)
        sr = self.client.get("/foods/search?q=banana", headers=headers)
        self.assertEqual(sr.status_code, 200)
        self.assertEqual(sr.json()["total_dataset_foods"], 7793)

        # Log 150 g Banana (FDC:173944 -> 89 kcal/100g => 133.5 kcal)
        log1 = self.client.post(
            "/food-logs",
            headers=headers,
            json={
                "food_name": "Bananas, raw",
                "usda_fdc_id": "173944",
                "quantity": 150,
                "unit": "g",
                "meal_type": "breakfast",
                "log_date": today,
            },
        )
        self.assertEqual(log1.status_code, 201, log1.text)
        self.assertAlmostEqual(log1.json()["kcal"], 133.5, places=1)
        self.assertTrue(log1.json()["nutrition_verified"])

        # Unidentified custom food must NOT invent nutrition values
        log2 = self.client.post(
            "/food-logs",
            headers=headers,
            json={
                "food_name": "Mystery street snack",
                "quantity": 1,
                "unit": "serving",
                "meal_type": "snacks",
                "log_date": today,
            },
        )
        self.assertEqual(log2.status_code, 201, log2.text)
        self.assertFalse(log2.json()["nutrition_verified"])
        self.assertIsNone(log2.json()["kcal"])

        summary = self.client.get(f"/nutrition/summary?date={today}", headers=headers)
        self.assertEqual(summary.status_code, 200)
        totals = summary.json()["totals"]
        self.assertAlmostEqual(totals["kcal"], 133.5, places=1)
        self.assertEqual(totals["verified_entries_count"], 1)
        self.assertEqual(totals["unverified_entries_count"], 1)

        # Edit quantity to 200 g => 178.0 kcal
        upd = self.client.put(
            f"/food-logs/{log1.json()['id']}",
            headers=headers,
            json={"quantity": 200},
        )
        self.assertEqual(upd.status_code, 200)
        self.assertAlmostEqual(upd.json()["kcal"], 178.0, places=1)

        # Delete entry
        self.assertEqual(
            self.client.delete(f"/food-logs/{log2.json()['id']}", headers=headers).status_code,
            204,
        )

    def test_05_aiml_allergy_blocking_safety(self):
        headers, _ = self._register_and_login("Allergy Client", "alg_block@test.local")
        # Add peanut allergy + targets
        self.assertEqual(
            self.client.post(
                "/allergies", headers=headers, json={"name": "peanut", "severity": "Severe"}
            ).status_code,
            201,
        )
        self.assertEqual(
            self.client.put(
                "/profile/targets",
                headers=headers,
                json={"kcal": {"min": 1650, "max": 1900}, "protein_g": {"min": 65}},
            ).status_code,
            200,
        )
        gen = self.client.post("/recommendations/generate", headers=headers, json={"top_k": 3})
        self.assertEqual(gen.status_code, 201, gen.text)
        plan = gen.json()
        # CRITICAL SAFETY ASSERTION: declared allergy MUST block all drafts in USDA catalogue
        self.assertEqual(plan["engine_status"], "NO_ELIGIBLE_OPTION")
        self.assertEqual(plan["result_payload"]["plans"], [])
        self.assertIn("peanut", plan["normalized_allergies"])
        # Submitting blocked plan for approval must fail
        sub = self.client.post(f"/recommendations/{plan['id']}/submit", headers=headers)
        self.assertEqual(sub.status_code, 400)

    def test_06_full_end_to_end_workflow_and_trainer_isolation(self):
        headers_c, client_user = self._register_and_login("E2E Client", "e2e@test.local")
        headers_t1 = self._login("trainer1@test.local", "TrainerPass123!")
        headers_t2 = self._login("trainer2@test.local", "TrainerPass123!")

        # 1. Confirm zero allergies explicitly (baseline contract flow)
        self.assertEqual(
            self.client.post("/allergies/confirm-none", headers=headers_c).status_code, 200
        )
        # 2. Update preferences matching baseline fixture
        self.assertEqual(
            self.client.put(
                "/profile",
                headers=headers_c,
                json={"diet": "vegetarian", "preferences": ["fruit", "legumes", "toast"]},
            ).status_code,
            200,
        )
        # 3. Assign client to Trainer 1
        assign = self.client.post(
            "/trainer/assignments",
            headers=headers_t1,
            json={"client_email": "e2e@test.local", "notes": "Initial assignment"},
        )
        self.assertEqual(assign.status_code, 201, assign.text)

        # Trainer 2 CANNOT access Trainer 1's assigned client
        self.assertEqual(
            self.client.get(f"/trainer/clients/{client_user['id']}", headers=headers_t2).status_code,
            403,
        )

        # 4. Trainer 1 sets professional nutrition bounds
        bounds_res = self.client.put(
            f"/trainer/clients/{client_user['id']}/targets",
            headers=headers_t1,
            json={"kcal": {"min": 1650, "max": 1900}, "protein_g": {"min": 65}},
        )
        self.assertEqual(bounds_res.status_code, 200, bounds_res.text)
        self.assertEqual(bounds_res.json()["profile"]["targets_source"], "trainer_professional")

        # 5. Client logs daily food
        today = date.today().isoformat()
        log_res = self.client.post(
            "/food-logs",
            headers=headers_c,
            json={
                "food_name": "Cooked lentils",
                "usda_fdc_id": "172421",
                "quantity": 200,
                "unit": "g",
                "meal_type": "lunch",
                "log_date": today,
            },
        )
        self.assertEqual(log_res.status_code, 201)

        # 6. Client generates real AI/ML recommendation
        gen = self.client.post(
            "/recommendations/generate",
            headers=headers_c,
            json={"title": "E2E Verified Plan", "top_k": 3},
        )
        self.assertEqual(gen.status_code, 201, gen.text)
        plan = gen.json()
        self.assertEqual(plan["engine_status"], "CANDIDATE_GENERATED")
        self.assertGreater(len(plan["result_payload"]["plans"]), 0)
        self.assertTrue(plan["result_payload"]["review_required"])

        # 7. Client replaces one slot via real AI/ML engine
        rep = self.client.post(
            f"/recommendations/{plan['id']}/replace",
            headers=headers_c,
            json={"slot": "lunch", "feedback": "disliked", "plan_index": 0},
        )
        self.assertEqual(rep.status_code, 201, rep.text)

        # 8. Client submits original plan for trainer review
        sub = self.client.post(f"/recommendations/{plan['id']}/submit", headers=headers_c)
        self.assertEqual(sub.status_code, 200)
        self.assertEqual(sub.json()["review_status"], "Pending Review")

        # Client CANNOT approve their own plan
        self.assertEqual(
            self.client.post(
                f"/trainer/plans/{plan['id']}/review",
                headers=headers_c,
                json={"action": "approve", "comment": "Self approval attempt"},
            ).status_code,
            403,
        )

        # Trainer 2 CANNOT review Trainer 1's client plan
        self.assertEqual(
            self.client.post(
                f"/trainer/plans/{plan['id']}/review",
                headers=headers_t2,
                json={"action": "approve", "comment": "Unauthorized trainer"},
            ).status_code,
            403,
        )

        # 9. Trainer 1 requests revision, then approves
        rev = self.client.post(
            f"/trainer/plans/{plan['id']}/review",
            headers=headers_t1,
            json={"action": "request_revision", "comment": "Verify portion weight of lunch."},
        )
        self.assertEqual(rev.status_code, 200)
        self.assertEqual(rev.json()["review_status"], "Needs Revision")

        app_res = self.client.post(
            f"/trainer/plans/{plan['id']}/review",
            headers=headers_t1,
            json={"action": "approve", "comment": "Approved after portion check."},
        )
        self.assertEqual(app_res.status_code, 200)
        self.assertEqual(app_res.json()["review_status"], "Approved")

        # 10. Audit trail recorded all transitions
        audit = self.client.get(f"/recommendations/{plan['id']}/audit", headers=headers_c)
        self.assertEqual(audit.status_code, 200)
        actions = [entry["action"] for entry in audit.json()]
        self.assertEqual(actions, ["generated", "submitted", "request_revision", "approve"])

        # 11. Adding an allergy later flags the approved plan as stale!
        self.client.post(
            "/allergies", headers=headers_c, json={"name": "milk", "severity": "Moderate"}
        )
        stale_check = self.client.get(f"/recommendations/{plan['id']}", headers=headers_c)
        self.assertTrue(stale_check.json()["is_stale"])


if __name__ == "__main__":
    unittest.main()
