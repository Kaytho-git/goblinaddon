"""The lint (luacheck) for addons without their own .luacheckrc: a built-in configuration with WoW's globals, so that
anyone who has not written a .luacheckrc still gets more than syntax errors. It is written in state/luacheck/<addon>.luacheckrc,
never in the addon's repo.

Only syntax errors (0xx) and globals (1xx) are checked: typos in an API name and globals set by mistake (taint,
clashes with other addons) – what breaks in the game. Allowed globals:
  - WoW's API, constants and frames from the wowapi index (state/wowapi/index.json, fetched by wowapi.py),
  - the addon's own: SavedVariables in the toc, what is set at the top level in its .lua files (`Name = …`,
    `function Name(`) and named frames in its .xml.
If the repo has a .luacheckrc it applies instead (config_for → None). If there is no wowapi index: None (then only
syntax errors in the editor, as before).
"""
import hashlib
import json
import os
import re

from . import setup, toc, wowapi

DIR = os.path.join(setup.STATE_DIR, "luacheck")
TOP_SET = re.compile(r"^([A-Za-z_]\w*)\s*=(?!=)", re.M)
TOP_FUNC = re.compile(r"^function\s+([A-Za-z_]\w*)\s*[(.:]", re.M)
ANY_SET = re.compile(r"\b((?:SLASH|BINDING_NAME|BINDING_HEADER)_\w+)\s*=(?!=)")
CREATED = re.compile(r"""\bCreate(?:Font\(\s*|Frame\(\s*["']\w+["']\s*,\s*)["']([A-Za-z_]\w*)["']""")
XML_NAME = re.compile(r"<\w+[^>]*?\sname=\"([A-Za-z_]\w*)\"")
SV_RE = re.compile(r"^##\s*SavedVariables(?:PerCharacter)?\s*:\s*(.+?)\s*$", re.M | re.I)
NAME = re.compile(r"^[A-Za-z_]\w*$")
SKIP_DIRS = re.compile(r"(?i)^(libs?|libraries|embeds?|vendor|\.git|\.github|docs|tests)$")

# Frames, fonts and tables only defined in Blizzard's XML (or far into a file): included here until
# the wowapi index has been refetched (build_index includes the XML names since Dec 2026)
COMMON = """UIParent WorldFrame SlashCmdList hash_SlashCmdList DEFAULT_CHAT_FRAME ChatFrame1 GameTooltip ItemRefTooltip
StaticPopupDialogs Minimap MinimapCluster SettingsPanel InterfaceOptionsFrame GameMenuFrame PlayerFrame TargetFrame
FocusFrame PartyFrame CompactRaidFrameContainer ObjectiveTrackerFrame ProfessionsFrame ProfessionsCustomerOrdersFrame
CharacterFrame SpellBookFrame PlayerSpellsFrame EncounterJournal WorldMapFrame QuestFrame GossipFrame MerchantFrame
BankFrame ContainerFrameCombinedBags MailFrame AuctionHouseFrame ChallengesFrame PVEFrame LFGListFrame
UISpecialFrames NUM_CHAT_WINDOWS RAID_CLASS_COLORS CUSTOM_CLASS_COLORS LOCALIZED_CLASS_NAMES_MALE
GameFontNormal GameFontNormalSmall GameFontNormalLarge GameFontNormalHuge GameFontHighlight GameFontHighlightSmall
GameFontHighlightLarge GameFontDisable GameFontDisableSmall GameFontRed GameFontGreen GameFontWhite
NumberFontNormal ChatFontNormal SystemFont_Shadow_Med1 Tooltip_Med Tooltip_Small""".split()

_wow_cache = {"key": None, "names": None}


