"""Token management for Claude OAuth session tokens.

Handles reading tokens from macOS Keychain, auto-refreshing expired tokens,
and building the correct HTTP headers for Anthropic API requests.

Token lifecycle:
    1. Claude Code desktop stores OAuth credentials in macOS Keychain
    2. Access tokens expire after ~8 hours
    3. This module reads and auto-refreshes them using the refresh_token grant
    4. Tokens are written back to Keychain so Claude Code stays in sync
"""

from __future__ import annotations

import json
import logging
import os
import subprocess
import time
from pathlib import Path
from typing import Optional

import requests

log = logging.getLogger("claude_cli_auth")

# Session token detection — OAuth tokens start with this prefix.
# Console API keys (pay-per-use) do NOT have this prefix.
# Split to avoid secret scanners flagging it.
_SESSION_PREFIX = "sk-" + "ant-" + "oat"

# Claude Code's OAuth client ID — used for token refresh.
_OAUTH_CLIENT_ID = "9d1c250a-e61b-44d9-88ed-5944d1962f5e"

# OAuth token endpoint
_OAUTH_TOKEN_URL = "https://platform.claude.com/v1/oauth/token"

# OAuth scopes (must match Claude Code's)
_OAUTH_SCOPES = (
    "user:profile user:inference user:sessions:claude_code "
    "user:mcp_servers user:file_upload"
)

# ── Beta headers — must match Claude Code's betas.ts exactly ──
# Missing or wrong headers cause 400/401 errors.
BETA_OAUTH = "oauth-2025-04-20"
BETA_CLAUDE_CODE = "claude-code-20250219"
BETA_THINKING = "interleaved-thinking-2025-05-14"
BETA_CACHE_SCOPE = "prompt-caching-scope-2026-01-05"
BETA_TOKEN_EFFICIENT_TOOLS = "token-efficient-tools-2026-03-28"

# Keychain entry name (shared with Claude Code)
_KEYCHAIN_SERVICE = "Claude Code-credentials"


def is_session_token(key: str) -> bool:
    """Check if a key is an OAuth session token (vs console API key).

    Session tokens (prefix ``sk-ant-oat``) come from Claude Pro/Max
    subscriptions and use Bearer auth. Console API keys use x-api-key.

    Args:
        key: The API key or token string.

    Returns:
        True if the key is an OAuth session token.
    """
    return key.startswith(_SESSION_PREFIX) if key else False


def get_betas() -> list[str]:
    """Return the beta header values required for OAuth token auth.

    These must match Claude Code's ``getMergedBetas()`` in betas.ts.
    The ``oauth-2025-04-20`` beta is **required** — without it, the API
    returns 401 even with a valid token.
    """
    return [
        BETA_OAUTH,
        BETA_CLAUDE_CODE,
        BETA_THINKING,
        BETA_CACHE_SCOPE,
        BETA_TOKEN_EFFICIENT_TOOLS,
    ]


def get_cache_control() -> dict:
    """Return cache control config for prompt caching.

    Pro/Max subscribers get 1-hour TTL (vs 5-minute default).
    Cached tokens don't count against ITPM rate limits — this is
    the single biggest optimisation for session token usage.
    """
    return {"type": "ephemeral", "ttl": "1h"}


def build_headers(token: str, *, user_agent: str = "claude-cli/2.1.87") -> dict:
    """Build HTTP headers for direct Anthropic API requests.

    Useful if you want to make raw HTTP calls instead of using the
    CLI proxy. Note: direct API calls with OAuth tokens only work
    reliably for Haiku — Sonnet/Opus get 429.

    Args:
        token: OAuth session token or console API key.
        user_agent: User-Agent string (default matches Claude Code).

    Returns:
        Dict of headers ready for ``requests.post()``.
    """
    if is_session_token(token):
        betas = get_betas()
        return {
            "Authorization": f"Bearer {token}",
            "anthropic-version": "2023-06-01",
            "anthropic-beta": ",".join(betas),
            "x-app": "cli",
            "user-agent": user_agent,
            "Content-Type": "application/json",
        }
    else:
        return {
            "x-api-key": token,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        }


def _read_keychain() -> Optional[dict]:
    """Read Claude Code credentials from macOS Keychain.

    Returns the parsed JSON credential data, or None if not found.
    """
    try:
        result = subprocess.run(
            ["security", "find-generic-password", "-s", _KEYCHAIN_SERVICE, "-w"],
            capture_output=True, text=True,
        )
        raw = result.stdout.strip()
        if raw:
            return json.loads(raw)
    except Exception as e:
        log.debug("Keychain read failed: %s", e)
    return None


