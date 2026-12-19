"""What the players get: embedded libraries, the zip file and the upload on GitHub.

libs_missing(addon) – libraries the code fetches with LibStub("X") (or as a mixin in Ace3's NewAddon) but that
  the addon does not include: no file does LibStub:NewLibrary("X"), .pkgmeta does not fetch it (externals) and the toc
  does not depend on an addon that has it. Then the player gets "Cannot find a library instance of X".
zip_plan(addon) – a release.Plan that packs the addon the way BigWigs packager does (the folder = package-as or
  the addon's name, .pkgmeta's ignore, @project-version@ replaced) into {work folder}/zips/<name>-<version>.zip.
  With git: only the files git has (as on CurseForge, where the zip is built from the repo) – local files are left out.
  Entirely in Python (zipfile), the same on every system. The addon's files are never changed.
build_status(addon) – the latest run of the release workflow on GitHub (gh run list): running / done / failed.
"""
import fnmatch
import json
import os
import re
import subprocess
import zipfile

from . import detect, gitinfo, proc, registry, release, setup, toc
from .i18n import t as tr

COMMENT_RE = re.compile(r"--\[(=*)\[.*?\]\1\]|--[^\n]*", re.S)
USE_RE = re.compile(r"""LibStub\s*(?:\(\s*|:GetLibrary\s*\(\s*)["']([^"']+)["']\s*(,\s*true\s*)?\)""")
NEWADDON_RE = re.compile(r":NewAddon\s*\(([^)]*)\)")
MIXIN_RE = re.compile(r"""["']([A-Za-z][\w.]*-\d+\.\d+)["']""")
DEFINE_RE = re.compile(r"""LibStub:NewLibrary\s*\(\s*["']([^"']+)["']""")
DEFINE_VAR_RE = re.compile(r"LibStub:NewLibrary\s*\(\s*([A-Za-z_]\w*)")   # NewLibrary(MAJOR, MINOR)
DEPS_RE = re.compile(r"^##\s*(?:Dependencies|RequiredDeps|OptionalDeps|Dep\w*|X-Embeds)\s*:\s*(.+?)\s*$", re.M | re.I)
LIBSTUB_RE = re.compile(r"LIBSTUB_MAJOR|^\s*LibStub\s*=\s*LibStub\s+or\b|_G\[\s*LIBSTUB", re.M)
ALWAYS_IGNORE = (".git", ".github", ".gitignore", ".gitattributes", ".gitmodules", ".pkgmeta", ".luacheckrc",
                 ".editorconfig", ".vscode", ".idea", ".DS_Store", "AGENTS.md", "CLAUDE.md", "GEMINI.md",
                 "docs", "senast-gjort.txt", "latest-added.txt")
TOKENS = (".lua", ".toc", ".xml", ".md", ".txt")
WORKFLOW_FILE = "release.yml"


# ── biblioteken ──
def _texts(addon, limit=4000):
    """{rel: text} for the addon's .lua files (also in Libs/)."""
    out = {}
    for rel in detect.local_paths(addon.workdir, limit):
        if rel.lower().endswith(".lua"):
            text = detect.read_local(addon.workdir)(rel)
            if text:
                out[rel] = text
    return out


def _pkgmeta(addon):
    try:
        with open(addon.path(".pkgmeta"), encoding="utf-8") as f:
            return detect.parse_pkgmeta(f.read())
    except OSError:
        return None


def _deps(addon):
    out = []
    for t in addon.toc:
        try:
            text = toc.read(addon.path(t))
        except OSError:
            continue
        for m in DEPS_RE.finditer(text):
            out += [d.strip() for d in m.group(1).split(",") if d.strip()]
    return out


