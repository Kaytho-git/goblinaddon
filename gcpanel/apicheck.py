"""API-kollen vid ny patch: vad som försvann ur WoW:s API och vilka addons som berörs (läser bara).

Använder GoblinAddons egen kopia av WoW:s API (wowapi.py, state/wowapi/index.json):
- Vid patch hämtas indexet på nytt (`wowapi.ensure(…, force=True)`). Namnen (funktioner, händelser) sparas per
  Interface-nummer i `state/api/<N>.json`.
- Borttaget = namn i förra numrets ögonblicksbild som inte finns nu. Varje addon grep:as efter dem.
- Per addon (en mapp per toc-fil, inte libs/tests/…): apicalls.check på varje .lua – fel = säkra (FEL), varningar =
  osäkra (KANSKE) – och syntaxfel (luacheck, filen laddas inte alls) som säkra.
Resultatet sparas i `state/apicheck.json` och visas i patchrutan; Claude får bara de addons som berörs.
Källorna uppdateras ofta en dag eller två efter patchen: inga ändringar direkt efter = "kolla igen senare".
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
NOT_LOADED = {"libs", "tests", "test", "spec", "tools"}   # mappar spelet inte laddar (eller andras kod)
MAX_LISTED = 40   # så många borttagna namn sparas för visning
MAX_FINDINGS = 20  # per addon och sort (säkra/osäkra)


def available():
    """Kollen kan alltid köras: indexet hämtas vid behov (egen kopia, wowapi.py)."""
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


# ── ögonblicksbilderna per Interface-nummer ──
def _snap_path(interface):
    return os.path.join(SNAP_DIR, f"{interface}.json")


def _snapshot(data):
    return {"fetched": data.get("fetched", 0),
            "functions": sorted(set(data.get("globals", [])) | set(data.get("namespaced", []))),
            "events": sorted(data.get("event_names", []))}


def _previous(interface):
    """Ögonblicksbilden för det närmast lägre numret, eller (None, None)."""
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
    """En mapp per toc-fil (GoblincakesUI har två)."""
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
    """{namn: "fil:rad"} för borttagna namn som addonens kod använder (första stället)."""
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
    """[(fil, rad, text)] för filer som inte laddas alls (luacheck, bara syntaxfel)."""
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
    """(säkra, osäkra) rader för en addon: "Mapp/fil.lua rad N: text" (mappen bara när toc-filerna är flera; på
    fönstrets språk – går både till patchrutan och till Claude)."""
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
    """Hela kollen (tar tid: körs i en tråd). Sparar och returnerar resultatet. fetch = hämta indexet nu (patch)."""
    res = {"interface": interface, "time": int(time.time()), "error": "", "previous": None,
           "removed": {"functions": [], "events": []}, "removed_count": 0, "added_count": 0, "addons": {}}
    r = wowapi.ensure(interface, force=fetch)
    if r not in ("", "fetched"):
        res["error"] = r   # inget nät: kolla mot det index som finns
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
        except Exception as e:  # noqa: BLE001 – en addon som inte går att läsa stoppar inte de andra
            sure, maybe = [str(e)[:200]], []
        res["addons"][a.name] = {"uses": _uses(_folders(a), removed), "sure": sure, "maybe": maybe}
    _save(RESULT, res)
    return res


def affected(res):
    """Addons som berörs: använder något borttaget eller har säkra fel mot spelet."""
    if not res:
        return []
    return [n for n, r in res.get("addons", {}).items() if r.get("uses") or r.get("sure")]


def task_lines(res, name):
    """Fynden för en addon som text till Claude."""
    r = (res or {}).get("addons", {}).get(name) or {}
    lines = [f"- removed in this patch, used at {where}: {n}" for n, where in r.get("uses", {}).items()]
    lines += [f"- API check (sure): {x}" for x in r.get("sure", [])]
    lines += [f"- API check (maybe): {x}" for x in r.get("maybe", [])]
    return lines
