"""claude-cli-auth: Use your Claude subscription programmatically.

Proxies API calls through the Claude Code CLI binary, which is the only
reliable way to use Claude Pro/Max OAuth tokens for Sonnet and Opus models.

Quick start::

    from claude_cli_auth import ClaudeCliAuth

    client = ClaudeCliAuth()
    print(client.query("What is 2+2?", model="claude-sonnet-4-6"))

Why this exists:
    - The Agent SDK returns 401 for OAuth tokens (not supported)
    - The Python SDK returns 429 for Sonnet/Opus with OAuth tokens
    - Only the Claude Code CLI binary works for premium models
    - This package wraps that binary with a clean Python API

Prerequisites:
    - Claude Code desktop app installed (https://claude.ai/code)
    - Logged in with `claude /login` (Pro or Max subscription)
"""

__version__ = "0.1.0"

from .client import ClaudeCliAuth, find_cli
from .exceptions import (
    AuthError,
    ClaudeCliAuthError,
    ClaudeCliNotFound,
    CliExecutionError,
    CliTimeoutError,
    TokenExpired,
    TokenNotFound,
)
from .token import (
    build_headers,
    force_refresh,
    get_betas,
    get_cache_control,
    get_token,
    is_session_token,
    refresh_token,
)

__all__ = [
    # Client
    "ClaudeCliAuth",
    "find_cli",
    # Token management
    "get_token",
    "refresh_token",
    "force_refresh",
    "is_session_token",
    "build_headers",
    "get_betas",
    "get_cache_control",
    # Exceptions
    "ClaudeCliAuthError",
    "ClaudeCliNotFound",
    "TokenNotFound",
    "TokenExpired",
    "AuthError",
    "CliExecutionError",
    "CliTimeoutError",
]
