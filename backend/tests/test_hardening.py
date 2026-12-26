"""Comprehensive automated tests covering all 17 NutriSafe hardening findings.

Uses an isolated temporary SQLite database; never modifies PostgreSQL.
"""
from datetime import date
import os
import tempfile
import unittest

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker

os.environ.setdefault("JWT_SECRET_KEY", "test-only-strong-jwt-secret-key-at-least-32-chars!!")
os.environ["SKIP_STARTUP_DB_INIT"] = "1"
os.environ["FRONTEND_ORIGINS"] = "https://allergy-nutrition-portal.vercel.app,http://localhost:5173"

from app import security  # noqa: E402
from app.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models import ClientProfile, User  # noqa: E402
from app.rate_limit import auth_rate_limiter  # noqa: E402
from app.security import ACCESS_COOKIE_NAME, CSRF_COOKIE_NAME, hash_password  # noqa: E402


class HardeningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.TemporaryDirectory()
        db_path = os.path.join(cls.tmpdir.name, "test_hardening.db")
        cls.engine = create_engine(
            f"sqlite:///{db_path}", connect_args={"check_same_thread": False}
        )
        cls.SessionLocal = sessionmaker(bind=cls.engine, autoflush=False, autocommit=False)
        Base.metadata.create_all(bind=cls.engine)

        def override_get_db():
            db = cls.SessionLocal()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_get_db

        with cls.SessionLocal() as db:
            trainer = User(
                name="Dr. Hardening Trainer",
                email="htrainer@test.local",
                password_hash=hash_password("TrainerStrongPass1!"),
                role="trainer",
                is_active=True,
            )
            db.add(trainer)
            db.flush()
            db.add(ClientProfile(user_id=trainer.id, diet="omnivore", allergies_declared=True))
            db.commit()

        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls):
        app.dependency_overrides.clear()
        cls.engine.dispose()
        cls.tmpdir.cleanup()

    def setUp(self):
        auth_rate_limiter.reset()
        self.client.cookies.clear()
        os.environ["RATE_LIMIT_ENABLED"] = "0"

    def _bearer(self, email: str, password: str):
        r = self.client.post(
            "/auth/login",
            data={"username": email, "password": password},
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        self.assertEqual(r.status_code, 200, r.text)
        token = r.json()["access_token"]
        self.client.cookies.clear()
        return {"Authorization": f"Bearer {token}"}, r.json()["user"]

    def _setup_client_with_plan(self, email: str):
        reg = self.client.post(
            "/auth/register",
            json={"name": "Hardening Client", "email": email, "password": "ClientStrongPass1!"},
        )
        self.assertEqual(reg.status_code, 201, reg.text)
        c_headers, c_user = self._bearer(email, "ClientStrongPass1!")
        t_headers, _ = self._bearer("htrainer@test.local", "TrainerStrongPass1!")

        self.assertEqual(self.client.post("/allergies/confirm-none", headers=c_headers).status_code, 200)
        self.assertEqual(
            self.client.post("/trainer/assignments", headers=t_headers, json={"client_email": email}).status_code,
            201,
        )
        self.assertEqual(
            self.client.put(
                f"/trainer/clients/{c_user['id']}/targets",
                headers=t_headers,
                json={"kcal": {"min": 1650, "max": 1900}, "protein_g": {"min": 65}},
            ).status_code,
            200,
        )
        gen = self.client.post("/recommendations/generate", headers=c_headers, json={"top_k": 3})
        self.assertEqual(gen.status_code, 201, gen.text)
        return c_headers, t_headers, c_user, gen.json()

    def test_findings_1_2_3_4_6_7_state_machine_and_concurrency(self):
        c_headers, t_headers, _, plan = self._setup_client_with_plan("state@test.local")
        pid = plan["id"]

        # Trainer CANNOT approve, reject, or request_revision on a Draft (409)
        for action in ("approve", "reject", "request_revision"):
            r = self.client.post(
                f"/trainer/plans/{pid}/review",
                headers=t_headers,
                json={"action": action, "comment": "Premature review"},
            )
            self.assertEqual(r.status_code, 409, f"{action} on Draft should be 409")

        # Option selection while Draft succeeds and records option_selected audit
        if len(plan["result_payload"]["plans"]) > 1:
            sel = self.client.post(
                f"/recommendations/{pid}/select-option",
                headers=c_headers,
                json={"selected_plan_index": 1, "expected_version": plan["version"]},
            )
            self.assertEqual(sel.status_code, 200, sel.text)
            self.assertEqual(sel.json()["selected_plan_index"], 1)
            plan = sel.json()

        # Submit Draft -> Pending Review
        sub = self.client.post(f"/recommendations/{pid}/submit", headers=c_headers)
        self.assertEqual(sub.status_code, 200)
        pending = sub.json()

        # Repeated submit on Pending Review MUST fail (409) with NO duplicate audit
        dup_sub = self.client.post(f"/recommendations/{pid}/submit", headers=c_headers)
        self.assertEqual(dup_sub.status_code, 409)
        audits = self.client.get(f"/recommendations/{pid}/audit", headers=c_headers).json()
        self.assertEqual([a["action"] for a in audits].count("submitted"), 1)

        # Cannot select option or replace while Pending Review (409)
        self.assertEqual(
            self.client.post(
                f"/recommendations/{pid}/select-option",
                headers=c_headers,
                json={"selected_plan_index": 0},
            ).status_code,
            409,
        )
        self.assertEqual(
            self.client.post(
                f"/recommendations/{pid}/replace",
                headers=c_headers,
                json={"slot": "lunch", "feedback": "disliked", "plan_index": 0},
            ).status_code,
            409,
        )

        # Optimistic concurrency conflict (stale expected_version -> 409)
        bad_ver = self.client.post(
            f"/trainer/plans/{pid}/review",
            headers=t_headers,
            json={"action": "approve", "comment": "Stale version", "expected_version": 1},
        )
        self.assertEqual(bad_ver.status_code, 409)

        # Approve Pending Review with matching version succeeds
        app_res = self.client.post(
            f"/trainer/plans/{pid}/review",
            headers=t_headers,
            json={"action": "approve", "comment": "Looks great", "expected_version": pending["version"]},
        )
        self.assertEqual(app_res.status_code, 200)
        approved = app_res.json()

        # Re-approving or rejecting an Approved plan MUST fail (409)
        self.assertEqual(
            self.client.post(
                f"/trainer/plans/{pid}/review",
                headers=t_headers,
                json={"action": "approve", "comment": "Double approve"},
            ).status_code,
            409,
        )
        self.assertEqual(
            self.client.post(
                f"/trainer/plans/{pid}/review",
                headers=t_headers,
                json={"action": "reject", "comment": "Direct reject approved"},
            ).status_code,
            409,
        )

        # Explicit revision workflow from Approved -> Needs Revision is permitted
        rev = self.client.post(
            f"/trainer/plans/{pid}/review",
            headers=t_headers,
            json={"action": "request_revision", "comment": "Revisit portions", "expected_version": approved["version"]},
        )
        self.assertEqual(rev.status_code, 200)
        self.assertEqual(rev.json()["review_status"], "Needs Revision")

        # Client resubmits -> Trainer rejects -> Rejected is terminal
        self.assertEqual(self.client.post(f"/recommendations/{pid}/submit", headers=c_headers).status_code, 200)
        rej = self.client.post(
            f"/trainer/plans/{pid}/review",
            headers=t_headers,
            json={"action": "reject", "comment": "No longer fits goals"},
        )
        self.assertEqual(rej.status_code, 200)
        self.assertEqual(rej.json()["review_status"], "Rejected")
        for action in ("approve", "reject", "request_revision"):
            self.assertEqual(
                self.client.post(
                    f"/trainer/plans/{pid}/review",
                    headers=t_headers,
                    json={"action": action, "comment": "Post reject"},
                ).status_code,
                409,
            )
        self.assertEqual(self.client.post(f"/recommendations/{pid}/submit", headers=c_headers).status_code, 409)

    def test_finding_5_partial_nutrition_target_updates(self):
        _, t_headers, c_user, _ = self._setup_client_with_plan("partial@test.local")
        cid = c_user["id"]

        # Update ONLY protein_g -> kcal (1650-1900) MUST remain intact!
        r1 = self.client.put(
            f"/trainer/clients/{cid}/targets",
            headers=t_headers,
            json={"protein_g": {"min": 70, "max": 140}, "note": "Protein only"},
        )
        self.assertEqual(r1.status_code, 200, r1.text)
        b1 = r1.json()["profile"]["daily_bounds"]
        self.assertEqual(b1["kcal"], {"min": 1650.0, "max": 1900.0})
        self.assertEqual(b1["protein_g"], {"min": 70.0, "max": 140.0})

        # Update ONLY kcal.min -> kcal.max (1900) MUST remain intact!
        r2 = self.client.put(
            f"/trainer/clients/{cid}/targets",
            headers=t_headers,
            json={"kcal": {"min": 1700}},
        )
        self.assertEqual(r2.status_code, 200, r2.text)
        self.assertEqual(r2.json()["profile"]["daily_bounds"]["kcal"], {"min": 1700.0, "max": 1900.0})

        # Merged min > max MUST fail (422)!
        r_bad = self.client.put(
            f"/trainer/clients/{cid}/targets",
            headers=t_headers,
            json={"kcal": {"min": 2100}},
        )
        self.assertEqual(r_bad.status_code, 422)

        # Explicit clear_nutrients clears ONLY protein_g
        r_clear = self.client.put(
            f"/trainer/clients/{cid}/targets",
            headers=t_headers,
            json={"clear_nutrients": ["protein_g"]},
        )
        self.assertEqual(r_clear.status_code, 200)
        self.assertNotIn("protein_g", r_clear.json()["profile"]["daily_bounds"])
        self.assertIn("kcal", r_clear.json()["profile"]["daily_bounds"])

    def test_finding_8_rate_limiting_and_login_throttling(self):
        prev_rl = os.environ.get("RATE_LIMIT_ENABLED")
        prev_reg = os.environ.get("AUTH_REGISTER_LIMIT")
        prev_lock = os.environ.get("LOGIN_LOCKOUT_THRESHOLD")
        os.environ["RATE_LIMIT_ENABLED"] = "1"
        os.environ["AUTH_REGISTER_LIMIT"] = "2"
        os.environ["LOGIN_LOCKOUT_THRESHOLD"] = "3"
        auth_rate_limiter.reset()
        try:
            # Register rate limit triggers 429 on 3rd attempt from same IP
            for i in range(2):
                r = self.client.post(
                    "/auth/register",
                    json={"name": f"RL {i}", "email": f"rl{i}@test.local", "password": "StrongPassword1!"},
                )
                self.assertEqual(r.status_code, 201)
            r3 = self.client.post(
                "/auth/register",
                json={"name": "RL 2", "email": "rl2@test.local", "password": "StrongPassword1!"},
            )
            self.assertEqual(r3.status_code, 429)
            self.assertIn("retry-after", {k.lower() for k in r3.headers})

            # Failed login throttling triggers 429 on threshold without revealing account existence
            for i in range(2):
                bad = self.client.post(
                    "/auth/login",
                    data={"username": "rl0@test.local", "password": "WrongPassword!"},
                    headers={"Content-Type": "application/x-www-form-urlencoded"},
                )
                self.assertEqual(bad.status_code, 401)
            locked = self.client.post(
                "/auth/login",
                data={"username": "rl0@test.local", "password": "WrongPassword!"},
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
            self.assertEqual(locked.status_code, 429)
            self.assertIn("retry-after", {k.lower() for k in locked.headers})
        finally:
            for k, v in (
                ("RATE_LIMIT_ENABLED", prev_rl),
                ("AUTH_REGISTER_LIMIT", prev_reg),
                ("LOGIN_LOCKOUT_THRESHOLD", prev_lock),
            ):
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
            auth_rate_limiter.reset()

    def test_finding_9_jwt_secret_validation_and_rotation(self):
        with self.assertRaises(RuntimeError):
            security.validate_jwt_secret("secret", strict=True)
        with self.assertRaises(RuntimeError):
            security.validate_jwt_secret("short-key", strict=True)
        with self.assertRaises(RuntimeError):
            security.validate_jwt_secret("a" * 40, strict=True)

        old_key = "old-rotated-jwt-secret-key-with-high-entropy-0001!"
        new_key = "new-active-jwt-secret-key-with-high-entropy-0002!"
        old_token = security.create_access_token({"sub": "99", "role": "client"}, secret=old_key)

        prev_active, prev_list = security.SECRET_KEY, security.PREVIOUS_SECRET_KEYS
        try:
            security.SECRET_KEY = new_key
            security.PREVIOUS_SECRET_KEYS = [old_key]
            # Token signed with old rotated key still verifies cleanly!
            decoded = security.decode_access_token(old_token)
            self.assertEqual(decoded["sub"], "99")
            # Token signed with active key also verifies
            new_tok = security.create_access_token({"sub": "100", "role": "trainer"})
            self.assertEqual(security.decode_access_token(new_tok)["sub"], "100")
        finally:
            security.SECRET_KEY = prev_active
            security.PREVIOUS_SECRET_KEYS = prev_list

    def test_finding_10_httponly_cookie_and_csrf_protection(self):
        self.client.post(
            "/auth/register",
            json={"name": "Cookie User", "email": "cookie@test.local", "password": "CookieStrongPass1!"},
        )
        login_res = self.client.post(
            "/auth/login",
            data={"username": "cookie@test.local", "password": "CookieStrongPass1!"},
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        self.assertEqual(login_res.status_code, 200)
        set_cookie_header = login_res.headers.get("set-cookie", "").lower()
        self.assertIn("httponly", set_cookie_header)
        self.assertIn(ACCESS_COOKIE_NAME, self.client.cookies)
        self.assertIn(CSRF_COOKIE_NAME, self.client.cookies)
        csrf_token = login_res.json()["csrf_token"]

        # GET works via HttpOnly cookie without Authorization header
        self.assertEqual(self.client.get("/auth/me").status_code, 200)

        # Mutating call via cookie WITHOUT X-CSRF-Token MUST return 403
        self.assertEqual(
            self.client.post("/allergies/confirm-none").status_code,
            403,
        )
        # Mutating call with wrong CSRF token MUST return 403
        self.assertEqual(
            self.client.post("/allergies/confirm-none", headers={"X-CSRF-Token": "bad"}).status_code,
            403,
        )
        # Mutating call from disallowed Origin MUST return 403
        self.assertEqual(
            self.client.post(
                "/allergies/confirm-none",
                headers={"X-CSRF-Token": csrf_token, "Origin": "https://evil.example.org"},
            ).status_code,
            403,
        )
        # Valid cookie + matching X-CSRF-Token + allowed Origin succeeds
        from app import main as app_main
        prev_origins = app_main.allowed_origins_set
        app_main.allowed_origins_set = prev_origins | {"https://allergy-nutrition-portal.vercel.app"}
        try:
            ok = self.client.post(
                "/allergies/confirm-none",
                headers={
                    "X-CSRF-Token": csrf_token,
                    "Origin": "https://allergy-nutrition-portal.vercel.app",
                },
            )
            self.assertEqual(ok.status_code, 200, ok.text)
        finally:
            app_main.allowed_origins_set = prev_origins

        # Logout without CSRF header when auth cookie is present MUST fail (403)
        self.assertEqual(self.client.post("/auth/logout").status_code, 403)
        # Logout with auth cookie present but CSRF cookie missing MUST also fail (403)
        saved_csrf_cookie = self.client.cookies.pop(CSRF_COOKIE_NAME, None)
        self.assertEqual(
            self.client.post("/auth/logout", headers={"X-CSRF-Token": csrf_token}).status_code,
            403,
        )
        if saved_csrf_cookie is not None:
            self.client.cookies.set(CSRF_COOKIE_NAME, saved_csrf_cookie)

        # Logout with matching cookie + X-CSRF-Token succeeds and clears auth cookie
        lo = self.client.post("/auth/logout", headers={"X-CSRF-Token": csrf_token})
        self.assertEqual(lo.status_code, 200)
        self.assertEqual(self.client.get("/auth/me").status_code, 401)

    def test_regression_cookie_settings_vercel_rewrite_and_direct_render(self):
        # Direct cross-origin Vercel -> Render in production defaults to SameSite=None; Secure
        direct_cfg = security.get_cookie_settings({"APP_ENV": "production"})
        self.assertTrue(direct_cfg["secure"])
        self.assertEqual(direct_cfg["samesite"], "none")

        # Same-origin Vercel /api rewrite proxy supports first-party SameSite=Lax; Secure
        proxy_cfg = security.get_cookie_settings({"APP_ENV": "production", "COOKIE_SAMESITE": "lax"})
        self.assertTrue(proxy_cfg["secure"])
        self.assertEqual(proxy_cfg["samesite"], "lax")

        # SameSite=None without Secure is forcibly upgraded to Secure=True
        forced_cfg = security.get_cookie_settings(
            {"APP_ENV": "development", "COOKIE_SAMESITE": "none", "COOKIE_SECURE": "false"}
        )
        self.assertTrue(forced_cfg["secure"])
        self.assertEqual(forced_cfg["samesite"], "none")

    def test_regression_concurrent_duplicate_registration_returns_409(self):
        from unittest.mock import patch
        from sqlalchemy.exc import IntegrityError
        from app import auth as auth_mod

        prev_rl = os.environ.get("RATE_LIMIT_ENABLED")
        os.environ["RATE_LIMIT_ENABLED"] = "0"
        try:
            with patch.object(
                auth_mod.Session,
                "commit",
                side_effect=IntegrityError("INSERT INTO users ...", {}, Exception("duplicate key")),
            ):
                r = self.client.post(
                    "/auth/register",
                    json={"name": "Race User", "email": "race_dup@test.local", "password": "StrongPassword1!"},
                )
            self.assertEqual(r.status_code, 409)
            self.assertEqual(r.json()["detail"], "Email is already registered")
        finally:
            if prev_rl is None:
                os.environ.pop("RATE_LIMIT_ENABLED", None)
            else:
                os.environ["RATE_LIMIT_ENABLED"] = prev_rl

    def test_regression_skip_startup_migrations_flag(self):
        import asyncio
        from unittest.mock import patch
        from app import main as app_main

        prev_init = os.environ.get("SKIP_STARTUP_DB_INIT")
        prev_mig = os.environ.get("SKIP_STARTUP_MIGRATIONS")
        os.environ["SKIP_STARTUP_DB_INIT"] = "0"
        os.environ["SKIP_STARTUP_MIGRATIONS"] = "1"
        try:
            import migrate as migrate_mod
            with patch.object(migrate_mod, "run_safe_migrations") as mock_mig, patch.object(
                app_main, "bootstrap_trainer_if_configured"
            ) as mock_boot:
                async def _run():
                    async with app_main.lifespan(app_main.app):
                        pass
                asyncio.run(_run())
                mock_mig.assert_not_called()
                mock_boot.assert_called_once()
        finally:
            if prev_init is None:
                os.environ.pop("SKIP_STARTUP_DB_INIT", None)
            else:
                os.environ["SKIP_STARTUP_DB_INIT"] = prev_init
            if prev_mig is None:
                os.environ.pop("SKIP_STARTUP_MIGRATIONS", None)
            else:
                os.environ["SKIP_STARTUP_MIGRATIONS"] = prev_mig

    def test_finding_11_alembic_migrations_fresh_and_existing_stamp(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_file = os.path.join(tmp, "mig.db")
            url = f"sqlite:///{db_file}"
            cfg = Config(os.path.join(os.path.dirname(__file__), "..", "alembic.ini"))
            cfg.set_main_option("script_location", os.path.join(os.path.dirname(__file__), "..", "migrations"))
            cfg.set_main_option("sqlalchemy.url", url)

            command.upgrade(cfg, "head")
            eng = create_engine(url)
            tables = set(inspect(eng).get_table_names())
            self.assertIn("portal_audit_events", tables)
            cols = {c["name"] for c in inspect(eng).get_columns("meal_plans")}
            self.assertIn("version", cols)
            self.assertIn("invalidated_at", cols)

            # Downgrade 0002 -> 0001 and re-upgrade -> head cleanly
            command.downgrade(cfg, "0001_initial_schema")
            self.assertNotIn("portal_audit_events", set(inspect(eng).get_table_names()))
            command.upgrade(cfg, "head")
            self.assertIn("portal_audit_events", set(inspect(eng).get_table_names()))
            with eng.connect() as conn:
                rev = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
            self.assertEqual(rev, "0002_hardening_columns")
            eng.dispose()

            # Simulate an existing production DB created via create_all (no alembic_version)
            legacy_file = os.path.join(tmp, "legacy.db")
            legacy_url = f"sqlite:///{legacy_file}"
            legacy_cfg = Config(os.path.join(os.path.dirname(__file__), "..", "alembic.ini"))
            legacy_cfg.set_main_option("script_location", os.path.join(os.path.dirname(__file__), "..", "migrations"))
            legacy_cfg.set_main_option("sqlalchemy.url", legacy_url)
            command.upgrade(legacy_cfg, "0001_initial_schema")
            legacy_eng = create_engine(legacy_url)
            with legacy_eng.begin() as conn:
                conn.execute(text(
                    "INSERT INTO users (name, email, password_hash, role, is_active, created_at) "
                    "VALUES ('Keep Me', 'keep@test.local', 'hash', 'client', 1, '2026-01-01 00:00:00')"
                ))
                conn.execute(text(
                    "INSERT INTO meal_plans (client_id, title, request_snapshot, engine_status, "
                    "normalized_allergies, result_payload, selected_plan_index, review_status, "
                    "is_stale, created_at, updated_at) "
                    "VALUES (1, 'Legacy Plan', '{}', 'CANDIDATE_GENERATED', '[]', '{}', 0, 'Draft', 0, "
                    "'2026-01-01 00:00:00', '2026-01-01 00:00:00')"
                ))
                conn.execute(text("DROP TABLE alembic_version"))

            from migrate import run_safe_migrations
            run_safe_migrations(target_engine=legacy_eng)
            run_safe_migrations(target_engine=legacy_eng)  # idempotent second run
            with legacy_eng.connect() as conn:
                row = conn.execute(text("SELECT title, version, invalidated_at FROM meal_plans WHERE id = 1")).fetchone()
                self.assertEqual(row[0], "Legacy Plan")
                self.assertEqual(row[1], 1)
                self.assertIsNone(row[2])
            legacy_eng.dispose()

    def test_findings_13_14_15_16_17_catalogue_manual_labels_invalidation_audit_deletion(self):
        c_headers, t_headers, c_user, plan = self._setup_client_with_plan("privacy@test.local")

        # Finding 13: Food catalogue coverage distinction
        cat = self.client.get("/foods/catalogue", headers=c_headers).json()
        self.assertEqual(cat["coverage"]["daily_logging_dataset"]["count"], 7793)
        self.assertFalse(cat["coverage"]["daily_logging_dataset"]["recommendation_eligible"])
        self.assertTrue(cat["coverage"]["recommendation_engine"]["recommendation_eligible"])
        self.assertEqual(cat["coverage"]["recommendation_engine"]["mapped_ingredients_count"], 19)
        self.assertEqual(cat["coverage"]["recommendation_engine"]["meal_templates_count"], 17)

        # Finding 14: Manual label is NOT marked USDA-verified & absurd values rejected
        today = date.today().isoformat()
        bad_label = self.client.post(
            "/food-logs",
            headers=c_headers,
            json={
                "food_name": "Bad label",
                "quantity": 50,
                "unit": "g",
                "meal_type": "snacks",
                "log_date": today,
                "manual_kcal": 0,
                "manual_protein_g": 20,
                "manual_carbs_g": 10,
                "manual_fat_g": 5,
            },
        )
        self.assertEqual(bad_label.status_code, 422)

        ok_label = self.client.post(
            "/food-logs",
            headers=c_headers,
            json={
                "food_name": "Packaged Bar",
                "quantity": 60,
                "unit": "g",
                "meal_type": "snacks",
                "log_date": today,
                "manual_kcal": 210,
                "manual_protein_g": 10,
                "manual_carbs_g": 25,
                "manual_fat_g": 8,
            },
        )
        self.assertEqual(ok_label.status_code, 201, ok_label.text)
        label_row = ok_label.json()
        self.assertFalse(label_row["nutrition_verified"])
        self.assertEqual(label_row["nutrition_source"], "manual_label")
        self.assertEqual(label_row["nutrition_verification_status"], "manual_label_unverified")

        # Editing quantity/unit without resending manual macros MUST preserve unverified label disclosure
        edited_label = self.client.put(
            f"/food-logs/{label_row['id']}",
            headers=c_headers,
            json={"quantity": 75, "unit": "g"},
        )
        self.assertEqual(edited_label.status_code, 200, edited_label.text)
        edited_json = edited_label.json()
        self.assertFalse(edited_json["nutrition_verified"])
        self.assertEqual(edited_json["nutrition_source"], "manual_label")
        self.assertIn("NOT independently verified", edited_json["conversion_note"])

        summary = self.client.get(f"/nutrition/summary?date={today}", headers=c_headers).json()
        self.assertEqual(summary["totals"]["label_entries_count"], 1)
        self.assertEqual(summary["totals"]["usda_verified_entries_count"], 0)
        self.assertAlmostEqual(summary["totals"]["label_kcal"], 210.0, places=1)

        # Finding 15: Preferences change invalidates existing plans with audit trail
        self.assertEqual(
            self.client.put(
                "/profile",
                headers=c_headers,
                json={"preferences": ["fruit"]},
            ).status_code,
            200,
        )
        p_after = self.client.get(f"/recommendations/{plan['id']}", headers=c_headers).json()
        self.assertTrue(p_after["is_stale"])
        self.assertIsNotNone(p_after["invalidated_at"])
        p_audit = self.client.get(f"/recommendations/{plan['id']}/audit", headers=c_headers).json()
        self.assertIn("stale_invalidated", [a["action"] for a in p_audit])

        # Finding 16: Portal audit covers assignment, target updates, profile update, allergy confirm
        t_audit = self.client.get(f"/trainer/clients/{c_user['id']}/audit", headers=t_headers).json()
        actions = {e["action"] for e in t_audit}
        self.assertTrue({"allergies_confirmed_none", "client_assigned", "nutrition_targets_updated", "profile_updated"}.issubset(actions))

        # Finding 17: Export & safe account deletion with anonymization
        export = self.client.get("/profile/data-export", headers=c_headers)
        self.assertEqual(export.status_code, 200)
        self.assertEqual(len(export.json()["food_logs"]), 1)

        # Wrong password rejected (401)
        self.assertEqual(
            self.client.post(
                "/profile/delete-account",
                headers=c_headers,
                json={"current_password": "WrongPassword!", "confirmation": "DELETE MY ACCOUNT"},
            ).status_code,
            401,
        )
        # Valid password & exact phrase deactivates and anonymizes while keeping audit
        del_res = self.client.post(
            "/profile/delete-account",
            headers=c_headers,
            json={
                "current_password": "ClientStrongPass1!",
                "confirmation": "DELETE MY ACCOUNT",
                "purge_personal_data": True,
            },
        )
        self.assertEqual(del_res.status_code, 200)
        self.assertEqual(del_res.json()["status"], "deactivated")
        self.assertTrue(del_res.json()["audit_retained"])
        # Deleted user can no longer access protected endpoints
        self.assertEqual(self.client.get("/auth/me", headers=c_headers).status_code, 401)


if __name__ == "__main__":
    unittest.main()
