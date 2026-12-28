// Go to file or function (Dec 2026), like in VS Code: Ctrl+P files, Ctrl+Shift+O (or @ first in the field) the functions in the
// open file, Ctrl+T (or #) the functions in the whole addon. ↑↓ and Enter, Esc or a click outside closes.
// The rows come from backend.quickItems → quickReady (gcpanel/quickopen.py); qml/fuzzy.js picks and orders them.
import QtQuick
import "Goblin" as G
import "fuzzy.js" as Fuzzy

Item {
    id: qo
    property string name: ""
    property string file: ""          // the file in the editor
    property var recent: []           // the open files, the latest first
    property var items: null          // {files, symbols}
    property int seq: 0
    signal openAt(string path, int line)
    signal closed()

    anchors.fill: parent
    visible: false
    z: 70

    readonly property string first: field.text.slice(0, 1)
    readonly property string mode: first === "@" ? "symbols" : first === "#" ? "all" : "files"
    readonly property string query: (mode === "files" ? field.text : field.text.slice(1)).trim()
    readonly property var rows: build(items, mode, query)
    onRowsChanged: list.currentIndex = rows.length ? 0 : -1

    function show(what, addon, path, text) {
        name = addon;
        file = path;
        items = null;
        field.text = what === "symbols" ? "@" : what === "all" ? "#" : "";
        visible = true;
        field.field.forceActiveFocus();
        seq = backend.quickItems(addon, path, text || "");
    }
    function close() { visible = false; closed(); }
    function cut(s) { return Math.max(s.lastIndexOf("."), s.lastIndexOf(":"), s.lastIndexOf("/")) + 1; }
    function build(d, m, q) {
        if (!d) return [];
        if (m === "files") {
            const old = recent.filter(p => p !== file && d.files.indexOf(p) >= 0);
            const all = q ? d.files : old.concat(d.files.filter(p => old.indexOf(p) < 0));
            return Fuzzy.pick(all, q, p => p, p => p.lastIndexOf("/") + 1, 200)
                .map(p => ({ "text": p, "from": p.lastIndexOf("/") + 1, "more": "", "side": "", "file": p, "line": 0 }));
        }
        let l = m === "symbols" ? d.symbols.filter(s => s[2] === file) : d.symbols;
        if (!q || m === "all") {       // variables and fields only when looking for one in the file
            const f = l.filter(s => s[4]);
            if (f.length) l = f;
        }
        return Fuzzy.pick(l, q, s => s[0], s => cut(s[0]), 200)
            .map(s => ({ "text": s[0], "from": cut(s[0]), "more": s[4] ? "(" + s[1] + ")" : "",
                         "side": m === "all" ? s[2] + ":" + s[3] : String(s[3]), "file": s[2], "line": s[3] }));
    }
    function go(i) {
        const r = rows[i];
        if (!r) return;
        visible = false;
        openAt(r.file, r.line);
    }
    Connections {
        target: backend
        function onQuickReady(n, s, json) { if (qo.visible && n === qo.name && s === qo.seq) qo.items = JSON.parse(json); }
    }

    MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons; hoverEnabled: true; onPressed: qo.close(); onWheel: (w) => w.accepted = true }
    Rectangle {
        id: box
        anchors { horizontalCenter: parent.horizontalCenter; top: parent.top; topMargin: 70 }
        width: Math.min(620, parent.width - 48)
        height: field.height + hint.height + 26 + Math.min(list.count, 12) * 28 + (list.count ? 6 : 0)
        radius: 8
        color: "#0F141C"
        border.width: 1
        border.color: "#232C3C"
        MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons }
        G.FlatField {
            id: field
            v2: true
            v2Color: "#0A0E15"
            anchors { top: parent.top; left: parent.left; right: parent.right; margins: 8 }
            height: 36
            fontSize: G.Type.small + 1
            hint: qsTr("Go to file …")
            onAccepted: qo.go(list.currentIndex)
            Keys.onEscapePressed: qo.close()
            Keys.onDownPressed: list.incrementCurrentIndex()
            Keys.onUpPressed: list.decrementCurrentIndex()
        }
        ListView {
            id: list
            anchors { top: field.bottom; topMargin: 6; left: parent.left; right: parent.right; leftMargin: 8; rightMargin: 8 }
            height: Math.min(count, 12) * 28
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            keyNavigationWraps: true
            highlightMoveDuration: 0
            model: qo.rows
            G.FastWheel { flick: list }
            delegate: Rectangle {
                id: row
                required property var modelData
                required property int index
                width: list.width
                height: 28
                radius: 4
                color: ListView.isCurrentItem ? "#1D2533" : rowArea.containsMouse ? "#141A25" : "transparent"
                Text {
                    anchors { left: parent.left; leftMargin: 10; right: side.left; rightMargin: 12; verticalCenter: parent.verticalCenter }
                    elide: Text.ElideRight
                    textFormat: Text.StyledText
                    readonly property string t: row.modelData.text
                    text: "<font color=\"#6B778A\">" + t.slice(0, row.modelData.from) + "</font>" + t.slice(row.modelData.from).replace(/&/g, "&amp;").replace(/</g, "&lt;")
                          + "<font color=\"#566173\">" + row.modelData.more + "</font>"
                    color: "#D9E0EA"
                    font.family: "IBM Plex Mono"
                    font.pixelSize: G.Type.meta + 1
                }
                Text {
                    id: side
                    anchors { right: parent.right; rightMargin: 10; verticalCenter: parent.verticalCenter }
                    text: row.modelData.side
                    color: "#566173"
                    font.family: "IBM Plex Mono"
                    font.pixelSize: G.Type.meta
                }
                MouseArea { id: rowArea; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: qo.go(row.index) }
            }
        }
        Text {
            id: hint
            anchors { left: parent.left; leftMargin: 18; right: parent.right; rightMargin: 18; bottom: parent.bottom; bottomMargin: 8 }
            elide: Text.ElideRight
            text: !qo.items ? qsTr("Reading …")
                  : !qo.rows.length ? qsTr("Nothing found.")
                  : qsTr("@ functions in the file · # functions in the whole addon")
            color: "#566173"
            font.family: "IBM Plex Sans"
            font.pixelSize: G.Type.meta
        }
    }
}
