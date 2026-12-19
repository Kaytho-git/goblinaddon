// A flat button in the calm look (Dec 2026, replaces G.V2Button): ghost = only text, light under the mouse;
// soft = faint plate (the popups' usual buttons); selected = chosen in a group (e.g. patch/minor/major);
// primary = accent-filled – only the button that does something.
import QtQuick
import "Goblin" as G

Rectangle {
    id: b
    property string text
    property bool primary: false
    property bool soft: false
    property bool selected: false
    property bool enabledState: true
    signal clicked()
    readonly property bool hot: bArea.containsMouse && enabledState
    implicitWidth: bLabel.implicitWidth + 26
    implicitHeight: 32
    radius: 5
    opacity: enabledState ? 1 : 0.4
    color: primary ? (hot ? Qt.lighter(accent.color, 1.12) : accent.color)
         : selected ? (hot ? "#232C3C" : "#1D2533")
         : soft ? (hot ? "#1D2533" : "#161C27")
         : hot ? "#151B26" : "transparent"
    Text {
        id: bLabel
        anchors.centerIn: parent
        text: b.text
        color: b.primary ? accent.on : b.selected ? "#FFFFFF" : "#C9D2DE"
        font.family: "IBM Plex Sans"
        font.weight: b.primary || b.selected ? Font.DemiBold : Font.Medium
        font.pixelSize: G.Type.small
    }
    MouseArea { id: bArea; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: if (b.enabledState) b.clicked() }
}
