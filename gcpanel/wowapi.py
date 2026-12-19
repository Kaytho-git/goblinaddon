"""WoW's API for the editor (hover, suggestions, parameter help) – GoblinAddon's own copy, the same for all users.
No data ships with the program: the index is fetched from two sources on GitHub and saved in state/wowapi/index.json.
- Ketho/BlizzardInterfaceResources: what exists in the game (global functions, frame types and methods, events).
- Gethe/wow-ui-source: Blizzard's own code – the documentation (arguments, return values, the events' payloads), examples of
  calls for undocumented functions, old names that remain for a while (Deprecated_*).
The reader and the index (lua_tables, build_index) were copied from Kakan's wowapi (GOBLINCAKES) and have the same format,
but the two live separately: GoblinAddon never reads Kakan's index and does not depend on GOBLINCAKES.
- ensure(interface, net): fetches if the index is missing, older than a week or for another Interface number.
  The sources are often updated a day after the patch: fetched within a day after a new patch → fetched again the day after.
- load(): the whole index (the API check at patch, apicalls).
- editor_json(): the extract the editor (editor/index.html) gets, as text (sent once per start).
"""
import io
import json
import os
import re
import tarfile
import time
import urllib.request

from . import setup

DATA = os.path.join(setup.STATE_DIR, "wowapi")
INDEX = os.path.join(DATA, "index.json")
SOURCE = "https://codeload.github.com/Gethe/wow-ui-source/tar.gz/refs/heads/live"
KETHO = "https://raw.githubusercontent.com/Ketho/BlizzardInterfaceResources/live/Resources/"
KETHO_FILES = ("GlobalAPI", "FrameXML", "Events", "WidgetAPI")
MAX_AGE = 7 * 86400
EARLY_AGE = 20 * 3600     # fetched shortly after a patch: again after just under a day
DOCS = "Blizzard_APIDocumentationGenerated/"
LONG_LINE = 3000
ABSTRACT = {"FrameScriptObject", "Object", "ScriptObject", "ScriptRegion", "Region", "FontInstance", "TextureBase",
            "Animation", "ScriptRegionResizing"}   # parts others inherit – no CreateFrame makes them


# ── the Lua tables and the index (as in Kakan's wowapi) ──
TOKEN = re.compile(r'\s+|--\[\[.*?\]\]|--[^\n]*|"((?:\\.|[^"\\])*)"|\'((?:\\.|[^\'\\])*)\'|(0x[\da-fA-F]+|-?\d[\d.]*(?:e[-+]?\d+)?)'
                   r'|([A-Za-z_][\w.]*)|(.)', re.S)


def lua_tables(text):
    """{name: table} for the top-level `[local] X = { … }` of a Lua file – a forgiving reader: a name or a sum as a
    value becomes text, and a quote inside a text ("(ex. OnHyperlinkEnter, "OnHyperlinkLeave"…)" in Blizzard's own
    documentation) doesn't stop it (wowtools.lua_table gave up on 95 of the files)."""
    toks = []
    for m in TOKEN.finditer(text):
        dq, sq, num, word, other = m.groups()
        if dq is not None or sq is not None:
            toks.append(("s", dq if dq is not None else sq))
        elif num is not None:
            toks.append(("n", int(num, 16) if num.startswith("0x") else float(num) if re.search(r"[.e]", num) else int(num)))
        elif word is not None:
            toks.append(("w", word))
        elif other is not None:
            toks.append(("p", other))
    pos = 0

    def value():
        nonlocal pos
        kind, v = toks[pos]
        if (kind, v) == ("p", "{"):
            return table()
        pos += 1
        out = {"true": True, "false": False, "nil": None}.get(v, v) if kind == "w" else v
        while pos < len(toks) and toks[pos] not in (("p", ","), ("p", ";"), ("p", "}")):
            pos += 1  # the rest of a sum, or the text after a stray quote
        return out

    def table():
        nonlocal pos
        pos += 1
        items, keyed = [], {}
        while pos < len(toks) and toks[pos] != ("p", "}"):
            if toks[pos] == ("p", "["):
                key = toks[pos + 1][1]
                pos += 4  # [ key ] =
                keyed[key] = value()
            elif toks[pos][0] == "w" and pos + 1 < len(toks) and toks[pos + 1] == ("p", "="):
                key = toks[pos][1]
                pos += 2
                keyed[key] = value()
            else:
                items.append(value())
            if pos < len(toks) and toks[pos] in (("p", ","), ("p", ";")):
                pos += 1
        pos += 1
        return keyed if keyed and not items else items or keyed

    out = {}
    while pos < len(toks):
        if toks[pos][0] == "w" and pos + 2 < len(toks) and toks[pos + 1] == ("p", "=") and toks[pos + 2] == ("p", "{"):
            name = toks[pos][1]
            pos += 2
            try:
                out[name] = table()
            except IndexError:
                break
        else:
            pos += 1
    return out


