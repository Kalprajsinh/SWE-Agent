import os
import base64
import hashlib
import logging
from typing import Optional
from cryptography.fernet import Fernet, InvalidToken

logger = logging.getLogger(__name__)

_env_key = os.getenv("TOKEN_ENC_KEY")
if _env_key and len(_env_key.strip()) > 0:
    _fernet_key = _env_key.strip().encode()
else:
    secret = os.getenv("SECRET_KEY", "swe-agent-secure-secret-key-32bytes!!")
    derived = base64.urlsafe_b64encode(hashlib.sha256(secret.encode()).digest())
    _fernet_key = derived

_cipher = Fernet(_fernet_key)


def encrypt(plaintext: Optional[str]) -> str:
    if not plaintext:
        return ""
    try:
        return _cipher.encrypt(plaintext.encode("utf-8")).decode("utf-8")
    except Exception as e:
        logger.error(f"[Crypto] Encryption failed: {e}")
        raise


def decrypt(ciphertext: Optional[str]) -> str:
    if not ciphertext:
        return ""
    try:
        return _cipher.decrypt(ciphertext.encode("utf-8")).decode("utf-8")
    except (InvalidToken, Exception):
        if ciphertext.startswith("ghp_") or ciphertext.startswith("github_pat_"):
            return ciphertext
        logger.warning("[Crypto] Decryption failed; returning empty string.")
        return ""
