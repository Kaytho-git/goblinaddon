"""The helper addon (helper.py): optional install/update/remove as plans in its own AddOns folder only, and bugs.py
reads its SavedVariables like BugGrabber's."""
import os
import re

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
        code = "\n".join(l for l in text.splitlines() if not l.lstrip().startswith("--"))
        assert not re.search(r"\{[A-Z_]+\}", code)   # every placeholder filled in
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

    for name in helper.ICONS:   # the minimap button's pictures, copied as bytes
        icon = os.path.join(helper.target(root), name)
        with open(icon, "rb") as f:
            assert len(f.read()) >= 18 + 64 * 64 * 4
    os.remove(icon)
    assert helper.state(root, 120107)["status"] == "outdated"
    p, a = helper.install_plan(root, 120107)
    assert p.ok and not p.files and len(p.commands) == 1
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


def test_log_per_addon_and_clear(tmp_path, monkeypatch):
    from types import SimpleNamespace
    root = _wow(tmp_path)
    monkeypatch.setattr(bugs, "LOG_SEEN", str(tmp_path / "log.json"))
    sv = os.path.join(root, setup.FLAVOR, "WTF", "Account", "ACC", "SavedVariables")
    write(os.path.join(sv, "!GoblinAddon_Helper.lua"),
          'GoblinAddonHelperDB = {\n["logSeq"] = 3,\n["log"] = {\n'
          '{\n["n"] = 1,\n["time"] = 1700000000,\n["addon"] = "Foo",\n["file"] = "Core.lua",\n["line"] = 12,\n'
          '["text"] = "hp 42",\n},\n'
          '{\n["n"] = 2,\n["time"] = 1700000001,\n["addon"] = "Other",\n["text"] = "not ours",\n},\n'
          '{\n["n"] = 3,\n["time"] = 1700000001,\n["addon"] = "Foo",\n["text"] = "second \\"quoted\\"",\n},\n'
          '},\n}\n')
    foo = SimpleNamespace(name="Foo", toc=["Foo.toc"])
    logs = bugs.logs_per_addon(root, [foo])
    assert list(logs) == ["Foo"]
    assert [e["text"] for e in logs["Foo"]] == ['second "quoted"', "hp 42"]   # newest first
    assert logs["Foo"][1]["file"] == "Foo/Core.lua" and logs["Foo"][1]["line"] == 12
    assert "Foo/Core.lua:12  hp 42" in bugs.log_prompt("Foo", logs["Foo"])
    bugs.dismiss("Foo", 3, bugs.LOG_SEEN)
    assert bugs.logs_per_addon(root, [foo]) == {}
    assert bugs.load(root) == []   # the log is not errors


def test_old_program_does_not_install_unfilled(tmp_path, monkeypatch):
    """GoblinAddon updated from git but not restarted: the new Lua has placeholders the old program does not fill."""
    root = _wow(tmp_path)
    real = helper.render
    monkeypatch.setattr(helper, "render", lambda i: {**real(i), "Helper.lua": 'local x = "{NEW_TEXT}"'})
    p, _ = helper.install_plan(root, 120107)
    assert not p.ok and "{NEW_TEXT}" in p.blockers[0]
    assert not os.path.exists(helper.target(root))


def test_owner_by_frame_name_without_path():
    """A Lua warning from Blizzard's code names the addon's frame but has no path of the addon."""
    from types import SimpleNamespace
    gcui = SimpleNamespace(name="GoblincakesUI", toc=["GoblincakesUI/GoblincakesUI.toc",
                                                     "GoblincakesUI_Config/GoblincakesUI_Config.toc"])
    other = SimpleNamespace(name="Foo", toc=["Foo.toc"])
    e = {"message": "[LUA_WARNING] ObjectiveTrackerFrame:SetPoint(): Couldn't find region named "
                    "'GoblincakesUIQuestTracker'\n[Interface/AddOns/Blizzard_EditMode/Shared/EditModeManager.lua]:1487: x"}
    assert bugs.owner(e, [other, gcui])[0] is gcui
    assert bugs.owner({"message": "x 'GoblincakesUI_ConfigFrame' y"}, [gcui])[1] == "goblincakesui_config"
    assert bugs.owner({"message": "attempt to call 'nil'"}, [gcui, other]) is None


def test_others_grouped_with_toc_and_report(tmp_path, monkeypatch):
    """Errors in addons that are not the user's: grouped by folder, the toc's title/version/website, a report to
    send to the developer, and Hide hides those that exist now."""
    from types import SimpleNamespace
    root = _wow(tmp_path)
    monkeypatch.setattr(bugs, "SEEN", str(tmp_path / "seen.json"))
    adir = setup.addons_dir(root)
    write(os.path.join(adir, "Bar", "Bar.toc"),
          "## Interface: 120107\n## Title: |cff00ff00Bar|r Tools\n## Version: 2.1\n## X-Website: bar.example\n")
    sv = os.path.join(root, setup.FLAVOR, "WTF", "Account", "ACC", "SavedVariables")
    write(os.path.join(sv, "!GoblinAddon_Helper.lua"),
          'GoblinAddonHelperDB = {\n["errors"] = {\n'
          '{\n["message"] = "Interface/AddOns/Foo/a.lua:3: mine",\n["time"] = 1700000100,\n["counter"] = 1,\n},\n'
          '{\n["message"] = "Interface/AddOns/Bar/b.lua:1: theirs",\n["time"] = 1700000200,\n["counter"] = 4,\n'
          '["stack"] = "[Interface/AddOns/Bar/b.lua]:1: in main chunk",\n},\n'
          '{\n["message"] = "[ADDON_ACTION_BLOCKED] AddOn \'Baz\' tried to call the protected function \'X()\'.",\n'
          '["time"] = 1700000300,\n["counter"] = 1,\n},\n'
          '{\n["message"] = "[LUA_WARNING] x",\n["stack"] = "[Interface/AddOns/Blizzard_EditMode/a.lua]:1: y",\n'
          '["time"] = 1700000400,\n["counter"] = 1,\n},\n'
          '},\n}\n')
    foo = SimpleNamespace(name="Foo", toc=["Foo.toc"])
    got = bugs.others(root, [foo], adir)
    assert set(got) == {"Bar", "Baz", bugs.BLIZZARD}
    info = got["Bar"]["info"]
    assert (info["title"], info["version"], info["website"]) == ("Bar Tools", "2.1", "https://bar.example")
    text = bugs.report(info, got["Bar"]["errors"], "12.1.7")
    assert text.startswith("Lua errors in Bar Tools 2.1 – World of Warcraft 12.1.7")
    assert "theirs  (×4)" in text and "in main chunk" in text
    bugs.dismiss("other:Bar", 1700000200)
    assert "Bar" not in bugs.others(root, [foo], adir)
