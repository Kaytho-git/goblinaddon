"""The addon's own code for the editor (Dec 2026): functions and table fields in the addon's Lua files, with file, line,
parameters and the comment above. The editor shows them in the suggestions, the hover and the parameter help, and Ctrl+click
jumps there (also to another file).

Only reads. The files on disk are reread when they have changed; the file in the editor is taken as it stands (even unsaved).
The table the game gives each file (`local addonName, ns = ...`) is named differently in different files: it is written as "@ns",
and the editor swaps back to the file's own name. Likewise local names at the top of the file: `local db = ns.db` (→ "@ns.db"),
AceAddon `LibStub("AceAddon-3.0"):NewAddon/GetAddon("Name")` (→ "@ace:Name", the addon itself "@ace:*"; with
NewAddon(ns, …) it is ns) and `X:NewModule/GetModule("Mod")` (→ "<X>#Mod").
"""
import os
import re
import threading

from . import apicalls

NOT_OWN = {"libs", "lib", "libraries", "tests", "test", "spec", "tools", "docs"}   # like tocfiles.NOT_OWN
MAX_SYMBOLS = 6000

_lock = threading.Lock()
_files = {}   # path → ((mtime, size, the addon's name), symbols, the names at the top, ns is AceAddon)

PATH = r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*"
LOCAL_FUNC = re.compile(r"^\s*local\s+function\s+([A-Za-z_]\w*)\s*\(([^)]*)\)")
FUNC = re.compile(r"^\s*function\s+(" + PATH + r")(?::([A-Za-z_]\w*))?\s*\(([^)]*)\)")
FUNC_VALUE = re.compile(r"^\s*(local\s+)?(" + PATH + r")\s*=\s*function\s*\(([^)]*)\)")
FIELD = re.compile(r"^\s*([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+)\s*=(?!=)")
TOP_LOCAL = re.compile(r"^local\s+([A-Za-z_][\w\s,]*?)\s*(?:=(?!=)|$)")
TOP_GLOBAL = re.compile(r"^([A-Za-z_]\w*)\s*=(?!=)")
# at the top of the file (not indented: an event's `local a, b = ...` inside a function is something else)
FIRST_VAR = re.compile(r"^local\s+([A-Za-z_]\w*)\s*,\s*[A-Za-z_]\w*\s*=\s*\.\.\.", re.M)   # addonens namn
LOCAL_ONE = re.compile(r"^local\s+([A-Za-z_]\w*)\s*=\s*(.+?)\s*;?\s*$")
ACE = re.compile(r"LibStub\s*\(\s*[\"']AceAddon-3\.0[\"']\s*\)\s*:\s*(?:NewAddon|GetAddon)\s*\(\s*([^,)]+)(?:\s*,\s*([^,)]+))?")
MODULE = re.compile(r"^([A-Za-z_]\w*)\s*:\s*(?:NewModule|GetModule|RegisterModule)\s*\(\s*[\"']([^\"']+)[\"']")
ALIAS = re.compile(r"^local\s+[A-Za-z_]\w*\s*,\s*([A-Za-z_]\w*)\s*=\s*\.\.\.\s*(?:--.*)?$|"
                   r"^local\s+([A-Za-z_]\w*)\s*=\s*select\s*\(\s*2\s*,\s*\.\.\.\s*\)", re.M)


def _doc(raw, i):
    """The comment lines directly above line i (at most 8), without --."""
    out = []
    j = i - 1
    while j >= 0 and len(out) < 8:
        s = raw[j].strip()
        if not s.startswith("--") or s.startswith("--[["):
            break
        out.insert(0, s.lstrip("-").strip())
        j -= 1
    return "\n".join(x for x in out if x)


def _params(p):
    return ", ".join(x.strip() for x in p.split(",") if x.strip())


LUA_GLOBALS = {"_G"} | apicalls.LUA_LIBS


