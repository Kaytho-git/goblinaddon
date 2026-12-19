"""The chat log per addon (without GUI): state/chats/<addon>.jsonl, one [kind, text] line per message.
Each session starts with a ["session", "YYYY-mm-dd HH:MM"] line. The window shows only the current session;
the rest is History."""
import datetime
import json
import os

from .registry import STATE_DIR


def path(name):
    return os.path.join(STATE_DIR, "chats", f"{name}.jsonl")


def write(name, kind, text):
    p = path(name)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "a", encoding="utf-8") as f:
        f.write(json.dumps([kind, text], ensure_ascii=False) + "\n")


def session_header(name):
    write(name, "session", f"{datetime.datetime.now():%Y-%m-%d %H:%M}")


def history(name):
    """All sessions: [{"when": str, "lines": [[kind, text], …]}, …], oldest first. Old
    "— ny chatt/ny session —" info lines (from before the session headings) also become headings."""
    try:
        with open(path(name), encoding="utf-8") as f:
            rows = [json.loads(l) for l in f if l.strip()]
    except (OSError, ValueError):
        return []
    out = []
    for kind, text in rows:
        if kind == "info" and text.startswith(("— ny chatt", "— ny session")):
            kind = "session"
            text = (text.strip("— ").replace("ny chatt ", "").replace("ny session ", "")
                    .replace(" (programstart)", ""))
        if kind == "session":
            out.append({"when": text, "lines": []})
            continue
        if not out:
            out.append({"when": "", "lines": []})
        out[-1]["lines"].append([kind, text])
    return [s for s in out if s["lines"]]
