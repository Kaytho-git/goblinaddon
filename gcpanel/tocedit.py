"""The toc plans in the Files tab: "Add to toc" (a .lua/.xml that no toc loads), "Remove from toc" (a line
that points to a file that does not exist) and "New file" (the file + possibly the line in the toc). All are release.Plan: computed without changes → describe() → execute() writes
only the toc file (or the XML file). Nothing is committed – Push includes the change.

Line endings (\\r\\n or \\n) and notation (\\ or /) follow the file. The paths are relative to the addon's folder.
"""
import os
import re

from . import tocfiles, toc
from .i18n import t as tr
from .release import Plan

ENTRY_COND = tocfiles.COND_RE


def _lines(text):
    """(lines without line endings, the line ending the file uses)."""
    nl = "\r\n" if "\r\n" in text else "\n"
    return text.split(nl), nl


def _is_entry(line):
    s = line.strip()
    return bool(s) and not s.startswith("#")


def _entries(text):
    """[(row index, the line)] for the file lines in a toc (not ## fields, comments or empty ones)."""
    lines, _ = _lines(text)
    return [(i, l.strip()) for i, l in enumerate(lines) if _is_entry(l)]


def _tocs_for(addon, rel):
    """The toc files in the registry whose folder contains the file – the deepest folder first (where it belongs)."""
    out = []
    for t in addon.toc:
        d = os.path.dirname(tocfiles._norm(t))
        if not d or rel.lower().startswith(d.lower() + "/"):
            out.append((len(d), t))
    out.sort(key=lambda x: -x[0])
    if not out:
        return []
    deepest = out[0][0]
    return [t for n, t in out if n == deepest]


def _line_for(toc_rel, rel, text):
    """The line to write in the toc file: the path relative to the toc folder, with \\ if the file already writes that way."""
    d = os.path.dirname(tocfiles._norm(toc_rel))
    p = rel[len(d) + 1:] if d else rel
    if any("\\" in e for _, e in _entries(text)):
        p = p.replace("/", "\\")
    return p


def add_info(addon, rel):
    """For the dialog: {file, tocs: [{toc, line, entries: [{index, text}]}]} or {error}."""
    tocs = _tocs_for(addon, rel)
    if not tocs:
        return {"file": rel, "tocs": [], "error": tr("No toc file in the registry covers {file}.", file=rel)}
    out = []
    for t in tocs:
        try:
            text = toc.read(addon.path(t))
        except OSError as e:
            return {"file": rel, "tocs": [], "error": f"{t}: {e}"}
        out.append({"toc": t, "line": _line_for(t, rel, text),
                    "entries": [{"index": i, "text": e} for i, e in _entries(text)]})
    return {"file": rel, "tocs": out}


def add_plan(addon, rel, toc_rel=None, after=None, new=False):
    """Plan that adds the file to the toc file. after = row index to put it after, -1 = first, None = last.
    new = the file is created in the same plan (does not exist yet)."""
    p = Plan(tr("Add {file} to the toc", file=rel))
    if ".." in rel.replace("\\", "/").split("/") or os.path.isabs(rel):
        p.blockers.append(tr("{file} is outside the addon.", file=rel))
        return p
    tocs = _tocs_for(addon, rel)
    if not tocs:
        p.blockers.append(tr("No toc file in the registry covers {file}.", file=rel))
        return p
    toc_rel = toc_rel if toc_rel in tocs else tocs[0]
    if not new and not os.path.isfile(addon.path(rel)):
        p.blockers.append(tr("{file} does not exist.", file=rel))
        return p
    try:
        old = toc.read(addon.path(toc_rel))
    except OSError as e:
        p.blockers.append(f"{toc_rel}: {e}")
        return p
    line = _line_for(toc_rel, rel, old)
    entries = _entries(old)
    norm = tocfiles._norm(line).lower()
    if any(tocfiles._norm(ENTRY_COND.sub("", e)).lower() == norm for _, e in entries):
        p.blockers.append(tr("{toc} already lists {line}.", toc=toc_rel, line=line))
        return p
    lines, nl = _lines(old)
    if after is None or after == "":
        after = entries[-1][0] if entries else None
    after = None if after is None else int(after)
    if after is None:            # no file lines at all: last in the file (after the ## fields)
        while lines and lines[-1] == "":
            lines.pop()
        lines.append(line)
        lines.append("")
        where = tr("last")
    elif after < 0:              # first: before the first file line
        first = entries[0][0] if entries else len(lines)
        lines.insert(first, line)
        where = tr("first")
    else:
        if not any(i == after for i, _ in entries):
            p.blockers.append(tr("The toc file has changed – open the dialog again."))
            return p
        lines.insert(after + 1, line)
        where = tr("after {line}", line=lines[after].strip())
    new = nl.join(lines)
    p.files[toc_rel] = (old, new)
    p.notes.append(tr("{toc}: {line} is loaded {where}.", toc=toc_rel, line=line, where=where))
    p.notes.append(tr("Nothing is committed – Push takes the change along. Reload in the game with /reload."))
    return p


