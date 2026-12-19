"""The luacheck bundled with the program (gcpanel/luacheck_run.py: vendor/luacheck in Lua 5.4 via lupa). The same output
as the luacheck program – the callers (gitinfo, editor, apicheck) notice no difference."""
import os
import shutil
import subprocess
import sys

import pytest

from conftest import write
from gcpanel import apicheck, editor, gitinfo, proc, registry

pytest.importorskip("lupa")
RUN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "gcpanel", "luacheck_run.py")

LUACHECKRC = '''std = "lua51"
exclude_files = { "Libs/" }
globals = { "MinAddonDB" }
read_globals = { "CreateFrame", "print" }
files["Locales/"] = { ignore = { "211" } }
'''
CORE = '''local addonName = ...
local frame = CreateFrame("Frame")
local unused = "åäö"
frame:SetScript("OnEvent", function()
    MinAddonDB = MinAddonDB or {}
    print(addonName, GetTime())
end)
'''


@pytest.fixture
def addon(tmp_path, monkeypatch):
    monkeypatch.setattr(proc, "_HAS_LUPA", True)   # always the built-in one, even if the computer has its own luacheck
    w = str(tmp_path / "Min")
    write(os.path.join(w, ".luacheckrc"), LUACHECKRC)
    write(os.path.join(w, "Core.lua"), CORE)
    write(os.path.join(w, "Locales", "svSE.lua"), "local oanvand = 1\n")
    write(os.path.join(w, "Libs", "LibStub", "LibStub.lua"), "local z = 1\n")
    return registry.Addon(name="Min", repo="", workdir=w, gitdir=None, branch="main", toc=[], tag_prefix=None,
                          version_in_toc=True)


def run(args, cwd, stdin=None):
    r = subprocess.run([sys.executable, RUN, *args], cwd=cwd, input=stdin, capture_output=True, encoding="utf-8")
    return r.returncode, r.stdout.splitlines()


def test_version():
    code, out = run(["--version"], ".")
    assert code == 0 and out[0] == "Luacheck: 1.2.0" and out[1] == "Lua: PUC-Rio Lua 5.4"


def test_folder_with_luacheckrc(addon):
    code, out = run([".", "--formatter", "plain", "--codes", "-q"], addon.workdir)
    assert code == 1
    assert out == ["Core.lua:3:7: (W211) unused variable 'unused'",
                   "Core.lua:6:22: (W113) accessing undefined variable 'GetTime'"]   # Libs/ and Locales/211 removed


def test_stdin_ranges_count_characters(tmp_path):
    code, out = run(["-", "--filename", "a.lua", "--formatter", "plain", "--codes", "--ranges", "--no-config"],
                    str(tmp_path), 'print("åäö", y)\n')
    assert out == ["a.lua:1:14-14: (W113) accessing undefined variable 'y'"]   # columns in characters: åäö = 3


def test_syntax_only(tmp_path):
    write(str(tmp_path / "Bad.lua"), "local x = \n")
    write(str(tmp_path / "Ok.lua"), "y = 1\n")
    code, out = run([".", "--no-config", "--only", "0", "--formatter", "plain", "--codes"], str(tmp_path))
    assert code == 2 and out == ["Bad.lua:2:1: (E011) expected expression near <eof>"]


# ── the callers use the built-in one ──
def test_gitinfo_luacheck(addon):
    n, text = gitinfo.luacheck(addon)
    assert n == 2 and "GetTime" in text


def test_editor_lint(addon):
    marks = editor.lint(addon, "Core.lua", CORE.replace("local unused", "local unused2"))
    assert [(m["line"], m["code"]) for m in marks] == [(3, "W211"), (6, "W113")]
    assert marks[0]["source"] == "luacheck"


def test_apicheck_syntax_errors(tmp_path, monkeypatch):
    monkeypatch.setattr(proc, "_HAS_LUPA", True)
    write(str(tmp_path / "Bad.lua"), "if then\n")
    errs = apicheck._syntax_errors(str(tmp_path))
    assert len(errs) == 1 and errs[0][0] == "Bad.lua" and errs[0][1] == 1


# ── vilket kommando ──
def test_argv_bundled(monkeypatch):
    monkeypatch.setattr(proc, "_HAS_LUPA", True)
    assert proc.luacheck_argv() == [sys.executable, RUN]


