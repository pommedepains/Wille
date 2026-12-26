import QtQuick
import "../theme"

// A small outlined button with a short label in capitals, for the corners of a panel:
//
//   CornerKey { label: "CLEAR"; uiScale: root.s; onClicked: doIt() }
//
// lit draws it in the accent (something is on); filled draws it as a solid block (it is being
// used right now, like a microphone that is listening).
Rectangle {
    id: key

    property string label: ""
    property bool lit: false
    property bool filled: false
    property real uiScale: 1
    signal clicked()

    width: text.implicitWidth + 14 * uiScale
    height: 22 * uiScale
    color: filled ? Theme.a1 : (area.containsMouse ? Theme.surface : "transparent")
    border.width: 1
    border.color: filled || lit ? Theme.a1 : Theme.line
    Accessible.name: label
    Accessible.role: Accessible.Button

    Text {
        id: text
        anchors.centerIn: parent
        text: key.label
        font.family: Theme.mono
        font.pixelSize: Math.max(1, Math.round(9 * key.uiScale))
        font.letterSpacing: 2 * key.uiScale
        color: key.filled ? Theme.bg : (key.lit ? Theme.a1 : Theme.muted)
    }
    MouseArea {
        id: area
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: key.clicked()
    }
}
