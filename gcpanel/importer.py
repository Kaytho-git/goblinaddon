"""Hämta mina addons från GitHub: alla repon på användarens konto som har en .toc blir poster i registret.

scan() läser bara (gh api): repona, deras filträd (toc, release-workflow, changelog), taggarna och toc-texten,
och fyller i registret som newaddon gör (taggstil, version i toc eller ur taggen, changelog-stil). Varje repo
får ett läge: redan i listan, finns redan lokalt (en mapp i AddOns vars git pekar på repot – kopplas in, klonas
inte), eller klonas till arbetsmappen och länkas in i AddOns (symlink; junction på Windows).

plan() ger en release.Plan som visas före körning. I testläget (setup.TEST_DIR) klonas allt till testmappen och
spelets AddOns rörs inte: inga länkar och inga befintliga mappar kopplas in.
"""
import base64
import json
import os
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

from . import changelog, gitinfo, newaddon, proc, registry, release, setup
from .i18n import t as tr

TIMEOUT = 30
FLAVOR_RE = re.compile(r"[-_](Mainline|Classic|Vanilla|TBC|BCC|Wrath|WOTLKC|Cata|Mists|MoP|Standard)$", re.I)
# gh sköter inloggningen åt git (privata repon), även om git inte är inställt för det
GH_CRED = ["-c", "credential.https://github.com.helper=",
           "-c", "credential.https://github.com.helper=!gh auth git-credential"]


def _gh(*args):
    r = subprocess.run(proc.resolve(["gh", *args]), capture_output=True, timeout=TIMEOUT, stdin=subprocess.DEVNULL,
                       env=gitinfo.ENV, **proc.kwargs())
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).strip()[:300] or f"gh {' '.join(args)}")
    return r.stdout


def _api(path):
    try:
        return json.loads(_gh("api", path))
    except (RuntimeError, ValueError):
        return None


def _file(nwo, path, ref):
    d = _api(f"repos/{nwo}/contents/{path}?ref={ref}")
    if not d or d.get("encoding") != "base64":
        return ""
    try:
        return base64.b64decode(d["content"]).decode("utf-8", "replace")
    except ValueError:
        return ""


def _base(toc_path):
    return FLAVOR_RE.sub("", os.path.splitext(os.path.basename(toc_path))[0])


def addon_tocs(paths):
    """Toc-filerna som är riktiga addons: i roten, eller i en mapp med samma namn (Modul/Modul.toc)."""
    out = []
    for p in paths:
        if not p.lower().endswith(".toc") or p.count("/") > 2:
            continue
        parent = os.path.basename(os.path.dirname(p))
        if "/" not in p or parent == _base(p):
            out.append(p)
    return sorted(out, key=lambda p: (p.count("/"), p.lower()))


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


def tag_prefix(tags):
    if any(re.match(r"v\d", t) for t in tags):
        return "v"
    if any(re.match(r"\d", t) for t in tags):
        return ""
    return None


def _remote_repo(path):
    """owner/namn ur en mapps git-remote (github), eller None."""
    try:
        r = subprocess.run([*gitinfo.GIT, "-C", path, "config", "--get", "remote.origin.url"],
                           capture_output=True, timeout=10, env=gitinfo.ENV, **proc.kwargs())
    except (OSError, subprocess.TimeoutExpired):
        return None
    m = re.search(r"github\.com[:/]([^/]+/[^/]+?)(?:\.git)?/?$", r.stdout.strip())
    return m.group(1).lower() if m else None


def _local_folders(addons_dir):
    """{owner/namn: mapp} för mapparna i AddOns som har git med en GitHub-remote."""
    out = {}
    if not addons_dir or not os.path.isdir(addons_dir):
        return out
    for name in sorted(os.listdir(addons_dir)):
        p = os.path.join(addons_dir, name)
        if os.path.exists(os.path.join(p, ".git")):
            repo = _remote_repo(p)
            if repo:
                out.setdefault(repo, p)
    return out


def _one(r, reg_repos, local):
    nwo = r["nameWithOwner"]
    branch = (r.get("defaultBranchRef") or {}).get("name") or "main"
    tree = _api(f"repos/{nwo}/git/trees/{branch}?recursive=1")
    paths = [x["path"] for x in (tree or {}).get("tree", []) if x.get("type") == "blob"]
    tocs = addon_tocs(paths)
    if not tocs:
        return None
    root = [t for t in tocs if "/" not in t]
    if root:
        name, pack = _base(root[0]), []
    else:   # flera addons i undermappar (t.ex. UI + UI_Config): mapparna länkas var för sig
        pack = sorted({t.split("/")[0] for t in tocs if t.count("/") == 1})
        name = min(pack, key=len) if pack else r["name"]   # GoblincakesUI + GoblincakesUI_Config → GoblincakesUI
    toc_text = _file(nwo, tocs[0], branch)
    tags = [t["name"] for t in (_api(f"repos/{nwo}/tags?per_page=100") or [])]
    logs = []
    for p in paths:
        if "/" not in p and re.match(r"(?i)^changelog(\.md|\.txt|\.lua)?$", p):
            st = changelog_style(p, _file(nwo, p, branch))
            if st:
                logs.append({"file": p, "style": st})
    d = {"repo": nwo, "name": name, "branch": branch, "toc": tocs, "pack": pack,
         "private": r.get("isPrivate", False), "fork": r.get("isFork", False),
         "parent": ((r.get("parent") or {}).get("owner", {}).get("login", "") + "/" + (r.get("parent") or {}).get("name", "")).strip("/"),
         "description": r.get("description") or "", "archived": r.get("isArchived", False),
         "release": ".github/workflows/release.yml" in paths,
         "tag_prefix": tag_prefix(tags), "tags": len(tags),
         "version_in_toc": "@project-version@" not in toc_text,
         "changelogs": logs}
    if nwo.lower() in reg_repos:
        d["state"] = "listed"
    elif nwo.lower() in local:
        d["state"], d["path"] = "local", local[nwo.lower()]
    else:
        d["state"], d["path"] = "clone", os.path.join(registry.WORKSPACE_DIR or setup.default_workspace(),
                                                  r["name"] if pack else name)
    return d


