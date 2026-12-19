"""Addonens egen ikon (toc:ns IconTexture) som en liten PNG i state/icons/, för menyn och översikten.
Ikoner inne i spelet (Interface\\Icons\\…) finns inte som filer – då ritar fönstret ett monogram."""
import os
import re

from .registry import STATE_DIR

ICON_DIR = os.path.join(STATE_DIR, "icons")
EXTS = (".tga", ".png", ".jpg", ".jpeg", ".blp")


def source(addon):
    """Bildfilen som toc:n pekar på, eller None."""
    for rel in addon.toc:
        try:
            with open(addon.path(rel), encoding="utf-8", errors="replace") as f:
                m = re.search(r"^##\s*IconTexture:\s*(.+?)\s*$", f.read(), re.M)
        except OSError:
            continue
        if not m:
            continue
        parts = m.group(1).replace("\\", "/").split("/")
        if len(parts) < 4 or parts[0].lower() != "interface" or parts[1].lower() != "addons":
            return None
        folder, rest = parts[2], "/".join(parts[3:])
        toc_dir = os.path.dirname(addon.path(rel))
        for base in (os.path.join(toc_dir, rest), os.path.join(addon.workdir, rest),
                     os.path.join(addon.workdir, folder, rest)):
            for p in ([base] if base.lower().endswith(EXTS) else [base + e for e in EXTS]):
                if os.path.isfile(p):
                    return p
        return None
    return None


def png(addon, size=64):
    """Sökvägen till en cachad PNG (gjord om källan är nyare), eller "". Qt läser TGA; BLP kan inte läsas."""
    src = source(addon)
    if not src or src.lower().endswith(".blp"):
        return ""
    out = os.path.join(ICON_DIR, f"{addon.name}.png")
    try:
        if os.path.isfile(out) and os.path.getmtime(out) >= os.path.getmtime(src):
            return out
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QImage
        img = QImage(src)
        if img.isNull():
            return ""
        os.makedirs(ICON_DIR, exist_ok=True)
        img.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation).save(out)
        return out
    except OSError:
        return ""