def test_argv_frozen_program(monkeypatch):
    """Prebuilt (PyInstaller): the program itself with --luacheck (goblinaddon.py) – no separate Python."""
    monkeypatch.setattr(proc.sys, "frozen", True, raising=False)
    monkeypatch.setattr(proc.sys, "executable", "C:\\Program Files\\GoblinAddon\\GoblinAddon.exe")
    assert proc.luacheck_argv() == ["C:\\Program Files\\GoblinAddon\\GoblinAddon.exe", "--luacheck"]


def test_argv_without_lupa_uses_own_luacheck(monkeypatch):
    monkeypatch.setattr(proc, "_HAS_LUPA", False)
    monkeypatch.setattr(proc.shutil, "which", lambda name: "/usr/bin/luacheck" if name == "luacheck" else None)
    assert proc.luacheck_argv() == ["luacheck"]
    monkeypatch.setattr(proc.shutil, "which", lambda name: None)
    assert proc.luacheck_argv() == [sys.executable, RUN]


def test_goblinaddon_luacheck_entry():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    r = subprocess.run([sys.executable, os.path.join(root, "goblinaddon.py"), "--luacheck", "--version"],
                       capture_output=True, encoding="utf-8", timeout=30)
    assert r.returncode == 0 and r.stdout.startswith("Luacheck: 1.2.0")


@pytest.mark.skipif(not shutil.which("luacheck"), reason="no luacheck installed to compare with")
@pytest.mark.parametrize("args", [[".", "--formatter", "plain", "--codes", "-q"],
                                  [".", "--no-config", "--only", "0", "--formatter", "plain", "--codes"]])
def test_same_as_installed_luacheck(addon, args):
    own = run(args, addon.workdir)
    real = subprocess.run(["luacheck", *args], cwd=addon.workdir, capture_output=True, encoding="utf-8")
    assert own == (real.returncode, real.stdout.splitlines())


# ── The settings say so when lupa is missing (proc.lupa_hint) ──

def test_hint_empty_with_lupa(monkeypatch):
    monkeypatch.setattr(proc, "_HAS_LUPA", True)
    assert proc.lupa_hint() == {}


def test_hint_empty_when_frozen(monkeypatch):
    monkeypatch.setattr(proc, "_HAS_LUPA", False)
    monkeypatch.setattr(proc.sys, "frozen", True, raising=False)
    assert proc.lupa_hint() == {}


def test_hint_without_lupa(monkeypatch):
    monkeypatch.setattr(proc, "_HAS_LUPA", False)
    monkeypatch.setattr(proc.shutil, "which", lambda n: "/usr/bin/luacheck" if n == "luacheck" else None)
    h = proc.lupa_hint()
    assert h["fallback"] is True and h["command"].endswith("-m pip install lupa")
    monkeypatch.setattr(proc.shutil, "which", lambda n: None)
    assert proc.lupa_hint()["fallback"] is False


def test_pip_command_short_name_when_in_path(monkeypatch, tmp_path):
    exe = tmp_path / "python3"
    exe.write_text("")
    monkeypatch.setattr(proc.sys, "executable", str(exe))
    monkeypatch.setattr(proc.shutil, "which", lambda n: str(exe) if n == "python3" else None)
    assert proc.pip_command("lupa") == "python3 -m pip install lupa"
    # another Python in PATH → the full path, so the package ends up in the right Python
    monkeypatch.setattr(proc.shutil, "which", lambda n: "/usr/bin/python3")
    assert proc.pip_command("lupa") == f"{exe} -m pip install lupa"


def test_pip_command_windows(monkeypatch):
    import ntpath
    monkeypatch.setattr(proc.sys, "platform", "win32")
    monkeypatch.setattr(proc.os, "path", ntpath)   # Windows path rules (\\) even when the test runs on Linux
    exe = r"C:\Program Files\Python313\python.exe"
    monkeypatch.setattr(proc.sys, "executable", exe)
    monkeypatch.setattr(proc.shutil, "which", lambda n: None)
    assert proc.pip_command("lupa") == r'"C:\Program Files\Python313\python.exe" -m pip install lupa'
    monkeypatch.setattr(proc.shutil, "which", lambda n: exe)
    monkeypatch.setattr(ntpath, "realpath", lambda p: p)
    assert proc.pip_command("lupa") == "python -m pip install lupa"