def scan(reg):
    """{"user", "addons": [...], "skipped": n, "test": bool} – läser bara. Tar några sekunder."""
    if not shutil.which("gh"):
        raise RuntimeError(tr("gh (GitHub CLI) is missing."))
    user = _gh("api", "user", "-q", ".login").strip()
    repos = json.loads(_gh("repo", "list", user, "--limit", "300", "--json",
                           "name,nameWithOwner,isFork,parent,defaultBranchRef,isPrivate,description,isArchived"))
    reg_repos = {a.repo.lower() for a in reg.addons if a.repo}
    local = {} if setup.TEST_DIR else _local_folders(reg.addons_dir)
    with ThreadPoolExecutor(8) as ex:
        found = list(ex.map(lambda r: _one(r, reg_repos, local), repos))
    addons = sorted((d for d in found if d), key=lambda d: (d["state"] == "listed", d["name"].lower()))
    return {"user": user, "addons": addons, "skipped": len(repos) - len(addons), "test": bool(setup.TEST_DIR)}


def _entry(d, workdir):
    return {"name": d["name"], "repo": d["repo"], "workdir": workdir, "gitdir": None, "branch": d["branch"],
            "toc": d["toc"], "tag_prefix": d["tag_prefix"], "version_in_toc": d["version_in_toc"],
            "version_files": [], "changelogs": d["changelogs"], "release": d["release"], "seasonal": []}


def _rel(path, reg):
    """Sökvägen i registrets stil: {workspace}/… eller {AddOns}/… när den ligger där."""
    for key, base in (("{workspace}", registry.WORKSPACE_DIR), ("{AddOns}", reg.addons_dir)):
        if base and os.path.normpath(path).startswith(os.path.normpath(base) + os.sep):
            return key + "/" + os.path.relpath(path, base).replace(os.sep, "/")
    return path


def _link_cmd(src, dst):
    if sys.platform == "win32":
        return ["cmd", "/c", "mklink", "/J", dst, src]
    return ["ln", "-s", src, dst]


def plan(reg, data, chosen):
    """Planen för de valda repona (owner/namn). Inget ändras här."""
    p = release.Plan(tr("Fetch my addons from GitHub"))
    p.reload = True
    picked = [d for d in data["addons"] if d["repo"] in chosen and d["state"] != "listed"]
    if not picked:
        p.blockers.append(tr("Nothing chosen."))
        return p
    if not shutil.which("git"):
        p.blockers.append(tr("git is missing."))
    if not registry.REGISTRY or not os.path.isfile(registry.REGISTRY):
        p.blockers.append(tr("No registry – finish the setup first."))
        return p
    test = bool(setup.TEST_DIR)
    if test:
        p.notes.append(tr("Test mode: everything is cloned to {path}; the game's AddOns folder is not touched.",
                          path=registry.WORKSPACE_DIR))
    names = {a.name.lower() for a in reg.addons}
    with open(registry.REGISTRY, encoding="utf-8") as f:
        old = f.read()
    text, added = old, 0
    for d in picked:
        if d["name"].lower() in names:
            p.blockers.append(tr("{name} is already in the list.", name=d["name"]))
            continue
        names.add(d["name"].lower())
        added += 1
        if d["state"] == "local":
            p.notes.append(tr("{name}: already in AddOns ({path}) – connected, not cloned.", name=d["name"], path=d["path"]))
            text = newaddon._insert_entry(text, _entry(d, _rel(d["path"], reg)))
            continue
        dst = d["path"]
        if os.path.exists(dst):
            p.blockers.append(tr("The folder already exists: {path}", path=dst))
            continue
        url = f"https://github.com/{d['repo']}.git"
        g = [*gitinfo.GIT, "-C", dst, "config"]
        p.first += [
            (tr("Clone {repo}", repo=d["repo"]), ["git", *GH_CRED, "clone", "--branch", d["branch"], url, dst]),
            (tr("{name}: no false permission changes", name=d["name"]), [*g, "core.fileMode", "false"]),
            (tr("{name}: gh signs in for git (push)", name=d["name"]),
             [*g, "--add", "credential.https://github.com.helper", "!gh auth git-credential"]),
        ]
        for folder in (d["pack"] or [None]):
            src = os.path.join(dst, folder) if folder else dst
            link = os.path.join(reg.addons_dir, folder or d["name"]) if reg.addons_dir else ""
            if test or not link:
                continue
            if os.path.lexists(link):
                p.warnings.append(tr("{path} already exists in AddOns – not linked; the game uses the old folder.",
                                     path=link))
                continue
            p.first.append((tr("Link into the game's AddOns: {name}", name=folder or d["name"]), _link_cmd(src, link)))
        text = newaddon._insert_entry(text, _entry(d, _rel(dst, reg)))
        if d["fork"] and d["parent"]:
            p.notes.append(tr("{name} is a fork of {parent}.", name=d["name"], parent=d["parent"]))
    if text != old:
        json.loads(text)
        p.files[registry.REGISTRY] = (old, text)
    p.notes.append(tr("{n} addon(s) are added to the list.", n=added))
    return p


class Target:
    """release.execute behöver en addon för filernas sökvägar – registret har en absolut sökväg."""
    name = ""
    workdir = "/"

    @staticmethod
    def path(rel):
        return rel
