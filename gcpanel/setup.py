"""The program's settings (state/setup.json) and the guide at first start: where WoW is, the work folder
(where the registry addons.json and the addons' git directories are), and whether GitHub is used or only git on the computer.

Anyone who already has a registry next to the program (../addons.json) gets the settings filled in
at once and sees no guide. GOBLINADDON_STATE=<folder> gives another state folder (try as a new user).

GOBLINADDON_TEST=<folder> = clean installation to try out (tools/ren-installation.sh): state, work folder and
the logins for gh/claude/codex/gemini in their own empty folders there, and the game's AddOns is not touched (no links,
no existing folders are connected). The usual logins and the work folder are untouched.
"""
import glob
import json
import os
import shutil
import subprocess
import sys

from . import proc

PANEL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEST_DIR = os.path.abspath(os.path.expanduser(os.environ["GOBLINADDON_TEST"])) if os.environ.get("GOBLINADDON_TEST") else None
# test mode: the programs (and the terminal for the login) get their own empty settings folders
TEST_ENV = {"GOBLINADDON_STATE": "state", "GH_CONFIG_DIR": "login/gh", "CLAUDE_CONFIG_DIR": "login/claude",
            "CODEX_HOME": "login/codex", "GEMINI_CLI_HOME": "login/gemini"}
# logins kept in environment variables take precedence over the settings folders – in test mode they are removed,
# otherwise a clean installation looks logged in
TEST_UNSET = ("GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN",
              "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN",
              "OPENAI_API_KEY", "CODEX_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY")
if TEST_DIR:
    for _k, _sub in TEST_ENV.items():
        os.environ[_k] = os.path.join(TEST_DIR, _sub)
        os.makedirs(os.environ[_k], exist_ok=True)
    for _k in TEST_UNSET:
        os.environ.pop(_k, None)
FROZEN = bool(getattr(sys, "frozen", False))   # prebuilt program (PyInstaller, goblinaddon.spec)


def user_data_dir():
    """Where a prebuilt program keeps its settings – the system's usual place, not next to the program
    (the program folder may be read-only and is replaced with a new version)."""
    home = os.path.expanduser("~")
    if sys.platform == "win32":
        return os.path.join(os.environ.get("APPDATA") or os.path.join(home, "AppData", "Roaming"), "GoblinAddon")
    if sys.platform == "darwin":
        return os.path.join(home, "Library", "Application Support", "GoblinAddon")
    return os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.join(home, ".local", "share"), "goblinaddon")


STATE_DIR = os.environ.get("GOBLINADDON_STATE") or (user_data_dir() if FROZEN else os.path.join(PANEL_DIR, "state"))
SETUP = os.path.join(STATE_DIR, "setup.json")
# the source code in the work folder: the registry ../addons.json next to the program is filled in without a guide (not prebuilt)
LEGACY_WORKSPACE = None if FROZEN else os.path.dirname(PANEL_DIR)
REGISTRY_NAME = "addons.json"
FLAVOR = "_retail_"
WOW_DIR = "World of Warcraft"
TIMEOUT = 15


def default_workspace():
    if TEST_DIR:
        return os.path.join(TEST_DIR, "addons")
    return os.path.join(os.path.expanduser("~"), "WoW-addons")


