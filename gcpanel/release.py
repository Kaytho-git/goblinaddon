"""Plans that are first shown and then run: release (tag → CurseForge), push and toc bump.

A plan is computed without changing anything. `describe()` gives the text shown to
the user; `execute()` does exactly what it says.
"""
import datetime
import difflib
import os
import re
import subprocess
from dataclasses import dataclass, field

from . import changelog, gitinfo, keyguard, proc, toc
from .i18n import t as tr


@dataclass
class Plan:
    title: str
    files: dict = field(default_factory=dict)    # relative path -> (old text, new text)
    commit_files: list = field(default_factory=list)  # already changed files that go along
    first: list = field(default_factory=list)     # (explanation, argv) run before the files are written
    commands: list = field(default_factory=list)  # (explanation, argv) – or a Python function (step_*)
    blockers: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    notes: list = field(default_factory=list)
    diff: str = ""   # shown last: what git itself will change (pull.py)

    @property
    def ok(self):
        return not self.blockers


def bump(version, part="patch"):
    nums = [int(x) for x in re.findall(r"\d+", version or "0.0.0")]
    nums = (nums + [0, 0, 0])[:3]
    i = {"major": 0, "minor": 1, "patch": 2}[part]
    nums[i] += 1
    for j in range(i + 1, 3):
        nums[j] = 0
    return ".".join(str(n) for n in nums)


def _git(addon, *args):
    return [*gitinfo.GIT, "-C", addon.workdir, *args]


# ------------------------------------------------------------------ release
def waiting_version(addon):
    """The version in the toc when it is newer than the last tag and not tagged itself (bumped by hand or by the AI),
    otherwise None. It is released as it is: another bump would leave its changelog text behind."""
    last = gitinfo.last_tag(addon)
    if not addon.version_in_toc or not last:
        return None
    v = gitinfo.current_version(addon)

    def nums(s):
        return ([int(x) for x in re.findall(r"\d+", s or "")] + [0, 0, 0])[:3]
    if nums(v) <= nums(gitinfo.strip_prefix(addon, last)) or gitinfo.tag_exists(addon, f"{addon.tag_prefix or ''}{v}"):
        return None
    return v


def has_entry(addon, cl, version):
    """The changelog's newest entry is this version."""
    try:
        head = changelog.latest_entry_example(cl["style"], toc.read(addon.path(cl["file"]))).splitlines()[:3]
    except OSError:
        return False
    return any(re.search(rf"(?<![\d.]){re.escape(version)}(?![\d.])", x) for x in head)


