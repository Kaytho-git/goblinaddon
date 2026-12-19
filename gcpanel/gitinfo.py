"""Git och luacheck per addon, samt statusraden i panelen."""
import os
import re
import subprocess
from dataclasses import dataclass, field

from . import proc, toc
from .i18n import t as tr


# Bara filrättigheter ändrade (vanligt på de här diskarna) räknas inte som ändring.
# fileMode: diskarna ger falska rättighetsändringar; quotePath: filnamn med åäö som de är (inte "\303\244…")
GIT = ["git", "-c", "core.fileMode=false", "-c", "core.quotePath=false"]
ENV = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}


def git(addon, *args, check=False):
    r = subprocess.run([*GIT, "-C", addon.workdir, *args], capture_output=True, env=ENV, **proc.kwargs())
    if check and r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {r.stderr.strip() or r.stdout.strip()}")
    return r


def out(addon, *args):
    r = git(addon, *args)
    return r.stdout.strip() if r.returncode == 0 else None


def last_tag(addon):
    if not addon.tagged:
        return None
    return out(addon, "describe", "--tags", "--abbrev=0")


def commits_since(addon, ref):
    """[(kort hash, rubrik)] från ref (exklusive) till HEAD."""
    rng = f"{ref}..HEAD" if ref else "HEAD"
    s = out(addon, "log", "--format=%h%x09%s", rng)
    return [tuple(l.split("\t", 1)) for l in s.splitlines()] if s else []


def same_as_tag(addon, tag, since):
    """True om det finns commits sedan taggen men filerna är desamma som i taggen (dropunreleased.py)."""
    if not tag or not since:
        return False
    return git(addon, "diff", "--quiet", f"{tag}^{{commit}}", "HEAD").returncode == 0


def commit_bodies_since(addon, ref):
    rng = f"{ref}..HEAD" if ref else "-20"
    return out(addon, "log", "--format=- %s%n%b", rng) or ""


def upstream(addon):
    return f"origin/{addon.branch}"


def unpushed(addon):
    s = out(addon, "log", "--format=%h%x09%s", f"{upstream(addon)}..HEAD")
    return [tuple(l.split("\t", 1)) for l in s.splitlines()] if s else []


def behind(addon):
    s = out(addon, "rev-list", "--count", f"HEAD..{upstream(addon)}")
    return int(s) if s else 0


def dirty(addon):
    """(ändrade spårade filer, ospårade filer)."""
    # -z: namnen som de är och åtskilda med \0 (mellanslag, åäö); omdöpt fil: "R  nytt\0gammalt\0"
    parts = git(addon, "status", "--porcelain", "-z", "-uall").stdout.split("\0")
    tracked, untracked = [], []
    i = 0
    while i < len(parts):
        entry = parts[i]
        i += 1
        if len(entry) < 4:
            continue
        code, path = entry[:2], entry[3:]
        (untracked if code == "??" else tracked).append(path)
        if "R" in code or "C" in code:
            i += 1   # det gamla namnet
    return tracked, untracked


def ignored(addon, paths):
    """De av sökvägarna som git ignorerar (.gitignore eller .git/info/exclude) och inte redan spårar."""
    if not paths:
        return []
    r = git(addon, "check-ignore", "--", *paths)
    return [x for x in r.stdout.splitlines() if x] if r.returncode == 0 else []


def current_branch(addon):
    return out(addon, "rev-parse", "--abbrev-ref", "HEAD")


def tag_annotated(addon, tag):
    return out(addon, "cat-file", "-t", tag) == "tag"


def tag_exists(addon, tag):
    return git(addon, "rev-parse", "-q", "--verify", f"refs/tags/{tag}").returncode == 0


def fetch(addon):
    return git(addon, "fetch", "--quiet", "--tags", "origin")


def strip_prefix(addon, tag):
    if tag and addon.tag_prefix and tag.startswith(addon.tag_prefix):
        return tag[len(addon.tag_prefix):]
    return tag


def current_version(addon):
    """Versionen som addonen har nu: ur toc, eller ur senaste taggen när toc har @project-version@."""
    try:
        v = toc.parse_version(toc.read(addon.path(addon.toc[0])))
    except OSError:
        v = None
    if not addon.version_in_toc or (v and v.startswith("@")):
        return strip_prefix(addon, last_tag(addon)) or v
    return v


