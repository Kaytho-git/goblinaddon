"""Pictures pasted into the chat (Dec 2026): Ctrl+V in the chat's input with a picture on the clipboard (a screenshot,
or picture files copied in the file manager) saves it in state/attachments/ and attaches it to the next message.
The AI gets the path in the message and the folder as readable (--add-dir); all three CLIs read pictures with their
own tool (Claude: Read, Codex: view_image, Gemini: read_file). Text on the clipboard is pasted as usual.

Ctrl+V is caught by an event filter on the application: the input is a TextInput in qml/Goblin (not changed there),
recognised by its objectName "chatInput".
"""
import json
import os
import shutil
import time

from PySide6.QtCore import QEvent, QObject, QUrl, Signal
from PySide6.QtGui import QGuiApplication, QKeySequence

from . import setup

DIR = os.path.join(setup.STATE_DIR, "attachments")
EXTS = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp")
KEEP_DAYS = 14
INPUT_NAME = "chatInput"


def _new_path(ext=".png"):
    os.makedirs(DIR, exist_ok=True)
    base = time.strftime("%Y%m%d-%H%M%S")
    path = os.path.join(DIR, base + ext)
    n = 1
    while os.path.exists(path):
        n += 1
        path = os.path.join(DIR, f"{base}-{n}{ext}")
    return path


def from_clipboard(clipboard=None):
    """The pictures on the clipboard, saved/copied into DIR: [path, …]. [] = no picture (paste the text instead)."""
    cb = clipboard or QGuiApplication.clipboard()
    mime = cb.mimeData()
    if mime is None:
        return []
    out = []
    if mime.hasUrls():   # picture files copied in the file manager
        for url in mime.urls():
            src = url.toLocalFile()
            if src and src.lower().endswith(EXTS) and os.path.isfile(src):
                dest = _new_path(os.path.splitext(src)[1].lower())
                shutil.copyfile(src, dest)
                out.append(dest)
        if out:
            return out
    if mime.hasImage():   # a screenshot
        img = cb.image()
        if not img.isNull():
            path = _new_path()
            if img.save(path, "PNG"):
                out.append(path)
    return out


def items(paths):
    """For QML: [{path, url, name}]."""
    return [{"path": p, "url": QUrl.fromLocalFile(p).toString(), "name": os.path.basename(p)} for p in paths]


def note(paths):
    """The lines added to the message for the AI."""
    if not paths:
        return ""
    lines = "\n".join(f"- {p}" for p in paths)
    return ("\n\nAttached screenshot(s) – open each with your tool for reading files (it shows pictures):\n" + lines)


def shown(text, paths):
    """The user's line in the chat: the text and the pictures' names."""
    names = "\n".join(f"[{os.path.basename(p)}]" for p in paths)
    return (text + ("\n" if text and names else "") + names).strip()


def cleanup(days=KEEP_DAYS):
    """Removes attachments older than `days` (at start)."""
    try:
        names = os.listdir(DIR)
    except OSError:
        return
    limit = time.time() - days * 86400
    for n in names:
        p = os.path.join(DIR, n)
        try:
            if os.path.isfile(p) and os.path.getmtime(p) < limit:
                os.remove(p)
        except OSError:
            pass


class Filter(QObject):
    """Ctrl+V (the system's Paste key) in the chat input with a picture on the clipboard → pasted(json items).
    The key is then used up; with no picture the input pastes the text as usual."""
    pasted = Signal(str)

    def eventFilter(self, obj, ev):  # noqa: N802 – Qt's name
        if ev.type() != QEvent.Type.KeyPress or not ev.matches(QKeySequence.StandardKey.Paste):
            return False
        focus = getattr(obj, "activeFocusItem", None)
        item = focus() if callable(focus) else None
        if item is None or item.objectName() != INPUT_NAME:
            return False
        try:
            paths = from_clipboard()
        except OSError:
            paths = []
        if not paths:
            return False
        self.pasted.emit(json.dumps(items(paths), ensure_ascii=False))
        return True
