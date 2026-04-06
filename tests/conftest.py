"""Test fixtures for claude-cli-auth."""

import json
import pytest


@pytest.fixture
def valid_keychain_data():
    """Keychain credential data with a valid (non-expired) token."""
    import time
    return json.dumps({
        "claudeAiOauth": {
            "accessToken": "sk-ant-oat01-test-valid-token",
            "refreshToken": "rt-test-refresh-token",
            "expiresAt": int(time.time() * 1000) + 3600_000,  # 1 hour from now
        }
    })


@pytest.fixture
def expired_keychain_data():
    """Keychain credential data with an expired token."""
    return json.dumps({
        "claudeAiOauth": {
            "accessToken": "sk-ant-oat01-test-expired-token",
            "refreshToken": "rt-test-refresh-token",
            "expiresAt": 1000,  # long ago
        }
    })


@pytest.fixture
def cli_success_response():
    """Successful CLI JSON response."""
    return json.dumps({
        "result": "The answer is 4.",
        "is_error": False,
    })


@pytest.fixture
def cli_error_response():
    """Error CLI JSON response."""
    return json.dumps({
        "result": "Something went wrong",
        "is_error": True,
    })
