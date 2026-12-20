"""Tokens, context and quota from what the CLIs report (usage.py), with the shapes seen 20 Dec 2026."""
import json
import os

from gcpanel import usage


def test_claude_events(tmp_path, monkeypatch):
    monkeypatch.setattr(usage, "CLAUDE_SETTINGS", str(tmp_path / "none.json"))
    monkeypatch.delenv("CLAUDE_CODE_AUTO_COMPACT_WINDOW", raising=False)
    u = usage.new()
    for ev in (
        {"type": "rate_limit_event", "rate_limit_info": {"unifiedWindows": {
            "five_hour": {"utilization": 0.61, "resetsAt": 1797805200}, "seven_day": {"utilization": 0.8, "resetsAt": 1}}}},
        {"type": "assistant", "message": {"usage": {"input_tokens": 2, "cache_creation_input_tokens": 100,
                                                    "cache_read_input_tokens": 900, "output_tokens": 8}}},
        {"type": "assistant", "parent_tool_use_id": "x", "message": {"usage": {"input_tokens": 99999}}},   # a subagent
        {"type": "result", "modelUsage": {
            "big": {"inputTokens": 10, "cacheReadInputTokens": 900, "cacheCreationInputTokens": 100, "outputTokens": 8,
                    "contextWindow": 1000000},
            "small": {"inputTokens": 50, "outputTokens": 5, "contextWindow": 200000}}},
    ):
        usage.claude_event(u, ev)
    assert u["context"] == 1010 and u["window"] == 400000   # auto on a 1M model
    assert (u["input"], u["output"]) == (1060, 13)
    assert [(l["window"], l["used"]) for l in u["limits"]] == [("five_hour", 0.61), ("seven_day", 0.8)]


def test_codex_turn_and_session_file(tmp_path):
    u = usage.new()
    usage.codex_turn(u, {"type": "turn.completed", "usage": {"input_tokens": 500, "cached_input_tokens": 400,
                                                             "output_tokens": 20}})
    d = tmp_path / "sessions" / "2026" / "12" / "20"
    os.makedirs(d)
    line = {"type": "event_msg", "payload": {"type": "token_count", "info": {
        "last_token_usage": {"input_tokens": 13330, "output_tokens": 16}, "model_context_window": 258400},
        "rate_limits": {"primary": {"used_percent": 12.0, "window_minutes": 300, "resets_at": 5},
                        "secondary": {"used_percent": 40.0, "window_minutes": 10080, "resets_at": 6}}}}
    (d / "rollout-2026-12-20T10-00-00-abc-123.jsonl").write_text('{"type":"x"}\n' + json.dumps(line) + "\n")
    usage.codex_after(u, "abc-123", home=str(tmp_path))
    assert (u["input"], u["output"], u["context"], u["window"]) == (500, 20, 13346, 258400)
    assert [(l["window"], l["used"]) for l in u["limits"]] == [("five_hour", 0.12), ("seven_day", 0.4)]


def test_agy_and_adding_up():
    u = usage.new()
    usage.agy_result(u, {"usage": {"input_tokens": 12027, "output_tokens": 20, "thinking_tokens": 18,
                                   "cache_read_tokens": 0}})
    assert (u["context"], u["window"], u["input"], u["output"]) == (None, None, 12027, 38)
    chat = usage.add(None, u, "gemini")
    chat = usage.add(chat, u, "gemini")
    assert chat["input"] == 24054 and "window" not in chat
    assert usage.add(chat, u, "claude")["input"] == 12027   # another AI = another conversation


def test_claude_compact_window(tmp_path):
    st = tmp_path / "settings.json"
    st.write_text(json.dumps({"autoCompactWindow": "500k",
                              "modelSettings": {"claude-opus-5-5": {"autoCompactWindow": "auto"},
                                                "claude-haiku-5-5": {"autoCompactWindow": 1000000}}}))
    w = lambda m, n, env=None: usage.claude_window(m, n, str(st), env or {})   # noqa: E731
    assert w("claude-opus-5-5", 1000000) == 400000        # auto per model wins over the top level
    assert w("claude-haiku-5-5", 1000000) == 1000000
    assert w("claude-sonnet-5-5", 1000000) == 500000      # the top level
    assert w("claude-sonnet-5-5", 200000) == 200000       # never above the model's window
    assert w("claude-opus-5-5", 1000000, {"CLAUDE_CODE_AUTO_COMPACT_WINDOW": "250000"}) == 250000
