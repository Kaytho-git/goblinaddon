// A small right-click menu (the Files tab, Dec 2026). Placed in `overlay` (the page) so that it ends up on top; closed
// by a click outside, Esc or a choice. Style like the popups: dense dark box, faint border, no accent line.
//   ContextMenu { id: menu; overlay: page; onPicked: id => … }
//   menu.popup(item, x, y, [{ "id": "copy", "text": qsTr("Copy path") }, { "sep": true }, …])
import QtQuick
import "Goblin" as G

Item {
    id: cm
    property Item overlay
    property var rows: []
    signal picked(string id)

    parent: overlay
    anchors.fill: parent
    visible: false
    z: 60

    function popup(item, x, y, list) {
        rows = list;
        const p = item.mapToItem(cm.overlay, x, y);
        box.x = Math.max(4, Math.min(p.x, cm.width - box.width - 8));
        box.y = Math.max(4, Math.min(p.y, cm.height - box.height - 8));
        visible = true;
        forceActiveFocus();
    }
    function close() { visible = false; }

    Keys.onEscapePressed: close()
    MouseArea {
        anchors.fill: parent
        acceptedButtons: Qt.LeftButton | Qt.RightButton
        onPressed: cm.close()
    }
    Rectangle {
        id: box
        width: 240
        height: col.height + 8
        radius: 6
        color: "#0F141C"
        border.width: 1
        border.color: "#1F2836"
        MouseArea { anchors.fill: parent; acceptedButtons: Qt.LeftButton | Qt.RightButton }   // a click in the box does not close it
        Column {
            id: col
            x: 4
            y: 4
            width: parent.width - 8
            Repeater {
                model: cm.rows
                Item {
                    id: r
                    required property var modelData
                    width: col.width
                    height: modelData.sep ? 9 : 30
                    Rectangle {
                        visible: !!r.modelData.sep
                        anchors.verticalCenter: parent.verticalCenter
                        x: 8
                        width: parent.width - 16
                        height: 1
                        color: "#1B2331"
                    }
                    Rectangle {
                        visible: !r.modelData.sep
                        anchors.fill: parent
                        radius: 4
                        color: rArea.containsMouse ? "#18202D" : "transparent"
                        Text {
                            x: 10
                            anchors.verticalCenter: parent.verticalCenter
                            width: parent.width - 20
                            elide: Text.ElideRight
                            text: r.modelData.text || ""
                            color: r.modelData.accent ? accent.text : "#D9E0EA"
                            font.family: "IBM Plex Sans"
                            font.pixelSize: G.Type.small
                        }
                        MouseArea {
                            id: rArea
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: { cm.close(); cm.picked(r.modelData.id); }
                        }
                    }
                }
            }
        }
    }
}
