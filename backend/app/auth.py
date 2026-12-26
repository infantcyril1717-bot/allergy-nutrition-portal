from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
import jwt
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .database import get_db
from .models import PortalAuditEvent, User
from .rate_limit import auth_rate_limiter, get_client_ip
from .schemas import TokenResponse, UserRegister, UserResponse
from .security import (
    ACCESS_COOKIE_NAME,
    CSRF_COOKIE_NAME,
    create_access_token,
    decode_access_token,
    generate_csrf_token,
    get_cookie_settings,
    hash_password,
    verify_csrf_token,
    verify_password,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])

# auto_error=False so HttpOnly cookie authentication works without requiring an Authorization header.
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login", auto_error=False)

_SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS", "TRACE"})


def _record_auth_event(
    db: Session,
    *,
    action: str,
    user: User | None,
    summary: str,
    details: dict | None = None,
) -> None:
    db.add(
        PortalAuditEvent(
            subject_user_id=user.id if user else None,
            actor_id=user.id if user else None,
            actor_role=user.role if user else "anonymous",
            actor_name=user.name if user else "Unauthenticated",
            action=action,
            entity_type="auth",
            entity_id=user.id if user else None,
            summary=summary,
            details=details,
        )
    )


def _set_auth_cookies(response: Response, access_token: str, csrf_token: str) -> None:
    cfg = get_cookie_settings()
    response.set_cookie(
        key=ACCESS_COOKIE_NAME,
        value=access_token,
        httponly=True,
        secure=cfg["secure"],
        samesite=cfg["samesite"],
        domain=cfg["domain"],
        path=cfg["path"],
        max_age=cfg["max_age"],
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=csrf_token,
        httponly=False,
        secure=cfg["secure"],
        samesite=cfg["samesite"],
        domain=cfg["domain"],
        path=cfg["path"],
        max_age=cfg["max_age"],
    )


def clear_auth_cookies(response: Response) -> None:
    cfg = get_cookie_settings()
    for cookie_name, httponly in ((ACCESS_COOKIE_NAME, True), (CSRF_COOKIE_NAME, False)):
        response.delete_cookie(
            key=cookie_name,
            path=cfg["path"],
            domain=cfg["domain"],
            secure=cfg["secure"],
            samesite=cfg["samesite"],
            httponly=httponly,
        )


@router.post("/register", response_model=UserResponse, status_code=201)
def register_user(data: UserRegister, request: Request, db: Session = Depends(get_db)):
    client_ip = get_client_ip(request)
    limit = auth_rate_limiter.check_register(client_ip)
    if not limit.allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many registration attempts. Please try again later.",
            headers={"Retry-After": str(limit.retry_after)},
        )

    email = data.email.strip().lower()
    if "@" not in email or len(email) < 5:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Please provide a valid email address.",
        )

    existing_user = db.scalar(select(User).where(User.email == email))
    if existing_user:
        raise HTTPException(
            status_code=409,
            detail="Email is already registered",
        )

    user = User(
        name=data.name.strip(),
        email=email,
        password_hash=hash_password(data.password),
        role="client",
        is_active=True,
    )

    db.add(user)
    try:
        db.flush()
        _record_auth_event(
            db,
            action="account_registered",
            user=user,
            summary="New client account registered",
            details={"role": user.role},
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email is already registered",
        ) from None
    db.refresh(user)

    return user


@router.post("/login", response_model=TokenResponse)
def login_user(
    request: Request,
    response: Response,
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    email = form_data.username.strip().lower()
    client_ip = get_client_ip(request)

    limit = auth_rate_limiter.check_login(client_ip, email)
    if not limit.allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many login attempts. Please wait before trying again.",
            headers={"Retry-After": str(limit.retry_after)},
        )

    user = db.scalar(select(User).where(User.email == email))

    if not user or not verify_password(form_data.password, user.password_hash):
        fail_decision = auth_rate_limiter.record_login_failure(email)
        if user:
            _record_auth_event(
                db,
                action="auth_login_failed",
                user=user,
                summary="Failed login attempt",
                details={"throttled": not fail_decision.allowed},
            )
            db.commit()
        if not fail_decision.allowed:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many login attempts. Please wait before trying again.",
                headers={"Retry-After": str(fail_decision.retry_after)},
            )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is inactive",
        )

    auth_rate_limiter.clear_login_failures(email)
    token = create_access_token({
        "sub": str(user.id),
        "role": user.role,
    })
    csrf_token = generate_csrf_token()
    _set_auth_cookies(response, token, csrf_token)

    _record_auth_event(
        db,
        action="auth_login_success",
        user=user,
        summary="User signed in",
        details={"auth_mode": "httponly_cookie"},
    )
    db.commit()

    return {
        "access_token": token,
        "token_type": "bearer",
        "csrf_token": csrf_token,
        "user": user,
    }


@router.get("/csrf")
def get_csrf_token(request: Request, response: Response):
    """Return active CSRF token (and set cookie if absent) for double-submit protection."""
    existing = request.cookies.get(CSRF_COOKIE_NAME)
    token = existing if existing else generate_csrf_token()
    if not existing:
        cfg = get_cookie_settings()
        response.set_cookie(
            key=CSRF_COOKIE_NAME,
            value=token,
            httponly=False,
            secure=cfg["secure"],
            samesite=cfg["samesite"],
            domain=cfg["domain"],
            path=cfg["path"],
            max_age=cfg["max_age"],
        )
    return {"csrf_token": token}


@router.post("/logout")
def logout_user(request: Request, response: Response):
    """Clear HttpOnly session and CSRF cookies."""
    cookie_token = request.cookies.get(ACCESS_COOKIE_NAME)
    if cookie_token:
        csrf_cookie = request.cookies.get(CSRF_COOKIE_NAME)
        csrf_header = request.headers.get("x-csrf-token")
        if not verify_csrf_token(csrf_cookie, csrf_header):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Invalid or missing CSRF token.",
            )
    clear_auth_cookies(response)
    return {"status": "logged_out"}


def get_current_user(
    request: Request,
    bearer_token: str | None = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
):
    cookie_token = request.cookies.get(ACCESS_COOKIE_NAME)
    used_cookie = False
    token: str | None = None

    if cookie_token:
        token = cookie_token
        used_cookie = True
    elif bearer_token:
        token = bearer_token

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Enforce double-submit CSRF validation on state-changing requests authenticated via cookie.
    if used_cookie and request.method.upper() not in _SAFE_METHODS:
        csrf_cookie = request.cookies.get(CSRF_COOKIE_NAME)
        csrf_header = request.headers.get("x-csrf-token")
        if not verify_csrf_token(csrf_cookie, csrf_header):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Invalid or missing CSRF token.",
            )

    try:
        payload = decode_access_token(token)
        user_id = int(payload["sub"])
    except (jwt.InvalidTokenError, KeyError, TypeError, ValueError):
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = db.get(User, user_id)

    if not user or not user.is_active:
        raise HTTPException(
            status_code=401,
            detail="User not found or inactive",
        )

    return user


@router.get("/me", response_model=UserResponse)
def get_my_profile(
    current_user: User = Depends(get_current_user),
):
    return current_user
