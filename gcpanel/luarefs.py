"""Where a name is used, and Rename (Dec 2026) – the editor's Shift+F12 and F2.

Reads the Lua code for real (a small parser of our own, plain Python, nothing to install), not as text: a local variable is
followed in its scope, and a field in the table it belongs to, also in other files. symbols.py's names are used for that:
`local _, ns = ...` is "@ns" in every file, `local db = ns.db` is "@ns.db", AceAddon objects and modules. A table made
locally and handed over (`local M = {}  ns.M = M`) is "@ns.M".

What cannot be tied to anything (a function's parameter, the result of a call, a name in a string or in XML) is never guessed:
uses() lists it as "maybe", rename_plan() leaves it alone and says where it is. The plan parses the result again and stops if
another variable would have been mixed up. Only reads, apart from the release.Plan the user approves.
"""
import os
import re
import threading

from . import search, symbols
from .i18n import t as tr
from .release import Plan

MAX_MAYBE = 200
KEYWORDS = frozenset("and break do else elseif end false for function goto if in local nil not or repeat return then true "
                     "until while".split())
IDENT = re.compile(r"[A-Za-z_]\w*", re.A)
TOKEN = re.compile(r"""
    (?P<skip>\s+|--\[(?P<c>=*)\[.*?\](?P=c)\]|--(?!\[=*\[)[^\n]*)
  | (?P<name>[A-Za-z_][A-Za-z0-9_]*)
  | (?P<str>"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|\[(?P<s>=*)\[.*?\](?P=s)\])
  | (?P<num>0[xX][0-9a-fA-F.]+(?:[pP][+-]?\d+)?|(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)
  | (?P<op>\.\.\.|\.\.|==|~=|<=|>=|<<|>>|//|::|[-+*/%^\#<>=(){}\[\];:,.&|~])
""", re.X | re.S)
BINARY = frozenset(["+", "-", "*", "/", "%", "^", "..", "==", "~=", "<=", ">=", "<", ">", "and", "or", "//", "&", "|", "~", "<<", ">>"])

_lock = threading.Lock()
_files = {}   # path → ((mtime, size, the addon's names), Parsed)


class LuaError(Exception):
    def __init__(self, line):
        super().__init__(line)
        self.line = line


class Var:
    __slots__ = ("name", "off", "param", "top", "values", "exports", "owner", "path")

    def __init__(self, name, off, param=False, top=False):
        self.name, self.off, self.param, self.top = name, off, param, top
        self.values = []      # what it is set to (one value = it always stands for that)
        self.exports = []     # where it is handed over: ns.M = M
        self.owner = None     # self in function X:Y(): the node X
        self.path = None


class Table:
    __slots__ = ("owner",)

    def __init__(self):
        self.owner = None     # the node it is put in


