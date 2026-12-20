"""The menu entry: GoblinAddon in the program menu, created by the program itself with the paths where it actually is
(formerly a .desktop file in the repo with a hard-coded path to one particular computer).

- Linux: ~/.local/share/applications/goblinaddon.desktop – both prebuilt and from source.
  The file name = app.setDesktopFileName("goblinaddon"), so the window belongs with the entry (icon in the taskbar).
- Windows (prebuilt): GoblinAddon.lnk in the Start menu (%APPDATA%\\Microsoft\\Windows\\Start Menu\\Programs).
- Mac: nothing – GoblinAddon.app is dragged to Applications, like every Mac program.
Written only when it is missing, points to this program with other details, or points to a program that no longer
exists (moved or removed) – never taken from another GoblinAddon that still exists (e.g. a prebuilt one downloaded
to try, next to the one from source: the last one started must not win). In a thread at start. Not in test mode.
"""
import os
import subprocess
import sys

from . import proc, setup

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ICON = os.path.join(HERE, "icons", "goblinaddon.png")
NAME = "GoblinAddon"
COMMENT = "Make and manage your own WoW addons"


def _frozen():
    return bool(getattr(sys, "frozen", False))


def command():
    """(argv, work folder) that start exactly this program."""
    if _frozen():
        return [sys.executable], os.path.dirname(sys.executable)
    return [sys.executable, os.path.join(HERE, "goblinaddon.py")], HERE


def _quote(arg):
    """The Desktop Entry spec: quotes around arguments, \\ " ` $ escaped."""
    for ch in ("\\", '"', "`", "$"):
        arg = arg.replace(ch, "\\" + ch)
    return f'"{arg}"'


def desktop_entry():
    argv, cwd = command()
    return "\n".join([
        "[Desktop Entry]",
        "Type=Application",
        f"Name={NAME}",
        f"Comment={COMMENT}",
        "Exec=" + " ".join(_quote(a) for a in argv),
        f"Path={cwd}",
        f"Icon={ICON}",
        "StartupWMClass=goblinaddon",
        "Terminal=false",
        "Categories=Development;",
        "",
    ])


def _unquote(arg):
    if len(arg) >= 2 and arg[0] == arg[-1] == '"':
        arg = arg[1:-1]
        for ch in ("$", "`", '"', "\\"):
            arg = arg.replace("\\" + ch, ch)
    return arg


def _exec_target(text):
    """The program a .desktop entry starts: goblinaddon.py from source, else the program itself. "" if none."""
    for line in text.splitlines():
        if line.startswith("Exec="):
            import shlex  # noqa: PLC0415
            try:
                argv = [_unquote(a) if a.startswith('"') else a for a in shlex.split(line[5:], posix=False)]
            except ValueError:
                return ""
            script = [a for a in argv if a.endswith("goblinaddon.py")]
            return script[0] if script else (argv[0] if argv else "")
    return ""


def _ours():
    argv, _ = command()
    return argv[-1]


def _taken(target):
    """True if the entry belongs to another GoblinAddon that still exists – then it is left alone."""
    if not target:
        return False
    same = os.path.normcase(os.path.realpath(target)) == os.path.normcase(os.path.realpath(_ours()))
    return not same and os.path.exists(target)


def linux_path():
    base = os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local", "share")
    return os.path.join(base, "applications", "goblinaddon.desktop")


def windows_path():
    base = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Roaming")
    return os.path.join(base, "Microsoft", "Windows", "Start Menu", "Programs", f"{NAME}.lnk")


def _ps_str(s):
    return "'" + s.replace("'", "''") + "'"


def ensure():
    """Creates/corrects the menu entry. Returns the path written, or None (already right, Mac, test mode …)."""
    if setup.TEST_DIR:
        return None
    if sys.platform.startswith("linux"):
        path, text = linux_path(), desktop_entry()
        try:
            with open(path, encoding="utf-8") as f:
                old = f.read()
            if old == text or _taken(_exec_target(old)):
                return None
        except OSError:
            pass
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
        os.chmod(tmp, 0o755)
        os.replace(tmp, path)
        return path
    if sys.platform == "win32" and _frozen():
        path = windows_path()
        marker = os.path.join(setup.STATE_DIR, "shortcut.txt")   # which program the shortcut points to
        try:
            with open(marker, encoding="utf-8") as f:
                old = f.read()
            if os.path.isfile(path) and (old == sys.executable or _taken(old)):
                return None
        except OSError:
            pass
        argv, cwd = command()
        script = (f"$s = (New-Object -ComObject WScript.Shell).CreateShortcut({_ps_str(path)}); "
                  f"$s.TargetPath = {_ps_str(argv[0])}; $s.WorkingDirectory = {_ps_str(cwd)}; "
                  f"$s.Description = {_ps_str(COMMENT)}; $s.Save()")
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                           capture_output=True, timeout=30, **proc.kwargs())
        if r.returncode != 0:
            return None
        os.makedirs(setup.STATE_DIR, exist_ok=True)
        with open(marker, "w", encoding="utf-8") as f:
            f.write(sys.executable)
        return path
    return None


def ensure_quietly():
    """For the thread at start: an error here must never stop the program."""
    try:
        return ensure()
    except (OSError, subprocess.SubprocessError):
        return None
