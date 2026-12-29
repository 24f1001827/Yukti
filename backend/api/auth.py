from collections import defaultdict
from datetime import datetime, timedelta
from email.message import EmailMessage
import hashlib
import hmac
import html
import smtplib
import time
from threading import Lock
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from jose import JWTError, jwt
from passlib.context import CryptContext
from sqlalchemy.orm import Session

from core.config import (
    ALLOW_REGISTRATION,
    AUTH_RATE_LIMIT_PER_MINUTE,
    COOKIE_SECURE,
    FRONTEND_URL,
    INITIAL_ADMIN_EMAIL,
    INITIAL_ADMIN_NAME,
    INITIAL_ADMIN_PASSWORD,
    SECRET_KEY,
    SMTP_FROM_EMAIL,
    SMTP_HOST,
    SMTP_PASSWORD,
    SMTP_PORT,
    SMTP_USE_TLS,
    SMTP_USER,
)
from core.database import SessionLocal, get_db
from core.database_models import User
from core.dependencies import get_current_user, require_roles
from core.logger import get_logger
from models.schemas import (
    AdminCreateUserRequest,
    ChangePasswordRequest,
    ForgotPasswordRequest,
    LoginRequest,
    ProfileUpdateRequest,
    RegisterRequest,
    ResetPasswordRequest,
)

router = APIRouter()
logger = get_logger(__name__)
password_context = CryptContext(schemes=["pbkdf2_sha256"], deprecated="auto")
SESSION_SECONDS = 24 * 60 * 60
RESET_TOKEN_SECONDS = 30 * 60
_runtime_registration_enabled = ALLOW_REGISTRATION


def is_registration_enabled() -> bool:
    return _runtime_registration_enabled


def set_registration_enabled(enabled: bool) -> bool:
    global _runtime_registration_enabled
    _runtime_registration_enabled = bool(enabled)
    return _runtime_registration_enabled

_rate_lock = Lock()
_auth_attempts: dict[str, list[float]] = defaultdict(list)


def _check_rate_limit(request: Request, action: str) -> None:
    client_ip = request.client.host if request.client else "unknown"
    key = f"{action}:{client_ip}"
    now = time.monotonic()
    cutoff = now - 60.0
    with _rate_lock:
        recent = [t for t in _auth_attempts[key] if t > cutoff]
        if len(recent) >= AUTH_RATE_LIMIT_PER_MINUTE:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many authentication attempts. Please wait a minute and try again.",
            )
        recent.append(now)
        _auth_attempts[key] = recent


def _user_payload(user: User) -> dict:
    role = getattr(user, "role", None) or ("admin" if user.is_admin else "owner")
    return {
        "id": user.id,
        "email": user.email,
        "name": user.name,
        "phone": getattr(user, "phone", None),
        "profile_picture": user.profile_picture,
        "is_admin": role == "admin",
        "is_active": getattr(user, "is_active", True),
        "role": role,
        "workspace_owner_id": user.workspace_owner_id,
        "optimization_objective": user.optimization_objective or "revenue",
    }


def _set_session(response: Response, user: User) -> None:
    if not SECRET_KEY:
        raise RuntimeError("SECRET_KEY must be configured")
    role = getattr(user, "role", None) or ("admin" if user.is_admin else "owner")
    token = jwt.encode(
        {
            "sub": str(user.id),
            "email": user.email,
            "admin": role == "admin",
            "role": role,
            "exp": datetime.utcnow() + timedelta(seconds=SESSION_SECONDS),
        },
        SECRET_KEY,
        algorithm="HS256",
    )
    response.set_cookie(
        key="auth_token",
        value=token,
        max_age=SESSION_SECONDS,
        httponly=True,
        secure=COOKIE_SECURE,
        samesite="none" if COOKIE_SECURE else "lax",
    )


def bootstrap_admin() -> None:
    """Create or promote the configured administrator account from environment variables."""
    if not INITIAL_ADMIN_EMAIL:
        return
    db = SessionLocal()
    try:
        existing = db.query(User).filter(User.email == INITIAL_ADMIN_EMAIL).first()
        if existing:
            if existing.role != "admin" or not existing.is_admin:
                existing.role = "admin"
                existing.is_admin = True
                existing.is_active = True
                existing.workspace_owner_id = None
                db.commit()
                logger.info("Promoted existing account %s to Platform Admin", INITIAL_ADMIN_EMAIL)
            return

        if not INITIAL_ADMIN_PASSWORD:
            return
        if len(INITIAL_ADMIN_PASSWORD) < 12:
            raise RuntimeError("INITIAL_ADMIN_PASSWORD must contain at least 12 characters")

        db.add(
            User(
                email=INITIAL_ADMIN_EMAIL,
                name=INITIAL_ADMIN_NAME,
                hashed_password=password_context.hash(INITIAL_ADMIN_PASSWORD),
                auth_provider="local",
                is_admin=True,
                is_active=True,
                role="admin",
            )
        )
        db.commit()
        logger.info("Initial administrator account created")
    finally:
        db.close()