def luacheck(addon):
    """None = ingen felkoll (ingen .luacheckrc och inget WoW-index), annars (antal varningar, utdata).
    Utan egen .luacheckrc: GoblinAddons inbyggda (wowcheck.py – syntaxfel och globaler)."""
    from . import wowcheck   # noqa: PLC0415
    own = os.path.isfile(addon.path(".luacheckrc"))
    extra = [] if own else wowcheck.args_for(addon)
    if not own and "--config" not in extra:
        return None
    try:
        r = subprocess.run([*proc.luacheck_argv(), ".", *extra, "--formatter", "plain", "--codes", "-q"],
                           cwd=addon.workdir, capture_output=True, timeout=180, **proc.kwargs())
    except (OSError, subprocess.TimeoutExpired) as e:
        return (-1, str(e))
    lines = [l for l in r.stdout.splitlines() if l.strip()]
    if r.returncode >= 2 and not lines:
        return (-1, r.stderr.strip())
    if not own:
        def read(rel):
            try:
                with open(addon.path(rel), encoding="utf-8", errors="replace") as f:
                    return f.read()
            except OSError:
                return ""
        lines = wowcheck.drop_guarded(lines, read)
    return (len(lines), "\n".join(lines))


@dataclass
class Status:
    version: str | None = None
    tag: str | None = None
    since_tag: list = field(default_factory=list)
    same_as_tag: bool = False   # commits sedan taggen som inte ändrar något (kan tas bort: dropunreleased.py)
    unpushed: list = field(default_factory=list)
    behind: int = 0
    tracked: list = field(default_factory=list)
    untracked: list = field(default_factory=list)
    toc_missing: list = field(default_factory=list)  # toc-filer utan spelets Interface
    luacheck: tuple | None = None
    recent: list = field(default_factory=list)  # [(hash, datum, rubrik, "3 filer, +20 −5")]
    error: str | None = None


def status(addon, interface, do_fetch=False, do_luacheck=True):
    st = Status()
    if not os.path.isdir(addon.workdir):
        st.error = tr("the working folder is missing")
        return st
    if do_fetch:
        fetch(addon)
    st.tag = last_tag(addon)
    st.version = current_version(addon)
    if st.tag:
        st.since_tag = commits_since(addon, st.tag)
        st.same_as_tag = same_as_tag(addon, st.tag, st.since_tag)
    st.unpushed = unpushed(addon)
    st.behind = behind(addon)
    st.tracked, st.untracked = dirty(addon)
    if interface:
        for t in addon.toc:
            try:
                if interface not in toc.parse_interfaces(toc.read(addon.path(t))):
                    st.toc_missing.append(t)
            except OSError:
                st.toc_missing.append(t)
    st.recent = recent_short(addon, 15)
    if do_luacheck:
        st.luacheck = luacheck(addon)
    return st


def recent_short(addon, n=3):
    """De n senaste commitarna som korta rader, med antal filer och rader."""
    s = out(addon, "log", f"-{n}", "--shortstat", "--date=format:%Y-%m-%d",
            "--format=@@%h%x09%ad%x09%s")
    res = []
    for line in (s or "").splitlines():
        if line.startswith("@@"):
            h, d, subj = (line[2:].split("\t", 2) + ["", ""])[:3]
            res.append([h, d, subj, ""])
        elif line.strip() and res:
            m = [int(x) for x in re.findall(r"(\d+) ", line)]
            files = m[0] if m else 0
            ins = int((re.search(r"(\d+) insertion", line) or [0, 0])[1])
            dels = int((re.search(r"(\d+) deletion", line) or [0, 0])[1])
            res[-1][3] = (tr("1 file") if files == 1 else tr("{n} files", n=files)) + f", +{ins} −{dels}"
    return [tuple(r) for r in res]


def recent(addon, n=3):
    """De n senaste commitarna med filöversikt och diff (text, utan färgkoder)."""
    r = git(addon, "log", f"-{n}", "--no-color", "--stat", "-p", "--date=format:%Y-%m-%d %H:%M",
            "--format=@@commit %h · %ad · %an%n%s%n%n%b")
    return r.stdout if r.returncode == 0 else (r.stderr.strip() or "git log misslyckades")
