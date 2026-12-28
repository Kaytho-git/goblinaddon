"""Go to file / go to function (Dec 2026): what QuickOpen.qml lists – Ctrl+P, Ctrl+Shift+O and Ctrl+T in the editor.

Only reads. The functions come from symbols.table (the same as the suggestions), named as in the open file.
"""
import os

from . import symbols

MAX_FILES = 5000
NOT_TEXT = {".tga", ".blp", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".mp3", ".ogg", ".wav", ".ttf", ".otf", ".zip", ".m2"}


def files(workdir):
    """The files that can be opened, the addon's own first, libraries and the like last."""
    own, rest = [], []
    for root, dirs, names in os.walk(workdir):
        dirs[:] = sorted(d for d in dirs if d != ".git")
        rel = os.path.relpath(root, workdir).replace(os.sep, "/")
        parts = [] if rel == "." else rel.split("/")
        other = any(x.lower() in symbols.NOT_OWN or x.startswith(".") for x in parts)
        for n in sorted(names, key=str.lower):
            if os.path.splitext(n)[1].lower() not in NOT_TEXT:
                (rest if other or n.startswith(".") else own).append("/".join([*parts, n]))
        if len(own) + len(rest) >= MAX_FILES:
            break
    return (own + rest)[:MAX_FILES]


def show_base(base, names):
    """The table as it is named in the open file (like symShowBase in editor/index.html)."""
    best = max((k for k, v in names.items() if base == v or base.startswith(v + ".")), key=lambda k: len(names[k]), default="")
    if best:
        return best + base[len(names[best]):]
    if "#" in base:
        return base.split("#", 1)[1]
    for start, name in (("@ns", "ns"), ("@ace:*", "addon"), ("@ace:", "")):
        if base.startswith(start):
            return name + base[len(start):]
    return base


def items(addon, rel="", text=""):
    """{files: [path], symbols: [[name, parameters, file, line, is a function]]} – the open file's in line order first."""
    d = symbols.table(addon, rel, text)
    out = []
    for kind, base, sep, name, params, line, _, _, file in d["s"]:
        label = (show_base(base, d["names"]) + (sep or ".") if base else "") + name
        out.append([label, params, file, line, kind in ("f", "lf")])
    out.sort(key=lambda s: (s[2] != rel, s[2].lower(), s[3]))
    return {"files": files(addon.workdir), "symbols": out}
