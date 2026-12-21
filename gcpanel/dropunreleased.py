"""Remove unreleased commits that change nothing (e.g. a test and its revert), as a release.Plan.

Offered only when the files in HEAD are exactly as in the latest tag (`gitinfo.same_as_tag`): then only the commits disappear,
no content. `git reset --soft <tag>` (the work directory and unsaved changes are not touched) and, if the commits
are already pushed, `git push --force-with-lease=<branch>:<sha on GitHub>` – stops if GitHub has changed since
the plan was computed. The repo on GitHub is only read (`git ls-remote`) when the plan is computed.
"""
from . import gitinfo, release
from .i18n import t as tr


def _remote_sha(addon):
    r = gitinfo.git(addon, "ls-remote", "origin", f"refs/heads/{addon.branch}")
    if r.returncode != 0:
        return None, False
    line = r.stdout.strip().split("\n")[0] if r.stdout.strip() else ""
    return (line.split()[0] if line else ""), True


def plan(addon):
    """Plan. Nothing changes here."""
    tag = gitinfo.last_tag(addon)
    p = release.Plan(tr("Remove the unreleased commits in {name}", name=addon.name))
    since = gitinfo.commits_since(addon, tag) if tag else []
    if not tag:
        p.blockers.append(tr("{name} has no released version (tag).", name=addon.name))
        return p
    if not since:
        p.blockers.append(tr("There are no unreleased commits."))
        return p
    if not gitinfo.same_as_tag(addon, tag, since):
        p.blockers.append(tr("The commits change the files compared with {tag} – this only removes commits that change nothing. Use Back to this version under Commits instead.", tag=tag))  # noqa: E501
        return p
    tag_sha = gitinfo.out(addon, "rev-parse", f"{tag}^{{commit}}")
    head = gitinfo.out(addon, "rev-parse", "HEAD")
    p.notes.append(tr("The files are exactly as in {tag}, so only these commits disappear – no content:", tag=tag))
    p.notes += [f"  {c[0]}  {c[-1] if len(c) > 1 else ''}" for c in since]
    p.commands.append((tr("Move {branch} back to {tag} (the files are not touched)", branch=addon.branch, tag=tag),
                       [*gitinfo.GIT, "-C", addon.workdir, "reset", "--soft", tag_sha]))
    if addon.repo:
        remote, ok = _remote_sha(addon)
        if not ok:
            p.blockers.append(tr("Cannot reach GitHub to check the repo – try again."))
        elif remote and remote != tag_sha:
            known = gitinfo.git(addon, "merge-base", "--is-ancestor", remote, head).returncode == 0
            if not known:
                p.blockers.append(tr("GitHub has commits that are not on this computer – press Pull first."))
            else:
                p.warnings.append(tr("The commits are already on GitHub: they are removed there too (force push)."))
                p.commands.append((tr("Remove them on GitHub too"),
                                   [*gitinfo.GIT, "-C", addon.workdir, "push", f"--force-with-lease={addon.branch}:{remote}",
                                    "origin", addon.branch]))
    return p
