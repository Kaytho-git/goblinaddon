"""Add an addon you already have (adopt.py): the folder in AddOns becomes an entry in the registry, with git in
the work folder if it is missing. The files in the addon are never changed. Without GitHub (test mode)."""
import json
import os
import shutil

from conftest import git, write
from gcpanel import adopt, registry, release


def _folder(name, files):
    reg = registry.load()
    path = os.path.join(reg.addons_dir, name)
    for rel, text in files.items():
        write(os.path.join(path, rel), text)
    return reg, path


def _cleanup(name):
    reg = registry.load()
    shutil.rmtree(os.path.join(reg.addons_dir, name), ignore_errors=True)


def test_adopt_without_git(workspace):
    files = {"Mine.toc": "## Interface: 110207\n## Title: Mine\n## Author: Me\n## Version: 1.4.0\n\nMine.lua\n",
             "Mine.lua": 'local ADDON_VERSION = "1.4.0"\n',
             "CHANGELOG.md": "# Mine\n\n## 1.4.0\n- x\n"}
    reg, path = _folder("Mine", files)
    assert any(c["folder"] == "Mine" for c in adopt.candidates(reg))
    before = {r: open(os.path.join(path, r)).read() for r in files}
    p, a = adopt.plan(reg, "Mine")
    assert p.ok, p.blockers
    assert not os.path.exists(os.path.join(path, ".git"))                   # the plan changes nothing
    release.execute(p, a)
    assert {r: open(os.path.join(path, r)).read() for r in files} == before   # the files untouched
    assert git(path, "log", "-1", "--format=%s") == "Initial commit"
    assert git(path, "status", "--porcelain") == ""
    entry = next(x for x in json.load(open(registry.REGISTRY))["addons"] if x["name"] == "Mine")
    assert entry["workdir"] == "{AddOns}/Mine" and entry["gitdir"] == "{workspace}/Mine.git"
    assert entry["toc"] == ["Mine.toc"] and entry["repo"] == ""
    assert entry["version_files"][0]["file"] == "Mine.lua"
    assert entry["changelogs"] == [{"file": "CHANGELOG.md", "style": "md-plain"}]
    reg = registry.load()
    assert reg.get("Mine") and not any(c["folder"] == "Mine" for c in adopt.candidates(reg))
    assert not adopt.plan(reg, "Mine")[0].ok                                # already included


def test_adopt_keeps_existing_git(workspace):
    reg, path = _folder("HasGit", {"HasGit.toc": "## Version: 0.1.0\n", "HasGit.lua": "-- x\n"})
    git(path, "init", "-q", "-b", "dev")
    git(path, "add", "-A")
    git(path, "commit", "-q", "-m", "mine")
    write(os.path.join(path, "HasGit.lua"), "-- changed, not committed\n")
    p, a = adopt.plan(reg, "HasGit")
    assert p.ok, p.blockers
    release.execute(p, a)
    assert git(path, "log", "--format=%s") == "mine"                         # nothing committed
    assert git(path, "status", "--porcelain") == "M HasGit.lua"
    entry = next(x for x in json.load(open(registry.REGISTRY))["addons"] if x["name"] == "HasGit")
    assert entry["gitdir"] is None and entry["branch"] == "dev"


def test_stops(workspace):
    reg, path = _folder("NoToc", {"Other.toc": "## Version: 1\n"})
    assert not adopt.plan(reg, "NoToc")[0].ok                               # the toc is not named like the folder
    assert not adopt.plan(reg, "../etc")[0].ok and not adopt.plan(reg, "Missing")[0].ok
    reg, path = _folder("Leaky", {"Leaky.toc": "## Version: 1.0.0\n",
                                  "Leaky.lua": 'local api_key = "abcdefghijklmnopqrstuvwxyz123456"\n'})
    p, _ = adopt.plan(reg, "Leaky")
    assert not p.ok and any("key" in b for b in p.blockers)                  # the key check before the first commit
    for n in ("NoToc", "Leaky"):
        _cleanup(n)


def test_modules_are_not_rows(workspace):
    reg, _ = _folder("Big", {"Big.toc": "## Author: Someone\n"})
    _folder("Big_Core", {"Big_Core.toc": "## Dependencies: Big\n"})
    _folder("Big_Mine", {"Big_Mine.toc": "## Dependencies: Big\n## Author: Me\n"})   # own add-on: shows
    names = [c["folder"] for c in adopt.candidates(registry.load())]
    assert "Big" in names and "Big_Core" not in names and "Big_Mine" in names
    for n in ("Big", "Big_Core", "Big_Mine"):
        _cleanup(n)
