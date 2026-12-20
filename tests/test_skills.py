"""The AI's skills (aiskills.py): GoblinAddon's are complete and short, the user's own are added and can replace
one of GoblinAddon's, GoblinAddon's can be turned off, and every CLI gets the active folder."""
import json
import os

from gcpanel import aiskills, claude_run, setup


def test_builtin_skills_are_complete_and_short():
    found = aiskills.found(aiskills.BUILTIN)
    assert {s["name"] for s in found} == {"wow-lua-error", "wow-patch-update", "wow-addon-rules"}
    for s in found:
        assert s["ok"] and os.path.basename(s["dir"]) == s["name"]
        assert len(s["description"]) < 300   # sent with every message


def test_own_skills_replace_and_turn_off():
    path = aiskills.new_skill("WoW Lua Error")
    assert path.endswith(os.path.join("wow-lua-error", "SKILL.md"))
    assert aiskills.new_skill("wow-lua-error") is None   # taken
    aiskills.new_skill("my thing")
    names = [s["name"] for s in aiskills.chosen()]
    assert names.count("wow-lua-error") == 1 and "my-thing" in names
    active = aiskills.build()
    assert json.load(open(os.path.join(active, ".claude-plugin", "plugin.json")))["name"] == "goblinaddon"
    with open(os.path.join(active, "skills", "wow-lua-error", "SKILL.md"), encoding="utf-8") as f:
        assert "What this skill is for" in f.read()   # the user's, not GoblinAddon's
    lst = aiskills.listing()
    assert [b["replaced"] for b in lst["builtin"] if b["name"] == "wow-lua-error"] == [True]
    setup.save(skills_builtin=False)
    assert {s["name"] for s in aiskills.chosen()} == {"wow-lua-error", "my-thing"}
    aiskills.build()
    assert sorted(os.listdir(os.path.join(active, "skills"))) == ["my-thing", "wow-lua-error"]


def test_each_cli_gets_them():
    active = aiskills.build()
    a = claude_run._Claude().argv("q", None, False, [], [], "auto")
    assert a[a.index("--plugin-dir") + 1] == active
    codex = claude_run._Codex().argv("q", None, False, [], [], "auto")[-1]
    agy = claude_run._Agy().argv("q", None, False, [], [], "auto", cwd="/tmp")
    for text in (codex, agy[2]):
        assert "wow-lua-error:" in text and os.path.join(active, "skills") in text
    assert "wow-lua-error" not in claude_run._Codex().argv("q", "sess", False, [], [], "auto")[-1]   # first message only


def test_agy_read_mode_is_a_real_mode():
    """agy knows accept-edits, auto and plan; read-only runs deny every write in the rules instead."""
    a = claude_run._Agy().argv("q", None, True, [], [], "auto", cwd="/tmp")
    assert a[a.index("--mode") + 1] in ("accept-edits", "auto", "plan")
    assert "write_file(*)" in a[a.index("--settings") + 1]
    a = claude_run._Agy().argv("q", None, False, [], [], "auto", cwd="/tmp")
    assert a[a.index("--mode") + 1] == "accept-edits"
