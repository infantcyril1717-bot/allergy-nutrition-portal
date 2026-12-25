"""Unit tests for opt-in, idempotent startup trainer bootstrap."""
import os
import tempfile
import unittest

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

os.environ.setdefault("JWT_SECRET_KEY", "test-only-isolated-jwt-secret-key-for-unit-tests")

from app.bootstrap import bootstrap_trainer_if_configured  # noqa: E402
from app.database import Base  # noqa: E402
from app.models import ClientProfile, User  # noqa: E402
from app.security import hash_password, verify_password  # noqa: E402


class BootstrapTrainerTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        db_path = os.path.join(self.tmpdir.name, "test_bootstrap.db")
        self.engine = create_engine(
            f"sqlite:///{db_path}", connect_args={"check_same_thread": False}
        )
        Base.metadata.create_all(bind=self.engine)
        self.Session = sessionmaker(bind=self.engine, autoflush=False, autocommit=False)

    def tearDown(self):
        self.engine.dispose()
        self.tmpdir.cleanup()

    def test_disabled_when_env_missing_or_partial(self):
        with self.Session() as db:
            self.assertEqual(bootstrap_trainer_if_configured(db, {}), "disabled")
            self.assertEqual(
                bootstrap_trainer_if_configured(
                    db, {"BOOTSTRAP_TRAINER_EMAIL": "trainer@example.local"}
                ),
                "disabled",
            )
            self.assertEqual(
                bootstrap_trainer_if_configured(
                    db, {"BOOTSTRAP_TRAINER_PASSWORD": "StrongTestPassword1!"}
                ),
                "disabled",
            )
            self.assertEqual(db.scalars(select(User)).all(), [])

    def test_creates_trainer_once_and_is_idempotent(self):
        env_v1 = {
            "BOOTSTRAP_TRAINER_EMAIL": "Trainer@Example.Local",
            "BOOTSTRAP_TRAINER_PASSWORD": "InitialTestPassword1!",
            "BOOTSTRAP_TRAINER_NAME": "Dr. Test Trainer",
        }
        with self.Session() as db:
            self.assertEqual(bootstrap_trainer_if_configured(db, env_v1), "created")
            user = db.scalar(select(User).where(User.email == "trainer@example.local"))
            self.assertIsNotNone(user)
            self.assertEqual(user.role, "trainer")
            self.assertTrue(user.is_active)
            self.assertEqual(user.name, "Dr. Test Trainer")
            self.assertTrue(verify_password("InitialTestPassword1!", user.password_hash))
            original_hash = user.password_hash
            profile = db.scalar(select(ClientProfile).where(ClientProfile.user_id == user.id))
            self.assertIsNotNone(profile)
            self.assertTrue(profile.allergies_declared)

            # Re-run with a different password -> must NOT overwrite or duplicate!
            env_v2 = {
                "BOOTSTRAP_TRAINER_EMAIL": "trainer@example.local",
                "BOOTSTRAP_TRAINER_PASSWORD": "DifferentPassword2!",
            }
            self.assertEqual(bootstrap_trainer_if_configured(db, env_v2), "exists_trainer")
            all_users = db.scalars(select(User)).all()
            self.assertEqual(len(all_users), 1)
            self.assertEqual(all_users[0].password_hash, original_hash)

    def test_never_promotes_or_modifies_existing_client(self):
        with self.Session() as db:
            client = User(
                name="Existing Client",
                email="existing@example.local",
                password_hash=hash_password("ClientOriginal1!"),
                role="client",
                is_active=True,
            )
            db.add(client)
            db.commit()
            original_hash = client.password_hash

            result = bootstrap_trainer_if_configured(
                db,
                {
                    "BOOTSTRAP_TRAINER_EMAIL": "existing@example.local",
                    "BOOTSTRAP_TRAINER_PASSWORD": "AttemptedOverride9!",
                },
            )
            self.assertEqual(result, "conflict_non_trainer")
            refreshed = db.scalar(select(User).where(User.email == "existing@example.local"))
            self.assertEqual(refreshed.role, "client")
            self.assertEqual(refreshed.password_hash, original_hash)

    def test_invalid_inputs_fail_safely_without_leaking_password(self):
        with self.Session() as db:
            with self.assertRaises(RuntimeError) as ctx1:
                bootstrap_trainer_if_configured(
                    db,
                    {
                        "BOOTSTRAP_TRAINER_EMAIL": "bad-email",
                        "BOOTSTRAP_TRAINER_PASSWORD": "SecretShouldNotLeak1!",
                    },
                )
            self.assertNotIn("SecretShouldNotLeak1!", str(ctx1.exception))

            with self.assertRaises(RuntimeError) as ctx2:
                bootstrap_trainer_if_configured(
                    db,
                    {
                        "BOOTSTRAP_TRAINER_EMAIL": "trainer@example.local",
                        "BOOTSTRAP_TRAINER_PASSWORD": "short",
                    },
                )
            self.assertNotIn("short", str(ctx2.exception))


if __name__ == "__main__":
    unittest.main()
