"""Calls to WoW's API that do not exist, for a file in the editor (lines in the same list as luacheck, editor.lint).
Same rules as Kakan's wowapi.check (GOBLINCAKES), but for one file and with the text as it stands in the editor:
- CreateFrame("Type") with a frame type that does not exist → error (the file stops loading there).
- C_X.Y(…) that does not exist in the game → error (with suggestions from the same namespace).
- Name(…) that does not exist in the game, in the addon or in any installed addon → warning; with a C_ function of
  the same name → "use C_X.Name" (it may take other arguments); old name (Deprecated_*) → warning.
Not marked: calls behind a check (`if X then`, `X and X()` – code for another game version), names that start
like a dependency in the toc (## Dependencies/OptionalDeps, IsAddOnLoaded("…")). Code for several game versions (WOW_PROJECT_ID
etc.) or a file for another version → C_ errors become warnings.
"""
import difflib
import glob
import os
import re
import threading
import time

from . import wowapi
from .i18n import t as tr

LUA_WORDS = {"and", "break", "do", "else", "elseif", "end", "false", "for", "function", "goto", "if", "in", "local",
             "nil", "not", "or", "repeat", "return", "then", "true", "until", "while", "self"}
LUA_LIBS = {"math", "string", "table", "coroutine", "bit", "os", "io", "debug", "_G", "_VERSION", "arg", "self", "_ENV",
            "require", "module", "load", "loadstring", "dofile", "getfenv", "setfenv", "collectgarbage", "newproxy",
            "gcinfo", "type", "pairs", "ipairs", "next", "select", "tostring", "tonumber", "print", "error", "assert",
            "pcall", "xpcall", "unpack", "rawget", "rawset", "rawequal", "setmetatable", "getmetatable"}
CALL = re.compile(r"(?<![\w.:\"'])([A-Za-z_]\w*)\s*\(")
NS_CALL = re.compile(r"(?<![\w.:])(C_\w+)\.(\w+)\s*\(")
FRAME = re.compile(r"\bCreateFrame\s*\(\s*([\"'])(\w+)\1")
DEFINES = re.compile(r"\bfunction\s+[\w.]*[.:](\w+)\s*\(|\b(\w+)\s*=\s*function\b|\[\"(\w+)\"\]\s*=\s*function\b")
FLAVORS = re.compile(r"WOW_PROJECT_(?:ID|MAINLINE|CLASSIC)|\bis_?(?:retail|classic|era|mainline|vanilla|wrath|cata|"
                     r"mists|forever|sod)\b|GetBuildInfo\s*\(|LE_EXPANSION_LEVEL_CURRENT", re.I)
OTHER_GAME = re.compile(r"classic|forever|vanilla|wrath|wotlk|cata|mists|tbc|bcc|\bera\b|_sod|season", re.I)
NOT_LOADED = {"libs", "tests", "test", "spec", "tools"}   # folders the game does not load (or others' code), like apicheck
MAX_FILE = 1_500_000
INSTALLED_AGE = 600   # s: other addons are reread after ten minutes

_lock = threading.Lock()
_api = None           # (fetched, the sets)
_others = None        # (time, folder, names)
_own = {}             # addon → (stamp, names, dependencies, several versions)


# ── the API as sets (read once per fetch) ──
def _api_sets():
    global _api
    i = wowapi.info()
    if not i:
        return None
    if _api and _api[0] == i["fetched"]:
        return _api[1]
    d = wowapi.load()
    if not d:
        return None
    short = {}
    for full in d["namespaced"]:
        short.setdefault(full.split(".")[-1].lower(), []).append(full)
    spaces = {}
    for full in d["namespaced"]:
        a, _, b = full.partition(".")
        spaces.setdefault(a, []).append(b)
    s = {"globals": set(d["globals"]), "ns": set(d["namespaced"]), "spaces": spaces, "short": short,
         "deprecated": d.get("deprecated") or {}, "frames": {t.lower(): t for t in d["frame_types"]},
         "frame_list": sorted(w for w in d["widgets"] if w not in wowapi.ABSTRACT)}
    _api = (i["fetched"], s)
    return s


# ── names defined by the addon itself and by other installed addons ──
def _strip_comments(code):
    return re.sub(r"--\[(=*)\[.*?\]\1\]|--[^\n]*", "", code, flags=re.S)


