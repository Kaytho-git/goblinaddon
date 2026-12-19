"""setup.py: testläget och guiden."""
import os

import pytest

from conftest import TEST_ROOT
from gcpanel import setup


def test_test_mode_uses_own_folders():
    assert setup.TEST_DIR == TEST_ROOT
    for k in setup.TEST_ENV:
        assert os.environ[k].startswith(TEST_ROOT)


def test_test_mode_removes_login_variables():
    for k in setup.TEST_UNSET:
        assert k not in os.environ


def test_terminal_command_linux_unsets_logins(monkeypatch):
    monkeypatch.setattr(setup.sys, "platform", "linux")
    monkeypatch.setattr(setup.shutil, "which", lambda name: "/usr/bin/" + name)   # som om terminalen finns
    cmd = " ".join(setup.terminal_command("gh auth login"))
    assert "GH_CONFIG_DIR" in cmd and "unset GH_TOKEN" in cmd


@pytest.fixture
def popen(monkeypatch):
    calls = []
    monkeypatch.setattr(setup.subprocess, "Popen", lambda argv, **kw: calls.append((argv, kw)))
    return calls


def test_open_terminal_windows(monkeypatch, popen):
    """Windows: eget konsolfönster, testlägets mappar som miljö – inga `set "…"` med citat som cmd.exe misstolkar."""
    monkeypatch.setattr(setup.sys, "platform", "win32")
    monkeypatch.setenv("GH_TOKEN", "x")   # som om den fanns i datorns miljö
    assert setup.open_terminal("gh auth login --insecure-storage") == ""
    argv, kw = popen[0]
    assert argv == ["cmd.exe", "/k", "gh auth login --insecure-storage"]
    assert '\\"' not in setup.subprocess.list2cmdline(argv)
    assert kw["creationflags"] == 0x10   # CREATE_NEW_CONSOLE
    assert kw["env"]["GH_CONFIG_DIR"] == os.path.join(TEST_ROOT, "login", "gh")
    assert "GH_TOKEN" not in kw["env"]


def test_open_terminal_linux(monkeypatch, popen):
    monkeypatch.setattr(setup.sys, "platform", "linux")
    monkeypatch.setattr(setup.shutil, "which", lambda name: "/usr/bin/xterm" if name == "xterm" else None)
    assert setup.open_terminal("claude auth login") == ""
    argv, kw = popen[0]
    assert argv[0] == "xterm" and "claude auth login" in argv[-1]
    assert kw["start_new_session"] is True


def test_open_terminal_none(monkeypatch, popen):
    monkeypatch.setattr(setup.sys, "platform", "linux")
    monkeypatch.setattr(setup.shutil, "which", lambda name: None)
    assert setup.open_terminal("gh auth login") == "none"
    assert popen == []


def test_is_wow(wow_root, tmp_path):
    assert setup.is_wow(wow_root)
    assert not setup.is_wow(str(tmp_path))
    assert setup.addons_dir(wow_root).endswith(os.path.join("_retail_", "Interface", "AddOns"))


def test_finish_needs_wow(tmp_path):
    with pytest.raises(ValueError):
        setup.finish(str(tmp_path), str(tmp_path / "ws"), github=False)


def test_finish_keeps_existing_registry(workspace, wow_root):
    reg = setup.registry_path()
    before = open(reg).read()
    setup.finish(wow_root, workspace, github=False)
    assert open(reg).read() == before
