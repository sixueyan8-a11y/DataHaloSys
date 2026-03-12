from datetime import datetime, timedelta
from typing import Optional, Tuple

from sqlalchemy.orm import Session

from app.config import settings
from app.models.admin import AdminSession, AdminUser
from app.security import (
    ADMIN_KEY_PREFIX,
    generate_raw_api_key,
    generate_session_token,
    hash_password,
    make_full_key,
    extract_display_prefix,
    verify_password,
)


def authenticate_admin(db: Session, username: str, password: str) -> Optional[AdminUser]:
    """Verify admin credentials via password. Returns AdminUser if valid, None otherwise."""
    user = db.query(AdminUser).filter(AdminUser.username == username).first()
    if not user:
        return None
    if not user.password_hash:
        return None
    if not verify_password(password, user.password_hash):
        return None
    return user


def authenticate_admin_by_key(db: Session, admin_key: str) -> Optional[AdminUser]:
    """Verify admin via admin key. Returns AdminUser if valid, None otherwise."""
    user = db.query(AdminUser).first()
    if not user or not user.admin_key_hash:
        return None
    if not admin_key.startswith(ADMIN_KEY_PREFIX):
        return None
    if not verify_password(admin_key, user.admin_key_hash):
        return None
    return user


def admin_has_password(db: Session) -> bool:
    """Check if the admin still has a password set (initial mode)."""
    user = db.query(AdminUser).first()
    if not user:
        return False
    return bool(user.password_hash)


def generate_admin_key(db: Session, admin_id: int) -> Tuple[str, str]:
    """Generate admin key, clear password, return (plaintext_key, display_prefix).

    After calling this, the admin can only login via admin key.
    """
    user = db.query(AdminUser).filter(AdminUser.id == admin_id).first()
    if not user:
        raise ValueError("Admin not found")

    raw = generate_raw_api_key()
    full_key = make_full_key(raw, prefix=ADMIN_KEY_PREFIX)
    display_prefix = extract_display_prefix(full_key)
    hashed = hash_password(full_key)

    user.admin_key_hash = hashed
    user.admin_key_prefix = display_prefix
    user.password_hash = None  # Clear initial password
    db.commit()
    return full_key, display_prefix


def create_session(db: Session, admin_id: int) -> str:
    """Create a new admin session. Returns the session token."""
    token = generate_session_token()
    session = AdminSession(
        session_token=token,
        admin_id=admin_id,
        expires_at=datetime.utcnow() + timedelta(seconds=settings.ADMIN_SESSION_TTL),
    )
    db.add(session)
    db.commit()
    return token


def verify_session(db: Session, token: str) -> Optional[AdminUser]:
    """Verify a session token. Returns AdminUser if valid, None otherwise."""
    if not token:
        return None
    session = (
        db.query(AdminSession)
        .filter(
            AdminSession.session_token == token,
            AdminSession.expires_at > datetime.utcnow(),
        )
        .first()
    )
    if not session:
        return None
    user = db.query(AdminUser).filter(AdminUser.id == session.admin_id).first()
    return user


def cleanup_expired_sessions(db: Session) -> int:
    """Remove expired sessions. Returns count of deleted sessions."""
    count = (
        db.query(AdminSession)
        .filter(AdminSession.expires_at <= datetime.utcnow())
        .delete()
    )
    db.commit()
    return count


def create_admin_user(db: Session, username: str, password: str) -> AdminUser:
    """Create a new admin user. Only one admin is allowed."""
    existing = db.query(AdminUser).first()
    if existing:
        raise ValueError("Only one admin user is allowed")
    hashed = hash_password(password)
    user = AdminUser(username=username, password_hash=hashed)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def change_password(db: Session, admin_id: int, old_password: str, new_password: str) -> bool:
    """Change admin password. Returns True on success."""
    user = db.query(AdminUser).filter(AdminUser.id == admin_id).first()
    if not user:
        return False
    if not user.password_hash:
        return False
    if not verify_password(old_password, user.password_hash):
        return False
    user.password_hash = hash_password(new_password)
    db.commit()
    return True
