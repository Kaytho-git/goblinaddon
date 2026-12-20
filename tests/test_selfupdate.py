"""The update of the prebuilt program in place (selfupdate.py): download checked against sha256, unpacked next to
the program, and the swap script replaces the folder once the old program has exited, then starts the new one."""
import contextlib
import hashlib
import io
import os
import subprocess
import sys
import tarfile
import threading
import time

import pytest

from gcpanel import release, selfupdate

posix = pytest.mark.skipif(sys.platform == "win32", reason="the sh swap script")


def _program(path, version, marker=None):
    os.makedirs(os.path.join(path, "_internal"))
    with open(os.path.join(path, "_internal", "version"), "w") as f:
        f.write(version)
    exe = os.path.join(path, selfupdate.EXE)
    with open(exe, "w") as f:
        f.write(f"#!/bin/sh\necho started > '{marker}'\n" if marker else "#!/bin/sh\n")
    os.chmod(exe, 0o755)


def _tarball(src_parent, name="GoblinAddon"):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as t:
        t.add(os.path.join(src_parent, name), arcname=name)
    return buf.getvalue()


def _opener(data):
    class R(io.BytesIO):
        headers = {"Content-Length": str(len(data))}
    return lambda req, timeout: contextlib.closing(R(data))


def test_install_root_and_blockers(tmp_path):
    assert selfupdate.install_root("/Applications/GoblinAddon.app/Contents/MacOS/GoblinAddon", "darwin") \
        == "/Applications/GoblinAddon.app"
    assert selfupdate.install_root("/opt/GoblinAddon/GoblinAddon", "linux") == "/opt/GoblinAddon"
    assert "not a downloaded GoblinAddon" in selfupdate.blockers(str(tmp_path))[0]
    root = tmp_path / "GoblinAddon"
    _program(str(root), "1")
    assert selfupdate.blockers(str(root)) == []


def test_download_is_checked(tmp_path):
    data = b"x" * 3000
    good = "sha256:" + hashlib.sha256(data).hexdigest()
    dest = str(tmp_path / "d" / "file")
    seen = []
    selfupdate.download("https://x", dest, len(data), good, lambda d, s: seen.append(d), opener=_opener(data))
    assert open(dest, "rb").read() == data and seen[-1] == 3000
    with pytest.raises(OSError, match="sha256"):
        selfupdate.download("https://x", dest + "2", len(data), "sha256:00", opener=_opener(data))
    assert not os.path.exists(dest + "2")


@posix
def test_update_and_swap(tmp_path, monkeypatch):
    monkeypatch.setattr(selfupdate, "SCRIPTS", str(tmp_path / "scripts"))
    root = str(tmp_path / "apps" / "GoblinAddon")
    _program(root, "1")
    marker = str(tmp_path / "started")
    newsrc = tmp_path / "build"
    _program(str(newsrc / "GoblinAddon"), "2", marker)
    data = _tarball(str(newsrc))
    info = {"latest": "app-v9.0.0", "asset": {"name": "GoblinAddon-linux.tar.gz", "url": "https://x",
                                              "size": len(data), "digest": "sha256:" + hashlib.sha256(data).hexdigest()}}
    monkeypatch.setattr(selfupdate.net, "urlopen", _opener(data))
    p = selfupdate.plan(info, root=root, platform="linux")
    assert p.ok and "app-v9.0.0" in release.describe(p)
    release.execute(p, None)
    assert selfupdate.ready(root)
    assert open(os.path.join(root, "_internal", "version")).read() == "1"   # nothing swapped before the restart
    waiter = subprocess.Popen(["sleep", "0.5"])   # stands for the running GoblinAddon (reaped, as its launcher would)
    threading.Thread(target=waiter.wait, daemon=True).start()
    script = selfupdate.write_script(root, waiter.pid, "linux")
    subprocess.run(["/bin/sh", script], timeout=60, check=True)
    assert open(os.path.join(root, "_internal", "version")).read() == "2"
    assert not os.path.exists(os.path.join(str(tmp_path / "apps"), selfupdate.OLD))
    assert not os.path.exists(os.path.join(str(tmp_path / "apps"), selfupdate.STAGE))
    for _ in range(50):   # the new version was started
        if os.path.exists(marker):
            break
        time.sleep(0.1)
    assert os.path.exists(marker)


def test_wrong_archive_changes_nothing(tmp_path, monkeypatch):
    root = str(tmp_path / "apps" / "GoblinAddon")
    _program(root, "1")
    other = tmp_path / "build" / "Something"
    os.makedirs(other)
    data = _tarball(str(tmp_path / "build"), "Something")
    monkeypatch.setattr(selfupdate.net, "urlopen", _opener(data))
    info = {"asset": {"name": "GoblinAddon-linux.tar.gz", "url": "https://x", "size": len(data), "digest": ""}}
    p = selfupdate.plan(info, root=root, platform="linux")
    assert p.warnings   # no checksum
    with pytest.raises(release.StepError, match="does not contain GoblinAddon"):
        release.execute(p, None)
    assert not selfupdate.ready(root) and open(os.path.join(root, "_internal", "version")).read() == "1"


def test_windows_script_quotes_paths():
    s = selfupdate.swap_script(r"C:\Users\O'Brien\GoblinAddon", 1234, "win32")
    assert "O''Brien" in s and "Wait-Process -Id 1234" in s and "GoblinAddon.exe" in s
