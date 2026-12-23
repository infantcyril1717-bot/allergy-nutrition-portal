"""Idempotent local demo seed script for a trainer account.

Usage (from backend/ directory):
    $env:DEMO_TRAINER_PASSWORD = "<strong-local-password>"
    .\\.venv\\Scripts\\python.exe seed_demo.py

Does NOT delete or modify existing users (such as the Phase 3 test account).
Requires DEMO_TRAINER_PASSWORD in the environment; credentials are never printed.
Optional overrides: DEMO_TRAINER_EMAIL, DEMO_TRAINER_NAME.
"""
import os
import sys

from sqlalchemy import select

from app.database import Base, SessionLocal, engine
from app.models import ClientProfile, User
from app.security import hash_password


def main() -> int:
    trainer_email = os.getenv("DEMO_TRAINER_EMAIL", "trainer@nutrisafe.local").strip().lower()
    trainer_name = os.getenv("DEMO_TRAINER_NAME", "Dr. Hannah Brooks, RD").strip()
    trainer_password = os.getenv("DEMO_TRAINER_PASSWORD", "")

    Base.metadata.create_all(bind=engine)

    with SessionLocal() as db:
        trainer = db.scalar(select(User).where(User.email == trainer_email))
        if trainer:
            print(f"Trainer already exists: {trainer.email} (id={trainer.id}, role={trainer.role})")
            return 0

        if not trainer_password:
            print(
                "ERROR: DEMO_TRAINER_PASSWORD environment variable is required to create a new trainer account.",
                file=sys.stderr,
            )
            return 1

        if len(trainer_password) < 8:
            print(
                "ERROR: DEMO_TRAINER_PASSWORD must be at least 8 characters long.",
                file=sys.stderr,
            )
            return 1

        trainer = User(
            name=trainer_name,
            email=trainer_email,
            password_hash=hash_password(trainer_password),
            role="trainer",
            is_active=True,
        )
        db.add(trainer)
        db.flush()
        profile = ClientProfile(
            user_id=trainer.id,
            diet="omnivore",
            specialty="Allergy & Clinical Dietetics",
            allergies_declared=True,
            preferences=[],
            recent_meal_ids=[],
        )
        db.add(profile)
        db.commit()
        print(f"Created trainer account: {trainer_email} (id={trainer.id})")

    return 0


if __name__ == "__main__":
    sys.exit(main())
