"""The git calls: åäö in file names and commit messages (UTF-8, core.quotePath=false, status -z) and no console window
on Windows. Real git repos in a temporary folder."""
import os
import subprocess

import pytest

from conftest import git, write
from gcpanel import editor, gitinfo, newaddon, proc, registry, release


@pytest.fixture
def addon(tmp_path):
    w = str(tmp_path / "Åsa")
    write(os.path.join(w, "Åsa.toc"), "## Version: 1.0.0\n")
    write(os.path.join(w, "Gammal fil.lua"), "-- gammal\n")
    git(w, "init", "-q", "-b", "main")
    git(w, "add", "-A")
    git(w, "commit", "-q", "-m", "Första: ändrade åäö 🐸")
    return registry.Addon(name="Åsa", repo="", workdir=w, gitdir=None, branch="main", toc=["Åsa.toc"],
                          tag_prefix=None, version_in_toc=True)


def test_commit_text_with_aao(addon):
    assert gitinfo.commits_since(addon, None)[0][1] == "Första: ändrade åäö 🐸"


def test_dirty_names_as_they_are(addon):
    w = addon.workdir
    write(os.path.join(w, "Ändring.lua"), "")
    write(os.path.join(w, "mapp med mellanslag", "Hjälp.lua"), "")
    with open(os.path.join(w, "Åsa.toc"), "a") as f:
        f.write("## Title: Åsa\n")
    git(w, "mv", "Gammal fil.lua", "Ny fil.lua")
    tracked, untracked = gitinfo.dirty(addon)
    assert sorted(untracked) == ["mapp med mellanslag/Hjälp.lua", "Ändring.lua"]
    assert sorted(tracked) == ["Ny fil.lua", "Åsa.toc"]   # renamed: only the new name


def test_save_version_with_aao_files(addon):
    """Save version (git add on the names from dirty) works with åäö – broke when git wrote "\\303\\204…"."""
    write(os.path.join(addon.workdir, "Ändring.lua"), "-- ny\n")
    p = release.push_plan(addon, "Lägg till Ändring.lua")
    assert p.ok, p.blockers
    release.execute(p, addon)
    assert git(addon.workdir, "status", "--porcelain") == ""
    assert gitinfo.commits_since(addon, None)[0][1] == "Lägg till Ändring.lua"


def test_ignored_with_aao(addon):
    with open(os.path.join(addon.workdir, ".git", "info", "exclude"), "a") as f:
        f.write("Hemlig-ändring.txt\n")
    assert gitinfo.ignored(addon, ["Hemlig-ändring.txt", "Åsa.toc"]) == ["Hemlig-ändring.txt"]


def test_editor_original_with_aao(addon):
    path = os.path.join(addon.workdir, "Åsa.toc")
    with open(path, "a", encoding="utf-8") as f:
        f.write("-- ändrad\n")
    d = editor.read(addon, "Åsa.toc")
    assert d.get("original") == "## Version: 1.0.0\n"


# ── Windows: no console window, UTF-8 ──
@pytest.fixture
def windows_run(monkeypatch):
    monkeypatch.setattr(proc.sys, "platform", "win32")   # applies to all of Python – which() must pretend too
    monkeypatch.setattr(proc.shutil, "which", lambda name: "C:\\Program Files\\Git\\cmd\\" + name + ".exe")
    calls = []

    def run(argv, **kw):
        calls.append((argv, kw))
        out = "" if kw.get("encoding") else b""
        return subprocess.CompletedProcess(argv, 0, out, out)
    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setattr(proc, "resolve", lambda argv: list(argv))
    return calls


def test_windows_git_calls(addon, windows_run):   # the repo is created before subprocess.run is swapped out
    gitinfo.git(addon, "status")
    gitinfo.dirty(addon)
    newaddon._global_name()
    newaddon._global_identity()
    editor.read(addon, "Åsa.toc")
    release.execute(release.Plan("x", commands=[("git", ["git", "--version"])]), addon)
    gits = [(a, kw) for a, kw in windows_run if a[0] == "git"]
    assert len(gits) >= 6
    for argv, kw in gits:
        assert kw.get("creationflags") == proc.CREATE_NO_WINDOW, argv
        assert "text" not in kw, argv
        if kw.get("encoding"):
            assert kw["encoding"] == "utf-8"
