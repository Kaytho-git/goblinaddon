"""The Lua errors from the game: BugSack/BugGrabber saves them in WTF/Account/*/SavedVariables/!BugGrabber.lua
(BugGrabberDB.errors: message, stack, locals, time, session, counter), and GoblinAddon's own helper addon
(helper.py) in !GoblinAddon_Helper.lua (GoblinAddonHelperDB, the same form). WoW writes the files on /reload and
logout. The file is only read – "Hide" is saved in state/bugs.json (the time of the last hidden error per addon).

An error belongs to an addon when the path in the error (or, for ADDON_ACTION_FORBIDDEN, the name in quotes)
is one of the addon's folders (one per toc file).
"""
import glob
import json
import os
import re

from . import setup

SEEN = os.path.join(setup.STATE_DIR, "bugs.json")
PATH_RE = re.compile(r"AddOns[/\\]([^/\\\]:>\s]+)[/\\]([^:\]>]+\.(?:lua|xml))\]?:(\d+)")
FORBIDDEN_RE = re.compile(r"AddOn '([^']+)'")


# ── the Lua table (SavedVariables) ──
class _Lua:
    def __init__(self, text):
        self.s, self.i = text, 0

    def ws(self):
        s, n = self.s, len(self.s)
        while self.i < n:
            c = s[self.i]
            if c in " \t\r\n,;":
                self.i += 1
            elif s.startswith("--", self.i):
                j = s.find("\n", self.i)
                self.i = n if j < 0 else j + 1
            else:
                break

    def value(self):
        self.ws()
        s = self.s
        c = s[self.i]
        if c == "{":
            return self.table()
        if c in "\"'":
            return self.string(c)
        m = re.compile(r"-?(?:0x[0-9a-fA-F]+|\d+\.?\d*(?:[eE][-+]?\d+)?)").match(s, self.i)
        if m:
            self.i = m.end()
            t = m.group(0)
            return int(t, 16) if "x" in t.lower() else (float(t) if any(ch in t for ch in ".eE") else int(t))
        for word, val in (("true", True), ("false", False), ("nil", None)):
            if s.startswith(word, self.i):
                self.i += len(word)
                return val
        raise ValueError(f"unexpected character {c!r} at {self.i}")

    def string(self, q):
        s, i, out = self.s, self.i + 1, []
        esc = {"n": "\n", "t": "\t", "r": "\r", "\\": "\\", '"': '"', "'": "'", "\n": "\n"}
        while s[i] != q:
            if s[i] == "\\":
                c = s[i + 1]
                if c.isdigit():
                    m = re.compile(r"\d{1,3}").match(s, i + 1)
                    out.append(chr(int(m.group(0))))
                    i = m.end()
                    continue
                out.append(esc.get(c, c))
                i += 2
            else:
                out.append(s[i])
                i += 1
        self.i = i + 1
        return "".join(out)

    def table(self):
        self.i += 1
        d, arr = {}, []
        while True:
            self.ws()
            if self.s[self.i] == "}":
                self.i += 1
                break
            if self.s[self.i] == "[":
                self.i += 1
                k = self.value()
                self.ws()
                self.i += 1   # ]
                self.ws()
                self.i += 1   # =
                d[k] = self.value()
            else:
                m = re.compile(r"[A-Za-z_]\w*\s*=").match(self.s, self.i)
                if m:
                    self.i = m.end()
                    d[m.group(0)[:-1].strip()] = self.value()
                else:
                    arr.append(self.value())
        return arr if arr and not d else ({**{i + 1: v for i, v in enumerate(arr)}, **d} if arr else d)


def parse(text, name):
    """The value of `name = {…}` in a SavedVariables file."""
    m = re.search(rf"^{re.escape(name)}\s*=\s*", text, re.M)
    if not m:
        return None
    p = _Lua(text)
    p.i = m.end()
    return p.value()


# ── the files ──
SOURCES = {"!BugGrabber.lua": "BugGrabberDB", "!GoblinAddon_Helper.lua": "GoblinAddonHelperDB"}


