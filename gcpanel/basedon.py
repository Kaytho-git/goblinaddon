"""Add-on to someone else's addon (the registry's builds_on): an addon of one's own that builds on another (the original)
and only reads it – the original is never changed.

- The AI may read the original via a copy of its code in state/reference/<original>/ (add_dirs for all three
  CLIs). The original in AddOns never gets a write path, whichever AI runs – whatever the AI would change in
  the copy is thrown away when it is reread.
- The copy is also "the last checked version": when the original in AddOns is updated (the toc version or the files
  change) state() shows it, diff_text() gives what changed in the code and prompt() asks the AI to check that what
  the add-on uses (functions, tables, frames, events) still exists. Then the copy is reread (snapshot).
"""
import difflib
import hashlib
import json
import os
import re
import shutil

from . import detect, setup, toc
from .i18n import t as tr

DIR = os.path.join(setup.STATE_DIR, "reference")
CODE = (".lua", ".xml", ".toc")
MAX_BYTES = 40 * 1024 * 1024
SKIP = re.compile(r"(?i)^(\.git|\.github|media|textures?|sounds?|fonts?|art|images?)$")


def ref_dir(base):
    return os.path.join(DIR, re.sub(r"[^\w.-]", "_", base))


def installed(addons_dir, base):
    p = os.path.join(addons_dir or "", base)
    return p if base and os.path.isdir(p) else None


def _files(path):
    out, total = [], 0
    for root, dirs, files in os.walk(path):
        dirs[:] = sorted(d for d in dirs if not SKIP.match(d))
        for f in sorted(files):
            if f.lower().endswith(CODE):
                full = os.path.join(root, f)
                try:
                    size = os.path.getsize(full)
                except OSError:
                    continue
                total += size
                if total > MAX_BYTES:
                    return out
                out.append((os.path.relpath(full, path).replace(os.sep, "/"), size))
    return out


def version_of(path):
    """## Version in the original's toc (the one named like the folder), or ""."""
    name = os.path.basename(path.rstrip("/\\")).lower()
    try:
        tocs = sorted(f for f in os.listdir(path) if f.lower().endswith(".toc"))
    except OSError:
        return ""
    for t in sorted(tocs, key=lambda f: detect.toc_base(f).lower() != name):
        try:
            v = toc.parse_version(toc.read(os.path.join(path, t)))
        except OSError:
            continue
        if v:
            return v
    return ""


def signature(path):
    """Changes when the original's code changes (the files' names and sizes)."""
    h = hashlib.sha1()
    for rel, size in _files(path):
        h.update(f"{rel}\0{size}\n".encode("utf-8"))
    return h.hexdigest()


def _meta(base):
    try:
        with open(os.path.join(ref_dir(base), ".goblinaddon.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def snapshot(addons_dir, base):
    """The copy of the original's code (reread completely). Returns the folder, or None if the original does not exist."""
    src = installed(addons_dir, base)
    if not src:
        return None
    dst = ref_dir(base)
    tmp = dst + ".tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    for rel, _ in _files(src):
        target = os.path.join(tmp, *rel.split("/"))
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copyfile(os.path.join(src, *rel.split("/")), target)
    os.makedirs(tmp, exist_ok=True)
    with open(os.path.join(tmp, ".goblinaddon.json"), "w", encoding="utf-8") as f:
        json.dump({"version": version_of(src), "signature": signature(src)}, f)
    with open(os.path.join(tmp, "README-GOBLINADDON.txt"), "w", encoding="utf-8") as f:
        f.write(f"A read-only copy of {base}'s code, made by GoblinAddon for the AI to read. "
                f"Changes here are thrown away; the real {base} in AddOns is never changed.\n")
    shutil.rmtree(dst, ignore_errors=True)
    os.replace(tmp, dst)
    return dst


def state(addons_dir, addon):
    """{base, installed, now, seen, changed} for an add-on, or None. The first time the copy is made (silently)."""
    base = addon.builds_on
    if not base:
        return None
    src = installed(addons_dir, base)
    if not src:
        return {"base": base, "installed": False, "now": "", "seen": "", "changed": False}
    meta = _meta(base)
    if meta is None:
        snapshot(addons_dir, base)
        meta = _meta(base) or {}
    now = version_of(src)
    changed = signature(src) != meta.get("signature")
    return {"base": base, "installed": True, "now": now, "seen": meta.get("version") or "", "changed": changed}


def diff_text(addons_dir, base, limit=14000):
    """What changed in the original's code since the copy: the files, and a unified diff (truncated)."""
    src, ref = installed(addons_dir, base), ref_dir(base)
    if not src:
        return ""
    new = dict(_files(src))
    old = {rel: size for rel, size in _files(ref) if not rel.startswith(".goblinaddon")}
    added = sorted(set(new) - set(old))
    removed = sorted(set(old) - set(new))
    parts = []
    if added:
        parts.append("New files: " + ", ".join(added[:40]))
    if removed:
        parts.append("Removed files: " + ", ".join(removed[:40]))
    body = []
    for rel in sorted(set(new) & set(old)):
        try:
            with open(os.path.join(ref, *rel.split("/")), encoding="utf-8", errors="replace") as f:
                a = f.read().splitlines()
            with open(os.path.join(src, *rel.split("/")), encoding="utf-8", errors="replace") as f:
                b = f.read().splitlines()
        except OSError:
            continue
        if a != b:
            body += list(difflib.unified_diff(a, b, f"old/{rel}", f"new/{rel}", n=1, lineterm=""))
    text = "\n".join(parts + body)
    return text if len(text) <= limit else text[:limit] + "\n… (cut – read the new files in the copy for the rest)"


def prompt(addon, base, st, diff):
    head = tr("{base} was updated ({old} → {new}). {name} builds on it. Check that what {name} uses from {base} – functions, tables, frames, events, callbacks – still exists and works the same way, and fix {name} if needed. Never change {base}. The new code of {base} is in {path}. What changed:",  # noqa: E501
              base=base, old=st.get("seen") or "?", new=st.get("now") or "?", name=addon.name, path=ref_dir(base))
    return head + "\n\n" + (diff or "(no code changes found – only the version)")


def note(addon):
    """The first message in a new session: where the original is and the rules (all three AIs)."""
    base = addon.builds_on
    return (f"[{addon.name} is an add-on to {base}, which someone else wrote. A read-only copy of {base}'s code is in "
            f"{ref_dir(base)} – read it to find what {base} offers: its public API, callbacks, events, global tables "
            f"and frames first, otherwise hooksecurefunc and your own frames on top. Never change {base} or "
            f"overwrite its functions or globals (taint, and it breaks when {base} updates), and do not copy large "
            f"parts of its code into {addon.name} (its license applies).]\n\n")


def rules_md(base, optional):
    """The section in AGENTS.md for a new add-on."""
    dep = "## OptionalDeps" if optional else "## Dependencies"
    return f"""
## Builds on {base}
This is an add-on to **{base}**, which someone else wrote ({dep} in the toc). GoblinAddon gives the AI a
read-only copy of {base}'s code; read it, never change it.
- Use what {base} offers first: its public API, callbacks, events, global tables and frames. Otherwise
  `hooksecurefunc` and your own frames on top. Never overwrite {base}'s functions or globals (taint, and it
  breaks when {base} updates).
- Do not copy large parts of {base}'s code into this addon – its license applies.
- When {base} updates, GoblinAddon shows what changed in its code; check that what this addon uses still exists.
"""
