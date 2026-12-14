import QtQuick
import "../../theme"

// Two quiet lines at the bottom left of the lock: messages held (a number, never the text)
// and what is playing. Both are empty most of the time; then nothing is drawn.
Column {
    id: status
    property string held: ""
    property string track: ""
    property real unit: 1
    spacing: Math.round(6 * unit)
    visible: held !== "" || track !== ""

    Text {
        visible: status.held !== ""
        text: status.held
        color: Theme.alert
        font { family: "JetBrains Mono"; pixelSize: Math.max(11, Math.round(13 * status.unit)); letterSpacing: 2 }
    }
    Text {
        visible: status.track !== ""
        width: Math.round(560 * status.unit)
        text: status.track
        elide: Text.ElideRight
        color: Theme.muted
        font { family: "JetBrains Mono"; pixelSize: Math.max(11, Math.round(13 * status.unit)); letterSpacing: 1 }
    }
}
