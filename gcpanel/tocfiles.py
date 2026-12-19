"""The file list per addon (the Files tab): which files the game loads, in load order, from the toc files and the XML files
they include (<Script file>/<Include file>). Only reads.

Each toc in the registry is an addon of its own in the game (CooldownVoice has 14, GoblincakesUI two); the paths in a toc
are relative to its folder. The game ignores upper/lower case and \\ versus /, so the files are looked up that way.
What is worth seeing:
- missing: listed in toc/XML but does not exist → error in the game.
- unlisted: .lua/.xml that exists but no toc loads → never runs (a common mistake when coding by hand).
  Folders the game does not load or that are others' code (libs, tests …) do not count.
- lib: the file is in a libs folder (embedded, not own code).
The git state per file: "changed" (changed, not committed) or "new" (untracked).
"""
import os
import re

from . import gitinfo

SKIP_DIRS = {".git"}
NOT_OWN = {"libs", "lib", "libraries", "tests", "test", "spec", "tools", "docs"}   # like apicheck.NOT_LOADED + lib, docs
LIB_DIRS = {"libs", "lib", "libraries"}
CODE = (".lua", ".xml")
INCLUDE_RE = re.compile(r"<(Script|Include)\b[^>]*?\bfile\s*=\s*[\"']([^\"']+)[\"']", re.I)
COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
COND_RE = re.compile(r"\s+\[[^\]]*\]\s*$")        # "File.lua [AllowLoadGameType mainline]" → the condition removed
VAR_RE = re.compile(r"\[[^\]]+\]")                # [Family], [Game], [TextLocale] in the path itself
MAX_DEPTH = 12
GROUP_OVER = 3   # more other files than this in one folder → one row with a count (sounds, images)


def _norm(p):
    return os.path.normpath(p.replace("\\", "/")).replace("\\", "/")


def _disk(workdir):
    """{lower-case path: real path} relative to workdir, and the list of all files."""
    by_lower, files = {}, []
    for root, dirs, names in os.walk(workdir):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for n in sorted(names):
            if n in SKIP_DIRS:      # .git as a file (points to the git folder next to it)
                continue
            rel = os.path.relpath(os.path.join(root, n), workdir).replace(os.sep, "/")
            by_lower[rel.lower()] = rel
            files.append(rel)
    return by_lower, files


def _find(rel, by_lower):
    """The real path for rel (ignoring upper/lower case); with [Variable] the first that fits."""
    rel = _norm(rel)
    if rel.startswith("../"):
        return None
    if not VAR_RE.search(rel):
        return by_lower.get(rel.lower())
    rx = re.compile("^" + ".+?".join(re.escape(p) for p in VAR_RE.split(rel.lower())) + "$")
    return next((v for k, v in sorted(by_lower.items()) if rx.match(k)), None)


def _is_lib(rel):
    return any(p.lower() in LIB_DIRS for p in rel.split("/")[:-1])


def _toc_lines(text):
    for line in text.splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        yield COND_RE.sub("", s).strip()


def _xml_includes(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            text = COMMENT_RE.sub("", f.read())
    except OSError:
        return []
    return [m.group(2).strip() for m in INCLUDE_RE.finditer(text)]


def _walk(base, entries, by_lower, workdir, out, seen, depth, via):
    """Adds the files in load order (the XML file's contents right after it, indented one step)."""
    for name in entries:
        rel = _norm(os.path.join(base, name.replace("\\", "/")) if base else name)
        real = _find(rel, by_lower)
        key = (real or rel).lower()
        if key in seen:
            continue
        seen.add(key)
        item = {"path": real or rel, "raw": name, "depth": depth, "via": via, "missing": real is None,
                "lib": _is_lib(real or rel), "var": bool(VAR_RE.search(name))}
        out.append(item)
        if real and real.lower().endswith(".xml") and depth < MAX_DEPTH:
            _walk(os.path.dirname(real), _xml_includes(os.path.join(workdir, real)), by_lower, workdir, out, seen,
                  depth + 1, real)


def _git_marks(addon):
    try:
        tracked, untracked = gitinfo.dirty(addon)
    except Exception:  # noqa: BLE001 – no git (or broken): no marks
        return {}
    marks = {p.strip('"'): "changed" for p in tracked}
    marks.update({p.strip('"'): "new" for p in untracked})
    # "R  old -> new" (rename)
    for p in list(marks):
        if " -> " in p:
            marks[p.split(" -> ", 1)[1]] = marks.pop(p)
    return marks


def _group(items):
    """Other files: one row per file, but a folder with more than GROUP_OVER becomes {dir, count, changed}."""
    by_dir = {}
    for it in items:
        by_dir.setdefault(os.path.dirname(it["path"]), []).append(it)
    out = []
    for d in sorted(by_dir, key=lambda d: (d != "", d.lower())):
        group = by_dir[d]
        if d and len(group) > GROUP_OVER:
            out.append({"dir": d, "count": len(group), "changed": sum(1 for g in group if g["git"])})
        else:
            out.extend(group)
    return out


def files(addon):
    """{"tocs": [{toc, title, git, files: [...]}], "unlisted": [...], "other": [...], "libsHidden": n,
    "missing": n} – see the module text. The paths are relative to the addon's work folder."""
    workdir = addon.workdir
    by_lower, all_files = _disk(workdir)
    marks = _git_marks(addon)
    loaded, tocs = set(), []
    for toc_rel in addon.toc:
        toc_real = _find(toc_rel, by_lower) or _norm(toc_rel)
        out, seen = [], set()
        text = None
        try:
            with open(os.path.join(workdir, toc_real), encoding="utf-8", errors="replace") as f:
                text = f.read()
        except OSError:
            pass
        if text is not None:
            _walk(os.path.dirname(toc_real), list(_toc_lines(text)), by_lower, workdir, out, seen, 0, toc_real)
        for it in out:
            it["git"] = marks.get(it["path"], "")
            if not it["missing"]:
                loaded.add(it["path"])
        title = re.search(r"^##\s*Title:\s*(.+)$", text or "", re.M)
        tocs.append({"toc": toc_real, "missingToc": text is None,
                     "title": re.sub(r"\|c[0-9a-fA-F]{8}|\|r", "", title.group(1)).strip() if title else "",
                     "git": marks.get(toc_real, ""), "files": out})
    toc_set = {t["toc"] for t in tocs}
    unlisted, other, libs_hidden = [], [], 0
    for rel in all_files:
        if rel in loaded or rel in toc_set:
            continue
        parts = [p.lower() for p in rel.split("/")[:-1]]
        not_own = any(p in NOT_OWN for p in parts)
        if rel.lower().endswith(CODE) and not not_own:
            unlisted.append({"path": rel, "git": marks.get(rel, "")})
        elif any(p in LIB_DIRS for p in parts):
            libs_hidden += 1          # the libs' own toc/readme/… – not the addon's files
        elif not rel.lower().endswith(".toc"):
            other.append({"path": rel, "git": marks.get(rel, "")})
        # other toc files on disk that are not in the registry: skipped
    return {"tocs": tocs, "unlisted": unlisted, "other": _group(other), "libsHidden": libs_hidden,
            "missing": sum(1 for t in tocs for f in t["files"] if f["missing"]) + sum(t["missingToc"] for t in tocs)}