def _str(arg):
    m = re.fullmatch(r"\s*[\"']([^\"']*)[\"']\s*", arg or "")
    return m.group(1) if m else None


def _names(text, raw, own):
    """Local names at the top of the file that stand for something in the addon: {name: base} ("@ns", "@ns.db", "@ace:*", …) and
    whether the file makes ns the AceAddon object (NewAddon(ns, …))."""
    names, ns_is_ace = {}, False
    m = ALIAS.search(text)
    alias = (m.group(1) or m.group(2)) if m else ""
    if alias:
        names[alias] = "@ns"
    m = FIRST_VAR.search(text)
    first = m.group(1) if m else ""
    own = {o.lower() for o in own}
    for line in raw:
        if not line.startswith("local "):
            continue
        line = re.sub(r"\s*--.*$", "", line) if "--" in line and not re.search(r"[\"'][^\"']*--", line) else line
        m = LOCAL_ONE.match(line)
        if not m:
            continue
        name, rhs = m.groups()
        if name in names:
            continue
        a = ACE.search(rhs)
        if a:
            arg1, arg2 = a.group(1).strip(), (a.group(2) or "").strip()
            if arg1 in names and names[arg1] == "@ns":   # NewAddon(ns, "Name"): ns becomes the addon object
                names[name] = "@ns"
                ns_is_ace = True
                continue
            lit = _str(arg1)
            if lit is None and arg1 == first or lit is not None and lit.lower() in own:
                names[name] = "@ace:*"
            elif lit is not None:
                names[name] = "@ace:" + lit
            continue
        mo = MODULE.match(rhs)
        if mo and mo.group(1) in names:
            names[name] = names[mo.group(1)] + "#" + mo.group(2)
            continue
        # local db = ns.db / ns.db or {} / local W = WoWLootWishlist / _G.X or Y (the last one that is a name)
        alts = [x.strip() for x in re.split(r"\s+or\s+", rhs)]
        paths = [re.sub(r"^_G\.", "", x) for x in alts if re.fullmatch(PATH, x)]
        if not paths or len(paths) + sum(1 for x in alts if re.fullmatch(r"\{\s*\}", x)) != len(alts):
            continue
        path = paths[-1]
        head, dot, rest = path.partition(".")
        if head in names:
            names[name] = names[head] + dot + rest
        elif head[:1].isupper() and head not in LUA_GLOBALS:   # a global table (WoWLootWishlist, KUI.X)
            names[name] = path
    return names, alias, ns_is_ace


def _canon(base, names):
    head, dot, rest = base.partition(".")
    return names[head] + dot + rest if head in names else base


def parse(text, own=()):
    """(symbols, the names at the top {name: base}, ns is the AceAddon object) for a file. Symbol = [kind, base, separator,
    name, parameters, line, column, text]: kind f = function, v = field/variable, lf/lv = local in the file; base "" =
    global name, "@ns" = the addon's table, "@ace:Name" = AceAddon. own = the addon's names (folder, toc titles)."""
    raw = text.split("\n")
    names, alias, ns_is_ace = _names(text, raw, own)
    code = apicalls._blank(text).split("\n")
    out, seen = [], set()
    owner = [""]   # X in the latest function X:Y() – that is where self is (roughly: until the next such function)

    def add(kind, path, sep, name, params, ln, line):
        base = path
        if base == "self" or base.startswith("self."):
            if not owner[0]:
                return
            base = owner[0] + base[4:]
        base = _canon(base, names)
        key = (base, name)
        if key in seen:
            return
        seen.add(key)
        col = line.find(name, line.find(path) + len(path) if path else 0) + 1
        out.append([kind, base, sep, name, params, ln + 1, max(1, col), _doc(raw, ln) if kind in ("f", "lf") else ""])

    for i, line in enumerate(code):
        if "function" in line:
            m = LOCAL_FUNC.match(line)
            if m:
                add("lf", "", "", m.group(1), _params(m.group(2)), i, line)
                continue
            m = FUNC.match(line)
            if m:
                full, meth, params = m.groups()
                if meth:
                    add("f", full, ":", meth, _params(params), i, line)
                    owner[0] = full
                else:
                    base, _, name = full.rpartition(".")
                    add("f", base, "." if base else "", name, _params(params), i, line)
                continue
            m = FUNC_VALUE.match(line)
            if m:
                local, full, params = m.groups()
                base, _, name = full.rpartition(".")
                add("lf" if local and not base else "f", base, "." if base else "", name, _params(params), i, line)
                continue
        m = FIELD.match(line)
        if m:
            base, _, name = m.group(1).rpartition(".")
            add("v", base, ".", name, "", i, line)
            continue
        m = TOP_LOCAL.match(line)
        if m:
            for name in (x.strip() for x in m.group(1).split(",")):
                if re.fullmatch(r"[A-Za-z_]\w*", name) and name not in names:
                    add("lv", "", "", name, "", i, line)
            continue
        m = TOP_GLOBAL.match(line)
        if m:
            add("v", "", "", m.group(1), "", i, line)
    return out, names, ns_is_ace


