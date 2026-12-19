"""Starta CLI-programmen (claude, codex, agy …) likadant på Linux, Mac och Windows.

Windows behöver fyra saker som Linux inte gör:
- resolve(argv): programmet slås upp i PATH. Ett npm-program är en `.cmd`-fil (`claude.cmd`), som bara kan köras
  genom cmd.exe – och cmd.exe tolkar `&`, `|`, `%`, `"` i prompten (den kan gå sönder eller köra något annat).
  npm:s `.cmd` pekar på ett JavaScript, så det körs direkt med node i stället. Andra `.cmd`/`.bat` vägras.
- kwargs(): UTF-8 (Windows standard är ofta cp1252 → åäö och emoji blir fel) och inget konsolfönster (no_window()
  för anrop som läser bytes). Gäller även git och luacheck (.exe – de behöver inte resolve).
- too_long(argv): kommandoraden får vara högst 32 767 tecken – en längre prompt skickas via stdin (claude_run).
- kill(p): Stopp tar även det som programmet startat (taskkill /T), inte bara själva programmet.
luacheck_argv(): luacheck som följer med (luacheck_run.py) – likadan på alla system.
På Linux och Mac ändras inget utom UTF-8: argv körs som det är.
"""
import os
import re
import shutil
import subprocess
import sys

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
WIN_MAX = 30000   # Windows gräns är 32 767 tecken för hela kommandoraden – lite marginal
# npm:s cmd-shim: … "%_prog%"  "%dp0%\node_modules\@anthropic-ai\claude-code\cli.js" %*
NPM_SHIM_RE = re.compile(r'"%dp0%\\([^"]+)"\s+%\*')


def windows():
    return sys.platform == "win32"


class NotRunnable(OSError):
    """Programmet finns men kan inte köras säkert (en .cmd/.bat som inte är npm:s)."""


def npm_script(cmd_path):
    """JavaScript-filen som npm:s .cmd-fil startar, eller None."""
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
    """argv att köra. Linux/Mac: som det är. Windows: hela sökvägen till .exe, eller node + skriptet för npm:s .cmd.
    FileNotFoundError om programmet inte finns, NotRunnable om det inte kan köras säkert."""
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
    node = os.path.join(os.path.dirname(exe), "node.exe")   # npm lägger ibland node bredvid
    if not os.path.isfile(node):
        node = shutil.which("node")
    if not node:
        raise FileNotFoundError("node")
    return [node, script, *argv[1:]]


def no_window():
    """Windows: inget konsolfönster för ett program som startas från fönstret (git, luacheck). För anrop som läser
    bytes; text-anrop tar kwargs()."""
    return {"creationflags": CREATE_NO_WINDOW} if windows() else {}


def kwargs():
    """Det som alla körningar av CLI:erna, git och luacheck ska ha med (Popen/run): UTF-8 och inget konsolfönster.
    git skriver alltid UTF-8 (även på Windows), luacheck likaså."""
    return {"encoding": "utf-8", "errors": "replace", **no_window()}


_HAS_LUPA = None


def has_lupa():
    global _HAS_LUPA
    if _HAS_LUPA is None:
        import importlib.util  # noqa: PLC0415
        _HAS_LUPA = importlib.util.find_spec("lupa") is not None
    return _HAS_LUPA


def luacheck_argv():
    """Kommandot för luacheck som följer med programmet (luacheck_run.py: Lua i lupa) – samma version på alla system,
    inget att installera. Färdigbyggt program (PyInstaller): programmet självt med --luacheck (goblinaddon.py).
    Från källkoden utan lupa installerat: datorns egen luacheck om den finns (pip install -r requirements.txt)."""
    if getattr(sys, "frozen", False):
        return [sys.executable, "--luacheck"]
    if not has_lupa() and shutil.which("luacheck"):
        return ["luacheck"]
    return [sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "luacheck_run.py")]


MAC_PATHS = ("/opt/homebrew/bin", "/usr/local/bin", "~/.local/bin", "~/.npm-global/bin", "~/.volta/bin",
             "~/.bun/bin", "/opt/local/bin")


def fix_frozen_env():
    """Färdigbyggt program: samma miljö för git/claude/gh … som när man startar från terminalen. Körs först i
    goblinaddon.py, före importerna (gitinfo.ENV är en kopia av miljön vid start).
    - Linux: PyInstaller lägger sina egna bibliotek i LD_LIBRARY_PATH – andra program (git, editorn, xdg-open)
      kan då få fel bibliotek. Det ursprungliga värdet läggs tillbaka (PyInstallers råd).
    - Mac: ett program som startas från Finder/Dock får bara /usr/bin:/bin:/usr/sbin:/sbin – inte Homebrew
      eller npm. PATH hämtas från inloggningsskalet, och de vanliga mapparna läggs till (som VS Code gör).
    - Windows: inget – PATH är densamma för fönsterprogram."""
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
    """Kommandot som installerar ett paket till just den Python som kör programmet (samma på alla system).
    Kort namn (python3/python/py …) om det i PATH är samma Python, annars hela sökvägen."""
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
    """Säg till om luacheck inte kan köras som det ska (inställningarna). Tom dict = allt är bra.
    Färdigbyggt program: lupa är inbyggt, inget att säga. Från källkoden utan lupa:
    {command, fallback: True om datorns egen luacheck används så länge}."""
    if getattr(sys, "frozen", False) or has_lupa():
        return {}
    return {"command": pip_command("lupa"), "fallback": bool(shutil.which("luacheck"))}


def too_long(argv):
    """True om kommandoraden blir för lång för Windows."""
    return windows() and len(subprocess.list2cmdline([str(a) for a in argv])) > WIN_MAX


def kill(p):
    """Stoppar programmet – på Windows hela trädet (det som programmet startat)."""
    if p is None or p.poll() is not None:
        return
    if windows():
        r = subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True,
                           creationflags=CREATE_NO_WINDOW)
        if r.returncode == 0:
            return
    p.terminate()
