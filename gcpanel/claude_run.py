"""The AI run in an addon's work directory, for the AI the user chose (ai.py): `claude -p`, `codex exec` or
`agy -p` (Gemini via Antigravity CLI), with streamed JSON. Each runner builds its command and translates the output into the same events
(text, tool, session, done), so the chat, the patch check and the editor do not notice which AI is running.

Each addon has its own session per provider (state/sessions.json) that continues next time. cwd = the repo, so
the repo's own rules (CLAUDE.md / AGENTS.md / GEMINI.md) apply. The block against commit/push/tag:
- claude: --disallowedTools (NO_GIT_WRITES) + the system text
- codex: the sandbox workspace-write (.git read-only, no network) / read-only
- gemini (agy): --mode accept-edits + --sandbox (shells may only write in the addon and /tmp) + rules in --settings:
  read commands allowed, git writes and .git denied (AGY_DENY; denied even in the middle of a chain, tested 19 Dec).
  A command without a rule cannot be approved without a terminal: agy then often ends without an answer (empty_answer).
WoW's API: the system text tells every AI to look names up with `goblinaddon.py --api` (apilookup.py, proc.api_command)
instead of searching the web; claude --allowedTools and agy's allow list permit exactly that command (codex's sandbox may
read and run it). agy's sandbox cannot see GoblinAddon's folder, so agy runs it outside the sandbox (AGY_API_NOTE).
Windows: the programs are started via proc (npm's .cmd runs with node, UTF-8, no console window, Stop takes the whole tree),
and a prompt that is too long for the command line is sent via stdin (_stdin_prompt).
The name claude_run remains from when there was only Claude.
"""
import json
import os
import re
import subprocess
import threading
import time

from . import ai, aiskills, i18n, proc, usage
from .registry import STATE_DIR

SESSIONS = os.path.join(STATE_DIR, "sessions.json")


def _skills():
    """The skills folder for this run (aiskills.py), or None – never a reason to fail a run."""
    try:
        return aiskills.build()
    except OSError:
        return None


def skills_note():
    return aiskills.note(_skills())


def panel_note():
    """The system text: short answers in the user's language (i18n), the repo's rules, but never commit/push/tag."""
    lang = {"sv": "Swedish"}.get(i18n.language(), "English")
    return (f"You are run from the user's GoblinAddon app (not a terminal): answer briefly in {lang}, "
            "follow the repo's own rules (AGENTS.md / CLAUDE.md), except: never commit, push or tag, even if the "
            "repo's rules say so. Leave your changes uncommitted; the user reviews the diff and "
            "commits/pushes/releases from the app. Releasing to CurseForge (version, changelog text and tag) is done by the "
            "app's Release button: if the user asks for a release or a tag, do not bump the version or write the "
            "changelog, even if the repo's rules say so – tell them to press Release, which drafts the text. Details about the addon, if the rules point to a notes file "
            "(e.g. docs/notes.md): search it with grep for the heading you need and read only that section. "
            f"WoW API: before using a WoW function, event, frame type or method you are not sure of, look it up "
            f"locally instead of searching the web: `{proc.api_command()} NAME [NAME ...]` (exact names, e.g. "
            f"C_Container.GetContainerItemInfo BAG_UPDATE Button Frame:SetPoint), or `{proc.api_command()} --search WORD`. It answers "
            "from the game's current API (signature, payload, old name -> new). "
            "Debug log: if the user has GoblinAddon's helper addon, GoblinAddon_Log(...) works like print but is saved "
            "and shown in the app after /reload, on the addon that wrote it. Guard every call, the helper is optional: "
            "`if GoblinAddon_Log then GoblinAddon_Log(\"label\", value) end`. Remove such lines when the problem is solved.")


NO_TAG = ["Bash(git tag:*)"]  # a tag = upload to CurseForge: only via the panel's Release
NO_PUSH_COMMIT = ["Bash(git push:*)", "Bash(git commit:*)"]  # commit/push is only done from the app's Push
NO_GIT_WRITES = ["--disallowedTools", *NO_TAG, *NO_PUSH_COMMIT]
READ_ONLY_CLAUDE = ["--disallowedTools", "Edit", "Write", "NotebookEdit", *NO_TAG, *NO_PUSH_COMMIT]


# ── the sessions: one per addon and provider (claude with just the name, as before) ──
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


def _first_line(cmd, limit=160):
    """The command's first line for the chat; … when something was left out."""
    lines = cmd.strip().splitlines() or [""]
    return lines[0][:limit].rstrip() + (" …" if len(lines) > 1 or len(lines[0]) > limit else "")


