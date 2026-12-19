// A ring: how much of something (0–1) as an arc round a number – Dashboard v2's list at the top (step 2, 5 Dec);
// shared since Goblin AI v2 (5 Dec) – its quota in the top bar
import QtQuick
import QtQuick.Shapes

Item {
    id: ring
    property real value: 0             // 0–1
    property color color: accent.color
    property string text: ""
    property int side: 56
    property int stroke: 3
    width: side
    height: side
    Glide on value {}   // Levande: the arc glides to a new value
    Shape {
        anchors.fill: parent
        preferredRendererType: Shape.CurveRenderer
        ShapePath {
            strokeColor: "#1E2A40"
            strokeWidth: ring.stroke
            fillColor: "transparent"
            PathAngleArc { centerX: ring.side / 2; centerY: ring.side / 2; radiusX: ring.side / 2 - ring.stroke; radiusY: radiusX
                           startAngle: 0; sweepAngle: 360 }
        }
        ShapePath {
            strokeColor: ring.color
            strokeWidth: ring.stroke
            fillColor: "transparent"
            capStyle: ShapePath.FlatCap
            PathAngleArc { centerX: ring.side / 2; centerY: ring.side / 2; radiusX: ring.side / 2 - ring.stroke; radiusY: radiusX
                           startAngle: -90; sweepAngle: 360 * Math.max(0, Math.min(1, ring.value)) }
        }
    }
    Text {
        anchors.centerIn: parent
        text: ring.text
        color: "#E6ECF5"
        font.family: "Chakra Petch"
        font.weight: Font.Medium
        font.pixelSize: Math.round(ring.side * 0.3)
    }
}
