"""Menyposten: GoblinAddon i programmenyn, skapad av programmet själv med sökvägarna där det faktiskt ligger
(förut en .desktop-fil i repot med en hårdkodad sökväg till en viss dator).

- Linux: ~/.local/share/applications/goblinaddon.desktop – både färdigbyggt och från källkoden.
  Filnamnet = app.setDesktopFileName("goblinaddon"), så fönstret hör ihop med posten (ikon i aktivitetsfältet).
- Windows (färdigbyggt): GoblinAddon.lnk i Start-menyn (%APPDATA%\\Microsoft\\Windows\\Start Menu\\Programs).
- Mac: inget – GoblinAddon.app dras till Program, som alla Mac-program.
Skrivs bara när den saknas eller pekar fel (programmet har flyttats), i en tråd vid start. Inte i testläget.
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
    """(argv, arbetsmapp) som startar just det här programmet."""
    if _frozen():
        return [sys.executable], os.path.dirname(sys.executable)
    return [sys.executable, os.path.join(HERE, "goblinaddon.py")], HERE


def _quote(arg):
    """Desktop Entry-specen: citattecken runt argument, \\ " ` $ escapas."""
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


def linux_path():
    base = os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local", "share")
    return os.path.join(base, "applications", "goblinaddon.desktop")


def windows_path():
    base = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Roaming")
    return os.path.join(base, "Microsoft", "Windows", "Start Menu", "Programs", f"{NAME}.lnk")


def _ps_str(s):
    return "'" + s.replace("'", "''") + "'"


def ensure():
    """Skapar/rättar menyposten. Returnerar sökvägen som skrevs, eller None (redan rätt, Mac, testläget …)."""
    if setup.TEST_DIR:
        return None
    if sys.platform.startswith("linux"):
        path, text = linux_path(), desktop_entry()
        try:
            with open(path, encoding="utf-8") as f:
                if f.read() == text:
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
        marker = os.path.join(setup.STATE_DIR, "shortcut.txt")   # vilket program genvägen pekar på
        try:
            with open(marker, encoding="utf-8") as f:
                if f.read() == sys.executable and os.path.isfile(path):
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
    """För tråden vid start: ett fel här får aldrig stoppa programmet."""
    try:
        return ensure()
    except (OSError, subprocess.SubprocessError):
        return None
