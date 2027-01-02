"""Look up WoW's API for the AI in the chat (Dec 2026): a short answer from GoblinAddon's own copy of the API
(wowapi.py, state/wowapi/index.json) instead of a web search – a few lines instead of thousands of tokens, and for the
patch the user actually runs.

The AI runs it as a command (proc.api_argv, the line in claude_run.panel_note):
    goblinaddon.py --api NAME [NAME …]       exact names: C_Container.GetContainerItemInfo, GetItemInfo, BAG_UPDATE,
                                             Button, Frame:SetPoint / :SetPoint
    goblinaddon.py --api --search WORD …     names containing the word (functions, events, frame types, methods)
Only reads. The answer is in English (it is for the AI, not the window).
"""
import difflib
import time

from . import wowapi

MAX_SEARCH = 40      # names per search word
MAX_METHODS = 60     # own methods listed for a frame type
MAX_TYPES = 12       # frame types listed for a method


def _sig(name, v):
    args = ", ".join(v.get("args") or [])
    rets = ", ".join(v.get("returns") or [])
    s = f"{name}({args})" + (f" -> {rets}" if rets else "")
    doc = (v.get("doc") or "").strip()
    return s + (f"\n  {doc}" if doc else "")


class _Index:
    def __init__(self, data):
        self.d = data
        self.funcs = data.get("functions") or {}
        self.events = data.get("events") or {}
        self.event_names = set(data.get("event_names") or []) | set(self.events)
        self.widgets = data.get("widgets") or {}
        self.mdocs = data.get("method_docs") or {}
        self.deprecated = data.get("deprecated") or {}
        self.examples = data.get("examples") or {}
        g = data.get("globals") or []
        self.names = set(data.get("namespaced") or []) | set(g if isinstance(g, list) else g.keys()) | set(self.funcs)
        self._lower = None

    def types_with(self, method):
        """The frame types that have the method themselves (not only by inheritance)."""
        return sorted(w for w, v in self.widgets.items() if method in (v.get("methods") or []))

    def all_methods(self, wtype):
        """The type's methods with what it inherits."""
        seen, out, todo = set(), [], [wtype]
        while todo:
            t = todo.pop(0)
            if t in seen or t not in self.widgets:
                continue
            seen.add(t)
            out += self.widgets[t].get("methods") or []
            todo += self.widgets[t].get("inherits") or []
        return set(out)

    def lower(self):
        if self._lower is None:
            pool = self.names | self.event_names | set(self.widgets) | set(self.deprecated)
            pool |= {":" + m for m in self.mdocs}
            self._lower = sorted((n.lower(), n) for n in pool)
        return self._lower


def _method(ix, q):
    wtype, _, m = q.partition(":")
    if wtype and wtype not in ix.widgets:
        return f"{q}: unknown frame type {wtype}."
    if wtype and m not in ix.all_methods(wtype):
        return f"{q}: {wtype} has no method {m} (not even inherited)."
    if not wtype and m not in ix.mdocs and not ix.types_with(m):
        return None
    head = _sig(f"{wtype}:{m}", ix.mdocs[m]) if m in ix.mdocs else f"{wtype}:{m} exists (undocumented)"
    types = ix.types_with(m)
    if types:
        more = f" (+{len(types) - MAX_TYPES} more)" if len(types) > MAX_TYPES else ""
        head += f"\n  defined on: {', '.join(types[:MAX_TYPES])}{more}"
    return head


def _one(ix, q):
    q = q.strip()
    if not q:
        return ""
    if ":" in q:
        r = _method(ix, q)
        if r:
            return r
    out = []
    if q in ix.deprecated:
        new = ix.deprecated[q]
        out.append(f"{q} is deprecated (removed or going away) – use {new}")
        if new in ix.funcs:
            out.append(_sig(new, ix.funcs[new]))
        return "\n".join(out)
    if q in ix.funcs:
        out.append(_sig(q, ix.funcs[q]))
    elif q in wowapi.LUA51:
        args, rets = wowapi.LUA51[q]
        out.append(f"{q}({args})" + (f" -> {rets}" if rets else "") + "  (Lua 5.1)")
    elif q in ix.names:
        ex = ix.examples.get(q)
        out.append(f"{q} exists (undocumented)" + (f"\n  example: {ex}" if ex else ""))
    if q in ix.event_names:
        ev = ix.events.get(q)
        pay = ", ".join(ev.get("payload") or []) if ev else ""
        out.append(f"event {q}: " + (pay or "no payload") + (f"\n  {ev['doc']}" if ev and ev.get("doc") else ""))
    if q in ix.widgets:
        w = ix.widgets[q]
        own = w.get("methods") or []
        inh = ", ".join(w.get("inherits") or []) or "nothing"
        more = f" (+{len(own) - MAX_METHODS} more)" if len(own) > MAX_METHODS else ""
        out.append(f"frame type {q}: inherits {inh}; own methods: {', '.join(own[:MAX_METHODS]) or 'none'}{more}")
    if out:
        return "\n".join(out)
    same = sorted(n for n in ix.names if n.endswith("." + q))   # GetItemInfo → C_Item.GetItemInfo
    close = same + [n for n in difflib.get_close_matches(q, [n for _, n in ix.lower()], n=6, cutoff=0.75) if n not in same]
    close = close[:6]
    return f"{q}: not in WoW's API" + (f" – did you mean: {', '.join(close)}" if close else "") + "."


def _search(ix, word):
    w = word.lower().strip()
    if not w:
        return ""
    hits = sorted((n for low, n in ix.lower() if w in low), key=lambda n: (n not in ix.funcs, n.lower()))   # documented first
    if not hits:
        return f"search {word}: nothing."
    shown = hits[:MAX_SEARCH]
    more = f"\n  (+{len(hits) - MAX_SEARCH} more – search for something narrower)" if len(hits) > MAX_SEARCH else ""
    return f"search {word}: " + ", ".join(shown) + more


def lookup(args):
    """The answer as text for the command line. args = names, or "--search" followed by words."""
    data = wowapi.load()
    if not data:
        return "No WoW API index yet (GoblinAddon fetches it at start). Use your own knowledge."
    ix = _Index(data)
    i = wowapi.info() or {}
    when = time.strftime("%Y-%m-%d", time.localtime(i.get("fetched") or data.get("fetched") or 0))
    head = f"WoW API (interface {i.get('interface') or '?'}, fetched {when})"
    search = "--search" in args
    words = [a for a in args if a != "--search"]
    if not words:
        return head + "\nUsage: --api NAME [NAME …] | --api --search WORD"
    parts = [(_search(ix, a) if search else _one(ix, a)) for a in words]
    return "\n".join([head, *[p for p in parts if p]])


def stray_args(args):
    """The program started with arguments but without --api: the AI sometimes drops it (`goblinaddon.py --search WORD`), and
    every such call opened one more window. --search is answered, other words get the usage. Options with one dash
    (Qt's own, macOS' -psn_…) return: the window starts as usual."""
    import sys  # noqa: PLC0415
    if args[0] == "--search":
        main(args)
    if args[0].startswith("-") and not args[0].startswith("--") and args[0] != "-h":
        return
    print("GoblinAddon: start it without arguments for the window.\n"
          "WoW API lookup: --api NAME [NAME ...] | --api --search WORD")
    sys.exit(0 if args[0] in ("-h", "--help") else 2)


def main(args):
    import sys  # noqa: PLC0415
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, OSError):
        pass
    print(lookup(args))
    sys.exit(0)
