"""The AI's commands in the chat: one line, marked when something was left out."""
from gcpanel.claude_run import tool_summary


def test_command_line():
    assert tool_summary("Bash", {"command": "ls -la\n"}) == "$ ls -la"
    assert tool_summary("Bash", {"command": "cd x\nls"}) == "$ cd x …"
    assert tool_summary("Bash", {"command": "a" * 200}) == "$ " + "a" * 160 + " …"
    assert tool_summary("Bash", {}) == "$ "