# Nodes: ("id", name, Var or None) | ("index", node, name) | ("table", Table) | ("or", [nodes]) | ("call", node, [args]) |
# ("str", text) | ("nil",) | None = something else. Records: [offset, name, kind, Var or node, defined here, in quotes].
class Parser:
    def __init__(self, text):
        self.text = text
        self.toks = []
        pos, end = 0, len(text)
        if text.startswith("\ufeff"):
            pos = 1
        if text.startswith("#", pos):
            pos = text.find("\n", pos) if "\n" in text else end
        while pos < end:
            m = TOKEN.match(text, pos)
            if not m:
                raise LuaError(text.count("\n", 0, pos) + 1)
            pos = m.end()
            kind = m.lastgroup
            if m.group("skip") is None:
                kind = "name" if m.group("name") else "str" if m.group("str") else "num" if m.group("num") else "op"
                word = m.group()
                if kind == "name" and word in KEYWORDS:
                    kind = "op"
                self.toks.append((kind, word, m.start()))
        self.toks.append(("eof", "", end))
        self.i = 0
        self.scopes = []
        self.recs, self.strings, self.assigns = [], [], []
        self.block(top=True)
        if self.toks[self.i][0] != "eof":
            self.fail()
        self.recs.sort(key=lambda r: r[0])

    # ── tokens ──
    def fail(self):
        raise LuaError(self.text.count("\n", 0, self.toks[self.i][2]) + 1)

    def at(self, word):
        k, w, _ = self.toks[self.i]
        return k == "op" and w == word

    def take(self, word):
        if self.at(word):
            self.i += 1
            return True
        return False

    def need(self, word):
        if not self.take(word):
            self.fail()

    def name(self):
        k, w, off = self.toks[self.i]
        if k != "name":
            self.fail()
        self.i += 1
        return w, off

    # ── scopes ──
    def declare(self, name, off, param=False, top=False, implicit=False):
        v = Var(name, off, param, top)
        self.scopes[-1][name] = v
        if not implicit:
            self.recs.append([off, name, "L", v, True, False])
        return v

    def find(self, name):
        for s in reversed(self.scopes):
            if name in s:
                return s[name]
        return None

    def use(self, name, off):
        v = self.find(name)
        self.recs.append([off, name, "L" if v else "G", v, False, False])
        return ("id", name, v)

    def member(self, base, name, off, quoted=False, defined=False):
        if IDENT.fullmatch(name):
            self.recs.append([off, name, "M", base, defined, quoted])
        return ("index", base, name)

    # ── statements ──
    def block(self, top=False, until=False):
        self.scopes.append({})
        while True:
            k, w, _ = self.toks[self.i]
            if k == "eof" or k == "op" and w in ("end", "else", "elseif", "until"):
                break
            self.statement(top)
        if until:   # the condition sees the block's local names
            self.need("until")
            self.expr()
        self.scopes.pop()

    def statement(self, top):
        k, w, _ = self.toks[self.i]
        if k == "op":
            self.i += 1
            if w == ";" or w == "break":
                return
            if w == "::":
                self.name()
                return self.need("::")
            if w == "goto":
                self.name()
                return
            if w == "do":
                self.block()
                return self.need("end")
            if w == "while":
                self.expr()
                self.need("do")
                self.block()
                return self.need("end")
            if w == "repeat":
                return self.block(until=True)
            if w == "if":
                while True:
                    self.expr()
                    self.need("then")
                    self.block()
                    if self.take("elseif"):
                        continue
                    if self.take("else"):
                        self.block()
                    return self.need("end")
            if w == "for":
                return self.loop()
            if w == "function":
                return self.function_statement()
            if w == "local":
                return self.local(top)
            if w == "return":
                k2, w2, _ = self.toks[self.i]
                if not (k2 == "eof" or k2 == "op" and w2 in ("end", "else", "elseif", "until", ";")):
                    self.exprs()
                return
            self.i -= 1
        start = len(self.recs)
        node = self.suffixed()
        if not (self.at("=") or self.at(",")):
            if not node or node[0] != "call":
                self.fail()
            return
        targets = [(node, len(self.recs) - 1)]
        while self.take(","):
            node = self.suffixed()
            targets.append((node, len(self.recs) - 1))
        self.need("=")
        for node, r in targets:   # the target's own record is the last one it made
            if not node or node[0] not in ("id", "index"):
                self.fail()
            if r >= start:
                rec = self.recs[r]
                if rec[1] == (node[1] if node[0] == "id" else node[2]):
                    rec[4] = True
        values = self.exprs()
        for n, (node, _) in enumerate(targets):
            self.assign(node, values[n] if n < len(values) else None)

    def assign(self, target, value):
        """target = value: tables get their owner, a local table handed over remembers where."""
        self.assigns.append((target, value))
        if target[0] == "id" and target[2]:
            target[2].values.append(value)
        t = _table_of(value)
        if t and t.owner is None:
            t.owner = target
        if value and value[0] == "id" and value[2] and _root(target) is not value[2]:
            value[2].exports.append(target)

    def loop(self):
        names = [self.name()]
        if self.take("="):
            self.exprs()
        else:
            while self.take(","):
                names.append(self.name())
            self.need("in")
            self.exprs()
        self.need("do")
        self.scopes.append({})
        for n, off in names:
            self.declare(n, off, param=True)
        self.block()
        self.scopes.pop()
        self.need("end")

    def function_statement(self):
        n, off = self.name()
        node = self.use(n, off)
        owner = None
        while self.at(".") or self.at(":"):
            method = self.at(":")
            self.i += 1
            n, off = self.name()
            if method:
                owner = node
            node = self.member(node, n, off)
            if method:
                break
        self.recs[-1][4] = True
        self.assign(node, ("function",))
        self.body(owner)

    def local(self, top):
        if self.take("function"):
            n, off = self.name()
            self.declare(n, off, top=top).values.append(("function",))
            return self.body()
        names = [self.name()]
        self.attrib()
        while self.take(","):
            names.append(self.name())
            self.attrib()
        values = self.exprs() if self.take("=") else []
        for i, (n, off) in enumerate(names):   # after the values: local x = x is the outer x
            v = self.declare(n, off, top=top)
            if i < len(values):
                if values[i] != ("nil",):
                    self.assign(("id", n, v), values[i])
            elif values:
                v.values.append(None)          # from a call or ...

    def attrib(self):
        if self.take("<"):
            self.name()
            self.need(">")

    def body(self, owner=None):
        self.need("(")
        self.scopes.append({})
        if owner:
            self.declare("self", -1, param=True, implicit=True).owner = owner
        while not self.take(")"):
            if not self.take("..."):
                n, off = self.name()
                self.declare(n, off, param=True)
            if not self.at(")"):
                self.need(",")
        self.block()
        self.scopes.pop()
        self.need("end")

    # ── expressions (the order of the operators does not matter here) ──
    def exprs(self):
        out = [self.expr()]
        while self.take(","):
            out.append(self.expr())
        return out

    def expr(self):
        nodes, ops = [], []
        while True:
            unary = False
            while self.at("not") or self.at("-") or self.at("#") or self.at("~"):
                self.i += 1
                unary = True
            node = self.simple()
            nodes.append(None if unary else node)
            k, w, _ = self.toks[self.i]
            if k != "op" or w not in BINARY:
                break
            ops.append(w)
            self.i += 1
        if not ops:
            return nodes[0]
        return ("or", nodes) if all(o == "or" for o in ops) else None

    def simple(self):
        k, w, off = self.toks[self.i]
        if k == "num":
            self.i += 1
            return None
        if k == "str":
            self.i += 1
            return self.string(w, off)
        if k == "op":
            if w in ("nil", "true", "false", "..."):
                self.i += 1
                return ("nil",) if w == "nil" else None
            if w == "{":
                return self.table()
            if w == "function":
                self.i += 1
                self.body()
                return ("function",)
        return self.suffixed()

    def string(self, w, off):
        if w[0] == "[":
            n = w.index("[", 1) + 1
            text = w[n:-n]
        else:
            text = w[1:-1]
            if IDENT.fullmatch(text):
                self.strings.append((off + 1, text))
        return ("str", text)

    def key(self, base, defined=False):
        """[ … ] after the bracket: a text in quotes is a name (t["name"]), otherwise unknown."""
        k, w, off = self.toks[self.i]
        k2, w2, _ = self.toks[self.i + 1]
        if k == "str" and w[0] in "\"'" and k2 == "op" and w2 == "]":
            self.i += 2
            return self.member(base, w[1:-1], off + 1, True, defined)
        self.expr()
        self.need("]")
        return None

    def table(self):
        self.need("{")
        t = Table()
        base = ("table", t)
        while not self.take("}"):
            k, w, off = self.toks[self.i]
            k2, w2, _ = self.toks[self.i + 1]
            node = None
            if k == "name" and k2 == "op" and w2 == "=":
                self.i += 2
                node = self.member(base, w, off, defined=True)
            elif self.take("["):
                node = self.key(base, defined=True)
                self.need("=")
            value = self.expr()
            inner = _table_of(value)
            if node and inner and inner.owner is None:
                inner.owner = node
            if node and value and value[0] == "id" and value[2]:
                value[2].exports.append(node)
            if not self.at("}") and not self.take(",") and not self.take(";"):
                self.fail()
        return base

    def suffixed(self):
        if self.take("("):
            node = self.expr()
            self.need(")")
        else:
            node = self.use(*self.name())
        while True:
            k, w, off = self.toks[self.i]
            if k == "str" or k == "op" and w in ("(", "{"):
                node = ("call", node, self.args())
            elif k != "op":
                return node
            elif w == ".":
                self.i += 1
                node = self.member(node, *self.name())
            elif w == "[":
                self.i += 1
                node = self.key(node) or ("index", None, "")
            elif w == ":":
                self.i += 1
                node = ("call", self.member(node, *self.name()), self.args())
            else:
                return node

    def args(self):
        k, w, off = self.toks[self.i]
        if k == "str":
            self.i += 1
            return [self.string(w, off)]
        if self.at("{"):
            return [self.table()]
        self.need("(")
        if self.take(")"):
            return []
        out = self.exprs()
        self.need(")")
        return out


