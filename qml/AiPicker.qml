// The AI choice in the chat's heading: one button per choice (AI, model, effort) that drops down a list. The model can also
// be a name of its own (the lists get old) when the provider allows it (custom). The values and the names come
// from backend.aiChoice (gcpanel/ai.py: the provider table), so more providers are just new entries there.
// No frames (the v2 recipe): dense tone, the accent line at the top, chosen row in accent.dim with the accent line on the left.
import QtQuick
import "Goblin" as G

Row {
    id: picker
    property Item overlay          // where the list is placed (the page), so that it ends up above the chat
    readonly property var ai: JSON.parse(backend.aiChoice)
    readonly property var prov: ai.providers[ai.provider]
    property string open: ""       // "" | "provider" | "model" | "effort"
    readonly property var provRows: Object.keys(ai.providers).map(k => [k, ai.providers[k].name])
    spacing: 8

    function rowsOf(table) { return table === "providers" ? provRows : prov[table]; }
    function nameOf(table, v) {
        for (const r of rowsOf(table)) if (r[0] === v) return qsTr(r[1]);
        return v;
    }

    Repeater {
        model: [["provider", "providers", qsTr("AI")], ["model", "models", qsTr("Model")], ["effort", "efforts", qsTr("Effort")]]
        Rectangle {
            id: btn
            required property var modelData
            visible: modelData[0] !== "effort" || picker.prov.efforts.length > 1
            readonly property bool hot: btnArea.containsMouse || picker.open === modelData[0]
            signal clicked()
            implicitWidth: btnRow.implicitWidth + 20
            implicitHeight: 32
            radius: 5
            color: hot ? "#151B26" : "transparent"
            Row {
                id: btnRow
                anchors.centerIn: parent
                spacing: 5
                Text { text: btn.modelData[2]; color: "#566173"; font.family: "IBM Plex Sans"; font.pixelSize: G.Type.small }
                Text {
                    text: picker.nameOf(btn.modelData[1], picker.ai[btn.modelData[0]]) + "  ▾"
                    color: btn.hot ? "#E6ECF5" : "#C9D2DE"
                    font.family: "IBM Plex Sans"
                    font.weight: Font.Medium
                    font.pixelSize: G.Type.small
                }
            }
            MouseArea { id: btnArea; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: btn.clicked() }
            onClicked: {
                if (picker.open === modelData[0]) { picker.open = ""; return; }
                const p = btn.mapToItem(picker.overlay, 0, btn.height + 4);
                list.x = Math.min(p.x, picker.overlay.width - list.width - 8);
                list.y = p.y;
                list.key = modelData[0];
                list.rows = picker.rowsOf(modelData[1]);
                custom.text = modelData[0] === "model" && picker.rowsOf("models").every(r => r[0] !== picker.ai.model) ? picker.ai.model : "";
                picker.open = modelData[0];
            }
        }
    }

    // The list: lives in the overlay, closed by a click outside
    Item {
        parent: picker.overlay
        anchors.fill: parent
        visible: picker.open !== ""
        z: 50
        MouseArea { anchors.fill: parent; onClicked: picker.open = "" }
        Rectangle {
            id: list
            property string key
            property var rows: []
            width: 200
            height: col.height + 3
            color: "#131B28"
            Rectangle { width: parent.width; height: 2; color: accent.color }
            MouseArea { anchors.fill: parent }   // a click in the list does not close it
            Column {
                id: col
                y: 3
                width: parent.width
                Repeater {
                    model: list.rows
                    Rectangle {
                        required property var modelData
                        readonly property bool on: picker.ai[list.key] === modelData[0]
                        width: col.width
                        height: 34
                        color: on ? accent.dim : rowArea.containsMouse ? "#1B2536" : "transparent"
                        Rectangle { visible: parent.on || rowArea.containsMouse; width: 3; height: parent.height; color: accent.color }
                        Text {
                            x: 16
                            anchors.verticalCenter: parent.verticalCenter
                            text: qsTr(modelData[1])
                            color: parent.on ? accent.text : "#E6ECF5"
                            font.family: "IBM Plex Sans"
                            font.pixelSize: G.Type.small
                        }
                        MouseArea {
                            id: rowArea
                            anchors.fill: parent
                            hoverEnabled: true
                            onClicked: { backend.setAi(list.key, modelData[0]); picker.open = ""; }
                        }
                    }
                }
                // own model name (e.g. a new one not in the list yet)
                Item {
                    visible: list.key === "model" && !!picker.prov.custom
                    width: col.width
                    height: visible ? 46 : 0
                    G.FlatField {
                        id: custom
                        v2: true
                        v2Color: "#0F141C"
                        x: 8
                        y: 6
                        width: parent.width - 16
                        height: 34
                        fontSize: 13
                        hint: qsTr("Own model name, Enter")
                        onAccepted: { backend.setAi("model", text); picker.open = ""; }
                    }
                }
            }
        }
    }
}
