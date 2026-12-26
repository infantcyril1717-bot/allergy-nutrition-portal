from collections.abc import Mapping
from datetime import datetime, timedelta, timezone
import hmac
import os
from pathlib import Path
import secrets
import uuid

import jwt
from dotenv import load_dotenv
from pwdlib import PasswordHash

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")

ALGORITHM = "HS256"
TOKEN_ISSUER = "nutrisafe-portal"
MIN_SECRET_LENGTH = 32

ACCESS_COOKIE_NAME = "nutrisafe_access_token"
CSRF_COOKIE_NAME = "nutrisafe_csrf_token"

_KNOWN_WEAK_SECRETS = frozenset({
    "secret",
    "changeme",
    "change-me",
    "change_me",
    "password",
    "jwt-secret",
    "your-secret-key",
    "replace-with-a-random-64-char-hex-secret",
    "dev-secret",
    "test-secret",
})


def is_production_env(env: Mapping[str, str] | None = None) -> bool:
    source = os.environ if env is None else env
    app_env = (source.get("APP_ENV") or source.get("ENVIRONMENT") or "").strip().lower()
    if app_env in {"prod", "production"}:
        return True
    if (source.get("RENDER") or "").strip().lower() == "true":
        return True
    return False


def validate_jwt_secret(
    secret: str | None,
    *,
    strict: bool = True,
) -> str:
    """Validate JWT signing secret strength without ever revealing the secret value."""
    if not secret or not secret.strip():
        raise RuntimeError("JWT_SECRET_KEY is missing from environment configuration.")
    cleaned = secret.strip()
    lowered = cleaned.lower()
    if lowered in _KNOWN_WEAK_SECRETS or "replace-with" in lowered or "changeme" in lowered:
        raise RuntimeError(
            "JWT_SECRET_KEY uses a known placeholder or weak value. Configure a cryptographically random secret."
        )
    if strict:
        if len(cleaned) < MIN_SECRET_LENGTH:
            raise RuntimeError(
                f"JWT_SECRET_KEY must be at least {MIN_SECRET_LENGTH} characters long."
            )
        if len(set(cleaned)) < 8:
            raise RuntimeError(
                "JWT_SECRET_KEY has insufficient character diversity. Configure a random secret."
            )
    return cleaned


def load_jwt_keyring(env: Mapping[str, str] | None = None) -> tuple[str, list[str]]:
    """Return (active_secret, previous_secrets) supporting zero-downtime key rotation."""
    source = os.environ if env is None else env
    prod = is_production_env(source)
    allow_dev = (source.get("JWT_ALLOW_DEV_SECRET") or "").strip() == "1"
    strict = prod or not allow_dev
    active = validate_jwt_secret(source.get("JWT_SECRET_KEY"), strict=strict)

    raw_prev = source.get("JWT_PREVIOUS_SECRET_KEYS") or ""
    previous: list[str] = []
    for candidate in raw_prev.split(","):
        cleaned = candidate.strip()
        if not cleaned or cleaned == active:
            continue
        validate_jwt_secret(cleaned, strict=strict)
        previous.append(cleaned)
    return active, previous


def _get_expire_minutes() -> int:
    raw = (os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES") or "").strip()
    if not raw:
        return 30
    try:
        minutes = int(raw)
        return max(5, min(minutes, 1440))
    except ValueError:
        return 30


SECRET_KEY, PREVIOUS_SECRET_KEYS = load_jwt_keyring()
ACCESS_TOKEN_EXPIRE_MINUTES = _get_expire_minutes()

password_hash = PasswordHash.recommended()


def get_cookie_settings(env: Mapping[str, str] | None = None) -> dict:
    """Resolve safe HttpOnly cookie attributes for current deployment environment."""
    source = os.environ if env is None else env
    prod = is_production_env(source)

    raw_secure = (source.get("COOKIE_SECURE") or "").strip().lower()
    if raw_secure in {"1", "true", "yes"}:
        secure = True
    elif raw_secure in {"0", "false", "no"}:
        secure = False
    else:
        secure = prod

    raw_samesite = (source.get("COOKIE_SAMESITE") or "").strip().lower()
    if raw_samesite in {"lax", "strict", "none"}:
        samesite = raw_samesite
    else:
        # In production cross-site deployments (Vercel -> Render) SameSite=None; Secure is required.
        # Same-origin proxy deployments (/api rewrite) can explicitly set COOKIE_SAMESITE=lax.
        samesite = "none" if prod else "lax"

    if samesite == "none" and not secure:
        # Browsers reject SameSite=None without Secure.
        secure = True

    domain = (source.get("COOKIE_DOMAIN") or "").strip() or None
    return {
        "secure": secure,
        "samesite": samesite,
        "domain": domain,
        "path": "/",
        "max_age": ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    }


def generate_csrf_token() -> str:
    return secrets.token_urlsafe(32)


def verify_csrf_token(cookie_token: str | None, header_token: str | None) -> bool:
    if not cookie_token or not header_token:
        return False
    return hmac.compare_digest(cookie_token, header_token)


def hash_password(password: str) -> str:
    return password_hash.hash(password)


def verify_password(password: str, hashed_password: str) -> bool:
    return password_hash.verify(password, hashed_password)


def create_access_token(data: dict, *, secret: str | None = None) -> str:
    now = datetime.now(timezone.utc)
    payload = data.copy()
    expire = now + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    payload.update({
        "exp": expire,
        "iat": now,
        "jti": uuid.uuid4().hex,
        "iss": TOKEN_ISSUER,
    })
    signing_key = secret or SECRET_KEY
    return jwt.encode(payload, signing_key, algorithm=ALGORITHM)


def decode_access_token(token: str) -> dict:
    """Verify JWT against active secret first, then any configured rotated previous secrets."""
    keys = [SECRET_KEY, *PREVIOUS_SECRET_KEYS]
    last_error: Exception | None = None
    for key in keys:
        try:
            payload = jwt.decode(
                token,
                key,
                algorithms=[ALGORITHM],
                options={"require": ["exp", "sub"]},
            )
            iss = payload.get("iss")
            if iss is not None and iss != TOKEN_ISSUER:
                raise jwt.InvalidIssuerError("Unexpected token issuer")
            return payload
        except jwt.ExpiredSignatureError:
            raise
        except jwt.InvalidTokenError as exc:
            last_error = exc
            continue
    if last_error is not None:
        raise last_error
    raise jwt.InvalidTokenError("Token verification failed")