def _table_of(node):
    """The table a value makes: {…}, X or {…}, setmetatable({…}, …)."""
    if not node:
        return None
    if node[0] == "table":
        return node[1]
    if node[0] == "or" and node[1][-1] and node[1][-1][0] == "table":
        return node[1][-1][1]
    if node[0] == "call" and node[1] and node[1][0] == "id" and node[1][1] == "setmetatable" and node[2]:
        return _table_of(node[2][0])
    return None


def _root(node):
    while node and node[0] == "index":
        node = node[1]
    return node[2] if node and node[0] == "id" else None


class Parsed:
    """A file: recs = [(offset, name, kind, base, defined here, in quotes, the variable's offset)], kind L(ocal), G(lobal),
    M(ember). base for M = the table's path; "<123>…" = the file's own table, "(123)…" = something local GA cannot see into
    (a parameter, a call's result), "?" = nothing known."""

    def __init__(self, text, own=()):
        self.error = 0
        self.recs, self.strings, self.saved = [], [], []
        self.names, _, self.ace_ns = symbols._names(text, text.split("\n"), own)
        try:
            p = Parser(text)
        except LuaError as e:
            self.error = e.line
            return
        except RecursionError:
            self.error = 1
            return
        self._given = {}
        for r in p.recs:   # the names at the top of the file: the first declaration
            if r[2] == "L" and r[3].top and r[4] and r[1] in self.names:
                self._given.setdefault(r[1], r[3])
        self.strings = p.strings
        self.recs = [(off, name, kind,
                      (self._path(ref) or "?") if kind == "M" else "",
                      defined, quoted, ref.off if kind == "L" else 0)
                     for off, name, kind, ref, defined, quoted in p.recs]
        # _G.X and _G["X"] are the global X
        self.recs = [(r[0], r[1], "G", "", *r[4:]) if r[2] == "M" and r[3] == "_G" else r for r in self.recs]
        for target, value in p.assigns:   # what holds saved settings: db = MySavedDB, LibStub("AceDB-3.0"):New("MySavedDB")
            if not value:
                continue
            src = []
            if value[0] in ("id", "index"):
                src = [self._path(value)]
            elif value[0] == "or":
                src = [self._path(v) for v in value[1] if v and v[0] in ("id", "index")]
            elif value[0] == "call":
                src = [a[1] for a in value[2] if a and a[0] == "str"]
                src += [self._path(a) for a in value[2] if a and a[0] in ("id", "index")]
            to = self._path(target)
            if to:
                self.saved += [(s, to) for s in src if s]

    def _path(self, node, depth=0):
        if not node or depth > 40:
            return None
        if node[0] == "id":
            return self._var(node[2], depth + 1) if node[2] else node[1]
        if node[0] == "table":
            return self._path(node[1].owner, depth + 1)
        if node[0] == "index":
            b = self._path(node[1], depth + 1)
            return None if not b or not node[2] else node[2] if b == "_G" else b + "." + node[2]
        return None

    def _var(self, v, depth):
        if v.path:
            return v.path
        v.path = f"({v.off})"   # if it leads back to itself
        found = None
        if v.owner:
            found = self._path(v.owner, depth)
        elif self._given.get(v.name) is v:
            found = self.names[v.name]
        elif not v.param and len(v.values) == 1:
            val = v.values[0]
            if val and val[0] in ("id", "index"):
                found = self._path(val, depth)
            elif val and val[0] == "or" and len(val[1]) == 2 and _table_of(val):
                found = self._path(val[1][0], depth)
            if not found and val and val[0] in ("table", "call", "or"):
                for e in v.exports:
                    found = self._path(e, depth)
                    if found and not found.startswith("("):
                        break
                    found = None
            if not found and _table_of(val):
                found = f"<{v.off}>"
        v.path = found or v.path
        return v.path


