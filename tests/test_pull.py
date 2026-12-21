"""Pull: what differs is shown first, and nothing of the user's own is ever lost ("GitHub" = a local bare repo)."""
import dataclasses
import os

from conftest import git, write
from gcpanel import gitinfo, newaddon, pull, registry, release


def _pair(name, tmp_path):
    """(the addon here, another computer's clone of the same repo). The lua file has 20 lines."""
    p, a = newaddon.plan(registry.load(), name, title=name, notes="", slug=name.lower(), interface="110207")
    release.execute(p, a)
    a = dataclasses.replace(registry.load().get(name), repo=f"me/{name.lower()}")
    write(a.path("Code.lua"), "".join(f"-- line {i}\n" for i in range(20)))
    git(a.workdir, "add", "-A")
    git(a.workdir, "commit", "-qm", "Code")
    remote, other = str(tmp_path / "r.git"), str(tmp_path / "other")
    git(str(tmp_path), "init", "-q", "--bare", remote)
    git(a.workdir, "remote", "add", "origin", remote)
    git(a.workdir, "push", "-q", "origin", "main")
    git(str(tmp_path), "clone", "-q", remote, other)
    return a, other


def _edit(folder, old, new, name="Code.lua"):
    path = os.path.join(folder, name)
    text = open(path).read()
    assert old in text
    write(path, text.replace(old, new))


def _elsewhere(other, msg="Elsewhere"):
    git(other, "add", "-A")
    git(other, "commit", "-qm", msg)
    git(other, "push", "-q", "origin", "main")


def test_shows_the_difference_then_matches_github(workspace, tmp_path):
    a, other = _pair("Pully", tmp_path)
    assert not pull.plan(a).ok   # nothing to pull
    _edit(other, "-- line 3\n", "-- line three\n")
    write(os.path.join(other, "Nyå fil.lua"), "-- new\n")
    _elsewhere(other)
    head = git(a.workdir, "rev-parse", "HEAD")
    p = pull.plan(a)
    text = release.describe(p, a)
    assert p.ok, p.blockers
    assert "Elsewhere" in text and "+-- line three" in text and "--- a/Nyå fil.lua" in text
    assert git(a.workdir, "rev-parse", "HEAD") == head and "three" not in open(a.path("Code.lua")).read()
    assert not release.push_plan(a).ok   # Push points to Pull
    release.execute(p, a)
    assert git(a.workdir, "rev-parse", "HEAD") == git(other, "rev-parse", "HEAD")
    assert not gitinfo.behind(a) and git(a.workdir, "status", "--porcelain") == ""


def test_own_changes_are_kept(workspace, tmp_path):
    a, other = _pair("Keepy", tmp_path)
    _edit(other, "-- line 3\n", "-- theirs\n")
    _elsewhere(other)
    _edit(a.workdir, "-- line 15\n", "-- mine\n")   # the same file, other lines
    p = pull.plan(a)
    assert p.ok, p.blockers
    assert git(a.workdir, "stash", "list") == ""
    release.execute(p, a)
    text = open(a.path("Code.lua")).read()
    assert "-- theirs\n" in text and "-- mine\n" in text
    assert git(a.workdir, "stash", "list") == "" and gitinfo.dirty(a)[0] == ["Code.lua"]


def test_stops_on_the_same_lines(workspace, tmp_path):
    a, other = _pair("Clashy", tmp_path)
    _edit(other, "-- line 3\n", "-- theirs\n")
    _elsewhere(other)
    _edit(a.workdir, "-- line 3\n", "-- mine\n")
    p = pull.plan(a)
    assert not p.ok and "Code.lua" in p.blockers[0] and "+-- theirs" in p.diff   # the difference is still shown
    git(a.workdir, "commit", "-qam", "Mine")   # the same as a commit
    p = pull.plan(a)
    assert not p.ok and "Code.lua" in p.blockers[0]
    assert "-- mine\n" in open(a.path("Code.lua")).read()


def test_commits_on_both_sides(workspace, tmp_path):
    a, other = _pair("Bothy", tmp_path)
    _edit(other, "-- line 3\n", "-- theirs\n")
    _elsewhere(other)
    _edit(a.workdir, "-- line 15\n", "-- mine\n")
    git(a.workdir, "commit", "-qam", "Mine")
    mine = git(a.workdir, "rev-parse", "HEAD")
    p = pull.plan(a)
    assert p.ok and p.warnings
    assert "Mine" in release.describe(p, a)
    release.execute(p, a)
    text = open(a.path("Code.lua")).read()
    assert "-- theirs\n" in text and "-- mine\n" in text
    git(a.workdir, "merge-base", "--is-ancestor", mine, "HEAD")   # the history is not rewritten
    assert release.push_plan(a).ok


def test_never_overwrites_files_outside_git(workspace, tmp_path):
    a, other = _pair("Ignory", tmp_path)
    write(os.path.join(other, "Secret.lua"), "-- theirs\n")
    git(other, "add", "-f", "Secret.lua")
    _elsewhere(other)
    write(a.path("Secret.lua"), "-- mine\n")
    with open(git(a.workdir, "rev-parse", "--path-format=absolute", "--git-path", "info/exclude"), "a") as f:
        f.write("Secret.lua\n")   # git itself overwrites ignored files without asking
    p = pull.plan(a)
    assert not p.ok and "Secret.lua" in p.blockers[0]


def test_no_github(workspace, tmp_path):
    a, _ = _pair("Offline", tmp_path)
    git(a.workdir, "remote", "set-url", "origin", str(tmp_path / "gone.git"))
    assert not pull.plan(a).ok
    assert not pull.plan(dataclasses.replace(a, repo=None)).ok