def tool_summary(name, inp):
    """A short line about a tool call, for the chat."""
    low = name.lower()
    path = inp.get("file_path") or inp.get("path") or inp.get("absolute_path") or inp.get("Path") or ""
    if name in ("Edit", "Write", "Read", "NotebookEdit") or low in ("replace", "write_file", "read_file", "edit",
                                                                   "edit_file"):
        return f"{name} {os.path.basename(path)}"
    if name == "Bash" or low in ("run_shell_command", "shell", "run_command"):
        return "$ " + _first_line(inp.get("command") or inp.get("CommandLine") or "")
    if name in ("Grep", "Glob") or low in ("search_file_content", "glob"):
        return f"{name} {inp.get('pattern', '')}"
    return name


# the shell codex puts around the commands: `/bin/bash -lc '…'`, on Windows
# `"C:\\…\\powershell.exe" -NoProfile -Command "…"`, `pwsh -Command …` or `cmd.exe /c …`
SHELL_RE = re.compile(r'^\s*"?(?:[^"\s]*[\\/])?(?:bash|zsh|sh|pwsh|powershell|cmd)(?:\.exe)?"?\s+'
                      r'(?:-(?:NoProfile|NoLogo|NonInteractive)\s+)*(?:-lc|-c|-Command|/d\s+/s\s+/c|/s\s+/c|/c)\s+',
                      re.I)


def _strip_shell(cmd):
    """codex shows commands with the shell around them – only the inner one for the chat."""
    m = SHELL_RE.match(cmd)
    if m:
        cmd = cmd[m.end():].strip()
        if len(cmd) >= 2 and cmd[0] == cmd[-1] and cmd[0] in "'\"":
            cmd = cmd[1:-1]
    return cmd


def _stdin_prompt(argv):
    """(argv, text for stdin or None). The Windows command line holds at most 32,767 characters: a longer prompt is taken out of
    argv and sent via stdin – claude -p reads stdin when the prompt is missing, codex exec when it is "-".
    agy: no known stdin route, the prompt stays."""
    if not proc.too_long(argv):
        return argv, None
    if argv[0] == "claude":
        return argv[:2] + argv[3:], argv[2]
    if argv[0] == "codex":
        return argv[:-1] + ["-"], argv[-1]
    return argv, None


def _start_error(cli, e):
    """The error as text when the program could not be started."""
    if isinstance(e, proc.NotRunnable):
        return i18n.t("{cli} cannot be started safely ({path}). Install it with npm or as a program (.exe).",
                      cli=cli, path=str(e))
    if isinstance(e, FileNotFoundError):
        return i18n.t("{cli} was not found. Is it installed?", cli=str(e.args[0]) if e.args and e.args[0] == "node" else cli)
    return str(e)


# ── the runners: the command and the translation of one line of output ──
class _Claude:
    def argv(self, prompt, session, read_only, add_dirs, extra_args, permission_mode):
        a = ["claude", "-p", prompt, "--output-format", "stream-json", "--verbose",
             "--permission-mode", permission_mode, "--append-system-prompt", panel_note(), *ai.cli_args(),
             "--allowedTools", f"Bash({proc.api_command()}:*)"]   # the WoW API lookup (apilookup.py)
        skills = _skills()
        if skills:
            a += ["--plugin-dir", skills]   # the skills (aiskills.py): only for this run, nothing installed
        if add_dirs:
            a += ["--add-dir", *add_dirs]
        a += list(extra_args) or (READ_ONLY_CLAUDE if read_only else NO_GIT_WRITES)
        if session:
            a += ["--resume", session]
        return a

    def event(self, run, ev):
        usage.claude_event(run.usage, ev)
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
        text = prompt if session else f"[{panel_note()}{skills_note()}]\n\n{prompt}"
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
                run.tool("$ " + _first_line(_strip_shell(it.get("command", ""))))
            elif kind == "file_change":
                for ch in it.get("changes") or []:
                    run.tool(f"Edit {os.path.basename(ch.get('path', ''))}")
            elif kind == "error" and it.get("message"):
                run.error = it["message"]
        elif t == "turn.completed":
            usage.codex_turn(run.usage, ev)
            return {"result": run.last_text, "is_error": False}
        elif t in ("turn.failed", "error"):
            msg = (ev.get("error") or {}).get("message") if isinstance(ev.get("error"), dict) else ev.get("message")
            return {"result": msg or "codex failed", "is_error": True}
        return None

    def finish(self, run):
        usage.codex_after(run.usage, run.session)


AGY_ALLOW = ["ls", "cat", "head", "tail", "wc", "grep", "rg", "luacheck",
             "git status", "git diff", "git log", "git show"]   # reading; --sandbox keeps writes in the addon
AGY_DENY = ["git commit", "git push", "git tag", "git add", "git reset", "git rebase", "git merge", "git stash",
            "git clean", "git checkout", "git restore", "git rm"]   # commit/push/tag only from the app


# agy's modes are accept-edits, auto and plan ("default" is not one: agy warned and picked its own). Read-only runs
# use accept-edits too: the rules deny write_file(*) (agy_settings), tested 20 Dec – asked to edit a file it said
# the deny rule blocked it and changed nothing. plan answered with a plan (or nothing) instead of the answer.
AGY_READ = "accept-edits"