# ── the addon ──
def _parsed(path, text, own):
    try:
        st = os.stat(path)
        stamp = (st.st_mtime_ns, st.st_size, own)
    except OSError:
        return Parsed(text, own)
    with _lock:
        hit = _files.get(path)
    if hit and hit[0] == stamp:
        return hit[1]
    res = Parsed(text, own)
    with _lock:
        _files[path] = (stamp, res)
    return res


def _load(addon, rel=None, text=None):
    """({file: (text, Parsed)}, {xml file: text}, ns is the AceAddon object). rel/text = the file as it stands in the editor."""
    own = symbols._own(addon)
    lua, xml = {}, {}
    for path in search._files(addon.workdir):
        low = path.lower()
        if not low.endswith((".lua", ".xml")):
            continue
        r = os.path.relpath(path, addon.workdir).replace(os.sep, "/")
        now = text if r == rel and text is not None else search._text(path)
        if now is None:
            continue
        if low.endswith(".xml"):
            xml[r] = now
        else:
            lua[r] = (now, Parsed(now, own) if r == rel and text is not None else _parsed(path, now, own))
    if rel not in lua and text is not None:   # a file in libs or tests opened in the editor
        lua[rel] = (text, Parsed(text, own))
    return lua, xml, any(p.ace_ns for _, p in lua.values())


