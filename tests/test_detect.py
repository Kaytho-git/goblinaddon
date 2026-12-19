"""detect.py: where the version is in the code, .pkgmeta and the whole summary (only reads)."""
from gcpanel import detect


def test_version_files():
    texts = {
        "Core.lua": 'local ADDON_VERSION_FALLBACK = "1.2.3"\nprint("1.2.3")\n',
        "Other.lua": 'local x = "1.2.3"\n',                                   # no version name
        "Two.lua": 'VERSION = "1.2.3"\nOLD_VERSION = "1.2.3"\n',             # two: uncertain, not included
        "Table.lua": 'ns.version = \'1.2.3\'\n',
    }
    found = detect.version_files(texts, "1.2.3")
    assert [f["file"] for f in found] == ["Core.lua", "Table.lua"]
    import re
    m = re.search(found[0]["pattern"], texts["Core.lua"])
    assert m and m.group(1) == "1.2.3"
    assert detect.version_files(texts, "@project-version@") == []
    assert detect.code_files(["Core.lua", "Libs/LibStub/LibStub.lua", "libs/x.lua", "UI/Main.lua"]) == ["Core.lua", "UI/Main.lua"]


def test_pkgmeta():
    p = detect.parse_pkgmeta("""package-as: MyAddon

externals:
  Libs/LibStub: https://repos.curseforge.com/wow/libstub/trunk
  Libs/AceDB-3.0:
    url: https://repos.curseforge.com/wow/ace3/trunk/AceDB-3.0
    tag: latest

ignore:
  - README.md
  - docs  # bara för utveckling
""")
    assert p["package_as"] == "MyAddon"
    assert p["ignore"] == ["README.md", "docs"]
    assert p["externals"] == {"Libs/LibStub": "https://repos.curseforge.com/wow/libstub/trunk",
                              "Libs/AceDB-3.0": "https://repos.curseforge.com/wow/ace3/trunk/AceDB-3.0"}


def test_summary():
    files = {
        "My.toc": "## Interface: 110207\n## Version: 2.0.1\n",
        "My.lua": 'My.VERSION = "2.0.1"\n',
        "Libs/LibStub.lua": 'LIB_VERSION = "2.0.1"\n',
        "CHANGELOG.md": "# My\n\n## 2.0.1 (2026-12-01)\n- fix\n",
        ".github/workflows/release.yml": "on: push",
        ".pkgmeta": "package-as: My\n",
    }
    s = detect.summary(list(files), files.get, ["v1.0.0", "v2.0.1"], ["My.toc"])
    assert s["version"] == "2.0.1" and s["version_in_toc"]
    assert [v["file"] for v in s["version_files"]] == ["My.lua"]          # not in Libs/
    assert s["changelogs"] == [{"file": "CHANGELOG.md", "style": "md-plain"}]
    assert s["release"] and s["tag_prefix"] == "v" and s["pkgmeta"]["package_as"] == "My"
    files["My.toc"] = "## Version: @project-version@\n"
    s = detect.summary(list(files), files.get, [], ["My.toc"])
    assert not s["version_in_toc"] and s["version_files"] == [] and s["tag_prefix"] is None
