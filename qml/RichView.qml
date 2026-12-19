// Coloured text (plans, diffs) from backend as RichText: scrollable, selectable, in a faint frame (like the chat).
import QtQuick
import "Goblin" as G

Rectangle {
    id: view
    property string html
    radius: 6
    color: "#0C1017"
    border.width: 1
    border.color: "#1B2331"
    function toTop() { flick.contentY = 0; }
    Flickable {
        id: flick
        anchors { fill: parent; margins: 14; rightMargin: 18 }
        contentHeight: edit.height
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        G.FastWheel { flick: flick }
        TextEdit {
            id: edit
            width: flick.width
            readOnly: true
            selectByMouse: true
            wrapMode: TextEdit.Wrap
            textFormat: TextEdit.RichText
            text: view.html
            color: "#C3CCDA"
            selectionColor: accent.color
            font.family: "IBM Plex Mono"
            font.pixelSize: G.Type.meta + 1
        }
    }
    Scroll { flick: flick }
}
