"""Basic example: query Claude Sonnet using your subscription."""

from claude_cli_auth import ClaudeCliAuth

client = ClaudeCliAuth()

# Check setup first
info = client.check()
print(f"CLI found: {info['cli_found']} ({info['cli_version']})")
print(f"Token: {info['token_type']} (valid: {info['token_valid']})")
print()

# Query Sonnet (routes through CLI proxy)
response = client.query(
    "Explain quantum computing in one sentence.",
    model="claude-sonnet-4-6",
)
print(f"Sonnet: {response}")
