"""Tokens, context and quota per chat, from what each CLI reports (only read, nothing is sent anywhere).

- Claude (stream-json): every main assistant message has `usage` (input + cache + output = how full the context
  is now); `result.modelUsage` has `contextWindow` and the turn's tokens; `rate_limit_event` has the 5-hour and
  7-day windows (`utilization`, `resetsAt`).
- Codex: `turn.completed.usage` = the turn's tokens; the session file (`$CODEX_HOME/sessions/…/rollout-…-<id>.jsonl`)
  has the last `token_count`: `last_token_usage.input_tokens` (the context), `model_context_window` and
  `rate_limits.primary/secondary` (`used_percent`, `window_minutes`, `resets_at`).
- Antigravity (agy): `result.usage` = the turn's tokens (no context window); `agy usage --json` = the weekly quota.

A chat's numbers: `tokens` add up over the chat, `context`/`window` are the latest; `limits` are per AI, not per
chat. Saved in state/usage.json, reset when a new chat (session) starts.
"""
import glob
import json
import os
import subprocess
import time

from . import ai, proc
from .registry import STATE_DIR

PATH = os.path.join(STATE_DIR, "usage.json")


def new():
    """The numbers of one run."""
    return {"context": None, "window": None, "input": 0, "output": 0, "limits": None}


# ── Claude ──
# Claude Code summarises the chat (auto-compact) before the model's own window is full: the meter follows that size.
# `auto` = tuned per model, 400K on models with a 1M window (Claude Code docs, Dec 2026); precedence: the env var,
# then modelSettings[<model>].autoCompactWindow, then the top-level autoCompactWindow. Capped at the model's window.
CLAUDE_AUTO_1M = 400_000
CLAUDE_SETTINGS = os.path.join(os.path.expanduser("~"), ".claude", "settings.json")


def _size(v):
    """200000, "500k", "1M", or a bare 100–1000 = thousands → tokens; "auto"/other → None."""
    if isinstance(v, (int, float)) and v > 0:
        return int(v * 1000) if v <= 1000 else int(v)
    if isinstance(v, str):
        t = v.strip().lower().replace("_", "")
        mult = 1_000_000 if t.endswith("m") else 1000 if t.endswith("k") else 1
        t = t.rstrip("mk")
        try:
            n = float(t)
        except ValueError:
            return None
        return _size(n) if mult == 1 else int(n * mult)
    return None


def claude_setting(model, settings_path=None, env=None):
    """(tokens or None for auto, the setting as written) for the model: the env var, then modelSettings, then the
    top-level autoCompactWindow in ~/.claude/settings.json."""
    env = os.environ if env is None else env
    if env.get("CLAUDE_CODE_AUTO_COMPACT_WINDOW"):
        try:
            return int(env["CLAUDE_CODE_AUTO_COMPACT_WINDOW"]), "CLAUDE_CODE_AUTO_COMPACT_WINDOW"
        except ValueError:
            pass
    try:
        with open(settings_path or CLAUDE_SETTINGS, encoding="utf-8") as f:
            st = json.load(f)
    except (OSError, ValueError):
        st = {}
    if not isinstance(st, dict):
        st = {}
    per = ((st.get("modelSettings") or {}).get(model) or {}).get("autoCompactWindow")
    raw = per if per is not None else st.get("autoCompactWindow")
    return (_size(raw), str(raw)) if raw is not None else (None, "auto")


def claude_window(model, native, settings_path=None, env=None):
    """The size Claude Code compacts at for this model (the meter's 100 %)."""
    n, _ = claude_setting(model, settings_path, env)
    if n is None:
        n = CLAUDE_AUTO_1M if native and native >= 1_000_000 else native
    return min(n, native) if native and n else n


def claude_event(u, ev):
    t = ev.get("type")
    if t == "assistant" and not ev.get("parent_tool_use_id"):
        us = (ev.get("message") or {}).get("usage") or {}
        n = sum(us.get(k) or 0 for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens",
                                        "output_tokens"))
        if n:
            u["context"] = n
    elif t == "rate_limit_event":
        wins = ((ev.get("rate_limit_info") or {}).get("unifiedWindows")) or {}
        lim = [{"window": k, "used": float(w.get("utilization") or 0), "resets": w.get("resetsAt")}
               for k, w in wins.items() if k in ("five_hour", "seven_day") and isinstance(w, dict)]
        if lim:
            u["limits"] = lim
    elif t == "result":
        models = ev.get("modelUsage") or {}
        for m in models.values():
            u["input"] += sum(m.get(k) or 0 for k in ("inputTokens", "cacheReadInputTokens", "cacheCreationInputTokens"))
            u["output"] += m.get("outputTokens") or 0
        if models:   # the model that did the most (not a small helper model), at the size Claude Code compacts at
            name, main = max(models.items(),
                             key=lambda kv: (kv[1].get("cacheReadInputTokens") or 0) + (kv[1].get("inputTokens") or 0))
            u["window"] = claude_window(name, main.get("contextWindow") or None) or None
            u["setting"] = claude_setting(name)[1]   # shown on hover: why 100 % is where it is


