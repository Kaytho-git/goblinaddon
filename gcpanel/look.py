"""Accentfärgen, inbyggt i GoblinAddon (stilen är alltid platt – Levande och glaset togs bort dec 2026).

Valet sparas i state/settings.json: en av klassfärgerna i accents.json, Shaman som standard (dec 2026: "Följ
GOBLINCAKES" och GOBLINCAKES blå borttagna – programmet ska inte bero på GOBLINCAKES). Ett okänt eller gammalt
sparat värde ("goblincakes", "standard") ger standarden. QML får två egenskaper: `accent` (färgerna) och `look`
(alltid platt; formen som delarna i qml/Goblin väntar sig).
"""
import json
from pathlib import Path

from . import registry

HERE = Path(__file__).resolve().parent
SETTINGS = Path(registry.STATE_DIR) / "settings.json"
ACCENTS = HERE / "accents.json"

VOID, BACKGROUND, PANEL, FROST = "#07090D", "#0E1420", "#0B1018", "#E6ECF5"
DEFAULT_ID = "shaman"
SHAMAN = {"id": DEFAULT_ID, "name": "Shaman", "color": "#0070DD"}   # om accents.json inte går att läsa
ERROR, ERROR_BRIGHT = "#A4262C", "#E5484D"
ERROR_OVERRIDE = {"deathknight": ("#C2570F", "#F0883E")}


def settings():
    s = {"accent": DEFAULT_ID}
    try:
        s.update(json.loads(SETTINGS.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        pass
    if not any(a["id"] == s["accent"] for a in accents()):
        s["accent"] = DEFAULT_ID
    return s


def save_settings(**changes):
    s = settings()
    s.update(changes)
    SETTINGS.parent.mkdir(parents=True, exist_ok=True)
    SETTINGS.write_text(json.dumps(s, indent=1, ensure_ascii=False), encoding="utf-8")


def choice():
    """Valet och det som visas i Inställningar (accenten och listan med färger)."""
    return {"accent": settings()["accent"],
            "accents": [{k: palette(a["id"])[k] for k in ("id", "name", "color", "on")} for a in accents()]}


def set_choice(key, value):
    """Ändrar ett val om värdet är giltigt; False annars."""
    ok = key == "accent" and any(a["id"] == value for a in accents())
    if ok:
        save_settings(**{key: value})
    return ok


def accents():
    try:
        return json.loads(ACCENTS.read_text(encoding="utf-8"))["accents"]
    except (OSError, ValueError, KeyError):
        return [dict(SHAMAN)]


# ── färgräkning ──
def _rgb(c):
    h = c.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _hex(r, g, b):
    return "#%02X%02X%02X" % tuple(max(0, min(255, round(v))) for v in (r, g, b))


def _mix(a, b, t):
    return _hex(*(x + (y - x) * t for x, y in zip(_rgb(a), _rgb(b))))


def _lum(c):
    def lin(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(v) for v in _rgb(c))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast(a, b):
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def palette(accent_id):
    a = next((x for x in accents() if x["id"] == accent_id), None) or next(
        (x for x in accents() if x["id"] == DEFAULT_ID), SHAMAN)
    c = a["color"]
    light = _lum(c) > 0.45
    on = FROST if _contrast(c, FROST) >= _contrast(c, VOID) else VOID
    hover = _mix(c, VOID, 0.15) if light else _mix(c, "#FFFFFF", 0.15)
    text = c
    for _ in range(12):
        if _contrast(text, BACKGROUND) >= 4.5:
            break
        text = _mix(text, "#FFFFFF", 0.12)
    err, err_b = ERROR_OVERRIDE.get(a["id"], (ERROR, ERROR_BRIGHT))
    return {"id": a["id"], "name": a["name"], "color": c, "hover": hover, "on": on, "text": text,
            "dim": _mix(PANEL, c, 0.45), "error": err, "errorBright": err_b}


def current_accent():
    return palette(settings()["accent"])


def current_look():
    """Fönstret har bara en stil: platt och stilla (dec 2026 – Levande och glaset är borttagna; fönstret är framme
    hela tiden). Formen är den som delarna i qml/Goblin väntar sig."""
    return {"id": "platt", "living": False, "gaming": False, "motion": False, "glass": 0}


def install(engine):
    """Sätter `accent` och `look` i QML. Ger funktionen som läser om dem (backend anropar den efter ett val)."""
    ctx = engine.rootContext()
    shown = {"accent": current_accent(), "look": current_look()}
    ctx.setContextProperty("accent", shown["accent"])
    ctx.setContextProperty("look", shown["look"])

    def check():
        for name, now in (("accent", current_accent()), ("look", current_look())):
            if now != shown[name]:
                shown[name] = now
                ctx.setContextProperty(name, now)
    return check