def _find_missing(addon, rel):
    """(the file the line is in, the written path) for a missing file, from the file list."""
    for t in tocfiles.files(addon)["tocs"]:
        for f in t["files"]:
            if f["missing"] and f["path"] == rel:
                return f["via"], f["raw"]
    return None, None


def remove_plan(addon, rel):
    """Plan that removes the line pointing to a file that does not exist (in the toc file or in the XML file that includes it)."""
    p = Plan(tr("Remove {file} from the toc", file=rel))
    via, raw = _find_missing(addon, rel)
    if not via:
        p.blockers.append(tr("{file} is not listed as missing (any more).", file=rel))
        return p
    try:
        old = toc.read(addon.path(via))
    except OSError as e:
        p.blockers.append(f"{via}: {e}")
        return p
    lines, nl = _lines(old)
    if via.lower().endswith(".xml"):
        rx = re.compile(r"^\s*<(Script|Include)\b[^>]*?\bfile\s*=\s*[\"']" + re.escape(raw) + r"[\"'][^>]*/>\s*$", re.I)
        hits = [i for i, l in enumerate(lines) if rx.match(l)]
        if len(hits) != 1:
            p.blockers.append(tr("{file} is not alone on its line in {xml} – change the XML file by hand.",
                                 file=raw, xml=via))
            return p
    else:
        hits = [i for i, l in enumerate(lines) if _is_entry(l) and ENTRY_COND.sub("", l.strip()).strip() == raw]
        if not hits:
            p.blockers.append(tr("Could not find the line {line} in {toc}.", line=raw, toc=via))
            return p
    removed = lines[hits[0]].strip()
    del lines[hits[0]]
    p.files[via] = (old, nl.join(lines))
    p.notes.append(tr("{file}: the line {line} is removed (the file does not exist).", file=via, line=removed))
    p.notes.append(tr("Nothing is committed – Push takes the change along. Reload in the game with /reload."))
    return p


XML_SKELETON = ('<Ui xmlns="http://www.blizzard.com/wow/ui/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"\n'
                '    xsi:schemaLocation="http://www.blizzard.com/wow/ui/ https://raw.githubusercontent.com/Gethe/'
                'wow-ui-source/live/Interface/AddOns/Blizzard_SharedXML/UI.xsd">\n</Ui>\n')


def clean_rel(rel):
    """The path the user typed: / instead of \\, without leading and trailing /, without empty parts."""
    return "/".join(x for x in (rel or "").strip().replace("\\", "/").split("/") if x not in ("", "."))


def newfile_plan(addon, rel, add_toc=False, toc_rel=None, after=None):
    """Plan that creates a new file (empty; .xml with the Ui frame) and, if add_toc, adds it to the toc file."""
    rel = clean_rel(rel)
    p = Plan(tr("New file {file}", file=rel or "…"))
    name = rel.rsplit("/", 1)[-1]
    if not name:
        p.blockers.append(tr("Write a file name."))
        return p
    if ".." in rel.split("/") or os.path.isabs(rel) or ":" in rel:
        p.blockers.append(tr("{file} is outside the addon.", file=rel))
        return p
    root = os.path.realpath(addon.workdir)
    full = os.path.realpath(os.path.join(root, rel))
    if not full.startswith(root + os.sep):
        p.blockers.append(tr("{file} is outside the addon.", file=rel))
        return p
    if os.path.exists(full):
        p.blockers.append(tr("{file} already exists.", file=rel))
        return p
    if re.search(r'[<>"|?*\x00-\x1f]', rel):
        p.blockers.append(tr("The name has characters that do not work in a file name."))
        return p
    p.files[rel] = ("", XML_SKELETON if rel.lower().endswith(".xml") else "")
    p.notes.append(tr("{file} is created with the frame every XML file needs (<Ui>).", file=rel)
                   if rel.lower().endswith(".xml") else tr("{file} is created, empty.", file=rel))
    if not os.path.isdir(os.path.dirname(full)):
        p.notes.append(tr("The folder {dir} is created.", dir=os.path.dirname(rel)))
    if add_toc:
        t = add_plan(addon, rel, toc_rel, after, new=True)
        p.blockers += t.blockers
        p.files.update(t.files)
        p.notes += [n for n in t.notes if n not in p.notes]
    else:
        p.notes.append(tr("Not added to the toc – the game does not load the file until it is."))
        p.notes.append(tr("Nothing is committed – Push takes the change along. Reload in the game with /reload."))
    return p