def release_plan(addon, part, entries, date=None):
    date = date or datetime.date.today().isoformat()
    p = Plan(tr("Release {name} to CurseForge", name=addon.name))
    if not addon.release:
        p.blockers.append(tr("The addon has no release workflow – push only."))
        return p
    old = gitinfo.current_version(addon)
    new = old if part == "current" else bump(old, part)   # current: already bumped (waiting_version)
    tag = f"{addon.tag_prefix or ''}{new}"
    if part == "current":
        p.notes.append(tr("Version {new} is already set, tag {tag}", new=new, tag=tag))
    else:
        p.notes.append(tr("Version {old} → {new}, tag {tag}", old=old, new=new, tag=tag))

    if gitinfo.current_branch(addon) != addon.branch:
        p.blockers.append(tr("Not on {branch}.", branch=addon.branch))
    if gitinfo.tag_exists(addon, tag):
        p.blockers.append(tr("The tag {tag} already exists.", tag=tag))
    if gitinfo.behind(addon):
        p.blockers.append(tr("origin/{branch} has commits that are not here – press Pull first.", branch=addon.branch))
    last = gitinfo.last_tag(addon)
    since = gitinfo.commits_since(addon, last)
    tracked, untracked = gitinfo.dirty(addon)
    if not since and not tracked:
        p.warnings.append(tr("No commits since {last} – the release will be the same as the last one.", last=last))
    if untracked:
        p.warnings.append(tr("{n} untracked files are NOT included: ", n=len(untracked)) + ", ".join(untracked[:8])
                          + (" …" if len(untracked) > 8 else ""))

    # the files that change
    def change(rel, fn):
        path = addon.path(rel)
        old_text = p.files[rel][1] if rel in p.files else toc.read(path)
        try:
            new_text = fn(old_text)
        except (ValueError, KeyError) as e:
            p.blockers.append(f"{rel}: {e}")
            return
        if new_text != old_text:
            p.files[rel] = (p.files[rel][0] if rel in p.files else old_text, new_text)

    if addon.version_in_toc:
        for t in addon.toc:
            change(t, lambda s: toc.set_version(s, new) if not (toc.parse_version(s) or "").startswith("@") else s)
    for vf in addon.version_files:
        rx = re.compile(vf["pattern"])

        def repl(s, rx=rx, rel=vf["file"]):
            m = rx.search(s)
            if not m:
                raise ValueError(tr("cannot find the version ({pattern})", pattern=rx.pattern))
            return s[:m.start(1)] + new + s[m.end(1):]
        change(vf["file"], repl)
    written = [cl for cl in addon.changelogs if part == "current" and has_entry(addon, cl, new)]
    if written:   # shown as it stands (indented: "- " at the start of a line is coloured as a removed line)
        text = changelog.latest_entry_example(written[0]["style"], toc.read(addon.path(written[0]["file"])), 4000)
        p.notes.append(tr("{file} already has the text for {version}:", file=", ".join(c["file"] for c in written), version=new)
                       + "\n" + "\n".join("    " + x for x in text.splitlines() if x.strip("- ")))
    if entries and written:
        p.warnings.append(tr("The text in the box is not used in the files that already have {version} – change it there instead.", version=new))
    if entries:
        for cl in [c for c in addon.changelogs if c not in written]:
            change(cl["file"], lambda s, st=cl["style"]: changelog.apply(st, s, new, date, entries))
    elif len(written) < len(addon.changelogs):
        p.warnings.append(tr("No changelog text – the changelog files are left untouched."))
    body = ""
    if entries and not addon.changelogs:   # no changelog file: the text goes into the commit message, which the
        body = "\n\n" + "\n".join(f"- {k.capitalize()}: {t}" for k, t in entries)   # workflow puts on CurseForge
        p.notes.append(tr("No changelog file: the text goes into the release commit, and the workflow puts it on CurseForge with the other commits since {last}.", last=last or tr("the start")))  # noqa: E501

    p.commit_files = [f for f in tracked if f not in p.files]
    if p.commit_files:
        p.warnings.append(tr("Files already changed are included in the commit (see the list)."))
    # files git ignores (e.g. a changelog kept only locally): written, but not included in the commit
    local = gitinfo.ignored(addon, list(p.files))
    for rel in local:
        p.notes.append(tr("{file} is ignored by git – it is updated here only, not in the commit.", file=rel))
    add = [f for f in p.files if f not in local] + p.commit_files

    msg = addon.release_commit.format(version=new, tag=tag)
    if add:
        p.commands.append((tr("Add the files to the commit"), _git(addon, "add", "--", *add)))
        p.commands.append((f"Commit: {msg}{body}", _git(addon, "commit", "-m", msg + body)))
    elif body:   # nothing to change (version only in the tag): an empty commit carries the text
        p.commands.append((f"Commit: {msg}{body}", _git(addon, "commit", "--allow-empty", "-m", msg + body)))
    if last and gitinfo.tag_annotated(addon, last):
        p.commands.append((tr("Tag {tag} (annotated, like the last one)", tag=tag), _git(addon, "tag", "-a", tag, "-m", f"Version {new}")))
    else:
        p.commands.append((tr("Tag {tag}", tag=tag), _git(addon, "tag", tag)))
    p.commands.append((tr("Push {branch}", branch=addon.branch), _git(addon, "push", "origin", addon.branch)))
    p.commands.append((tr("Push the tag {tag} → the GitHub workflow uploads to CurseForge", tag=tag),
                       _git(addon, "push", "origin", tag)))
    return p


# ------------------------------------------------------------------ push
def _no_keys(p, addon, files):
    """STOP if a file that would be committed looks like or contains a key (keyguard.py)."""
    for name, what in keyguard.scan(addon.workdir, files):
        p.blockers.append(tr("{file} looks like a key or password ({what}) – it is not committed. Keys never belong in an addon: players download its files, and on GitHub it cannot be taken back. Move it out of the addon's folder, or add it to .gitignore.", file=name, what=what))  # noqa: E501


def save_plan(addon, commit_message):
    """Addon without GitHub: "Save version" = a commit on the computer, no push."""
    p = Plan(tr("Save a version of {name}", name=addon.name))
    tracked, untracked = gitinfo.dirty(addon)
    files = tracked + untracked
    if not files:
        p.blockers.append(tr("Nothing to save – no changed files."))
    if not commit_message:
        p.blockers.append(tr("Write what changed."))
    _no_keys(p, addon, files)
    if p.blockers:
        return p
    p.commit_files = files
    p.commands.append((tr("Add the changed and new files to the version"), _git(addon, "add", "-A")))
    p.commands.append((tr("Save: {message}", message=commit_message), _git(addon, "commit", "-m", commit_message)))
    p.notes.append(tr("Saved only on this computer (no GitHub)."))
    return p


def push_plan(addon, commit_message=None):
    if not addon.repo:
        return save_plan(addon, commit_message)
    p = Plan(tr("Push {name} ({branch})", name=addon.name, branch=addon.branch))
    if gitinfo.current_branch(addon) != addon.branch:
        p.blockers.append(tr("Not on {branch}.", branch=addon.branch))
    if gitinfo.behind(addon):
        p.blockers.append(tr("origin/{branch} has commits that are not here – press Pull first.", branch=addon.branch))
    tracked, untracked = gitinfo.dirty(addon)
    ahead = gitinfo.unpushed(addon)
    # The chat never commits by itself: changed and new files (except .gitignore) go along here, listed in the plan.
    files = tracked + untracked
    if files and commit_message:
        _no_keys(p, addon, files)
        p.commit_files = files
        p.commands.append((tr("Add the changed and new files to a commit"), _git(addon, "add", "--", *files)))
        p.commands.append((f"Commit: {commit_message}", _git(addon, "commit", "-m", commit_message)))
    elif files:
        p.warnings.append(tr("{n} changed files are not committed and are not included.", n=len(files)))
    for h, s in ahead:
        p.notes.append(f"{h}  {s}")
    if not ahead and not p.commit_files:
        p.blockers.append(tr("Nothing to push."))
    p.commands.append((tr("Push {branch} to origin", branch=addon.branch), _git(addon, "push", "origin", addon.branch)))
    return p


