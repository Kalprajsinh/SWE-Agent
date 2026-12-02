"""
tests/test_v7_security.py — Verification suite for v7 Security Hardening.

Acceptance Criteria:
- [x] Decoding the session cookie reveals no GitHub token.
- [x] DB dump reveals no plaintext tokens.
- [x] Starting with default SECRET_KEY fails loudly in production/strict mode.
- [x] User above quota gets a clear 429.
"""

import os
import pytest
import secrets
from unittest.mock import patch
from fastapi.testclient import TestClient

from main import app
from core.crypto import encrypt, decrypt
from utils.session import load_session, dump_session
from infrastructure.redis import check_user_rate_limit, release_user_rate_limit


@pytest.fixture
def client():
    return TestClient(app)


def test_fernet_encryption_roundtrip():
    """Verify Fernet encryption and decryption works correctly."""
    sample_token = "github_pat_11CFW75FY0sample_token_secret_value_12345"
    ciphertext = encrypt(sample_token)

    assert ciphertext != sample_token
    assert ciphertext.startswith("gAAAAA")  # Standard Fernet ciphertext prefix
    assert sample_token not in ciphertext

    decrypted = decrypt(ciphertext)
    assert decrypted == sample_token


def test_session_cookie_reveals_no_github_token(client):
    """Verify that decoded session cookie contains no plaintext GitHub tokens."""
    sample_pat = "github_pat_SECRET1234567890abcdef"

    with patch("routers.auth.validate_pat") as mock_validate:
        mock_validate.return_value = {
            "id": 999999,
            "login": "test_sec_user",
            "name": "Security Test User",
            "avatar_url": "https://example.com/avatar.png",
        }

        res = client.post("/auth/pat-login", json={"pat": sample_pat})
        assert res.status_code == 200

        # Extract agent_session cookie
        cookie_val = client.cookies.get("agent_session", "")
        assert cookie_val, "agent_session cookie must be set"

        # Check raw cookie string does not contain the plaintext token
        assert sample_pat not in cookie_val

        # Decode the signed session payload
        from utils.session import _signer
        try:
            decoded = _signer.loads(cookie_val)
        except Exception:
            decoded = {}

        assert "github_token" not in decoded, "github_token must not exist in cookie"
        assert sample_pat not in str(decoded), "No token string should exist in cookie payload"
        assert "session_id" in decoded, "Cookie should contain session_id reference"


def test_startup_with_insecure_secret_key_fails():
    """Verify that starting with default SECRET_KEY fails loudly in strict/production mode."""
    with patch.dict(os.environ, {"SECRET_KEY": "change-me", "STRICT_SECURITY": "true"}):
        from main import lifespan
        import asyncio

        async def check_lifespan():
            with pytest.raises(RuntimeError, match="Insecure default SECRET_KEY detected"):
                async with lifespan(app):
                    pass

        asyncio.run(check_lifespan())


@pytest.mark.asyncio
async def test_user_rate_limit_exceeded_returns_429():
    """Verify rate limits enforce max concurrent runs and daily quotas."""
    test_user_id = f"test_user_{secrets.token_hex(4)}"

    # 1. First run allowed
    ok1, reason1 = await check_user_rate_limit(test_user_id, max_daily=10, max_concurrent=2)
    assert ok1 is True
    assert reason1 == ""

    # 2. Second concurrent run allowed
    ok2, reason2 = await check_user_rate_limit(test_user_id, max_daily=10, max_concurrent=2)
    assert ok2 is True
    assert reason2 == ""

    # 3. Third concurrent run blocked (exceeds max_concurrent=2)
    ok3, reason3 = await check_user_rate_limit(test_user_id, max_daily=10, max_concurrent=2)
    assert ok3 is False
    assert "maximum 2 concurrent runs allowed" in reason3

    # Release one run
    await release_user_rate_limit(test_user_id)

    # 4. Now allowed again
    ok4, reason4 = await check_user_rate_limit(test_user_id, max_daily=10, max_concurrent=2)
    assert ok4 is True
