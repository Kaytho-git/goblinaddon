"""The editor and "Open in editor" (the Files tab). Opening a file in an external editor starts the editor and does not
wait for it. save() is the only thing that writes – what the user has written in the editor and saved.

- read(addon, rel): the text for the editor (editor/index.html, Monaco) + the file in the latest commit if it is changed
  (diff view), the checksum (hash) and the encoding. Binary and very large files are not shown.
- save(addon, rel, text, base_hash, encoding, force): writes only if the file on disk still has base_hash
  (otherwise "conflict": someone else – Claude, VS Code – has changed it since it was opened); force = write anyway.
- editors(): the editors on the computer; the choice is saved in setup.json ("editor"), otherwise the first one.
- open_file(addon, rel, line): opens the file in the chosen editor (VS Code/VSCodium with the addon's folder).
- lint(addon, rel, text) / bug_marks(addon, rel, errs): the errors shown on the lines in the editor – luacheck on the text as
  it stands (even unsaved, via stdin; the repo's .luacheckrc applies, without it only syntax errors) and the Lua errors from the game
  (BugSack, bugs.per_addon) that belong to the file.
- ai_prompt(rel, d): the question for the AI from the editor's right-click (explain / fix / ask) + the short line that
  shows in the chat.
- full_path / show_in_folder (the right-click in the Files tab): the file manager selects the file (reveal).
- open_path / reveal: the system's default program and the file manager on Linux, Windows and Mac
  (Linux: xdg-open + org.freedesktop.FileManager1, Windows: os.startfile + explorer /select, Mac: open / open -R).
"""
import hashlib
import os
import re
import shutil
import subprocess
import sys
from urllib.parse import quote

from . import gitinfo, proc, setup, wowcheck
from .i18n import t as tr

MAX_BYTES = 3 * 1024 * 1024

# (id, name, command); {exe} = the program (find_known), {dir} = the addon's folder, {file} = the file, {line} = the line.
# These can open the file at the right line. Custom editors (setup.json "custom_editors") and the system's choice cannot.
KNOWN = [
    ("code", "VS Code", ["{exe}", "{dir}", "-g", "{file}:{line}"]),
    ("codium", "VSCodium", ["{exe}", "{dir}", "-g", "{file}:{line}"]),
    ("kate", "Kate", ["{exe}", "-l", "{line}", "{file}"]),
    ("gnome-text-editor", "Text Editor", ["{exe}", "+{line}", "{file}"]),
    ("gedit", "gedit", ["{exe}", "+{line}", "{file}"]),
    ("system", "", None),   # the system's choice for the file type (open_path; the name is set in QML)
]
OLD_IDS = {"xdg-open": "system"}   # saved in setup.json before 19 Dec 2026
CUSTOM = "custom:"                 # id for a custom editor: custom:<path>

# VS Code and VSCodium outside PATH, and the program behind code.cmd (Windows cannot start a .cmd directly):
# Windows: <installation>\bin\code.cmd → <installation>\Code.exe; Mac: inside the .app (the command code is only in
# PATH if it has been turned on in VS Code).
_VSC = {
    "code": {"exe": "Code.exe", "win": ["Microsoft VS Code"], "app": "Visual Studio Code.app", "bin": "code"},
    "codium": {"exe": "VSCodium.exe", "win": ["VSCodium"], "app": "VSCodium.app", "bin": "codium"},
}


