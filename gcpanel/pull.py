"""Pull: what is on GitHub but not on this computer is shown first and then taken down, as a release.Plan.

The plan runs `git fetch` (touches no files) and lists both sides: the commits, files and diff from GitHub, and what is
only on this computer. Running it merges exactly the commit shown:
- nothing of your own: fast-forward, the files become as on GitHub;
- commits of your own that are not pushed: a merge commit (your history is never rewritten) – Push afterwards;
- changed files that are not committed are kept. If GitHub changed the same files, git lays them aside and puts them
  back (--autostash).
`git merge-tree` tries the result beforehand (writes no files): if both sides changed the same lines the plan stops,
so conflict markers never end up in an addon. A file on this computer that git does not track is never overwritten.
"""
import os

from . import gitinfo, release
from .i18n import t as tr

MAX_COMMITS = 30
MAX_FILES = 40
MAX_DIFF = 3000   # lines shown


def _names(addon, *args):
    s = gitinfo.git(addon, *args, "-z").stdout
    return [x for x in s.split("\0") if x]


def _listed(lines, limit):
    return [f"  {x}" for x in lines[:limit]] + ([f"  … +{len(lines) - limit}"] if len(lines) > limit else [])


def _diff(addon, base, theirs):
    """The diff as release.describe shows diffs: ▸ file, the hunks, no git headers."""
    out, header = [], False
    for line in gitinfo.git(addon, "diff", "--no-color", "--no-ext-diff", "--no-renames", "-U2", base, theirs).stdout.splitlines():
        if line.startswith("diff --git "):
            name = line.split(" b/", 1)[-1]
            out += ["", f"--- a/{name}", f"+++ b/{name}"]
            header = True
        elif line.startswith("@@") or line.startswith("Binary files "):
            header = False
            out.append(line)
        elif not header:
            out.append(line)
    if len(out) > MAX_DIFF:
        out = out[:MAX_DIFF] + ["", tr("… and {n} more lines", n=len(out) - MAX_DIFF)]
    return "\n".join(out)


def _conflicts(addon, ours, theirs):
    """(files where both sides changed the same lines, error text). Tries the merge without touching any files."""
    r = gitinfo.git(addon, "merge-tree", "--write-tree", "--name-only", "--no-messages", ours, theirs)
    if r.returncode == 0:
        return [], ""
    if r.returncode == 1:
        return [x for x in r.stdout.splitlines()[1:] if x], ""
    return [], (r.stderr.strip() or "git merge-tree")


def plan(addon):
    """Plan. Fetches from GitHub, but no files and no history on this computer change here."""
    p = release.Plan(tr("Pull {name} from GitHub ({branch})", name=addon.name, branch=addon.branch))
    if not addon.repo:
        p.blockers.append(tr("The addon is only on this computer – there is no GitHub to pull from."))
        return p
    if gitinfo.current_branch(addon) != addon.branch:
        p.blockers.append(tr("Not on {branch}.", branch=addon.branch))
        return p
    r = gitinfo.fetch(addon)
    if r.returncode != 0:
        p.blockers.append(tr("Could not fetch from GitHub: {error}", error=r.stderr.strip()[:300]))
        return p
    theirs = gitinfo.out(addon, "rev-parse", "--verify", "--quiet", gitinfo.upstream(addon) + "^{commit}")
    if not theirs:
        p.blockers.append(tr("{branch} is not on GitHub yet – Push first.", branch=addon.branch))
        return p
    log = gitinfo.out(addon, "log", "--format=%h  %cs  %s", f"HEAD..{theirs}")
    incoming = log.splitlines() if log else []
    ahead = gitinfo.unpushed(addon)
    tracked, untracked = gitinfo.dirty(addon)

    files = []
    if incoming:
        base = gitinfo.out(addon, "merge-base", "HEAD", theirs)
        if not base:
            p.blockers.append(tr("The addon here and the one on GitHub have no history in common."))
            return p
        files = _names(addon, "diff", "--name-only", "--no-renames", base, theirs)
        added = _names(addon, "diff", "--name-only", "--no-renames", "--diff-filter=A", base, theirs)
        p.notes.append(tr("On GitHub but not here – {n} commit(s):", n=len(incoming)))
        p.notes += _listed(incoming, MAX_COMMITS)
        p.notes.append(tr("They change {n} file(s):", n=len(files)))
        p.notes += _listed(files, MAX_FILES)
        p.diff = _diff(addon, base, theirs)
    if ahead:
        p.notes.append(tr("Only here, not pushed – {n} commit(s):", n=len(ahead)))
        p.notes += _listed([f"{h}  {s}" for h, s in ahead], MAX_COMMITS)
    if tracked or untracked:
        p.notes.append(tr("Only here, changed and not committed – {n} file(s):", n=len(tracked) + len(untracked)))
        p.notes += _listed(tracked + untracked, MAX_FILES)
    if not incoming:
        p.blockers.append(tr("Nothing to pull – everything on GitHub is already here."))
        return p

    # files git does not track here (also ignored ones, which git itself would overwrite without asking)
    top = gitinfo.out(addon, "rev-parse", "--show-toplevel") or addon.workdir
    known = set(_names(addon, "ls-files", "--full-name", ":/"))
    taken = [f for f in added if f not in known and os.path.lexists(os.path.join(top, f))]
    if taken:
        p.blockers.append(tr("These files are new on GitHub but already exist here outside git: {files}. Move or rename yours first, so that they are not overwritten.", files=", ".join(taken[:10])))  # noqa: E501

    same = sorted(set(tracked) & set(files))
    ours = "HEAD"
    if same:
        ours = gitinfo.out(addon, "stash", "create")   # your changed files as a loose commit: nothing is laid aside
        if not ours:
            p.blockers.append(tr("You and GitHub have both changed {files}. Undo your changes first.", files=", ".join(same[:10])))  # noqa: E501
            return p
    clash, error = _conflicts(addon, ours, theirs)
    if error:
        p.blockers.append(tr("Could not try the merge: {error}", error=error[:300]))
    elif clash:
        p.blockers.append(tr("The same lines have been changed both here and on GitHub in {files}. GoblinAddon does not choose for you: undo your change there or merge by hand with git.", files=", ".join(clash[:10])))  # noqa: E501
    if p.blockers:
        return p

    args = ["--autostash"] if same else []
    if same:
        p.notes.append(tr("Your changes in {files} are laid aside and put back on top; they do not collide.", files=", ".join(same[:10])))  # noqa: E501
    elif tracked or untracked:
        p.notes.append(tr("Your changed files are not touched."))
    if ahead:
        p.warnings.append(tr("Both sides have commits: they are joined with a merge commit. Push afterwards to get yours to GitHub."))  # noqa: E501
        args += ["--no-ff", "-m", f"Merge {addon.branch} from GitHub"]
        text = tr("Join the commits from GitHub with yours")
    else:
        args += ["--ff-only"]
        text = tr("Take down the commits from GitHub")
    p.commands.append((text, [*gitinfo.GIT, "-C", addon.workdir, "merge", *args, theirs]))
    return p
