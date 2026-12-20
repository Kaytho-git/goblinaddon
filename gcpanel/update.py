"""Update of GoblinAddon itself: is there something new on GitHub, and what is new?

Two ways, depending on how the program runs:
- From source (git clone): `git fetch` against the branch's upstream (e.g. origin/main). The new = commits
  that are there but not here (title + body, without the Co-Authored-By lines). Update = a release.Plan with
  `git pull --ff-only` (shown first) and then a restart. Stops if own changes or own commits are in the way.
- Prebuilt (PyInstaller): the GitHub releases with the tag app-v* (.github/workflows/build.yml) that are newer than
  `gcpanel/version.txt` (written at build). The new = the releases' text (the commit titles since the previous release).
  Download = the file for this system is opened in the browser.
  Without login GitHub's API only works against a public repo; otherwise `gh api` is used if it exists.
check() changes nothing (fetch only updates origin/…, not the files).
"""
import json
import os
import platform
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

from . import gitinfo, net, proc, release
from .i18n import t as tr

REPO = "Kaytho-git/goblinaddon"   # the program's own repo (where the releases app-v* are)
TAG_PREFIX = "app-v"
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERSION_FILE = os.path.join(HERE, "gcpanel", "version.txt")
INSTALL_MARK = "<!-- installation"   # the release text: the installation after this line is shown only on GitHub
TRAILER_RE = re.compile(r"^(Co-Authored-By|Claude-Session|Signed-off-by):", re.I)
ASSET = {"linux": "GoblinAddon-linux.tar.gz", "win32": "GoblinAddon-windows.zip", "darwin": "GoblinAddon-mac.zip"}
TIMEOUT = 30


def frozen():
    return bool(getattr(sys, "frozen", False))


def _git(*args, timeout=TIMEOUT):
    r = subprocess.run([*gitinfo.GIT, "-C", HERE, *args], capture_output=True, env=gitinfo.ENV,
                       timeout=timeout, **proc.kwargs())
    return r.returncode, (r.stdout or "").strip(), (r.stderr or "").strip()


def _parse(tag):
    return tuple(int(n) for n in re.findall(r"\d+", tag or ""))


def version():
    """The version shown: the tag in the built program, otherwise the commit (and the branch) in the source."""
    try:
        with open(VERSION_FILE, encoding="utf-8") as f:
            v = f.read().strip()
            if v:
                return v
    except OSError:
        pass
    if frozen():
        return ""
    rc, sha, _ = _git("rev-parse", "--short", "HEAD", timeout=10)
    return sha if rc == 0 else ""


def _clean_body(body):
    lines = [ln for ln in (body or "").splitlines() if not TRAILER_RE.match(ln.strip())]
    return "\n".join(lines).strip()


def _release_body(body):
    """The release text in the update box: only what is new – not the headings and not the installation at the end."""
    body = (body or "").split(INSTALL_MARK, 1)[0]
    return _clean_body("\n".join(ln for ln in body.splitlines() if not ln.lstrip().startswith("#")))


# ── the source: git ──
def check_git(fetch=True):
    """{kind: "git", available, changes: [{title, body, when, id}], upstream, blockers, current} or {error}."""
    rc, upstream, err = _git("rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}", timeout=10)
    if rc != 0:
        return {"kind": "git", "available": False, "changes": [], "current": version(),
                "error": tr("This copy follows no branch on GitHub – nothing to compare with.")}
    if fetch:
        remote = upstream.split("/", 1)[0]
        rc, _, err = _git("fetch", "--quiet", remote)
        if rc != 0:
            return {"kind": "git", "available": False, "changes": [], "current": version(),
                    "error": tr("Could not reach GitHub: {error}", error=(err.splitlines() or ["?"])[-1])}
    rc, out, _ = _git("log", "--no-merges", "--format=%H%x1f%s%x1f%ct%x1f%b%x1e", "HEAD..@{u}")
    changes = []
    for rec in out.split("\x1e"):
        # str.strip() in _git counts \x1e/\x1f as whitespace – the last commit's empty body may be missing
        parts = rec.strip("\n").split("\x1f")
        if len(parts) < 3 or not parts[0].strip():
            continue
        changes.append({"id": parts[0].strip()[:7], "title": parts[1], "when": int(parts[2].strip() or 0),
                        "body": _clean_body(parts[3] if len(parts) > 3 else "")})
    return {"kind": "git", "available": bool(changes), "changes": changes, "upstream": upstream,
            "current": version(), "blockers": _blockers() if changes else []}


def _blockers():
    out = []
    rc, dirty, _ = _git("status", "--porcelain", "--untracked-files=no", timeout=10)
    if rc == 0 and dirty:
        out.append(tr("GoblinAddon's own files have changes that are not committed – commit or undo them first."))
    rc, ahead, _ = _git("rev-list", "--count", "@{u}..HEAD", timeout=10)
    if rc == 0 and ahead.isdigit() and int(ahead):
        out.append(tr("This copy has {n} commit(s) that are not on GitHub – push them first.", n=int(ahead)))
    return out