def _win_dirs():
    return [d for d in (os.environ.get("LOCALAPPDATA") and os.path.join(os.environ["LOCALAPPDATA"], "Programs"),
                        os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)")) if d]


def find_known(editor_id):
    """The program for a known editor on this system, or None."""
    v = _VSC.get(editor_id)
    found = shutil.which(editor_id)
    if sys.platform == "win32" and v:
        if found and found.lower().endswith((".cmd", ".bat")):   # …\bin\code.cmd → …\Code.exe
            exe = os.path.join(os.path.dirname(os.path.dirname(found)), v["exe"])
            if os.path.isfile(exe):
                return exe
        for base in _win_dirs():
            for sub in v["win"]:
                exe = os.path.join(base, sub, v["exe"])
                if os.path.isfile(exe):
                    return exe
        return None
    if found and not (sys.platform == "win32" and found.lower().endswith((".cmd", ".bat"))):
        return found
    if sys.platform == "darwin" and v:
        for apps in ("/Applications", os.path.expanduser("~/Applications")):
            exe = os.path.join(apps, v["app"], "Contents", "Resources", "app", "bin", v["bin"])
            if os.path.isfile(exe):
                return exe
    return None


def _custom_list():
    return [e for e in (setup.load() or {}).get("custom_editors", []) if isinstance(e, dict) and e.get("path")]


def _custom_name(path):
    name = os.path.basename(path.rstrip("/\\"))
    return re.sub(r"\.(exe|app|AppImage)$", "", name, flags=re.I) or name


def add_custom(path):
    """Adds a custom editor (the program the user picked). {"ok", "id", "name", "error"}."""
    path = os.path.abspath(path)
    is_app = sys.platform == "darwin" and path.lower().endswith(".app") and os.path.isdir(path)
    if not (is_app or os.path.isfile(path)):
        return {"ok": False, "error": tr("Not a program: {path}", path=path)}
    if sys.platform == "win32" and path.lower().endswith((".cmd", ".bat")):
        return {"ok": False, "error": tr("Choose the program itself (.exe), not a script.")}
    if not is_app and sys.platform != "win32" and not os.access(path, os.X_OK):
        return {"ok": False, "error": tr("Not a program: {path}", path=path)}
    eid = CUSTOM + path
    if not any(CUSTOM + e["path"] == eid for e in _custom_list()):
        setup.save(custom_editors=[*_custom_list(), {"path": path, "name": _custom_name(path)}])
    setup.save(editor=eid)
    return {"ok": True, "id": eid, "name": _custom_name(path), "error": ""}


def remove_custom(editor_id):
    rest = [e for e in _custom_list() if CUSTOM + e["path"] != editor_id]
    changes = {"custom_editors": rest}
    if (setup.load() or {}).get("editor") == editor_id:
        changes["editor"] = None
    setup.save(**changes)
    return True


def _custom_cmd(path):
    """The command for a custom editor: only the file, no line."""
    if sys.platform == "darwin" and path.lower().endswith(".app"):
        return ["open", "-a", path, "{file}"]
    return [path, "{file}"]


LANGS = {".lua": "lua", ".xml": "xml", ".toc": "toc", ".md": "markdown", ".yml": "yaml", ".yaml": "yaml",
         ".py": "python", ".sh": "shell", ".luacheckrc": "lua", ".pkgmeta": "yaml", ".ini": "ini",
         ".json": "gjson"}   # gjson: the page's own colours (Monaco's json needs a worker that is not included)


def lang_of(rel):
    name = os.path.basename(rel).lower()
    if name in LANGS:          # .luacheckrc, .pkgmeta
        return LANGS[name]
    return LANGS.get(os.path.splitext(name)[1], "plaintext")


def _safe(addon, rel):
    """Full path for rel inside the addon's folder, otherwise None (no ../ out of the folder)."""
    root = os.path.realpath(addon.workdir)
    p = os.path.realpath(os.path.join(root, rel))
    return p if p == root or p.startswith(root + os.sep) else None


def _decode(data):
    """(text, encoding) or (None, None) for binary."""
    if b"\0" in data[:8192]:
        return None, None
    try:
        return data.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        return data.decode("latin-1"), "latin-1"


def _text(data):
    return _decode(data)[0]


def _hash(data):
    return hashlib.sha1(data).hexdigest()


def read(addon, rel):
    """{path, lang, text, original, error}; error = "missing" | "binary" | "large" | text."""
    out = {"path": rel, "lang": lang_of(rel), "text": "", "original": None, "error": "", "hash": "",
           "encoding": "utf-8"}
    p = _safe(addon, rel)
    if not p or not os.path.isfile(p):
        out["error"] = "missing"
        return out
    if os.path.getsize(p) > MAX_BYTES:
        out["error"] = "large"
        return out
    try:
        with open(p, "rb") as f:
            data = f.read()
    except OSError as e:
        out["error"] = str(e)
        return out
    text, enc = _decode(data)
    if text is None:
        out["error"] = "binary"
        return out
    out.update(text=text, hash=_hash(data), encoding=enc)
    # changed since the latest commit → that version too (the diff view); new file → none
    r = gitinfo.git(addon, "status", "--porcelain", "--", rel)
    if r.returncode == 0 and r.stdout[:2].strip() and not r.stdout.startswith("??"):
        show = subprocess.run([*gitinfo.GIT, "-C", addon.workdir, "show", f"HEAD:./{rel}"], capture_output=True,
                              env=gitinfo.ENV, **proc.no_window())
        if show.returncode == 0:
            orig = _text(show.stdout)
            if orig is not None and orig != text:
                out["original"] = orig
    return out


def editors():
    """[{id, name, line, custom}] for the editors that exist: the known ones, then custom ones, the system's choice last.
    line = can open the file at the right line."""
    out = [{"id": i, "name": n, "line": True, "custom": False} for i, n, cmd in KNOWN if cmd and find_known(i)]
    out += [{"id": CUSTOM + e["path"], "name": e.get("name") or _custom_name(e["path"]), "line": False, "custom": True}
            for e in _custom_list() if os.path.exists(e["path"])]
    if can_open():
        out.append({"id": "system", "name": "", "line": False, "custom": False})
    return out


def chosen():
    found = editors()
    want = (setup.load() or {}).get("editor")
    want = OLD_IDS.get(want, want)
    return next((e for e in found if e["id"] == want), found[0] if found else None)


def choose(editor_id):
    if any(e["id"] == editor_id for e in editors()):
        setup.save(editor=editor_id)
        return True
    return False


def open_file(addon, rel, line=1):
    """Starts the chosen editor with the file. Error as text, otherwise ""."""
    p = _safe(addon, rel)
    if not p:
        return "outside"
    e = chosen()
    if not e:
        return "none"
    if e["id"] == "system":
        return open_path(p)
    if e["id"].startswith(CUSTOM):
        cmd, exe = _custom_cmd(e["id"][len(CUSTOM):]), None
    else:
        cmd, exe = next(c for i, _, c in KNOWN if i == e["id"]), find_known(e["id"])
        if not exe:
            return "none"
    args = [a.replace("{exe}", exe or "").replace("{dir}", addon.workdir).replace("{file}", p)
            .replace("{line}", str(max(1, int(line or 1)))) for a in cmd]
    try:
        _detach(args)
    except OSError as err:
        return str(err)
    return ""


def full_path(addon, rel):
    """The full path (inside the addon's folder), or ""."""
    return _safe(addon, rel) or ""


def _detach(args):
    """Starts a program that lives on by itself (is not closed with GoblinAddon)."""
    if sys.platform == "win32":
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
        subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=flags, close_fds=True)
    else:
        subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)


