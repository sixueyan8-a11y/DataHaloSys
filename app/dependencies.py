from fastapi import Depends, Header, Request
from sqlalchemy.orm import Session

from app.database import get_db
from app.exceptions import InvalidApiKeyError
from app.models.admin import AdminUser
from app.services import api_key_service, admin_service


def get_db_session():
    """Dependency to get a database session."""
    yield from get_db()


def verify_api_key(
    x_api_key: str = Header(..., alias="X-API-Key"),
    db: Session = Depends(get_db_session),
) -> int:
    """Dependency to verify API key from header (any type). Returns key_id."""
    return api_key_service.verify_api_key(db, x_api_key)


def verify_upload_key(
    x_api_key: str = Header(..., alias="X-API-Key"),
    db: Session = Depends(get_db_session),
) -> int:
    """Dependency to verify upload API key from header. Returns key_id."""
    return api_key_service.verify_upload_key(db, x_api_key)


def verify_download_key(
    x_api_key: str = Header(..., alias="X-API-Key"),
    db: Session = Depends(get_db_session),
) -> int:
    """Dependency to verify download API key from header. Returns key_id."""
    return api_key_service.verify_download_key(db, x_api_key)


def get_current_admin(request: Request, db: Session = Depends(get_db_session)) -> AdminUser:
    """Dependency to verify admin session from cookie. Returns AdminUser."""
    token = request.session.get("admin_token")
    if not token:
        from fastapi.responses import RedirectResponse
        raise InvalidApiKeyError("Admin authentication required")
    user = admin_service.verify_session(db, token)
    if not user:
        raise InvalidApiKeyError("Admin session expired")
    return user
