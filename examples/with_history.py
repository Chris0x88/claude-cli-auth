"""Example: multi-turn conversation with system prompt."""

from claude_cli_auth import ClaudeCliAuth

client = ClaudeCliAuth()

# System prompt sets the persona
system = "You are a concise Python tutor. Keep answers under 3 sentences."

# Simulate a conversation
history = []

questions = [
    "What is a list comprehension?",
    "Show me an example with filtering.",
    "How does it compare to a for loop for performance?",
]

for q in questions:
    print(f"User: {q}")

    response = client.query(
        q,
        model="claude-sonnet-4-6",
        system=system,
        history=history,
    )
    print(f"Claude: {response}\n")

    # Build up history for next turn
    history.append({"role": "user", "content": q})
    history.append({"role": "assistant", "content": response})
