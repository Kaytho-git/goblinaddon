"""qml/rows.js: a list's rows are changed in place – only what differs, otherwise the whole list blinks."""
import json
import os

import pytest

QML = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "qml")
SRC = """
import QtQml
import QtQml.Models
import "rows.js" as Rows
QtObject {
    property ListModel m: ListModel { }
    property int gone: 0
    property int added: 0
    property var watch: Connections {
        target: m
        function onRowsRemoved(p, a, b) { gone += b - a + 1; }
        function onRowsInserted(p, a, b) { added += b - a + 1; }
    }
    function run(how, json) {
        gone = added = 0;
        const rows = JSON.parse(json);
        if (how === "grow") Rows.grow(m, rows); else Rows.sync(m, rows, r => r[0]);
        const out = [];
        for (let i = 0; i < m.count; i++) out.push(JSON.parse(m.get(i).d));
        return JSON.stringify([out, added, gone]);
    }
}
"""


@pytest.fixture
def run():
    from PySide6.QtCore import QCoreApplication, QUrl
    from PySide6.QtQml import QQmlComponent, QQmlEngine
    app = QCoreApplication.instance() or QCoreApplication([])
    engine = QQmlEngine()
    comp = QQmlComponent(engine)
    comp.setData(SRC.encode(), QUrl.fromLocalFile(os.path.join(QML, "test.qml")))
    obj = comp.create()
    assert obj is not None, comp.errorString()
    yield lambda how, rows: json.loads(obj.run(how, json.dumps(rows)))
    del obj, comp, engine, app


def test_sync(run):
    a, b, c = ["a", 1], ["b", 1], ["c", 1]
    assert run("sync", [a, b, c]) == [[a, b, c], 3, 0]
    assert run("sync", [a, ["b", 2], c]) == [[a, ["b", 2], c], 0, 0]   # changed in place
    assert run("sync", [c, a, ["b", 2]]) == [[c, a, ["b", 2]], 0, 0]   # moved
    assert run("sync", [c, ["n", 1], a]) == [[c, ["n", 1], a], 1, 1]
    assert run("sync", [a, a]) == [[a, a], 1, 2]                       # the same key twice
    assert run("sync", []) == [[], 0, 2]


def test_grow(run):
    x, y, z = ["you", "hi"], ["tool", "Edit"], ["claude", "done"]
    assert run("grow", [x, y]) == [[x, y], 2, 0]
    assert run("grow", [x, y, z]) == [[x, y, z], 1, 0]   # only the new line
    assert run("grow", [x, y, z]) == [[x, y, z], 0, 0]
    assert run("grow", [z]) == [[z], 1, 3]               # another chat
