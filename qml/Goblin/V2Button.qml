// ── v2: a button in the v2 look (Goblin AI v2 first, qml/Goblin since GoblinShare v2 5 Dec) (5 Dec, the user: the top bar's "Stäng chatten" and "+ Ny chatt" looked
// Klassisk) – no frame: a faint light fill as the tiles (white 6 %, lighter under the mouse); primary = accent.dim with
// an accent line underneath, as the menu's chosen row, instead of the full blue. Pressed: 1 px down, as G.FlatButton. ──
import QtQuick

Rectangle {
    id: btn
    property string text
    property bool primary: false
    property bool enabledState: true
    readonly property bool moving: typeof look !== "undefined" && !!look && look.motion === true
    signal clicked()
    readonly property bool hot: area.containsMouse && enabledState
    implicitWidth: label.implicitWidth + 36
    implicitHeight: 38
    opacity: enabledState ? 1 : 0.45
    color: primary ? accent.dim : Qt.rgba(0.9, 0.93, 0.96, hot ? 0.14 : 0.06)
    Behavior on color { enabled: btn.moving; ColorAnimation { duration: 160 } }
    transform: Translate { y: btn.moving && area.pressed ? 1 : 0 }
    // Levande (the user 5 Dec: "har vi inga levande knappar"): under the mouse primary's accent rises from its line and
    // fills the button; the other gets an accent line growing out from the middle of the bottom edge
    Rectangle {
        anchors { bottom: parent.bottom; horizontalCenter: parent.horizontalCenter }
        width: btn.primary || btn.hot ? parent.width : 0
        height: btn.primary && btn.hot ? parent.height : 2
        visible: width > 0
        color: accent.color
        Behavior on width { enabled: btn.moving; NumberAnimation { duration: 200; easing.type: Easing.OutCubic } }
        Behavior on height { enabled: btn.moving; NumberAnimation { duration: 220; easing.type: Easing.OutCubic } }
    }
    Text {
        id: label
        anchors.centerIn: parent
        text: btn.text
        color: btn.primary ? (btn.hot ? accent.on : accent.text) : "#E6ECF5"
        Behavior on color { enabled: btn.moving; ColorAnimation { duration: 200 } }
        font.family: "IBM Plex Sans"
        font.weight: btn.primary ? Font.DemiBold : Font.Normal
        font.pixelSize: Type.small
    }
    MouseArea {
        id: area
        anchors.fill: parent
        enabled: btn.enabledState
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: btn.clicked()
    }
}
