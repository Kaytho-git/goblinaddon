"""Add an addon you already have: a folder in the game's AddOns that is not in the list becomes an entry in the registry,
as a release.Plan (shown before OK, then does exactly that).

candidates() only reads: the folders in AddOns that are not included, those that look like the user's own first (git,
or Author as the user). plan() reads the addon with detect.py (where the version is, changelog, tag style,
release workflow, .pkgmeta) and:
  - if the folder has git: it is used as it is (no files are committed; changes stay until Push),
  - otherwise: git in the work folder (like New addon, --separate-git-dir) and a first commit of everything in the folder –
    after the key check (keyguard), so that no keys end up in git,
  - with GitHub and no remote: a private repo and push,
  - last the entry in the registry, only if addons.json has not changed since the plan was computed.
The files in the addon are never changed.
"""
import json
import os
import re
import shutil
import subprocess

from . import detect, gitinfo, keyguard, newaddon, proc, registry, release, setup, toc
from .i18n import t as tr

GITHUB_MAX = 100 * 1024 * 1024        # GitHub does not accept larger files
DOWNLOADED = re.compile(r"^##\s*X-(Curse-Project-ID|Wago-ID|WoWI-ID)\s*:", re.M | re.I)


def _run(args, timeout=20):
    try:
        r = subprocess.run(proc.resolve(args), capture_output=True, timeout=timeout, env=gitinfo.ENV,
                           stdin=subprocess.DEVNULL, **proc.kwargs())
    except (OSError, subprocess.SubprocessError, RuntimeError):
        return 1, ""
    return r.returncode, (r.stdout or "").strip()


def _git_out(path, *args):
    rc, out = _run([*gitinfo.GIT, "-C", path, *args])
    return out if rc == 0 else ""


def github_repo(path):
    """owner/name from the folder's git remote origin (GitHub), with upper and lower case as they stand, or ""."""
    m = re.search(r"github\.com[:/]([^/\s]+/[^/\s]+?)(?:\.git)?/?$", _git_out(path, "config", "--get", "remote.origin.url"))
    return m.group(1) if m else ""


def _toc_files(folder):
    """The toc files in the folder's root that belong to it (same name as the folder, possibly with _Mainline/-Classic …)."""
    name = os.path.basename(folder)
    try:
        files = os.listdir(folder)
    except OSError:
        return []
    return sorted(f for f in files if f.lower().endswith(".toc") and detect.toc_base(f).lower() == name.lower())


def _toc_field(text, key):
    m = re.search(rf"^##\s*{key}\s*:\s*(.+?)\s*$", text or "", re.M | re.I)
    return re.sub(r"\|c[0-9a-fA-F]{8}|\|r", "", m.group(1)).strip() if m else ""


def _registered(reg):
    """The folders that already belong to an addon in the list: the names and the real paths to the addon's folder and
    all folders with a toc in it (modules like Modules/X are linked into AddOns separately)."""
    out = set()
    for a in reg.addons:
        out.add(a.name.lower())
        if not os.path.isdir(a.workdir):
            continue
        base = os.path.realpath(a.workdir)
        for root, dirs, files in os.walk(base):
            dirs[:] = [d for d in dirs if d != ".git" and not d.startswith(".")]
            if root[len(base):].count(os.sep) >= 3:
                dirs[:] = []
            if root == base or any(f.lower().endswith(".toc") for f in files):
                out.add(os.path.normcase(root))
                out.add(os.path.basename(root).lower())
    return out


def _deps(text):
    m = re.search(r"^##\s*(?:Dependencies|RequiredDeps|Dep\w*)\s*:\s*(.+?)\s*$", text or "", re.M | re.I)
    return [d.strip().lower() for d in m.group(1).split(",")] if m else []


def candidates(reg):
    """[{folder, title, author, git, repo, own, downloaded}] – the folders in AddOns that are not included. Only reads."""
    base = reg.addons_dir
    if not base or not os.path.isdir(base):
        return []
    taken = _registered(reg)
    owner = (newaddon._owner(reg) or "").lower()
    user = (newaddon._git_user(reg)[0] or newaddon._global_name() or "").lower()
    out = []
    for name in sorted(os.listdir(base), key=str.lower):
        path = os.path.join(base, name)
        if name.startswith((".", "Blizzard_")) or not os.path.isdir(path) or name.lower() in taken \
                or os.path.normcase(os.path.realpath(path)) in taken:
            continue
        tocs = _toc_files(path)
        if not tocs:
            continue
        try:
            text = toc.read(os.path.join(path, tocs[0]))
        except OSError:
            text = ""
        author = _toc_field(text, "Author")
        has_git = os.path.exists(os.path.join(path, ".git"))
        mine = bool(author) and author.lower() in {x for x in (owner, user) if x}
        out.append({"folder": name, "title": _toc_field(text, "Title") or name, "author": author,
                    "git": has_git, "repo": github_repo(path) if has_git else "",
                    "own": has_git or mine, "downloaded": bool(DOWNLOADED.search(text)), "deps": _deps(text)})
    # modules (BigWigs_Core, LittleWigs_Legion …) go with their main addon and get no rows of their own – except when
    # someone else wrote them (an add-on of one's own to someone else's addon)
    by_name = {c["folder"].lower(): c for c in out}
    keep = []
    for c in out:
        low = c["folder"].lower()
        parent = next((by_name[x] for x in by_name if x != low and re.match(re.escape(x) + r"[_-]", low)), None)
        if parent is None and any(re.match(re.escape(d) + r"[_-]", low) for d in c.pop("deps")):
            parent = {"author": c["author"]}   # the main addon is not in the list (e.g. already included)
        else:
            c.pop("deps", None)
        if parent is not None and (not c["author"] or (parent.get("author") or "").lower() == c["author"].lower()):
            continue
        keep.append(c)
    keep.sort(key=lambda c: (not c["own"], c["downloaded"], c["folder"].lower()))
    return keep