# ------------------------------------------------------------------ toc
def toc_plan(addons, interface):
    """One plan per addon (only those that need a bump)."""
    plans = []
    for a in addons:
        p = Plan(tr("toc {interface} in {name}", interface=interface, name=a.name))
        for tf in a.toc:
            try:
                s = toc.read(a.path(tf))
            except OSError as e:
                p.blockers.append(f"{tf}: {e}")
                continue
            n = toc.bump_interface(s, interface)
            if n is not None:
                p.files[tf] = (s, n)
        if p.files or p.blockers:
            plans.append((a, p))
    return plans


# ------------------------------------------------------------------ show/run
def describe(p, addon=None):
    out = [p.title, "=" * len(p.title)]
    for n in p.notes:
        out.append(n)
    if p.blockers:
        out += ["", tr("STOP:")] + [f"  ✗ {b}" for b in p.blockers]
    if p.warnings:
        out += ["", tr("Note:")] + [f"  ! {w}" for w in p.warnings]
    if p.commit_files:
        out += ["", tr("Files already changed that are included:")] + [f"  {f}" for f in p.commit_files]
        if addon:
            stat = gitinfo.out(addon, "diff", "--stat", "HEAD", "--", *p.commit_files)
            if stat:
                out += ["", stat]
    if p.commands or p.first:
        out += ["", tr("Steps, in order:")]
        steps = [(d, argv) for d, argv in p.first]
        if p.files:
            steps.append((tr("Write {n} file(s) (the changes below)", n=len(p.files)), None))
        steps += p.commands
        for i, (d, argv) in enumerate(steps, 1 if p.first else (0 if p.files else 1)):
            out.append(f"  {i}. {d}")
            if argv is None or callable(argv):   # Python step: the explanation is enough
                continue
            n = len(gitinfo.GIT) + 2
            shown = ["git", *argv[n:]] if argv[:n - 2] == gitinfo.GIT else argv
            out.append("       $ " + " ".join(_q(a) for a in shown))
    for rel, (a, b) in p.files.items():
        shown = os.path.basename(rel) if os.path.isabs(rel) else rel
        out += ["", *difflib.unified_diff(a.splitlines(), b.splitlines(), f"a/{shown}", f"b/{shown}",
                                          lineterm="", n=2)]
    if p.diff:
        out.append(p.diff)
    return "\n".join(out)


def _q(s):
    return f"'{s}'" if (" " in s or not s) else s


def execute(p, addon):
    """Writes the files and runs the steps; stops at the first error. Returns log text."""
    if not p.ok:
        raise RuntimeError(tr("The plan has stops: ") + "; ".join(p.blockers))
    log = []
    for rel, (a, b) in p.files.items():
        path = addon.path(rel)
        if _current(path) != a:
            raise RuntimeError(tr("{file} has changed since the preview – redo it.", file=rel))

    def run(steps):
        for d, argv in steps:
            if callable(argv):
                try:
                    argv()
                except OSError as e:
                    log.append(f"✗ {d}\n{e}")
                    raise StepError("\n".join(log)) from e
                log.append(f"✓ {d}")
                continue
            r = subprocess.run(proc.resolve(argv), capture_output=True, env=gitinfo.ENV, **proc.kwargs())
            txt = (r.stdout + r.stderr).strip()
            if r.returncode != 0:
                log.append(f"✗ {d}\n{txt}")
                raise StepError("\n".join(log))
            log.append(f"✓ {d}" + (f"\n{txt}" if txt else ""))

    run(p.first)
    for rel, (_, b) in p.files.items():
        path = addon.path(rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        toc.write(path, b)
        log.append(tr("✓ wrote {file}", file=rel))
    run(p.commands)
    return "\n".join(log)


def step_append_line(path, line):
    """A Python step for a plan: appends the line at the end of the file (unless it is already there). Works on
    every system, unlike `sh -c 'printf … >> file'`."""
    def run():
        try:
            text = toc.read(path)
        except FileNotFoundError:
            text = ""
        if line in text.splitlines():
            return
        os.makedirs(os.path.dirname(path), exist_ok=True)
        toc.write(path, text + ("" if not text or text.endswith("\n") else "\n") + line + "\n")
    return run


def _current(path):
    """The file's text, or "" if it does not exist (a new file in the plan has old text "")."""
    try:
        return toc.read(path)
    except FileNotFoundError:
        return ""


def write_files(p, addon):
    for rel, (_, b) in p.files.items():
        toc.write(addon.path(rel), b)


class StepError(RuntimeError):
    pass