def wow_globals():
    """The names of WoW's globals from the wowapi index (sorted), or None if the index has not been fetched."""
    try:
        st = os.stat(wowapi.INDEX)
    except OSError:
        return None
    key = (st.st_mtime_ns, st.st_size)
    if _wow_cache["key"] == key:
        return _wow_cache["names"]
    try:
        with open(wowapi.INDEX, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return None
    names = set(d.get("globals") or [])
    for k in list(d.get("functions") or {}) + list(d.get("namespaced") or []) + list(d.get("deprecated") or {}):
        names.add(k.split(".")[0].split(":")[0])
    names.update(d.get("frame_types") or [])
    names.update(COMMON)
    names = sorted(n for n in names if NAME.match(n))
    _wow_cache.update(key=key, names=names)
    return names


def own_globals(addon):
    """The addon's own globals: SavedVariables, the top level of the .lua files and named frames in .xml."""
    out = set()
    for t in addon.toc:
        try:
            text = toc.read(addon.path(t))
        except OSError:
            continue
        for m in SV_RE.finditer(text):
            out.update(x.strip() for x in m.group(1).split(",") if NAME.match(x.strip()))
    base = addon.workdir
    for root, dirs, files in os.walk(base):
        dirs[:] = [d for d in dirs if not SKIP_DIRS.match(d)]
        for f in files:
            low = f.lower()
            if not low.endswith((".lua", ".xml")):
                continue
            try:
                with open(os.path.join(root, f), encoding="utf-8", errors="replace") as fh:
                    text = fh.read(2_000_000)
            except OSError:
                continue
            if low.endswith(".lua"):
                out.update(TOP_SET.findall(text))
                out.update(TOP_FUNC.findall(text))
                out.update(ANY_SET.findall(text))
                out.update(CREATED.findall(text))
            else:
                out.update(XML_NAME.findall(text))
    out.discard("_")
    return sorted(out)


def _lua_list(names, per_line=8):
    rows = [", ".join(json.dumps(n) for n in names[i:i + per_line]) for i in range(0, len(names), per_line)]
    return "{\n  " + ",\n  ".join(rows) + "\n}" if rows else "{}"


def config_text(own, wow):
    return (
        "-- Written by GoblinAddon for its error check (the addon has no .luacheckrc of its own).\n"
        "-- Only syntax errors and globals: misspelled API names and globals set by mistake.\n"
        'std = "lua51"\n'
        "max_line_length = false\n"
        "allow_defined_top = true\n"
        'only = {"0", "1"}\n'
        "-- 131 unused global (SLASH_*, functions the toc calls), 122 fields in SlashCmdList/StaticPopupDialogs\n"
        'ignore = {"131", "122"}\n'
        f"globals = {_lua_list(own)}\n"
        f"read_globals = {_lua_list(wow)}\n"
    )


def config_for(addon):
    """The path to the built-in configuration for the addon, or None (own .luacheckrc, no index)."""
    if os.path.isfile(addon.path(".luacheckrc")):
        return None
    wow = wow_globals()
    if not wow:
        return None
    text = config_text(own_globals(addon), wow)
    safe = re.sub(r"[^\w.-]", "_", addon.name) or "addon"
    path = os.path.join(DIR, f"{safe}.luacheckrc")
    digest = hashlib.sha1(text.encode("utf-8")).hexdigest()
    try:
        with open(path + ".sha1", encoding="utf-8") as f:
            if f.read().strip() == digest and os.path.isfile(path):
                return path
    except OSError:
        pass
    os.makedirs(DIR, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)
    with open(path + ".sha1", "w", encoding="utf-8") as f:
        f.write(digest)
    return path


CONSTANT = re.compile(r"^[A-Z][A-Z0-9_]*[A-Z0-9]$")
UNDEFINED = re.compile(r"^(?P<file>.+?):(?P<line>\d+):\d+(?:-\d+)?: \(W113\) accessing undefined variable '(?P<name>\w+)'")


def guarded(name, text):
    """Not an error: a constant in all capitals, or the code itself checks that the name exists (`if X then`, `X and`, `X or`, `not X`, `tonumber(X) or`) –
    backwards-compatible code for an API that has been removed. That is not an error."""
    n = re.escape(name)
    if CONSTANT.match(name):   # CANCEL, STANDARD_TEXT_FONT …: WoW's texts and constants (GlobalStrings)
        return True
    return re.search(rf"\b(?:if|and|or|not|elseif)\s+{n}\b|\b{n}\)?\s+(?:and|or|then|~=|==)", text) is not None


def drop_guarded(lines, read):
    """The lines from luacheck without W113 for names the code itself checks. read(file) -> the file's text."""
    texts, out = {}, []
    for ln in lines:
        m = UNDEFINED.match(ln)
        if m:
            f = m.group("file")
            if f not in texts:
                texts[f] = read(f) or ""
            if guarded(m.group("name"), texts[f]):
                continue
        out.append(ln)
    return out


def args_for(addon):
    """What is added to luacheck's command line: own .luacheckrc → [], built-in → --config, otherwise only syntax."""
    if os.path.isfile(addon.path(".luacheckrc")):
        return []
    path = config_for(addon)
    return ["--config", path] if path else ["--no-config", "--only", "0"]


LINE = re.compile(r"^(?P<file>.+?):(?P<line>\d+):(?P<col>\d+)(?:-\d+)?: \((?P<code>[EW]\d+)\) (?P<msg>.*)$")


def parse(text):
    """luacheck's lines → [{file, line, col, code, message}] (for the list in the window)."""
    out = []
    for ln in (text or "").splitlines():
        m = LINE.match(ln.strip())
        if m:
            out.append({"file": m.group("file").replace("\\", "/").removeprefix("./"), "line": int(m.group("line")),
                        "col": int(m.group("col")), "code": m.group("code"), "message": m.group("msg")})
    return out


def prompt(addon_name, text):
    """The question for the AI: the warnings from the lint."""
    from .i18n import t  # noqa: PLC0415
    head = "The error check (luacheck) reports this in {name}. Fix what is really wrong; an API that no longer exists gets its replacement. If a warning is not a problem, say why and leave the code as it is."  # noqa: E501
    return t(head, name=addon_name) + "\n\n" + "\n".join((text or "").splitlines()[:60])
