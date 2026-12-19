"""Start the CLI programs (claude, codex, agy …) the same way on Linux, Mac and Windows.

Windows needs four things Linux does not:
- resolve(argv): the program is looked up in PATH. An npm program is a `.cmd` file (`claude.cmd`), which can only run
  through cmd.exe – and cmd.exe interprets `&`, `|`, `%`, `"` in the prompt (it can break or run something else).
  npm's `.cmd` points to a JavaScript file, so that is run directly with node instead. Other `.cmd`/`.bat` are refused.
- kwargs(): UTF-8 (the Windows default is often cp1252 → åäö and emoji break) and no console window (no_window()
  for calls that read bytes). Applies to git and luacheck too (.exe – they do not need resolve).
- too_long(argv): the command line may be at most 32,767 characters – a longer prompt is sent via stdin (claude_run).
- kill(p): Stop also takes what the program started (taskkill /T), not just the program itself.
luacheck_argv(): the bundled luacheck (luacheck_run.py) – the same on every system.
On Linux and Mac nothing changes except UTF-8: argv runs as it is.
"""
import os
import re
import shlex
import shutil
import subprocess
import sys

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
WIN_MAX = 30000   # the Windows limit is 32,767 characters for the whole command line – some margin
# npm's cmd-shim: … "%_prog%"  "%dp0%\node_modules\@anthropic-ai\claude-code\cli.js" %*
NPM_SHIM_RE = re.compile(r'"%dp0%\\([^"]+)"\s+%\*')


def windows():
    return sys.platform == "win32"


class NotRunnable(OSError):
    """The program exists but cannot be run safely (a .cmd/.bat that is not npm's)."""


def npm_script(cmd_path):
    """The JavaScript file that npm's .cmd file starts, or None."""
    try:
        with open(cmd_path, encoding="utf-8", errors="replace") as f:
            m = NPM_SHIM_RE.search(f.read())
    except OSError:
        return None
    if not m:
        return None
    path = os.path.join(os.path.dirname(cmd_path), *re.split(r"[\\/]", m.group(1)))
    return path if os.path.isfile(path) else None


def resolve(argv):
    """argv to run. Linux/Mac: as it is. Windows: the full path to the .exe, or node + the script for npm's .cmd.
    FileNotFoundError if the program does not exist, NotRunnable if it cannot be run safely."""
    argv = list(argv)
    if not windows():
        return argv
    exe = shutil.which(argv[0])
    if not exe:
        raise FileNotFoundError(argv[0])
    if not exe.lower().endswith((".cmd", ".bat")):
        return [exe, *argv[1:]]
    script = npm_script(exe)
    if not script:
        raise NotRunnable(exe)
    node = os.path.join(os.path.dirname(exe), "node.exe")   # npm sometimes puts node next to it
    if not os.path.isfile(node):
        node = shutil.which("node")
    if not node:
        raise FileNotFoundError("node")
    return [node, script, *argv[1:]]


def no_window():
    """Windows: no console window for a program started from the window (git, luacheck). For calls that read
    bytes; text calls take kwargs()."""
    return {"creationflags": CREATE_NO_WINDOW} if windows() else {}


def kwargs():
    """What every run of the CLIs, git and luacheck should include (Popen/run): UTF-8 and no console window.
    git always writes UTF-8 (even on Windows), and so does luacheck."""
    return {"encoding": "utf-8", "errors": "replace", **no_window()}


_HAS_LUPA = None


def has_lupa():
    global _HAS_LUPA
    if _HAS_LUPA is None:
        import importlib.util  # noqa: PLC0415
        _HAS_LUPA = importlib.util.find_spec("lupa") is not None
    return _HAS_LUPA


def luacheck_argv():
    """The command for the luacheck bundled with the program (luacheck_run.py: Lua in lupa) – the same version on every system,
    nothing to install. Prebuilt program (PyInstaller): the program itself with --luacheck (goblinaddon.py).
    From source without lupa installed: the computer's own luacheck if there is one (pip install -r requirements.txt)."""
    if getattr(sys, "frozen", False):
        return [sys.executable, "--luacheck"]
    if not has_lupa() and shutil.which("luacheck"):
        return ["luacheck"]
    return [sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "luacheck_run.py")]


