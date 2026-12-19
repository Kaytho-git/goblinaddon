"""Remove unreleased commits that change nothing: only when the files are as in the tag, also on "GitHub" (a
local bare repo as origin), and never if GitHub has something the computer lacks."""
import dataclasses
import os

from conftest import git
from gcpanel import dropunreleased, gitinfo, newaddon, registry, release


def _tagged(name, tmp_path):
    p, a = newaddon.plan(registry.load(), name, title=name, notes="", slug=name.lower(), interface="110207")
    release.execute(p, a)
    a = dataclasses.replace(registry.load().get(name), repo=f"me/{name.lower()}", tag_prefix="v")
    remote = str(tmp_path / f"{name}.git")
    git(str(tmp_path), "init", "-q", "--bare", remote)
    git(a.workdir, "remote", "add", "origin", remote)
    git(a.workdir, "tag", "v1.0.0")
    git(a.workdir, "push", "-q", "origin", "main", "v1.0.0")
    return a, remote


def _commit(a, text, msg):
    with open(os.path.join(a.workdir, f"{a.name}.lua"), "w") as f:
        f.write(text)
    git(a.workdir, "commit", "-qam", msg)


def test_test_and_undo_are_removed_everywhere(workspace, tmp_path):
    a, remote = _tagged("Jokes", tmp_path)
    orig = open(os.path.join(a.workdir, "Jokes.lua")).read()
    _commit(a, orig + "-- joke\n", "Test")
    _commit(a, orig, "Removed test joke")
    git(a.workdir, "push", "-q", "origin", "main")
    st = gitinfo.status(a, None, do_luacheck=False)
    assert len(st.since_tag) == 2 and st.same_as_tag
    p = dropunreleased.plan(a)
    assert p.ok, p.blockers
    assert any("force" in w for w in p.warnings)
    tag = git(a.workdir, "rev-parse", "v1.0.0^{commit}")
    assert git(remote, "rev-parse", "main") != tag                         # the plan changes nothing
    release.execute(p, a)
    assert git(a.workdir, "rev-parse", "HEAD") == tag
    assert git(remote, "rev-parse", "main") == tag
    assert git(a.workdir, "status", "--porcelain") == ""
    assert not gitinfo.status(a, None, do_luacheck=False).since_tag


def test_only_when_nothing_changes(workspace, tmp_path):
    a, _ = _tagged("Real", tmp_path)
    _commit(a, "-- a real change\n", "Real change")
    assert not gitinfo.status(a, None, do_luacheck=False).same_as_tag
    p = dropunreleased.plan(a)
    assert not p.ok and git(a.workdir, "log", "-1", "--format=%s") == "Real change"


def test_stops_when_github_has_more(workspace, tmp_path):
    a, remote = _tagged("Ahead", tmp_path)
    orig = open(os.path.join(a.workdir, "Ahead.lua")).read()
    _commit(a, orig + "-- x\n", "Test")
    _commit(a, orig, "Undo")
    # another computer has pushed something this one does not have
    other = str(tmp_path / "other")
    git(str(tmp_path), "clone", "-q", remote, other)
    git(other, "config", "user.name", "o")
    git(other, "config", "user.email", "o@l")
    with open(os.path.join(other, "New.lua"), "w") as f:
        f.write("-- elsewhere\n")
    git(other, "add", "-A")
    git(other, "commit", "-qm", "Elsewhere")
    git(other, "push", "-q", "origin", "main")
    p = dropunreleased.plan(a)
    assert not p.ok and any("fetch" in b for b in p.blockers)
