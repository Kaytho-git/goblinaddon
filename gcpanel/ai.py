"""Val av AI: leverantör, modell och effort (sparat i state/ai.json).

Leverantörerna är en tabell: Claude Code (`claude`), ChatGPT (`codex`) och Gemini (nyckeln `gemini`, kör Antigravity CLI `agy`). Körningen per
leverantör ligger i claude_run.py. Tomt värde = skicka ingen flagga, alltså CLI:ns egen standard. Modellistorna
blir gamla: `custom` = användaren kan skriva ett eget modellnamn. ChatGPT:s och Geminis modeller hämtas i stället ur
CLI:erna (`codex debug models`, `agy models`; refresh_models i en tråd), och Default visar CLI:ns förval om det går att läsa.
"""
import json
import os
import re
import shutil
import subprocess
import tomllib

from . import proc
from .registry import STATE_DIR

SETTINGS = os.path.join(STATE_DIR, "ai.json")
# effort i Codex katalog som inte passar en chatt (ultra delegerar, persistent jobbar i upp till ett dygn)
CODEX_EFFORTS = ["minimal", "low", "medium", "high", "xhigh", "max"]
TIMEOUT = 15

PROVIDERS = {
    "claude": {
        "name": "Claude",
        "product": "Claude Code",
        "cli": "claude",
        # [värde till --model, namn i menyn]
        "models": [["", "Default"], ["fable", "Fable"], ["opus", "Opus"], ["sonnet", "Sonnet"], ["haiku", "Haiku"]],
        # [värde till --effort, namn i menyn]
        "efforts": [["", "Default"], ["low", "Low"], ["medium", "Medium"], ["high", "High"],
                    ["xhigh", "XHigh"], ["max", "Max"]],
        "custom": True,
        "login": "claude auth login",
        "url": "https://docs.claude.com/en/docs/claude-code/setup",
    },
    "codex": {
        "name": "ChatGPT",
        "product": "Codex CLI",
        "cli": "codex",
        "models": [["", "Default"]],
        "efforts": [["", "Default"], ["low", "Low"], ["medium", "Medium"], ["high", "High"], ["xhigh", "XHigh"]],
        "custom": True,
        "login": "codex login",
        "url": "https://developers.openai.com/codex/cli",
    },
    "gemini": {   # Antigravity CLI: Googles Gemini CLI tar inte längre vanliga Google-konton (juni 2026)
        "name": "Gemini",
        "product": "Antigravity CLI",
        "cli": "agy",
        "models": [["", "Default"]],   # ur `agy models` (nivån ingår i modellnamnet, ingen egen Effort)
        "efforts": [["", "Default"]],
        "custom": True,
        "login": "agy login",
        "url": "https://antigravity.google/docs/cli/",
    },
}
DEFAULT = {"provider": "claude", "model": "", "effort": ""}


# ── modellistorna ur CLI:ernas egna kataloger (ChatGPT: Codex katalog, Gemini: kontots modeller) ──
def _codex_home():
    return os.environ.get("CODEX_HOME") or os.path.expanduser("~/.codex")


def codex_default():
    """(modell, effort) i Codex config.toml – det Codex kör när vi inte skickar någon flagga. "" = inget satt."""
    try:
        with open(os.path.join(_codex_home(), "config.toml"), "rb") as f:
            c = tomllib.load(f)
    except (OSError, tomllib.TOMLDecodeError):
        return "", ""
    return str(c.get("model") or ""), str(c.get("model_reasoning_effort") or "")


def _codex_parse(so):
    rows = json.loads(so).get("models") or []
    out = []
    for m in sorted((m for m in rows if isinstance(m, dict)), key=lambda m: m.get("priority") or 999):
        if m.get("visibility") != "list":
            continue
        levels = [x.get("effort") for x in m.get("supported_reasoning_levels") or [] if isinstance(x, dict)]
        out.append({"slug": m.get("slug"), "name": m.get("display_name") or m.get("slug"),
                    "efforts": [e for e in CODEX_EFFORTS if e in levels]})
    return out


