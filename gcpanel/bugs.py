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
LOG_SEEN = os.path.join(setup.STATE_DIR, "log.json")   # the debug log: the last cleared line (n) per addon
PATH_RE = re.compile(r"AddOns[/\\]([^/\\\]:>\s]+)[/\\]([^:\]>]+\.(?:lua|xml))\]?:(\d+)")
FORBIDDEN_RE = re.compile(r"AddOn '([^']+)'")
NAME_RE = re.compile(r"'([A-Za-z_][A-Za-z0-9_]{3,})'")   # a frame/region name in quotes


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
    # No path of an addon (e.g. a Lua warning from Blizzard's Edit Mode: "Couldn't find region named
    # 'GoblincakesUIQuestTracker'", only Blizzard's files in the stack): a frame name in quotes that starts with
    # the addon's folder. The longest folder wins (GoblincakesUI_Config before GoblincakesUI).
    best = None
    for name in NAME_RE.findall(msg):
        low = name.lower()
        for a in addons:
            for folder in _folders(a):
                if len(folder) >= 4 and low.startswith(folder) and (not best or len(folder) > len(best[1])):
                    best = (a, folder)
    if best:
        return best[0], best[1], "", 0
    return None


def _seen(path=None):
    try:
        with open(path or SEEN, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def dismiss(addon_name, upto, path=None):
    path = path or SEEN
    s = _seen(path)
    s[addon_name] = max(s.get(addon_name, 0), upto)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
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


# ── the debug log (GoblinAddon_Log in the helper addon) ──
def load_log(wow_root):
    """All log lines in all accounts: {n, time, session, addon, file, line, text}, oldest first."""
    out = []
    for f in files(wow_root):
        if SOURCES[os.path.basename(f)] != "GoblinAddonHelperDB":
            continue
        try:
            with open(f, encoding="utf-8", errors="replace") as fh:
                db = parse(fh.read(), "GoblinAddonHelperDB") or {}
        except (OSError, ValueError, IndexError):
            continue
        log = db.get("log") or []
        out += [e for e in (log.values() if isinstance(log, dict) else log) if isinstance(e, dict) and "text" in e]
    out.sort(key=lambda e: (e.get("time") or 0, e.get("n") or 0))
    return out


def logs_per_addon(wow_root, addons, limit=200):
    """{addon: [log lines not cleared, newest first (at most `limit`)]}. A line belongs to an addon by its folder."""
    seen = _seen(LOG_SEEN)
    out = {}
    for e in load_log(wow_root):
        folder = str(e.get("addon") or "").lower()
        a = next((a for a in addons if folder in _folders(a)), None)
        if not a or (e.get("n") or 0) <= seen.get(a.name, 0):
            continue
        rel = f"{e.get('addon')}/{e['file']}" if e.get("file") else ""
        out.setdefault(a.name, []).insert(0, {
            "n": e.get("n") or 0, "time": e.get("time") or 0, "session": e.get("session"),
            "file": rel, "line": e.get("line") or 0, "text": str(e.get("text"))[:1000]})
    return {k: v[:limit] for k, v in out.items()}


def log_prompt(addon_name, lines):
    """The question for the AI: the log, oldest first."""
    from .i18n import t  # noqa: PLC0415
    head = "This is the debug log from the game (GoblinAddon_Log) for {name}, oldest first. Use it to find what is wrong; say briefly what you see."  # noqa: E501
    rows = [f"{e['file']}:{e['line']}  {e['text']}" if e["file"] else e["text"] for e in reversed(lines[:80])]
    return t(head, name=addon_name) + "\n\n" + "\n".join(rows)


# ── errors in other people's addons (not in GoblinAddon's list): to send to their developer ──
TOC_FIELDS = {"title": "Title", "version": "Version", "author": "Author",
              "website": ("X-Website", "X-URL", "X-Project-Website")}
BLIZZARD = "(Blizzard)"   # only Blizzard's own files in the error: often caused by an addon (taint), still worth seeing
UNKNOWN = "(?)"


def other_folder(e):
    """The addon folder an error is from when it is none of the user's: the first path in the message, then in the
    stack, that is not one of Blizzard's own; ADDON_ACTION_* by the name; else BLIZZARD or UNKNOWN."""
    msg, stack = e.get("message", ""), e.get("stack", "") or ""
    m = FORBIDDEN_RE.search(msg) if "ADDON_ACTION" in msg else None
    if m:
        return m.group(1)
    blizzard = False
    for text in (msg, stack):
        for pm in PATH_RE.finditer(text):
            if pm.group(1).startswith("Blizzard_"):
                blizzard = True
                continue
            return pm.group(1)
    return BLIZZARD if blizzard or "Blizzard_" in msg + stack else UNKNOWN


def toc_info(addons_dir, folder):
    """{title, version, author, website} from the folder's toc in AddOns (what there is)."""
    out = {"folder": folder, "title": folder, "version": "", "author": "", "website": ""}
    if not addons_dir or folder in (BLIZZARD, UNKNOWN):
        return out
    path = os.path.join(addons_dir, folder, folder + ".toc")
    if not os.path.isfile(path):
        tocs = sorted(glob.glob(os.path.join(glob.escape(os.path.join(addons_dir, folder)), "*.toc")))
        path = tocs[0] if tocs else ""
    try:
        with open(path, encoding="utf-8-sig", errors="replace") as f:
            text = f.read()
    except OSError:
        return out
    for key, names in TOC_FIELDS.items():
        for n in (names,) if isinstance(names, str) else names:
            m = re.search(rf"^##\s*{re.escape(n)}\s*:\s*(.+?)\s*$", text, re.M | re.I)
            if m:
                out[key] = re.sub(r"\|c[0-9a-fA-F]{8}|\|r", "", m.group(1))   # colour codes in titles
                break
    if out["website"] and not re.match(r"https?://", out["website"]):
        out["website"] = "https://" + out["website"]
    return out


def others(wow_root, addons, addons_dir):
    """{folder: {info, errors (not hidden, newest first)}} for the errors that belong to none of the user's addons."""
    seen = _seen()
    out = {}
    for e in load(wow_root):
        if owner(e, addons):
            continue
        folder = other_folder(e)
        t = e.get("time") or 0
        if t <= seen.get("other:" + folder, 0):
            continue
        g = out.setdefault(folder, {"info": None, "errors": []})
        g["errors"].insert(0, {
            "message": _clean(e.get("message", "")), "count": e.get("counter") or 1, "time": t,
            "session": e.get("session"), "stack": (e.get("stack") or "")[:3000],
            "locals": (e.get("locals") or "")[:1500]})
    for folder, g in out.items():
        g["info"] = toc_info(addons_dir, folder)
    return out


def report(info, errs, wow_version=""):
    """The text to send to the addon's developer (copied from GoblinAddon)."""
    head = f"{info.get('title') or info.get('folder')}" + (f" {info['version']}" if info.get("version") else "")
    lines = [f"Lua errors in {head}" + (f" – World of Warcraft {wow_version}" if wow_version else ""), ""]
    for i, e in enumerate(errs[:10], 1):
        lines.append(f"{i}. {_strip_codes(e['message'])}  (×{e['count']})")
        if e.get("stack"):
            lines += ["Stack:", _strip_codes(e["stack"]).rstrip()]
        if e.get("locals"):
            lines += ["Locals:", _strip_codes(e["locals"]).rstrip()]
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _strip_codes(text):
    return re.sub(r"\|c[0-9a-fA-F]{8}|\|r", "", text or "")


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