def _defined_names(code):
    """Names the code itself gives a value: locals, functions, parameters, loop variables, globals it sets."""
    names = set()
    for m in re.finditer(r"\blocal\s+function\s+(\w+)\s*\(([^)]*)\)|\blocal\s+([\w\s,]+?)(?:=|\n|$)"
                         r"|\bfunction\s+([\w.:]+)\s*\(([^)]*)\)|\bfunction\s*\(([^)]*)\)|\bfor\s+([\w\s,]+?)\s+(?:in|=)"
                         r"|^\s*([A-Za-z_]\w*)\s*=", code, re.M):
        for i, g in enumerate(m.groups(), 1):
            if g:
                names.update(re.findall(r"[A-Za-z_]\w*", re.split(r"[.:]", g)[0] if i == 4 else g))
    names.update(next(x for x in m if x) for m in DEFINES.findall(code))
    names.update(re.findall(r"[\w\]]\.(\w+)\s*=(?!=)", code))
    names.update(a or b for a, b in re.findall(r"\b_G\s*(?:\[\s*[\"'](\w+)[\"']\s*\]|\.(\w+))\s*=", code))
    return names


def _lua_files(folder):
    out = []
    for f in glob.glob(os.path.join(glob.escape(folder), "**", "*.lua"), recursive=True):
        try:
            if os.path.getsize(f) < MAX_FILE:
                out.append(f)
        except OSError:
            pass
    return out


def _read(f):
    try:
        with open(f, encoding="utf-8", errors="replace") as h:
            return h.read()
    except OSError:
        return ""


def _installed(addons_dir):
    """Global names that installed addons define (libraries, dependencies)."""
    global _others
    if _others and _others[1] == addons_dir and time.time() - _others[0] < INSTALLED_AGE:
        return _others[2]
    names = set()
    for f in _lua_files(addons_dir) if addons_dir and os.path.isdir(addons_dir) else []:
        code = _read(f)
        names.update(re.findall(r"^\s*function\s+(\w+)\s*\(", code, re.M))
        names.update(re.findall(r"^([A-Za-z_]\w*)\s*=", code, re.M))   # not indented: a table's key is not global
        names.update(a or b for a, b in re.findall(r"\b_G\s*(?:\[\s*[\"'](\w+)[\"']\s*\]|\.(\w+))\s*=", code))
    _others = (time.time(), addons_dir, names)
    return names


def _own_names(addon):
    """(names, dependencies, several game versions) for the whole addon – reread when any .lua/.toc has changed."""
    files = _lua_files(addon.workdir)
    tocs = glob.glob(os.path.join(glob.escape(addon.workdir), "**", "*.toc"), recursive=True)
    stamp = []
    for f in files + tocs:
        try:
            st = os.stat(f)
            stamp.append((f, st.st_mtime_ns, st.st_size))
        except OSError:
            pass
    stamp = tuple(sorted(stamp))
    hit = _own.get(addon.name)
    if hit and hit[0] == stamp:
        return hit[1:]
    code = "\n".join(_strip_comments(_read(f)) for f in files)
    deps = set()
    for t in tocs:
        for value in re.findall(r"^##\s*(?:Optional|Required)?Dep\w*\s*:\s*(.+)$", _read(t), re.M):
            deps.update(d.strip().lower() for d in value.split(",") if d.strip())
    deps |= {d.lower() for d in re.findall(r"(?:IsAddOnLoaded|ContinueOnAddOnLoaded)\s*\(\s*[\"']([\w-]+)", code)}
    res = (_defined_names(code), deps, bool(FLAVORS.search(code)))
    _own[addon.name] = (stamp, *res)
    return res


def _guarded(name, code):
    """The call is only made after a check that it exists (`if X then`, `X and X()`, `local f = X or Y`)."""
    n = re.escape(name)
    g = rf"(?:_G\s*\.\s*{n}\b|_G\s*\[\s*[\"']{n}[\"']\s*\]|{n}\b)"
    return bool(re.search(rf"\b(?:if|elseif|and|or|not)\s+(?:not\s+)?{g}(?!\s*\()|(?<![.:\w]){n}\s+(?:and|or|then)\b"
                          rf"|=\s*{n}\s*(?:$|[,;)]|\bor\b|\band\b)|\btype\s*\(\s*{n}\s*\)", code, re.M))


def _blank(code):
    """Strings → spaces (the quotes stay) and comments → spaces: same lines and columns."""
    def sub(m):
        t = m.group()
        if t.startswith("--"):
            return re.sub(r"[^\n]", " ", t)
        if t.startswith("["):
            return re.sub(r"[^\n]", " ", t)
        return t[0] + " " * (len(t) - 2) + t[-1]
    return re.sub(r"--\[(=*)\[.*?\]\1\]|--[^\n]*|\[(=*)\[.*?\]\2\]|\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'",
                  sub, code, flags=re.S)