# the sandbox cannot see GoblinAddon's folder: the lookup (allowed in agy_settings, it only reads) runs outside it
AGY_API_NOTE = " Run that WoW API lookup with BypassSandbox set to true (it is allowed and only reads)."


def agy_settings(cwd, add_dirs=(), read_only=False, tools=True):
    """The rules for `agy --settings` (apply only to the run, not saved)."""
    deny = [f"command({c})" for c in AGY_DENY]
    deny += [f"write_file({os.path.join(d, '.git')})" for d in (cwd, *add_dirs) if d]
    if read_only or not tools:
        deny.append("write_file(*)")
    if not tools:
        deny.append("command(*)")
    allow = [f"command({c})" for c in (*AGY_ALLOW, proc.api_command())] if tools else []   # + the WoW API lookup
    return json.dumps({"permissions": {"allow": allow, "deny": deny}})


def empty_answer(denied):
    """Text when agy ended without an answer – usually a command that could not be approved without a terminal."""
    names = ", ".join(sorted({d.get("display_name") or d.get("action") or "?" for d in denied or []}))
    if names:
        return i18n.t("{ai} stopped without an answer: it needed permission for {tools}, which the app cannot give. Ask again, or ask it to do it without that.", ai=ai.PROVIDERS["gemini"]["name"], tools=names)  # noqa: E501
    return i18n.t("{ai} stopped without an answer.", ai=ai.PROVIDERS["gemini"]["name"])


class _Agy:
    """Gemini via Antigravity CLI (`agy -p --output-format stream-json`): init (conversation_id), step_update
    (agent_response with text_delta, tool with tool_info), result (status, response, denied_actions). Tested 19 Dec."""

    def argv(self, prompt, session, read_only, add_dirs, extra_args, permission_mode, cwd=None):
        note = panel_note() + AGY_API_NOTE + skills_note()
        a = ["agy", "-p", f"[{note}]\n\n{prompt}" if not session else prompt,
             "--output-format", "stream-json", "--mode", AGY_READ if read_only else "accept-edits", "--sandbox",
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
            usage.agy_result(run.usage, r)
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

    def finish(self, run):
        run.usage["limits"] = usage.agy_limits()


RUNNERS = {"claude": _Claude(), "codex": _Codex(), "gemini": _Agy()}


class Run:
    """A run with the chosen AI. Callbacks are called from a thread – the GUI puts them on the main thread.
    read_only = may read but not change (the patch report); add_dirs = more folders to read (and write unless
    read_only). extra_args = claude flags that replace the default block (claude only)."""

    def __init__(self, prompt, cwd, session=None, on_text=None, on_tool=None, on_done=None,
                 extra_args=(), permission_mode="auto", read_only=False, add_dirs=(), on_usage=None):
        self.provider = ai.load()["provider"]
        self.runner = RUNNERS[self.provider]
        if isinstance(self.runner, _Agy):   # agy's rules mention the folders (.git in the addon is denied)
            self.args = self.runner.argv(prompt, session, read_only, list(add_dirs), extra_args, permission_mode, cwd)
        else:
            self.args = self.runner.argv(prompt, session, read_only, list(add_dirs), extra_args, permission_mode)
        self.cwd = cwd
        self.on_text, self.on_tool, self.on_done, self.on_usage = on_text, on_tool, on_done, on_usage
        self.proc = None
        self.session = session
        self.stopped = False
        self.buf, self.last_text, self.error = "", "", None
        self.usage = usage.new()   # tokens, context, quota (usage.py)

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
                    ctx = self.usage["context"]
                    r = self.runner.event(self, ev)
                    if r is not None:
                        result = r
                    if self.on_usage and self.usage["context"] != ctx:   # the context grows during the run
                        self.on_usage(self)
            self.proc.wait()
            if self.proc.returncode and not result:
                err = (self.error or (self.proc.stderr.read() or "").strip()[-1500:]
                       or i18n.t("{cli} exited with code {code}", cli=self.args[0], code=self.proc.returncode))
        except OSError as e:
            err = _start_error(self.args[0], e)
        finish = getattr(self.runner, "finish", None)
        if finish and result is not None:
            try:
                finish(self)
            except Exception:  # noqa: BLE001 – the numbers are extra, never a reason to fail the run
                pass
        if result is not None and not result.get("duration_ms"):
            result["duration_ms"] = int((time.time() - t0) * 1000)
        if self.stopped:
            err = i18n.t("stopped")
        if self.on_done:
            self.on_done(self, result, err)


def ask_once(prompt, cwd, timeout=240):
    """A simple answer (without tools and without a session), e.g. the changelog draft."""
    prov = ai.load()["provider"]
    if prov == "codex":
        argv = ["codex", "exec", "--json", "--skip-git-repo-check", "--ephemeral", "-s", "read-only",
                *ai.cli_args(), prompt]
    elif prov == "gemini":
        argv = ["agy", "-p", prompt, "--output-format", "json", "--mode", AGY_READ, "--sandbox",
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
