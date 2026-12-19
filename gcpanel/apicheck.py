"""The API check at a new patch: what disappeared from WoW's API and which addons are affected (only reads).

Uses GoblinAddon's own copy of WoW's API (wowapi.py, state/wowapi/index.json):
- At a patch the index is fetched anew (`wowapi.ensure(…, force=True)`). The names (functions, events) are saved per
  Interface number in `state/api/<N>.json`.
- Removed = names in the previous number's snapshot that do not exist now. Each addon is grepped for them.
- Per addon (one folder per toc file, not libs/tests/…): apicalls.check on each .lua – errors = certain (ERROR), warnings =
  uncertain (MAYBE) – and syntax errors (luacheck, the file does not load at all) as certain.
The result is saved in `state/apicheck.json` and shown in the patch box; Claude only gets the addons affected.
The sources are often updated a day or two after the patch: no changes right after = "check again later".
"""
import glob
import json
import os
import re
import subprocess
import time

from . import apicalls, proc, setup, wowapi
from .i18n import t as tr

SNAP_DIR = os.path.join(setup.STATE_DIR, "api")
RESULT = os.path.join(setup.STATE_DIR, "apicheck.json")
KEEP_SNAPS = 4
NOT_LOADED = {"libs", "tests", "test", "spec", "tools"}   # folders the game does not load (or others' code)
MAX_LISTED = 40   # this many removed names are kept for display
MAX_FINDINGS = 20  # per addon and kind (certain/uncertain)


def available():
    """The check can always run: the index is fetched when needed (own copy, wowapi.py)."""
    return True


