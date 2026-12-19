// Historik: alla tidigare chattar med Claude för en addon, äldst först, en rubrik per session (state/chats/).
import QtQuick
import "Goblin" as G

Pop {
    id: his
    property string name
    property var rows: []
    title: qsTr("%1 – history").arg(name)
    sub: qsTr("Earlier chats with the AI. Read only – the AI does not see them in a new session.")
    boxW: 980
    boxH: 820
    function show(n) {
        name = n;
        const out = [];
        for (const s of JSON.parse(backend.history(n))) {
            out.push(["session", s.when]);
            for (const l of s.lines.slice(-3000))
                out.push(l);
        }
        rows = out;
        open();
        Qt.callLater(list.positionViewAtEnd);
    }
    ListView {
        id: list
        anchors.fill: parent
        rightMargin: 20
        clip: true
        spacing: 10
        boundsBehavior: Flickable.StopAtBounds
        model: his.rows
        G.FastWheel { flick: list }
        delegate: ChatLine {
            required property var modelData
            width: list.width - list.rightMargin
            kind: modelData[0]
            body: modelData[1]
        }
    }
    G.FlatScrollBar { flick: list; margin: 0; trackColor: "transparent" }
    Text {
        anchors.centerIn: parent
        visible: his.rows.length === 0
        text: qsTr("No history yet.")
        color: "#8B98AD"
        font.family: "IBM Plex Sans"
        font.pixelSize: G.Type.body
    }
    buttons: [ Btn { soft: true; implicitHeight: 36; text: qsTr("Close"); onClicked: his.close() } ]
}
