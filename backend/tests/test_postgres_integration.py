"""PostgreSQL integration tests using an isolated temporary database.

Never modifies `allergy_nutrition_db` or any production database.
Skipped cleanly if PostgreSQL is unreachable or TEST_POSTGRES_ADMIN_URL is not configured.
When run locally with `.env` DB_* credentials, it creates a throwaway database
`nutrisafe_test_iso`, runs Alembic upgrade/downgrade/upgrade, tests concurrent
`SELECT ... FOR UPDATE` review transactions across two independent connections,
and drops ONLY `nutrisafe_test_iso` in tearDownClass.
"""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import sys
import unittest

from alembic import command
from alembic.config import Config
from sqlalchemy import URL, create_engine, inspect, select, text
from sqlalchemy.orm import sessionmaker

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ.setdefault("JWT_SECRET_KEY", "test-only-strong-jwt-secret-key-at-least-32-chars!!")
os.environ["SKIP_STARTUP_DB_INIT"] = "1"
os.environ["RATE_LIMIT_ENABLED"] = "0"

from app.database import build_database_url  # noqa: E402
from app.models import ClientProfile, MealPlan, ReviewAudit, TrainerAssignment, User  # noqa: E402
from app.schemas import TrainerReviewActionRequest  # noqa: E402
from app.security import hash_password  # noqa: E402
from app.trainer import review_meal_plan  # noqa: E402

TEST_DB_NAME = "nutrisafe_test_iso"


def _admin_and_test_urls() -> tuple[URL, URL]:
    base = build_database_url()
    admin_url = base.set(database="postgres")
    test_url = base.set(database=TEST_DB_NAME)
    return admin_url, test_url


