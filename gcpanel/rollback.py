"""Tillbaka till en äldre version (fliken Commits, högerklick), som en release.Plan.

Filerna i addonen blir som i den valda commiten (`git restore --source=<commit> --worktree -- :/`: ändrade filer
tillbaka, filer som kom till senare tas bort). Inget committas och historiken skrivs aldrig om: tillbakagången
ligger som vanliga ändringar (fliken Ändringar) tills användaren trycker Push / Spara version – och kan ångras
som vilken ändring som helst. Filer som git ignorerar och filer som aldrig varit i git rörs inte.
"""
import re

from . import gitinfo, release
from .i18n import t as tr

SHA_RE = re.compile(r"^[0-9a-fA-F]{4,40}$")


def plan(addon, sha):
    """Plan. Inget ändras här."""
    sha = (sha or "").strip()
    p = release.Plan(tr("Back to version {sha}", sha=sha))
    full = gitinfo.out(addon, "rev-parse", "--verify", "--quiet", sha + "^{commit}") if SHA_RE.match(sha) else None
    if not full:
        p.blockers.append(tr("Cannot find the version {sha}.", sha=sha))
        return p
    if full == gitinfo.out(addon, "rev-parse", "HEAD"):
        p.blockers.append(tr("This is already the latest version."))
        return p
    if gitinfo.out(addon, "status", "--porcelain", "--untracked-files=no"):
        p.blockers.append(tr("There are changes that are not saved as a version – save them (Push / Save version) or undo them first, so that nothing is lost."))  # noqa: E501
    subject = gitinfo.out(addon, "log", "-1", "--format=%s", full) or ""
    date = gitinfo.out(addon, "log", "-1", "--format=%cs", full) or ""
    changed = (gitinfo.out(addon, "diff", "--name-status", "HEAD", full) or "").splitlines()
    if not changed:
        p.blockers.append(tr("The files are already the same as in {sha}.", sha=sha))
        return p
    p.notes.append(tr("The files become as they were in {sha} ({date}): {subject}", sha=sha, date=date,
                      subject=subject))
    names = {"M": tr("changes back"), "A": tr("comes back"), "D": tr("is removed (came later)")}
    for line in changed[:40]:
        st, _, path = line.partition("\t")
        p.notes.append(f"  {path}  – {names.get(st[:1], st)}")
    if len(changed) > 40:
        p.notes.append(f"  … +{len(changed) - 40}")
    p.notes.append(tr("Nothing is committed and the history is kept: the change waits under Changes until you press Push / Save version, and can be undone like any change."))  # noqa: E501
    p.commands.append((tr("Put back the files from {sha}", sha=sha),
                       [*gitinfo.GIT, "-C", addon.workdir, "restore", f"--source={full}", "--worktree", "--", ":/"]))
    return p
