"""The watch on the game's build (.build.info, written by Battle.net on update).

Backend checks the file's stamp every 3 s (the same timer as BugSack). New build → the window rereads
the WoW line and the toc state, and the API check (apicheck.py) runs. If any addon lacks the new Interface number, or
any is affected by API changes, a desktop notification comes, once per number (`state/build.json`
{"notified": 120107}), also if the patch came while the window was closed. Click on the notification → the window to the front
(activation token via XDG_ACTIVATION_TOKEN, Wayland) and the patch box opens.
Linux: notify-send. Windows and Mac (or Linux without notify-send): notify() returns False and backend shows the notification
with Qt (QSystemTrayIcon – a Windows notification / Notification Center on Mac).
"""
import json
import os
import shutil
import subprocess
import sys
import threading

from . import i18n, setup

STATE = os.path.join(setup.STATE_DIR, "build.json")
ICON = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "icons",
                    "goblinaddon.png")


def stamp(wow_root):
    """(mtime, size) for .build.info, or None."""
    try:
        st = os.stat(os.path.join(wow_root, ".build.info"))
    except (OSError, TypeError):
        return None
    return st.st_mtime_ns, st.st_size


def notified():
    try:
        with open(STATE, encoding="utf-8") as f:
            return json.load(f).get("notified")
    except (OSError, ValueError):
        return None


def set_notified(interface):
    os.makedirs(setup.STATE_DIR, exist_ok=True)
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump({"notified": interface}, f)


def message(version, interface, lacking, affected=0):
    """(title, text) for the notification and the window."""
    ver = ".".join((version or "").split(".")[:3])
    parts = []
    if lacking:
        parts.append(i18n.t("{n} addons lack Interface {interface}", n=lacking, interface=interface))
    if affected:
        parts.append(i18n.t("{n} affected by API changes", n=affected))
    return i18n.t("WoW updated to {ver}", ver=ver), " · ".join(parts)


def should_notify(interface, lacking, affected=0):
    """Once per Interface number. The very first start (nothing saved) only if a toc is missing it –
    otherwise it would be old errors from before the watch existed, not the patch."""
    if not interface:
        return False
    last = notified()
    if interface == last:
        return False
    return bool(lacking) if last is None else bool(lacking or affected)


def can_notify_send():
    return sys.platform.startswith("linux") and bool(shutil.which("notify-send"))


_open = []   # the notify-send processes waiting for a click


def close_notifications():
    """At quit: close the notifications still waiting. Left open, a click on one could start a new GoblinAddon
    (the desktop opens the app by its entry when the one that sent it is gone)."""
    for p in list(_open):
        if p.poll() is None:
            try:
                p.terminate()
            except OSError:
                pass
    _open.clear()


def notify(title, body, on_open=None):
    """Desktop notification (notify-send) in a thread. Click → on_open(activation token) from that thread.
    False = notify-send does not exist (Windows, Mac): backend shows the notification with Qt instead."""
    if not can_notify_send():
        return False

    def work():
        r, w = os.pipe()
        try:
            p = subprocess.Popen(["notify-send", "-a", "GoblinAddon", "-i", ICON,
                                  "-A", "default=" + i18n.t("Open"), "-A", "open=" + i18n.t("Show the patch"),
                                  f"--activation-token-fd={w}", title, body],
                                 stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, pass_fds=(w,), text=True)
        except OSError:
            os.close(r)
            os.close(w)
            return
        os.close(w)
        _open.append(p)
        out, _ = p.communicate()
        if p in _open:
            _open.remove(p)
        token = os.read(r, 4096).decode(errors="replace").strip()
        os.close(r)
        if out.strip() in ("default", "open") and on_open:
            on_open(token)
    threading.Thread(target=work, daemon=True).start()
    return True
