"""Tests for the CLI proxy client."""

import json
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest

from claude_cli_auth.client import ClaudeCliAuth, find_cli
from claude_cli_auth.exceptions import (
    ClaudeCliNotFound,
    CliExecutionError,
    CliTimeoutError,
    AuthError,
)


class TestFindCli:
    @patch("claude_cli_auth.client.Path.home")
    def test_finds_cli_on_macos(self, mock_home, tmp_path):
        mock_home.return_value = tmp_path
        # Create fake CLI binary
        cli_dir = tmp_path / "Library" / "Application Support" / "Claude" / "claude-code" / "2.1.87" / "claude.app" / "Contents" / "MacOS"
        cli_dir.mkdir(parents=True)
        cli_path = cli_dir / "claude"
        cli_path.touch()

        result = find_cli()
        assert result == cli_path

    @patch("claude_cli_auth.client.Path.home")
    def test_picks_newest_version(self, mock_home, tmp_path):
        mock_home.return_value = tmp_path
        base = tmp_path / "Library" / "Application Support" / "Claude" / "claude-code"

        # Create two versions
        for ver in ["2.1.86", "2.1.87"]:
            d = base / ver / "claude.app" / "Contents" / "MacOS"
            d.mkdir(parents=True)
            (d / "claude").touch()

        result = find_cli()
        assert "2.1.87" in str(result)

    @patch("claude_cli_auth.client.Path.home")
    def test_returns_none_when_not_found(self, mock_home, tmp_path):
        mock_home.return_value = tmp_path
        assert find_cli() is None


class TestClaudeCliAuth:
    def test_raises_when_cli_not_found(self):
        with patch("claude_cli_auth.client.find_cli", return_value=None):
            client = ClaudeCliAuth()
            with pytest.raises(ClaudeCliNotFound):
                client.query("test")

    @patch("claude_cli_auth.client.subprocess.run")
    def test_successful_query(self, mock_run, tmp_path):
        cli = tmp_path / "claude"
        cli.touch()
        mock_run.return_value = MagicMock(
            returncode=0,
            stdout=json.dumps({"result": "Hello!", "is_error": False}),
            stderr="",
        )

        client = ClaudeCliAuth(cli_path=cli)
        result = client.query("Hello")
        assert result == "Hello!"

    @patch("claude_cli_auth.client.subprocess.run")
    def test_passes_model_to_cli(self, mock_run, tmp_path):
        cli = tmp_path / "claude"
        cli.touch()
        mock_run.return_value = MagicMock(
            returncode=0,
            stdout=json.dumps({"result": "ok", "is_error": False}),
            stderr="",
        )

        client = ClaudeCliAuth(cli_path=cli)
        client.query("test", model="claude-opus-4-6")

        args = mock_run.call_args[0][0]
        assert "--model" in args
        model_idx = args.index("--model")
        assert args[model_idx + 1] == "claude-opus-4-6"

    @patch("claude_cli_auth.client.subprocess.run")
    def test_includes_system_prompt(self, mock_run, tmp_path):
        cli = tmp_path / "claude"
        cli.touch()
        mock_run.return_value = MagicMock(
            returncode=0,
            stdout=json.dumps({"result": "ok", "is_error": False}),
            stderr="",
        )

        client = ClaudeCliAuth(cli_path=cli)
        client.query("test", system="You are a pirate")

        prompt_arg = mock_run.call_args[0][0][-1]  # last arg is -p value
        assert "You are a pirate" in prompt_arg

    @patch("claude_cli_auth.client.subprocess.run")
    def test_includes_tools(self, mock_run, tmp_path):
        cli = tmp_path / "claude"
        cli.touch()
        mock_run.return_value = MagicMock(
            returncode=0,
            stdout=json.dumps({"result": "ok", "is_error": False}),
            stderr="",
        )

        tools = [{"name": "weather", "description": "Get weather", "parameters": {"city": "string"}}]
        client = ClaudeCliAuth(cli_path=cli)
        client.query("test", tools=tools)

        prompt_arg = mock_run.call_args[0][0][-1]
        assert "[TOOL: weather" in prompt_arg

    @patch("claude_cli_auth.client.subprocess.run")
    def test_cli_error_raises(self, mock_run, tmp_path):
        cli = tmp_path / "claude"
        cli.touch()
        mock_run.return_value = MagicMock(
            returncode=1,
            stdout="",
            stderr="Something broke",
        )

        client = ClaudeCliAuth(cli_path=cli)
        with pytest.raises(CliExecutionError):
            client.query("test")

    @patch("claude_cli_auth.client.subprocess.run")
    def test_auth_error_raises(self, mock_run, tmp_path):
        cli = tmp_path / "claude"
        cli.touch()
        mock_run.return_value = MagicMock(
            returncode=1,
            stdout="",
            stderr="401 auth error",
        )

        client = ClaudeCliAuth(cli_path=cli)
        with pytest.raises(AuthError):
            client.query("test")

    @patch("claude_cli_auth.client.subprocess.run", side_effect=__import__("subprocess").TimeoutExpired("claude", 90))
    def test_timeout_raises(self, mock_run, tmp_path):
        cli = tmp_path / "claude"
        cli.touch()

        client = ClaudeCliAuth(cli_path=cli)
        with pytest.raises(CliTimeoutError):
            client.query("test")

    @patch("claude_cli_auth.client.subprocess.run")
    def test_is_error_response_raises(self, mock_run, tmp_path):
        cli = tmp_path / "claude"
        cli.touch()
        mock_run.return_value = MagicMock(
            returncode=0,
            stdout=json.dumps({"result": "bad thing", "is_error": True}),
            stderr="",
        )

        client = ClaudeCliAuth(cli_path=cli)
        with pytest.raises(CliExecutionError, match="bad thing"):
            client.query("test")

    def test_check_when_available(self, tmp_path):
        cli = tmp_path / "Library" / "Application Support" / "Claude" / "claude-code" / "2.1.87" / "claude.app" / "Contents" / "MacOS"
        cli.mkdir(parents=True)
        (cli / "claude").touch()

        with patch("claude_cli_auth.client.find_cli", return_value=cli / "claude"), \
             patch("claude_cli_auth.token.get_token", return_value="sk-ant-oat01-test"):
            client = ClaudeCliAuth()
            info = client.check()
            assert info["cli_found"] is True
            assert info["token_found"] is True
            assert info["token_type"] == "session"

    def test_check_when_unavailable(self):
        with patch("claude_cli_auth.client.find_cli", return_value=None), \
             patch("claude_cli_auth.client.get_token", return_value=None):
            client = ClaudeCliAuth()
            info = client.check()
            assert info["cli_found"] is False
            assert info["token_found"] is False