def _field(f):
    """{Name, Type, Nilable, Default} → "name: Type" (+ "?" when it can be nil, = default)."""
    if not isinstance(f, dict):
        return ""
    text = f"{f.get('Name', '?')}: {f.get('Type', '?')}" + ("?" if f.get("Nilable") else "")
    if f.get("Default") is not None:
        text += f" = {str(f['Default']).lower() if isinstance(f['Default'], bool) else f['Default']}"
    return text


def _docs(f):
    d = f.get("Documentation") if isinstance(f, dict) else None
    return " ".join(str(x) for x in d) if isinstance(d, list) else str(d or "")


def _entry(f):
    return {"args": [_field(a) for a in f.get("Arguments") or []],
            "returns": [_field(r) for r in f.get("Returns") or []], "doc": _docs(f)}


LUA_WORDS = {"and", "break", "do", "else", "elseif", "end", "false", "for", "function", "goto", "if", "in", "local",
             "nil", "not", "or", "repeat", "return", "then", "true", "until", "while", "self"}
CALL = re.compile(r"(?<![\w.:\"'])([A-Za-z_]\w*)\s*\(")
NS_CALL = re.compile(r"\b(C_\w+)\.(\w+)\s*\(")
METHOD = re.compile(r":\s*([A-Za-z_]\w*)\s*\(")
DEFINES = re.compile(r"\bfunction\s+[\w.]*[.:](\w+)\s*\(|\b(\w+)\s*=\s*function\b|\[\"(\w+)\"\]\s*=\s*function\b")
EVENT_REG = re.compile(r"\b(?:RegisterEvent|RegisterUnitEvent|UnregisterEvent|IsEventRegistered)\s*\(\s*[\"']([A-Z0-9_]+)")
XML_GLOBAL = re.compile(r'<\w+[^>]*?\sname="([A-Za-z_]\w*)"')
XML_TAG = re.compile(r"<([A-Z]\w+)[\s>/]")