def _agy_parse(so):
    """`agy models`: en rad per modell, "id<tab>namn" (första raden "Fetching available models..." hoppas över)."""
    out = []
    for line in so.splitlines():
        slug, _, name = line.partition("\t")
        if name.strip():
            out.append({"slug": slug.strip(), "name": name.strip(), "efforts": []})
    return out


def _codex_default_model(cat):
    return codex_default()[0] or (cat[0]["slug"] if cat else "")   # utan config.toml: katalogens första


# leverantör → (kommandot, tolkningen, standardmodellen ur listan; "" = okänd, Default visas utan namn)
CATALOGS = {
    "codex": (["codex", "debug", "models"], _codex_parse, _codex_default_model),
    "gemini": (["agy", "models"], _agy_parse, lambda cat: ""),
}


def _models_file(prov):
    return os.path.join(STATE_DIR, f"{prov}_models.json")   # senaste listan, så den finns direkt vid start


def _cached(prov):
    try:
        with open(_models_file(prov), encoding="utf-8") as f:
            d = json.load(f)
            return d if isinstance(d, list) else []
    except (OSError, ValueError):
        return []


def refresh_models(prov):
    """Läser leverantörens modellista ur dess CLI (Codex katalog uppdateras av Codex från OpenAI; Gemini frågar Google
    vilka modeller kontot har) och sparar den. Tar upp till TIMEOUT sekunder: körs i en tråd. True om listan ändrades."""
    argv, parse, _ = CATALOGS[prov]
    if not shutil.which(argv[0]):
        return False
    rc, so, _ = _run(argv, cwd=os.path.expanduser("~"))
    if rc != 0:
        return False
    try:
        out = [m for m in parse(so) if m.get("slug") and _model_ok(m["slug"])]
    except (ValueError, AttributeError, TypeError):
        return False
    if not out or out == _cached(prov):
        return False
    os.makedirs(STATE_DIR, exist_ok=True)
    with open(_models_file(prov), "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1)
    return True


def providers(d=None):
    """Leverantörstabellen som fönstret ser den: för ChatGPT och Gemini modellerna ur CLI:ns lista, "Default (modell)"
    när förvalet går att läsa, och (ChatGPT) effort-nivåerna som den valda eller förvalda modellen klarar."""
    from .i18n import t  # noqa: PLC0415
    d = d or load()
    out = {k: dict(v) for k, v in PROVIDERS.items()}
    for prov, (_, _, default) in CATALOGS.items():
        cat = _cached(prov)
        dmodel = default(cat)
        dname = next((m["name"] for m in cat if m["slug"] == dmodel), dmodel)
        c = out[prov]
        c["models"] = [["", t("Default ({model})", model=dname) if dname else "Default"]] + \
            [[m["slug"], m["name"]] for m in cat]
        use = (d["model"] if d["provider"] == prov and d["model"] else "") or dmodel
        levels = next((m["efforts"] for m in cat if m["slug"] == use), None)
        if levels:
            c["efforts"] = [["", "Default"]] + [[e, e.capitalize() if e != "xhigh" else "XHigh"] for e in levels]
    return out


def _raw():
    try:
        with open(SETTINGS, encoding="utf-8") as f:
            d = json.load(f)
            return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _write(d):
    os.makedirs(STATE_DIR, exist_ok=True)
    with open(SETTINGS, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1)


def chosen():
    """True när användaren valt AI (guiden) – eller har en ai.json från tidigare."""
    return os.path.isfile(SETTINGS)


def load():
    d = {**DEFAULT, **_raw()}
    if d["provider"] not in PROVIDERS:
        d = dict(DEFAULT)
    return d


def connected():
    """AI inkopplad: användarens val (standard på) och leverantörens program finns på datorn. Av = ingen chatt i
    Koda själv (och inga AI-val i editorns högerklick)."""
    d = load()
    return d.get("connected", True) is not False and bool(shutil.which(PROVIDERS[d["provider"]]["cli"]))


def set_connected(on):
    d = load()
    d["connected"] = bool(on)
    _write(d)


def save(key, value):
    """Ändrar ett värde (provider | model | effort). Ny leverantör nollställer modell/effort. Modellen får vara
    ett eget namn om leverantören tillåter det (custom)."""
    d = load()
    p = providers(d)[d["provider"]]
    value = (value or "").strip()
    if key == "provider" and value in PROVIDERS:
        d.update(provider=value, model="", effort="")
    elif key == "model" and (value in [m[0] for m in p["models"]] or (p.get("custom") and _model_ok(value))):
        d["model"] = value
        if d["effort"] and d["effort"] not in [e[0] for e in providers(d)[d["provider"]]["efforts"]]:
            d["effort"] = ""   # den nya modellen klarar inte den nivån
    elif key == "effort" and value in [e[0] for e in p["efforts"]]:
        d["effort"] = value
    else:
        return d
    _write(d)
    return d


def _model_ok(v):
    return bool(v) and len(v) <= 80 and all(c.isalnum() or c in "-_.:/[]" for c in v)


def cli_args(d=None):
    """Flaggorna för den valda modellen och effort, per leverantör."""
    d = d or load()
    prov = d["provider"]
    args = []
    if d["model"]:
        args += ["--model", d["model"]] if prov != "codex" else ["-m", d["model"]]
    if d["effort"]:
        if prov == "claude":
            args += ["--effort", d["effort"]]
        elif prov == "codex":
            args += ["-c", f'model_reasoning_effort="{d["effort"]}"']
    return args


def label(d=None):
    """Kort text till chatten, t.ex. 'Claude · Opus · High'."""
    d = d or load()
    p = providers(d)[d["provider"]]
    names = [p["name"]]
    for key, table in (("model", "models"), ("effort", "efforts")):
        if d[key]:
            names.append(dict(p[table]).get(d[key], d[key]))
    return " · ".join(names)


# ── läget per leverantör: installerad, inloggad ──
def _run(args, cwd=None):
    try:
        r = subprocess.run(proc.resolve(args), capture_output=True, timeout=TIMEOUT, stdin=subprocess.DEVNULL, cwd=cwd,
                           **proc.kwargs())   # Windows: npm-.cmd via node, UTF-8, inget konsolfönster
        return r.returncode, r.stdout.strip(), r.stderr.strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        return -1, "", str(e)


def status(key):
    """{"installed", "ready", "detail", "login", "url"} för en leverantör. Tar någon sekund."""
    p = PROVIDERS[key]
    out = {"installed": bool(shutil.which(p["cli"])), "ready": False, "detail": "", "login": p["login"],
           "url": p["url"], "name": p["name"], "product": p["product"]}
    if not out["installed"]:
        return out
    if key == "claude":
        rc, so, _ = _run(["claude", "auth", "status"])
        try:
            js = json.loads(so)
            out["ready"] = bool(js.get("loggedIn"))
            out["detail"] = js.get("authMethod") or ""
        except ValueError:
            out["ready"] = rc == 0
    elif key == "codex":
        rc, so, se = _run(["codex", "login", "status"])
        text = (so or se).strip()
        out["ready"] = rc == 0 and "not logged in" not in text.lower()
        out["detail"] = text.replace("Logged in using ", "") if out["ready"] else ""
    elif key == "gemini":
        rc, so, se = _run(["agy", "login", "--status"])   # 0 = inloggad: "Signed in as … (Google OAuth)."
        out["ready"] = rc == 0
        m = re.search(r"\(([^)]+)\)", so) if out["ready"] else None
        out["detail"] = m.group(1) if m else ""
    return out


def statuses():
    from concurrent.futures import ThreadPoolExecutor  # noqa: PLC0415
    with ThreadPoolExecutor(len(PROVIDERS)) as ex:
        return dict(zip(PROVIDERS, ex.map(status, PROVIDERS)))
