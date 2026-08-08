"""
BYOK — Encrypted Secrets Vault (apps/api/core/secrets.py)

AES-GCM encryption for API keys and secrets.
Uses HKDF to derive encryption key from MASTER_KEY.
Rotation-ready with version tracking.
"""
from __future__ import annotations

import base64
import logging
import os
from typing import Tuple

logger = logging.getLogger(__name__)

_VERSION = 1


def _get_master_key_bytes() -> bytes:
    """Get master key from environment."""
    mk = os.getenv("MASTER_KEY", "")
    if not mk:
        raise RuntimeError(
            "MASTER_KEY not set. Generate one with: "
            "python -c \"import base64, os; print(base64.b64encode(os.urandom(32)).decode())\""
        )
    try:
        return base64.b64decode(mk)
    except Exception:
        # Allow raw 32 bytes hex as fallback
        if len(mk) == 64:
            try:
                return bytes.fromhex(mk)
            except ValueError:
                pass
        raise RuntimeError("MASTER_KEY must be base64-encoded 32 bytes or 64-char hex")


def _derive_key() -> bytes:
    """Derive AES key from master key using HKDF."""
    try:
        from cryptography.hazmat.primitives.kdf.hkdf import HKDF
        from cryptography.hazmat.primitives import hashes
        hkdf = HKDF(algorithm=hashes.SHA256(), length=32, salt=b"secrets-v1", info=b"ai-secrets")
        return hkdf.derive(_get_master_key_bytes())
    except ImportError:
        # Fallback: direct SHA-256 of master key (less secure, but works without cryptography)
        import hashlib
        logger.warning("cryptography not installed — using SHA-256 fallback for key derivation")
        return hashlib.sha256(_get_master_key_bytes() + b"secrets-v1-ai-secrets").digest()


def seal_secret(plaintext: str) -> Tuple[bytes, bytes, int]:
    """Encrypt a secret string.

    Returns (ciphertext, iv, version).
    """
    key = _derive_key()
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        aes = AESGCM(key)
        iv = os.urandom(12)
        ct = aes.encrypt(iv, plaintext.encode("utf-8"), None)
        return ct, iv, _VERSION
    except ImportError:
        # Fallback: XOR with key (NOT SECURE — install cryptography for production)
        logger.warning("cryptography not installed — using XOR fallback (NOT SECURE)")
        import hashlib
        iv = os.urandom(12)
        key_stream = hashlib.sha256(key + iv).digest()
        pt_bytes = plaintext.encode("utf-8")
        ct = bytes(p ^ key_stream[i % len(key_stream)] for i, p in enumerate(pt_bytes))
        return ct, iv, _VERSION


def unseal_secret(ciphertext: bytes, iv: bytes, version: int) -> str:
    """Decrypt a secret.

    Args:
        ciphertext: Encrypted bytes
        iv: Initialization vector (12 bytes)
        version: Encryption version

    Returns:
        Decrypted plaintext string
    """
    if version != _VERSION:
        raise RuntimeError(f"Unsupported secret version: {version}")

    key = _derive_key()
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        aes = AESGCM(key)
        pt = aes.decrypt(iv, ciphertext, None)
        return pt.decode("utf-8")
    except ImportError:
        # Fallback: XOR
        import hashlib
        key_stream = hashlib.sha256(key + iv).digest()
        pt = bytes(c ^ key_stream[i % len(key_stream)] for i, c in enumerate(ciphertext))
        return pt.decode("utf-8")


def generate_master_key() -> str:
    """Generate a new base64-encoded master key."""
    return base64.b64encode(os.urandom(32)).decode()
