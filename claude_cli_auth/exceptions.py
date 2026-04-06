"""Exceptions for claude-cli-auth."""


class ClaudeCliAuthError(Exception):
    """Base exception for claude-cli-auth."""


class ClaudeCliNotFound(ClaudeCliAuthError):
    """Claude Code CLI binary not found.

    Claude Code desktop app must be installed and you must have logged in
    at least once with `claude /login`.
    """


class TokenNotFound(ClaudeCliAuthError):
    """No valid authentication token found.

    Ensure you've logged into Claude Code (`claude /login`) and have an
    active Pro or Max subscription.
    """


class TokenExpired(ClaudeCliAuthError):
    """OAuth token expired and refresh failed.

    Try running `claude /login` in your terminal to refresh your session.
    """


class AuthError(ClaudeCliAuthError):
    """Authentication rejected by Anthropic API (401).

    The token was sent but the API rejected it. This usually means:
    - Token was revoked or expired between check and use
    - Anthropic changed their auth requirements
    - You're hitting a model that requires different auth
    """


class CliExecutionError(ClaudeCliAuthError):
    """Claude CLI binary returned an error."""

    def __init__(self, message: str, returncode: int = -1, stderr: str = ""):
        super().__init__(message)
        self.returncode = returncode
        self.stderr = stderr


class CliTimeoutError(ClaudeCliAuthError):
    """Claude CLI binary timed out."""

    def __init__(self, timeout: int):
        super().__init__(f"Claude CLI timed out after {timeout}s")
        self.timeout = timeout
