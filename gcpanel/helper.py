"""The helper addon (!GoblinAddon_Helper, Dec 2026): a small, optional addon that comes with GoblinAddon.
- It catches the game's Lua errors for those who do not have BugSack/BugGrabber: its SavedVariables (GoblinAddonHelperDB,
  the same form as BugGrabberDB) and a short line in the chat; bugs.py reads the file like BugGrabber's. With BugGrabber
  installed it leaves the errors to BugGrabber (GoblinAddon reads that file).
- The debug log, always: GoblinAddon_Log(...) in the user's addons → GoblinAddonHelperDB.log (bugs.logs_per_addon).

The source is helper/!GoblinAddon_Helper/; the {…} in it (Interface, the chat texts in the chosen language) are filled
in when it is installed. Installing, updating and removing are release.Plans: the helper's own folder in AddOns only.
"""
import os
import re
import shutil

from . import release, setup, toc
from .i18n import t as tr

FOLDER = "!GoblinAddon_Helper"
SV = "GoblinAddonHelperDB"
VERSION = "1.4.0"
SOURCE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "helper", FOLDER)


def _lua_str(s):
    """Text for inside "…" in Lua."""
    return s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def render(interface):
    """{file name: text} as it is installed: the source with Interface and the texts filled in."""
    fill = {
        "{INTERFACE}": str(interface or ""),
        "{VERSION}": VERSION,
        "{NOTES}": tr("Catches Lua errors for GoblinAddon when BugSack is not installed."),
        "{ONE}": _lua_str(tr("new Lua error in %s – /galog errors shows it (GoblinAddon after /reload).")),
        "{MANY}": _lua_str(tr("%d new Lua errors – /galog errors shows them (GoblinAddon after /reload).")),
        "{ERRORS_EMPTY}": _lua_str(tr("No Lua errors saved.")),
        "{ERRORS_TITLE}": _lua_str(tr("Lua errors")),
        "{ERRORS_PREV}": _lua_str(tr("Previous")),
        "{ERRORS_NEXT}": _lua_str(tr("Next")),
        "{ERRORS_SELECT}": _lua_str(tr("Select all")),
        "{ERRORS_CLEAR}": _lua_str(tr("Clear")),
        "{ERRORS_CLEARED}": _lua_str(tr("The error list is empty.")),
        "{ERRORS_RELOAD}": _lua_str(tr("Reload")),
        "{ERRORS_RELOAD_TEXT}": _lua_str(tr("Reload to send it to GoblinAddon")),
        "{ERRORS_BUGSACK}": _lua_str(tr("BugSack catches the errors – open it with /bugsack.")),
        "{LOG_EMPTY}": _lua_str(tr("The log is empty. Your addons write to it with GoblinAddon_Log(...).")),
    }
    out = {}
    for name in sorted(os.listdir(SOURCE)):
        text = toc.read(os.path.join(SOURCE, name))
        for k, v in fill.items():
            text = text.replace(k, v)
        out[name] = text
    return out


def unfilled(files):
    """Placeholders left in the rendered files ({ERRORS_TITLE} …): the running program is older than the helper's
    source (updated from git but not restarted). Then nothing is installed."""
    return sorted({m for text in files.values() for m in re.findall(r"\{[A-Z_]+\}", text)})


def target(wow_root):
    return os.path.join(setup.addons_dir(wow_root), FOLDER) if wow_root else ""


def has_buggrabber(wow_root):
    return bool(wow_root) and os.path.isdir(os.path.join(setup.addons_dir(wow_root), "!BugGrabber"))


def _read(path):
    try:
        return toc.read(path)
    except (OSError, UnicodeDecodeError):
        return None


def state(wow_root, interface):
    """{status: nowow | missing | current | outdated, buggrabber: bool, folder}. outdated = the installed files
    differ from what GoblinAddon would install (a newer helper, another language, a new Interface)."""
    if not wow_root or not os.path.isdir(setup.addons_dir(wow_root)):
        return {"status": "nowow", "buggrabber": False, "folder": ""}
    dest = target(wow_root)
    version = ""
    if not os.path.isdir(dest):
        status = "missing"
    else:
        want = render(interface)
        status = "current" if all(_read(os.path.join(dest, n)) == t for n, t in want.items()) else "outdated"
        m = re.search(r"^## Version:\s*(\S+)", _read(os.path.join(dest, FOLDER + ".toc")) or "", re.M)
        version = m.group(1) if m else ""
    return {"status": status, "buggrabber": has_buggrabber(wow_root), "folder": dest, "version": version,
            "latest": VERSION}


class Target:
    """release.execute needs an addon for the files' paths – the plan has absolute paths."""
    name = "GoblinAddon Helper"
    workdir = "/"

    @staticmethod
    def path(rel):
        return rel


def install_plan(wow_root, interface):
    """Install or update the helper in AddOns: writes only the files in its own folder."""
    p = release.Plan(tr("Install the GoblinAddon helper"))
    if not wow_root or not os.path.isdir(setup.addons_dir(wow_root)):
        p.blockers.append(tr("The WoW folder is not set (Settings → Change …)."))
        return p, Target
    dest = target(wow_root)
    files = render(interface)
    left = unfilled(files)
    if left:
        p.blockers.append(tr("GoblinAddon was updated but not restarted – restart it, then install the helper. ({left})",
                             left=", ".join(left)))
        return p, Target
    for name, text in files.items():
        path = os.path.join(dest, name)
        old = _read(path) or ""
        if old != text:
            p.files[path] = (old, text)
    p.notes.append(tr("Folder: {path}", path=dest))
    p.notes.append(tr("Catches the game's Lua errors and writes a short line in the chat when one happens. GoblinAddon shows them after /reload, like BugSack's."))  # noqa: E501
    if has_buggrabber(wow_root):
        p.warnings.append(tr("BugSack/BugGrabber is installed: the helper does nothing while it is there – GoblinAddon already reads BugSack's errors."))  # noqa: E501
    if not p.files:
        p.blockers.append(tr("The helper is already installed and up to date."))
    else:
        p.notes.append(tr("Then /reload in the game (or log in) to start it."))
    return p, Target


def _step_remove(dest):
    def run():
        shutil.rmtree(dest)
    return run


def remove_plan(wow_root):
    """Remove the helper's folder from AddOns (its saved errors in WTF are left)."""
    p = release.Plan(tr("Remove the GoblinAddon helper"))
    dest = target(wow_root)
    if not dest or os.path.basename(dest) != FOLDER or not os.path.isdir(dest):
        p.blockers.append(tr("The helper is not installed."))
        return p, Target
    p.commands.append((tr("Delete the folder {path}", path=dest), _step_remove(dest)))
    p.notes.append(tr("GoblinAddon no longer sees Lua errors from the game unless BugSack is installed."))
    return p, Target
