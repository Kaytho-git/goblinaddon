"""quickopen.py + qml/fuzzy.js: Go to file/function."""
import json
import os

from conftest import write
from gcpanel import quickopen, registry

QML = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "qml")


def test_items(tmp_path):
    w = str(tmp_path)
    write(f"{w}/A.toc", "B.lua\n")
    write(f"{w}/B.lua", "local _, addon = ...\nfunction addon.Zed(a) end\nlocal function mine() end\n")
    write(f"{w}/C.lua", "local _, ns = ...\nfunction ns.Other() end\nlocal function hidden() end\n")
    write(f"{w}/Libs/L.lua", "function L() end\n")
    write(f"{w}/icon.tga", "")
    write(f"{w}/.git/config", "")
    a = registry.Addon(name="A", repo="", workdir=w, gitdir=None, branch="main", toc=["A.toc"],
                       tag_prefix=None, version_in_toc=True)
    text = "\nlocal _, addon = ...\nfunction addon.Zed(a) end\nlocal function mine() end\n"   # unsaved: one line further down
    d = quickopen.items(a, "B.lua", text)
    assert d["files"] == ["A.toc", "B.lua", "C.lua", "Libs/L.lua"]
    f = [s for s in d["symbols"] if s[4]]
    assert f == [["addon.Zed", "a", "B.lua", 3, True], ["mine", "", "B.lua", 4, True], ["addon.Other", "", "C.lua", 2, True]]
    assert [s[0] for s in quickopen.items(a)["symbols"] if s[4]] == ["ns.Zed", "ns.Other"]


def test_fuzzy():
    from PySide6.QtCore import QCoreApplication
    from PySide6.QtQml import QJSEngine
    app = QCoreApplication.instance() or QCoreApplication([])
    js = QJSEngine()
    with open(os.path.join(QML, "fuzzy.js"), encoding="utf-8") as f:
        assert not js.evaluate(f.read().replace(".pragma library", "")).isError()

    def pick(q, *rows):
        r = js.evaluate(f"JSON.stringify(pick({json.dumps(rows)}, {json.dumps(q)}, s => s, s => s.lastIndexOf('/') + 1, 9))")
        return json.loads(r.toString())
    assert pick("core", "Config/Reader.lua", "Core/Old.lua", "Score.lua", "Core.lua") == \
        ["Core.lua", "Score.lua", "Core/Old.lua", "Config/Reader.lua"]   # the last: c-o-r-e with other letters between
    assert pick("fb", "Fibber.lua", "FontBook.lua") == ["FontBook.lua", "Fibber.lua"]   # the words' first letters
    assert pick("zz", "Core.lua") == []
    assert pick("", "b", "a") == ["b", "a"]
    del app
