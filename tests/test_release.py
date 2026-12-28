"""release.py: the version and the Release plan (dry run, nothing runs)."""
import os
import subprocess

import pytest

from conftest import git, write
from gcpanel import registry, release


@pytest.mark.parametrize("old,part,new", [("1.2.3", "patch", "1.2.4"), ("1.2.3", "minor", "1.3.0"),
                                          ("1.2.3", "major", "2.0.0"), ("v1.2", "patch", "1.2.1"),
                                          (None, "patch", "0.0.1")])
def test_bump(old, part, new):
    assert release.bump(old, part) == new


@pytest.fixture
def released_addon(tmp_path):
    """Addon with release workflow, the tag v1.0.0 and a bare 'origin' (no GitHub)."""
    origin = tmp_path / "origin.git"
    subprocess.run(["git", "init", "--bare", "-q", str(origin)], check=True)
    work = str(tmp_path / "Rel")
    write(os.path.join(work, "Rel.toc"), "## Interface: 110207\n## Version: 1.0.0\n\nRel.lua\n")
    write(os.path.join(work, "Rel.lua"), "-- v1\n")
    write(os.path.join(work, "CHANGELOG.md"), "## 1.0.0\n\n- First\n")
    git(work, "init", "-q", "-b", "main")
    git(work, "add", "-A")
    git(work, "commit", "-q", "-m", "First")
    git(work, "tag", "v1.0.0")
    git(work, "remote", "add", "origin", str(origin))
    git(work, "push", "-q", "origin", "main")
    with open(os.path.join(work, "Rel.lua"), "a") as f:
        f.write("-- v2\n")
    git(work, "commit", "-qam", "Second")
    return registry.Addon(name="Rel", repo="me/Rel", workdir=work, gitdir=None, branch="main",
                          toc=["Rel.toc"], tag_prefix="v", version_in_toc=True,
                          changelogs=[{"file": "CHANGELOG.md", "style": "md-plain"}], release=True)


def test_release_plan(released_addon):
    a = released_addon
    head = git(a.workdir, "rev-parse", "HEAD")
    p = release.release_plan(a, "minor", [("added", "Thing")], date="2026-12-19")
    assert p.ok, p.blockers
    assert p.files["Rel.toc"][1].startswith("## Interface: 110207\n## Version: 1.1.0\n")
    assert p.files["CHANGELOG.md"][1].startswith("## 1.1.0\n\n- Thing\n")
    argvs = [argv for _, argv in p.commands]
    assert argvs[-1][-3:] == ["push", "origin", "v1.1.0"]
    assert any(argv[-2:] == ["tag", "v1.1.0"] for argv in argvs)
    # dry run: nothing has changed
    assert git(a.workdir, "rev-parse", "HEAD") == head
    assert git(a.workdir, "tag") == "v1.0.0"
    assert "## Version: 1.0.0" in open(a.path("Rel.toc")).read()


def test_release_plan_blockers(released_addon):
    a = released_addon
    git(a.workdir, "tag", "v1.0.1")
    p = release.release_plan(a, "patch", [])
    assert any("v1.0.1" in b for b in p.blockers)
    assert any("changelog" in w for w in p.warnings)


def test_release_text_without_changelog(released_addon):
    """No changelog file: the text goes into the release commit (the workflow puts commit messages on CurseForge)."""
    a = released_addon
    a.changelogs = []
    p = release.release_plan(a, "patch", [("fixed", "Works again"), ("changed", "Smaller")])
    assert p.ok, p.blockers
    commit = next(argv for _, argv in p.commands if "commit" in argv)
    assert commit[-1] == "Bump version to 1.0.1\n\n- Fixed: Works again\n- Changed: Smaller"
    assert any("release commit" in n for n in p.notes)
    assert not any("changelog" in w for w in p.warnings)
    # without text: only the title, as before
    commit = next(argv for _, argv in release.release_plan(a, "patch", []).commands if "commit" in argv)
    assert commit[-1] == "Bump version to 1.0.1"


