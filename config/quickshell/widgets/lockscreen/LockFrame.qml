import QtQuick
import QtQuick.Shapes
import "../../theme"

// Chamfered frame shared by the standby screen and the password prompt: a thin
// cut-corner outline, two cyan accents, and three corner labels.
Item {
    id: frame
    property string topLeft: "WILLE // NERV-C3"
    property string topRight: ""
    property string bottomLeft: ""
    property color topRightColor: Theme.a1

    readonly property color cyan: Theme.a1
    readonly property color dim: Theme.dim
    readonly property color line: Theme.line
    readonly property string mono: "JetBrains Mono"
    readonly property real unit: Math.max(0.6, Math.min(width / 1920, height / 1080))
    readonly property real inset: 28 * unit
    readonly property real cut: 36 * unit
    readonly property int labelSize: Math.max(11, Math.round(13 * unit))

    Shape {
        anchors.fill: parent
        ShapePath {
            strokeColor: frame.line
            strokeWidth: 1
            fillColor: "transparent"
            startX: frame.inset + frame.cut; startY: frame.inset
            PathLine { x: frame.width - frame.inset - frame.cut; y: frame.inset }
            PathLine { x: frame.width - frame.inset; y: frame.inset + frame.cut }
            PathLine { x: frame.width - frame.inset; y: frame.height - frame.inset - frame.cut }
            PathLine { x: frame.width - frame.inset - frame.cut; y: frame.height - frame.inset }
            PathLine { x: frame.inset + frame.cut; y: frame.height - frame.inset }
            PathLine { x: frame.inset; y: frame.height - frame.inset - frame.cut }
            PathLine { x: frame.inset; y: frame.inset + frame.cut }
            PathLine { x: frame.inset + frame.cut; y: frame.inset }
        }
    }
    Rectangle {
        x: frame.inset + frame.cut; y: frame.inset - 1
        width: 220 * frame.unit; height: 2; color: frame.cyan
    }
    Rectangle {
        x: frame.width - frame.inset - frame.cut - width; y: frame.height - frame.inset - 1
        width: 220 * frame.unit; height: 2; color: frame.cyan
    }

    Text {
        x: frame.inset + frame.cut + 12 * frame.unit; y: frame.inset + 22 * frame.unit
        text: frame.topLeft
        color: frame.dim
        font { family: frame.mono; pixelSize: frame.labelSize }
    }
    Text {
        x: frame.width - frame.inset - frame.cut - 12 * frame.unit - width; y: frame.inset + 22 * frame.unit
        text: frame.topRight
        color: frame.topRightColor
        font { family: frame.mono; pixelSize: frame.labelSize; letterSpacing: 2 }
    }
    Text {
        x: frame.inset + frame.cut + 12 * frame.unit
        y: frame.height - frame.inset - 22 * frame.unit - height
        text: frame.bottomLeft
        color: frame.dim
        font { family: frame.mono; pixelSize: frame.labelSize }
    }
}
