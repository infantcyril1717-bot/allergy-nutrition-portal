from collections.abc import Mapping
import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import URL, create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError
from sqlalchemy.orm import DeclarativeBase, sessionmaker

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")

_ALLOWED_SSLMODES = frozenset({
    "disable",
    "allow",
    "prefer",
    "require",
    "verify-ca",
    "verify-full",
})


def _get_sslmode(env: Mapping[str, str]) -> str | None:
    raw = (env.get("DB_SSLMODE") or "").strip().lower()
    if not raw:
        return None
    if raw not in _ALLOWED_SSLMODES:
        allowed = ", ".join(sorted(_ALLOWED_SSLMODES))
        raise RuntimeError(f"Invalid DB_SSLMODE value. Expected one of: {allowed}.")
    return raw


def build_database_url(env: Mapping[str, str] | None = None) -> URL:
    """Build a SQLAlchemy PostgreSQL URL preferring DATABASE_URL, else DB_* variables.

    Never includes passwords, raw URLs, or secret values in raised error messages.
    """
    source = os.environ if env is None else env
    sslmode = _get_sslmode(source)
    raw_url = (source.get("DATABASE_URL") or "").strip()

    if raw_url:
        if raw_url.startswith("postgres://"):
            normalized = "postgresql+psycopg://" + raw_url[len("postgres://"):]
        elif raw_url.startswith("postgresql://"):
            normalized = "postgresql+psycopg://" + raw_url[len("postgresql://"):]
        elif raw_url.startswith("postgresql+psycopg://"):
            normalized = raw_url
        else:
            raise RuntimeError(
                "Invalid DATABASE_URL scheme. Expected postgres://, postgresql://, or postgresql+psycopg://."
            )

        try:
            url = make_url(normalized)
        except (ArgumentError, ValueError):
            raise RuntimeError(
                "Invalid DATABASE_URL format. Verify host, port, and database name."
            ) from None

        if not url.host or not url.database:
            raise RuntimeError("Invalid DATABASE_URL: host and database name are required.")

        if sslmode and "sslmode" not in url.query:
            url = url.update_query_dict({"sslmode": sslmode})

        return url

    required_vars = ("DB_USER", "DB_PASSWORD", "DB_HOST", "DB_NAME")
    missing = [name for name in required_vars if not (source.get(name) or "").strip()]
    if missing:
        raise RuntimeError(
            f"Missing database configuration variable(s): {', '.join(missing)}."
        )

    raw_port = (source.get("DB_PORT") or "").strip()
    port_str = raw_port if raw_port else "5432"
    try:
        port = int(port_str)
    except ValueError:
        raise RuntimeError("DB_PORT must be an integer between 1 and 65535.") from None
    if not (1 <= port <= 65535):
        raise RuntimeError("DB_PORT must be an integer between 1 and 65535.")

    query = {"sslmode": sslmode} if sslmode else {}
    return URL.create(
        "postgresql+psycopg",
        username=source["DB_USER"].strip(),
        password=source["DB_PASSWORD"],
        host=source["DB_HOST"].strip(),
        port=port,
        database=source["DB_NAME"].strip(),
        query=query,
    )


DATABASE_URL = build_database_url()

engine = create_engine(DATABASE_URL, pool_pre_ping=True)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