def _base(b, rel, ace):
    if ace and b.startswith("@ace:*"):
        b = "@ns" + b[6:]
    return rel + b if b[0] in "<(" else b


def _key(r, rel, ace):
    off, name, kind, base, _, _, var = r
    if kind == "L":
        return ("L", rel, var)
    if kind == "G":
        return ("G", name)
    return ("M", _base(base, rel, ace), name)


def _vague(r):
    return r[2] == "M" and r[3][0] in "?("


def _offset(text, line, col):
    """line and column (1-based, UTF-16 as Monaco counts) → offset."""
    start = 0
    for _ in range(line - 1):
        i = text.find("\n", start)
        if i < 0:
            return len(text)
        start = i + 1
    units = col - 1
    while units > 0 and start < len(text) and text[start] != "\n":
        units -= 2 if ord(text[start]) > 0xFFFF else 1
        start += 1
    return start


def _at(parsed, off):
    for r in parsed.recs:
        if r[0] <= off <= r[0] + len(r[1]):
            return r
    return None


def _hits(text, places):
    """[(offset, length)] → rows like search.find."""
    rows = {}
    for off, n in places:
        start = text.rfind("\n", 0, off) + 1
        rows.setdefault(start, []).append((off - start, off - start + n))
    out = []
    for start, spans in sorted(rows.items()):
        end = text.find("\n", start)
        line = text[start:end if end >= 0 else len(text)].rstrip("\r")
        spans.sort()
        snip, shown = search._snippet(line, spans)
        out.append({"line": text.count("\n", 0, start) + 1, "col": spans[0][0] + 1, "text": snip, "spans": shown})
    return out