def build_index(archive, ketho):
    """index.json's contents from Gethe's tar.gz (bytes, read – never unpacked) and Ketho's files ({name: text})."""
    functions, events, method_docs = {}, {}, {}
    calls, ns_calls, methods, event_names, tags, defined, deprecated = set(), set(), set(), set(), set(), set(), {}
    examples = {}
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tar:
        for member in tar:
            if not member.isfile() or not member.name.endswith((".lua", ".xml")) or member.size > 4_000_000:
                continue
            text = tar.extractfile(member).read().decode("utf-8", "replace")
            short = member.name.split("/Interface/AddOns/", 1)[-1]
            if DOCS in member.name and member.name.endswith(".lua"):
                for t in lua_tables(text).values():
                    if not isinstance(t, dict):
                        continue
                    ns = t.get("Namespace") if isinstance(t.get("Namespace"), str) else ""
                    for f in t.get("Functions") or []:
                        if isinstance(f, dict) and f.get("Name"):
                            if t.get("Type") == "ScriptObject":
                                method_docs.setdefault(f["Name"], _entry(f))
                            else:
                                functions[f"{ns}.{f['Name']}" if ns else f["Name"]] = _entry(f)
                    for e in t.get("Events") or []:
                        if isinstance(e, dict) and e.get("LiteralName"):
                            events[e["LiteralName"]] = {"payload": [_field(p) for p in e.get("Payload") or []],
                                                        "doc": _docs(e)}
                continue
            if member.name.endswith(".xml"):
                tags.update(XML_TAG.findall(text))
                defined.update(XML_GLOBAL.findall(text))   # frames and fonts with names (UIParent, GameFontNormal …)
                continue
            code = re.sub(r"--\[\[.*?\]\]|--[^\n]*", "", text, flags=re.S)
            for line in code.splitlines():
                for name in CALL.findall(line) if len(line) < LONG_LINE else []:
                    if name not in LUA_WORDS:
                        calls.add(name)
                        if name not in examples and len(line.strip()) < 140:
                            examples[name] = f"{line.strip()}  ({short})"
            defined.update(a or b for a, b in re.findall(r"^function\s+(\w+)\s*\(|^([A-Za-z_]\w*)\s*=", code, re.M))
            if "/Deprecated" in member.name or "/Blizzard_Deprecated" in member.name:
                # GetInventorySlotInfo = C_PaperDollInfo.GetInventorySlotInfo; – an old name kept for a while, and
                # only when the game's loadDeprecationFallbacks is on
                deprecated.update(re.findall(r"^\s*(\w+)\s*=\s*(C_\w+\.\w+)\s*;?\s*$", code, re.M))
                for name, body in re.findall(r"^\s*function\s+(\w+)\s*\([^)]*\)(.*?)^\s*end\b", code, re.M | re.S):
                    new = re.search(r"\b(C_\w+\.\w+)\s*\(", body)
                    deprecated[name] = new.group(1) if new else ""
            ns_calls.update(f"{a}.{b}" for a, b in NS_CALL.findall(code))
            methods.update(METHOD.findall(code))
            methods.update(next(x for x in m if x) for m in DEFINES.findall(code))
            event_names.update(EVENT_REG.findall(code))
    k = {name: lua_tables(text) for name, text in ketho.items()}
    api = [str(x) for x in k["GlobalAPI"].get("GlobalAPI", []) + k["GlobalAPI"].get("LuaAPI", [])
           + k["FrameXML"].get("FrameXML", [])]
    # Ketho's list has Region inheriting Region (29 Oct) – in the game it is ScriptRegion (SetPoint on a texture)
    widgets = {w: {"inherits": [str(x) if x != w else "ScriptRegion" for x in v.get("inherits") or []],
                   "methods": [str(x) for x in v.get("methods") or []]}
               for w, v in (k["WidgetAPI"].get("WidgetAPI") or {}).items() if isinstance(v, dict)}
    game_events = {str(e) for group in (k["Events"].get("Events") or {}).values() if isinstance(group, list) for e in group}
    globals_ = {n for n in api if "." not in n} | defined | {n for n in functions if "." not in n}
    namespaced = {n for n in api if "." in n} | ns_calls | {n for n in functions if "." in n}
    documented = set(functions)
    return {"fetched": int(time.time()), "functions": functions, "events": events, "method_docs": method_docs,
            "widgets": widgets, "globals": sorted(globals_ - set(deprecated)), "namespaced": sorted(namespaced),
            "deprecated": deprecated,
            "examples": {n: e for n, e in examples.items() if n in globals_ and n not in documented},
            "methods": sorted(methods | {m for w in widgets.values() for m in w["methods"]} | set(method_docs)),
            "event_names": sorted(event_names | set(events) | game_events),
            "frame_types": sorted(tags | set(widgets))}



