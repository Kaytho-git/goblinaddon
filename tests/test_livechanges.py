"""The Changes panel beside the chat: everything not committed yet, file by file, and nothing is touched."""
import os

from conftest import git, write
from gcpanel import livechanges, newaddon, registry, release


def _addon(name):
    p, a = newaddon.plan(registry.load(), name, title=name, notes="", slug=name.lower(), interface="110207")
    release.execute(p, a)
    a = registry.load().get(name)
    write(a.path("Code.lua"), "-- a comment\nlocal a = 1\nlocal b = 2\n")
    write(a.path("Old.lua"), "-- old\n")
    git(a.workdir, "add", "-A")
    git(a.workdir, "commit", "-qm", "Code")
    return a


def test_changed_new_and_deleted(workspace):
    a = _addon("Changy")
    assert livechanges.files(a) == []
    write(a.path("Code.lua"), "local a = 1\nlocal b = 3\n")
    write(a.path("Mapp å/Ny fil.lua"), "-- <new>\nprint(1)\n")
    with open(a.path("icon.tga"), "wb") as f:
        f.write(b"\0\1\2")
    os.remove(a.path("Old.lua"))
    before = git(a.workdir, "status", "--porcelain")
    d = {f["path"]: f for f in livechanges.files(a)}
    assert set(d) == {"Code.lua", "Mapp å/Ny fil.lua", "icon.tga", "Old.lua"}
    c = d["Code.lua"]
    assert (c["state"], c["add"], c["del"]) == ("", 1, 2)
    assert "--- a comment" in c["html"]   # a removed Lua comment looks like a git header
    n = d["Mapp å/Ny fil.lua"]
    assert (n["state"], n["add"], n["del"]) == ("new", 2, 0) and "&lt;new&gt;" in n["html"]
    assert d["icon.tga"]["binary"] and d["icon.tga"]["html"] == ""
    assert (d["Old.lua"]["state"], d["Old.lua"]["del"]) == ("deleted", 1)
    assert git(a.workdir, "status", "--porcelain") == before
    git(a.workdir, "add", "-A")   # staged counts too
    assert {f["path"] for f in livechanges.files(a)} == set(d)


def test_long_file_is_cut_but_counted(workspace):
    a = _addon("Longy")
    write(a.path("Data.lua"), "x = 1\n" * (livechanges.MAX_FILE + 50))
    f = livechanges.files(a)[0]
    assert f["add"] == livechanges.MAX_FILE + 50
    assert "50 more lines" in f["html"]


def test_repo_without_commits(workspace, tmp_path):
    a = _addon("Emptyish")
    git(a.workdir, "update-ref", "-d", "HEAD")
    assert "Code.lua" in {f["path"] for f in livechanges.files(a)}