def _close(word, names, n=2):
    low = {x.lower(): x for x in names}
    return [low[x] for x in difflib.get_close_matches(word.lower(), list(low), n=n, cutoff=0.75)]


def check(addon, rel, text, addons_dir):
    """[{line, col, endCol, severity, code, message, source}] for the file. No API index → []."""
    with _lock:
        api = _api_sets()
    parts = rel.replace("\\", "/").lower().split("/")
    if not api or not rel.lower().endswith(".lua") or NOT_LOADED & set(parts[:-1]):
        return []
    with _lock:
        own, deps, flavors = _own_names(addon)
        others = _installed(addons_dir)
    code = _blank(text)
    raw_nc = _strip_comments(text)
    own = own | _defined_names(raw_nc)   # what is in the editor now (even unsaved)
    other_version = flavors or bool(OTHER_GAME.search(rel))
    note = (" " + tr("(The addon has code for several game versions – this may be the other version's part.)")
            if flavors else " " + tr("(The file is for another game version.)") if other_version else "")
    out, seen, guessed = [], set(), 0

    def add(line, col, end, sev, msg):
        out.append({"line": line, "col": col, "endCol": end, "severity": sev, "code": "",
                    "message": msg + (note if sev != "error" and other_version else ""), "source": "WoW API"})

    raw_lines = text.split("\n")
    for ln, line in enumerate(code.split("\n"), 1):
        if len(line) > 3000:
            continue
        raw = raw_lines[ln - 1] if ln <= len(raw_lines) else ""
        # the frame type in CreateFrame("…") (the string is read from the original line, comments are already blank in code)
        for m in FRAME.finditer(raw):
            if line[m.start():m.start() + 11] != "CreateFrame":
                continue   # in a comment or string (blanked, same columns)
            kind = m.group(2)
            if kind.lower() not in api["frames"]:
                near = _close(kind, api["frame_list"])
                add(ln, m.start(2) + 1, m.end(2) + 1, "error",
                    tr("The frame type {name} does not exist – the rest of the file is not loaded.", name=kind)
                    + (" " + tr("Did you mean {names}?", names=" / ".join(near)) if near else ""))
        for m in NS_CALL.finditer(line):
            full = f"{m.group(1)}.{m.group(2)}"
            if (full in api["ns"] or full in seen or _guarded(full, raw_nc)
                    or re.search(rf"\b{re.escape(full)}\s*=|\bfunction\s+{re.escape(full)}\s*\(", raw_nc)):
                continue   # exists, is checked first, or the addon sets it itself
            seen.add(full)
            if m.group(1) in api["spaces"]:
                near = _close(m.group(2), api["spaces"][m.group(1)])
                msg = tr("{name} does not exist in the game.", name=full) + (
                    " " + tr("Did you mean {names}?", names=" / ".join(f"{m.group(1)}.{x}" for x in near)) if near else "")
            else:
                msg = tr("The namespace {name} does not exist in the game.", name=m.group(1))
            add(ln, m.start(1) + 1, m.end(2) + 1, "warning" if other_version else "error", msg)
        for m in CALL.finditer(line):
            name = m.group(1)
            if (name in LUA_WORDS or name in LUA_LIBS or name in api["globals"] or name in own or name in seen
                    or re.search(r"\bfunction\s+" + re.escape(name) + r"\s*\(", line)):
                continue
            if name in api["deprecated"]:
                seen.add(name)
                if not _guarded(name, raw_nc):
                    new = api["deprecated"][name]
                    add(ln, m.start(1) + 1, m.end(1) + 1, "warning",
                        tr("{name}() is an old name: it only exists while the game's loadDeprecationFallbacks is on, and it will be removed.", name=name)  # noqa: E501
                        + (" " + tr("The new one is {new}().", new=new) if new else ""))
                continue
            if name in others or _guarded(name, raw_nc) or any(name.lower().startswith(d) for d in deps):
                continue
            seen.add(name)
            if name.lower() in api["short"]:
                msg = tr("{name}() is not a plain function in the game. {alts} exists – it may take and return other things; check it (hover) before you switch.",  # noqa: E501
                         name=name, alts=" / ".join(api["short"][name.lower()][:3]))
            else:
                msg = tr("{name}() does not exist in the game, in this addon or in any installed addon.", name=name)
                if guessed < 5:   # suggestions are costly (15,000 names): only for the first ones
                    guessed += 1
                    near = _close(name, api["globals"])
                    if near:
                        msg += " " + tr("Did you mean {names}?", names=" / ".join(near))
            add(ln, m.start(1) + 1, m.end(1) + 1, "warning", msg)
    return out