def can_open():
    """Is there a way to open files with the system's default program? (Windows and Mac always.)"""
    return sys.platform in ("win32", "darwin") or bool(shutil.which("xdg-open"))


def open_path(path):
    """Opens the file or folder with the system's default program (like a double-click).
    "" = ok, "none" = no way to open, otherwise the error."""
    try:
        if sys.platform == "win32":
            os.startfile(os.path.normpath(path))   # noqa: S606 – exists only on Windows
        elif sys.platform == "darwin":
            _detach(["open", path])
        elif shutil.which("xdg-open"):
            _detach(["xdg-open", path])
        else:
            return "none"
    except OSError as e:
        return str(e)
    return ""


def _freedesktop_show(method, path):
    """Linux: asks the file manager (Nautilus, Dolphin …) to show the file selected. True = it worked."""
    if not shutil.which("gdbus"):
        return False
    uri = "file://" + quote(path)
    try:
        r = subprocess.run(["gdbus", "call", "--session", "--dest", "org.freedesktop.FileManager1",
                            "--object-path", "/org/freedesktop/FileManager1",
                            "--method", f"org.freedesktop.FileManager1.{method}", f"['{uri}']", ""],
                           capture_output=True, timeout=5)
        return r.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def reveal(path):
    """Shows the file selected in the file manager; a folder is opened. Waits at most a few seconds (Linux) – runs in a
    thread. "" = ok, "none" = no file manager, otherwise the error."""
    is_dir = os.path.isdir(path)
    try:
        if sys.platform == "win32":
            if is_dir:
                return open_path(path)
            # /select, and the path together in one argument, with \ – otherwise explorer opens the wrong folder
            _detach(["explorer", "/select," + os.path.normpath(path)])
            return ""
        if sys.platform == "darwin":
            _detach(["open", path] if is_dir else ["open", "-R", path])
            return ""
    except OSError as e:
        return str(e)
    if _freedesktop_show("ShowFolders" if is_dir else "ShowItems", path):
        return ""
    return open_path(path if is_dir else os.path.dirname(path))


