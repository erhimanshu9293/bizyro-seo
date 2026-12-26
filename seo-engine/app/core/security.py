"""Security, credential encryption at rest, and tenant context helpers."""

from __future__ import annotations

import base64
import hashlib

from cryptography.fernet import Fernet

from app.core.config import settings


def _get_fernet() -> Fernet:
    """Return a Fernet cipher derived from CREDENTIAL_ENCRYPTION_KEY or SEO_ENGINE_API_KEY."""
    raw_key = settings.CREDENTIAL_ENCRYPTION_KEY.strip()
    if raw_key:
        try:
            return Fernet(raw_key.encode("utf-8"))
        except Exception:
            digest = hashlib.sha256(raw_key.encode("utf-8")).digest()
            return Fernet(base64.urlsafe_b64encode(digest))

    digest = hashlib.sha256(settings.SEO_ENGINE_API_KEY.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_secret(plaintext: str) -> str:
    """Encrypt an OAuth token or secret for storage at rest."""
    return _get_fernet().encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_secret(ciphertext: str) -> str:
    """Decrypt an encrypted OAuth token or secret."""
    return _get_fernet().decrypt(ciphertext.encode("utf-8")).decode("utf-8")
