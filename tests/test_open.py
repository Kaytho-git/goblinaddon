"""editor.open_path / reveal / show_in_folder on Linux, Windows and Mac. No program is really started:
sys.platform is swapped out and the commands are collected in a list (fake_system)."""
import os
import subprocess

import pytest

from conftest import write
from gcpanel import editor, registry


@pytest.fixture
def fake_system(monkeypatch):
    """fake_system(platform, which=…, gdbus_ok=…) → the list of what would have been started."""
    started = []

    def setup(platform, which=("xdg-open", "gdbus"), gdbus_ok=True):
        monkeypatch.setattr(editor.sys, "platform", platform)
        monkeypatch.setattr(editor.shutil, "which", lambda name: f"/usr/bin/{name}" if name in which else None)
        monkeypatch.setattr(editor, "_detach", lambda args: started.append(list(args)))
        monkeypatch.setattr(editor.os, "startfile", lambda p: started.append(["startfile", p]), raising=False)

        def run(args, **kw):
            started.append(list(args))
            return subprocess.CompletedProcess(args, 0 if gdbus_ok else 1, b"", b"")
        monkeypatch.setattr(editor.subprocess, "run", run)
        return started
    return setup


@pytest.fixture
def files(tmp_path):
    write(str(tmp_path / "Core.lua"), "")
    os.makedirs(tmp_path / "Libs")
    return tmp_path


# ── open_path ──
def test_open_linux(fake_system, files):
    started = fake_system("linux")
    assert editor.open_path(str(files / "Core.lua")) == ""
    assert started == [["xdg-open", str(files / "Core.lua")]]


def test_open_linux_without_xdg_open(fake_system, files):
    started = fake_system("linux", which=())
    assert editor.open_path(str(files)) == "none"
    assert started == []


def test_open_windows(fake_system, files):
    started = fake_system("win32", which=())
    assert editor.open_path(str(files / "Core.lua")) == ""
    assert started == [["startfile", os.path.normpath(str(files / "Core.lua"))]]


def test_open_mac(fake_system, files):
    started = fake_system("darwin", which=())
    assert editor.open_path(str(files)) == ""
    assert started == [["open", str(files)]]


def test_open_error_is_text(fake_system, monkeypatch, files):
    fake_system("win32")

    def fail(p):
        raise OSError("No application is associated")
    monkeypatch.setattr(editor.os, "startfile", fail, raising=False)
    assert editor.open_path(str(files)) == "No application is associated"


# ── reveal ──
def test_reveal_linux_file_manager(fake_system, files):
    started = fake_system("linux")
    assert editor.reveal(str(files / "Core.lua")) == ""
    assert started[0][:2] == ["gdbus", "call"]
    assert "org.freedesktop.FileManager1.ShowItems" in started[0]
    assert len(started) == 1


def test_reveal_linux_falls_back_to_folder(fake_system, files):
    started = fake_system("linux", gdbus_ok=False)
    assert editor.reveal(str(files / "Core.lua")) == ""
    assert started[-1] == ["xdg-open", str(files)]   # the folder, not the file


def test_reveal_linux_nothing(fake_system, files):
    fake_system("linux", which=())
    assert editor.reveal(str(files / "Core.lua")) == "none"


def test_reveal_windows_file(fake_system, files):
    started = fake_system("win32", which=())
    editor.reveal(str(files / "Core.lua"))
    assert started == [["explorer", "/select," + os.path.normpath(str(files / "Core.lua"))]]


def test_reveal_windows_folder(fake_system, files):
    started = fake_system("win32", which=())
    editor.reveal(str(files / "Libs"))
    assert started == [["startfile", os.path.normpath(str(files / "Libs"))]]


@pytest.mark.parametrize("name,expected", [("Core.lua", ["open", "-R"]), ("Libs", ["open"])])
def test_reveal_mac(fake_system, files, name, expected):
    started = fake_system("darwin", which=())
    editor.reveal(str(files / name))
    assert started == [expected + [str(files / name)]]


# ── show_in_folder (the right-click in the Files tab) ──
def _addon(path):
    return registry.Addon(name="Op", repo="", workdir=str(path), gitdir=None, branch="main", toc=[],
                          tag_prefix=None, version_in_toc=True)


def test_show_in_folder_missing_file_shows_nearest_folder(fake_system, files):
    started = fake_system("darwin", which=())
    assert editor.show_in_folder(_addon(files), "Libs/Gone/Missing.lua") == ""
    assert started == [["open", os.path.realpath(files / "Libs")]]


def test_show_in_folder_outside(fake_system, files):
    fake_system("linux")
    assert editor.show_in_folder(_addon(files), "../../etc/passwd") == "outside"


# ── the editor list: "the system's choice" ──
@pytest.mark.parametrize("platform,which,listed", [("linux", ("xdg-open",), True), ("linux", (), False),
                                                   ("win32", (), True), ("darwin", (), True)])
def test_system_choice_in_editor_list(fake_system, platform, which, listed):
    fake_system(platform, which=which)
    assert any(e["id"] == "system" for e in editor.editors()) == listed


def test_old_saved_choice_still_works(fake_system, monkeypatch, files):
    started = fake_system("win32", which=())
    monkeypatch.setattr(editor.setup, "load", lambda: {"editor": "xdg-open"})
    assert editor.chosen()["id"] == "system"
    assert editor.open_file(_addon(files), "Core.lua", 3) == ""
    assert started == [["startfile", os.path.normpath(os.path.realpath(files / "Core.lua"))]]