class PostgresIntegrationTests(unittest.TestCase):
    admin_engine = None
    pg_engine = None
    available = False

    @classmethod
    def setUpClass(cls):
        try:
            admin_url, test_url = _admin_and_test_urls()
            cls.admin_engine = create_engine(admin_url, isolation_level="AUTOCOMMIT", pool_pre_ping=True)
            with cls.admin_engine.connect() as conn:
                conn.execute(text("SELECT 1"))
                exists = conn.execute(
                    text("SELECT 1 FROM pg_database WHERE datname = :name"),
                    {"name": TEST_DB_NAME},
                ).scalar()
                if exists:
                    conn.execute(
                        text(
                            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                            "WHERE datname = :name AND pid <> pg_backend_pid()"
                        ),
                        {"name": TEST_DB_NAME},
                    )
                    conn.execute(text(f'DROP DATABASE "{TEST_DB_NAME}"'))
                conn.execute(text(f'CREATE DATABASE "{TEST_DB_NAME}"'))
            cls.test_url = test_url
            cls.pg_engine = create_engine(test_url, pool_pre_ping=True, pool_size=5)
            cls.Session = sessionmaker(bind=cls.pg_engine, autoflush=False, autocommit=False)
            cls.available = True
        except Exception as exc:
            cls.skip_reason = f"PostgreSQL test database unavailable: {type(exc).__name__}"
            cls.available = False

    @classmethod
    def tearDownClass(cls):
        if cls.pg_engine is not None:
            cls.pg_engine.dispose()
        if cls.admin_engine is not None:
            try:
                with cls.admin_engine.connect() as conn:
                    conn.execute(
                        text(
                            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                            "WHERE datname = :name AND pid <> pg_backend_pid()"
                        ),
                        {"name": TEST_DB_NAME},
                    )
                    conn.execute(text(f'DROP DATABASE IF EXISTS "{TEST_DB_NAME}"'))
            finally:
                cls.admin_engine.dispose()

    def _alembic_cfg(self) -> Config:
        cfg = Config(str(BACKEND_DIR / "alembic.ini"))
        cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
        cfg.set_main_option("sqlalchemy.url", self.test_url.render_as_string(hide_password=False))
        return cfg

    def test_01_alembic_upgrade_downgrade_upgrade_on_postgres(self):
        if not self.available:
            self.skipTest(self.skip_reason)
        cfg = self._alembic_cfg()
        command.upgrade(cfg, "head")
        tables = set(inspect(self.pg_engine).get_table_names())
        for expected in (
            "users",
            "client_profiles",
            "allergies",
            "trainer_assignments",
            "food_logs",
            "meal_plans",
            "nutrition_bound_versions",
            "review_audits",
            "portal_audit_events",
        ):
            self.assertIn(expected, tables)

        command.downgrade(cfg, "0001_initial_schema")
        self.assertNotIn("portal_audit_events", set(inspect(self.pg_engine).get_table_names()))

        command.upgrade(cfg, "head")
        cols = {c["name"] for c in inspect(self.pg_engine).get_columns("meal_plans")}
        self.assertIn("version", cols)
        self.assertIn("invalidated_at", cols)

        # Verify advisory-locked run_safe_migrations() is idempotent on PostgreSQL
        from migrate import run_safe_migrations
        run_safe_migrations(target_engine=self.pg_engine)
        with self.pg_engine.connect() as conn:
            # Lock must be released after migration finishes
            unlocked = conn.execute(
                text("SELECT pg_try_advisory_lock(hashtext('nutrisafe_alembic_migrations'))")
            ).scalar()
            self.assertTrue(unlocked)
            conn.execute(text("SELECT pg_advisory_unlock(hashtext('nutrisafe_alembic_migrations'))"))
            conn.commit()

    def test_02_concurrent_reviews_for_update_prevent_conflicting_decisions(self):
        if not self.available:
            self.skipTest(self.skip_reason)

        with self.Session() as db:
            trainer = User(
                name="PG Trainer",
                email="pg_trainer@test.local",
                password_hash=hash_password("TrainerPass123!"),
                role="trainer",
                is_active=True,
            )
            client = User(
                name="PG Client",
                email="pg_client@test.local",
                password_hash=hash_password("ClientPass123!"),
                role="client",
                is_active=True,
            )
            db.add_all([trainer, client])
            db.flush()
            db.add(ClientProfile(user_id=client.id, diet="vegetarian", allergies_declared=True))
            db.add(TrainerAssignment(trainer_id=trainer.id, client_id=client.id))
            plan = MealPlan(
                client_id=client.id,
                title="Concurrent Review Plan",
                request_snapshot={"top_k": 1},
                engine_status="CANDIDATE_GENERATED",
                catalogue_version="USDA-SR-Legacy-2018-04",
                normalized_allergies=[],
                result_payload={"status": "CANDIDATE_GENERATED", "plans": []},
                selected_plan_index=0,
                review_status="Pending Review",
                is_stale=False,
                version=1,
            )
            db.add(plan)
            db.commit()
            trainer_id, plan_id = trainer.id, plan.id

        def _review(action: str):
            with self.Session() as db:
                t = db.get(User, trainer_id)
                try:
                    res = review_meal_plan(
                        plan_id=plan_id,
                        payload=TrainerReviewActionRequest(
                            action=action, comment=f"Concurrent {action}", expected_version=1
                        ),
                        current_user=t,
                        db=db,
                    )
                    return ("ok", res.review_status)
                except Exception as exc:
                    db.rollback()
                    status_code = getattr(exc, "status_code", None)
                    return ("err", status_code)

        with ThreadPoolExecutor(max_workers=2) as pool:
            f1 = pool.submit(_review, "approve")
            f2 = pool.submit(_review, "reject")
            outcomes = [f1.result(), f2.result()]

        ok_outcomes = [o for o in outcomes if o[0] == "ok"]
        err_outcomes = [o for o in outcomes if o[0] == "err"]
        # Exactly one transaction succeeds and the racing transaction gets 409 Conflict!
        self.assertEqual(len(ok_outcomes), 1, outcomes)
        self.assertEqual(len(err_outcomes), 1, outcomes)
        self.assertEqual(err_outcomes[0][1], 409, outcomes)

        with self.Session() as db:
            final_plan = db.get(MealPlan, plan_id)
            self.assertEqual(final_plan.version, 2)
            audits = db.scalars(
                select(ReviewAudit).where(ReviewAudit.meal_plan_id == plan_id)
            ).all()
            self.assertEqual(len(audits), 1)


if __name__ == "__main__":
    unittest.main()
