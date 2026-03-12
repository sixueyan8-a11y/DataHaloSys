"""Tests for API key generation, hashing, and verification."""
import pytest

from app.models.api_key import ApiKey
from app.security import (
    API_KEY_CHARSET,
    API_KEY_LENGTH,
    API_KEY_PREFIX,
    generate_raw_api_key,
    hash_password,
    make_full_key,
    verify_password,
    extract_display_prefix,
)
from app.services.api_key_service import (
    disable_api_key,
    generate_api_key,
    list_api_keys,
    verify_api_key,
)
from app.exceptions import InvalidApiKeyError


class TestApiKeyGeneration:
    def test_raw_key_length(self):
        raw = generate_raw_api_key()
        assert len(raw) == API_KEY_LENGTH

    def test_raw_key_charset(self):
        raw = generate_raw_api_key()
        for ch in raw:
            assert ch in API_KEY_CHARSET, f"Unexpected character: {ch}"

    def test_excluded_chars_not_present(self):
        """Chars l, I, 1, O, 0 should never appear."""
        excluded = set("lI1O0")
        for _ in range(10):
            raw = generate_raw_api_key()
            for ch in raw:
                assert ch not in excluded, f"Excluded char found: {ch}"

    def test_full_key_has_prefix(self):
        raw = generate_raw_api_key()
        full = make_full_key(raw)
        assert full.startswith(API_KEY_PREFIX)
        assert len(full) == len(API_KEY_PREFIX) + API_KEY_LENGTH

    def test_display_prefix(self):
        raw = generate_raw_api_key()
        full = make_full_key(raw)
        prefix = extract_display_prefix(full)
        assert prefix.startswith(API_KEY_PREFIX)
        assert len(prefix) == len(API_KEY_PREFIX) + 8

    def test_entropy_sufficient(self):
        """67 chars ^ 64 positions ≈ 388 bits (> 380 required)."""
        import math
        entropy = API_KEY_LENGTH * math.log2(len(API_KEY_CHARSET))
        assert entropy >= 380, f"Entropy too low: {entropy:.1f} bits"


class TestBcryptHashing:
    def test_hash_and_verify(self):
        raw = "test_password_123"
        hashed = hash_password(raw)
        assert hashed != raw
        assert verify_password(raw, hashed)

    def test_wrong_password_fails(self):
        hashed = hash_password("correct")
        assert not verify_password("wrong", hashed)


class TestApiKeyService:
    def test_generate_and_verify(self, db_session):
        plaintext, record = generate_api_key(db_session, label="test key")
        assert plaintext.startswith(API_KEY_PREFIX)
        assert record.is_active is True
        assert record.label == "test key"

        # Verify
        key_id = verify_api_key(db_session, plaintext)
        assert key_id == record.id

    def test_invalid_key_rejected(self, db_session):
        with pytest.raises(InvalidApiKeyError):
            verify_api_key(db_session, "invalid_key")

    def test_wrong_prefix_rejected(self, db_session):
        with pytest.raises(InvalidApiKeyError):
            verify_api_key(db_session, "wrong_prefix_abcdef")

    def test_disabled_key_rejected(self, db_session):
        plaintext, record = generate_api_key(db_session, label="to_disable")
        disable_api_key(db_session, record.id)

        with pytest.raises(InvalidApiKeyError):
            verify_api_key(db_session, plaintext)

    def test_list_keys(self, db_session):
        generate_api_key(db_session, label="list_test")
        keys = list_api_keys(db_session)
        assert len(keys) >= 1
        labels = [k.label for k in keys]
        assert "list_test" in labels
