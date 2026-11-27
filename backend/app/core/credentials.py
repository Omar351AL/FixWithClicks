"""Encryption at rest for provider credentials (API keys).

Uses Fernet (AES-128-CBC + HMAC-SHA256) from ``cryptography`` with a deployment-managed
key list (``FWC_CREDENTIAL_ENCRYPTION_KEYS``). The first key encrypts; every key can
decrypt, which allows rotation. Plaintext credentials are never returned by the API:
only a masked hint such as ``****a1B2``.
"""

from __future__ import annotations

from cryptography.fernet import Fernet, InvalidToken, MultiFernet

from app.core.logging import register_secret


class CredentialEncryptionUnavailableError(RuntimeError):
    """No encryption key is configured, so credentials cannot be stored."""


class CredentialDecryptionError(RuntimeError):
    """Stored ciphertext could not be decrypted with the configured keys."""


class CredentialCipher:
    def __init__(self, key_list: str) -> None:
        keys = [k.strip() for k in key_list.split(",") if k.strip()]
        self._fernet = MultiFernet([Fernet(k.encode()) for k in keys]) if keys else None

    @property
    def available(self) -> bool:
        return self._fernet is not None

    def encrypt(self, plaintext: str) -> str:
        if self._fernet is None:
            raise CredentialEncryptionUnavailableError(
                "FWC_CREDENTIAL_ENCRYPTION_KEYS is not configured; refusing to store credentials"
            )
        return self._fernet.encrypt(plaintext.encode("utf-8")).decode("ascii")

    def decrypt(self, ciphertext: str) -> str:
        if self._fernet is None:
            raise CredentialEncryptionUnavailableError("No credential encryption key configured")
        try:
            value = self._fernet.decrypt(ciphertext.encode("ascii")).decode("utf-8")
        except InvalidToken as exc:
            raise CredentialDecryptionError("Stored credential could not be decrypted") from exc
        register_secret(value)
        return value

    @staticmethod
    def hint(plaintext: str) -> str:
        tail = plaintext[-4:] if len(plaintext) >= 12 else ""
        return f"****{tail}"

    @staticmethod
    def generate_key() -> str:
        return Fernet.generate_key().decode("ascii")
