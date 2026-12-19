"""The changelog styles in the registry: read "Unreleased", write a new version entry.

The draft is written as one line per entry: "changed: text" (kind = added/changed/fixed).
Styles without kinds ignore the word before the colon.
"""
import re
import textwrap

from .i18n import t as tr

KINDS = ("added", "changed", "fixed")
LINE_RE = re.compile(r"^\s*(added|changed|fixed)\s*:\s*(.+?)\s*$", re.I)


def parse_draft(text):
    entries = []
    for line in text.splitlines():
        line = line.strip().lstrip("-• ").strip()
        if not line:
            continue
        m = LINE_RE.match(line)
        entries.append((m.group(1).lower(), m.group(2)) if m else ("changed", line))
    return entries


def format_draft(entries):
    return "\n".join(f"{k}: {t}" for k, t in entries)


def _bullets(entries, width=None, indent="  ", fmt="- {text}"):
    out = []
    for kind, text in entries:
        line = fmt.format(text=text, Kind=kind.capitalize())
        if width:
            out.append(textwrap.fill(line, width=width, subsequent_indent=indent,
                                     break_long_words=False, break_on_hyphens=False))
        else:
            out.append(line)
    return "\n".join(out)


# --- txt-underline-unreleased (DadJoke, KeystoneDisplay) -------------------
UNREL_RE = re.compile(r"^Unreleased\n-+\n", re.M)
TXT_VER_RE = re.compile(r"^\d+(?:\.\d+)+\n-+\n", re.M)


def _unreleased_span(text):
    m = UNREL_RE.search(text)
    if not m:
        return None
    n = TXT_VER_RE.search(text, m.end())
    return m.end(), (n.start() if n else len(text))


def unreleased(text):
    """The entries under "Unreleased" as (kind, text)."""
    span = _unreleased_span(text)
    if not span:
        return []
    body = text[span[0]:span[1]]
    items, cur = [], None
    for line in body.splitlines():
        if line.startswith("- "):
            cur = [line[2:].strip()]
            items.append(cur)
        elif cur is not None and line.strip():
            cur.append(line.strip())
        else:
            cur = None
    return [("changed", " ".join(i)) for i in items]


def _gap_between_versions(text, start):
    """The blank lines before the second version heading (to write the same way)."""
    heads = list(TXT_VER_RE.finditer(text, start))
    if len(heads) >= 2:
        before = text[:heads[1].start()]
        return "\n" * (len(before) - len(before.rstrip("\n")))
    return "\n\n\n"


def _apply_txt_unreleased(text, version, date, entries):
    span = _unreleased_span(text)
    if not span:
        raise ValueError(tr('no "Unreleased" heading'))
    start, end = span
    body = text[start:end]
    gap = _gap_between_versions(text, start)
    # Unreleased becomes empty again: as many blank lines as before, or as between the versions.
    lead = body if not body.strip() else gap[1:]
    block = f"{version}\n{'-' * len(version)}\n\n{_bullets(entries, width=76)}{gap}"
    return text[:start] + lead + block + text[end:]


# --- txt-dated-underline (gear-planner) ------------------------------------
TXT_DATED_RE = re.compile(r"^\d+(?:\.\d+)+ - \d{4}-\d\d-\d\d\n-+\n", re.M)


def _apply_txt_dated(text, version, date, entries):
    m = TXT_DATED_RE.search(text)
    if not m:
        raise ValueError(tr("cannot find an earlier version entry"))
    head = f"{version} - {date}"
    block = f"{head}\n{'-' * len(head)}\n{_bullets(entries)}\n\n"
    return text[:m.start()] + block + text[m.start():]


# --- md-dated-kinds (SimpleSecondaryStats) ---------------------------------
MD_VER_RE = re.compile(r"^## \d+(?:\.\d+)+", re.M)


def _apply_md_kinds(text, version, date, entries):
    m = MD_VER_RE.search(text)
    if not m:
        raise ValueError(tr("cannot find an earlier version entry"))
    bullets = _bullets(entries, width=90, fmt="- **{Kind}:** {text}")
    block = f"## {version} - {date}\n\n{bullets}\n\n"
    return text[:m.start()] + block + text[m.start():]


# --- md-plain (WhatToBuy) --------------------------------------------------
def _apply_md_plain(text, version, date, entries):
    m = MD_VER_RE.search(text)
    if not m:
        raise ValueError(tr("cannot find an earlier version entry"))
    block = f"## {version}\n\n{_bullets(entries)}\n\n"
    return text[:m.start()] + block + text[m.start():]


# --- lua-table (Changelog.lua in SSS and gear-planner) -----------------------
LUA_ENTRY_RE = re.compile(r'^([ \t]*)\{[ \t]*\r?\n[ \t]*version = "', re.M)


def _lua_str(s):
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _apply_lua(text, version, date, entries):
    m = LUA_ENTRY_RE.search(text)
    if not m:
        raise ValueError(tr("cannot find an earlier version entry in the table"))
    i = m.group(1)
    lines = [f"{i}{{", f'{i}    version = "{version}",', f'{i}    date = "{date}",', f"{i}    entries = {{"]
    lines += [f"{i}        {{ {_lua_str(k)}, {_lua_str(t)} }}," for k, t in entries]
    lines += [f"{i}    }},", f"{i}}},", ""]
    return text[:m.start()] + "\n".join(lines) + text[m.start():]


STYLES = {
    "txt-underline-unreleased": _apply_txt_unreleased,
    "txt-dated-underline": _apply_txt_dated,
    "md-dated-kinds": _apply_md_kinds,
    "md-plain": _apply_md_plain,
    "lua-table": _apply_lua,
}


def apply(style, text, version, date, entries):
    return STYLES[style](text, version, date, entries)


def latest_entry_example(style, text, limit=900):
    """The latest version entry as a style sample for Claude."""
    rx = {"txt-underline-unreleased": TXT_VER_RE, "txt-dated-underline": TXT_DATED_RE,
          "md-dated-kinds": MD_VER_RE, "md-plain": MD_VER_RE, "lua-table": LUA_ENTRY_RE}[style]
    heads = list(rx.finditer(text))
    if not heads:
        return ""
    end = heads[1].start() if len(heads) > 1 else len(text)
    return text[heads[0].start():end].strip()[:limit]
