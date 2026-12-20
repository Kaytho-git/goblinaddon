"""The AI's skills (SKILL.md): GoblinAddon's own (aiskills/ in the program) and the user's own (state/skills/).

The run gets one folder, state/skills-active/, built from both: a Claude plugin (`.claude-plugin/plugin.json` +
`skills/<name>/`) that Claude loads per run (`--plugin-dir`), and that Codex/Antigravity are pointed to in the
system text. A skill of the user's with the same name as one of GoblinAddon's replaces it; GoblinAddon's can be
turned off in Settings (`skills_builtin` in setup.json). Nothing is written outside GoblinAddon's own folders.
"""
import json
import os
import re
import shutil

from . import setup
from .registry import STATE_DIR

BUILTIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "aiskills", "skills")
OWN = os.path.join(STATE_DIR, "skills")
ACTIVE = os.path.join(STATE_DIR, "skills-active")
PLUGIN = {"name": "goblinaddon",
          "description": "GoblinAddon's and the user's guides for WoW addon work.",
          "author": {"name": "GoblinAddon"}}
TEMPLATE = """---
name: {name}
description: What this skill is for, and when the AI should read it (one or two sentences - sent with every message).
---

# {name}

The steps or rules the AI should follow when the description fits. Keep it short and concrete.
"""


def meta(path):
    """{name, description} from a SKILL.md's front matter, or {} when it has none."""
    try:
        with open(path, encoding="utf-8") as f:
            head = f.read(8000).split("---", 2)[1]
    except (OSError, IndexError):
        return {}
    return dict(re.findall(r"^(name|description):\s*(.+?)\s*$", head, re.M))


def found(root):
    """[{name, description, dir, ok}] of the skill folders in root (ok = has a name and a description)."""
    out = []
    for d in sorted(os.listdir(root)) if os.path.isdir(root) else ():
        path = os.path.join(root, d, "SKILL.md")
        if d.startswith(".") or not os.path.isfile(path):
            continue
        m = meta(path)
        out.append({"name": m.get("name") or d, "description": m.get("description", ""),
                    "dir": os.path.join(root, d), "ok": bool(m.get("name") and m.get("description"))})
    return out


def builtin_on():
    return (setup.load() or {}).get("skills_builtin", True) is not False


def chosen():
    """The skills the AI gets: the user's (valid ones) + GoblinAddon's that are on and not replaced."""
    own = [s for s in found(OWN) if s["ok"]]
    names = {s["name"] for s in own}
    ga = [s for s in found(BUILTIN) if s["ok"] and s["name"] not in names] if builtin_on() else []
    return sorted(own + ga, key=lambda s: s["name"])


def listing():
    """For Settings: GoblinAddon's skills (on, replaced) and the user's (ok), the folder, whether GoblinAddon's are on."""
    own = found(OWN)
    names = {s["name"] for s in own if s["ok"]}
    return {"builtin": [{"name": s["name"], "description": s["description"], "replaced": s["name"] in names}
                        for s in found(BUILTIN)],
            "own": [{"name": s["name"], "description": s["description"], "ok": s["ok"]} for s in own],
            "builtinOn": builtin_on(), "folder": OWN}


def _stamp(skills):
    out = []
    for s in skills:
        for base, _, files in os.walk(s["dir"]):
            for f in files:
                p = os.path.join(base, f)
                try:
                    out.append([p, os.path.getmtime(p), os.path.getsize(p)])
                except OSError:
                    pass
    return sorted(out)


def build():
    """state/skills-active/ for this run (rebuilt only when something changed), or None when there are no skills."""
    skills = chosen()
    if not skills:
        return None
    stamp = json.dumps([[s["name"] for s in skills], _stamp(skills)])
    sig = os.path.join(ACTIVE, ".stamp")
    try:
        with open(sig, encoding="utf-8") as f:
            if f.read() == stamp:
                return ACTIVE
    except OSError:
        pass
    tmp = ACTIVE + ".new"
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(os.path.join(tmp, ".claude-plugin"))
    with open(os.path.join(tmp, ".claude-plugin", "plugin.json"), "w", encoding="utf-8") as f:
        json.dump(PLUGIN, f, indent=1)
    for s in skills:
        shutil.copytree(s["dir"], os.path.join(tmp, "skills", s["name"]),
                        ignore=shutil.ignore_patterns(".*"))
    with open(os.path.join(tmp, ".stamp"), "w", encoding="utf-8") as f:
        f.write(stamp)
    shutil.rmtree(ACTIVE, ignore_errors=True)
    os.replace(tmp, ACTIVE)
    return ACTIVE


def note(active):
    """The skills for CLIs that cannot load the plugin: the folder, then name: description."""
    if not active:
        return ""
    skills = found(os.path.join(active, "skills"))
    if not skills:
        return ""
    return (f" Guides in {os.path.join(active, 'skills')}: read <name>/SKILL.md there only when the task fits, and "
            "only that one. " + " ".join(f"{s['name']}: {s['description']}" for s in skills))


def new_skill(name):
    """A new skill of the user's from the template: state/skills/<name>/SKILL.md (the path), or None if taken."""
    name = re.sub(r"[^a-z0-9-]+", "-", (name or "").strip().lower()).strip("-")[:60] or "my-skill"
    d = os.path.join(OWN, name)
    if os.path.exists(d):
        return None
    os.makedirs(d)
    path = os.path.join(d, "SKILL.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write(TEMPLATE.format(name=name))
    return path