@router.get("/setup-status")
def setup_status():
    return {"registration_enabled": is_registration_enabled()}


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    _check_rate_limit(request, "register")
    if not is_registration_enabled():
        raise HTTPException(
            status_code=403,
            detail="Account registration is disabled. Ask an administrator for access.",
        )
    email = str(payload.email).lower()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=409, detail="An account already exists for this email address.")
    role = "admin" if (INITIAL_ADMIN_EMAIL and email == INITIAL_ADMIN_EMAIL) else "owner"
    user = User(
        email=email,
        name=payload.name.strip(),
        phone=payload.phone,
        hashed_password=password_context.hash(payload.password),
        auth_provider="local",
        is_admin=(role == "admin"),
        is_active=True,
        role=role,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    _set_session(response, user)
    return _user_payload(user)


@router.post("/login")
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    _check_rate_limit(request, "login")
    email = str(payload.email).lower()
    user = db.query(User).filter(User.email == email).first()
    if not user or not user.hashed_password or not password_context.verify(payload.password, user.hashed_password):
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    if not getattr(user, "is_active", True):
        raise HTTPException(status_code=403, detail="This account has been suspended. Contact your administrator.")
    if user.role == "employee" and user.workspace_owner_id:
        owner = db.query(User).filter(User.id == user.workspace_owner_id).first()
        if owner and not getattr(owner, "is_active", True):
            raise HTTPException(status_code=403, detail="This workspace is currently suspended.")
    _set_session(response, user)
    return _user_payload(user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(response: Response):
    response.delete_cookie("auth_token", secure=COOKIE_SECURE, samesite="none" if COOKIE_SECURE else "lax")


@router.get("/me")
def get_me(current_user: User = Depends(get_current_user)):
    return _user_payload(current_user)


@router.put("/profile")
def update_my_profile(
    payload: ProfileUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("owner", "admin")),
):
    current_user.name = payload.name
    current_user.phone = payload.phone
    db.commit()
    db.refresh(current_user)
    return _user_payload(current_user)


@router.put("/password")
def change_my_password(
    payload: ChangePasswordRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("owner", "admin")),
):
    _check_rate_limit(request, "change_password")
    if not current_user.hashed_password or not password_context.verify(
        payload.current_password, current_user.hashed_password
    ):
        raise HTTPException(status_code=400, detail="Current password is incorrect.")
    if payload.current_password == payload.new_password:
        raise HTTPException(status_code=400, detail="New password must be different from your current password.")

    current_user.hashed_password = password_context.hash(payload.new_password)
    db.commit()
    db.refresh(current_user)
    _set_session(response, current_user)
    return {"message": "Password updated successfully.", "user": _user_payload(current_user)}


@router.get("/users")
def list_users(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not current_user.is_admin:
        raise HTTPException(status_code=403, detail="Administrator access required")
    return [_user_payload(u) for u in db.query(User).order_by(User.id.asc()).all()]


@router.post("/users", status_code=status.HTTP_201_CREATED)
def admin_create_user(
    payload: AdminCreateUserRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not current_user.is_admin:
        raise HTTPException(status_code=403, detail="Administrator access required")
    email = str(payload.email).lower()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=409, detail="An account already exists for this email address.")
    role = "admin" if payload.is_admin else payload.role
    if role == "employee" and not payload.workspace_owner_id:
        raise HTTPException(status_code=400, detail="workspace_owner_id is required when creating an employee")
    user = User(
        email=email,
        name=payload.name.strip(),
        phone=payload.phone,
        hashed_password=password_context.hash(payload.password),
        auth_provider="local",
        is_admin=(role == "admin"),
        role=role,
        workspace_owner_id=payload.workspace_owner_id if role == "employee" else None,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return _user_payload(user)


def _reset_signing_key() -> str:
    if not SECRET_KEY:
        raise RuntimeError("SECRET_KEY must be configured")
    return hmac.new(SECRET_KEY.encode("utf-8"), b"yukti-password-reset-v1", hashlib.sha256).hexdigest()


def _password_fingerprint(user: User) -> str:
    raw = (user.hashed_password or "").encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:16]


def _mask_email(email: str) -> str:
    local, _, domain = email.partition("@")
    if len(local) <= 2:
        masked_local = local[:1] + "***"
    else:
        masked_local = f"{local[0]}***{local[-1]}"
    return f"{masked_local}@{domain}"


def create_password_reset_token(user: User) -> str:
    return jwt.encode(
        {
            "sub": str(user.id),
            "email": user.email,
            "purpose": "password_reset",
            "pwd_fp": _password_fingerprint(user),
            "exp": datetime.utcnow() + timedelta(seconds=RESET_TOKEN_SECONDS),
        },
        _reset_signing_key(),
        algorithm="HS256",
    )


def verify_password_reset_token(token: str, db: Session) -> User:
    invalid_exc = HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="This password reset link is invalid, expired, or has already been used.",
    )
    try:
        payload = jwt.decode(token, _reset_signing_key(), algorithms=["HS256"])
    except JWTError:
        raise invalid_exc

    if payload.get("purpose") != "password_reset" or not payload.get("sub"):
        raise invalid_exc

    user = db.query(User).filter(User.id == int(payload["sub"])).first()
    if not user or _password_fingerprint(user) != payload.get("pwd_fp"):
        raise invalid_exc

    return user


