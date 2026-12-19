// The lint (luacheck) for an addon: the warnings in a list, a click opens the file at the line in the editor,
// "Ask the AI to look at them" sends them to the chat (backend.lintAsk). Without its own .luacheckrc GoblinAddon's
// built-in one applies (gcpanel/wowcheck.py: syntax errors and globals).
import QtQuick
import "Goblin" as G

Pop {
    id: lp
    property string name
    property var rows: []
    signal openAt(string path, int line)
    signal ask()
    title: qsTr("%1 – error check").arg(name)
    sub: qsTr("luacheck reads the code without starting the game. Click a line to open the file there.")
    boxW: 900
    boxH: 640
    function show(n) {
        name = n;
        rows = JSON.parse(backend.lintRows(n));
        statusText = rows.length === 1 ? qsTr("1 warning.") : qsTr("%1 warnings.").arg(rows.length);
        statusColor = "#8B98AD";
        open();
    }
    ListView {
        id: list
        anchors.fill: parent
        rightMargin: 16
        clip: true
        spacing: 2
        boundsBehavior: Flickable.StopAtBounds
        model: lp.rows
        G.FastWheel { flick: list }
        delegate: Rectangle {
            required property var modelData
            width: list.width - list.rightMargin
            height: 40
            radius: 6
            color: area.containsMouse ? "#161C27" : "transparent"
            Column {
                anchors { left: parent.left; leftMargin: 10; right: parent.right; rightMargin: 10; verticalCenter: parent.verticalCenter }
                spacing: 1
                Text {
                    width: parent.width
                    elide: Text.ElideRight
                    text: modelData.message
                    color: modelData.code[0] === "E" ? accent.errorBright : "#E6ECF5"
                    font.family: "IBM Plex Sans"
                    font.pixelSize: G.Type.small
                }
                Text {
                    width: parent.width
                    elide: Text.ElideMiddle
                    text: modelData.file + ":" + modelData.line + "  ·  " + modelData.code
                    color: "#5C6880"
                    font.family: "IBM Plex Mono"
                    font.pixelSize: G.Type.meta
                }
            }
            MouseArea {
                id: area
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: { lp.close(); lp.openAt(parent.modelData.file, parent.modelData.line); }
            }
        }
    }
    G.FlatScrollBar { flick: list; margin: 0; trackColor: "transparent" }
    buttons: [
        Btn {
            visible: backend.aiConnected
            primary: true
            implicitHeight: 36
            enabledState: lp.rows.length > 0
            text: qsTr("Ask %1 to look at them").arg(backend.aiName)
            onClicked: { lp.close(); lp.ask(); }
        },
        Btn { soft: true; implicitHeight: 36; text: qsTr("Close"); onClicked: lp.close() }
    ]
}
