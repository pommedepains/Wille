import QtQuick
import "../theme"

// The one header of every Wille panel: a title in capitals, a grey line under it that says
// what the panel is for, the precedence of the panel, and a thin rule at the bottom.
//
//   PanelHeader { title: "SETTINGS"; subtitle: "SHELL CONFIGURATION"; precedence: "ROUTINE" }
//
// Precedence is read as in a signal: ROUTINE (grey) is the everyday state, PRIORITY (cyan)
// asks to be looked at, FLASH (orange) is for what cannot be undone or cannot wait. Anything a
// panel wants on the right of the header is a child of this item, anchored to it.
Item {
    id: header

    property string title: ""
    property string subtitle: ""
    property string precedence: "ROUTINE"      // "ROUTINE" | "PRIORITY" | "FLASH"
    property real uiScale: 1
    property bool rule: true

    readonly property real margin: 24 * uiScale
    readonly property color tint: Theme.precedenceColor(precedence)

    implicitWidth: 360 * uiScale
    implicitHeight: 64 * uiScale

    Text {
        id: titleText
        x: header.margin; y: 14 * header.uiScale
        text: header.title
        font.family: Theme.mono; font.pixelSize: 18 * header.uiScale
        font.letterSpacing: 4 * header.uiScale; color: Theme.fg
    }

    // Precedence: a diamond and its word, beside the title.
    Row {
        id: tag
        objectName: "precedenceTag"
        x: titleText.x + titleText.width + 14 * header.uiScale
        y: titleText.y + (titleText.height - height) / 2
        spacing: 6 * header.uiScale
        Rectangle {
            width: 6 * header.uiScale; height: 6 * header.uiScale
            rotation: 45; color: header.tint
            anchors.verticalCenter: parent.verticalCenter
        }
        Text {
            text: header.precedence
            font.family: Theme.mono; font.pixelSize: 9 * header.uiScale
            font.letterSpacing: 2 * header.uiScale; color: header.tint
            anchors.verticalCenter: parent.verticalCenter
        }
    }

    Text {
        x: header.margin; y: 40 * header.uiScale
        visible: header.subtitle !== ""
        text: header.subtitle
        font.family: Theme.mono; font.pixelSize: 10 * header.uiScale
        font.letterSpacing: 2 * header.uiScale; color: Theme.muted
    }

    Rectangle {
        visible: header.rule
        anchors.bottom: parent.bottom
        x: 12 * header.uiScale; width: parent.width - 24 * header.uiScale; height: 1
        color: Theme.line
    }
}