def files(wow_root):
    if not wow_root:
        return []
    out = []
    for name in SOURCES:
        out += glob.glob(os.path.join(glob.escape(os.path.join(wow_root, setup.FLAVOR, "WTF", "Account")), "*",
                                      "SavedVariables", glob.escape(name)))
    return sorted(out)


def stamp(wow_root):
    """Changes when any of the files changes (for the watch)."""
    out = []
    for f in files(wow_root):
        try:
            st = os.stat(f)
            out.append((f, st.st_mtime_ns, st.st_size))
        except OSError:
            pass
    return tuple(out)


def load(wow_root):
    """All errors in all accounts, newest last."""
    out, seen = [], set()
    for f in files(wow_root):
        try:
            with open(f, encoding="utf-8", errors="replace") as fh:
                db = parse(fh.read(), SOURCES[os.path.basename(f)]) or {}
        except (OSError, ValueError, IndexError):
            continue
        errs = db.get("errors") or []
        for e in (errs.values() if isinstance(errs, dict) else errs):
            if not isinstance(e, dict) or not e.get("message"):
                continue
            key = (e.get("message"), e.get("time"))
            if key in seen:
                continue
            seen.add(key)
            out.append(e)
    out.sort(key=lambda e: e.get("time") or 0)
    return out


def _folders(addon):
    return {os.path.splitext(os.path.basename(t))[0].lower() for t in addon.toc} | {addon.name.lower()}


def owner(e, addons):
    """(addon, folder, file, line) for the error, or None. The path in the message first, then in the stack."""
    msg, stack = e.get("message", ""), e.get("stack", "") or ""
    m = FORBIDDEN_RE.search(msg) if "ADDON_ACTION" in msg else None
    if m:
        for a in addons:
            if m.group(1).lower() in _folders(a):
                return a, m.group(1), "", 0
        return None
    for text in (msg, stack):
        for pm in PATH_RE.finditer(text):
            folder = pm.group(1)
            for a in addons:
                if folder.lower() in _folders(a):
                    return a, folder, pm.group(2), int(pm.group(3))
    return None


def _seen():
    try:
        with open(SEEN, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def dismiss(addon_name, upto):
    s = _seen()
    s[addon_name] = max(s.get(addon_name, 0), upto)
    os.makedirs(os.path.dirname(SEEN), exist_ok=True)
    with open(SEEN, "w", encoding="utf-8") as f:
        json.dump(s, f, indent=1, ensure_ascii=False)


def per_addon(wow_root, addons):
    """{addon: [errors that are not hidden, newest first]}. Each error: message, file, line, count, time, stack, locals."""
    seen = _seen()
    out = {}
    for e in load(wow_root):
        o = owner(e, addons)
        if not o:
            continue
        a, folder, rel, line = o
        t = e.get("time") or 0
        if t <= seen.get(a.name, 0):
            continue
        out.setdefault(a.name, []).insert(0, {
            "message": _clean(e.get("message", "")), "file": f"{folder}/{rel}" if rel else "", "line": line,
            "count": e.get("counter") or 1, "time": t, "session": e.get("session"),
            "stack": (e.get("stack") or "")[:3000], "locals": (e.get("locals") or "")[:1500]})
    return out


def _clean(msg):
    """"...nterface/AddOns/X/a.lua:4: text" → "X/a.lua:4: text"."""
    return re.sub(r"^(?:\.\.\.)?\w*/?(?:nterface|Interface)/AddOns/", "", msg)


def prompt(addon_name, errs):
    """The question for the AI the user chose (sent from the chat)."""
    from .i18n import t  # noqa: PLC0415
    head = "These Lua errors came from the game for {name}. Find the cause in the code and fix it. Explain briefly what was wrong."  # noqa: E501
    parts = [t(head, name=addon_name)]
    for e in errs[:8]:
        parts.append(f"\n{e['message']}  (×{e['count']})\n{e['stack'][:1500]}"
                     + (f"\nLocals:\n{e['locals'][:600]}" if e["locals"] else ""))
    return "\n".join(parts)
