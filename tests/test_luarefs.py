"""luarefs.py: where a name is used, and Rename – by scope and table, never by text alone."""
import pytest

from conftest import write
from gcpanel import luarefs, registry

CORE = '''local addonName, ns = ...
local M = {}
ns.Money = M
local count = 0

--- Format in the comment is not the function
function ns.Format(x)
    local count = x      -- another count
    return count
end

function M:Add(n)
    self.total = (self.total or 0) + n
    count = count + n
end

local function helper(frame)
    frame.total = 1      -- a parameter: could be anything
    return "Format"
end
ns["Format"](1)
helper()
'''
OTHER = '''local _, addon = ...
local Money = addon.Money
print(addon.Format(Money.total))
Money:Add(2)
local t = { Format = 1 }
'''


@pytest.fixture
def addon(tmp_path):
    w = str(tmp_path)
    write(f"{w}/A.toc", "## Interface: 110207\n## SavedVariables: ADB\nCore.lua\nOther.lua\n")
    write(f"{w}/Core.lua", CORE)
    write(f"{w}/Other.lua", OTHER)
    write(f"{w}/UI.xml", '<Ui><OnClick method="Format"/></Ui>\n')
    return registry.Addon(name="A", repo="", workdir=w, gitdir=None, branch="main", toc=["A.toc"],
                          tag_prefix=None, version_in_toc=True)


def at(text, what, nth=0):
    """line, column of the nth `what`."""
    i = -1
    for _ in range(nth + 1):
        i = text.index(what, i + 1)
    return text.count("\n", 0, i) + 1, i - text.rfind("\n", 0, i)


def lines(d, part="files"):
    return {f["file"]: [h["line"] for h in f["hits"]] for f in d[part]}


def test_field_across_files(addon):
    d = luarefs.uses(addon, "Core.lua", CORE, *at(CORE, "Format(x)"))
    assert d["name"] == "Format" and not d["error"]
    assert lines(d) == {"Core.lua": [7, 21], "Other.lua": [3]}   # ns.Format, ns["Format"], addon.Format
    assert lines(d, "maybe") == {"Core.lua": [19], "UI.xml": [1]}   # the text "Format", the XML method; not t.Format


def test_local_follows_its_scope(addon):
    outer = luarefs.uses(addon, "Core.lua", CORE, *at(CORE, "count = 0"))
    assert lines(outer) == {"Core.lua": [4, 14]} and outer["total"] == 3
    inner = luarefs.uses(addon, "Core.lua", CORE, *at(CORE, "count = x"))
    assert lines(inner) == {"Core.lua": [8, 9]}


def test_table_handed_over(addon):
    """local M = {} … ns.Money = M: M.total here is addon.Money.total there, and self in M:Add."""
    d = luarefs.uses(addon, "Core.lua", CORE, *at(CORE, "total"))
    assert lines(d) == {"Core.lua": [13], "Other.lua": [3]} and d["total"] == 3
    assert lines(d, "maybe") == {"Core.lua": [18]}   # frame.total: a parameter


def test_rename_field(addon):
    p = luarefs.rename_plan(addon, "Other.lua", *at(OTHER, "Format"), "AsText")
    assert p.ok, p.blockers
    assert "function ns.AsText(x)" in p.files["Core.lua"][1]
    assert 'ns["AsText"](1)' in p.files["Core.lua"][1]
    assert 'return "Format"' in p.files["Core.lua"][1]            # a text: not touched, but listed
    assert "Format in the comment" in p.files["Core.lua"][1]
    assert "addon.AsText(" in p.files["Other.lua"][1]
    assert any("UI.xml:1" in w and "Core.lua:19" in w for w in p.warnings)


def test_rename_local(addon):
    p = luarefs.rename_plan(addon, "Core.lua", *at(CORE, "count = 0"), "sum")
    assert p.ok and list(p.files) == ["Core.lua"]
    new = p.files["Core.lua"][1]
    assert "local sum = 0" in new and "sum = sum + n" in new and "local count = x" in new


@pytest.mark.parametrize("what,nth,new", [
    ("count = 0", 0, "n"),          # n is a parameter where count is used: would be mixed up
    ("count = 0", 0, "end"),        # a keyword
    ("count = 0", 0, "2x"),
    ("Format(x)", 0, "Money"),      # ns.Money already exists
    ("self.total", 0, "this"),      # self from the colon
    ("total = 1", 0, "ns"),         # frame.total on a parameter: new name fine, see below
])
def test_rename_stops(addon, what, nth, new):
    p = luarefs.rename_plan(addon, "Core.lua", *at(CORE, what, nth), new)
    if what == "total = 1":
        assert p.ok and p.warnings   # defined there, the others are listed as not changed
    else:
        assert not p.ok and not p.files


def test_rename_game_and_saved(addon):
    w = addon.workdir
    text = "local _, ns = ...\nADB = ADB or {}\nns.db = ADB\nlocal db = ns.db\ndb.scale = 1\nCreateFrame('Frame')\n"
    write(f"{w}/DB.lua", text)
    assert not luarefs.rename_plan(addon, "DB.lua", *at(text, "CreateFrame"), "Make").ok
    assert not luarefs.rename_plan(addon, "DB.lua", *at(text, "ADB"), "BDB").ok
    p = luarefs.rename_plan(addon, "DB.lua", *at(text, "scale"), "size")
    assert p.ok and any("SavedVariables" in x for x in p.warnings)


def test_broken_file(addon):
    d = luarefs.uses(addon, "Core.lua", "local x = = 1\n", 1, 7)
    assert "line 1" in d["error"]
    write(f"{addon.workdir}/Bad.lua", "function ns.Format( end\n")
    assert not luarefs.rename_plan(addon, "Core.lua", *at(CORE, "Format(x)"), "AsText").ok


def test_syntax():
    text = ("#!shebang\nlocal a <const>, b = 1, 0x1F // 2\ngoto done\nfor i = 1, #a do local q = a[i] end\n"
            "for k, v in pairs(b) do repeat local z = k until z == v end\n::done::\n"
            "local s = [==[ ]] ]==] .. 'x\\'y' --[[ c\n ]] local f = function(...) return ..., nil end\n"
            "f{1; 2}\nf'x':y().z = -a ^ 2\nif a then elseif b then else end\nwhile true do break end\nreturn f\n")
    p = luarefs.Parsed(text)
    assert not p.error
    z = [r for r in p.recs if r[1] == "z" and r[2] == "L"]
    assert len(z) == 2 and z[0][6] == z[1][6]                     # until sees the block's locals
    assert luarefs.Parsed("local x = (1").error == 1


def test_columns_utf16(addon):
    text = 'local _, ns = ...\nlocal s = "😀"; local tail = s\n'
    line, col = 2, text.split("\n")[1].index("tail") + 2          # Monaco counts the emoji as two
    assert luarefs.uses(addon, "Core.lua", text, line, col)["name"] == "tail"
