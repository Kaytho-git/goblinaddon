"""ai.py, setup.py and importer.py start the CLIs (claude, codex, gh) via proc – the same route as the chat, so that they
work on Windows (npm .cmd via node, UTF-8, no console window). Fake programs in PATH, no real accounts."""
import os
import stat
import subprocess
import sys

import pytest

from gcpanel import ai, importer, proc, setup

FAKE = r'''#!PYTHON
import json, sys
name, args = sys.argv[0].rsplit("/", 1)[-1], sys.argv[1:]
if name == "gh" and args[:2] == ["api", "user"]:
    print("Göblin-Åsa")
elif name == "gh" and args[:1] == ["--version"]:
    print("gh version 2.0")
elif name == "claude" and args == ["auth", "status"]:
    print(json.dumps({"loggedIn": True, "authMethod": "claude.ai – Åsa"}))
elif name == "codex" and args == ["login", "status"]:
    print("Logged in using ChatGPT")
else:
    sys.exit(1)
'''


@pytest.fixture
def fake_clis(tmp_path, monkeypatch):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name in ("gh", "claude", "codex"):
        exe = bin_dir / name
        exe.write_text(FAKE.replace("PYTHON", sys.executable), encoding="utf-8")
        exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("LANG", "C")
    # importer runs gh with gitinfo.ENV (the environment copied at start) – the same PATH there
    monkeypatch.setitem(importer.gitinfo.ENV, "PATH", os.environ["PATH"])


def test_ai_status(fake_clis):
    c = ai.status("claude")
    assert c["installed"] and c["ready"] and c["detail"] == "claude.ai – Åsa"
    x = ai.status("codex")
    assert x["ready"] and x["detail"] == "ChatGPT"


def test_setup_gh_status(fake_clis):
    g = setup.gh_status()
    assert g["ready"] and g["detail"] == "Göblin-Åsa"


def test_importer_gh(fake_clis):
    assert importer._gh("api", "user", "-q", ".login").strip() == "Göblin-Åsa"
    with pytest.raises(RuntimeError):
        importer._gh("repo", "nothing")


def test_missing_program_is_not_a_crash(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path))
    assert ai._run(["claude", "auth", "status"])[0] == -1
    assert setup._run(["gh", "--version"])[0] == -1


@pytest.mark.parametrize("call", [
    lambda: ai._run(["claude", "auth", "status"]),
    lambda: setup._run(["gh", "api", "user"]),
    lambda: importer._gh("api", "user"),
], ids=["ai", "setup", "importer"])
def test_windows_goes_through_proc(call, monkeypatch):
    """Fake Windows: the program is looked up by proc.resolve and run with UTF-8 without a console window."""
    monkeypatch.setattr(proc.sys, "platform", "win32")
    monkeypatch.setattr(proc, "resolve", lambda argv: ["C:\\node.exe", "C:\\cli.js", *argv[1:]])
    seen = {}

    def run(argv, **kw):
        seen.update(argv=argv, kw=kw)
        return subprocess.CompletedProcess(argv, 0, "ok", "")
    monkeypatch.setattr(subprocess, "run", run)
    call()
    assert seen["argv"][:2] == ["C:\\node.exe", "C:\\cli.js"]
    assert seen["kw"]["encoding"] == "utf-8"
    assert seen["kw"]["creationflags"] == proc.CREATE_NO_WINDOW
    assert "text" not in seen["kw"]
