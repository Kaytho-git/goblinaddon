// Addonens egen ikon (backend.icons, ur toc:ns IconTexture), eller två bokstäver i accentens ton när den saknas.
import QtQuick
import "Goblin" as G

Item {
    id: ai
    property string name
    property string source
    property int side: 30
    width: side
    height: side
    Image {
        anchors.fill: parent
        visible: ai.source !== ""
        source: ai.source
        sourceSize: Qt.size(ai.side * 2, ai.side * 2)
        smooth: true
        mipmap: true
    }
    Rectangle {
        anchors.fill: parent
        visible: ai.source === ""
        color: accent.dim
        G.Light {}
        Text {
            anchors.centerIn: parent
            text: {
                const caps = ai.name.replace(/[^A-Z]/g, "");
                return (caps.length >= 2 ? caps.slice(0, 2) : ai.name.slice(0, 2)).toUpperCase();
            }
            color: accent.text
            font.family: "Chakra Petch"
            font.weight: Font.Bold
            font.pixelSize: Math.round(ai.side * 0.42)
        }
    }
}