def _read():
    try:
        with open(SETUP, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def load():
    """The settings, or None if the guide is needed. An existing ../addons.json fills them in without a guide."""
    s = _read()
    if s:
        return s
    legacy = LEGACY_WORKSPACE and os.path.join(LEGACY_WORKSPACE, REGISTRY_NAME)
    if legacy and os.environ.get("GOBLINADDON_STATE") is None and os.path.isfile(legacy):
        return save(workspace=LEGACY_WORKSPACE, github="gh")
    return None


def save(**changes):
    s = _read() or {}
    s.update(changes)
    os.makedirs(STATE_DIR, exist_ok=True)
    with open(SETUP, "w", encoding="utf-8") as f:
        json.dump(s, f, indent=1, ensure_ascii=False)
    return s


def workspace():
    s = load()
    return s["workspace"] if s else None


def registry_path():
    w = workspace()
    return os.path.join(w, REGISTRY_NAME) if w else None


def use_github():
    """True = the addons get a repo on GitHub and Push; False = only git on the computer."""
    s = load()
    return bool(s) and s.get("github") == "gh"


# ── the WoW folder ──
def is_wow(path):
    return bool(path) and os.path.isfile(os.path.join(path, ".build.info"))


def addons_dir(wow_root):
    return os.path.join(wow_root, FLAVOR, "Interface", "AddOns")


def _candidates():
    home = os.path.expanduser("~")
    pf = ["Program Files (x86)", "Program Files"]
    pats = []
    if sys.platform == "win32":
        for d in "CDEFGHIJ":
            pats += [f"{d}:\\{p}\\{WOW_DIR}" for p in pf] + [f"{d}:\\{WOW_DIR}", f"{d}:\\Games\\{WOW_DIR}",
                                                              f"{d}:\\Spel\\{WOW_DIR}"]
        try:
            import winreg  # noqa: PLC0415
            key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                                 r"SOFTWARE\WOW6432Node\Blizzard Entertainment\World of Warcraft")
            p = winreg.QueryValueEx(key, "InstallPath")[0].rstrip("\\/")
            pats.insert(0, os.path.dirname(p) if os.path.basename(p).startswith("_") else p)
        except OSError:
            pass
    elif sys.platform == "darwin":
        pats += [f"/Applications/{WOW_DIR}", f"{home}/Applications/{WOW_DIR}"]
    else:
        # Wine prefix: Lutris, Bottles, Steam (Proton), plain Wine – in home and on other disks
        prefixes = [f"{home}/Games/*", f"{home}/.wine", f"{home}/.local/share/lutris/prefixes/*",
                    f"{home}/.var/app/net.lutris.Lutris/data/lutris/prefixes/*",
                    f"{home}/.local/share/bottles/bottles/*",
                    f"{home}/.var/app/com.usebottles.bottles/data/bottles/bottles/*",
                    f"{home}/.steam/steam/steamapps/compatdata/*/pfx",
                    f"{home}/.local/share/Steam/steamapps/compatdata/*/pfx",
                    "/run/media/*/*", "/run/media/*/*/*", "/run/media/*/*/*/*",
                    "/media/*/*", "/media/*/*/*", "/mnt/*", "/mnt/*/*", "/mnt/*/*/*"]
        for pre in prefixes:
            pats += [f"{pre}/drive_c/{p}/{WOW_DIR}" for p in pf]
            pats.append(f"{pre}/{WOW_DIR}")
    return pats


def find_wow():
    """All WoW folders found (with .build.info), best first: those with _retail_/Interface/AddOns."""
    seen, out = set(), []
    for pat in _candidates():
        for p in (glob.glob(pat) if any(c in pat for c in "*?[") else [pat]):
            p = os.path.normpath(p)
            real = os.path.realpath(p)   # the same folder via a link (/media → /run/media, pfx → prefix) only once
            if real not in seen and is_wow(p):
                seen.add(real)
                out.append(p)
    out.sort(key=lambda p: not os.path.isdir(addons_dir(p)))
    return out


# ── the programs: git, Claude Code, GitHub CLI ──
def _run(args):
    try:
        r = subprocess.run(proc.resolve(args), capture_output=True, timeout=TIMEOUT,
                           env={**os.environ, "GIT_TERMINAL_PROMPT": "0"}, **proc.kwargs())
        return r.returncode, r.stdout.strip(), r.stderr.strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        return -1, "", str(e)


def tools():
    """The state of git, gh and the AI programs: {"git": {...}, "gh": {...}, "ai": {"claude": {...}, ...}}.
    Takes a few seconds."""
    from . import ai  # noqa: PLC0415 – ai imports registry which imports setup
    out = {}
    git = shutil.which("git")
    out["git"] = {"installed": bool(git), "ready": bool(git),
                  "detail": _run(["git", "--version"])[1] if git else "",
                  "url": "https://git-scm.com/downloads"}
    out["gh"] = gh_status()
    out["ai"] = ai.statuses()
    out["claude"] = out["ai"]["claude"]   # gamla namnet
    return out


def gh_status():
    gh = shutil.which("gh")
    g = {"installed": bool(gh), "ready": False, "detail": "", "login": "gh",
         "url": "https://cli.github.com"}
    if gh:
        rc, so, _ = _run(["gh", "api", "user", "-q", ".login"])
        if rc == 0 and so:
            g["ready"], g["detail"] = True, so
    return g


def login_status(tool):
    """The state of one program after "Log in" (gh or an AI provider) – the guide asks until it is done."""
    from . import ai  # noqa: PLC0415
    return gh_status() if tool == "gh" else ai.status(tool)


def login_command(tool):
    """The command that logs in to a program (gh or an AI provider), or None."""
    from . import ai  # noqa: PLC0415
    if tool == "gh":
        # test mode: token in the test folder, not in the computer's keyring (where the real one is)
        return "gh auth login" + (" --insecure-storage" if TEST_DIR else "")
    p = ai.PROVIDERS.get(tool)
    return p["login"] if p else None


def github_login():
    """The GitHub account from gh (saved in setup.json once the guide has checked it), or None."""
    s = load() or {}
    if s.get("github_user"):
        return s["github_user"]
    user = github_login_now()
    if user:
        save(github_user=user)
    return user


