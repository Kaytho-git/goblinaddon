"""The prebuilt program (goblinaddon.spec): the settings in the system's usual place, and the environment for
git/claude/gh as when starting from the terminal (proc.fix_frozen_env)."""
import importlib
import ntpath
import os
import subprocess

from gcpanel import proc, setup


def test_user_data_dir_per_system(monkeypatch):
    monkeypatch.setenv("HOME", "/h")
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    monkeypatch.setattr(setup.sys, "platform", "linux")
    assert setup.user_data_dir() == "/h/.local/share/goblinaddon"
    monkeypatch.setenv("XDG_DATA_HOME", "/x")
    assert setup.user_data_dir() == "/x/goblinaddon"
    monkeypatch.setattr(setup.sys, "platform", "darwin")
    assert setup.user_data_dir() == "/h/Library/Application Support/GoblinAddon"
    monkeypatch.setattr(setup.sys, "platform", "win32")
    monkeypatch.setattr(setup.os, "path", ntpath)
    monkeypatch.setenv("APPDATA", r"C:\Users\a\AppData\Roaming")
    assert setup.user_data_dir() == r"C:\Users\a\AppData\Roaming\GoblinAddon"


def test_frozen_state_not_next_to_program(monkeypatch, tmp_path):
    """Prebuilt: state in the user's folder, and ../addons.json next to the program is never used."""
    monkeypatch.delenv("GOBLINADDON_STATE", raising=False)
    monkeypatch.delenv("GOBLINADDON_TEST", raising=False)
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.setattr(setup.sys, "platform", "linux")
    monkeypatch.setattr(setup.sys, "frozen", True, raising=False)
    try:
        s = importlib.reload(setup)
        assert s.STATE_DIR == os.path.join(str(tmp_path), "goblinaddon")
        assert s.LEGACY_WORKSPACE is None
        assert s.load() is None   # no guide skipped
    finally:
        monkeypatch.undo()
        importlib.reload(setup)


def test_not_frozen_changes_nothing(monkeypatch):
    monkeypatch.setenv("LD_LIBRARY_PATH", "/bundle")
    monkeypatch.setenv("PATH", "/usr/bin")
    proc.fix_frozen_env()
    assert os.environ["LD_LIBRARY_PATH"] == "/bundle" and os.environ["PATH"] == "/usr/bin"


def test_linux_library_path_restored(monkeypatch):
    monkeypatch.setattr(proc.sys, "frozen", True, raising=False)
    monkeypatch.setattr(proc.sys, "platform", "linux")
    monkeypatch.setenv("LD_LIBRARY_PATH", "/app/_internal")
    monkeypatch.setenv("LD_LIBRARY_PATH_ORIG", "/mine")
    proc.fix_frozen_env()
    assert os.environ["LD_LIBRARY_PATH"] == "/mine" and "LD_LIBRARY_PATH_ORIG" not in os.environ
    monkeypatch.setenv("LD_LIBRARY_PATH", "/app/_internal")   # nothing of its own from the start → removed
    proc.fix_frozen_env()
    assert "LD_LIBRARY_PATH" not in os.environ


def test_mac_path_from_login_shell(monkeypatch):
    monkeypatch.setattr(proc.sys, "frozen", True, raising=False)
    monkeypatch.setattr(proc.sys, "platform", "darwin")
    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    monkeypatch.setenv("SHELL", "/bin/zsh")
    seen = {}

    def fake_run(argv, **kw):
        seen["argv"] = argv
        return subprocess.CompletedProcess(argv, 0, "Welcome!\n\n__PATH__/opt/homebrew/bin:/Users/a/.npm/bin:/usr/bin", "")
    monkeypatch.setattr(proc.subprocess, "run", fake_run)
    proc.fix_frozen_env()
    path = os.environ["PATH"].split(":")
    assert seen["argv"][:2] == ["/bin/zsh", "-ilc"]
    assert path[:3] == ["/opt/homebrew/bin", "/Users/a/.npm/bin", "/usr/bin"]   # the shell's order first
    assert path.count("/usr/bin") == 1 and "/bin" in path and "/usr/local/bin" in path


def test_mac_path_without_shell(monkeypatch):
    """The shell does not answer: the usual folders (Homebrew, npm) are added anyway."""
    monkeypatch.setattr(proc.sys, "frozen", True, raising=False)
    monkeypatch.setattr(proc.sys, "platform", "darwin")
    monkeypatch.setenv("PATH", "/usr/bin:/bin")

    def boom(*a, **kw):
        raise subprocess.TimeoutExpired("zsh", 5)
    monkeypatch.setattr(proc.subprocess, "run", boom)
    proc.fix_frozen_env()
    path = os.environ["PATH"].split(":")
    assert path[:2] == ["/usr/bin", "/bin"] and "/opt/homebrew/bin" in path
