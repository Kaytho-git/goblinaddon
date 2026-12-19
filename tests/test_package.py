"""package.py: the missing libraries, the zip file (as the packager makes it) and the upload on GitHub."""
import os
import shutil
import stat
import sys
import zipfile

import pytest

from conftest import git, write
from gcpanel import gitinfo, package, registry, release


def _addon(name, files, toc=None, use_git=True):
    reg = registry.load()
    path = os.path.join(reg.addons_dir, name)
    shutil.rmtree(path, ignore_errors=True)
    for rel, text in files.items():
        write(os.path.join(path, rel), text)
    if use_git:
        git(path, "init", "-q", "-b", "main")
        git(path, "add", "-A")
        git(path, "commit", "-q", "-m", "first")
    return registry.Addon(name=name, repo="me/" + name.lower(), workdir=path, gitdir=None, branch="main",
                          toc=toc or [f"{name}.toc"], tag_prefix="", version_in_toc=True, release=True)


ACE_DB = 'local MAJOR, MINOR = "AceDB-3.0", 27\nlocal AceDB = LibStub:NewLibrary(MAJOR, MINOR)\n'
LIBSTUB = 'local LIBSTUB_MAJOR, LIBSTUB_MINOR = "LibStub", 2\n'


def test_libs(workspace):
    a = _addon("Libby", {
        "Libby.toc": "## Version: 1.0.0\n",
        "Core.lua": 'local db = LibStub("AceDB-3.0")\nlocal opt = LibStub("LibOptional-1.0", true)\n'
                    'local A = LibStub("AceAddon-3.0"):NewAddon("Libby", "AceEvent-3.0")\n-- LibStub("InAComment-1.0")\n',
        "Libs/LibStub/LibStub.lua": LIBSTUB,
        "Libs/AceDB-3.0/AceDB-3.0.lua": ACE_DB + '-- LibStub("AceConsole-3.0")\n'}, use_git=False)
    assert package.libs_missing(a) == ["AceAddon-3.0", "AceEvent-3.0"]      # optional ones, comments and Libs/ do not count
    write(a.path(".pkgmeta"), "externals:\n  Libs/AceAddon-3.0: https://x/AceAddon-3.0\n")
    write(a.path("Libby.toc"), "## Version: 1.0.0\n## OptionalDeps: Ace3\n")
    assert package.libs_missing(a) == []                                    # fetched by the packager / Ace3 as an addon
    os.remove(a.path("Libs/LibStub/LibStub.lua"))
    os.remove(a.path("Libby.toc"))
    os.remove(a.path(".pkgmeta"))
    write(a.path("Libby.toc"), "## Version: 1.0.0\n")
    assert package.libs_missing(a)[0] == "LibStub"
    shutil.rmtree(a.workdir)


def test_zip(workspace):
    a = _addon("Zippy", {
        "Zippy.toc": "## Version: 2.1.0\n## X-Build: @project-version@\n\nZippy.lua\n",
        "Zippy.lua": 'local v = "@project-version@"\n',
        "AGENTS.md": "rules", "docs/notes.md": "x", "README.md": "readme",
        ".pkgmeta": "package-as: ZippyPack\nignore:\n  - README.md\n"})
    write(a.path("local-only.lua"), "-- not in git\n")
    p = package.zip_plan(a)
    assert p.ok, p.blockers
    dst = p.zip_path
    assert dst.endswith("ZippyPack-2.1.0.zip") and not os.path.exists(dst)   # the plan changes nothing
    release.execute(p, a)
    with zipfile.ZipFile(dst) as z:
        names = sorted(z.namelist())
        assert names == ["ZippyPack/Zippy.lua", "ZippyPack/Zippy.toc"]
        assert b"2.1.0" in z.read("ZippyPack/Zippy.lua") and b"@project" not in z.read("ZippyPack/Zippy.toc")
    assert open(a.path("Zippy.lua")).read() == 'local v = "@project-version@"\n'   # the addon's files untouched
    shutil.rmtree(a.workdir)


def test_zip_pack(workspace):
    a = _addon("Pack", {"Pack/Pack.toc": "## Version: 1.0.0\n", "Pack/Pack.lua": "",
                        "Pack_Config/Pack_Config.toc": "", "tools/build.sh": ""},
               toc=["Pack/Pack.toc", "Pack_Config/Pack_Config.toc"])
    p = package.zip_plan(a)
    release.execute(p, a)
    with zipfile.ZipFile(p.zip_path) as z:
        assert sorted(z.namelist()) == ["Pack/Pack.lua", "Pack/Pack.toc", "Pack_Config/Pack_Config.toc"]
    shutil.rmtree(a.workdir)


@pytest.mark.skipif(sys.platform == "win32", reason="the fake gh is an sh script")
def test_build_status(workspace, tmp_path, monkeypatch):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    gh = bin_dir / "gh"
    gh.write_text('#!/bin/sh\nprintf \'[{"status":"completed","conclusion":"failure","headBranch":"1.2.0",'
                  '"url":"https://github.com/me/x/actions/runs/1","createdAt":"2026-12-19T10:00:00Z"}]\'\n')
    gh.chmod(gh.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setitem(gitinfo.ENV, "PATH", f"{bin_dir}{os.pathsep}{gitinfo.ENV.get('PATH', '')}")
    a = registry.Addon(name="X", repo="me/x", workdir=str(tmp_path), gitdir=None, branch="main", toc=[],
                       tag_prefix="", version_in_toc=True, release=True)
    b = package.build_status(a)
    assert b["state"] == "failed" and b["tag"] == "1.2.0" and b["url"].startswith("https://")
    import dataclasses
    assert package.build_status(dataclasses.replace(a, release=False)) is None
