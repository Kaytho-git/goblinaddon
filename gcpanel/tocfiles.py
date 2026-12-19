"""Fillistan per addon (fliken Filer): vilka filer spelet laddar, i laddordning, ur toc-filerna och de XML-filer
de tar in (<Script file>/<Include file>). Läser bara.

Varje toc i registret är ett eget addon i spelet (CooldownVoice har 14, GoblincakesUI två); sökvägarna i en toc
utgår från dess mapp. Spelet bryr sig inte om stora/små bokstäver eller \\ mot /, så filerna slås upp så.
Det som är värt att se:
- missing: står i toc/XML men finns inte → fel i spelet.
- unlisted: .lua/.xml som finns men ingen toc laddar → körs aldrig (vanligt misstag när man kodar själv).
  Mappar spelet inte laddar eller som är andras kod (libs, tests …) räknas inte.
- lib: filen ligger i en libs-mapp (inbäddad, inte egen kod).
Git-läget per fil: "changed" (ändrad, ej committad) eller "new" (ospårad).
"""
import os
import re

from . import gitinfo

SKIP_DIRS = {".git"}
NOT_OWN = {"libs", "lib", "libraries", "tests", "test", "spec", "tools", "docs"}   # som apicheck.NOT_LOADED + lib, docs
LIB_DIRS = {"libs", "lib", "libraries"}
CODE = (".lua", ".xml")
INCLUDE_RE = re.compile(r"<(Script|Include)\b[^>]*?\bfile\s*=\s*[\"']([^\"']+)[\"']", re.I)
COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
COND_RE = re.compile(r"\s+\[[^\]]*\]\s*$")        # "Fil.lua [AllowLoadGameType mainline]" → villkoret bort
VAR_RE = re.compile(r"\[[^\]]+\]")                # [Family], [Game], [TextLocale] i själva sökvägen
MAX_DEPTH = 12
GROUP_OVER = 3   # fler övriga filer än så i en mapp → en rad med antal (ljud, bilder)


def _norm(p):
    return os.path.normpath(p.replace("\\", "/")).replace("\\", "/")


def _disk(workdir):
    """{sökväg med små bokstäver: riktig sökväg} relativt workdir, och listan över alla filer."""
    by_lower, files = {}, []
    for root, dirs, names in os.walk(workdir):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for n in sorted(names):
            if n in SKIP_DIRS:      # .git som fil (pekar på git-mappen bredvid)
                continue
            rel = os.path.relpath(os.path.join(root, n), workdir).replace(os.sep, "/")
            by_lower[rel.lower()] = rel
            files.append(rel)
    return by_lower, files


def _find(rel, by_lower):
    """Riktig sökväg för rel (utan hänsyn till stora/små bokstäver); med [Variabel] den första som passar."""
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
    """Lägger till filerna i laddordning (XML-filens innehåll direkt efter den, ett steg indraget)."""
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
    except Exception:  # noqa: BLE001 – inget git (eller trasigt): inga märken
        return {}
    marks = {p.strip('"'): "changed" for p in tracked}
    marks.update({p.strip('"'): "new" for p in untracked})
    # "R  gammal -> ny" (namnbyte)
    for p in list(marks):
        if " -> " in p:
            marks[p.split(" -> ", 1)[1]] = marks.pop(p)
    return marks


def _group(items):
    """Övriga filer: en rad per fil, men en mapp med fler än GROUP_OVER blir {dir, count, changed}."""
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
    "missing": n} – se modulens text. Sökvägarna är relativa till addonets arbetsmapp."""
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
            libs_hidden += 1          # libs egna toc/readme/… – inte addonets filer
        elif not rel.lower().endswith(".toc"):
            other.append({"path": rel, "git": marks.get(rel, "")})
        # andra toc-filer på disken som inte står i registret: hoppas över
    return {"tocs": tocs, "unlisted": unlisted, "other": _group(other), "libsHidden": libs_hidden,
            "missing": sum(1 for t in tocs for f in t["files"] if f["missing"]) + sum(t["missingToc"] for t in tocs)}
