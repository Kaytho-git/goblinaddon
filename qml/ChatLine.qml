// A line in the chat (and in History): you = light box with the accent line, Claude = markdown, tool = a faint line,
// info = italic, error = red, session = heading (only in History).
import QtQuick
import "Goblin" as G

Item {
    id: msg
    property string kind
    property string body
    height: kind === "you" ? youBox.height + 6 : kind === "session" ? sessionText.height + 22 : textItem.implicitHeight
    Rectangle {
        id: youBox
        visible: msg.kind === "you"
        y: 6
        width: Math.min(parent.width, youText.implicitWidth + 32)
        height: visible ? youText.implicitHeight + 20 : 0
        color: Qt.rgba(0.9, 0.93, 0.96, 0.07)
        Rectangle { width: 3; height: parent.height; color: accent.color }
        TextEdit {
            id: youText
            x: 17
            y: 10
            width: Math.min(implicitWidth, msg.width - 32)
            readOnly: true
            selectByMouse: true
            wrapMode: TextEdit.Wrap
            text: msg.kind === "you" ? msg.body : ""
            color: "#E6ECF5"
            selectionColor: accent.color
            font.family: "IBM Plex Sans"
            font.pixelSize: G.Type.small + 1
        }
    }
    Text {
        id: sessionText
        visible: msg.kind === "session"
        y: 16
        width: parent.width
        text: msg.kind === "session" ? (msg.body ? qsTr("SESSION %1").arg(msg.body) : qsTr("OLDER CHAT")) : ""
        color: accent.text
        font.family: "Chakra Petch"
        font.weight: Font.DemiBold
        font.pixelSize: 14
        font.letterSpacing: 2
        Rectangle { anchors { top: parent.bottom; topMargin: 6 } width: parent.width; height: 1; color: Qt.rgba(0.9, 0.93, 0.96, 0.1) }
    }
    TextEdit {
        id: textItem
        visible: msg.kind !== "you" && msg.kind !== "session"
        width: parent.width
        readOnly: true
        selectByMouse: true
        clip: msg.kind === "tool"
        wrapMode: msg.kind === "tool" ? TextEdit.NoWrap : TextEdit.Wrap
        textFormat: msg.kind === "claude" ? TextEdit.MarkdownText : TextEdit.PlainText
        text: !visible ? "" : msg.kind === "error" ? "✗ " + msg.body
            : msg.kind === "tool" ? msg.body.split("\n")[0].slice(0, 150) : msg.body
        color: msg.kind === "claude" ? "#E6ECF5" : msg.kind === "error" ? accent.errorBright
             : msg.kind === "tool" ? "#6B778C" : "#8B98AD"
        selectionColor: accent.color
        font.family: msg.kind === "tool" ? "IBM Plex Mono" : "IBM Plex Sans"
        font.pixelSize: msg.kind === "tool" ? G.Type.meta : msg.kind === "claude" ? G.Type.small + 1 : G.Type.small
        font.italic: msg.kind === "info"
    }
}
