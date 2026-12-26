"""Safe, idempotent Alembic migration runner for NutriSafe.

Handles both:
1. Fresh empty databases -> runs `alembic upgrade head` (0001 -> 0002).
2. Existing production databases created via `create_all` (no `alembic_version` row yet)
   -> stamps `0001_initial_schema` WITHOUT dropping/recreating tables, then applies
      strictly additive `0002_hardening_columns`.

Concurrency note:
- On PostgreSQL, a session-level advisory lock serializes overlapping migration runs
  across concurrent processes/deploys.
- On SQLite (local/unit tests), no advisory lock is used.
- For large multi-instance production rollouts, prefer running `python migrate.py`
  once in a dedicated release/pre-deploy step rather than inside every web worker.

Never logs database URLs, passwords, or secrets.
"""
from pathlib import Path
import sys

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.database import engine  # noqa: E402

_PG_MIGRATION_LOCK_KEY = "nutrisafe_alembic_migrations"


def _apply_with_connection(cfg: Config, conn) -> None:
    tables = set(inspect(conn).get_table_names())
    cfg.attributes["connection"] = conn
    if "users" in tables and "alembic_version" not in tables:
        print("Existing schema detected without alembic_version; stamping 0001_initial_schema...")
        command.stamp(cfg, "0001_initial_schema")
        conn.commit()

    print("Applying Alembic migrations to head...")
    command.upgrade(cfg, "head")
    conn.commit()


def run_safe_migrations(target_engine=None) -> None:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    active_engine = target_engine if target_engine is not None else engine
    is_postgres = active_engine.dialect.name == "postgresql"

    with active_engine.connect() as conn:
        if is_postgres:
            # Serialize overlapping migration executions across concurrent workers/deploys.
            conn.execute(text("SELECT pg_advisory_lock(hashtext(:k))"), {"k": _PG_MIGRATION_LOCK_KEY})
            conn.commit()
        try:
            _apply_with_connection(cfg, conn)
        finally:
            if is_postgres:
                try:
                    conn.execute(text("SELECT pg_advisory_unlock(hashtext(:k))"), {"k": _PG_MIGRATION_LOCK_KEY})
                    conn.commit()
                except Exception:
                    pass
    print("Alembic migration completed successfully.")


if __name__ == "__main__":
    run_safe_migrations()