def show_in_folder(addon, rel):
    """Shows the file (or folder) in the file manager. A file that does not exist: the folder it would be in (or the
    nearest one that exists). "" = ok, otherwise the error."""
    p = _safe(addon, rel)
    if not p:
        return "outside"
    root = os.path.realpath(addon.workdir)
    target = p
    while not os.path.exists(target) and target != root:
        target = os.path.dirname(target)
    return reveal(target)


def save(addon, rel, text, base_hash, encoding="utf-8", force=False):
    """Writes the text to the file. {ok, hash, error}; error = "conflict" (the file on disk has changed since it was
    opened – nothing is written unless force), "missing", "outside" or the error."""
    p = _safe(addon, rel)
    if not p:
        return {"ok": False, "error": "outside"}
    try:
        with open(p, "rb") as f:
            now = f.read()
    except FileNotFoundError:
        return {"ok": False, "error": "missing"}
    except OSError as e:
        return {"ok": False, "error": str(e)}
    if not force and base_hash and _hash(now) != base_hash:
        return {"ok": False, "error": "conflict"}
    try:
        data = text.encode(encoding or "utf-8")
    except UnicodeEncodeError:
        data = text.encode("utf-8")   # characters not in latin-1: the file becomes utf-8
    try:
        with open(p, "wb") as f:   # the same file (not replaced): permissions and links stay
            f.write(data)
    except OSError as e:
        return {"ok": False, "error": str(e)}
    return {"ok": True, "hash": _hash(data), "error": ""}


LINT_RE = re.compile(r":(\d+):(\d+)-(\d+): \(([EW])(\d+)\) (.*)$")


