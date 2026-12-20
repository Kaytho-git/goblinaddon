#!/usr/bin/env python3
"""Checks the translations: texts in qsTr("…") (qml/) and t/tr/i18n.t("…") (gcpanel/) that are missing from
gcpanel/lang/sv.json, and lines in sv.json that are no longer used. Run: tools/i18n_check.py"""
import glob
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STR = r'(?:"((?:[^"\\]|\\.)*)"|\'((?:[^\'\\]|\\.)*)\')'
DYNAMIC = {"Default",
           "This is the debug log from the game (GoblinAddon_Log) for {name}, oldest first. Use it to find what is wrong; say briefly what you see.",   # bugs.log_prompt
           "These Lua errors came from the game for {name}. Find the cause in the code and fix it. Explain briefly what was wrong.",   # bugs.prompt
           "The error check (luacheck) reports this in {name}. Fix what is really wrong; an API that no longer exists gets its replacement. If a warning is not a problem, say why and leave the code as it is."}  # wowcheck.prompt   # used via qsTr(variable) / the ai.py table
PATTERNS = [("qml/*.qml", r"qsTr\(" + STR), ("qml/*.js", r"qsTr\(" + STR),
            ("gcpanel/*.py", r"\b(?:tr|_t|i18n\.t|i18n\.word|t)\(" + STR)]


def used():
    out = {}
    for pat, rx in PATTERNS:
        for f in glob.glob(os.path.join(ROOT, pat)):
            if f.endswith("i18n.py"):
                continue
            for m in re.finditer(rx, open(f, encoding="utf-8").read()):
                s = m.group(1) if m.group(1) is not None else m.group(2)
                s = s.encode().decode("unicode_escape").encode("latin-1").decode("utf-8")
                out.setdefault(s, os.path.relpath(f, ROOT))
    for s in DYNAMIC:
        out.setdefault(s, "(dynamisk)")
    return out


def main():
    sv = json.load(open(os.path.join(ROOT, "gcpanel", "lang", "sv.json"), encoding="utf-8"))
    u = used()
    missing = [(s, f) for s, f in u.items() if s not in sv]
    unused = [s for s in sv if not s.startswith("_") and s not in u]
    for s, f in missing:
        print(f"missing {f}: {s}")
    for s in unused:
        print(f"unused {s}")
    print(f"{len(u)} texts, {len(missing)} missing, {len(unused)} unused")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
