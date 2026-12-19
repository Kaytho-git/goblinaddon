// En popup i det lugna utseendet (dec 2026): fönstret bakom mörknar, rutan är tät (#0F141C), rundad, med en svag
// kant – inget glas och ingen accentlinje. Knapparna är Btn (soft / primary).
// Innehållet läggs direkt i Pop { … } (fyller ytan under rubriken); knapparna i `buttons`. Esc / ✕ stänger.
import QtQuick
import "Goblin" as G

FocusScope {
    id: pop
    property string title
    property string sub
    property int boxW: 900
    property int boxH: 760
    property bool locked: false           // medan något körs går den inte att stänga
    property string statusText
    property color statusColor: "#8B98AD"
    property color solidColor: "#0F141C"
    default property alias content: body.data
    property alias buttons: buttonRow.data
    signal closed()
    anchors.fill: parent
    z: 50
    visible: false
    function open() { visible = true; forceActiveFocus(); }
    function close() {
        if (locked)
            return;
        visible = false;
        closed();
    }
    Keys.onEscapePressed: close()

    // fönstret bakom väntar (klick utanför stänger inte – ett ifyllt formulär ska inte försvinna av misstag)
    Rectangle {
        anchors.fill: parent
        color: Qt.rgba(0.02, 0.027, 0.04, 0.6)
        MouseArea { anchors.fill: parent; hoverEnabled: true; acceptedButtons: Qt.AllButtons; onWheel: wheel => wheel.accepted = true }
    }
    Rectangle {
        id: box
        anchors.centerIn: parent
        width: Math.min(pop.boxW, parent.width - 60)
        height: Math.min(pop.boxH, parent.height - 60)
        radius: 8
        color: pop.solidColor
        border.width: 1
        border.color: "#1F2836"
        MouseArea { anchors.fill: parent }   // klick i rutan når inte skiktet bakom
        Column {
            id: head
            x: 26
            y: 22
            width: parent.width - 52 - 40
            spacing: 4
            Text {
                width: parent.width
                elide: Text.ElideRight
                text: pop.title
                color: "#E6ECF5"
                font.family: "Chakra Petch"
                font.weight: Font.DemiBold
                font.pixelSize: 19
            }
            Text {
                width: parent.width
                visible: text !== ""
                wrapMode: Text.Wrap
                text: pop.sub
                color: "#8B98AD"
                font.family: "IBM Plex Sans"
                font.pixelSize: G.Type.small
            }
        }
        // ✕
        Text {
            id: closeX
            anchors { right: parent.right; rightMargin: 22; top: parent.top; topMargin: 18 }
            visible: !pop.locked
            text: "✕"
            color: closeArea.containsMouse ? "#E6ECF5" : "#566173"
            font.pixelSize: 16
            MouseArea {
                id: closeArea
                anchors { fill: parent; margins: -8 }
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: pop.close()
            }
        }
        Item {
            id: body
            anchors { top: head.bottom; topMargin: 18; left: parent.left; leftMargin: 26; right: parent.right
                      rightMargin: 26; bottom: foot.top; bottomMargin: 16 }
        }
        Item {
            id: foot
            anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 20; leftMargin: 26 }
            height: 38
            Text {
                anchors { left: parent.left; right: buttonRow.left; rightMargin: 16; verticalCenter: parent.verticalCenter }
                elide: Text.ElideRight
                text: pop.statusText
                color: pop.statusColor
                font.family: "IBM Plex Sans"
                font.pixelSize: G.Type.small
            }
            Row {
                id: buttonRow
                anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                spacing: 10
            }
        }
    }
}