# ── the fetch ──
def _get(url, timeout=120):
    req = urllib.request.Request(url, headers={"User-Agent": "GoblinAddon"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _read(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _write(data):
    os.makedirs(DATA, exist_ok=True)
    tmp = INDEX + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    os.replace(tmp, INDEX)


def _fetched(path):
    """When the index in the file was fetched (0 = does not exist). Reads only the start of the file."""
    try:
        with open(path, encoding="utf-8") as f:
            m = re.search(r'"fetched":\s*(\d+)', f.read(200))
        return int(m.group(1)) if m else 0
    except OSError:
        return 0


def info():
    """{fetched, interface, early} for our index, or None."""
    try:
        with open(INDEX + ".info", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        t = _fetched(INDEX)
        return {"fetched": t, "interface": 0, "early": False} if t else None


def _set_info(fetched, interface, early):
    os.makedirs(DATA, exist_ok=True)
    with open(INDEX + ".info", "w", encoding="utf-8") as f:
        json.dump({"fetched": fetched, "interface": interface, "early": early}, f)


def needed(interface):
    """Why the index needs fetching, or "" (what we have will do)."""
    i = info()
    if not i:
        return "missing"
    age = time.time() - i["fetched"]
    if age > MAX_AGE:
        return "old"
    if interface and i.get("interface") and i["interface"] != interface:
        return "patch"
    if i.get("early") and age > EARLY_AGE:
        return "early"
    return ""


def ensure(interface, net=True, force=False):
    """Makes sure the index exists and is current: fetched from the sources (net). Returns
    "" (unchanged), "fetched" or the error as text. Runs in a thread (the fetch takes half a minute).
    force = fetch from the sources now (Settings → Fetch now)."""
    why = "force" if force else needed(interface)
    if not why:
        return ""
    patch = why == "patch"   # fetched shortly after a patch: the sources may lag → again in a day
    if not net:
        return ""
    try:
        ketho = {name: _get(f"{KETHO}{name}.lua", 60).decode("utf-8", "replace") for name in KETHO_FILES}
        data = build_index(_get(SOURCE), ketho)
    except Exception as e:  # noqa: BLE001 – no network: the old one applies
        return str(e)[:200]
    if not data["widgets"] or len(data["globals"]) < 1000:
        return "the sources did not look as expected"
    _write(data)
    _set_info(data["fetched"], interface, patch)
    return "fetched"


_loaded = None   # (fetched, indexet)


def load():
    """The whole index (dict), or None. Reread when it has been fetched anew."""
    global _loaded
    i = info()
    if not i:
        return None
    if _loaded and _loaded[0] == i["fetched"]:
        return _loaded[1]
    data = _read(INDEX)
    _loaded = (i["fetched"], data) if data else None
    return data


# ── the extract for the editor ──
# Lua 5.1's libraries that the game has (the names are in the index, but without arguments): the parameter help and the hover
LUA51 = {
    "string.format": ("formatstring, ...", "string"), "string.sub": ("s, i, j", "string"),
    "string.find": ("s, pattern, init, plain", "start, end, ..."), "string.match": ("s, pattern, init", "..."),
    "string.gmatch": ("s, pattern", "iterator"), "string.gsub": ("s, pattern, repl, n", "string, count"),
    "string.len": ("s", "number"), "string.lower": ("s", "string"), "string.upper": ("s", "string"),
    "string.rep": ("s, n", "string"), "string.reverse": ("s", "string"), "string.byte": ("s, i, j", "..."),
    "string.char": ("...", "string"), "string.join": ("sep, ...", "string"), "string.split": ("sep, s, limit", "..."),
    "string.trim": ("s, chars", "string"),
    "math.floor": ("x", "number"), "math.ceil": ("x", "number"), "math.abs": ("x", "number"),
    "math.max": ("x, ...", "number"), "math.min": ("x, ...", "number"), "math.random": ("m, n", "number"),
    "math.sqrt": ("x", "number"), "math.pow": ("x, y", "number"), "math.fmod": ("x, y", "number"),
    "math.modf": ("x", "int, frac"), "math.log": ("x", "number"),
    "math.exp": ("x", "number"), "math.sin": ("x", "number"), "math.cos": ("x", "number"), "math.rad": ("deg", "number"),
    "math.deg": ("rad", "number"), "math.atan2": ("y, x", "number"),
    "table.insert": ("t, pos, value", ""), "table.remove": ("t, pos", "value"), "table.concat": ("t, sep, i, j", "string"),
    "table.sort": ("t, comp", ""), "table.wipe": ("t", "t"), "table.getn": ("t", "number"),
    "bit.band": ("x, ...", "number"), "bit.bor": ("x, ...", "number"), "bit.bxor": ("x, ...", "number"),
    "bit.bnot": ("x", "number"), "bit.lshift": ("x, n", "number"), "bit.rshift": ("x, n", "number"),
    "coroutine.create": ("f", "co"), "coroutine.resume": ("co, ...", "ok, ..."), "coroutine.yield": ("...", "..."),
    "coroutine.status": ("co", "string"), "coroutine.wrap": ("f", "function"),
    "os.time": ("t", "number"), "os.date": ("format, time", "string|table"), "os.clock": ("", "number"),
}


def _lua51(funcs):
    for n, (args, rets) in LUA51.items():
        if n not in funcs:
            funcs[n] = [[x.strip() for x in args.split(",") if x.strip()], [x.strip() for x in rets.split(",") if x.strip()], ""]
    return funcs


def editor_json():
    """What the editor needs, as JSON text ("" = no index yet):
    f = documented functions {name: [arguments, return values, text]}, g = global names, n = the C_… functions,
    e = the events {name: [payload, text]}, w = the frame types {name: [inherits, methods]}, md = the methods' documentation,
    d = old names {name: new}, x = examples from Blizzard's code (undocumented), ft = frame types for CreateFrame."""
    data = _read(INDEX)
    if not data:
        return ""
    ev = {n: [v["payload"], v["doc"]] for n, v in data["events"].items()}
    for n in data["event_names"]:
        ev.setdefault(n, None)
    out = {"fetched": data["fetched"],
           "f": _lua51({n: [v["args"], v["returns"], v["doc"]] for n, v in data["functions"].items()}),
           "g": data["globals"], "n": data["namespaced"], "e": ev,
           "w": {n: [v["inherits"], v["methods"]] for n, v in data["widgets"].items()},
           "md": {n: [v["args"], v["returns"], v["doc"]] for n, v in data["method_docs"].items()},
           "d": data["deprecated"], "x": data["examples"],
           "ft": sorted(w for w in data["widgets"] if w not in ABSTRACT)}
    return json.dumps(out, ensure_ascii=False, separators=(",", ":"))