def _find(addon, rel, text, line, col):
    """What the cursor is on and everything that is, or may be, the same. {error} or {rec, key, lua, xml, ace, same, maybe}."""
    lua, xml, ace = _load(addon, rel, text)
    if rel not in lua:
        return {"error": tr("Could not read the file.")}
    text, parsed = lua[rel]
    if parsed.error:
        return {"error": tr("The code cannot be read – there is an error around line {line}. Fix it first.", line=parsed.error)}
    rec = _at(parsed, _offset(text, line, col))
    if not rec:
        return {"error": tr("Put the cursor on a name first.")}
    name, key = rec[1], _key(rec, rel, ace)
    unknown = rec[2] == "M" and rec[3][0] == "?"
    vague = _vague(rec)
    same, maybe, broken = {}, {}, []
    for f, (t, p) in lua.items():
        if p.error:
            if key[0] != "L" and re.search(r"\b" + re.escape(name) + r"\b", t):
                broken.append((f, p.error))
            continue
        taken = set()
        for r in p.recs:
            if r[1] != name:
                continue
            taken.add(r[0])
            if _key(r, f, ace) == key and not (unknown and r != rec):
                same.setdefault(f, []).append(r)
            elif r[2] == "M" and key[0] == "M" and (vague or _vague(r)):
                maybe.setdefault(f, []).append((r[0], len(name)))
        if key[0] != "L":
            for off, s in p.strings:
                if s == name and off not in taken:
                    maybe.setdefault(f, []).append((off, len(name)))
    if key[0] != "L":
        word = re.compile(r"(?<!\w)" + re.escape(name) + r"(?!\w)")
        for f, t in xml.items():
            found = [(m.start(), len(name)) for m in word.finditer(t)]
            if found:
                maybe[f] = found
    return {"error": "", "rec": rec, "key": key, "lua": lua, "xml": xml, "ace": ace, "same": same, "maybe": maybe,
            "broken": broken}


def uses(addon, rel, text, line, col):
    """{name, total, files: [{file, hits}], maybe: [{file, hits}], maybeTotal, error} – hits as in search.find.
    text = the file as it stands in the editor (even unsaved)."""
    d = _find(addon, rel, text, line, col)
    if d["error"]:
        return {"name": "", "files": [], "maybe": [], "total": 0, "maybeTotal": 0, "error": d["error"]}
    n = len(d["rec"][1])

    def order(files):
        return sorted(files, key=lambda f: (f != rel, f))
    files = [{"file": f, "hits": _hits(d["lua"][f][0], [(r[0], n) for r in d["same"][f]])} for f in order(d["same"])]
    maybe, left = [], MAX_MAYBE
    for f in order(d["maybe"]):
        t = d["lua"][f][0] if f in d["lua"] else d["xml"][f]
        hits = _hits(t, d["maybe"][f])[:left]
        left -= len(hits)
        if hits:
            maybe.append({"file": f, "hits": hits})
    return {"name": d["rec"][1], "files": files, "maybe": maybe, "error": "",
            "total": sum(len(v) for v in d["same"].values()), "maybeTotal": sum(len(v) for v in d["maybe"].values())}


# ── rename ──
SAVED = re.compile(r"^##\s*SavedVariables(?:PerCharacter)?\s*:\s*(.+)$", re.M | re.I)


def _saved(addon):
    out = set()
    for path in search._files(addon.workdir):
        if path.lower().endswith(".toc"):
            for m in SAVED.finditer(search._text(path) or ""):
                out.update(x for x in re.split(r"[\s,]+", m.group(1).strip()) if x)
    return out


def _is_saved(base, saved, lua, ace):
    """Whether the table base is (part of) something the game saves between sessions."""
    links = [(_base(a, f, ace), _base(b, f, ace)) for f, (_, p) in lua.items() for a, b in p.saved]
    known = set(saved)
    for _ in range(4):   # ns.db = MyDB, then local p = ns.db.profile …
        more = {b for a, b in links if any(a == k or a.startswith(k + ".") for k in known)} - known
        if not more:
            break
        known |= more
    return any(base == k or base.startswith(k + ".") for k in known)


def _bindings(parsed):
    """Which variable every bare name belongs to, in order: ("G", name) or ("L", the declaration's place in the order)."""
    recs = [r for r in parsed.recs if r[2] in "LG"]
    place = {r[0]: i for i, r in enumerate(recs)}
    return recs, [("G", r[1]) if r[2] == "G" else ("L", place.get(r[6], -1)) for r in recs]


def _places(files, limit=8):
    """"Core.lua:12, UI.xml:3 …" for {file: [line, …]}."""
    flat = [f"{f}:{n}" for f in sorted(files) for n in sorted(set(files[f]))]
    return ", ".join(flat[:limit]) + (" …" if len(flat) > limit else "")


