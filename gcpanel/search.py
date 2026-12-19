"""Search (and replace) in all the addon's files (Dec 2026) – the file list's search field in the editor.

find() only reads. replace_plan() is a release.Plan: the changes are shown as a diff first, nothing is committed.
Searches the text files in the addon's folder (not .git, not libs and others' code – like tocfiles.NOT_OWN); the files as they
stand on disk (what is unsaved in the editor is not included).
"""
import os
import re

from .i18n import t as tr
from .release import Plan

NOT_OWN = {"libs", "lib", "libraries", "tests", "test", "spec", "tools", "docs"}
MAX_BYTES = 1024 * 1024
MAX_HITS = 1000
MAX_LINE = 160   # this much of the line is shown around the hit


def pattern(query, case=False, regex=False, word=False):
    """The compiled pattern, or an error message (str) when it does not work."""
    if not query:
        return tr("Write what to search for.")
    src = query if regex else re.escape(query)
    if word:
        src = r"(?<![\w])" + src + r"(?![\w])"
    try:
        return re.compile(src, 0 if case else re.IGNORECASE)
    except re.error as e:
        return tr("The search pattern does not work: {err}", err=str(e))


def _files(workdir):
    for root, dirs, files in os.walk(workdir):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d.lower() not in NOT_OWN)
        for f in sorted(files):
            if not f.startswith("."):
                yield os.path.join(root, f)


def _text(path):
    """The file's text (utf-8, line endings as they stand), or None for binary/large files."""
    try:
        if os.path.getsize(path) > MAX_BYTES:
            return None
        with open(path, "rb") as h:
            data = h.read()
    except OSError:
        return None
    if b"\0" in data[:8192]:
        return None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


def _snippet(line, spans):
    """(text, spans) – the line shortened around the first hit, without leading spaces; spans = the hits in the text."""
    lead = len(line) - len(line.lstrip())
    a = max(lead, spans[0][0] - 40)
    b = min(len(line), max(spans[0][1], a + MAX_LINE))
    text = ("…" if a > lead else "") + line[a:b] + ("…" if b < len(line) else "")
    off = (1 if a > lead else 0) - a
    return text, [[s + off, e + off] for s, e in spans if s >= a and e <= b]


def find(addon, query, case=False, regex=False, word=False):
    """{files: [{file, hits: [{line, col, text, spans}]}], total, more, error}. One row per line with a hit;
    col = the first hit's column (1-based); spans = [[start, end]] in text (what is shown); total = the hits."""
    pat = pattern(query, case, regex, word)
    if isinstance(pat, str):
        return {"files": [], "total": 0, "more": False, "error": pat}
    out, total = [], 0
    for path in _files(addon.workdir):
        text = _text(path)
        if not text:
            continue
        hits = []
        for n, line in enumerate(text.splitlines(), 1):
            spans = [(m.start(), m.end()) for m in pat.finditer(line) if m.end() > m.start()]   # empty ones (^) say nothing
            if not spans:
                continue
            snip, shown = _snippet(line, spans)
            hits.append({"line": n, "col": spans[0][0] + 1, "text": snip, "spans": shown})
            total += len(spans)
            if total >= MAX_HITS:
                break
        if hits:
            out.append({"file": os.path.relpath(path, addon.workdir).replace(os.sep, "/"), "hits": hits})
        if total >= MAX_HITS:
            return {"files": out, "total": total, "more": True, "error": ""}
    return {"files": out, "total": total, "more": False, "error": ""}


def replace_plan(addon, query, repl, case=False, regex=False, word=False):
    """Plan: replace all hits in the addon's files. With regex the replacement gets \\1 etc. (Python's rules)."""
    p = Plan(tr("Replace in {name}", name=addon.name))
    pat = pattern(query, case, regex, word)
    if isinstance(pat, str):
        p.blockers.append(pat)
        return p
    count = 0
    for path in _files(addon.workdir):
        text = _text(path)
        if not text:
            continue
        try:
            new, n = pat.subn(repl if regex else (lambda m: repl), text)
        except (re.error, IndexError) as e:
            p.blockers.append(tr("The replacement does not work: {err}", err=str(e)))
            return p
        if n and new != text:
            p.files[os.path.relpath(path, addon.workdir).replace(os.sep, "/")] = (text, new)
            count += n
    if not p.files:
        p.blockers.append(tr("Nothing to replace – no file has \"{query}\".", query=query))
        return p
    p.notes.append(tr("{n} replacements in one file.", n=count) if len(p.files) == 1
                   else tr("{n} replacements in {files} files.", n=count, files=len(p.files)))
    p.notes.append(tr("Nothing is committed – Push takes the change along. Reload in the game with /reload."))
    return p