def api_argv():
    """The command the AI runs to look up WoW's API (apilookup.py via goblinaddon.py --api): the program itself when
    prebuilt, otherwise this Python with goblinaddon.py – the same on every system."""
    if getattr(sys, "frozen", False):
        return [sys.executable, "--api"]
    return [sys.executable, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "goblinaddon.py"), "--api"]


def api_command():
    """api_argv() as one command line for the AI's shell (quoted when a path has spaces)."""
    if sys.platform == "win32":
        return subprocess.list2cmdline(api_argv())
    return shlex.join(api_argv())


MAC_PATHS = ("/opt/homebrew/bin", "/usr/local/bin", "~/.local/bin", "~/.npm-global/bin", "~/.volta/bin",
             "~/.bun/bin", "/opt/local/bin")


def fix_frozen_env():
    """Prebuilt program: the same environment for git/claude/gh … as when starting from the terminal. Runs first in
    goblinaddon.py, before the imports (gitinfo.ENV is a copy of the environment at start).
    - Linux: PyInstaller puts its own libraries in LD_LIBRARY_PATH – other programs (git, the editor, xdg-open)
      may then get the wrong libraries. The original value is put back (PyInstaller's advice).
    - Mac: a program started from Finder/Dock only gets /usr/bin:/bin:/usr/sbin:/sbin – not Homebrew
      or npm. PATH is fetched from the login shell, and the usual folders are added (as VS Code does).
    - Windows: nothing – PATH is the same for window programs."""
    if not getattr(sys, "frozen", False):
        return
    if sys.platform.startswith("linux"):
        orig = os.environ.pop("LD_LIBRARY_PATH_ORIG", None)
        if orig is not None:
            os.environ["LD_LIBRARY_PATH"] = orig
        else:
            os.environ.pop("LD_LIBRARY_PATH", None)
    elif sys.platform == "darwin":
        parts = os.environ.get("PATH", "").split(os.pathsep)
        shell = os.environ.get("SHELL") or "/bin/zsh"
        try:
            out = subprocess.run([shell, "-ilc", "printf '\\n__PATH__%s' \"$PATH\""], capture_output=True,
                                 timeout=5, stdin=subprocess.DEVNULL, **kwargs()).stdout
            if "__PATH__" in out:
                parts = out.rsplit("__PATH__", 1)[1].strip().split(os.pathsep) + parts
        except (OSError, subprocess.SubprocessError):
            pass
        parts += [os.path.expanduser(p) for p in MAC_PATHS]
        seen = []
        for p in parts:
            if p and p not in seen:
                seen.append(p)
        os.environ["PATH"] = os.pathsep.join(seen)


def pip_command(*packages):
    """The command that installs a package into exactly the Python running the program (the same on every system).
    Short name (python3/python/py …) if the one in PATH is the same Python, otherwise the full path."""
    exe = sys.executable
    name = os.path.basename(exe)
    found = shutil.which(name)
    if found and os.path.realpath(found) == os.path.realpath(exe):
        exe = os.path.splitext(name)[0] if windows() else name
    argv = [exe, "-m", "pip", "install", *packages]
    if windows():
        return subprocess.list2cmdline(argv)
    import shlex  # noqa: PLC0415
    return shlex.join(argv)


def lupa_hint():
    """Say so if luacheck cannot run as it should (the settings). Empty dict = all is well.
    Prebuilt program: lupa is built in, nothing to say. From source without lupa:
    {command, fallback: True if the computer's own luacheck is used meanwhile}."""
    if getattr(sys, "frozen", False) or has_lupa():
        return {}
    return {"command": pip_command("lupa"), "fallback": bool(shutil.which("luacheck"))}


def too_long(argv):
    """True if the command line gets too long for Windows."""
    return windows() and len(subprocess.list2cmdline([str(a) for a in argv])) > WIN_MAX


def kill(p):
    """Stops the program – on Windows the whole tree (what the program started)."""
    if p is None or p.poll() is not None:
        return
    if windows():
        r = subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True,
                           creationflags=CREATE_NO_WINDOW)
        if r.returncode == 0:
            return
    p.terminate()
