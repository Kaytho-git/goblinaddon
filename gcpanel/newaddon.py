"""New addon: folder in AddOns with toc/lua, short rules (AGENTS.md + CLAUDE.md pointing there) and the details in
docs/notes.md, git with gitdir in the work folder, private GitHub repo
(if GitHub is used – otherwise only git on the computer) and a new entry in addons.json. All as a release.Plan."""
import json
import os
import re
import shutil

from . import basedon, proc, registry, release, setup
from .i18n import t as tr

NAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_-]{1,40}$")
SLUG_RE = re.compile(r"^[A-Za-z0-9._-]{1,100}$")


def default_slug(name):
    return name.lower()


def _owner(reg):
    """The GitHub account: from gh (setup.py), otherwise the one the other addons are under."""
    user = setup.github_login()
    if user:
        return user
    for a in reg.addons:
        if a.repo and "/" in a.repo:
            return a.repo.split("/")[0]
    return None


def _git_user(reg):
    """(name, email) from an existing addon's gitdir, so the commits look the same."""
    for a in reg.addons:
        if a.gitdir and os.path.isfile(os.path.join(a.gitdir, "config")):
            name = email = None
            for line in open(os.path.join(a.gitdir, "config"), encoding="utf-8"):
                k, _, v = line.strip().partition(" = ")
                if k == "name":
                    name = v
                elif k == "email":
                    email = v
            if name and email:
                return name, email
    return None, None


def _global_name():
    import subprocess  # noqa: PLC0415
    r = subprocess.run(["git", "config", "--global", "user.name"], capture_output=True, **proc.kwargs()) \
        if shutil.which("git") else None
    return r.stdout.strip() if r and r.returncode == 0 else None


def _global_identity():
    """True if git already has user.name and user.email (globally)."""
    import subprocess  # noqa: PLC0415
    ok = lambda k: subprocess.run(["git", "config", "--global", k], capture_output=True,  # noqa: E731
                                  **proc.no_window()).returncode == 0
    return shutil.which("git") is not None and ok("user.name") and ok("user.email")


def toc_text(name, title, notes, author, interface, builds_on="", optional=False):
    lines = [f"## Interface: {interface}" if interface else "## Interface: 120000",
             f"## Title: {title}",
             f"## Notes: {notes}" if notes else None,
             f"## Author: {author}",
             "## Version: 0.1.0",
             (f"## {'OptionalDeps' if optional else 'Dependencies'}: {builds_on}") if builds_on else None,
             f"## SavedVariables: {name}DB",
             "",
             f"{name}.lua",
             ""]
    return "\n".join(l for l in lines if l is not None)


def lua_text(name):
    return f'''local addonName, ns = ...

local frame = CreateFrame("Frame")
frame:RegisterEvent("ADDON_LOADED")
frame:SetScript("OnEvent", function(_, event, loaded)
    if event == "ADDON_LOADED" and loaded == addonName then
        {name}DB = {name}DB or {{}}
        frame:UnregisterEvent("ADDON_LOADED")
    end
end)

SLASH_{name.upper().replace("-", "_")}1 = "/{name.lower()}"
SlashCmdList["{name.upper().replace("-", "_")}"] = function()
    print("|cff33ff99" .. addonName .. "|r loaded.")
end
'''


NOTES_FILE = "latest-added.txt"   # optional, local only: what you are working on, so that a new chat can continue


def notes_text(name):
    return f"""# {name}: what we're working on
# Only on this computer: kept out of git and never uploaded. The AI keeps it up to date; you can edit it too.

## In progress

## To try / remember
"""


RULES_FILE = "AGENTS.md"       # the rules, short: read at every start (Codex itself, Claude via CLAUDE.md, all via panel_note)
DETAILS_FILE = "docs/notes.md"  # the details: the AI searches it when needed, never reads it whole


