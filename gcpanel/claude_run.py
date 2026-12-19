"""AI-körningen i en addons arbetskatalog, för den AI användaren valt (ai.py): `claude -p`, `codex exec` eller
`agy -p` (Gemini via Antigravity CLI), med strömmad JSON. Varje körare bygger sitt kommando och översätter utdatan till samma händelser
(text, verktyg, session, klar), så chatten, patchkollen och editorn märker inte vilken AI som körs.

Varje addon har en egen session per leverantör (state/sessions.json) som fortsätter nästa gång. cwd = repot, så
repots egna regler (CLAUDE.md / AGENTS.md / GEMINI.md) gäller. Spärren mot commit/push/tagg:
- claude: --disallowedTools (NO_GIT_WRITES) + systemtexten
- codex: sandlådan workspace-write (.git skrivskyddad, inget nät) / read-only
- gemini (agy): --mode accept-edits + --sandbox (skal får bara skriva i addonen och /tmp) + regler i --settings:
  läskommandon tillåtna, git-skrivningar och .git nekade (AGY_DENY; nekas även mitt i en kedja, provat 19 dec).
  Ett kommando utan regel kan inte godkännas utan terminal: agy slutar då ofta utan svar (empty_answer).
Windows: programmen startas via proc (npm:s .cmd körs med node, UTF-8, inget konsolfönster, Stopp tar hela trädet),
och en prompt som är för lång för kommandoraden skickas via stdin (_stdin_prompt).
Namnet claude_run är kvar från när bara Claude fanns.
"""
import json
import os
import re
import subprocess
import threading
import time

from . import ai, i18n, proc
from .registry import STATE_DIR

SESSIONS = os.path.join(STATE_DIR, "sessions.json")


def panel_note():
    """Systemtexten: kort svar på användarens språk (i18n), repots regler, men aldrig commit/push/tagg."""
    lang = {"sv": "Swedish"}.get(i18n.language(), "English")
    return (f"You are run from the user's GoblinAddon app (not a terminal): answer briefly in {lang}, "
            "follow the repo's own rules (AGENTS.md / CLAUDE.md), except: never commit, push or tag, even if the "
            "repo's rules say so. Leave your changes uncommitted; the user reviews the diff and "
            "commits/pushes/releases from the app. Details about the addon, if the rules point to a notes file "
            "(e.g. docs/notes.md): search it with grep for the heading you need and read only that section.")


NO_TAG = ["Bash(git tag:*)"]  # en tagg = uppladdning till CurseForge: bara via panelens Släpp
NO_PUSH_COMMIT = ["Bash(git push:*)", "Bash(git commit:*)"]  # commit/push görs bara från appens Push
NO_GIT_WRITES = ["--disallowedTools", *NO_TAG, *NO_PUSH_COMMIT]
READ_ONLY_CLAUDE = ["--disallowedTools", "Edit", "Write", "NotebookEdit", *NO_TAG, *NO_PUSH_COMMIT]


# ── sessionerna: en per addon och leverantör (claude med bara namnet, som förut) ──
def _key(name, provider=None):
    provider = provider or ai.load()["provider"]
    return name if provider == "claude" else f"{provider}:{name}"