def terminal_command(cmd):
    """The command to open a terminal that runs cmd (for "Log in"), or None.
    Linux/Mac: in test mode the settings folders go along in the command (the terminal may be started by a process that
    has not inherited them, e.g. gnome-terminal-server). Windows: a console window of its own (open_terminal) that gets the environment
    directly (terminal_env) – no `set "…"` in the command, since cmd.exe does not understand Python's quoting (\\")."""
    if sys.platform == "win32":
        return ["cmd.exe", "/k", cmd]
    env = {k: os.environ[k] for k in TEST_ENV} if TEST_DIR else {}
    import shlex  # noqa: PLC0415
    pre = "".join(f"export {k}={shlex.quote(v)}; " for k, v in env.items())
    pre += "unset " + " ".join(TEST_UNSET) + "; " if TEST_DIR else ""
    cmd = pre + cmd
    if sys.platform == "darwin":
        return ["osascript", "-e", f'tell app "Terminal" to do script "{cmd}"']
    for term, args in (("ptyxis", ["--", "sh", "-c"]), ("kgx", ["--", "sh", "-c"]),
                       ("gnome-terminal", ["--", "sh", "-c"]), ("konsole", ["-e", "sh", "-c"]),
                       ("xfce4-terminal", ["-x", "sh", "-c"]), ("xterm", ["-e", "sh", "-c"])):
        if shutil.which(term):
            return [term, *args, f"{cmd}; echo; echo 'Done – close this window.'; read x"]
    return None


def terminal_env():
    """The environment for the terminal: in test mode the test folders and no logins in environment variables."""
    env = dict(os.environ)
    if TEST_DIR:
        env.update({k: os.path.join(TEST_DIR, sub) for k, sub in TEST_ENV.items()})
        for k in TEST_UNSET:
            env.pop(k, None)
    return env


def open_terminal(cmd):
    """Opens a terminal that runs cmd ("Log in"). "" = opened, "none" = no terminal, otherwise the error."""
    argv = terminal_command(cmd)
    if not argv:
        return "none"
    try:
        if sys.platform == "win32":
            subprocess.Popen(argv, env=terminal_env(), creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0x10))
        else:
            subprocess.Popen(argv, env=terminal_env(), start_new_session=True)
    except OSError as e:
        return str(e)
    return ""


# ── guide finished ──
def empty_registry(wow_root):
    return {
        "_about": "The list of your WoW addons, written by GoblinAddon. {AddOns} = the game's AddOns folder, "
                  "{workspace} = the folder this file is in.",
        "paths": {"wow_root": wow_root, "AddOns": addons_dir(wow_root), "build_info_product": "wow"},
        "addons": [],
    }


def _t(text, **kw):
    from .i18n import t  # noqa: PLC0415 – i18n imports setup
    return t(text, **kw)


def finish(wow_root, ws, github):
    """Saves the choices. Creates the work folder and an empty registry if there is none; if there is one, only
    the WoW folder is set in it. Returns a list of what was done."""
    done = []
    if not is_wow(wow_root):
        raise ValueError(_t("Not a WoW folder (no .build.info): {path}", path=wow_root))
    ws = os.path.abspath(os.path.expanduser(ws))
    os.makedirs(ws, exist_ok=True)
    reg = os.path.join(ws, REGISTRY_NAME)
    if os.path.isfile(reg):
        set_wow(wow_root, reg)
        done.append(_t("The registry already exists: {path}", path=reg))
    else:
        with open(reg, "w", encoding="utf-8") as f:
            json.dump(empty_registry(wow_root), f, indent=2, ensure_ascii=False)
            f.write("\n")
        done.append(_t("New registry: {path}", path=reg))
    s = {"workspace": ws, "github": "gh" if github else "local"}
    if github:
        user = github_login_now()
        if user:
            s["github_user"] = user
    save(**s)
    return done


def github_login_now():
    rc, so, _ = _run(["gh", "api", "user", "-q", ".login"]) if shutil.which("gh") else (1, "", "")
    return so if rc == 0 and so else None


def set_wow(wow_root, reg=None):
    """Changes the WoW folder in the registry (paths), the rest of the file untouched."""
    reg = reg or registry_path()
    with open(reg, encoding="utf-8") as f:
        text = f.read()
    data = json.loads(text)
    old = data.get("paths", {})
    if old.get("wow_root") == wow_root:
        return
    new_paths = {**old, "wow_root": wow_root, "AddOns": addons_dir(wow_root)}
    for k in ("wow_root", "AddOns"):
        if k in old:
            text = text.replace(json.dumps(old[k], ensure_ascii=False), json.dumps(new_paths[k], ensure_ascii=False), 1)
    data2 = json.loads(text)
    if data2.get("paths", {}).get("wow_root") != wow_root:   # hand-written style did not work – rewrite the whole thing
        data["paths"] = new_paths
        text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    with open(reg, "w", encoding="utf-8") as f:
        f.write(text)
