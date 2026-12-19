"""proc.py: starting the CLI programs on Linux and Windows. Windows is faked (sys.platform is swapped out)."""
import os
import subprocess

import pytest

from gcpanel import proc

# the way npm (cmd-shim) writes claude.cmd
NPM_SHIM = r'''@ECHO off
GOTO start
:find_dp0
SET dp0=%~dp0
EXIT /b
:start
SETLOCAL
CALL :find_dp0

IF EXIST "%dp0%\node.exe" (
  SET "_prog=%dp0%\node.exe"
) ELSE (
  SET "_prog=node"
  SET PATHEXT=%PATHEXT:;.JS;=;%
)

endLocal & goto #_undefined_# 2>NUL || title %COMSPEC% & "%_prog%"  "%dp0%\node_modules\@anthropic-ai\claude-code\cli.js" %*
'''


@pytest.fixture
def win(monkeypatch, tmp_path):
    """Fake Windows: which() finds what is in tmp_path/bin (names with extension)."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    monkeypatch.setattr(proc.sys, "platform", "win32")

    def which(name):
        for ext in ("", ".exe", ".cmd", ".bat"):
            p = bin_dir / (name + ext)
            if p.is_file():
                return str(p)
        return None
    monkeypatch.setattr(proc.shutil, "which", which)
    return bin_dir


def test_linux_unchanged(monkeypatch):
    monkeypatch.setattr(proc.sys, "platform", "linux")
    assert proc.resolve(["claude", "-p", "a & b"]) == ["claude", "-p", "a & b"]
    assert proc.kwargs() == {"encoding": "utf-8", "errors": "replace"}
    assert not proc.too_long(["claude", "x" * 100000])


def test_windows_exe(win):
    (win / "claude.exe").write_text("")
    assert proc.resolve(["claude", "-p", "hej"]) == [str(win / "claude.exe"), "-p", "hej"]
    assert proc.kwargs()["creationflags"] == proc.CREATE_NO_WINDOW


def test_windows_npm_shim_runs_node(win):
    (win / "claude.cmd").write_text(NPM_SHIM)
    script = win / "node_modules" / "@anthropic-ai" / "claude-code" / "cli.js"
    script.parent.mkdir(parents=True)
    script.write_text("")
    (win / "node.exe").write_text("")
    prompt = 'a & b | "c" %PATH%'
    assert proc.resolve(["claude", "-p", prompt]) == [str(win / "node.exe"), str(script), "-p", prompt]


def test_windows_npm_shim_node_in_path(win, tmp_path, monkeypatch):
    (win / "codex.cmd").write_text(NPM_SHIM.replace(r"@anthropic-ai\claude-code\cli.js", r"@openai\codex\bin\codex.js"))
    script = win / "node_modules" / "@openai" / "codex" / "bin" / "codex.js"
    script.parent.mkdir(parents=True)
    script.write_text("")
    node_dir = tmp_path / "nodejs"
    node_dir.mkdir()
    (node_dir / "node.exe").write_text("")
    which = proc.shutil.which
    monkeypatch.setattr(proc.shutil, "which", lambda n: str(node_dir / "node.exe") if n == "node" else which(n))
    assert proc.resolve(["codex", "exec"])[:2] == [str(node_dir / "node.exe"), str(script)]


def test_windows_other_cmd_refused(win):
    (win / "agy.cmd").write_text("@echo off\r\nagy-real.exe %*\r\n")
    with pytest.raises(proc.NotRunnable):
        proc.resolve(["agy", "-p", "hej"])


def test_windows_missing(win):
    with pytest.raises(FileNotFoundError):
        proc.resolve(["claude"])


def test_windows_too_long(win):
    assert not proc.too_long(["claude", "-p", "x" * 1000])
    assert proc.too_long(["claude", "-p", "x" * 40000])


def test_kill_windows_takes_the_tree(win, monkeypatch):
    calls = []
    monkeypatch.setattr(proc.subprocess, "run",
                        lambda args, **kw: calls.append(args) or subprocess.CompletedProcess(args, 0))

    class P:
        pid = 4242
        terminated = False

        def poll(self):
            return None

        def terminate(self):
            self.terminated = True
    p = P()
    proc.kill(p)
    assert calls == [["taskkill", "/T", "/F", "/PID", "4242"]]
    assert not p.terminated


def test_kill_real_process_linux(monkeypatch):
    monkeypatch.setattr(proc.sys, "platform", "linux")
    p = subprocess.Popen(["sleep", "30"])
    proc.kill(p)
    assert p.wait(timeout=5) != 0
    proc.kill(p)   # already finished: nothing happens
    proc.kill(None)
