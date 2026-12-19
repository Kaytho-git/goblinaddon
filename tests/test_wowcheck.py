"""wowcheck.py: GoblinAddon's built-in lint for addons without their own .luacheckrc (syntax + globals)."""
import json
import os
import shutil

from conftest import write
from gcpanel import gitinfo, registry, wowapi, wowcheck


def _addon(name, files):
    reg = registry.load()
    path = os.path.join(reg.addons_dir, name)
    for rel, text in files.items():
        write(os.path.join(path, rel), text)
    return registry.Addon(name=name, repo="", workdir=path, gitdir=None, branch="main", toc=[f"{name}.toc"],
                          tag_prefix=None, version_in_toc=True)


def _index():
    os.makedirs(wowapi.DATA, exist_ok=True)
    with open(wowapi.INDEX, "w") as f:
        json.dump({"globals": ["CreateFrame", "print"], "functions": {"C_Timer.After": {}}, "namespaced": [],
                   "deprecated": {}, "frame_types": ["Frame"]}, f)


def test_own_globals(workspace):
    a = _addon("Own", {
        "Own.toc": "## SavedVariables: OwnDB, OwnCharDB\n",
        "Core.lua": 'Own = {}\nfunction Own_Toggle() end\nlocal f = CreateFrame("Frame", "OwnFrame")\n'
                    'local function x() SLASH_OWN1 = "/own" end\nCreateFont("OwnFont")\n',
        "UI.xml": '<Ui><Frame name="OwnPanel"/><Frame name="$parentChild"/></Ui>',
        "Libs/Lib.lua": "LibGlobal = 1\n"})
    assert wowcheck.own_globals(a) == ["Own", "OwnCharDB", "OwnDB", "OwnFont", "OwnFrame", "OwnPanel",
                                       "Own_Toggle", "SLASH_OWN1"]
    shutil.rmtree(a.workdir)


def test_guarded():
    assert wowcheck.guarded("GetContainerItemID", "if GetContainerItemID then return GetContainerItemID(1, 2) end")
    assert wowcheck.guarded("KEYSTONE_ITEM_ID", "local id = KEYSTONE_ITEM_ID")        # konstant
    assert not wowcheck.guarded("UnitNmae", "print(UnitNmae('player'))")


def test_check(workspace):
    _index()
    a = _addon("Checked", {
        "Checked.toc": "## Version: 1.0.0\n",
        "Checked.lua": 'Checked = {}\nlocal f = CreateFrame("Frame")\nC_Timer.After(1, function() end)\n'
                       'print(UnitNmae("player"))\nfunction Checked.Go() leaked = 1 end\n'
                       'if OldApi then OldApi() end\n'})
    cfg = wowcheck.config_for(a)
    assert cfg and cfg.startswith(wowcheck.DIR) and not os.path.exists(a.path(".luacheckrc"))   # never in the repo
    n, text = gitinfo.luacheck(a)
    names = sorted(r["message"].split("'")[1] for r in wowcheck.parse(text))
    assert names == ["UnitNmae", "leaked"], text                # typo + global by mistake, not OldApi
    rows = wowcheck.parse(text)
    assert rows[0]["file"] == "Checked.lua" and rows[0]["line"] in (4, 5)
    write(a.path(".luacheckrc"), 'std = "lua51"\n')            # own .luacheckrc applies instead
    assert wowcheck.config_for(a) is None and wowcheck.args_for(a) == []
    shutil.rmtree(a.workdir)


def test_no_index(workspace):
    if os.path.exists(wowapi.INDEX):
        os.remove(wowapi.INDEX)
    wowcheck._wow_cache.update(key=None, names=None)
    a = _addon("NoIndex", {"NoIndex.toc": "", "NoIndex.lua": "x = 1\n"})
    assert gitinfo.luacheck(a) is None and wowcheck.args_for(a) == ["--no-config", "--only", "0"]
    shutil.rmtree(a.workdir)
