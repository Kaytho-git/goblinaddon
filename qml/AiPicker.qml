// AI-valet i chattens rubrik: en knapp per val (AI, modell, effort) som fäller ut en lista. Modellen kan också
// vara ett eget namn (listorna blir gamla) när leverantören tillåter det (custom). Värdena och namnen kommer
// från backend.aiChoice (gcpanel/ai.py: leverantörstabellen), så fler leverantörer blir bara nya poster där.
// Inga ramar (v2-receptet): tät ton, accentlinjen överst, vald rad i accent.dim med accentlinjen till vänster.
import QtQuick
import "Goblin" as G

Row {
    id: picker
    property Item overlay          // där listan läggs (sidan), så att den hamnar över chatten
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

    // Listan: ligger i overlay, stängs av ett klick utanför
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
            MouseArea { anchors.fill: parent }   // klick i listan stänger den inte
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
                // eget modellnamn (t.ex. ett nytt som inte finns i listan än)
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
