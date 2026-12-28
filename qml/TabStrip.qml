// The open files as tabs above the editor (FileView, Dec 2026). Click = show, × or middle click = close, right-click = the
// others too, the wheel scrolls. ● = something unsaved (× while the mouse is there). Two files with the same name show the folder.
import QtQuick
import "Goblin" as G

Item {
    id: ts
    property var tabs: []             // [{path}]
    property string current: ""
    property var unsaved: []          // paths
    signal picked(string path)
    signal closed(string path)
    signal closedOthers(string path)

    function label(p) {
        const parts = p.split("/"), n = parts[parts.length - 1];
        const twin = tabs.some(t => t.path !== p && t.path.split("/").pop() === n);
        return twin && parts.length > 1 ? parts[parts.length - 2] + "/" + n : n;
    }
    function reveal() {
        const i = tabs.findIndex(t => t.path === current);
        if (i >= 0) view.positionViewAtIndex(i, ListView.Contain);
    }
    onCurrentChanged: Qt.callLater(reveal)
    onTabsChanged: Qt.callLater(reveal)

    Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: "#161D29" }
    ListView {
        id: view
        anchors.fill: parent
        orientation: ListView.Horizontal
        boundsBehavior: Flickable.StopAtBounds
        clip: true
        model: ts.tabs.map(t => t.path)
        delegate: Item {
            id: tab
            required property string modelData
            readonly property bool on: modelData === ts.current
            readonly property bool dirty: ts.unsaved.indexOf(modelData) >= 0
            width: label.implicitWidth + 40
            height: ts.height
            Rectangle {
                anchors { fill: parent; topMargin: 3; bottomMargin: 1 }
                radius: 4
                color: tab.on ? "#121925" : area.containsMouse || xArea.containsMouse ? "#0F141D" : "transparent"
            }
            Text {
                id: label
                anchors { left: parent.left; leftMargin: 12; verticalCenter: parent.verticalCenter }
                text: ts.label(tab.modelData)
                color: tab.on ? "#E6ECF5" : area.containsMouse ? "#C9D2DE" : "#7D899C"
                font.family: "IBM Plex Mono"
                font.pixelSize: G.Type.meta + 1
            }
            MouseArea {
                id: area
                anchors.fill: parent
                hoverEnabled: true
                acceptedButtons: Qt.LeftButton | Qt.MiddleButton | Qt.RightButton
                cursorShape: Qt.PointingHandCursor
                onClicked: (m) => {
                    if (m.button === Qt.MiddleButton) ts.closed(tab.modelData);
                    else if (m.button === Qt.RightButton) {
                        menu.path = tab.modelData;
                        menu.popup(area, m.x, m.y, [{ "id": "close", "text": qsTr("Close") }, { "id": "others", "text": qsTr("Close the others") }]);
                    } else ts.picked(tab.modelData);
                }
                onWheel: (w) => {
                    const d = w.angleDelta.y || w.angleDelta.x;
                    view.contentX = Math.max(0, Math.min(Math.max(0, view.contentWidth - view.width), view.contentX - d));
                }
            }
            Text {
                anchors { right: parent.right; rightMargin: 9; verticalCenter: parent.verticalCenter }
                visible: tab.dirty || tab.on || area.containsMouse || xArea.containsMouse
                text: tab.dirty && !xArea.containsMouse ? "●" : "×"
                color: tab.dirty && !xArea.containsMouse ? accent.text : xArea.containsMouse ? "#FFFFFF" : "#566173"
                font.family: "IBM Plex Sans"
                font.pixelSize: tab.dirty && !xArea.containsMouse ? G.Type.meta : G.Type.small + 1
                MouseArea {
                    id: xArea
                    anchors { fill: parent; margins: -6 }
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: ts.closed(tab.modelData)
                }
            }
        }
    }
    ContextMenu {
        id: menu
        property string path: ""
        overlay: ts.parent
        onPicked: (id) => id === "close" ? ts.closed(path) : ts.closedOthers(path)
    }
}
