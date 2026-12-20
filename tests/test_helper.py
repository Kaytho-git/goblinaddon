"""The helper addon (helper.py): optional install/update/remove as plans in its own AddOns folder only, and bugs.py
reads its SavedVariables like BugGrabber's."""
import os

from conftest import write

from gcpanel import bugs, helper, release, setup


def _wow(tmp_path):
    root = str(tmp_path / "World of Warcraft")
    os.makedirs(setup.addons_dir(root))
    return root


def test_render_fills_everything():
    files = helper.render(120107)
    assert set(files) == {"!GoblinAddon_Helper.toc", "Helper.lua"}
    for text in files.values():
        assert "{" not in "".join(l for l in text.splitlines() if not l.lstrip().startswith("--")
                                  and "{}" not in l and "{ " not in l and "= {" not in l)
    assert "## Interface: 120107" in files["!GoblinAddon_Helper.toc"]
    assert "## SavedVariables: GoblinAddonHelperDB" in files["!GoblinAddon_Helper.toc"]
    assert '"new Lua error in %s' in files["Helper.lua"]


def test_nothing_without_choosing(tmp_path):
    """Nothing is installed by itself: the state only reads."""
    root = _wow(tmp_path)
    assert helper.state(root, 120107)["status"] == "missing"
    assert not os.path.exists(helper.target(root))
    assert helper.state("", 120107)["status"] == "nowow"


def test_install_update_remove(tmp_path):
    root = _wow(tmp_path)
    p, a = helper.install_plan(root, 120107)
    assert p.ok and len(p.files) == 2
    assert all(os.path.dirname(f) == helper.target(root) for f in p.files)
    release.describe(p, a)
    release.execute(p, a)
    assert helper.state(root, 120107)["status"] == "current"

    p, _ = helper.install_plan(root, 120107)
    assert not p.ok   # already up to date

    assert helper.state(root, 120200)["status"] == "outdated"   # a new patch: the toc's Interface
    p, a = helper.install_plan(root, 120200)
    assert list(p.files) == [os.path.join(helper.target(root), "!GoblinAddon_Helper.toc")]
    release.execute(p, a)

    write(os.path.join(setup.addons_dir(root), "Other", "Other.toc"), "## Title: Other\n")
    p, a = helper.remove_plan(root)
    assert p.ok
    release.execute(p, a)
    assert not os.path.exists(helper.target(root))
    assert os.path.exists(os.path.join(setup.addons_dir(root), "Other", "Other.toc"))
    assert not helper.remove_plan(root)[0].ok


def test_buggrabber_warns(tmp_path):
    root = _wow(tmp_path)
    os.makedirs(os.path.join(setup.addons_dir(root), "!BugGrabber"))
    p, _ = helper.install_plan(root, 120107)
    assert p.ok and p.warnings
    assert helper.state(root, 120107)["buggrabber"]


def test_bugs_reads_the_helper(tmp_path):
    root = _wow(tmp_path)
    sv = os.path.join(root, setup.FLAVOR, "WTF", "Account", "ACC", "SavedVariables")
    write(os.path.join(sv, "!GoblinAddon_Helper.lua"),
          'GoblinAddonHelperDB = {\n["session"] = 2,\n["errors"] = {\n{\n'
          '["message"] = "Interface/AddOns/Foo/a.lua:3: boom",\n["time"] = 1700000100,\n["session"] = 2,\n'
          '["counter"] = 3,\n["stack"] = "[Interface/AddOns/Foo/a.lua]:3: in main chunk",\n},\n},\n}\n')
    write(os.path.join(sv, "!BugGrabber.lua"),
          'BugGrabberDB = {\n["errors"] = {\n{\n["message"] = "Interface/AddOns/Bar/b.lua:1: x",\n'
          '["time"] = 1700000000,\n["counter"] = 1,\n},\n},\n}\n')
    errs = bugs.load(root)
    assert [e["message"] for e in errs] == ["Interface/AddOns/Bar/b.lua:1: x", "Interface/AddOns/Foo/a.lua:3: boom"]
    assert len(bugs.stamp(root)) == 2
