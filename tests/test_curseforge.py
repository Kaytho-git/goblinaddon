"""The CurseForge guide: never receives the token, only checks (fake gh) that the secret CF_API_KEY exists, writes
workflow + .pkgmeta, commits only those, pushes and makes the addon releasable in the registry."""
import dataclasses
import json
import os
import stat
import sys

import pytest

from conftest import git
from gcpanel import curseforge, gitinfo, newaddon, registry, release


def _addon(name, tmp_path):
    p, a = newaddon.plan(registry.load(), name, title=name, notes="", slug=name.lower(), interface="110207")
    release.execute(p, a)
    a = dataclasses.replace(registry.load().get(name), repo=f"me/{name.lower()}")
    remote = str(tmp_path / f"{name}.git")
    git(str(tmp_path), "init", "-q", "--bare", remote)
    git(a.workdir, "remote", "add", "origin", remote)
    git(a.workdir, "push", "-q", "origin", "main")
    return a, remote


def _fake_gh(tmp_path, monkeypatch, script):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    gh = bin_dir / "gh"
    gh.write_text("#!/bin/sh\n" + f'echo "$@" >> "{tmp_path}/gh-args"\n' + script)
    gh.chmod(gh.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setitem(gitinfo.ENV, "PATH", f"{bin_dir}{os.pathsep}{gitinfo.ENV.get('PATH', '')}")


LISTED = "printf 'OTHER\\t2026-12-01\\nCF_API_KEY\\t2026-12-19\\n'\n"


@pytest.mark.skipif(sys.platform == "win32", reason="the fake gh is an sh script")
def test_setup(workspace, tmp_path, monkeypatch):
    _fake_gh(tmp_path, monkeypatch, LISTED)
    a, remote = _addon("Forge", tmp_path)
    with open(os.path.join(a.workdir, "Forge.lua"), "a") as f:
        f.write("-- my own change, not part of the setup\n")
    p = curseforge.plan(a, "1234567")
    assert p.ok, p.blockers
    assert "1234567" in release.describe(p, a)
    assert not os.path.exists(a.path(curseforge.WORKFLOW))                 # the plan changes nothing
    release.execute(p, a)
    wf = open(a.path(curseforge.WORKFLOW)).read()
    assert "-p 1234567" in wf and "Forge.toc" in wf and "secrets.CF_API_KEY" in wf
    assert "AGENTS.md" in open(a.path(".pkgmeta")).read()
    assert git(remote, "log", "-1", "--format=%s") == "Release to CurseForge on tags"
    assert "Forge.lua" not in git(a.workdir, "show", "--name-only", "--format=", "HEAD")   # only the two files
    assert git(a.workdir, "status", "--porcelain") == "M Forge.lua"
    calls = open(tmp_path / "gh-args").read().split("\n")
    assert all(c.split()[:2] == ["secret", "list"] for c in calls if c)    # only reading, never secret set
    entry = next(x for x in json.load(open(registry.REGISTRY))["addons"] if x["name"] == "Forge")
    assert entry["release"] is True and entry["tag_prefix"] == "" and entry["version_in_toc"] is True
    assert registry.load().get("Forge").release


@pytest.mark.skipif(sys.platform == "win32", reason="the fake gh is an sh script")
def test_stops_without_secret(workspace, tmp_path, monkeypatch):
    """The secret is missing on GitHub: STOP, nothing changes."""
    _fake_gh(tmp_path, monkeypatch, "printf 'OTHER\\t2026-12-01\\n'\n")
    a, _ = _addon("NoSecret", tmp_path)
    p = curseforge.plan(a, "1234567")
    assert not p.ok and any("CF_API_KEY" in b for b in p.blockers)
    assert not os.path.exists(a.path(curseforge.WORKFLOW))


@pytest.mark.skipif(sys.platform == "win32", reason="the fake gh is an sh script")
def test_unchecked_secret_is_a_note(workspace, tmp_path, monkeypatch):
    """gh secret list does not work (e.g. without the right permission): no STOP, but a warning in the plan."""
    _fake_gh(tmp_path, monkeypatch, "echo 'HTTP 403' >&2\nexit 1\n")
    a, _ = _addon("Unchecked", tmp_path)
    p = curseforge.plan(a, "1234567")
    assert p.ok, p.blockers
    assert any("Could not check" in n for n in p.notes)


def test_stops(workspace, tmp_path):
    a, _ = _addon("Stops", tmp_path)
    assert not curseforge.plan(a, "abc").ok                                # id is a number
    assert not curseforge.plan(dataclasses.replace(a, repo=""), "123").ok  # no GitHub
    assert not curseforge.plan(dataclasses.replace(a, release=True), "123").ok
    os.makedirs(os.path.dirname(a.path(curseforge.WORKFLOW)))
    open(a.path(curseforge.WORKFLOW), "w").close()
    p = curseforge.plan(a, "123")
    assert not p.ok and any("already exists" in b for b in p.blockers)     # never overwrites


def test_secret_url():
    assert curseforge.secret_url("me/x") == "https://github.com/me/x/settings/secrets/actions/new"
