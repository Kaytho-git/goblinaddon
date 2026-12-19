"""Remove an addon from the program, as a release.Plan (shown before OK, then does exactly that).

Always: the entry out of addons.json (in the file's own style). Optional (delete_files): the folder in AddOns (a link is removed as
a link, and the clone it points to in the work folder is removed too), the git folder in the work folder and the chat log.
Only paths inside AddOns or the work folder are removed. The repo on GitHub is never touched – the plan says so.
"""
import json
import os
import shutil
import stat
import subprocess

from . import chatlog, gitinfo, proc, registry, release
from .i18n import t as tr


def entry_spans(text):
    """[(start, end)] for each entry in "addons" in the registry's text (strings are skipped)."""
    start = text.index('"addons"')
    j = text.index("[", start) + 1
    spans, depth, obj = [], 0, None
    while j < len(text):
        c = text[j]
        if c == '"':  # skip strings
            j += 1
            while text[j] != '"':
                j += 2 if text[j] == "\\" else 1
        elif c in "{[":
            if depth == 0 and c == "{":
                obj = j
            depth += 1
        elif c in "}]":
            if depth == 0:   # listans slut
                break
            depth -= 1
            if depth == 0 and c == "}":
                spans.append((obj, j + 1))
        j += 1
    return spans


def remove_entry(text, name):
    """addons.json without the entry `name`, otherwise untouched (hand-written style, comments in _om/_about)."""
    spans = entry_spans(text)
    for i, (a, b) in enumerate(spans):
        if json.loads(text[a:b]).get("name") != name:
            continue
        if i > 0:                  # ",\n    {entry}" after the previous entry
            a = spans[i - 1][1]
        elif len(spans) > 1:       # first entry: "{entry},\n    " up to the next
            b = spans[1][0]
        new = text[:a] + text[b:]
        json.loads(new)  # must still be valid JSON
        return new
    raise ValueError(name)


def _inside(path, bases):
    p = os.path.normcase(os.path.abspath(path))
    return any(b and p.startswith(os.path.normcase(os.path.abspath(b)) + os.sep) for b in bases)


def _rmtree(path):
    """Like shutil.rmtree, but git's read-only files (Windows) are removed too."""
    def again(func, p, _):
        os.chmod(p, stat.S_IWRITE)
        func(p)
    shutil.rmtree(path, onerror=again)


def step_remove(path):
    """Python step: removes a link (only the link) or a folder with everything in it."""
    def run():
        if os.path.islink(path) or (os.path.isfile(path)):
            os.unlink(path)
        elif os.path.isdir(path):
            # Windows: a link from mklink /J is no symlink for islink – rmdir takes only the link
            if hasattr(os.path, "isjunction") and os.path.isjunction(path):
                os.rmdir(path)
            else:
                _rmtree(path)
    return run


def _git_out(addon, *args):
    try:
        r = subprocess.run(release._git(addon, *args), capture_output=True, env=gitinfo.ENV, timeout=15,
                           **proc.kwargs())
        return r.stdout.strip() if r.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None


def plan(reg, addon, delete_files=False):
    """(Plan, Target). Nothing changes here."""
    p = release.Plan(tr("Remove {name}", name=addon.name))
    p.reload = True
    with open(registry.REGISTRY, encoding="utf-8") as f:
        old = f.read()
    try:
        p.files[registry.REGISTRY] = (old, remove_entry(old, addon.name))
    except (ValueError, json.JSONDecodeError):
        p.blockers.append(tr("{name} is not in addons.json.", name=addon.name))
        return p, Target
    p.notes.append(tr("{name} is removed from the list (addons.json).", name=addon.name))
    if addon.repo:
        p.notes.append(tr("The repo {repo} on GitHub is not touched – delete it on GitHub if you want it gone.",
                          repo=addon.repo))
    if not delete_files:
        p.notes.append(tr("The files stay: the folder in AddOns (the game still loads it) and the git history."))
        return p, Target

    bases = [reg.addons_dir, registry.WORKSPACE_DIR]
    paths = []
    work = addon.workdir
    if os.path.lexists(work):
        paths.append((tr("Delete the folder {path}", path=work), work))
        real = os.path.realpath(work)
        if real != os.path.abspath(work) and os.path.isdir(real):   # link into AddOns → the clone in the work folder
            paths.append((tr("Delete the folder {path}", path=real), real))
    if addon.gitdir and os.path.isdir(addon.gitdir):
        paths.append((tr("Delete the git folder {path}", path=addon.gitdir), addon.gitdir))
    for _, path in paths:
        if not _inside(path, bases):
            p.blockers.append(tr("Will not delete outside AddOns and the workspace: {path}", path=path))
    if os.path.isdir(work):
        changed = _git_out(addon, "status", "--porcelain")
        if changed:
            p.warnings.append(tr("{n} changed or new file(s) that are not saved as a version are lost.",
                                 n=len(changed.splitlines())))
        local = _git_out(addon, "log", "--branches", "--not", "--remotes", "--oneline")
        if local or not addon.repo:
            p.warnings.append(tr("Versions that only exist on this computer are lost for good."))
        elif addon.repo:
            p.warnings.append(tr("If the repo on GitHub is deleted too, the history is lost for good."))
    p.commands += [(d, step_remove(path)) for d, path in paths]
    chat = chatlog.path(addon.name)
    if os.path.isfile(chat):
        p.commands.append((tr("Delete the chat history"), step_remove(chat)))
    return p, Target


class Target:
    """release.execute needs an addon for the files' paths – the registry has an absolute path."""
    name = ""
    workdir = "/"

    @staticmethod
    def path(rel):
        return rel