def test_no_release_workflow(released_addon):
    released_addon.release = False
    assert not release.release_plan(released_addon, "patch", []).ok


def test_push_plan(released_addon):
    p = release.push_plan(released_addon)
    assert p.ok
    assert any("Second" in n for n in p.notes)
    release.execute(p, released_addon)
    assert not release.push_plan(released_addon).ok   # nothing left to push


# ── Python step in a plan ──
def test_step_append_line(tmp_path):
    f = str(tmp_path / "info" / "exclude")
    release.step_append_line(f, "a.txt")()                # the file and the folder do not exist yet
    assert open(f).read() == "a.txt\n"
    release.step_append_line(f, "a.txt")()                # already there: no duplicate
    assert open(f).read() == "a.txt\n"
    with open(f, "a") as fh:
        fh.write("# utan radslut")
    release.step_append_line(f, "b.txt")()
    assert open(f).read() == "a.txt\n# utan radslut\nb.txt\n"


def test_python_step_error_stops_plan(tmp_path):
    def broken():
        raise OSError("disk full")
    p = release.Plan("Test")
    p.commands = [("Broken step", broken), ("Never run", ["git", "--version"])]
    a = registry.Addon(name="X", repo="", workdir=str(tmp_path), gitdir=None, branch="main", toc=[],
                       tag_prefix=None, version_in_toc=True)
    with pytest.raises(release.StepError) as e:
        release.execute(p, a)
    assert "✗ Broken step" in str(e.value) and "disk full" in str(e.value)
    assert "Never run" not in str(e.value)


def test_already_bumped(released_addon):
    """The version was bumped (with its text) but never tagged: released as it is, not bumped once more."""
    a = released_addon
    assert release.waiting_version(a) is None
    write(a.path("Rel.toc"), "## Interface: 110207\n## Version: 1.1.0\n\nRel.lua\n")
    write(a.path("CHANGELOG.md"), "## 1.1.0\n\n- Search by slot\n\n## 1.0.0\n\n- First\n")
    git(a.workdir, "commit", "-qam", "Commit for tag")
    assert release.waiting_version(a) == "1.1.0"
    p = release.release_plan(a, "current", [])
    assert p.ok and not p.files and not p.warnings
    assert "Search by slot" in release.describe(p, a)
    release.execute(p, a)
    assert git(a.workdir, "ls-remote", "--tags", "origin", "v1.1.0")
    assert release.waiting_version(a) is None


def test_already_bumped_without_text(released_addon):
    a = released_addon
    write(a.path("Rel.toc"), "## Interface: 110207\n## Version: 1.1.0\n\nRel.lua\n")
    p = release.release_plan(a, "current", [("added", "Thing")])
    assert p.ok and p.files["CHANGELOG.md"][1].startswith("## 1.1.0\n\n- Thing\n")
    assert p.commit_files == ["Rel.toc"]


def test_draft_sees_uncommitted(released_addon):
    from gcpanel import gitinfo
    a = released_addon
    with open(a.path("Rel.lua"), "a") as f:
        f.write("-- not committed\n")
    write(a.path("CHANGELOG.md"), "## 1.0.0\n\n- Old text\n")
    d = gitinfo.diff_since(a, "v1.0.0", ["CHANGELOG.md"])
    assert "-- v2" in d and "-- not committed" in d and "Old text" not in d


def test_ai_in_create_mode(monkeypatch):
    """Without AI is a choice in Code yourself only: Create with AI still gets the changelog draft."""
    from types import SimpleNamespace
    from gcpanel import ai, backend
    monkeypatch.setattr(ai, "load", lambda: {"provider": "claude", "connected": False})
    monkeypatch.setattr(ai.shutil, "which", lambda x: "/usr/bin/" + x)
    get = backend.Backend.aiConnected.fget
    assert get(SimpleNamespace(workMode="ai")) is True
    assert get(SimpleNamespace(workMode="code")) is False