def rename_plan(addon, rel, line, col, new):
    """Plan: give the name at line/col in the file rel a new name everywhere GA knows it is the same one."""
    new = (new or "").strip()
    p = Plan(tr("Rename in {name}", name=addon.name))
    if not IDENT.fullmatch(new) or new in KEYWORDS:
        p.blockers.append(tr("\"{name}\" cannot be a name in Lua (letters, digits and _, not first a digit).", name=new))
        return p
    d = _find(addon, rel, None, line, col)
    if d["error"]:
        p.blockers.append(d["error"])
        return p
    rec, key, lua, ace = d["rec"], d["key"], d["lua"], d["ace"]
    old = rec[1]
    p.title = tr("Rename {old} to {new}", old=old, new=new)
    if new == old:
        p.blockers.append(tr("It is already called {name}.", name=new))
        return p
    if rec[2] == "L" and rec[6] < 0:
        p.blockers.append(tr("self comes from the function's colon (function X:Y) and cannot be renamed."))
        return p
    if not any(r[4] for recs in d["same"].values() for r in recs):
        p.blockers.append(tr("{name} is not made in the addon's own code as far as GoblinAddon can see – it may belong to the game or a library. Put the cursor where it is defined and try again.", name=old))  # noqa: E501
        return p
    saved = _saved(addon)
    if rec[2] == "G" and old in saved:
        p.blockers.append(tr("{name} is in the toc file's SavedVariables: with another name the players' saved settings are lost.", name=old))
        return p
    if rec[2] == "M" and _is_saved(key[1], saved, lua, ace):
        p.warnings.append(tr("{name} is saved between sessions (SavedVariables): what players have already saved stays under the old name.", name=old))
    for f, n in d["broken"]:
        p.blockers.append(tr("{file} cannot be read (an error around line {line}) and mentions {name}. Fix it first.", file=f, line=n, name=old))
    # is the new name taken?
    if key[0] != "L":
        other = ("G", new) if key[0] == "G" else ("M", key[1], new)
        taken = {f: [t.count("\n", 0, r[0]) + 1 for r in q.recs if r[1] == new and _key(r, f, ace) == other]
                 for f, (t, q) in lua.items()}
        taken = {f: v for f, v in taken.items() if v}
        if taken:
            p.blockers.append(tr("{name} is already used: {places}. Pick another name.", name=new, places=_places(taken)))
    if p.blockers:
        return p
    own, count = symbols._own(addon), 0
    for f, recs in d["same"].items():
        text, parsed = lua[f]
        out, at = [], 0
        for r in recs:
            out += [text[at:r[0]], new]
            at = r[0] + len(old)
        after = "".join(out) + text[at:]
        # read the result again: every name must still belong to the same variable
        was, before = _bindings(parsed)
        now = Parsed(after, own)
        want = [("G", new) if b == ("G", old) and key == ("G", old) else b for b in before]
        got = _bindings(now)[1] if not now.error else []
        if want != got:
            bad = next((i for i, (a, b) in enumerate(zip(want, got)) if a != b), 0)
            p.blockers.append(tr("{file} line {line}: another variable is already called {name} there, and the two would be mixed up. Pick another name.",  # noqa: E501
                                 file=f, line=text.count("\n", 0, was[bad][0]) + 1 if was else 1, name=new))
            return p
        p.files[f] = (text, after)
        count += len(recs)
    p.notes.append(tr("{n} places in one file.", n=count) if len(p.files) == 1
                   else tr("{n} places in {files} files.", n=count, files=len(p.files)))
    if d["maybe"]:
        where = {f: [(lua[f][0] if f in lua else d["xml"][f]).count("\n", 0, off) + 1 for off, _ in v] for f, v in d["maybe"].items()}
        p.warnings.append(tr("Not changed, look at these yourself – the same name, but GoblinAddon cannot tell whether it is the same thing: {places}",  # noqa: E501
                             places=_places(where)))
    p.notes.append(tr("Nothing is committed – Push takes the change along. Reload in the game with /reload."))
    return p