def load():
    try:
        with open(RESULT, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _save(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    os.replace(tmp, path)


# ── the snapshots per Interface number ──
def _snap_path(interface):
    return os.path.join(SNAP_DIR, f"{interface}.json")


def _snapshot(data):
    return {"fetched": data.get("fetched", 0),
            "functions": sorted(set(data.get("globals", [])) | set(data.get("namespaced", []))),
            "events": sorted(data.get("event_names", []))}


def _previous(interface):
    """The snapshot for the nearest lower number, or (None, None)."""
    nums = []
    for p in glob.glob(os.path.join(SNAP_DIR, "*.json")):
        try:
            n = int(os.path.basename(p)[:-5])
        except ValueError:
            continue
        if n < interface:
            nums.append(n)
    if not nums:
        return None, None
    n = max(nums)
    with open(_snap_path(n), encoding="utf-8") as f:
        return n, json.load(f)


def _prune():
    paths = sorted(glob.glob(os.path.join(SNAP_DIR, "*.json")))
    for p in paths[:-KEEP_SNAPS]:
        os.remove(p)


# ── addonsen ──
def _folders(addon):
    """One folder per toc file (GoblincakesUI has two)."""
    out = []
    for rel in addon.toc:
        d = os.path.dirname(addon.path(rel)) or addon.workdir
        if d not in out and os.path.isdir(d):
            out.append(d)
    return out


def _lua_files(folder):
    for root, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if d != ".git" and d.lower() not in NOT_LOADED]
        for f in files:
            if f.endswith(".lua"):
                yield os.path.join(root, f)


def _uses(folders, removed):
    """{name: "file:line"} for removed names the addon's code uses (the first place)."""
    if not removed:
        return {}
    rx = re.compile(r"(?<![\w.:])(" + "|".join(re.escape(n) for n in sorted(removed, key=len, reverse=True)) + r")(?![\w])")
    found = {}
    for folder in folders:
        for path in _lua_files(folder):
            try:
                with open(path, encoding="utf-8", errors="replace") as f:
                    for i, line in enumerate(f, 1):
                        code = line.split("--", 1)[0]
                        for m in rx.finditer(code):
                            found.setdefault(m.group(1), f"{os.path.relpath(path, folder)}:{i}")
            except OSError:
                pass
    return found


def _syntax_errors(folder):
    """[(file, line, text)] for files that do not load at all (luacheck, syntax errors only)."""
    try:
        r = subprocess.run([*proc.luacheck_argv(), ".", "--no-config", "--only", "0", "--formatter", "plain", "--codes"],
                           cwd=folder, capture_output=True, timeout=120, **proc.kwargs())
    except (OSError, subprocess.TimeoutExpired):
        return []
    out = []
    for row in r.stdout.splitlines():
        m = re.match(r"(?:\./)?(.+?):(\d+):\d+: \(E\d+\) (.*)$", row)
        if m and not set(m.group(1).lower().split("/")[:-1]) & NOT_LOADED:
            out.append((m.group(1), int(m.group(2)), m.group(3)))
    return out


def check_addon(addon, addons_dir):
    """(certain, uncertain) lines for an addon: "Folder/file.lua line N: text" (the folder only when there are several toc files; in
    the window's language – goes both to the patch box and to Claude)."""
    folders = _folders(addon)
    sure, maybe = [], []
    for d in folders:
        prefix = os.path.basename(d) + "/" if len(folders) > 1 else ""
        for f, line, text in _syntax_errors(d):
            if len(sure) < MAX_FINDINGS:
                sure.append(tr("{file} line {line}: {msg}", file=prefix + f, line=line,
                               msg=tr("Lua error – {err}. The file is not loaded at all in the game.", err=text)))
        for path in sorted(_lua_files(d)):
            rel_addon = os.path.relpath(path, addon.workdir)
            try:
                with open(path, encoding="utf-8", errors="replace") as f:
                    text = f.read()
            except OSError:
                continue
            for p in apicalls.check(addon, rel_addon, text, addons_dir):
                bucket = sure if p["severity"] == "error" else maybe
                if len(bucket) < MAX_FINDINGS:
                    bucket.append(tr("{file} line {line}: {msg}", file=prefix + os.path.relpath(path, d),
                                     line=p["line"], msg=p["message"]))
    return sure, maybe


def run(addons, interface, fetch=True, addons_dir=None):
    """The whole check (takes time: runs in a thread). Saves and returns the result. fetch = fetch the index now (patch)."""
    res = {"interface": interface, "time": int(time.time()), "error": "", "previous": None,
           "removed": {"functions": [], "events": []}, "removed_count": 0, "added_count": 0, "addons": {}}
    r = wowapi.ensure(interface, force=fetch)
    if r not in ("", "fetched"):
        res["error"] = r   # no network: check against the index that exists
    data = wowapi.load()
    if not data:
        res["error"] = res["error"] or "no API index"
        _save(RESULT, res)
        return res
    snap = _snapshot(data)
    res["sources"] = snap["fetched"]
    _save(_snap_path(interface), snap)
    prev_n, prev = _previous(interface)
    removed = set()
    if prev:
        res["previous"] = prev_n
        for k in ("functions", "events"):
            gone = sorted(set(prev[k]) - set(snap[k]))
            removed |= set(gone)
            res["removed"][k] = gone[:MAX_LISTED]
            res["removed_count"] += len(gone)
            res["added_count"] += len(set(snap[k]) - set(prev[k]))
    _prune()
    for a in addons:
        try:
            sure, maybe = check_addon(a, addons_dir)
        except Exception as e:  # noqa: BLE001 – an addon that cannot be read does not stop the others
            sure, maybe = [str(e)[:200]], []
        res["addons"][a.name] = {"uses": _uses(_folders(a), removed), "sure": sure, "maybe": maybe}
    _save(RESULT, res)
    return res


def affected(res):
    """Addons affected: use something removed or have certain errors against the game."""
    if not res:
        return []
    return [n for n, r in res.get("addons", {}).items() if r.get("uses") or r.get("sure")]


def task_lines(res, name):
    """The findings for an addon as text for Claude."""
    r = (res or {}).get("addons", {}).get(name) or {}
    lines = [f"- removed in this patch, used at {where}: {n}" for n, where in r.get("uses", {}).items()]
    lines += [f"- API check (sure): {x}" for x in r.get("sure", [])]
    lines += [f"- API check (maybe): {x}" for x in r.get("maybe", [])]
    return lines