# ── Codex ──
def codex_turn(u, ev):
    us = ev.get("usage") or {}
    u["input"] += us.get("input_tokens") or 0   # cached_input_tokens is a part of input_tokens
    u["output"] += us.get("output_tokens") or 0


def codex_file(thread_id, home=None):
    """The session file of a Codex thread (resumed threads write to the same file)."""
    if not thread_id:
        return None
    root = os.path.join(home or ai._codex_home(), "sessions")
    found = glob.glob(os.path.join(glob.escape(root), "*", "*", "*", f"rollout-*-{glob.escape(thread_id)}.jsonl"))
    return max(found, key=os.path.getmtime) if found else None


def codex_after(u, thread_id, home=None):
    """Context, window and quota from the last token_count in the session file."""
    path = codex_file(thread_id, home)
    if not path:
        return
    last = None
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                if '"token_count"' in line:
                    last = line
    except OSError:
        return
    try:
        p = (json.loads(last) or {}).get("payload") or {} if last else {}
    except ValueError:
        return
    info = p.get("info") or {}
    lt = info.get("last_token_usage") or {}
    if lt.get("input_tokens"):
        u["context"] = (lt.get("input_tokens") or 0) + (lt.get("output_tokens") or 0)
    if info.get("model_context_window"):
        u["window"] = info["model_context_window"]
    lim = []
    for key in ("primary", "secondary"):
        w = (p.get("rate_limits") or {}).get(key)
        if isinstance(w, dict) and w.get("window_minutes"):
            name = "five_hour" if w["window_minutes"] <= 300 else "seven_day" if w["window_minutes"] >= 7 * 1440 \
                else f"{w['window_minutes']}m"
            lim.append({"window": name, "used": float(w.get("used_percent") or 0) / 100, "resets": w.get("resets_at")})
    if lim:
        u["limits"] = lim


# ── Antigravity ──
def agy_result(u, r):
    us = r.get("usage") or {}
    u["input"] += (us.get("input_tokens") or 0) + (us.get("cache_read_tokens") or 0)
    u["output"] += (us.get("output_tokens") or 0) + (us.get("thinking_tokens") or 0)


def agy_limits(timeout=20):
    """The weekly quota from `agy usage --json` (a short local call), or None."""
    try:
        r = subprocess.run(proc.resolve(["agy", "usage", "--json"]), capture_output=True, timeout=timeout,
                           stdin=subprocess.DEVNULL, **proc.kwargs())
        data = ((json.loads(r.stdout) or {}).get("command") or {}).get("data") or {}
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    lim = []
    for g in data.get("groups") or []:
        for b in g.get("buckets") or []:
            if b.get("remaining_fraction") is not None:
                lim.append({"window": "seven_day" if b.get("window") == "weekly" else b.get("window") or "?",
                            "used": 1 - float(b["remaining_fraction"]), "resets": _iso(b.get("reset_time"))})
    return lim or None


def _iso(text):
    try:
        return int(time.mktime(time.strptime(text, "%Y-%m-%dT%H:%M:%SZ")) - time.timezone) if text else None
    except (TypeError, ValueError):
        return None


# ── kept per chat ──
def load():
    try:
        with open(PATH, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def save(d):
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    tmp = PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f)
    os.replace(tmp, PATH)


def add(chat, u, provider):
    """A run's numbers added to a chat's (a new dict)."""
    c = dict(chat or {})
    if c.get("provider") not in (None, provider):   # another AI = another conversation
        c = {}
    c["provider"] = provider
    c["input"] = (c.get("input") or 0) + u["input"]
    c["output"] = (c.get("output") or 0) + u["output"]
    if u["context"]:
        c["context"] = u["context"]
    if u["window"]:
        c["window"] = u["window"]
    if u.get("setting"):
        c["setting"] = u["setting"]
    return c
