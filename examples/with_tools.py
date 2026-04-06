"""Example: text-based tool calling through the CLI proxy.

Since the CLI doesn't support native function calling, tools are injected
as text in the prompt. The model outputs tool calls in a parseable format:
    [TOOL: name {"arg": "val"}]

You parse these from the response and execute them yourself.
"""

import re
from claude_cli_auth import ClaudeCliAuth

client = ClaudeCliAuth()

# Define your tools
tools = [
    {
        "name": "get_weather",
        "description": "Get current weather for a city",
        "parameters": {"city": "string"},
    },
    {
        "name": "get_time",
        "description": "Get current time in a timezone",
        "parameters": {"timezone": "string"},
    },
]

response = client.query(
    "What's the weather in Tokyo and the current time there?",
    model="claude-sonnet-4-6",
    tools=tools,
)

print(f"Raw response:\n{response}\n")

# Parse tool calls from response
TOOL_RE = re.compile(r'\[\s*TOOL:\s*(\w+)\s*(\{[^}]*\})?\s*\]')
for match in TOOL_RE.finditer(response):
    name = match.group(1)
    args = match.group(2) or "{}"
    print(f"Tool call: {name}({args})")
