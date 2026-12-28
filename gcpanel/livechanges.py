"""The Changes panel beside the chat: what is not committed yet, file by file – the same files as Push takes along.
Read from git, not from the AI's own messages: works the same for every AI and also catches changes made by commands.
Only reads (and takes no lock: the AI may be running git at the same time)."""
import os

from . import gitinfo, popdata
from .i18n import t as tr

EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"   # git's empty tree: a repo without commits
MAX_FILE = 800        # lines shown per file
MAX_TOTAL = 4000      # and in all; the files after that only get their heading
MAX_BYTES = 2_000_000  # a new file larger than this is not read


def _parse(text):
    """`git diff` → [{path, state, add, del, binary, lines}]."""
    res, f, header = [], None, False
    for line in text.split("\n"):
        if line.startswith("diff --git "):
            rest = line[len("diff --git a/"):]   # "X b/X" – without renames both names are the same
            f = {"path": rest[:(len(rest) - 3) // 2], "state": "", "add": 0, "del": 0, "binary": False, "lines": []}
            res.append(f)
            header = True
        elif f is None:
            continue
        elif header and not line.startswith("@@"):
            # only here: in the hunks "--- x" is a removed Lua comment
            if line.startswith("new file"):
                f["state"] = "new"
            elif line.startswith("deleted file"):
                f["state"] = "deleted"
            elif line.startswith("Binary files"):
                f["binary"] = True
        elif line:
            header = False
            f["add"] += line[0] == "+"
            f["del"] += line[0] == "-"
            f["lines"].append(line.rstrip("\r"))
    return res


def _new_file(addon, path):
    """An untracked file as if all of it was added (git diff leaves those out)."""
    f = {"path": path, "state": "new", "add": 0, "del": 0, "binary": False, "lines": []}
    full = addon.path(path)
    try:
        if os.path.islink(full) or not os.path.isfile(full) or os.path.getsize(full) > MAX_BYTES:
            f["binary"] = True
            return f
        with open(full, "rb") as fh:
            data = fh.read()
    except OSError:   # gone again since git listed it
        return None
    if b"\0" in data:
        f["binary"] = True
        return f
    lines = data.decode("utf-8", "replace").split("\n")
    if lines[-1] == "":
        lines.pop()
    f["lines"] = ["+" + x.rstrip("\r") for x in lines]
    f["add"] = len(lines)
    return f


def files(addon):
    """[{path, state: ""|new|deleted, add, del, binary, html}], sorted by name."""
    base = "HEAD" if gitinfo.git(addon, "rev-parse", "-q", "--verify", "HEAD").returncode == 0 else EMPTY_TREE
    r = gitinfo.git(addon, "--no-optional-locks", "diff", "--no-color", "--no-ext-diff", "--no-renames",
                    "--src-prefix=a/", "--dst-prefix=b/", "-U3", base)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip() or "git diff")
    found = _parse(r.stdout)
    known = {f["path"] for f in found}
    found += [f for f in (_new_file(addon, p) for p in gitinfo.dirty(addon)[1] if p not in known) if f]
    found.sort(key=lambda f: f["path"].lower())
    left = MAX_TOTAL
    for f in found:
        lines = f.pop("lines")
        show = lines[:min(MAX_FILE, left)]
        left -= len(show)
        more = len(lines) - len(show)
        f["html"] = popdata.hunks_html(show, tr("… and {n} more lines", n=more) if more else "")
    return found
