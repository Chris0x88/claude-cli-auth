"""Claude CLI Auth client — use your Claude subscription programmatically.

Routes Sonnet/Opus calls through the Claude Code CLI binary (the only path
that works with OAuth subscription tokens). Haiku can optionally use the
Python SDK directly.
"""

from __future__ import annotations

import json
import logging
import subprocess
from pathlib import Path
from typing import Any, Optional

from .exceptions import (
    AuthError,
    ClaudeCliNotFound,
    CliExecutionError,
    CliTimeoutError,
)
from .token import get_token, is_session_token

log = logging.getLogger("claude_cli_auth")

# Default model for queries
DEFAULT_MODEL = "claude-sonnet-4-6"

# Models that work via Python SDK (free tier, no 429)
_SDK_SAFE_MODELS = {"claude-haiku-4-5"}


def find_cli() -> Optional[Path]:
    """Find the Claude Code CLI binary on this machine.

    Searches the standard installation path and returns the newest
    version found. Handles Claude Code version upgrades automatically.

    **macOS path:**
    ``~/Library/Application Support/Claude/claude-code/{version}/claude.app/Contents/MacOS/claude``

    Returns:
        Path to the CLI binary, or None if not found.
    """
    # macOS path
    base = Path.home() / "Library" / "Application Support" / "Claude" / "claude-code"
    if base.exists():
        candidates = []
        for version_dir in base.iterdir():
            if not version_dir.is_dir() or version_dir.name.startswith("."):
                continue
            cli = version_dir / "claude.app" / "Contents" / "MacOS" / "claude"
            if cli.exists():
                candidates.append(cli)
        if candidates:
            # Sort by version directory name, pick newest
            candidates.sort(key=lambda p: p.parent.parent.parent.name)
            return candidates[-1]

    # Linux path (Claude Code installed via npm/npx)
    for p in [
        Path.home() / ".claude" / "local" / "claude",
        Path("/usr/local/bin/claude"),
        Path.home() / ".npm" / "_npx" / "claude",
    ]:
        if p.exists():
            return p

    return None


