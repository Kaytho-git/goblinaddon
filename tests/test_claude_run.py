"""claude_run.py: the run with a fake claude (a small Python script in PATH) – no real AI account is used."""
import json
import os
import stat
import sys
import threading

import pytest

from gcpanel import claude_run, proc

FAKE_CLAUDE = r'''#!PYTHON
import json, os, sys, time
args = sys.argv[1:]
via_stdin = not (len(args) > 1 and not args[1].startswith("--"))
prompt = sys.stdin.read() if via_stdin else args[1]
with open(os.environ["FAKE_LOG"], "w", encoding="utf-8") as f:
    json.dump({"argv": args, "via_stdin": via_stdin, "prompt": prompt}, f)
if "SLEEP" in prompt:
    time.sleep(30)
answer = "Svar: " + prompt[:20] + " åäö 🐸"
if "stream-json" in args:
    print(json.dumps({"type": "system", "session_id": "s-1"}), flush=True)
    print(json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": answer}]}}), flush=True)
    print(json.dumps({"type": "result", "result": answer, "is_error": False}), flush=True)
else:
    print(json.dumps({"result": answer, "is_error": False}))
'''


@pytest.fixture
def fake_claude(tmp_path, monkeypatch):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    exe = bin_dir / "claude"
    exe.write_text(FAKE_CLAUDE.replace("PYTHON", sys.executable), encoding="utf-8")
    exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
    log = tmp_path / "log.json"
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("FAKE_LOG", str(log))
    monkeypatch.setenv("LANG", "C")   # like Windows: not UTF-8 – proc.kwargs must still read UTF-8
    monkeypatch.setattr(claude_run.ai, "load", lambda: {"provider": "claude"})
    monkeypatch.setattr(claude_run.ai, "cli_args", lambda: [])
    return lambda: json.loads(log.read_text(encoding="utf-8"))


def _run(prompt, tmp_path, stop_after=None):
    done = threading.Event()
    out = {"texts": []}

    def on_done(run, result, err):
        out.update(result=result, err=err, session=run.session)
        done.set()
    r = claude_run.Run(prompt, str(tmp_path), on_text=out["texts"].append, on_done=on_done).start()
    if stop_after:
        stop_after.wait(10)
        r.stop()
    assert done.wait(20)
    return out


def test_run_reads_utf8(fake_claude, tmp_path):
    out = _run("Hej", tmp_path)
    assert out["err"] is None
    assert out["texts"] == ["Svar: Hej åäö 🐸"]
    assert out["session"] == "s-1"
    assert fake_claude()["via_stdin"] is False


def test_long_prompt_goes_via_stdin(fake_claude, tmp_path, monkeypatch):
    monkeypatch.setattr(proc, "too_long", lambda argv: True)   # like on Windows with a long prompt
    prompt = "Förklara: " + "x" * 50000
    out = _run(prompt, tmp_path)
    log = fake_claude()
    assert out["err"] is None
    assert log["via_stdin"] is True and log["prompt"] == prompt
    assert prompt not in log["argv"]


def test_stop(fake_claude, tmp_path):
    started = threading.Event()
    t = threading.Timer(1.0, started.set)
    t.start()
    out = _run("SLEEP", tmp_path, stop_after=started)
    assert out["err"] == "stopped"


def test_missing_cli(fake_claude, tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    out = _run("Hej", tmp_path)
    assert out["err"] == "claude was not found. Is it installed?"


def test_ask_once(fake_claude, tmp_path):
    assert claude_run.ask_once("Changelog", str(tmp_path)) == "Svar: Changelog åäö 🐸"


def test_ask_once_long_prompt(fake_claude, tmp_path, monkeypatch):
    monkeypatch.setattr(proc, "too_long", lambda argv: True)
    claude_run.ask_once("Lång " * 10000, str(tmp_path))
    assert fake_claude()["via_stdin"] is True


# ── the command without the shell around it (codex shows the shell) ──
@pytest.mark.parametrize("cmd,inner", [
    ("/bin/bash -lc 'ls -la'", "ls -la"),
    ("bash -lc \"rg foo\"", "rg foo"),
    ('"C:\\WINDOWS\\System32\\WindowsPowerShell\\v1.0\\powershell.exe" -NoProfile -Command "Get-ChildItem"', "Get-ChildItem"),
    ("pwsh -Command rg foo", "rg foo"),
    ("powershell.exe -NoLogo -NoProfile -Command Get-Content x.lua", "Get-Content x.lua"),
    ("C:\\Windows\\system32\\cmd.exe /d /s /c \"dir\"", "dir"),
    ("luacheck .", "luacheck ."),
    ("shellcheck x.sh", "shellcheck x.sh"),
])
def test_strip_shell(cmd, inner):
    assert claude_run._strip_shell(cmd) == inner


# ── which prompt is moved to stdin ──
def test_stdin_prompt(monkeypatch):
    monkeypatch.setattr(proc, "too_long", lambda argv: False)
    a = ["claude", "-p", "kort", "--verbose"]
    assert claude_run._stdin_prompt(a) == (a, None)
    monkeypatch.setattr(proc, "too_long", lambda argv: True)
    assert claude_run._stdin_prompt(a) == (["claude", "-p", "--verbose"], "kort")
    assert claude_run._stdin_prompt(["codex", "exec", "--json", "text"]) == (["codex", "exec", "--json", "-"], "text")
    agy = ["agy", "-p", "text"]
    assert claude_run._stdin_prompt(agy) == (agy, None)
