import QtQuick
import QtQuick.Shapes
import Quickshell.Io
import "../../theme"

// Chamfered frame shared by the standby screen and the password prompt: a thin
// cut-corner outline, two bright rules, ruler marks along both sides, and corner labels
// (the machine's name at the bottom right).
Item {
    id: frame
    property string topLeft: "WILLE // NERV-C3"
    property string topRight: ""
    property string bottomLeft: ""
    property color topRightColor: Theme.a1

    readonly property color cyan: Theme.a1
    readonly property color rule: Theme.fg
    property string host: ""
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
    // Ruler marks along the two sides, like the margin of a map: a long mark every fifth one.
    Repeater {
        model: Math.max(0, Math.floor((frame.height - 2 * (frame.inset + frame.cut)) / (24 * frame.unit)))
        delegate: Item {
            id: mark
            required property int index
            readonly property bool major: index % 5 === 0
            readonly property real length: (major ? 12 : 6) * frame.unit
            readonly property real at: frame.inset + frame.cut + index * 24 * frame.unit
            Rectangle { x: frame.inset + 8 * frame.unit; y: mark.at; width: mark.length; height: 1; color: mark.major ? Theme.dim : Theme.line }
            Rectangle { x: frame.width - frame.inset - 8 * frame.unit - mark.length; y: mark.at; width: mark.length; height: 1; color: mark.major ? Theme.dim : Theme.line }
        }
    }
    Rectangle {
        x: frame.inset + frame.cut; y: frame.inset - 1
        width: 220 * frame.unit; height: 2; color: frame.rule
    }
    Rectangle {
        x: frame.width - frame.inset - frame.cut - width; y: frame.height - frame.inset - 1
        width: 220 * frame.unit; height: 2; color: frame.rule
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
    // The machine's name, at the bottom right.
    Text {
        x: frame.width - frame.inset - frame.cut - 12 * frame.unit - width
        y: frame.height - frame.inset - 22 * frame.unit - height
        text: frame.host
        color: frame.dim
        font { family: frame.mono; pixelSize: frame.labelSize; letterSpacing: 2 }
    }
    Process {
        running: true
        command: ["hostname"]
        stdout: StdioCollector { onStreamFinished: frame.host = this.text.trim().toUpperCase() }
    }
}
