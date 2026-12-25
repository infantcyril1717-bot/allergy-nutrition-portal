"""Optional, idempotent trainer bootstrap controlled strictly by environment variables.

Disabled by default: does nothing unless BOTH BOOTSTRAP_TRAINER_EMAIL and
BOOTSTRAP_TRAINER_PASSWORD are set. Never modifies, promotes, overwrites,
or deletes existing accounts, and never logs or exposes passwords.
"""
from collections.abc import Mapping
import logging
import os

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .models import ClientProfile, User
from .security import hash_password

logger = logging.getLogger(__name__)


def bootstrap_trainer_if_configured(
    db: Session,
    env: Mapping[str, str] | None = None,
) -> str:
    """Create a trainer account only when explicitly enabled via env and absent from DB."""
    source = os.environ if env is None else env
    raw_email = (source.get("BOOTSTRAP_TRAINER_EMAIL") or "").strip().lower()
    password = source.get("BOOTSTRAP_TRAINER_PASSWORD") or ""

    if not raw_email or not password:
        return "disabled"

    if len(raw_email) < 5 or len(raw_email) > 255 or "@" not in raw_email:
        raise RuntimeError("Invalid BOOTSTRAP_TRAINER_EMAIL format.")

    if len(password) < 8 or len(password) > 128:
        raise RuntimeError("BOOTSTRAP_TRAINER_PASSWORD must be between 8 and 128 characters.")

    name = (source.get("BOOTSTRAP_TRAINER_NAME") or "Dr. Hannah Brooks, RD").strip()
    if len(name) < 2:
        name = "Dr. Hannah Brooks, RD"
    specialty = (source.get("BOOTSTRAP_TRAINER_SPECIALTY") or "Allergy & Clinical Dietetics").strip()

    existing = db.scalar(select(User).where(User.email == raw_email))
    if existing is not None:
        if existing.role == "trainer":
            logger.info("Trainer bootstrap skipped: account already exists (id=%s).", existing.id)
            return "exists_trainer"
        logger.warning(
            "Trainer bootstrap skipped: email already belongs to a non-trainer account (id=%s); no changes made.",
            existing.id,
        )
        return "conflict_non_trainer"

    trainer = User(
        name=name[:100],
        email=raw_email,
        password_hash=hash_password(password),
        role="trainer",
        is_active=True,
    )
    db.add(trainer)
    try:
        db.flush()
        db.add(
            ClientProfile(
                user_id=trainer.id,
                diet="omnivore",
                specialty=specialty[:150],
                allergies_declared=True,
                preferences=[],
                recent_meal_ids=[],
            )
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        logger.info("Trainer bootstrap skipped: account created concurrently.")
        return "exists_race"

    logger.info("Trainer bootstrap created trainer account (id=%s).", trainer.id)
    return "created"