def _load():
    try:
        with open(SESSIONS, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def get_session(name):
    return _load().get(_key(name))


def set_session(name, sid):
    d = _load()
    k = _key(name)
    if sid:
        d[k] = sid
    else:
        d.pop(k, None)
    os.makedirs(STATE_DIR, exist_ok=True)
    with open(SESSIONS, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1)


def tool_summary(name, inp):
    """En kort rad om ett verktygsanrop, för chatten."""
    low = name.lower()
    path = inp.get("file_path") or inp.get("path") or inp.get("absolute_path") or inp.get("Path") or ""
    if name in ("Edit", "Write", "Read", "NotebookEdit") or low in ("replace", "write_file", "read_file", "edit",
                                                                   "edit_file"):
        return f"{name} {os.path.basename(path)}"
    if name == "Bash" or low in ("run_shell_command", "shell", "run_command"):
        return "$ " + ((inp.get("command") or inp.get("CommandLine") or "").splitlines() or [""])[0][:160]
    if name in ("Grep", "Glob") or low in ("search_file_content", "glob"):
        return f"{name} {inp.get('pattern', '')}"
    return name


# skalet som codex lägger runt kommandona: `/bin/bash -lc '…'`, på Windows
# `"C:\\…\\powershell.exe" -NoProfile -Command "…"`, `pwsh -Command …` eller `cmd.exe /c …`
SHELL_RE = re.compile(r'^\s*"?(?:[^"\s]*[\\/])?(?:bash|zsh|sh|pwsh|powershell|cmd)(?:\.exe)?"?\s+'
                      r'(?:-(?:NoProfile|NoLogo|NonInteractive)\s+)*(?:-lc|-c|-Command|/d\s+/s\s+/c|/s\s+/c|/c)\s+',
                      re.I)


def _strip_shell(cmd):
    """codex visar kommandon med skalet runt – bara det inre till chatten."""
    m = SHELL_RE.match(cmd)
    if m:
        cmd = cmd[m.end():].strip()
        if len(cmd) >= 2 and cmd[0] == cmd[-1] and cmd[0] in "'\"":
            cmd = cmd[1:-1]
    return cmd


def _stdin_prompt(argv):
    """(argv, text till stdin eller None). Windows kommandorad rymmer högst 32 767 tecken: en längre prompt tas ur
    argv och skickas via stdin – claude -p läser stdin när prompten saknas, codex exec när den är "-".
    agy: ingen känd stdin-väg, prompten ligger kvar."""
    if not proc.too_long(argv):
        return argv, None
    if argv[0] == "claude":
        return argv[:2] + argv[3:], argv[2]
    if argv[0] == "codex":
        return argv[:-1] + ["-"], argv[-1]
    return argv, None


def _start_error(cli, e):
    """Felet som text när programmet inte gick att starta."""
    if isinstance(e, proc.NotRunnable):
        return i18n.t("{cli} cannot be started safely ({path}). Install it with npm or as a program (.exe).",
                      cli=cli, path=str(e))
    if isinstance(e, FileNotFoundError):
        return i18n.t("{cli} was not found. Is it installed?", cli=str(e.args[0]) if e.args and e.args[0] == "node" else cli)
    return str(e)


# ── körarna: kommandot och översättningen av en rad utdata ──
class _Claude:
    def argv(self, prompt, session, read_only, add_dirs, extra_args, permission_mode):
        a = ["claude", "-p", prompt, "--output-format", "stream-json", "--verbose",
             "--permission-mode", permission_mode, "--append-system-prompt", panel_note(), *ai.cli_args()]
        if add_dirs:
            a += ["--add-dir", *add_dirs]
        a += list(extra_args) or (READ_ONLY_CLAUDE if read_only else NO_GIT_WRITES)
        if session:
            a += ["--resume", session]
        return a

    def event(self, run, ev):
        t = ev.get("type")
        if ev.get("session_id"):
            run.session = ev["session_id"]
        if t == "assistant" and not ev.get("parent_tool_use_id"):
            for c in ev.get("message", {}).get("content", []):
                if c.get("type") == "text" and c.get("text", "").strip():
                    run.text(c["text"])
                elif c.get("type") == "tool_use":
                    run.tool(tool_summary(c.get("name", ""), c.get("input") or {}))
        elif t == "result":
            return ev
        return None


class _Codex:
    def argv(self, prompt, session, read_only, add_dirs, extra_args, permission_mode):
        a = ["codex", "exec", "--json", "--skip-git-repo-check",
             "-s", "read-only" if read_only else "workspace-write", *ai.cli_args()]
        if not read_only:
            for d in add_dirs or ():
                a += ["--add-dir", d]
        text = prompt if session else f"[{panel_note()}]\n\n{prompt}"
        return a + (["resume", session, text] if session else [text])

    def event(self, run, ev):
        t = ev.get("type")
        if t == "thread.started" and ev.get("thread_id"):
            run.session = ev["thread_id"]
        elif t == "item.completed":
            it = ev.get("item") or {}
            kind = it.get("type")
            if kind == "agent_message" and (it.get("text") or "").strip():
                run.last_text = it["text"]
                run.text(it["text"])
            elif kind == "command_execution":
                run.tool("$ " + (_strip_shell(it.get("command", "")).splitlines() or [""])[0][:160])
            elif kind == "file_change":
                for ch in it.get("changes") or []:
                    run.tool(f"Edit {os.path.basename(ch.get('path', ''))}")
            elif kind == "error" and it.get("message"):
                run.error = it["message"]
        elif t == "turn.completed":
            return {"result": run.last_text, "is_error": False}
        elif t in ("turn.failed", "error"):
            msg = (ev.get("error") or {}).get("message") if isinstance(ev.get("error"), dict) else ev.get("message")
            return {"result": msg or "codex failed", "is_error": True}
        return None


AGY_ALLOW = ["ls", "cat", "head", "tail", "wc", "grep", "rg", "luacheck",
             "git status", "git diff", "git log", "git show"]   # läsning; --sandbox håller skrivningar i addonen
AGY_DENY = ["git commit", "git push", "git tag", "git add", "git reset", "git rebase", "git merge", "git stash",
            "git clean", "git checkout", "git restore", "git rm"]   # commit/push/tagg bara från appen


def agy_settings(cwd, add_dirs=(), read_only=False, tools=True):
    """Reglerna till `agy --settings` (gäller bara körningen, sparas inte)."""
    deny = [f"command({c})" for c in AGY_DENY]
    deny += [f"write_file({os.path.join(d, '.git')})" for d in (cwd, *add_dirs) if d]
    if read_only or not tools:
        deny.append("write_file(*)")
    if not tools:
        deny.append("command(*)")
    allow = [f"command({c})" for c in AGY_ALLOW] if tools else []
    return json.dumps({"permissions": {"allow": allow, "deny": deny}})


def empty_answer(denied):
    """Text när agy slutade utan svar – oftast ett kommando som inte kunde godkännas utan terminal."""
    names = ", ".join(sorted({d.get("display_name") or d.get("action") or "?" for d in denied or []}))
    if names:
        return i18n.t("{ai} stopped without an answer: it needed permission for {tools}, which the app cannot give. Ask again, or ask it to do it without that.", ai=ai.PROVIDERS["gemini"]["name"], tools=names)  # noqa: E501
    return i18n.t("{ai} stopped without an answer.", ai=ai.PROVIDERS["gemini"]["name"])


class _Agy:
    """Gemini via Antigravity CLI (`agy -p --output-format stream-json`): init (conversation_id), step_update
    (agent_response med text_delta, tool med tool_info), result (status, response, denied_actions). Provat 19 dec."""

    def argv(self, prompt, session, read_only, add_dirs, extra_args, permission_mode, cwd=None):
        a = ["agy", "-p", f"[{panel_note()}]\n\n{prompt}" if not session else prompt,
             "--output-format", "stream-json", "--mode", "default" if read_only else "accept-edits", "--sandbox",
             "--settings", agy_settings(cwd, add_dirs, read_only), *ai.cli_args()]
        for d in add_dirs or ():
            a += ["--add-dir", d]
        if session:
            a += ["--conversation", session]
        return a

    def event(self, run, ev):
        t = ev.get("event")
        if t == "init" and ev.get("conversation_id"):
            run.session = ev["conversation_id"]
        elif t == "step_update":
            su = ev.get("step_update") or {}
            if su.get("step_type") == "agent_response":
                run.buf += su.get("text_delta") or ""
                if su.get("state") == "DONE":
                    run.flush()
            elif su.get("step_type") == "tool" and su.get("state") == "ACTIVE":
                run.flush()
                ti = su.get("tool_info") or {}
                run.tool(tool_summary(ti.get("name") or su.get("tool_name", ""), ti.get("parameters") or {}))
        elif t == "result":
            run.flush()
            r = ev.get("result") or {}
            if r.get("conversation_id"):
                run.session = r["conversation_id"]
            if r.get("status") != "SUCCESS":
                err = r.get("error")
                msg = err.get("message") if isinstance(err, dict) else err
                return {"result": msg or f"agy: {r.get('status')}", "is_error": True}
            text = run.last_text or (r.get("response") or "").strip()
            if not text:
                text = empty_answer(r.get("denied_actions"))
                run.text(text)
            return {"result": text, "is_error": False, "duration_ms": int((r.get("duration_seconds") or 0) * 1000)}
        return None


RUNNERS = {"claude": _Claude(), "codex": _Codex(), "gemini": _Agy()}


class Run:
    """En körning med den valda AI:n. Callbacks anropas från en tråd – GUI:t lägger dem på huvudtråden.
    read_only = får läsa men inte ändra (patchrapporten); add_dirs = fler mappar att läsa (och skriva om inte
    read_only). extra_args = claude-flaggor som ersätter standardspärren (bara claude)."""

    def __init__(self, prompt, cwd, session=None, on_text=None, on_tool=None, on_done=None,
                 extra_args=(), permission_mode="auto", read_only=False, add_dirs=()):
        self.provider = ai.load()["provider"]
        self.runner = RUNNERS[self.provider]
        if isinstance(self.runner, _Agy):   # agy:s regler nämner mapparna (.git i addonen nekas)
            self.args = self.runner.argv(prompt, session, read_only, list(add_dirs), extra_args, permission_mode, cwd)
        else:
            self.args = self.runner.argv(prompt, session, read_only, list(add_dirs), extra_args, permission_mode)
        self.cwd = cwd
        self.on_text, self.on_tool, self.on_done = on_text, on_tool, on_done
        self.proc = None
        self.session = session
        self.stopped = False
        self.buf, self.last_text, self.error = "", "", None

    def text(self, t):
        self.last_text = t
        if self.on_text:
            self.on_text(t)

    def tool(self, t):
        if self.on_tool:
            self.on_tool(t)

    def flush(self):
        if self.buf.strip():
            self.text(self.buf)
        self.buf = ""

    def start(self):
        threading.Thread(target=self._run, daemon=True).start()
        return self

    def stop(self):
        self.stopped = True
        proc.kill(self.proc)

    def _feed(self, text):
        try:
            self.proc.stdin.write(text)
            self.proc.stdin.close()
        except (OSError, ValueError):
            pass

    def _run(self):
        result, err = None, None
        t0 = time.time()
        try:
            argv, stdin_text = _stdin_prompt(self.args)
            self.proc = subprocess.Popen(proc.resolve(argv), cwd=self.cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                         stdin=subprocess.PIPE if stdin_text is not None else subprocess.DEVNULL,
                                         **proc.kwargs())
            if stdin_text is not None:
                threading.Thread(target=self._feed, args=(stdin_text,), daemon=True).start()
            for line in self.proc.stdout:
                try:
                    ev = json.loads(line)
                except ValueError:
                    continue
                if isinstance(ev, dict):
                    r = self.runner.event(self, ev)
                    if r is not None:
                        result = r
            self.proc.wait()
            if self.proc.returncode and not result:
                err = (self.error or (self.proc.stderr.read() or "").strip()[-1500:]
                       or i18n.t("{cli} exited with code {code}", cli=self.args[0], code=self.proc.returncode))
        except OSError as e:
            err = _start_error(self.args[0], e)
        if result is not None and not result.get("duration_ms"):
            result["duration_ms"] = int((time.time() - t0) * 1000)
        if self.stopped:
            err = i18n.t("stopped")
        if self.on_done:
            self.on_done(self, result, err)


def ask_once(prompt, cwd, timeout=240):
    """Ett enkelt svar (utan verktyg och utan session), t.ex. changelog-utkastet."""
    prov = ai.load()["provider"]
    if prov == "codex":
        argv = ["codex", "exec", "--json", "--skip-git-repo-check", "--ephemeral", "-s", "read-only",
                *ai.cli_args(), prompt]
    elif prov == "gemini":
        argv = ["agy", "-p", prompt, "--output-format", "json", "--mode", "default", "--sandbox",
                "--settings", agy_settings(cwd, tools=False), *ai.cli_args()]
    else:
        argv = ["claude", "-p", prompt, "--output-format", "json", "--tools", "", "--no-session-persistence",
                *ai.cli_args()]
    cli = argv[0]
    argv, stdin_text = _stdin_prompt(argv)
    try:
        r = subprocess.run(proc.resolve(argv), cwd=cwd, capture_output=True, timeout=timeout, input=stdin_text,
                           stdin=None if stdin_text is not None else subprocess.DEVNULL, **proc.kwargs())
    except OSError as e:
        raise RuntimeError(_start_error(cli, e)) from e
    if prov == "codex":
        last = None
        for line in r.stdout.splitlines():
            try:
                ev = json.loads(line)
            except ValueError:
                continue
            it = ev.get("item") or {}
            if ev.get("type") == "item.completed" and it.get("type") == "agent_message":
                last = it.get("text")
            elif ev.get("type") in ("turn.failed", "error"):
                raise RuntimeError(str(ev.get("error") or ev.get("message"))[:500])
        if last is None:
            raise RuntimeError((r.stderr or r.stdout).strip()[-500:] or i18n.t("no answer from the AI"))
        return last
    try:
        data = json.loads(r.stdout)
    except ValueError:
        raise RuntimeError((r.stderr or r.stdout).strip()[:500] or i18n.t("no answer from the AI"))
    if prov == "gemini":
        if data.get("status") != "SUCCESS":
            err = data.get("error")
            raise RuntimeError(str(err.get("message") if isinstance(err, dict) else err or data.get("status"))[:500])
        return (data.get("response") or "").strip() or empty_answer(data.get("denied_actions"))
    if data.get("is_error"):
        raise RuntimeError(str(data.get("result"))[:500])
    return data.get("result", "")
