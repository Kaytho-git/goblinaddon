"""Update of the prebuilt program in place (update.py finds the release; this replaces the program's folder).

As a release.Plan, shown first: download the file for this system from the release, check it against GitHub's
sha256, unpack it next to the program (same drive, so the swap is a rename). The swap itself needs GoblinAddon
closed – a running program cannot replace its own files (Windows locks them) – so "Restart now" starts a small
script (sh, or PowerShell on Windows) and quits; the script waits for GoblinAddon to exit, renames the old folder
away, puts the new one in its place (and the old one back if that fails), starts the new version and deletes the
old one. Only the program's own folder (or GoblinAddon.app) is touched: settings, chats and addons are elsewhere
(setup.STATE_DIR). Not possible (no write access, not a prebuilt GoblinAddon) → the browser download as before.
"""
import hashlib
import os
import shutil
import subprocess
import sys
import tarfile
import time
import urllib.request
import zipfile

from . import net, proc, release
from .i18n import t as tr
from .registry import STATE_DIR

EXE = "GoblinAddon.exe" if sys.platform == "win32" else "GoblinAddon"


def _exe(plat):
    return "GoblinAddon.exe" if plat == "win32" else "GoblinAddon"

STAGE = ".goblinaddon-update"   # next to the program: the download and the unpacked new version
OLD = ".goblinaddon-old"        # next to the program: the old version during the swap
SCRIPTS = os.path.join(STATE_DIR, "update")
CHUNK = 1 << 20


def install_root(executable=None, platform=None):
    """The folder that is replaced: GoblinAddon/ (Windows, Linux) or GoblinAddon.app (macOS)."""
    exe = os.path.abspath(executable or sys.executable)
    if (platform or sys.platform) == "darwin":
        parts = exe.split(os.sep)
        for i in range(len(parts) - 1, 0, -1):
            if parts[i].endswith(".app"):
                return os.sep.join(parts[:i + 1])
    return os.path.dirname(exe)


def _looks_ours(root, platform=None):
    if (platform or sys.platform) == "darwin":
        return root.endswith(".app") and os.path.isfile(os.path.join(root, "Contents", "MacOS", "GoblinAddon"))
    return os.path.isfile(os.path.join(root, _exe(platform or sys.platform))) and os.path.isdir(os.path.join(root, "_internal"))


def blockers(root, platform=None):
    """Why the program cannot replace itself here ([] = it can)."""
    if not _looks_ours(root, platform):
        return [tr("This is not a downloaded GoblinAddon ({path}) – download the new version instead.", path=root)]
    parent = os.path.dirname(root)
    if not (os.access(parent, os.W_OK) and os.access(root, os.W_OK)):
        return [tr("GoblinAddon may not write next to itself ({path}) – download the new version instead, or move GoblinAddon to a folder of your own.", path=parent)]  # noqa: E501
    return []


def paths(root):
    parent = os.path.dirname(root)
    stage = os.path.join(parent, STAGE)
    return {"parent": parent, "stage": stage, "archive": os.path.join(stage, "download"),
            "new": os.path.join(stage, os.path.basename(root)), "old": os.path.join(parent, OLD)}


# ── the steps ──
def download(url, dest, size=0, digest="", progress=None, opener=None):
    """Downloads url to dest, reports (done, size) and checks the sha256 GitHub gives ("sha256:…")."""
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    h = hashlib.sha256()
    done = 0
    req = urllib.request.Request(url, headers={"User-Agent": "GoblinAddon"})
    with (opener or net.urlopen)(req, 60) as r, open(dest + ".part", "wb") as f:
        size = size or int(r.headers.get("Content-Length") or 0)
        while True:
            block = r.read(CHUNK)
            if not block:
                break
            f.write(block)
            h.update(block)
            done += len(block)
            if progress:
                progress(done, size)
    if size and done != size:
        raise OSError(tr("The download stopped at {done} of {size} bytes.", done=done, size=size))
    want = digest.split(":", 1)[1] if digest.startswith("sha256:") else ""
    if want and h.hexdigest() != want:
        os.remove(dest + ".part")
        raise OSError(tr("The downloaded file is not the one on GitHub (sha256 differs) – nothing was changed."))
    os.replace(dest + ".part", dest)


def unpack(archive, stage, name, platform=None):
    """The archive into stage; the program's folder (or .app) must come out as stage/<name>."""
    plat = platform or sys.platform
    target = os.path.join(stage, name)
    shutil.rmtree(target, ignore_errors=True)
    if plat == "darwin":   # ditto keeps the app's symlinks and permissions (zipfile does not)
        r = subprocess.run(["ditto", "-x", "-k", archive, stage], capture_output=True, **proc.kwargs())
        if r.returncode:
            raise OSError((r.stderr or "ditto").strip())
    elif zipfile.is_zipfile(archive):
        with zipfile.ZipFile(archive) as z:
            z.extractall(stage)
    else:
        with tarfile.open(archive) as t:
            try:
                t.extractall(stage, filter="data")
            except TypeError:   # Python without extraction filters
                t.extractall(stage)
    if not _looks_ours(target, plat):
        raise OSError(tr("The download does not contain GoblinAddon as expected – nothing was changed."))