def lint(addon, rel, text):
    """luacheck on the text (as it stands in the editor). [{line, col, endCol, severity, code, message, source}].
    With .luacheckrc in the repo it applies (also files[...] for the file); without it GoblinAddon's built-in one (wowcheck.py:
    syntax errors and globals with WoW's API allowed), and without a WoW index only syntax errors. Not Lua, no luacheck or an error while running → []."""
    if not rel.lower().endswith(".lua") or not _safe(addon, rel):
        return []
    args = [*proc.luacheck_argv(), "-", "--filename", rel, "--formatter", "plain", "--codes", "--ranges"]
    builtin = not os.path.isfile(addon.path(".luacheckrc"))
    if builtin:   # GoblinAddon's built-in lint with WoW's globals (wowcheck.py), otherwise only syntax errors
        args += wowcheck.args_for(addon)
    try:
        r = subprocess.run(args, cwd=addon.workdir, input=text.encode("utf-8"), capture_output=True, timeout=20,
                           **proc.no_window())
    except (OSError, subprocess.TimeoutExpired):
        return []
    out = []   # luacheck counts columns in characters (åäö = one), the end column is included
    for row in r.stdout.decode("utf-8", "replace").splitlines():
        m = LINT_RE.search(row)
        if not m:
            continue
        if builtin and m.group(4) + m.group(5) == "W113":
            name = re.search(r"'(\w+)'", m.group(6))
            if name and wowcheck.guarded(name.group(1), text):
                continue
        out.append({"line": int(m.group(1)), "col": int(m.group(2)), "endCol": int(m.group(3)) + 1,
                    "severity": "error" if m.group(4) == "E" else "warning", "code": m.group(4) + m.group(5),
                    "message": m.group(6), "source": "luacheck"})
    return out


def _bug_rel(addon, file):
    """"Folder/path.lua" from a BugSack error → the path in the addon's folder (the folder = a toc file's name)."""
    folder, _, sub = file.replace("\\", "/").partition("/")
    if not sub:
        return None
    for t in addon.toc:
        if os.path.splitext(os.path.basename(t))[0].lower() == folder.lower():
            d = os.path.dirname(t)
            return f"{d}/{sub}" if d else sub
    return sub if folder.lower() == addon.name.lower() else None


def bug_marks(addon, rel, errs):
    """The Lua errors from the game that belong to the file, as lines in the editor (the whole line, col 0 = to the end of the line)."""
    want = rel.replace("\\", "/").lower()
    out = []
    for e in errs or []:
        if not e.get("line") or not e.get("file"):
            continue
        r = _bug_rel(addon, e["file"])
        if not r or r.lower() != want:
            continue
        text = re.sub(r"^[^\n]*?:\d+:\s*", "", e.get("message", ""), count=1).strip()
        n = e.get("count") or 1
        out.append({"line": int(e["line"]), "col": 1, "endCol": 0, "severity": "error", "code": "",
                    "message": tr("Lua error in the game (×{n}): {msg}", n=n, msg=text) if n > 1
                    else tr("Lua error in the game: {msg}", msg=text),
                    "source": "BugSack"})
    return out


def ai_prompt(rel, d):
    """(the question, the line shown in the chat) for the editor's right-click. d = {kind: explain|fix|ask, from, to, code,
    problems, question}. The code comes along (the AI reads the file on disk – the editor has saved first)."""
    a, b = int(d.get("from") or 1), int(d.get("to") or d.get("from") or 1)
    where = tr("{file}, line {a}", file=rel, a=a) if a == b else tr("{file}, lines {a}–{b}", file=rel, a=a, b=b)
    fence = "```" + ({"plaintext": "", "gjson": "json"}.get(lang_of(rel), lang_of(rel)))
    code = f"{where}:\n{fence}\n{(d.get('code') or '')[:6000]}\n```"
    problems = "\n".join("- " + p for p in (d.get("problems") or [])[:10])
    kind = d.get("kind")
    if kind == "fix":
        prompt = tr("Fix the problem in this code. Change only what is needed and explain briefly what was wrong.")
        prompt += "\n\n" + code + ("\n\n" + tr("The problems the editor shows:") + "\n" + problems if problems else "")
        return prompt, tr("Fix the problem in {where}", where=where)
    if kind == "ask":
        q = (d.get("question") or "").strip()
        prompt = q + "\n\n" + code + ("\n\n" + tr("The problems the editor shows:") + "\n" + problems if problems else "")
        return prompt, f"{q}  ({where})"
    prompt = tr("Explain briefly what this code does. Don't change anything.") + "\n\n" + code
    return prompt, tr("Explain {where}", where=where)