class ClaudeCliAuth:
    """Client that proxies Claude API calls through the CLI binary.

    This is the core of the package. It solves the problem where:
    - The Agent SDK returns **401** for OAuth tokens (not supported)
    - The Python SDK returns **429** for Sonnet/Opus with OAuth tokens
    - The CLI binary works perfectly (it IS Claude Code)

    Example::

        from claude_cli_auth import ClaudeCliAuth

        client = ClaudeCliAuth()
        response = client.query("What is 2+2?")
        print(response)

    Args:
        timeout: Max seconds to wait for CLI response. Default 90.
        cli_path: Override CLI binary path (auto-detected if None).
    """

    def __init__(self, *, timeout: int = 90, cli_path: Optional[Path] = None):
        self.timeout = timeout
        self._cli_path = cli_path

    @property
    def cli_path(self) -> Path:
        """Resolved path to the Claude CLI binary.

        Raises:
            ClaudeCliNotFound: If the binary can't be found.
        """
        if self._cli_path is None:
            found = find_cli()
            if not found:
                raise ClaudeCliNotFound(
                    "Claude Code CLI binary not found. "
                    "Install Claude Code from https://claude.ai/code and run `claude /login`."
                )
            self._cli_path = found
        return self._cli_path

    def query(
        self,
        prompt: str,
        *,
        model: str = DEFAULT_MODEL,
        system: Optional[str] = None,
        history: Optional[list[dict[str, str]]] = None,
        tools: Optional[list[dict[str, Any]]] = None,
        timeout: Optional[int] = None,
    ) -> str:
        """Send a prompt to Claude and get a response.

        For Sonnet/Opus: routes through the CLI binary (OAuth works).
        For Haiku: can optionally use the Python SDK directly.

        Args:
            prompt: The user message to send.
            model: Model name (e.g. ``claude-sonnet-4-6``, ``claude-opus-4-6``).
            system: Optional system prompt.
            history: Optional conversation history as list of
                ``{"role": "user"|"assistant", "content": "..."}``.
            tools: Optional tool definitions for text-based tool calling.
                Each tool is a dict with ``name``, ``description``, and
                optional ``parameters`` (dict of param_name -> type_string).
            timeout: Override default timeout for this call.

        Returns:
            The model's text response.

        Raises:
            ClaudeCliNotFound: CLI binary not found.
            CliExecutionError: CLI returned an error.
            CliTimeoutError: CLI didn't respond in time.
            AuthError: Authentication was rejected.
        """
        effective_timeout = timeout or self.timeout

        # Build the full prompt
        full_prompt = self._build_prompt(prompt, system=system, history=history, tools=tools)

        try:
            result = subprocess.run(
                [str(self.cli_path), "--model", model, "--output-format", "json",
                 "-p", full_prompt],
                capture_output=True, text=True, timeout=effective_timeout,
            )
        except subprocess.TimeoutExpired:
            raise CliTimeoutError(effective_timeout)

        if result.returncode != 0:
            stderr = result.stderr[:500] if result.stderr else ""
            if "401" in stderr or "auth" in stderr.lower():
                raise AuthError(
                    f"CLI auth failed (rc={result.returncode}): {stderr[:200]}. "
                    "Try `claude /login` to refresh your session."
                )
            raise CliExecutionError(
                f"CLI failed (rc={result.returncode}): {stderr[:200]}",
                returncode=result.returncode,
                stderr=stderr,
            )

        try:
            data = json.loads(result.stdout)
        except json.JSONDecodeError:
            raise CliExecutionError(
                f"CLI returned invalid JSON: {result.stdout[:200]}",
                returncode=result.returncode,
            )

        if data.get("is_error"):
            error_msg = data.get("result", "Unknown CLI error")
            raise CliExecutionError(error_msg, returncode=result.returncode)

        return data.get("result", "")

    def _build_prompt(
        self,
        prompt: str,
        *,
        system: Optional[str] = None,
        history: Optional[list[dict[str, str]]] = None,
        tools: Optional[list[dict[str, Any]]] = None,
    ) -> str:
        """Build the full prompt string with context, tools, and history."""
        parts = []

        if system:
            parts.append(system.strip()[:3000])
            parts.append("")

        if tools:
            tool_lines = [
                "## AVAILABLE TOOLS",
                'To invoke a tool, output: [TOOL: name {"arg": "val"}]',
                "",
            ]
            for t in tools:
                name = t.get("name", "")
                desc = t.get("description", "")[:150]
                params = t.get("parameters", {})
                if params:
                    param_str = ", ".join(
                        f'"{k}": {v}' for k, v in params.items()
                    )
                    tool_lines.append(f"  - [TOOL: {name} {{{param_str}}}] -- {desc}")
                else:
                    tool_lines.append(f"  - [TOOL: {name}] -- {desc}")
            parts.append("\n".join(tool_lines))
            parts.append("")

        if history:
            for msg in history[-6:]:
                role = msg.get("role", "user")
                content = msg.get("content", "")
                if content and len(content) < 500:
                    parts.append(f"[{role}]: {content}")
            parts.append("")

        parts.append(prompt)
        return "\n".join(parts)

    def check(self) -> dict[str, Any]:
        """Check if the system is properly configured.

        Returns a dict with status information::

            {
                "cli_found": True,
                "cli_path": "/path/to/claude",
                "cli_version": "2.1.87",
                "token_found": True,
                "token_type": "session",  # or "api_key"
                "token_valid": True,      # not expired
            }
        """
        info: dict[str, Any] = {
            "cli_found": False,
            "cli_path": None,
            "cli_version": None,
            "token_found": False,
            "token_type": None,
            "token_valid": False,
        }

        # Check CLI
        cli = find_cli()
        if cli:
            info["cli_found"] = True
            info["cli_path"] = str(cli)
            # Extract version from path
            try:
                info["cli_version"] = cli.parent.parent.parent.name
            except Exception:
                pass

        # Check token
        token = get_token()
        if token:
            info["token_found"] = True
            info["token_type"] = "session" if is_session_token(token) else "api_key"
            info["token_valid"] = True  # get_token() only returns valid tokens

        return info
