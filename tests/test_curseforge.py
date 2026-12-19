"""CurseForge-guiden: planen visar inte token, skriver workflow + .pkgmeta, committar bara dem, pushar, lägger
token via stdin (ett låtsas-gh) och gör addonen släppbar i registret."""
import dataclasses
import json
import os
import stat
import sys

import pytest

from conftest import git
from gcpanel import curseforge, gitinfo, newaddon, registry, release

TOKEN = "cf-secret-token-0123456789abcdef"


def _addon(name, tmp_path):
    p, a = newaddon.plan(registry.load(), name, title=name, notes="", slug=name.lower(), interface="110207")
    release.execute(p, a)
    a = dataclasses.replace(registry.load().get(name), repo=f"me/{name.lower()}")
    remote = str(tmp_path / f"{name}.git")
    git(str(tmp_path), "init", "-q", "--bare", remote)
    git(a.workdir, "remote", "add", "origin", remote)
    git(a.workdir, "push", "-q", "origin", "main")
    return a, remote


def _fake_gh(tmp_path, monkeypatch):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    gh = bin_dir / "gh"
    gh.write_text(f'''#!/bin/sh
if [ "$2" = "list" ]; then [ -f "{tmp_path}/gh-stdin" ] && printf 'CF_API_KEY\\t2026-12-19\\n'; exit 0; fi
echo "$@" > "{tmp_path}/gh-args"
cat > "{tmp_path}/gh-stdin"
''')
    gh.chmod(gh.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setitem(gitinfo.ENV, "PATH", f"{bin_dir}{os.pathsep}{gitinfo.ENV.get('PATH', '')}")


@pytest.mark.skipif(sys.platform == "win32", reason="låtsas-gh är ett sh-skript")
def test_setup(workspace, tmp_path, monkeypatch):
    _fake_gh(tmp_path, monkeypatch)
    a, remote = _addon("Forge", tmp_path)
    with open(os.path.join(a.workdir, "Forge.lua"), "a") as f:
        f.write("-- my own change, not part of the setup\n")
    p = curseforge.plan(a, "1234567", TOKEN)
    assert p.ok, p.blockers
    text = release.describe(p, a)
    assert TOKEN not in text and "1234567" in text
    assert not os.path.exists(a.path(curseforge.WORKFLOW))                 # planen ändrar inget
    release.execute(p, a)
    wf = open(a.path(curseforge.WORKFLOW)).read()
    assert "-p 1234567" in wf and "Forge.toc" in wf and TOKEN not in wf
    assert "AGENTS.md" in open(a.path(".pkgmeta")).read()
    assert git(remote, "log", "-1", "--format=%s") == "Release to CurseForge on tags"
    assert "Forge.lua" not in git(a.workdir, "show", "--name-only", "--format=", "HEAD")   # bara de två filerna
    assert git(a.workdir, "status", "--porcelain") == "M Forge.lua"
    assert open(tmp_path / "gh-args").read().split() == ["secret", "set", "CF_API_KEY", "--repo", "me/forge"]
    assert open(tmp_path / "gh-stdin").read() == TOKEN
    entry = next(x for x in json.load(open(registry.REGISTRY))["addons"] if x["name"] == "Forge")
    assert entry["release"] is True and entry["tag_prefix"] == "" and entry["version_in_toc"] is True
    assert registry.load().get("Forge").release


def test_stops(workspace, tmp_path):
    a, _ = _addon("Stops", tmp_path)
    assert not curseforge.plan(a, "abc", TOKEN).ok                         # id är ett nummer
    assert not curseforge.plan(a, "123", "short").ok                       # ingen riktig token
    assert not curseforge.plan(dataclasses.replace(a, repo=""), "123", TOKEN).ok   # inget GitHub
    assert not curseforge.plan(dataclasses.replace(a, release=True), "123", TOKEN).ok
    os.makedirs(os.path.dirname(a.path(curseforge.WORKFLOW)))
    open(a.path(curseforge.WORKFLOW), "w").close()
    p = curseforge.plan(a, "123", TOKEN)
    assert not p.ok and any("already exists" in b for b in p.blockers)     # skriver aldrig över


@pytest.mark.skipif(sys.platform == "win32", reason="låtsas-gh är ett sh-skript")
def test_secret_error_hides_token(workspace, tmp_path, monkeypatch):
    bin_dir = tmp_path / "bin2"
    bin_dir.mkdir()
    gh = bin_dir / "gh"
    gh.write_text('#!/bin/sh\nread t\necho "bad token $t" >&2\nexit 1\n')
    gh.chmod(gh.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setitem(gitinfo.ENV, "PATH", f"{bin_dir}{os.pathsep}{gitinfo.ENV.get('PATH', '')}")
    try:
        curseforge.step_secret("me/x", TOKEN)()
        raise AssertionError("borde ha misslyckats")
    except OSError as e:
        assert TOKEN not in str(e) and "***" in str(e)


@pytest.mark.skipif(sys.platform == "win32", reason="låtsas-gh är ett sh-skript")
def test_secret_fails_first_nothing_changed(workspace, tmp_path, monkeypatch):
    """Token sparas först: går det inte ändras inget annat, och guiden kan köras igen."""
    bin_dir = tmp_path / "bin3"
    bin_dir.mkdir()
    gh = bin_dir / "gh"
    gh.write_text('#!/bin/sh\ncat > /dev/null\necho "HTTP 403: Resource not accessible" >&2\nexit 1\n')
    gh.chmod(gh.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setitem(gitinfo.ENV, "PATH", f"{bin_dir}{os.pathsep}{gitinfo.ENV.get('PATH', '')}")
    a, remote = _addon("Fails", tmp_path)
    before = open(registry.REGISTRY).read()
    p = curseforge.plan(a, "1234567", TOKEN)
    try:
        release.execute(p, a)
        raise AssertionError("borde ha misslyckats")
    except release.StepError as e:
        assert TOKEN not in str(e)
    assert not os.path.exists(a.path(curseforge.WORKFLOW)) and open(registry.REGISTRY).read() == before
    assert curseforge.plan(a, "1234567", TOKEN).ok                          # kan köras igen
