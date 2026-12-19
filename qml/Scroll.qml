// A thin, still scroll bar for the calm window (G.FlatScrollBar is GOBLINCAKES' thicker one): shows only when there
// is more to scroll, lighter under the mouse, drag the handle.
import QtQuick

Item {
    id: bar
    required property Flickable flick
    readonly property bool needed: flick.visible && flick.contentHeight > flick.height + 1
    anchors { right: flick.right; top: flick.top; bottom: flick.bottom; topMargin: 4; bottomMargin: 4 }
    width: 10
    visible: needed
    z: 2
    Rectangle {
        id: handle
        anchors.right: parent.right
        width: area.containsMouse || area.pressed ? 6 : 4
        radius: width / 2
        height: Math.max(28, bar.flick.visibleArea.heightRatio * bar.height)
        y: bar.flick.visibleArea.yPosition / Math.max(0.0001, 1 - bar.flick.visibleArea.heightRatio) * (bar.height - height)
        color: area.pressed ? accent.color : area.containsMouse ? "#4A5568" : "#222B3A"
    }
    MouseArea {
        id: area
        anchors.fill: parent
        hoverEnabled: true
        property real startY
        property real startContentY
        onPressed: mouse => { startY = mouse.y; startContentY = bar.flick.contentY; }
        onPositionChanged: mouse => {
            if (!pressed) return;
            const room = bar.height - handle.height;
            const span = bar.flick.contentHeight - bar.flick.height;
            if (room > 0)
                bar.flick.contentY = Math.max(0, Math.min(span, startContentY + (mouse.y - startY) / room * span));
        }
    }
}
