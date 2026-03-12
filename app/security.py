import secrets
import string
from typing import Optional

import bcrypt

from app.config import settings

# API Key character set: A-Za-z0-9!@#%^&*() excluding l, I, 1, O, 0
_EXCLUDED = set("lI1O0")
_BASE_CHARS = string.ascii_letters + string.digits
_SPECIAL_CHARS = "!@#%^&*()"
API_KEY_CHARSET = "".join(c for c in _BASE_CHARS if c not in _EXCLUDED) + _SPECIAL_CHARS
API_KEY_LENGTH = 64

# Key type prefixes
UPLOAD_KEY_PREFIX = "sk_upload_"
DOWNLOAD_KEY_PREFIX = "sk_download_"
ADMIN_KEY_PREFIX = "sk_admin_"

# Keep backward-compat alias
API_KEY_PREFIX = UPLOAD_KEY_PREFIX

ALL_KEY_PREFIXES = {
    "upload": UPLOAD_KEY_PREFIX,
    "download": DOWNLOAD_KEY_PREFIX,
    "admin": ADMIN_KEY_PREFIX,
}

API_KEY_PREFIX_DISPLAY_LEN = 8  # random chars shown in prefix for identification


def generate_raw_api_key() -> str:
    """Generate a raw 64-character random API key string."""
    return "".join(secrets.choice(API_KEY_CHARSET) for _ in range(API_KEY_LENGTH))


def make_full_key(raw: str, prefix: str = UPLOAD_KEY_PREFIX) -> str:
    """Prepend the given prefix to a raw key."""
    return prefix + raw


def extract_display_prefix(full_key: str) -> str:
    """Extract the display prefix (prefix + first 8 random chars).
    Auto-detects the prefix length from the key."""
    prefix_str = detect_prefix(full_key)
    if prefix_str:
        return full_key[: len(prefix_str) + API_KEY_PREFIX_DISPLAY_LEN]
    # Fallback: use default prefix length
    return full_key[: len(UPLOAD_KEY_PREFIX) + API_KEY_PREFIX_DISPLAY_LEN]


def detect_prefix(full_key: str) -> Optional[str]:
    """Detect which prefix a full key starts with. Returns the prefix string or None."""
    for prefix in ALL_KEY_PREFIXES.values():
        if full_key.startswith(prefix):
            return prefix
    return None


def detect_key_type(full_key: str) -> Optional[str]:
    """Detect the key type from a full key string. Returns 'upload', 'download', 'admin', or None."""
    for key_type, prefix in ALL_KEY_PREFIXES.items():
        if full_key.startswith(prefix):
            return key_type
    return None


def hash_password(plain: str) -> str:
    """Hash a password/key with bcrypt at the configured cost."""
    return bcrypt.hashpw(
        plain.encode("utf-8"),
        bcrypt.gensalt(rounds=settings.BCRYPT_COST),
    ).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    """Verify a plaintext value against a bcrypt hash."""
    return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))


def generate_session_token() -> str:
    """Generate a secure random session token."""
    return secrets.token_urlsafe(48)


def generate_csrf_token() -> str:
    """Generate a CSRF token."""
    return secrets.token_urlsafe(32)
