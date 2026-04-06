"""Tests for token management."""

import json
import time
from unittest.mock import patch, MagicMock

from claude_cli_auth.token import (
    is_session_token,
    get_betas,
    get_cache_control,
    build_headers,
    get_token,
    refresh_token,
    force_refresh,
    _read_keychain,
    BETA_OAUTH,
)


class TestIsSessionToken:
    def test_valid_session_token(self):
        assert is_session_token("sk-ant-oat01-abc123") is True

    def test_console_api_key(self):
        assert is_session_token("sk-ant-api03-abc123") is False

    def test_empty_string(self):
        assert is_session_token("") is False

    def test_none(self):
        assert is_session_token(None) is False

    def test_random_string(self):
        assert is_session_token("not-a-token") is False


class TestGetBetas:
    def test_returns_list(self):
        betas = get_betas()
        assert isinstance(betas, list)
        assert len(betas) == 5

    def test_includes_oauth_beta(self):
        betas = get_betas()
        assert BETA_OAUTH in betas

    def test_all_strings(self):
        for beta in get_betas():
            assert isinstance(beta, str)
            assert len(beta) > 0


class TestGetCacheControl:
    def test_returns_dict(self):
        cc = get_cache_control()
        assert cc["type"] == "ephemeral"
        assert cc["ttl"] == "1h"


class TestBuildHeaders:
    def test_session_token_headers(self):
        headers = build_headers("sk-ant-oat01-test")
        assert "Authorization" in headers
        assert headers["Authorization"] == "Bearer sk-ant-oat01-test"
        assert "anthropic-beta" in headers
        assert BETA_OAUTH in headers["anthropic-beta"]
        assert headers["x-app"] == "cli"

    def test_api_key_headers(self):
        headers = build_headers("sk-ant-api03-test")
        assert "x-api-key" in headers
        assert headers["x-api-key"] == "sk-ant-api03-test"
        assert "anthropic-beta" not in headers

    def test_custom_user_agent(self):
        headers = build_headers("sk-ant-oat01-test", user_agent="my-app/1.0")
        assert headers["user-agent"] == "my-app/1.0"


class TestGetToken:
    @patch("claude_cli_auth.token._read_keychain")
    def test_returns_valid_token_from_keychain(self, mock_kc):
        mock_kc.return_value = {
            "claudeAiOauth": {
                "accessToken": "sk-ant-oat01-valid",
                "expiresAt": int(time.time() * 1000) + 3600_000,
            }
        }
        assert get_token() == "sk-ant-oat01-valid"

    @patch("claude_cli_auth.token._read_keychain")
    def test_does_not_return_expired_token(self, mock_kc):
        mock_kc.return_value = {
            "claudeAiOauth": {
                "accessToken": "sk-ant-oat01-expired",
                "refreshToken": "",
                "expiresAt": 1000,
            }
        }
        with patch.dict("os.environ", {}, clear=True):
            assert get_token() is None

    @patch("claude_cli_auth.token._read_keychain")
    def test_refreshes_expired_token(self, mock_kc):
        mock_kc.return_value = {
            "claudeAiOauth": {
                "accessToken": "sk-ant-oat01-expired",
                "refreshToken": "rt-test",
                "expiresAt": 1000,
            }
        }
        with patch("claude_cli_auth.token.refresh_token", return_value="sk-ant-oat01-new"):
            assert get_token() == "sk-ant-oat01-new"

    @patch("claude_cli_auth.token._read_keychain", return_value=None)
    def test_falls_back_to_env_var(self, mock_kc):
        with patch.dict("os.environ", {"ANTHROPIC_API_KEY": "sk-test-key"}):
            assert get_token() == "sk-test-key"

    @patch("claude_cli_auth.token._read_keychain", return_value=None)
    def test_returns_none_when_nothing_found(self, mock_kc):
        with patch.dict("os.environ", {}, clear=True):
            assert get_token() is None


class TestRefreshToken:
    @patch("claude_cli_auth.token._read_keychain", return_value=None)
    @patch("claude_cli_auth.token.requests.post")
    def test_successful_refresh(self, mock_post, mock_kc):
        mock_post.return_value = MagicMock(
            status_code=200,
            json=lambda: {
                "access_token": "sk-ant-oat01-refreshed",
                "refresh_token": "rt-new",
                "expires_in": 28800,
            },
        )
        result = refresh_token("rt-old")
        assert result == "sk-ant-oat01-refreshed"

    @patch("claude_cli_auth.token.requests.post")
    def test_failed_refresh_returns_none(self, mock_post):
        mock_post.return_value = MagicMock(
            status_code=401,
            text="invalid refresh token",
        )
        assert refresh_token("rt-bad") is None

    @patch("claude_cli_auth.token.requests.post", side_effect=Exception("network error"))
    def test_network_error_returns_none(self, mock_post):
        assert refresh_token("rt-test") is None


class TestForceRefresh:
    @patch("claude_cli_auth.token._read_keychain")
    @patch("claude_cli_auth.token.refresh_token", return_value="sk-ant-oat01-force-new")
    def test_force_refresh_success(self, mock_refresh, mock_kc):
        mock_kc.return_value = {
            "claudeAiOauth": {"refreshToken": "rt-test"}
        }
        assert force_refresh() == "sk-ant-oat01-force-new"

    @patch("claude_cli_auth.token._read_keychain", return_value=None)
    def test_no_keychain_returns_none(self, mock_kc):
        assert force_refresh() is None