def libs_missing(addon, texts=None):
    """The names of libraries that are used but not included (sorted). Empty list = everything is there."""
    texts = _texts(addon) if texts is None else texts
    used, defined, libstub = set(), set(), False
    for rel, text in texts.items():
        if not detect.LIB_DIRS.search(rel):   # only the addon's own code (the libraries use each other optionally)
            code = COMMENT_RE.sub("", text)
            for name, silent in USE_RE.findall(code):
                if not silent:   # LibStub("X", true) = optional, the code manages without it
                    used.add(name)
            for args in NEWADDON_RE.findall(code):
                used.update(MIXIN_RE.findall(args))
        defined.update(DEFINE_RE.findall(text))
        for var in set(DEFINE_VAR_RE.findall(text)):   # local MAJOR, MINOR = "AceDB-3.0", 27
            defined.update(re.findall(rf"""\b{var}\s*(?:,\s*\w+\s*)*=\s*["']([^"']+)["']""", text))
        libstub = libstub or bool(LIBSTUB_RE.search(text))
    if not used:
        return []
    pkg = _pkgmeta(addon) or {}
    fetched = {os.path.basename(p.rstrip("/")).lower() for p in (pkg.get("externals") or {})}
    deps = [d.lower() for d in _deps(addon)]

    def provided(name):
        low = name.lower()
        if name in defined or low in fetched:
            return True
        # an addon in Dependencies that has the library (Ace3 has AceDB-3.0, LibX-1.0 is named like its addon)
        return any(low == d or low.startswith(d + "-") or (d == "ace3" and low.startswith("ace")) for d in deps)
    missing = sorted(n for n in used if not provided(n))
    if not libstub and "libstub" not in fetched and "libstub" not in deps and not any(
            os.path.basename(r).lower() == "libstub.lua" for r in texts):
        missing.insert(0, "LibStub")
    return missing


# ── the zip file ──
def _ignored(rel, patterns):
    parts = rel.split("/")
    if any(p in ALWAYS_IGNORE for p in parts[:1]) or parts[-1] in (".DS_Store",):
        return True
    for pat in patterns:
        pat = pat.strip().rstrip("/")
        if not pat:
            continue
        if rel == pat or rel.startswith(pat + "/") or fnmatch.fnmatch(rel, pat) or fnmatch.fnmatch(parts[-1], pat):
            return True
    return False


def zip_files(addon):
    """(the files included, where from): git = what git has, otherwise everything in the folder."""
    has_git = os.path.exists(addon.path(".git"))
    if has_git:
        r = gitinfo.out(addon, "ls-files", "-z")
        if r is not None:
            return [f for f in r.split("\0") if f], "git"
    return detect.local_paths(addon.workdir, 20000), "folder"


def version_for_zip(addon):
    for t in addon.toc:
        try:
            v = toc.parse_version(toc.read(addon.path(t)))
        except OSError:
            continue
        if v and not v.startswith("@"):
            return v
    tag = gitinfo.last_tag(addon) if os.path.exists(addon.path(".git")) else None
    if tag:
        return tag
    sha = gitinfo.out(addon, "rev-parse", "--short", "HEAD") if os.path.exists(addon.path(".git")) else ""
    return (sha or "").strip() or "dev"


def _size(n):
    return f"{n / 1024 / 1024:.1f} MB" if n >= 1024 * 1024 else f"{max(1, round(n / 1024))} kB"


def step_zip(addon, folder, files, version, dst):
    def run():
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        tmp = dst + ".tmp"
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
            for rel in files:
                src = addon.path(rel)
                arc = f"{folder}/{rel}" if folder else rel
                if rel.lower().endswith(TOKENS):
                    with open(src, "rb") as f:
                        data = f.read()
                    if b"@project-version@" in data:
                        data = data.replace(b"@project-version@", version.encode("utf-8"))
                    z.writestr(arc, data)
                else:
                    z.write(src, arc)
        os.replace(tmp, dst)
    return run


def zip_dir():
    return os.path.join(registry.WORKSPACE_DIR or setup.workspace(), "zips")