def swap_script(root, pid, platform=None):
    """The script that swaps the folders once GoblinAddon (pid) has exited, and starts the new version."""
    p = paths(root)
    plat = platform or sys.platform
    if plat == "win32":
        q = lambda s: "'" + s.replace("'", "''") + "'"   # noqa: E731 – PowerShell single quotes
        return f"""$ErrorActionPreference = 'Stop'
$root = {q(root)}; $new = {q(p['new'])}; $old = {q(p['old'])}; $stage = {q(p['stage'])}
try {{ Wait-Process -Id {int(pid)} -Timeout 120 -ErrorAction SilentlyContinue }} catch {{}}
if (Test-Path -LiteralPath $old) {{ Remove-Item -LiteralPath $old -Recurse -Force -ErrorAction SilentlyContinue }}
$moved = $false
for ($i = 0; $i -lt 60 -and -not $moved; $i++) {{
  try {{ Move-Item -LiteralPath $root -Destination $old; $moved = $true }} catch {{ Start-Sleep -Milliseconds 500 }}
}}
if ($moved) {{
  try {{ Move-Item -LiteralPath $new -Destination $root }} catch {{ Move-Item -LiteralPath $old -Destination $root }}
}}
Start-Process -FilePath (Join-Path $root '{_exe(plat)}')
Start-Sleep -Seconds 2
Remove-Item -LiteralPath $old -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item -LiteralPath $stage -Recurse -Force -ErrorAction SilentlyContinue
"""
    q = lambda s: "'" + s.replace("'", "'\\''") + "'"   # noqa: E731 – sh single quotes
    start = f"open {q(root)}" if plat == "darwin" else f"nohup {q(os.path.join(root, _exe(plat)))} >/dev/null 2>&1 &"
    return f"""#!/bin/sh
root={q(root)}; new={q(p['new'])}; old={q(p['old'])}; stage={q(p['stage'])}
i=0
while kill -0 {int(pid)} 2>/dev/null && [ $i -lt 240 ]; do sleep 0.5; i=$((i+1)); done
rm -rf "$old"
if mv "$root" "$old"; then
  mv "$new" "$root" || mv "$old" "$root"
fi
{start}
sleep 2
rm -rf "$old" "$stage"
"""


def write_script(root, pid, platform=None):
    plat = platform or sys.platform
    os.makedirs(SCRIPTS, exist_ok=True)
    path = os.path.join(SCRIPTS, "swap.ps1" if plat == "win32" else "swap.sh")
    with open(path, "w", encoding="utf-8-sig" if plat == "win32" else "utf-8", newline="\n") as f:
        f.write(swap_script(root, pid, plat))
    return path


def launch(script, platform=None):
    """Starts the swap script detached (it outlives GoblinAddon). True if it started."""
    plat = platform or sys.platform
    try:
        if plat == "win32":
            flags = 0x00000008 | 0x00000200 | 0x08000000   # DETACHED_PROCESS, NEW_PROCESS_GROUP, NO_WINDOW
            subprocess.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden",
                              "-File", script], creationflags=flags, close_fds=True, cwd=os.path.dirname(script),
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            subprocess.Popen(["/bin/sh", script], start_new_session=True, close_fds=True, cwd="/",
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        return False
    return True


def ready(root=None, platform=None):
    """Is a new version unpacked and waiting for the restart?"""
    root = root or install_root()
    return _looks_ours(paths(root)["new"], platform)


def cleanup(root=None):
    """At start: what a finished (or broken) swap left next to the program."""
    root = root or install_root()
    p = paths(root)
    if os.path.isdir(p["old"]):
        shutil.rmtree(p["old"], ignore_errors=True)
    if os.path.isdir(p["stage"]) and time.time() - os.path.getmtime(p["stage"]) > 86400:
        shutil.rmtree(p["stage"], ignore_errors=True)


def plan(info, root=None, progress=None, platform=None):
    """release.Plan: download, check, unpack (the swap follows at Restart now). Changes nothing."""
    root = root or install_root()
    a = info.get("asset") or {}
    p = release.Plan(tr("Update GoblinAddon"))
    p.blockers += blockers(root, platform)
    if not a.get("url"):
        p.blockers.append(tr("The release has no file for this system."))
    if p.blockers:
        return p
    pp = paths(root)
    mb = str(round((a.get("size") or 0) / 1e6))
    p.notes.append(tr("Version {v}: {name} ({mb} MB) from GitHub, unpacked next to the program in {parent}. Restart now then closes GoblinAddon, puts the new version in place of {root}, starts it and removes the old one. Your settings, chats and addons are not in that folder and stay as they are.",  # noqa: E501
                      v=info.get("latest", "?"), name=a.get("name", "?"), mb=mb, parent=pp["parent"],
                      root=os.path.basename(root)))
    if not a.get("digest"):
        p.warnings.append(tr("GitHub gives no checksum for the file – it is only checked for its size."))
    p.commands.append((tr("Download {name}", name=a.get("name", "?")),
                       lambda: download(a["url"], pp["archive"], a.get("size") or 0, a.get("digest") or "", progress)))
    p.commands.append((tr("Unpack the new version next to the program"),
                       lambda: unpack(pp["archive"], pp["stage"], os.path.basename(root), platform)))
    p.commands.append((tr("Remove the downloaded file (the unpacked version waits for the restart)"),
                       lambda: os.remove(pp["archive"])))
    return p
