"""Commits that need no release (Dec 2026): the user marks the unreleased commits of an addon as "no release needed"
(e.g. only lint comments – nothing for the players), and the "unreleased" warning goes quiet. Saved in
state/norelease.json as {addon: the latest commit since the tag (short hash)}: a new commit after it brings the
warning back, and after the next release there is nothing unreleased anyway. Changes nothing in the repo.
"""
import json
import os

from .registry import STATE_DIR

FILE = os.path.join(STATE_DIR, "norelease.json")


def _load():
    try:
        with open(FILE, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(d):
    os.makedirs(os.path.dirname(FILE), exist_ok=True)
    tmp = FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1)
    os.replace(tmp, FILE)


def quiet(name, since):
    """True if the commits since the tag (newest first, [(hash, title), …]) are marked as needing no release."""
    return bool(since) and _load().get(name) == since[0][0]


def mark(name, since, on=True):
    """Marks (or unmarks) the current unreleased commits of the addon."""
    d = _load()
    if on and since:
        d[name] = since[0][0]
    else:
        d.pop(name, None)
    _save(d)