def zip_plan(addon):
    """Plan for the zip file. Nothing changes here."""
    p = release.Plan(tr("Zip {name}", name=addon.name))
    if not os.path.isdir(addon.workdir):
        p.blockers.append(tr("the working folder is missing"))
        return p
    pkg = _pkgmeta(addon) or {}
    folder = pkg.get("package_as") or addon.name
    files, source = zip_files(addon)
    files = [f for f in files if not _ignored(f, pkg.get("ignore") or []) and os.path.isfile(addon.path(f))]
    subs = sorted({t.split("/")[0] for t in addon.toc if "/" in t})
    if subs and not any("/" not in t for t in addon.toc):   # several addons in subfolders (UI + UI_Config)
        folder = ""
        files = [f for f in files if f.split("/")[0] in subs]
        if not files:
            p.blockers.append(tr("No .toc in the zip – the game would not see the addon."))
    elif not any(f.lower().endswith(".toc") and "/" not in f for f in files):
        p.blockers.append(tr("No .toc in the zip – the game would not see the addon."))
    version = version_for_zip(addon)
    safe = re.sub(r"[^\w.+-]", "_", f"{folder or addon.name}-{version}")
    dst = os.path.join(zip_dir(), safe + ".zip")
    total = sum(os.path.getsize(addon.path(f)) for f in files)
    p.notes += [tr("The zip: {path}", path=dst),
                tr("{n} files, {size} unpacked, in the folder {folder}/ (what players get in AddOns).", n=len(files), size=_size(total), folder=folder)  # noqa: E501
                if folder else tr("{n} files, {size} unpacked, in the folders {folders} (what players get in AddOns).", n=len(files), size=_size(total), folders=", ".join(s + "/" for s in subs))]  # noqa: E501
    if source == "git":
        p.notes.append(tr("Only files that git has – files only on this computer are not included (as on CurseForge)."))
        tracked, _ = gitinfo.dirty(addon)
        if tracked:
            p.warnings.append(tr("{n} changed file(s) are not committed – the zip has them as they are now.", n=len(tracked)))
    if pkg:
        p.notes.append(tr(".pkgmeta: the folder name and what is left out are read from it."))
    for path in (pkg.get("externals") or {}):
        if not os.path.isdir(addon.path(path)):
            p.warnings.append(tr("{path} is fetched by the packager on CurseForge – it is not in this zip.", path=path))
    missing = libs_missing(addon)
    if missing:
        p.warnings.append(tr("Libraries the code uses but the addon does not include: {libs}", libs=", ".join(missing)))
    if os.path.exists(dst):
        p.warnings.append(tr("{file} already exists – it is replaced.", file=os.path.basename(dst)))
    big = sorted(files, key=lambda f: -os.path.getsize(addon.path(f)))[:8]
    p.notes.append(tr("Largest files: {files}", files=", ".join(f"{f} ({_size(os.path.getsize(addon.path(f))) })" for f in big)))
    if p.blockers:
        return p
    p.commands.append((tr("Write {file}", file=os.path.basename(dst)), step_zip(addon, folder, files, version, dst)))
    p.zip_path = dst
    return p


# ── the upload on GitHub ──
def build_status(addon):
    """{state: running|ok|failed, title, url, when} for the latest run of the release workflow, or None."""
    if not addon.release or not addon.repo:
        return None
    try:
        r = subprocess.run(proc.resolve(["gh", "run", "list", "--repo", addon.repo, "--workflow", WORKFLOW_FILE,
                                         "--limit", "1", "--json", "status,conclusion,displayTitle,headBranch,url,createdAt"]),
                           capture_output=True, timeout=30, env=gitinfo.ENV, stdin=subprocess.DEVNULL, **proc.kwargs())
    except (OSError, subprocess.SubprocessError, RuntimeError):
        return None
    if r.returncode != 0:
        return None
    try:
        runs = json.loads(r.stdout or "[]")
    except ValueError:
        return None
    if not runs:
        return None
    run = runs[0]
    if run.get("status") != "completed":
        state = "running"
    else:
        state = "ok" if run.get("conclusion") == "success" else "failed"
    return {"state": state, "tag": run.get("headBranch") or "", "url": run.get("url") or "",
            "when": run.get("createdAt") or ""}
