"""Bevakningen av spelets build (.build.info, skrivs av Battle.net vid uppdatering).

Backend kollar filens stämpel var 3:e s (samma timer som BugSack). Ny build → fönstret läser om
WoW-raden och toc-läget, och API-kollen (apicheck.py) körs. Saknar någon addon det nya Interface-numret, eller
berörs någon av API-ändringar, kommer en skrivbordsnotis, en gång per nummer (`state/build.json`
{"notified": 120107}), också om patchen kom medan fönstret var stängt. Klick på notisen → fönstret fram
(aktiveringstoken via XDG_ACTIVATION_TOKEN, Wayland) och patchrutan öppnas.
Linux: notify-send. Windows och Mac (eller Linux utan notify-send): notify() ger False och backend visar notisen
med Qt (QSystemTrayIcon – en Windows-notis / Notiscenter på Mac).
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
    """(mtime, storlek) för .build.info, eller None."""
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
    """(rubrik, text) för notisen och fönstret."""
    ver = ".".join((version or "").split(".")[:3])
    parts = []
    if lacking:
        parts.append(i18n.t("{n} addons lack Interface {interface}", n=lacking, interface=interface))
    if affected:
        parts.append(i18n.t("{n} affected by API changes", n=affected))
    return i18n.t("WoW updated to {ver}", ver=ver), " · ".join(parts)


def should_notify(interface, lacking, affected=0):
    """En gång per Interface-nummer. Allra första starten (inget sparat) bara om toc saknas –
    annars vore det gamla fel från innan bevakningen fanns, inte patchen."""
    if not interface:
        return False
    last = notified()
    if interface == last:
        return False
    return bool(lacking) if last is None else bool(lacking or affected)


def can_notify_send():
    return sys.platform.startswith("linux") and bool(shutil.which("notify-send"))


def notify(title, body, on_open=None):
    """Skrivbordsnotis (notify-send) i en tråd. Klick → on_open(aktiveringstoken) från den tråden.
    False = notify-send finns inte (Windows, Mac): backend visar notisen med Qt i stället."""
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
        out, _ = p.communicate()
        token = os.read(r, 4096).decode(errors="replace").strip()
        os.close(r)
        if out.strip() in ("default", "open") and on_open:
            on_open(token)
    threading.Thread(target=work, daemon=True).start()
    return True
