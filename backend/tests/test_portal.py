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
os.environ["RATE_LIMIT_ENABLED"] = "0"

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
        self.client.cookies.clear()
        return {"Authorization": f"Bearer {data['access_token']}"}, data["user"]

    def _login(self, email: str, password: str):
        login_res = self.client.post(
            "/auth/login",
            data={"username": email, "password": password},
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        self.assertEqual(login_res.status_code, 200, login_res.text)
        token = login_res.json()["access_token"]
        self.client.cookies.clear()
        return {"Authorization": f"Bearer {token}"}

    def test_01_health_and_auth_guards(self):
        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertEqual(self.client.get("/health").status_code, 200)
        self.assertEqual(self.client.get("/auth/me").status_code, 401)
        self.assertEqual(self.client.get("/allergies").status_code, 401)
        self.assertEqual(self.client.get("/trainer/clients").status_code, 401)

    def test_01b_engine_info_hides_internal_paths(self):
        import re

        r = self.client.get("/recommendations/engine-info")
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertNotIn("using_path", body)
        self.assertEqual(body.get("catalogue_version"), "USDA-SR-Legacy-2018-04")
        self.assertEqual(body.get("mapped_ingredients_count"), 19)
        self.assertEqual(body.get("meal_templates_count"), 17)
        serialized = str(body).lower()
        # Reject any Windows drive paths, UNC paths, or common Unix absolute directory prefixes
        self.assertIsNone(re.search(r"\b[a-z]:[\\/]|\\\\[a-z0-9_.-]+\\", serialized))
        self.assertIsNone(re.search(r"/(users|home|var|opt|app|etc|tmp)/", serialized))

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
        headers, user = self._register_and_login("Allergy Client", "alg_block@test.local")
        headers_t1 = self._login("trainer1@test.local", "TrainerPass123!")
        # Add peanut allergy
        self.assertEqual(
            self.client.post(
                "/allergies", headers=headers, json={"name": "peanut", "severity": "Severe"}
            ).status_code,
            201,
        )
        # Missing bounds MUST block recommendation generation (400)
        missing_bounds = self.client.post(
            "/recommendations/generate", headers=headers, json={"top_k": 3}
        )
        self.assertEqual(missing_bounds.status_code, 400)
        # Client CANNOT set their own bounds (403)
        self.assertEqual(
            self.client.put(
                "/profile/targets",
                headers=headers,
                json={"kcal": {"min": 1650, "max": 1900}, "protein_g": {"min": 65}},
            ).status_code,
            403,
        )
        # Assign to Trainer 1, who sets synthetic test bounds
        self.assertEqual(
            self.client.post(
                "/trainer/assignments",
                headers=headers_t1,
                json={"client_email": "alg_block@test.local"},
            ).status_code,
            201,
        )
        self.assertEqual(
            self.client.put(
                f"/trainer/clients/{user['id']}/targets",
                headers=headers_t1,
                json={
                    "kcal": {"min": 1650, "max": 1900},
                    "protein_g": {"min": 65},
                    "note": "Synthetic test bounds for allergy blocking test",
                },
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
        orig_meals = plan["result_payload"]["plans"][0]["meals"]
        rep = self.client.post(
            f"/recommendations/{plan['id']}/replace",
            headers=headers_c,
            json={"slot": "lunch", "feedback": "disliked", "plan_index": 0},
        )
        self.assertEqual(rep.status_code, 201, rep.text)
        rep_plan = rep.json()
        self.assertEqual(rep_plan["engine_status"], "CANDIDATE_GENERATED")
        self.assertEqual(rep_plan["result_payload"]["replacement"]["slot"], "lunch")
        self.assertEqual(rep_plan["result_payload"]["replacement"]["removed"], orig_meals["lunch"])
        self.assertEqual(rep_plan["result_payload"]["replacement"]["feedback"], "disliked")
        swapped_meals = rep_plan["result_payload"]["plans"][0]["meals"]
        # Only lunch changed; breakfast and dinner strictly preserved
        self.assertNotEqual(swapped_meals["lunch"], orig_meals["lunch"])
        self.assertEqual(swapped_meals["breakfast"], orig_meals["breakfast"])
        self.assertEqual(swapped_meals["dinner"], orig_meals["dinner"])
        # Original plan remained untouched
        orig_check = self.client.get(f"/recommendations/{plan['id']}", headers=headers_c).json()
        self.assertEqual(orig_check["result_payload"]["plans"][0]["meals"], orig_meals)
        # Audit trail recorded replacement metadata + bounds_version
        rep_audit = self.client.get(f"/recommendations/{rep_plan['id']}/audit", headers=headers_c).json()
        self.assertEqual(len(rep_audit), 1)
        self.assertEqual(rep_audit[0]["action"], "generated_replacement")
        self.assertEqual(rep_audit[0]["details"]["source_plan_id"], plan["id"])
        self.assertEqual(rep_audit[0]["details"]["bounds_version"], 1)
        self.assertIn("daily_bounds", rep_audit[0]["details"])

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

        # 9. Trainer 1 requests revision; client resubmits; then Trainer 1 approves
        rev = self.client.post(
            f"/trainer/plans/{plan['id']}/review",
            headers=headers_t1,
            json={"action": "request_revision", "comment": "Verify portion weight of lunch."},
        )
        self.assertEqual(rev.status_code, 200)
        self.assertEqual(rev.json()["review_status"], "Needs Revision")

        # Approving directly from Needs Revision MUST be rejected (409) until client resubmits
        direct_approve = self.client.post(
            f"/trainer/plans/{plan['id']}/review",
            headers=headers_t1,
            json={"action": "approve", "comment": "Attempt skip resubmit"},
        )
        self.assertEqual(direct_approve.status_code, 409)

        # Client resubmits from Needs Revision -> Pending Review
        resub = self.client.post(f"/recommendations/{plan['id']}/submit", headers=headers_c)
        self.assertEqual(resub.status_code, 200)
        self.assertEqual(resub.json()["review_status"], "Pending Review")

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
        self.assertEqual(actions, ["generated", "submitted", "request_revision", "submitted", "approve"])

        # 11. Adding an allergy later flags the approved plan as stale & revokes approval!
        self.client.post(
            "/allergies", headers=headers_c, json={"name": "milk", "severity": "Moderate"}
        )
        stale_check = self.client.get(f"/recommendations/{plan['id']}", headers=headers_c)
        self.assertTrue(stale_check.json()["is_stale"])
        self.assertEqual(stale_check.json()["review_status"], "Needs Revision")

    def test_07_dynamic_bounds_permissions_versioning_and_stale_invalidation(self):
        headers_ca, client_a = self._register_and_login("Bounds Client A", "bounds_a@test.local")
        headers_cb, client_b = self._register_and_login("Bounds Client B", "bounds_b@test.local")
        headers_t1 = self._login("trainer1@test.local", "TrainerPass123!")
        headers_t2 = self._login("trainer2@test.local", "TrainerPass123!")

        # Both confirm zero allergies for synthetic AI/ML draft testing
        self.assertEqual(self.client.post("/allergies/confirm-none", headers=headers_ca).status_code, 200)
        self.assertEqual(self.client.post("/allergies/confirm-none", headers=headers_cb).status_code, 200)

        # Assign A to Trainer 1, B to Trainer 2
        self.assertEqual(
            self.client.post("/trainer/assignments", headers=headers_t1, json={"client_email": "bounds_a@test.local"}).status_code,
            201,
        )
        self.assertEqual(
            self.client.post("/trainer/assignments", headers=headers_t2, json={"client_email": "bounds_b@test.local"}).status_code,
            201,
        )

        # Missing bounds block recommendation generation
        self.assertEqual(
            self.client.post("/recommendations/generate", headers=headers_ca, json={"top_k": 2}).status_code,
            400,
        )

        # Client cannot update own bounds
        self.assertEqual(
            self.client.put("/profile/targets", headers=headers_ca, json={"kcal": {"min": 1600, "max": 1800}}).status_code,
            403,
        )

        # Trainer 2 cannot update or view Trainer 1's client's bounds
        self.assertEqual(
            self.client.put(f"/trainer/clients/{client_a['id']}/targets", headers=headers_t2, json={"kcal": {"min": 1500, "max": 1700}}).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(f"/trainer/clients/{client_a['id']}/targets/history", headers=headers_t2).status_code,
            403,
        )

        # Set independent synthetic v1 bounds for A and B
        t1_v1 = self.client.put(
            f"/trainer/clients/{client_a['id']}/targets",
            headers=headers_t1,
            json={"kcal": {"min": 1650, "max": 1900}, "protein_g": {"min": 65}, "note": "Synthetic v1"},
        )
        self.assertEqual(t1_v1.status_code, 200, t1_v1.text)
        self.assertEqual(t1_v1.json()["version_entry"]["version"], 1)

        t2_v1 = self.client.put(
            f"/trainer/clients/{client_b['id']}/targets",
            headers=headers_t2,
            json={"kcal": {"min": 1400, "max": 1600}, "note": "Client B v1"},
        )
        self.assertEqual(t2_v1.status_code, 200, t2_v1.text)
        self.assertEqual(t2_v1.json()["version_entry"]["version"], 1)

        # Verify independent bounds per client
        self.assertEqual(self.client.get("/profile", headers=headers_ca).json()["daily_bounds"]["kcal"]["max"], 1900)
        self.assertEqual(self.client.get("/profile", headers=headers_cb).json()["daily_bounds"]["kcal"]["max"], 1600)

        # Generate draft for Client A under v1 bounds & submit
        plan_v1 = self.client.post(
            "/recommendations/generate",
            headers=headers_ca,
            json={"title": "Draft v1", "top_k": 2},
        )
        self.assertEqual(plan_v1.status_code, 201, plan_v1.text)
        p1 = plan_v1.json()
        self.assertEqual(p1["engine_status"], "CANDIDATE_GENERATED")
        self.assertEqual(p1["request_snapshot"]["daily_bounds"]["kcal"]["max"], 1900)
        self.assertEqual(self.client.post(f"/recommendations/{p1['id']}/submit", headers=headers_ca).status_code, 200)

        # Trainer 1 updates Client A to v2 bounds -> MUST preserve v1 & mark v1 draft stale!
        t1_v2 = self.client.put(
            f"/trainer/clients/{client_a['id']}/targets",
            headers=headers_t1,
            json={"kcal": {"min": 1500, "max": 1750}, "protein_g": {"min": 55}, "note": "Synthetic v2 tighter max"},
        )
        self.assertEqual(t1_v2.status_code, 200, t1_v2.text)
        self.assertEqual(t1_v2.json()["version_entry"]["version"], 2)
        self.assertEqual(t1_v2.json()["stale_plans_flagged"], 1)

        # Old draft MUST now be stale and cannot be approved
        old_plan = self.client.get(f"/recommendations/{p1['id']}", headers=headers_ca).json()
        self.assertTrue(old_plan["is_stale"])
        self.assertEqual(
            self.client.post(
                f"/trainer/plans/{p1['id']}/review",
                headers=headers_t1,
                json={"action": "approve", "comment": "Attempt stale approve"},
            ).status_code,
            400,
        )

        # Both client and assigned trainer can inspect immutable v1 + v2 history
        hist_c = self.client.get("/profile/targets/history", headers=headers_ca).json()
        hist_t = self.client.get(f"/trainer/clients/{client_a['id']}/targets/history", headers=headers_t1).json()
        self.assertEqual([h["version"] for h in hist_c], [2, 1])
        self.assertEqual([h["version"] for h in hist_t], [2, 1])
        self.assertEqual(hist_c[1]["daily_bounds"]["kcal"]["max"], 1900)
        self.assertEqual(hist_c[0]["daily_bounds"]["kcal"]["max"], 1750)
        # Client B bounds untouched
        self.assertEqual(self.client.get("/profile", headers=headers_cb).json()["daily_bounds"]["kcal"]["max"], 1600)

        # New draft for Client A uses v2 bounds and records bounds_version=2 in audit
        plan_v2 = self.client.post(
            "/recommendations/generate",
            headers=headers_ca,
            json={"title": "Draft v2", "top_k": 2},
        )
        self.assertEqual(plan_v2.status_code, 201, plan_v2.text)
        p2 = plan_v2.json()
        self.assertEqual(p2["request_snapshot"]["daily_bounds"]["kcal"]["max"], 1750)
        self.assertFalse(p2["is_stale"])
        audit_p2 = self.client.get(f"/recommendations/{p2['id']}/audit", headers=headers_ca).json()
        self.assertEqual(audit_p2[0]["details"]["bounds_version"], 2)
        if p2["result_payload"]["plans"]:
            for opt in p2["result_payload"]["plans"]:
                self.assertLessEqual(opt["daily_totals"]["kcal"], 1750)
                self.assertGreaterEqual(opt["daily_totals"]["kcal"], 1500)

    def test_08_replace_slot_edge_and_failure_cases(self):
        headers_a, user_a = self._register_and_login("Swap A", "swap_a@test.local")
        headers_b, _ = self._register_and_login("Swap B", "swap_b@test.local")
        headers_t1 = self._login("trainer1@test.local", "TrainerPass123!")

        self.assertEqual(self.client.post("/allergies/confirm-none", headers=headers_a).status_code, 200)
        self.assertEqual(
            self.client.put(
                "/profile",
                headers=headers_a,
                json={"diet": "vegetarian", "preferences": ["fruit", "legumes", "toast"]},
            ).status_code,
            200,
        )
        self.assertEqual(
            self.client.post(
                "/trainer/assignments", headers=headers_t1, json={"client_email": "swap_a@test.local"}
            ).status_code,
            201,
        )
        self.assertEqual(
            self.client.put(
                f"/trainer/clients/{user_a['id']}/targets",
                headers=headers_t1,
                json={"kcal": {"min": 1650, "max": 1900}, "protein_g": {"min": 65}},
            ).status_code,
            200,
        )

        gen = self.client.post("/recommendations/generate", headers=headers_a, json={"top_k": 3})
        self.assertEqual(gen.status_code, 201, gen.text)
        plan = gen.json()
        self.assertEqual(plan["engine_status"], "CANDIDATE_GENERATED")
        orig_meals = plan["result_payload"]["plans"][0]["meals"]

        # Breakfast swap changes only breakfast and locks lunch + dinner
        rep_b = self.client.post(
            f"/recommendations/{plan['id']}/replace",
            headers=headers_a,
            json={"slot": "breakfast", "feedback": "disliked", "plan_index": 0},
        )
        self.assertEqual(rep_b.status_code, 201, rep_b.text)
        rep_b_json = rep_b.json()
        self.assertEqual(rep_b_json["engine_status"], "CANDIDATE_GENERATED")
        swapped = rep_b_json["result_payload"]["plans"][0]["meals"]
        self.assertNotEqual(swapped["breakfast"], orig_meals["breakfast"])
        self.assertEqual(swapped["lunch"], orig_meals["lunch"])
        self.assertEqual(swapped["dinner"], orig_meals["dinner"])

        # Cross-client replace forbidden (403)
        self.assertEqual(
            self.client.post(
                f"/recommendations/{plan['id']}/replace",
                headers=headers_b,
                json={"slot": "breakfast", "feedback": "skipped", "plan_index": 0},
            ).status_code,
            403,
        )

        # Invalid plan_index rejected (422) and missing plan rejected (404)
        self.assertEqual(
            self.client.post(
                f"/recommendations/{plan['id']}/replace",
                headers=headers_a,
                json={"slot": "breakfast", "feedback": "disliked", "plan_index": 9},
            ).status_code,
            422,
        )
        self.assertEqual(
            self.client.post(
                "/recommendations/999999/replace",
                headers=headers_a,
                json={"slot": "breakfast", "feedback": "disliked", "plan_index": 0},
            ).status_code,
            404,
        )

        # Tightening bounds makes the old plan stale -> replace on stale plan MUST return 409!
        tight_kcal = plan["result_payload"]["plans"][0]["daily_totals"]["kcal"]
        self.assertEqual(
            self.client.put(
                f"/trainer/clients/{user_a['id']}/targets",
                headers=headers_t1,
                json={"kcal": {"min": tight_kcal, "max": tight_kcal}},
            ).status_code,
            200,
        )
        stale_rep = self.client.post(
            f"/recommendations/{plan['id']}/replace",
            headers=headers_a,
            json={"slot": "breakfast", "feedback": "disliked", "plan_index": 0},
        )
        self.assertEqual(stale_rep.status_code, 409)

        # Generate a fresh draft under the tightened v2 bounds -> replace has NO alternative
        fresh_v2 = self.client.post("/recommendations/generate", headers=headers_a, json={"top_k": 3})
        self.assertEqual(fresh_v2.status_code, 201, fresh_v2.text)
        fresh_v2_json = fresh_v2.json()
        self.assertEqual(fresh_v2_json["engine_status"], "CANDIDATE_GENERATED")
        no_alt = self.client.post(
            f"/recommendations/{fresh_v2_json['id']}/replace",
            headers=headers_a,
            json={"slot": "breakfast", "feedback": "disliked", "plan_index": 0},
        )
        self.assertEqual(no_alt.status_code, 201, no_alt.text)
        no_alt_json = no_alt.json()
        self.assertEqual(no_alt_json["engine_status"], "NO_ELIGIBLE_OPTION")
        self.assertEqual(no_alt_json["result_payload"]["plans"], [])
        self.assertEqual(
            self.client.post(f"/recommendations/{no_alt_json['id']}/submit", headers=headers_a).status_code,
            400,
        )
        audit_no_alt = self.client.get(
            f"/recommendations/{no_alt_json['id']}/audit", headers=headers_a
        ).json()
        self.assertEqual(audit_no_alt[0]["action"], "generated_replacement")
        self.assertEqual(audit_no_alt[0]["details"]["bounds_version"], 2)


if __name__ == "__main__":
    unittest.main()
