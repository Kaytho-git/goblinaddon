"""Add-on to someone else's addon (basedon.py): the copy the AI reads, the watch on the original, New addon →
Builds on … and Add existing that recognises the add-on. The original is never changed."""
import json
import os
import shutil

from conftest import write
from gcpanel import adopt, basedon, newaddon, registry, release


def _orig(name="Orig", version="1.0.0", code="Orig = {}\nfunction Orig:Hook() end\n"):
    reg = registry.load()
    path = os.path.join(reg.addons_dir, name)
    write(os.path.join(path, f"{name}.toc"), f"## Author: Someone\n## Version: {version}\n\nOrig.lua\n")
    write(os.path.join(path, "Orig.lua"), code)
    write(os.path.join(path, "Media", "big.tga"), "x" * 100)
    return reg, path


def test_snapshot_and_watch(workspace):
    reg, path = _orig()
    a = registry.Addon(name="Mine", repo="", workdir="/x", gitdir=None, branch="main", toc=[], tag_prefix=None,
                       version_in_toc=True, builds_on="Orig")
    shutil.rmtree(basedon.ref_dir("Orig"), ignore_errors=True)
    st = basedon.state(reg.addons_dir, a)
    assert st == {"base": "Orig", "installed": True, "now": "1.0.0", "seen": "1.0.0", "changed": False}
    ref = basedon.ref_dir("Orig")
    assert os.path.isfile(os.path.join(ref, "Orig.lua")) and not os.path.exists(os.path.join(ref, "Media"))
    write(os.path.join(path, "Orig.toc"), "## Author: Someone\n## Version: 1.1.0\n\nOrig.lua\n")
    write(os.path.join(path, "Orig.lua"), "Orig = {}\nfunction Orig:HookRenamed() end\n")
    st = basedon.state(reg.addons_dir, a)
    assert st["changed"] and st["seen"] == "1.0.0" and st["now"] == "1.1.0"
    diff = basedon.diff_text(reg.addons_dir, "Orig")
    assert "-function Orig:Hook() end" in diff and "+function Orig:HookRenamed() end" in diff
    assert "1.0.0 → 1.1.0" in basedon.prompt(a, "Orig", st, diff)
    basedon.snapshot(reg.addons_dir, "Orig")
    assert not basedon.state(reg.addons_dir, a)["changed"]
    shutil.rmtree(path)
    assert basedon.state(reg.addons_dir, a)["installed"] is False


def test_newaddon_builds_on(workspace):
    reg, path = _orig("Base", code="Base = {}\n")
    p, a = newaddon.plan(reg, "BaseExtra", title="Extra for Base", notes="", slug="baseextra", interface="110207",
                         builds_on="Base", optional=True)
    assert p.ok, p.blockers
    assert "## OptionalDeps: Base" in p.files["BaseExtra.toc"][1]
    assert "## Builds on Base" in p.files["AGENTS.md"][1]
    entry = json.loads(p.files[registry.REGISTRY][1])["addons"][-1]
    assert entry["builds_on"] == "Base"
    assert not newaddon.plan(reg, "X2", "", "", "x2", "110207", builds_on="NotInstalled")[0].ok
    release.execute(p, a)
    assert registry.load().get("BaseExtra").builds_on == "Base"
    assert open(os.path.join(path, "Base.toc")).read().startswith("## Author: Someone")   # the original untouched


def test_adopt_recognises_addon(workspace):
    reg, _ = _orig("Arrow", code="Arrow = {}\n")
    write(os.path.join(reg.addons_dir, "Arrow_Tracker", "Arrow_Tracker.toc"),
          "## Author: Me\n## Dependencies: Arrow\n## Version: 0.1.0\n")
    write(os.path.join(reg.addons_dir, "Arrow_Tracker", "Tracker.lua"), "-- x\n")
    p, a = adopt.plan(registry.load(), "Arrow_Tracker")
    assert p.ok, p.blockers
    release.execute(p, a)
    assert registry.load().get("Arrow_Tracker").builds_on == "Arrow"
