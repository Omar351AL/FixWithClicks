import logging
import uuid

import pytest
from cryptography.fernet import Fernet
from pydantic import SecretStr

from app.configuration import Settings
from app.core.credentials import (
    CredentialCipher,
    CredentialDecryptionError,
    CredentialEncryptionUnavailableError,
)
from app.core.logging import JsonFormatter, register_secret
from app.core.rate_limit import SlidingWindowRateLimiter
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    validate_password_strength,
    verify_password,
)


def _settings() -> Settings:
    return Settings(environment="test", jwt_secret=SecretStr("s" * 40))


def test_password_hash_and_verify() -> None:
    h = hash_password("correct horse battery staple")
    assert h.startswith("$argon2id$")
    assert verify_password(h, "correct horse battery staple")
    assert not verify_password(h, "wrong")
    assert not verify_password("not-a-hash", "x")


def test_password_policy() -> None:
    assert validate_password_strength("short")
    assert validate_password_strength("aaaaaaaaaaaaaaa")  # repetitive
    assert validate_password_strength(" leading-space-password")
    assert validate_password_strength("A-reasonable-Passphrase-1") == []


def test_access_token_roundtrip_and_tamper() -> None:
    s = _settings()
    uid = uuid.uuid4()
    token, _ = create_access_token(s, user_id=uid, role="technician", token_version=3)
    claims = decode_access_token(s, token)
    assert claims is not None and claims.user_id == uid and claims.token_version == 3
    assert decode_access_token(s, token[:-2] + ("A" if token[-1] != "A" else "B") * 2) is None
    other = Settings(environment="test", jwt_secret=SecretStr("o" * 40))
    assert decode_access_token(other, token) is None


def test_credential_cipher_roundtrip_hint_and_rotation() -> None:
    k1, k2 = Fernet.generate_key().decode(), Fernet.generate_key().decode()
    old = CredentialCipher(k1)
    ct = old.encrypt("fake-test-gemini-key-1234567890")
    assert "fake-test" not in ct
    rotated = CredentialCipher(f"{k2},{k1}")  # new primary key, old key still decrypts
    assert rotated.decrypt(ct) == "fake-test-gemini-key-1234567890"
    assert CredentialCipher.hint("fake-test-gemini-key-1234567890") == "****7890"
    assert CredentialCipher.hint("short") == "****"
    with pytest.raises(CredentialDecryptionError):
        CredentialCipher(k2).decrypt(ct)
    with pytest.raises(CredentialEncryptionUnavailableError):
        CredentialCipher("").encrypt("x")


def test_log_redaction() -> None:
    register_secret("super-secret-value-123")
    record = logging.LogRecord("t", logging.INFO, "f", 1, "value=super-secret-value-123", None, None)
    record.api_key = "abc"  # type: ignore[attr-defined]
    record.details = {"password": "p", "ok": "fine"}  # type: ignore[attr-defined]
    out = JsonFormatter().format(record)
    assert "super-secret-value-123" not in out
    assert '"api_key": "[REDACTED]"' in out
    assert '"password": "[REDACTED]"' in out and '"ok": "fine"' in out


def test_production_requires_secrets() -> None:
    with pytest.raises(ValueError):
        Settings(environment="production", jwt_secret=SecretStr("short"))
    with pytest.raises(ValueError):
        Settings(environment="production", jwt_secret=SecretStr("x" * 40),
                 credential_encryption_keys=SecretStr(""))


def test_rate_limiter() -> None:
    limiter = SlidingWindowRateLimiter(2, 60)
    assert not limiter.is_limited("k")
    limiter.hit("k")
    limiter.hit("k")
    assert limiter.is_limited("k")
    assert limiter.retry_after("k") > 0
    limiter.reset("k")
    assert not limiter.is_limited("k")
