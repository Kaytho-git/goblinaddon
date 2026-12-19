// GOBLINCAKES' button – shared by every own window (Levande utseende step 1, 11 Nov). A window that wants
// other sizes keeps a short `component FlatButton: G.FlatButton { minWidth: …; fontSize: … }` of its own,
// so the look is changed here and nowhere else. The context properties accent (accent.py) and look
// (accent.py: look.living = Levande chosen in Config → Utseende, look.motion = may move) come from the engine.
import QtQuick

Rectangle {
    id: btn
    property string text
    property bool primary: false
    property bool danger: false          // red: on hover (or always with dangerFill)
    property bool dangerFill: false      // Goblin AI's STOPP: filled red
    property bool enabledState: true
    property bool small: false
    // Sizes – the windows differ (Config 150/48/44/15, GoblinRecorder 96/32/34/13 …)
    property int minWidth: 150
    property int padding: 48
    property int normalHeight: 44
    property int fontSize: 15
    property int smallMinWidth: 60
    property int smallPadding: 22
    property int smallHeight: 28
    property int smallFontSize: 12
    property int fontWeight: Font.Medium
    property color borderColor: "#2A3852"
    // v2 (docs/ux/v2-recept.md – GoblinShare v2 5 Dec): V2Button's look on this button, the size kept – no frame, a
    // faint light fill (white 6 → 14 % under the mouse) and an accent line growing out from the middle of the bottom
    // edge; primary = accent.dim with the line under it, filled with the accent under the mouse. Off = as before.
    property bool v2: false
    readonly property bool hovered: area.containsMouse && enabledState
    readonly property bool pressed: area.pressed && enabledState
    signal clicked()
    // Levande (Config → Utseende → Stil) and no game running: the changes glide (Levande utseende step 2)
    readonly property bool moving: typeof look !== "undefined" && !!look && look.motion === true

    width: Math.max(small ? smallMinWidth : minWidth, label.implicitWidth + (small ? smallPadding : padding))
    height: small ? smallHeight : normalHeight
    opacity: enabledState ? 1 : 0.4
    color: danger && dangerFill ? (area.containsMouse ? accent.errorBright : accent.error)
         : v2 ? (primary ? (hovered ? accent.color : accent.dim)
                 : danger && hovered ? Qt.rgba(0.64, 0.15, 0.17, 0.35) : Qt.rgba(0.9, 0.93, 0.96, hovered ? 0.14 : 0.06))
         : primary ? (hovered ? accent.hover : accent.color)
         : hovered ? (danger ? "#3A1418" : "#1A2438") : "transparent"
    border.width: primary || v2 ? 0 : 1
    antialiasing: true   // a 1-unit border at 90–94 % is < 1 px: without this a side vanishes (22 Nov)
    border.color: danger && !dangerFill && hovered ? accent.error : borderColor
    // Levande: the colours fade (140 ms) and the button is pressed down 1 px while held
    Behavior on color { enabled: btn.moving; ColorAnimation { duration: 140 } }
    Behavior on border.color { enabled: btn.moving; ColorAnimation { duration: 140 } }
    transform: Translate { y: btn.moving && btn.pressed ? 1 : 0 }

    Rectangle {   // v2: the accent line under it (primary always, the others under the mouse)
        visible: btn.v2 && !(btn.danger && btn.dangerFill) && width > 0
        anchors { bottom: parent.bottom; horizontalCenter: parent.horizontalCenter }
        width: btn.primary || btn.hovered ? parent.width : 0
        height: 2
        color: btn.danger ? accent.error : accent.color
        Behavior on width { enabled: btn.moving; NumberAnimation { duration: 200; easing.type: Easing.OutCubic } }
    }
    Text {
        id: label
        anchors.centerIn: parent
        text: btn.text
        color: btn.v2 && btn.primary && !btn.hovered ? accent.text
             : btn.primary && !(btn.danger && btn.dangerFill) ? accent.on : "#E6ECF5"
        font.family: "IBM Plex Sans"
        font.weight: btn.fontWeight
        font.pixelSize: btn.small ? btn.smallFontSize : btn.fontSize
    }
    MouseArea {
        id: area
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: btn.enabledState ? Qt.PointingHandCursor : Qt.ArrowCursor
        onClicked: if (btn.enabledState) btn.clicked()
    }
}