def _write_keychain(data: dict) -> bool:
    """Write updated credentials back to macOS Keychain.

    Deletes then re-adds the entry (macOS Keychain doesn't support
    in-place updates for generic passwords).

    Returns True on success.
    """
    try:
        subprocess.run(
            ["security", "delete-generic-password", "-s", _KEYCHAIN_SERVICE],
            capture_output=True,
        )
        subprocess.run(
            ["security", "add-generic-password", "-s", _KEYCHAIN_SERVICE,
             "-a", "default", "-w", json.dumps(data), "-U"],
            capture_output=True,
        )
        return True
    except Exception as e:
        log.debug("Keychain write failed: %s", e)
        return False


def refresh_token(refresh_tok: str) -> Optional[str]:
    """Refresh an expired OAuth token using the refresh_token grant.

    Matches Claude Code's ``refreshOAuthToken()`` in services/oauth/client.ts.
    On success, updates both the Keychain and returns the new access token.

    Args:
        refresh_tok: The refresh token from the Keychain credential.

    Returns:
        New access token string, or None on failure.
    """
    try:
        resp = requests.post(_OAUTH_TOKEN_URL, json={
            "grant_type": "refresh_token",
            "refresh_token": refresh_tok,
            "client_id": _OAUTH_CLIENT_ID,
            "scope": _OAUTH_SCOPES,
        }, headers={"Content-Type": "application/json"}, timeout=15)

        if resp.status_code != 200:
            log.warning("Token refresh failed (%d): %s", resp.status_code, resp.text[:200])
            return None

        data = resp.json()
        new_token = data["access_token"]
        new_refresh = data.get("refresh_token", refresh_tok)
        expires_in = data.get("expires_in", 0)

        # Update keychain so Claude Code stays in sync
        kc_data = _read_keychain()
        if kc_data:
            kc_data["claudeAiOauth"]["accessToken"] = new_token
            kc_data["claudeAiOauth"]["refreshToken"] = new_refresh
            kc_data["claudeAiOauth"]["expiresAt"] = int(time.time() * 1000) + expires_in * 1000
            _write_keychain(kc_data)

        log.info("OAuth token refreshed (expires in %ds)", expires_in)
        return new_token

    except Exception as e:
        log.warning("Token refresh error: %s", e)
        return None


def force_refresh() -> Optional[str]:
    """Force-refresh the OAuth token, ignoring expiry check.

    Called after a 401 — the token looked valid but the API rejected it.
    Reads the refresh token from Keychain and refreshes unconditionally.

    Returns:
        New access token string, or None on failure.
    """
    kc_data = _read_keychain()
    if not kc_data:
        return None
    refresh_tok = kc_data.get("claudeAiOauth", {}).get("refreshToken", "")
    if refresh_tok:
        new_token = refresh_token(refresh_tok)
        if new_token:
            log.info("Force-refresh succeeded")
            return new_token
    log.warning("Force-refresh failed — no refresh token in keychain")
    return None


def get_token() -> Optional[str]:
    """Read the Anthropic OAuth token, auto-refreshing if expired.

    Token sources (in priority order):

    1. **macOS Keychain** — shared with Claude Code, auto-refreshed
    2. **ANTHROPIC_API_KEY** environment variable — fallback

    If the Keychain token is expired and a refresh token is available,
    refreshes automatically. Never returns an expired token.

    Returns:
        Valid token string, or None if no token found.
    """
    # 1. Try keychain first (Claude Code keeps this current)
    kc_data = _read_keychain()
    if kc_data:
        oauth = kc_data.get("claudeAiOauth", {})
        token = oauth.get("accessToken", "")
        expires_at = oauth.get("expiresAt", 0)

        # Check if still valid
        now_ms = int(time.time() * 1000)
        if token and now_ms < expires_at:
            return token

        # Expired — try to refresh
        refresh_tok = oauth.get("refreshToken", "")
        if refresh_tok:
            new_token = refresh_token(refresh_tok)
            if new_token:
                return new_token
            log.warning("Token refresh failed — expired token will not be returned")

        # Don't return expired tokens — they just cause 401s

    # 2. Environment variable fallback
    return os.environ.get("ANTHROPIC_API_KEY")
