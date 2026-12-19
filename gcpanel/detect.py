"""Reads an addon and fills in the registry's fields for the user: where the version is (toc, in the code or from the tag),
the changelog style, the tag style, release workflow and .pkgmeta. Used by the import (the files via GitHub) and by
Add existing addon (the files in the AddOns folder). Only reads, never changes anything.
"""
import os
import re

from . import changelog, toc

VERSION_ASSIGN_RE = r"""(?P<pre>(?:local\s+)?[\w.\[\]"']*version\w*["'\]]*\s*=\s*)(?P<q>["'])"""
LIB_DIRS = re.compile(r"(?i)(^|/)(libs?|libraries|embeds?|vendor)(/|$)")
FLAVOR_RE = re.compile(r"[-_](Mainline|Classic|Vanilla|TBC|BCC|Wrath|WOTLKC|Cata|Mists|MoP|Standard)$", re.I)
MAX_LUA = 400 * 1024
WORKFLOW = ".github/workflows/release.yml"


def toc_base(path):
    return FLAVOR_RE.sub("", os.path.splitext(os.path.basename(path))[0])


def changelog_style(name, text):
    if name.lower().endswith(".lua"):
        return "lua-table" if changelog.LUA_ENTRY_RE.search(text) else None
    if name.lower().endswith(".md"):
        if not changelog.MD_VER_RE.search(text):
            return None
        return "md-dated-kinds" if re.search(r"^(?:###\s+|\s*[-*]\s+\*\*)(Added|Changed|Fixed)\b", text, re.M | re.I) else "md-plain"
    if changelog.TXT_DATED_RE.search(text):
        return "txt-dated-underline"
    if changelog.UNREL_RE.search(text) or changelog.TXT_VER_RE.search(text):
        return "txt-underline-unreleased"
    return None


def is_changelog(rel):
    return "/" not in rel and re.match(r"(?i)^changelog(\.md|\.txt|\.lua)?$", rel) is not None


def tag_prefix(tags):
    if any(re.match(r"v\d", t) for t in tags):
        return "v"
    if any(re.match(r"\d", t) for t in tags):
        return ""
    return None


def code_files(paths):
    """The .lua files where the version can be: not in embedded libraries (Libs/ …)."""
    return [p for p in paths if p.lower().endswith(".lua") and not LIB_DIRS.search(p)]


def version_files(texts, version):
    """[{file, pattern}] for the lines in the code that have the toc version, e.g. `ADDON_VERSION = "1.2.3"`.
    Only when the line is the only one with the version in the file (Release replaces the first that matches the pattern)."""
    if not version or version.startswith("@") or not re.match(r"^\d+(\.\d+)+$", version):
        return []
    rx = re.compile(VERSION_ASSIGN_RE + re.escape(version) + r"(?P=q)", re.I)
    out = []
    for rel in sorted(texts):
        found = list(rx.finditer(texts[rel] or ""))
        if len(found) != 1:
            continue
        m = found[0]
        pattern = re.escape(m.group("pre") + m.group("q")) + r"([0-9.]+)" + re.escape(m.group("q"))
        if len(re.findall(pattern, texts[rel])) == 1:
            out.append({"file": rel, "pattern": pattern})
    return out


def parse_pkgmeta(text):
    """What GoblinAddon needs from .pkgmeta (YAML, but only the simple form the packager uses):
    {"package_as", "ignore": [...], "externals": {folder: url}}."""
    out = {"package_as": None, "ignore": [], "externals": {}}
    key = sub = None
    for raw in (text or "").splitlines():
        line = raw.split(" #")[0].rstrip() if not raw.lstrip().startswith("#") else ""
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip())
        s = line.strip()
        if indent == 0:
            k, _, v = s.partition(":")
            key, sub, v = k.strip().lower(), None, v.strip().strip("'\"")
            if key == "package-as" and v:
                out["package_as"] = v
            continue
        if key == "ignore" and s.startswith("- "):
            out["ignore"].append(s[2:].strip().strip("'\""))
        elif key == "externals":
            k, _, v = s.partition(":")
            k, v = k.strip().strip("'\""), v.strip().strip("'\"")
            if k == "url" and sub:
                out["externals"][sub] = v
            elif k not in ("tag", "branch", "commit", "type", "curse-slug") and indent <= 4:
                sub = k
                if v:
                    out["externals"][k] = v
    return out


def summary(paths, read, tags, tocs, max_code=None):
    """The registry's fields for an addon. paths = the files (relative, '/'), read(rel) -> text, tags = the tags' names,
    tocs = the addon's toc files. max_code = at most this many .lua files are read (via GitHub: one call per file)."""
    toc_text = read(tocs[0]) if tocs else ""
    version = toc.parse_version(toc_text) if toc_text else None
    code = {}
    files = code_files(paths) if version and not version.startswith("@") else []
    files.sort(key=lambda p: (p.count("/"), p.lower()))
    for rel in files[:max_code]:
        text = read(rel)
        if text and len(text) <= MAX_LUA:
            code[rel] = text
    logs = []
    for p in paths:
        if is_changelog(p):
            st = changelog_style(p, read(p))
            if st:
                logs.append({"file": p, "style": st})
    pkg = parse_pkgmeta(read(".pkgmeta")) if ".pkgmeta" in paths else None
    return {
        "version": version,
        "version_in_toc": not (version or "").startswith("@"),
        "version_files": version_files(code, version),
        "changelogs": logs,
        "release": WORKFLOW in paths,
        "tag_prefix": tag_prefix(tags),
        "pkgmeta": pkg,
    }


def local_paths(folder, limit=4000):
    """The files in a folder (relative, '/'), without .git. At most `limit` (an addon with thousands of files is not read whole)."""
    out = []
    for root, dirs, files in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if d != ".git")
        rel_root = os.path.relpath(root, folder).replace(os.sep, "/")
        for f in sorted(files):
            out.append(f if rel_root == "." else f"{rel_root}/{f}")
            if len(out) >= limit:
                return out
    return out


def read_local(folder):
    def read(rel):
        try:
            with open(os.path.join(folder, rel), encoding="utf-8", errors="replace") as f:
                return f.read(MAX_LUA + 1)
        except OSError:
            return ""
    return read
