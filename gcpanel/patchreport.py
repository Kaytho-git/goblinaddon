"""AI-rapporten om en patch: "Be <AI> kolla vad som är ändrat och hur det påverkar mina addons".

Valfri, en körning för alla addons (patchrutans knapp). Skriptkollen (apicheck.py) ger fakta – det här är för
det kod inte ser: ändrade argument, secret values, beteende. AI:n läser addonsen (add_dirs) men får inte ändra
något (claude_run.Run read_only). Sista raden `AFFECTED: a, b` styr vilka addons rättningen körs för.
Sparas i `state/patchreport.json` {interface, text, affected, time, error}.
"""
import json
import os
import re
import time

from . import apicheck, setup

STATE = os.path.join(setup.STATE_DIR, "patchreport.json")
AFFECTED_RE = re.compile(r"^\s*\**AFFECTED\**\s*:\s*(.*)$", re.M | re.I)


def load():
    try:
        with open(STATE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def save(d):
    os.makedirs(setup.STATE_DIR, exist_ok=True)
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)


def prompt(addons, version, interface, check):
    """Uppgiften (på engelska; svaret kommer på användarens språk via claude_run.panel_note)."""
    prev = (check or {}).get("previous")
    rows = []
    for a in addons:
        rows.append(f"- {a.name}: {a.workdir}")
        rows += ["    " + x for x in apicheck.task_lines(check, a.name)]
    removed = (check or {}).get("removed") or {}
    gone = (removed.get("functions") or []) + (removed.get("events") or [])
    facts = ""
    if check:
        facts = (f"\nA script already compared Blizzard's API dump for Interface {prev or '?'} with {interface}: "
                 f"{check.get('removed_count', 0)} names removed, {check.get('added_count', 0)} added"
                 + (f" (removed, first ones: {', '.join(gone)})" if gone else "")
                 + ". Its findings per addon are listed under each addon above (they can be false alarms).\n")
    return (f"WoW was updated to {version} (Interface {interface}"
            + (f", previous {prev}" if prev else "") + "). Find out what changed in this patch that matters for "
            "these WoW addons (the user's own), and how each one is affected:\n"
            + "\n".join(rows) + "\n" + facts +
            "Look at the API changes (Blizzard's API documentation, Gethe/wow-ui-source between the builds, patch "
            "notes) and read the addons' code where it uses what changed: changed "
            "arguments or returns, removed functions/events, secret values, protected functions. Do NOT change "
            "any files – this is only a report. Answer briefly: first what changed that matters (a few lines), "
            "then per affected addon what and where (file:line) needs fixing. Skip addons that are fine. "
            "End with exactly one line: `AFFECTED: name1, name2` with the addon names as written above, "
            "or `AFFECTED: none`.")


def affected(text, names):
    """Addon-namnen på AFFECTED-raden (bara de som finns), eller None om raden saknas."""
    m = None
    for m in AFFECTED_RE.finditer(text or ""):
        pass
    if not m:
        return None
    said = {x.strip(" `*.").lower() for x in m.group(1).split(",")}
    return [n for n in names if n.lower() in said]


def body(text):
    """Rapporten utan AFFECTED-raden."""
    return AFFECTED_RE.sub("", text or "").strip()


def result(interface, text, names, error=""):
    d = {"interface": interface, "time": int(time.time()), "text": body(text), "error": error,
         "affected": affected(text, names)}
    save(d)
    return d