def _repo_exists(repo):
    rc, _ = _run(["gh", "api", f"repos/{repo}", "-q", ".full_name"])
    return rc == 0


def step_registry(entry, expected):
    """Last: the entry in the registry – only if addons.json has not changed since the plan was computed."""
    def run():
        with open(registry.REGISTRY, encoding="utf-8") as f:
            now = f.read()
        if now != expected:
            raise OSError(tr("addons.json has changed since the preview – redo it."))
        toc.write(registry.REGISTRY, newaddon._insert_entry(now, entry))
    return run


def plan(reg, folder):
    """(Plan, Addon). Nothing changes here."""
    folder = (folder or "").strip()
    path = os.path.join(reg.addons_dir or "", folder)
    gh = setup.use_github()
    p = release.Plan(tr("Add {name} to the list", name=folder or "…"))
    a = registry.Addon(name=folder, repo="", workdir=path, gitdir=None, branch="main", toc=[], tag_prefix=None,
                       version_in_toc=True)
    if not reg.addons_dir:
        p.blockers.append(tr("No WoW folder chosen (Settings)."))
        return p, a
    if not folder or folder != os.path.basename(folder) or folder in (".", ".."):
        p.blockers.append(tr("Choose a folder in AddOns."))
        return p, a
    if not os.path.isdir(path):
        p.blockers.append(tr("There is no folder {name} in AddOns.", name=folder))
        return p, a
    if reg.get(folder) or os.path.normcase(os.path.realpath(path)) in _registered(reg):
        p.blockers.append(tr("{name} is already in the list.", name=folder))
        return p, a
    tocs = _toc_files(path)
    if not tocs:
        p.blockers.append(tr("{name} has no .toc with the folder's name – the game would not load it either.", name=folder))
        return p, a
    if not shutil.which("git"):
        p.blockers.append(tr("git is missing."))
        return p, a

    has_git = os.path.exists(os.path.join(path, ".git"))
    tags = _git_out(path, "tag", "--list").splitlines() if has_git else []
    found = detect.summary(detect.local_paths(path), detect.read_local(path), tags, tocs)
    repo = github_repo(path) if has_git else ""
    branch = (_git_out(path, "rev-parse", "--abbrev-ref", "HEAD") if has_git else "") or "main"
    if branch == "HEAD":
        branch = "main"
    has_commit = bool(_git_out(path, "rev-parse", "--verify", "-q", "HEAD")) if has_git else False
    gitdir = None if has_git else os.path.join(registry.WORKSPACE_DIR or setup.workspace(), f"{folder}.git")
    if gitdir and os.path.exists(gitdir):
        p.blockers.append(tr("The git folder already exists: {path}", path=gitdir))

    new_repo = ""
    if gh and not repo:
        owner = newaddon._owner(reg)
        if not owner:
            p.blockers.append(tr("Cannot find the GitHub account – sign in with gh auth login."))
        elif not shutil.which("gh"):
            p.blockers.append(tr("gh (GitHub CLI) is missing."))
        else:
            new_repo = f"{owner}/{newaddon.default_slug(folder)}"
            if any(x.repo and x.repo.lower() == new_repo.lower() for x in reg.addons):
                p.blockers.append(tr("{repo} is already used by another addon.", repo=new_repo))
            elif _repo_exists(new_repo):
                p.blockers.append(tr("{repo} already exists on GitHub – fetch it with \"Fetch my addons from GitHub\" instead.", repo=new_repo))  # noqa: E501

    commit_all = not has_commit
    if commit_all:   # the first commit includes everything in the folder: no keys, no files that are too large
        rels = [x for x in sorted(os.listdir(path)) if x != ".git"]
        for name, what in keyguard.scan(path, rels):
            p.blockers.append(tr("{file} looks like a key or password ({what}) – it is not committed. Keys never belong in an addon: players download its files, and on GitHub it cannot be taken back. Move it out of the addon's folder, or add it to .gitignore.", file=name, what=what))  # noqa: E501
        if new_repo:
            for rel in detect.local_paths(path):
                try:
                    if os.path.getsize(os.path.join(path, rel)) > GITHUB_MAX:
                        p.blockers.append(tr("{file} is larger than 100 MB – GitHub does not take it.", file=rel))
                except OSError:
                    pass
    if p.blockers:
        return p, a

    a = registry.Addon(name=folder, repo=repo or new_repo, workdir=path, gitdir=gitdir, branch=branch, toc=tocs,
                       tag_prefix=found["tag_prefix"], version_in_toc=found["version_in_toc"])
    g = lambda *args: release._git(a, *args)  # noqa: E731
    p.notes.append(tr("Folder: {path}", path=path))
    if has_git:
        p.notes.append(tr("It already has git (branch {branch}) – used as it is.", branch=branch))
        if repo:
            p.notes.append(tr("GitHub: https://github.com/{repo}", repo=repo))
    else:
        p.notes.append(tr("Git folder: {path}", path=gitdir))
        p.commands += [
            (tr("git init (the git folder in the workspace)"),
             ["git", "init", "-b", "main", f"--separate-git-dir={gitdir}", path]),
        ]
    p.commands.append((tr("Settings: no false permission changes"), g("config", "core.fileMode", "false")))
    if not newaddon._global_identity() and not _git_out(path, "config", "user.email"):
        user, email = newaddon._git_user(reg)
        owner = (new_repo or repo).split("/")[0] if (new_repo or repo) else ""
        user = user or owner or folder
        email = email or (f"{owner}@users.noreply.github.com" if owner else f"{folder.lower()}@localhost")
        p.commands += [(tr("Commit name"), g("config", "user.name", user)),
                       (tr("Commit e-mail"), g("config", "user.email", email))]
    if commit_all:
        p.commands += [(tr("Add all files in the folder to the first commit"), g("add", "-A")),
                       ("Commit: Initial commit", g("commit", "-m", "Initial commit"))]
    elif has_git:
        tracked, untracked = gitinfo.dirty(a)
        if tracked or untracked:
            p.notes.append(tr("{n} changed file(s) are left as they are – Push takes them.", n=len(tracked) + len(untracked)))
    if new_repo:
        p.notes.append(tr("GitHub: https://github.com/{repo} (private)", repo=new_repo))
        title = _toc_field(toc.read(os.path.join(path, tocs[0])), "Notes") or folder
        p.commands += [
            (tr("Create the private repo {repo} on GitHub", repo=new_repo),
             ["gh", "repo", "create", new_repo, "--private", "--description", title[:300]]),
            (tr("Connect to GitHub"), g("remote", "add", "origin", f"https://github.com/{new_repo}.git")),
            (tr("Push {branch}", branch=branch), g("push", "-u", "origin", branch)),
        ]
    elif not repo:
        p.notes.append(tr("Only on this computer (without GitHub): the versions are saved in git here. GitHub can be connected later."))

    d = {"name": folder, **found}
    p.notes += _found_notes(d)
    # an add-on to someone else's addon: the toc depends on an installed addon written by someone else
    toc_text = toc.read(os.path.join(path, tocs[0]))
    own_author = _toc_field(toc_text, "Author").lower()
    base = ""
    folders = {f.lower(): f for f in os.listdir(reg.addons_dir)}
    deps = _deps(toc_text) + [d.strip().lower() for d in (re.search(r"^##\s*OptionalDeps\s*:\s*(.+?)\s*$", toc_text, re.M | re.I) or [None, ""])[1].split(",") if d.strip()]
    for dep in deps:
        real = folders.get(dep)
        dtocs = _toc_files(os.path.join(reg.addons_dir, real)) if real else []
        if not dtocs or any(x.name.lower() == dep for x in reg.addons):
            continue
        author = _toc_field(toc.read(os.path.join(reg.addons_dir, real, dtocs[0])), "Author").lower()
        if author != own_author:
            base = real
            break
    if base:
        p.notes.append(tr("It builds on {base} (someone else's addon): the AI reads a copy of {base}'s code and never changes it, and GoblinAddon tells you when {base} is updated.", base=base))  # noqa: E501
    entry = {"name": folder, "repo": a.repo, "workdir": f"{{AddOns}}/{folder}",
             "gitdir": f"{{workspace}}/{folder}.git" if gitdir else None, "branch": branch, "toc": tocs,
             "tag_prefix": found["tag_prefix"], "version_in_toc": found["version_in_toc"],
             "version_files": found["version_files"], "changelogs": found["changelogs"],
             "release": found["release"], "seasonal": []}
    if base:
        entry["builds_on"] = base
    with open(registry.REGISTRY, encoding="utf-8") as f:
        reg_text = f.read()
    json.loads(newaddon._insert_entry(reg_text, entry))   # is it writable?
    p.commands.append((tr("addons.json: {name} is added to the list", name=folder), step_registry(entry, reg_text)))
    return p, a


def _found_notes(d):
    from .importer import found_notes   # noqa: PLC0415 (importer does not import adopt)
    out = found_notes(d)
    if d.get("release"):
        out.append(tr("{name} has a release workflow – Release uploads to CurseForge.", name=d["name"]))
    if d.get("changelogs"):
        out.append(tr("Changelog: {files}", files=", ".join(c["file"] for c in d["changelogs"])))
    return out
