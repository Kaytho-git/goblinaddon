"""editor.py: VS Code/VSCodium is found on Linux, Windows and Mac (also behind code.cmd and inside the .app), and custom
editors (open the file, but not at the right line). Nothing is started: _detach collects the commands."""
import os
import stat

import pytest

from conftest import write
from gcpanel import editor, registry


@pytest.fixture
def env(monkeypatch, tmp_path):
    """Fake system: env.platform(...), env.path(name → file) for which(); the settings in memory."""
    settings, started, in_path = {}, [], {}
    monkeypatch.setattr(editor.setup, "load", lambda: dict(settings))
    monkeypatch.setattr(editor.setup, "save", lambda **kw: settings.update(kw) or dict(settings))
    monkeypatch.setattr(editor, "_detach", lambda args: started.append(list(args)))
    monkeypatch.setattr(editor.shutil, "which", lambda name: in_path.get(name))
    monkeypatch.setattr(editor, "can_open", lambda: True)
    for k in ("LOCALAPPDATA", "ProgramFiles", "ProgramFiles(x86)"):
        monkeypatch.delenv(k, raising=False)

    class Env:
        root = tmp_path

        @staticmethod
        def platform(name):
            monkeypatch.setattr(editor.sys, "platform", name)

        @staticmethod
        def file(rel, executable=False):
            p = tmp_path / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("")
            if executable:
                p.chmod(p.stat().st_mode | stat.S_IEXEC)
            return str(p)
    Env.settings, Env.started, Env.in_path = settings, started, in_path
    return Env


@pytest.fixture
def addon(tmp_path):
    w = tmp_path / "Addon"
    write(str(w / "Core.lua"), "")
    return registry.Addon(name="Addon", repo="", workdir=str(w), gitdir=None, branch="main", toc=[],
                          tag_prefix=None, version_in_toc=True)


def ids(env_):
    return [e["id"] for e in editor.editors()]


# ── VS Code on each system ──
def test_linux_code_in_path(env, addon):
    env.platform("linux")
    env.in_path["code"] = "/usr/bin/code"
    assert editor.editors()[0] == {"id": "code", "name": "VS Code", "line": True, "custom": False}
    assert editor.open_file(addon, "Core.lua", 12) == ""
    assert env.started[-1] == ["/usr/bin/code", addon.workdir, "-g", os.path.realpath(addon.path("Core.lua")) + ":12"]


def test_windows_code_cmd_runs_code_exe(env, addon):
    """code.cmd (in PATH) cannot be started – Code.exe two folders up is used, with line jump."""
    env.platform("win32")
    env.in_path["code"] = env.file("Microsoft VS Code/bin/code.cmd")
    exe = env.file("Microsoft VS Code/Code.exe")
    assert "code" in ids(env)
    editor.open_file(addon, "Core.lua", 7)
    assert env.started[-1][0] == exe and env.started[-1][-1].endswith("Core.lua:7")


def test_windows_code_not_in_path(env, monkeypatch):
    env.platform("win32")
    exe = env.file("AppData/Local/Programs/Microsoft VS Code/Code.exe")
    monkeypatch.setenv("LOCALAPPDATA", str(env.root / "AppData" / "Local"))
    assert editor.find_known("code") == exe
    vscodium = env.file("Program Files/VSCodium/VSCodium.exe")
    monkeypatch.setenv("ProgramFiles", str(env.root / "Program Files"))
    assert editor.find_known("codium") == vscodium


def test_windows_code_cmd_without_exe_is_not_listed(env):
    env.platform("win32")
    env.in_path["code"] = env.file("broken/bin/code.cmd")
    assert "code" not in ids(env)


def test_mac_code_inside_app(env, monkeypatch, addon):
    """On Mac code is in PATH only if it has been turned on in VS Code – otherwise inside the .app."""
    env.platform("darwin")
    home = env.root / "home"
    monkeypatch.setattr(editor.os.path, "expanduser", lambda p: p.replace("~", str(home)))
    exe = env.file("home/Applications/Visual Studio Code.app/Contents/Resources/app/bin/code")
    assert editor.find_known("code") == exe
    editor.open_file(addon, "Core.lua", 3)
    assert env.started[-1][:2] == [exe, addon.workdir]


# ── custom editors ──
def test_add_custom_linux(env, addon):
    env.platform("linux")
    prog = env.file("bin/mitt-editor", executable=True)
    r = editor.add_custom(prog)
    assert r["ok"] and r["name"] == "mitt-editor"
    e = editor.chosen()
    assert e == {"id": "custom:" + prog, "name": "mitt-editor", "line": False, "custom": True}
    assert editor.open_file(addon, "Core.lua", 40) == ""
    assert env.started[-1] == [prog, os.path.realpath(addon.path("Core.lua"))]   # no line
    editor.add_custom(prog)   # again: no duplicate
    assert len(env.settings["custom_editors"]) == 1


def test_add_custom_windows_exe(env):
    env.platform("win32")
    prog = env.file("Notepad++/notepad++.exe")
    assert editor.add_custom(prog)["name"] == "notepad++"


def test_add_custom_mac_app(env, addon):
    env.platform("darwin")
    app = env.root / "Applications" / "Sublime Text.app"
    app.mkdir(parents=True)
    r = editor.add_custom(str(app))
    assert r["ok"] and r["name"] == "Sublime Text"
    editor.open_file(addon, "Core.lua", 5)
    assert env.started[-1] == ["open", "-a", str(app), os.path.realpath(addon.path("Core.lua"))]


@pytest.mark.parametrize("platform,rel,executable", [
    ("win32", "tools/edit.cmd", False),       # script – cannot be started safely
    ("linux", "notes.txt", False),            # not executable
    ("linux", "finns-inte", None),
])
def test_add_custom_refused(env, platform, rel, executable):
    env.platform(platform)
    path = env.file(rel, executable) if executable is not None else str(env.root / rel)
    r = editor.add_custom(path)
    assert not r["ok"] and r["error"]
    assert "custom_editors" not in env.settings


def test_remove_custom(env):
    env.platform("linux")
    env.in_path["code"] = "/usr/bin/code"
    prog = env.file("bin/ed", executable=True)
    editor.add_custom(prog)
    editor.remove_custom("custom:" + prog)
    assert ids(env) == ["code", "system"]
    assert editor.chosen()["id"] == "code"


def test_custom_that_disappeared_is_not_listed(env):
    env.platform("linux")
    prog = env.file("bin/ed", executable=True)
    editor.add_custom(prog)
    os.remove(prog)
    assert ids(env) == ["system"]


def test_line_only_for_known(env):
    env.platform("linux")
    env.in_path["kate"] = "/usr/bin/kate"
    editor.add_custom(env.file("bin/ed", executable=True))
    assert {e["id"].split(":")[0]: e["line"] for e in editor.editors()} == {"kate": True, "custom": False,
                                                                           "system": False}
