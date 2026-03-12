from datetime import datetime
from typing import List, Optional, Tuple

from sqlalchemy.orm import Session

from app.exceptions import InvalidApiKeyError
from app.models.api_key import ApiKey
from app.security import (
    ALL_KEY_PREFIXES,
    UPLOAD_KEY_PREFIX,
    DOWNLOAD_KEY_PREFIX,
    detect_key_type,
    detect_prefix,
    generate_raw_api_key,
    make_full_key,
    extract_display_prefix,
    hash_password,
    verify_password,
)


def generate_api_key(
    db: Session, label: Optional[str] = None, key_type: str = "upload"
) -> Tuple[str, ApiKey]:
    """Generate a new API key of the given type. Returns (plaintext_full_key, ApiKey record).

    key_type must be 'upload' or 'download'.
    The plaintext key is only available at creation time.
    """
    if key_type not in ("upload", "download"):
        raise ValueError(f"Invalid key_type: {key_type}")

    prefix = ALL_KEY_PREFIXES[key_type]
    raw = generate_raw_api_key()
    full_key = make_full_key(raw, prefix=prefix)
    display_prefix = extract_display_prefix(full_key)
    hashed = hash_password(full_key)

    key_record = ApiKey(
        key_prefix=display_prefix,
        key_hash=hashed,
        key_type=key_type,
        label=label,
        is_active=True,
    )
    db.add(key_record)
    db.commit()
    db.refresh(key_record)
    return full_key, key_record


def verify_api_key(
    db: Session, raw_key: str, required_type: Optional[str] = None
) -> int:
    """Verify an API key. Returns the key ID if valid.

    If required_type is specified, only keys of that type are accepted.
    Raises InvalidApiKeyError if the key is invalid or disabled.
    """
    if not raw_key:
        raise InvalidApiKeyError()

    # Check that the key starts with a known prefix
    detected_type = detect_key_type(raw_key)
    if detected_type is None:
        raise InvalidApiKeyError()

    # If a specific type is required, reject mismatched keys
    if required_type and detected_type != required_type:
        raise InvalidApiKeyError(f"此操作需要{required_type}类型的密钥")

    display_prefix = extract_display_prefix(raw_key)

    # Build query with prefix + active filter
    query = db.query(ApiKey).filter(
        ApiKey.key_prefix == display_prefix, ApiKey.is_active.is_(True)
    )
    if required_type:
        query = query.filter(ApiKey.key_type == required_type)

    candidates = query.all()

    for candidate in candidates:
        if verify_password(raw_key, candidate.key_hash):
            # Update last_used_at
            candidate.last_used_at = datetime.utcnow()
            db.commit()
            return candidate.id

    raise InvalidApiKeyError()


def verify_upload_key(db: Session, raw_key: str) -> int:
    """Verify an upload API key. Returns key_id."""
    return verify_api_key(db, raw_key, required_type="upload")


def verify_download_key(db: Session, raw_key: str) -> int:
    """Verify a download API key. Returns key_id."""
    return verify_api_key(db, raw_key, required_type="download")


def list_api_keys(db: Session) -> List[ApiKey]:
    """List all API keys (with masked info)."""
    return db.query(ApiKey).order_by(ApiKey.created_at.desc()).all()


def disable_api_key(db: Session, key_id: int) -> ApiKey:
    """Disable an API key."""
    key = db.query(ApiKey).filter(ApiKey.id == key_id).first()
    if not key:
        raise InvalidApiKeyError("API Key not found")
    key.is_active = False
    db.commit()
    db.refresh(key)
    return key
