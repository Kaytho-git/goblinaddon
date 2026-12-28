// Create with AI: what is not committed yet, beside the chat (gcpanel/livechanges.py). Reread while the AI works; only the files
// that differ are touched and the scroll position stays. Click a file name = open it in the editor.
import QtQuick
import "Goblin" as G
import "rows.js" as Rows

Rectangle {
    id: panel
    property string name
    property var addon: null         // reread (a new object) = the files may have changed
    property bool running: false
    property string last             // the latest answer: the same again changes nothing
    property string error
    property int files: 0
    property int added: 0
    property int removed: 0
    signal openFile(string path)
    radius: 4
    color: "#0C1017"
    border.width: 1
    border.color: "#1B2331"
    clip: true

    function read() { if (visible && name) backend.readChanges(name); }
    onVisibleChanged: read()
    onAddonChanged: read()
    onRunningChanged: read()
    onNameChanged: { last = ""; error = ""; files = 0; rows.clear(); flick.contentY = 0; read(); }
    Component.onCompleted: read()
    Timer { interval: 2000; repeat: true; running: panel.running && panel.visible; onTriggered: panel.read() }
    Connections {
        target: backend
        function onChangesReady(n, data) {
            if (n !== panel.name || data === panel.last) return;
            panel.last = data;
            const d = JSON.parse(data);
            panel.error = d.error || "";
            const l = d.error ? [] : d;
            panel.files = l.length;
            panel.added = l.reduce((s, f) => s + f.add, 0);
            panel.removed = l.reduce((s, f) => s + f.del, 0);
            Rows.sync(rows, l, f => f.path);
        }
    }
    ListModel { id: rows }

    component Plain: Text {
        color: "#7D899C"
        font.family: "IBM Plex Sans"
        font.pixelSize: G.Type.small
    }
    component Counts: Row {
        property int add: 0
        property int del: 0
        spacing: 6
        Plain { visible: parent.add > 0; text: "+" + parent.add; color: "#4CB782" }
        Plain { visible: parent.del > 0; text: "−" + parent.del; color: "#F07A6A" }
    }

    Item {
        id: head
        anchors { top: parent.top; left: parent.left; right: parent.right; leftMargin: 16; rightMargin: 16 }
        height: 40
        Plain {
            anchors { left: parent.left; right: sum.left; rightMargin: 10; verticalCenter: parent.verticalCenter }
            elide: Text.ElideRight
            text: qsTr("Not committed yet") + (panel.files === 0 ? "" : " · " + (panel.files === 1 ? qsTr("1 file") : qsTr("%1 files").arg(panel.files)))
        }
        Counts { id: sum; visible: panel.files > 0; add: panel.added; del: panel.removed; anchors { right: parent.right; verticalCenter: parent.verticalCenter } }
    }
    Rectangle { id: line; anchors { top: head.bottom; left: parent.left; right: parent.right; leftMargin: 1; rightMargin: 1 } height: 1; color: "#161D29" }

    Plain {
        visible: panel.files === 0
        anchors { top: line.bottom; topMargin: 16; left: parent.left; right: parent.right; leftMargin: 16; rightMargin: 16 }
        wrapMode: Text.Wrap
        color: "#566173"
        text: panel.error !== "" ? panel.error : panel.last === "" ? qsTr("Reading …") : qsTr("Nothing changed since the latest commit.")
    }

    Flickable {
        id: flick
        anchors { top: line.bottom; left: parent.left; right: parent.right; bottom: parent.bottom; leftMargin: 16; rightMargin: 6; bottomMargin: 1 }
        contentWidth: width
        contentHeight: col.height + 24
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        onContentHeightChanged: contentY = Math.min(contentY, Math.max(0, contentHeight - height))   // something was undone
        G.FastWheel { flick: flick }
        Column {
            id: col
            y: 12
            width: flick.width - 14
            spacing: 18
            Repeater {
                model: rows
                delegate: Column {
                    id: fileRow
                    required property string d
                    readonly property var f: JSON.parse(d)
                    readonly property bool canOpen: f.state !== "deleted" && !f.binary
                    width: col.width
                    spacing: 4
                    Item {
                        width: parent.width
                        height: 22
                        Plain {
                            anchors { left: parent.left; right: info.left; rightMargin: 10; verticalCenter: parent.verticalCenter }
                            elide: Text.ElideMiddle
                            text: fileRow.f.path
                            color: "#E6ECF5"
                            font.weight: Font.Medium
                            font.underline: nameArea.containsMouse && fileRow.canOpen
                        }
                        MouseArea {
                            id: nameArea
                            anchors { left: parent.left; right: info.left; top: parent.top; bottom: parent.bottom }
                            enabled: fileRow.canOpen
                            hoverEnabled: true
                            cursorShape: fileRow.canOpen ? Qt.PointingHandCursor : Qt.ArrowCursor
                            onClicked: panel.openFile(fileRow.f.path)
                        }
                        Row {
                            id: info
                            anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                            spacing: 8
                            Plain { visible: fileRow.f.state !== ""; text: fileRow.f.state === "new" ? qsTr("new file") : qsTr("deleted") }
                            Counts { add: fileRow.f.add; del: fileRow.f.del }
                        }
                    }
                    Plain { visible: fileRow.f.binary; text: qsTr("Not text, or too large to show."); color: "#566173" }
                    TextEdit {
                        visible: fileRow.f.html !== ""
                        width: parent.width
                        readOnly: true
                        selectByMouse: true
                        wrapMode: TextEdit.Wrap
                        textFormat: TextEdit.RichText
                        text: fileRow.f.html
                        color: "#C3CCDA"
                        selectionColor: accent.color
                        font.family: "IBM Plex Mono"
                        font.pixelSize: G.Type.meta + 1
                    }
                }
            }
        }
    }
    Scroll { flick: flick }
}