def agents_md(name, title, notes, notes_file=False, builds_on="", optional=False):
    """The rules – short, they go along with every AI start. The details are in DETAILS_FILE."""
    about = f"{title}: {notes}" if notes else title
    extra = (f"- `{NOTES_FILE}` (local, never committed): read it at the start of a new chat. Keep it short: "
             f"what we are doing now and the next step, and what to test in the game. Remove finished work.\n"
             if notes_file else "")
    return f"""# {name}
Details: `{DETAILS_FILE}` (search it for the heading with grep, never read it whole).

World of Warcraft addon (Lua). {about}
Files: `{name}.toc` (load order, Interface number), `{name}.lua`. Saved settings: `{name}DB`.

## Rules
- Work only in this folder and its git repository; the other addons in AddOns are off limits.
- Run git only in this repository (check `git rev-parse --show-toplevel`); never touch another addon's repository.
- Keep this file short (it is read at every start, under ~2 KB): what the addon is, the main files, the rules,
  at most one short line per feature. How each feature is built goes in `{DETAILS_FILE}`, one `## heading`
  per feature – write new details there, not here.
{extra}""" + (basedon.rules_md(builds_on, optional) if builds_on else "")


def claude_md():
    """Claude Code reads CLAUDE.md – it only pulls in AGENTS.md, so that the rules are in one place."""
    return f"@{RULES_FILE}\n"


def details_md(name):
    return f"""# {name}: details
One `## heading` per feature: how it is built, function names, what was tried. Found with grep on the heading,
so keep headings descriptive (e.g. `## Minimap button (Minimap.lua)`).
"""


def registry_entry(name, repo, builds_on=""):
    e = {
        "name": name, "repo": repo, "workdir": f"{{AddOns}}/{name}", "gitdir": f"{{workspace}}/{name}.git",
        "branch": "main", "toc": [f"{name}.toc"], "tag_prefix": None, "version_in_toc": True,
        "version_files": [], "changelogs": [], "release": False, "seasonal": [],
    }
    if builds_on:
        e["builds_on"] = builds_on
    return e


def _insert_entry(text, entry):
    """addons.json with the entry last in "addons", in the file's own hand-written style."""
    body = ",\n".join(f"      {json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}" for k, v in entry.items())
    block = "    {\n" + body + "\n    }"
    start = text.index('"addons"')
    depth, j = 0, text.index("[", start)
    while j < len(text):
        c = text[j]
        if c == '"':  # skip strings (brackets in the text do not count)
            j += 1
            while text[j] != '"':
                j += 2 if text[j] == "\\" else 1
        elif c == "[":
            depth += 1
        elif c == "]":
            depth -= 1
            if depth == 0:
                end = j
                break
        j += 1
    head = text[:end].rstrip()
    sep = "," if not head.endswith("[") else ""
    new = head + sep + "\n" + block + "\n  " + text[end:]
    json.loads(new)  # must still be valid JSON
    return new


def addon_obj(name, repo, reg):
    return registry.Addon(name=name, repo=repo, workdir=os.path.join(reg.addons_dir, name),
                          gitdir=os.path.join(registry.WORKSPACE_DIR, f"{name}.git"), branch="main",
                          toc=[f"{name}.toc"], tag_prefix=None, version_in_toc=True)