def plan(info=None):
    """release.Plan for the update from source (git pull --ff-only). Changes nothing."""
    info = info or check_git(fetch=False)
    p = release.Plan(tr("Update GoblinAddon"))
    n = len(info.get("changes") or [])
    p.notes.append(tr("{n} change(s) from {upstream}. GoblinAddon restarts afterwards.", n=n,
                      upstream=info.get("upstream", "GitHub")))
    p.blockers += info.get("blockers") or []
    if not n:
        p.blockers.append(tr("Already up to date."))
    p.commands.append((tr("Fetch the new version (only if nothing local is in the way)"),
                       [*gitinfo.GIT, "-C", HERE, "pull", "--ff-only"]))
    return p


def requirements_changed(before):
    """True if requirements.txt changed between `before` (commit) and HEAD – then pip may be needed."""
    rc, out, _ = _git("diff", "--name-only", before, "HEAD", "--", "requirements.txt", timeout=10)
    return rc == 0 and bool(out)


# ── prebuilt: GitHub releases ──
def _api(path):
    """GitHub's API without login; private repo (404) → `gh api` if gh exists and is logged in."""
    req = urllib.request.Request(f"https://api.github.com/{path}",
                                 headers={"Accept": "application/vnd.github+json", "User-Agent": "GoblinAddon"})
    try:
        with net.urlopen(req, TIMEOUT) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code not in (401, 403, 404):
            raise
    try:
        r = subprocess.run(proc.resolve(["gh", "api", path]), capture_output=True, timeout=TIMEOUT,
                           env=gitinfo.ENV, **proc.kwargs())
    except (OSError, proc.NotRunnable):
        r = None
    if r is None or r.returncode != 0:
        raise OSError(tr("GitHub does not show the releases (private repository – sign in with gh)."))
    return json.loads(r.stdout)


def check_release():
    """{kind: "release", available, changes: [{title, body, when}], url, current} or with error."""
    cur = version()
    try:
        rels = _api(f"repos/{REPO}/releases?per_page=30")
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        return {"kind": "release", "available": False, "changes": [], "current": cur, "error": str(e)}
    newer = [r for r in rels if r.get("tag_name", "").startswith(TAG_PREFIX) and not r.get("draft")
             and not r.get("prerelease") and _parse(r["tag_name"]) > _parse(cur)]
    newer.sort(key=lambda r: _parse(r["tag_name"]), reverse=True)
    changes = [{"title": r.get("name") or r["tag_name"], "body": _release_body(r.get("body")),
                "when": r.get("published_at", "")} for r in newer]
    url, asset = "", {}
    if newer:
        want = ASSET.get(sys.platform if sys.platform in ASSET else "linux")
        a = next((a for a in newer[0].get("assets", []) if a.get("name") == want), None)
        url = a["browser_download_url"] if a else newer[0].get("html_url", "")
        if a:   # for the update in place (selfupdate.py): the file, its size and GitHub's sha256
            asset = {"name": a.get("name"), "url": a["browser_download_url"], "size": a.get("size") or 0,
                     "digest": a.get("digest") or ""}
    return {"kind": "release", "available": bool(newer), "changes": changes, "current": cur,
            "latest": newer[0]["tag_name"] if newer else cur, "url": url, "asset": asset}


def check():
    """The right kind of check for how the program runs. Never raises."""
    try:
        if frozen():
            return check_release()
        if not os.path.exists(os.path.join(HERE, ".git")):   # .git can be a file (worktree)
            return {"kind": "none", "available": False, "changes": [], "current": version()}
        return check_git()
    except (OSError, subprocess.SubprocessError) as e:
        return {"kind": "error", "available": False, "changes": [], "error": str(e), "current": ""}


def system_text():
    """The system for a bug report, e.g. "Windows 11", "macOS 15.2 (Apple chip)", "Fedora Linux 45"."""
    try:
        if sys.platform == "darwin":
            chip = "Apple chip" if platform.machine() == "arm64" else "Intel"
            return f"macOS {platform.mac_ver()[0]} ({chip})".replace("  ", " ")
        if sys.platform == "win32":
            build = sys.getwindowsversion().build
            return f"Windows {'11' if build >= 22000 else platform.release()} (build {build})"
        try:
            name = platform.freedesktop_os_release().get("PRETTY_NAME") or ""
            return name if "linux" in name.lower() else f"Linux ({name or platform.release()})"
        except OSError:
            return "Linux"
    except Exception:   # never an error in a bug report
        return platform.platform()


def report_url(current):
    """The template for bug reports on GitHub with version, way of running and the system filled in (nothing else is sent)."""
    how = "downloaded program" if frozen() else "source code"
    q = {"template": "bug_report.yml", "version": f"{current or '?'} ({how})", "os": system_text()}
    return f"https://github.com/{REPO}/issues/new?" + urllib.parse.urlencode(q)