def _send_password_reset_email(to_email: str, user_name: str, reset_url: str) -> bool:
    from core.mailer import is_email_configured, send_email_message

    if not is_email_configured():
        logger.warning(
            "[Yukti Password Reset] Outbound email is not configured. Reset link for %s: %s",
            to_email,
            reset_url,
        )
        return False

    plain_body = (
        f"Hi {user_name},\n\n"
        "We received a request to reset your Yukti password. "
        "Use the link below within the next 30 minutes to choose a new password:\n\n"
        f"{reset_url}\n\n"
        "If you did not request this change, you can safely ignore this email — your password will remain unchanged.\n\n"
        "— Yukti Pricing & Inventory Intelligence"
    )
    safe_name = html.escape(user_name or "there")
    safe_url = html.escape(reset_url, quote=True)
    html_body = f"""\
<!DOCTYPE html>
<html>
  <body style="margin:0;padding:28px;background:#090b10;font-family:Inter,-apple-system,Segoe UI,sans-serif;color:#f3f5f8;">
    <div style="max-width:520px;margin:0 auto;background:#11151e;border:1px solid rgba(255,255,255,0.1);border-radius:16px;padding:32px;">
      <div style="font-size:18px;font-weight:800;letter-spacing:-0.03em;color:#10b981;margin-bottom:16px;">Yukti</div>
      <h2 style="margin:0 0 10px;font-size:20px;color:#f3f5f8;">Reset your password</h2>
      <p style="margin:0 0 20px;font-size:14px;line-height:1.6;color:#b4bcc8;">
        Hi {safe_name}, we received a request to reset the password for your Yukti workspace account.
        Click the button below within the next <strong>30 minutes</strong> to set a new password.
      </p>
      <p style="margin:24px 0;">
        <a href="{safe_url}" style="display:inline-block;padding:11px 22px;background:#059669;color:#ffffff;text-decoration:none;font-weight:600;font-size:14px;border-radius:9px;">
          Choose New Password
        </a>
      </p>
      <p style="margin:20px 0 0;font-size:12px;line-height:1.5;color:#7c8698;">
        Or paste this link into your browser:<br />
        <a href="{safe_url}" style="color:#10b981;word-break:break-all;">{safe_url}</a>
      </p>
      <hr style="border:0;border-top:1px solid rgba(255,255,255,0.08);margin:24px 0 14px;" />
      <p style="margin:0;font-size:11.5px;color:#7c8698;">
        If you didn't request a password reset, you can safely ignore this message.
      </p>
    </div>
  </body>
</html>
"""
    try:
        send_email_message(
            recipients=[to_email],
            subject="[Yukti] Reset your workspace password",
            text_body=plain_body,
            html_body=html_body,
        )
        return True
    except Exception as exc:
        logger.warning("Failed to send password reset email to %s: %s", to_email, exc)
        return False


@router.post("/forgot-password")
def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    from core.mailer import is_email_configured

    _check_rate_limit(request, "forgot_password")
    email = str(payload.email).lower()
    user = db.query(User).filter(User.email == email).first()
    if user:
        token = create_password_reset_token(user)
        reset_url = f"{FRONTEND_URL.rstrip('/')}/reset-password?token={quote(token)}"
        _send_password_reset_email(user.email, user.name or "there", reset_url)

    return {
        "message": "If an account exists for that email address, password reset instructions have been sent.",
        "smtp_configured": is_email_configured(),
    }


@router.get("/reset-password/verify")
def verify_reset_token_endpoint(
    token: str = Query(..., min_length=16, max_length=2048),
    db: Session = Depends(get_db),
):
    user = verify_password_reset_token(token, db)
    return {
        "valid": True,
        "email": _mask_email(user.email),
    }


@router.post("/reset-password")
def reset_password(
    payload: ResetPasswordRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    _check_rate_limit(request, "reset_password")
    user = verify_password_reset_token(payload.token, db)
    if not getattr(user, "is_active", True):
        raise HTTPException(status_code=403, detail="This account has been suspended. Contact your administrator.")
    user.hashed_password = password_context.hash(payload.new_password)
    db.commit()
    db.refresh(user)
    _set_session(response, user)
    logger.info("Password reset completed for user_id=%s", user.id)
    return _user_payload(user)