def _lua_files(workdir):
    out = []
    for root, dirs, files in os.walk(workdir):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d.lower() not in NOT_OWN]
        for f in files:
            if f.lower().endswith(".lua"):
                out.append(os.path.join(root, f))
    return out


FLAVOR = re.compile(r"[_-](?:Mainline|Classic|Vanilla|TBC|BCC|Wrath|WOTLKC|Cata|Mists|Retail)$", re.I)


def _own(addon):
    """The names the addon's AceAddon may have: the folder, the entry in the registry and the toc files' names (without _Mainline …)."""
    own = {addon.name, os.path.basename(os.path.normpath(addon.workdir))}
    for root, dirs, files in os.walk(addon.workdir):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d.lower() not in NOT_OWN]
        own.update(FLAVOR.sub("", f[:-4]) for f in files if f.lower().endswith(".toc"))
    return frozenset(own)


def _cached(path, own):
    try:
        st = os.stat(path)
    except OSError:
        return [], {}, False
    stamp = (st.st_mtime_ns, st.st_size, own)
    with _lock:
        hit = _files.get(path)
    if hit and hit[0] == stamp:
        return hit[1:]
    if st.st_size > apicalls.MAX_FILE:
        res = ([], {}, False)
    else:
        res = parse(apicalls._read(path), own)
    with _lock:
        _files[path] = (stamp, *res)
    return res


def table(addon, rel, text):
    """What the editor needs for the file rel (the text as it stands in the editor):
    {"names": {names at the top of the file rel: base}, "s": [symbol + file]} – local names only from the file rel."""
    rel = rel.replace("\\", "/")
    own = _own(addon)
    names, out, ace_ns = None, [], False
    for path in sorted(_lua_files(addon.workdir)):
        r = os.path.relpath(path, addon.workdir).replace(os.sep, "/")
        if r == rel:
            syms, names, flag = parse(text, own)
        else:
            syms, _, flag = _cached(path, own)
            syms = [s for s in syms if s[0] not in ("lf", "lv")]
        ace_ns = ace_ns or flag
        out.extend(s + [r] for s in syms)
    if names is None:
        _, names, flag = parse(text, own) if rel.lower().endswith(".lua") else ([], {}, False)
        ace_ns = ace_ns or flag
    if ace_ns:   # NewAddon(ns, …) in some file: the addon's AceAddon object is ns
        def fix(b):
            return "@ns" + b[6:] if b.startswith("@ace:*") else b
        for s in out:
            s[1] = fix(s[1])
        names = {k: fix(v) for k, v in names.items()}
    # the file in the editor first (its names win over another file's with the same name), then at most MAX_SYMBOLS
    out.sort(key=lambda s: s[-1] != rel)
    return {"names": names, "s": out[:MAX_SYMBOLS]}