def plan(reg, name, title, notes, slug, interface, notes_file=False, builds_on="", optional=False):
    """(Plan, Addon). Nothing changes here. notes_file = the user chose latest-added.txt (otherwise nothing is done with it)."""
    name, slug = name.strip(), slug.strip()
    gh = setup.use_github()
    owner = _owner(reg) if gh else None
    repo = f"{owner}/{slug}" if gh else ""
    a = addon_obj(name, repo, reg)
    p = release.Plan(tr("New addon: {name}", name=name))
    if not NAME_RE.match(name):
        p.blockers.append(tr("The name: letters, digits, - and _ (start with a letter, 2–41 characters)."))
    if not reg.addons_dir:
        p.blockers.append(tr("No WoW folder chosen (Settings)."))
    if gh and not SLUG_RE.match(slug):
        p.blockers.append(tr("The GitHub name: letters, digits, . - and _."))
    if gh and not owner:
        p.blockers.append(tr("Cannot find the GitHub account – sign in with gh auth login."))
    if reg.get(name):
        p.blockers.append(tr("{name} is already in the list.", name=name))
    builds_on = (builds_on or "").strip()
    if builds_on and (builds_on != os.path.basename(builds_on) or not basedon.installed(reg.addons_dir, builds_on)):
        p.blockers.append(tr("{base} is not in AddOns – choose an installed addon to build on.", base=builds_on))
    elif builds_on and builds_on.lower() == name.lower():
        p.blockers.append(tr("An add-on needs its own name, not the name of the addon it builds on."))
    if repo and any(x.repo.lower() == repo.lower() for x in reg.addons):
        p.blockers.append(tr("{repo} is already used by another addon.", repo=repo))
    if os.path.exists(a.workdir):
        p.blockers.append(tr("The folder already exists: {path}", path=a.workdir))
    if os.path.exists(a.gitdir):
        p.blockers.append(tr("The git folder already exists: {path}", path=a.gitdir))
    if gh and not shutil.which("gh"):
        p.blockers.append(tr("gh (GitHub CLI) is missing."))
    if not shutil.which("git"):
        p.blockers.append(tr("git is missing."))
    if p.blockers:
        return p, a
    user, email = _git_user(reg)
    title = title.strip() or name
    p.notes += [tr("Folder: {path}", path=a.workdir), tr("Git folder: {path}", path=a.gitdir)]
    if gh:
        p.notes += [tr("GitHub: https://github.com/{repo} (private)", repo=repo),
                    tr("No CurseForge release yet – push only. Set it up later with the CurseForge button.")]
        p.first.append((tr("Create the private repo {repo} on GitHub", repo=repo),
                        ["gh", "repo", "create", repo, "--private", "--description", notes.strip() or title]))
    else:
        p.notes.append(tr("Only on this computer (without GitHub): the versions are saved in git here. GitHub can be connected later."))
    p.files = {
        f"{name}.toc": ("", toc_text(name, title, notes.strip(), user or _global_name() or owner or name, interface,
                                     builds_on, optional)),
        f"{name}.lua": ("", lua_text(name)),
        RULES_FILE: ("", agents_md(name, title, notes.strip(), notes_file, builds_on, optional)),
        "CLAUDE.md": ("", claude_md()),
        DETAILS_FILE: ("", details_md(name)),
    }
    if notes_file:
        p.files[NOTES_FILE] = ("", notes_text(name))
    with open(registry.REGISTRY, encoding="utf-8") as f:
        old = f.read()
    p.files[registry.REGISTRY] = (old, _insert_entry(old, registry_entry(name, repo, builds_on)))
    if builds_on:
        p.notes.append(tr("Builds on {base} ({kind} in the toc). The AI reads a copy of {base}'s code and never changes it.", base=builds_on, kind="OptionalDeps" if optional else "Dependencies"))  # noqa: E501
    g = lambda *args: release._git(a, *args)  # noqa: E731
    p.commands += [
        (tr("git init (the git folder in the workspace)"),
         ["git", "init", "-b", "main", f"--separate-git-dir={a.gitdir}", a.workdir]),
        (tr("Settings: no false permission changes"), g("config", "core.fileMode", "false")),
    ]
    if user and email:
        p.commands += [(tr("Commit name as in the other addons"), g("config", "user.name", user)),
                       (tr("Commit e-mail as in the other addons"), g("config", "user.email", email))]
    elif not _global_identity():   # git does not know who you are: a name so that commit works
        mail = f"{owner}@users.noreply.github.com" if owner else f"{name.lower()}@localhost"
        p.commands += [(tr("Commit name"), g("config", "user.name", owner or name)),
                       (tr("Commit e-mail"), g("config", "user.email", mail))]
    if notes_file:
        p.commands.append((tr("{file} stays on this computer (kept out of git)", file=NOTES_FILE),
                           release.step_append_line(os.path.join(a.gitdir, "info", "exclude"), NOTES_FILE)))
    p.commands += [
        (tr("Add the files to the first commit"), g("add", "-A")),
        ("Commit: Initial commit", g("commit", "-m", "Initial commit")),
    ]
    if gh:
        p.commands += [
            (tr("Connect to GitHub"), g("remote", "add", "origin", f"https://github.com/{repo}.git")),
            (tr("Push main"), g("push", "-u", "origin", "main")),
        ]
    return p, a
