// The collapsed list: a narrow strip with the addons' icons (backend.sideCollapsed). At the top the button that expands
// the list again; dot in accent = the addon needs something (status.js), ring = Claude is working; the chosen addon has an
// accent line. The name shows when the mouse is over the icon.
import QtQuick
import QtQuick.Shapes
import "Goblin" as G
import "status.js" as S

Rectangle {
    id: rail
    property var addons: []
    property var icons: ({})
    property var running: []
    property string current
    property string interfaceNo
    property string hoverName
    property real hoverY
    signal picked(string name)
    signal expand()
    signal patch()
    signal update()
    readonly property var upd: JSON.parse(backend.updateInfo)

    Item {
        id: head
        width: parent.width
        height: 60
        Rectangle {
            anchors.centerIn: parent
            width: 32
            height: 32
            radius: 5
            color: expArea.containsMouse ? "#151B26" : "transparent"
            Text {
                anchors.centerIn: parent
                text: "»"
                color: expArea.containsMouse ? accent.text : "#7D899C"
                font.pixelSize: 18
            }
            MouseArea { id: expArea; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: rail.expand() }
        }
    }
    // the patch box (same as the info line's "Patch check" in the expanded list)
    Item {
        id: patchBtn
        anchors.top: head.bottom
        width: parent.width
        height: 44
        Rectangle {
            anchors.centerIn: parent
            width: 32
            height: 32
            radius: 5
            color: patchArea.containsMouse ? "#151B26" : "transparent"
            Shape {   // blixt = patchen
                anchors.centerIn: parent
                width: 24
                height: 24
                scale: 0.8
                preferredRendererType: Shape.CurveRenderer
                ShapePath {
                    strokeColor: patchArea.containsMouse ? accent.text : "#7D899C"
                    strokeWidth: 1.6
                    fillColor: "transparent"
                    joinStyle: ShapePath.MiterJoin
                    PathSvg { path: "M13 3L5 14h6l-1 7 8-11h-6l1-7z" }
                }
            }
            MouseArea {
                id: patchArea
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: rail.patch()
                onContainsMouseChanged: {
                    if (containsMouse) {
                        rail.hoverName = qsTr("Patch check");
                        rail.hoverY = patchBtn.y + patchBtn.height / 2;
                    } else
                        rail.hoverName = "";
                }
            }
        }
    }
    // new version of GoblinAddon (update.py): an accent-filled arrow, only then
    Item {
        id: updBtn
        anchors.top: patchBtn.bottom
        width: parent.width
        height: rail.upd.available ? 44 : 0
        visible: rail.upd.available === true
        Rectangle {
            anchors.centerIn: parent
            width: 32
            height: 32
            radius: 5
            color: updArea.containsMouse ? Qt.lighter(accent.color, 1.12) : accent.color
            Shape {   // arrow down = update
                anchors.centerIn: parent
                width: 24
                height: 24
                scale: 0.8
                preferredRendererType: Shape.CurveRenderer
                ShapePath {
                    strokeColor: accent.on
                    strokeWidth: 1.8
                    fillColor: "transparent"
                    joinStyle: ShapePath.MiterJoin
                    PathSvg { path: "M12 4v12M6 10l6 6 6-6M5 20h14" }
                }
            }
            MouseArea {
                id: updArea
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: rail.update()
                onContainsMouseChanged: {
                    if (containsMouse) {
                        rail.hoverName = qsTr("Update GoblinAddon");
                        rail.hoverY = updBtn.y + updBtn.height / 2;
                    } else
                        rail.hoverName = "";
                }
            }
        }
    }
    Rectangle { anchors { top: updBtn.bottom } width: parent.width; height: 1; color: "#161D29" }

    ListView {
        id: list
        anchors { top: updBtn.bottom; topMargin: 10; bottom: parent.bottom; left: parent.left; right: parent.right }
        clip: true
        spacing: 4
        boundsBehavior: Flickable.StopAtBounds
        model: rail.addons
        delegate: Item {
            id: cell
            required property var modelData
            readonly property var a: modelData
            readonly property bool sel: a.name === rail.current
            width: list.width
            height: 44
            Rectangle { visible: cell.sel; width: 2; height: 28; anchors.verticalCenter: parent.verticalCenter; color: accent.color }
            Rectangle {
                anchors.centerIn: parent
                width: 40
                height: 40
                radius: 6
                color: cell.sel ? "#151B26" : cellArea.containsMouse ? "#11161F" : "transparent"
            }
            AddonIcon {
                anchors.centerIn: parent
                side: 26
                name: cell.a.name
                source: rail.icons[cell.a.name] || ""
                opacity: cell.a.loaded ? 1 : 0.5
            }
            Rectangle {   // needs something
                visible: S.needs(cell.a, rail.interfaceNo)
                x: parent.width / 2 + 9
                y: parent.height / 2 - 15
                width: 8
                height: 8
                radius: 4
                color: accent.color
                border.width: 2
                border.color: rail.color
            }
            Rectangle {   // Claude arbetar
                visible: rail.running.indexOf(cell.a.name) >= 0
                anchors.centerIn: parent
                width: 34
                height: 34
                radius: 17
                color: "transparent"
                border.width: 1.5
                border.color: accent.color
            }
            MouseArea {
                id: cellArea
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: rail.picked(cell.a.name)
                onContainsMouseChanged: {
                    if (containsMouse) {
                        rail.hoverName = cell.a.name;
                        rail.hoverY = cell.mapToItem(rail, 0, cell.height / 2).y;
                    } else if (rail.hoverName === cell.a.name)
                        rail.hoverName = "";
                }
            }
        }
    }

    // the name beside the strip (outside the list, which would otherwise clip it)
    Rectangle {
        visible: rail.hoverName !== ""
        x: rail.width + 6
        y: rail.hoverY - height / 2
        width: tipText.implicitWidth + 16
        height: 26
        radius: 5
        color: "#151B26"
        border.width: 1
        border.color: "#1F2836"
        Text {
            id: tipText
            anchors.centerIn: parent
            text: rail.hoverName
            color: "#E6ECF5"
            font.family: "IBM Plex Sans"
            font.pixelSize: G.Type.small
        }
    }
}
