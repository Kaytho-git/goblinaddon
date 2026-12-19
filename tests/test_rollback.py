"""Tillbaka till en version: filerna blir som då, inget committas, historiken finns kvar, osparat stoppar."""
import os

from conftest import git
from gcpanel import newaddon, registry, release, rollback


def _addon_with_history():
    p, a = newaddon.plan(registry.load(), "Rolly", title="Rolly", notes="", slug="rolly", interface="110207")
    release.execute(p, a)
    a = registry.load().get("Rolly")
    first = git(a.workdir, "rev-parse", "--short", "HEAD")
    with open(os.path.join(a.workdir, "Rolly.lua"), "a") as f:
        f.write("-- second\n")
    with open(os.path.join(a.workdir, "Later.lua"), "w") as f:
        f.write("-- came later\n")
    git(a.workdir, "add", "-A")
    git(a.workdir, "commit", "-m", "Second")
    return a, first


def test_back_to_version(workspace):
    a, first = _addon_with_history()
    head = git(a.workdir, "rev-parse", "HEAD")
    p = rollback.plan(a, first)
    assert p.ok, p.blockers
    text = release.describe(p, a)
    assert "Later.lua" in text and "Rolly.lua" in text
    assert os.path.isfile(os.path.join(a.workdir, "Later.lua"))      # planen ändrar inget
    release.execute(p, a)
    assert not os.path.exists(os.path.join(a.workdir, "Later.lua"))
    assert "-- second" not in open(os.path.join(a.workdir, "Rolly.lua")).read()
    assert git(a.workdir, "rev-parse", "HEAD") == head                # inget committat, historiken kvar
    assert git(a.workdir, "diff", "--cached", "--name-only") == ""     # bara i arbetskatalogen
    assert set(git(a.workdir, "status", "--porcelain").split()) >= {"M", "D", "Rolly.lua", "Later.lua"}


def test_stops(workspace):
    a = registry.load().get("Rolly")
    assert not rollback.plan(a, "nope!").ok
    assert not rollback.plan(a, "deadbeef").ok
    assert not rollback.plan(a, git(a.workdir, "rev-parse", "--short", "HEAD")).ok   # redan den senaste
    # osparade ändringar (från förra testet) → stopp, så att inget skrivs över
    first = git(a.workdir, "rev-list", "--max-parents=0", "HEAD")
    p = rollback.plan(a, first)
    assert not p.ok and any("not saved" in b for b in p.blockers)
