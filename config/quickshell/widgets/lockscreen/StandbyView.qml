import QtQuick
import "Dtg.js" as Dtg
import "../../theme"

// Resting face of the session lock: black, with the time and a date-time group.
// It carries no authentication. Any key or a real pointer movement asks
// lockscreen.qml to wake, and lockscreen.qml shows the password prompt.
FocusScope {
    id: view
    property date now: new Date()
    // Input is ignored until the lock is fully presented, so the key release that
    // started the lock (SUPER + L) or a bump of the mouse cannot wake it at once.
    property bool armed: false
    signal wakeRequested()
    property string held: ""
    property string track: ""

    readonly property color cyan: Theme.a1
    readonly property color ivory: Theme.fg
    readonly property color grey: Theme.muted
    readonly property color dim: Theme.dim
    readonly property color line: Theme.line
    readonly property string mono: "JetBrains Mono"
    readonly property real unit: Math.max(0.6, Math.min(width / 1920, height / 1080))
    readonly property real inset: 28 * unit
    readonly property real cut: 36 * unit
    // The central block steps a few pixels every minute so a static image never
    // stays on the same OLED cells.
    readonly property int driftX: ((now.getMinutes() % 5) - 2) * 6
    readonly property int driftY: (Math.floor(now.getMinutes() / 5) % 3 - 1) * 6

    focus: true
    onVisibleChanged: if (visible) forceActiveFocus()
    Component.onCompleted: if (visible) forceActiveFocus()

    function isModifier(key) {
        return key === Qt.Key_Shift || key === Qt.Key_Control || key === Qt.Key_Alt
            || key === Qt.Key_AltGr || key === Qt.Key_Meta || key === Qt.Key_Super_L
            || key === Qt.Key_Super_R || key === Qt.Key_Hyper_L || key === Qt.Key_Hyper_R
            || key === Qt.Key_CapsLock || key === Qt.Key_NumLock || key === Qt.Key_ScrollLock;
    }

    Keys.onPressed: event => {
        event.accepted = true;
        if (view.armed && !view.isModifier(event.key)) view.wakeRequested();
    }

    property point origin: Qt.point(-1, -1)
    HoverHandler {
        onPointChanged: {
            if (!view.armed) { view.origin = Qt.point(-1, -1); return; }
            if (view.origin.x < 0) { view.origin = point.position; return; }
            if (Math.abs(point.position.x - view.origin.x) + Math.abs(point.position.y - view.origin.y) > 12)
                view.wakeRequested();
        }
    }
    TapHandler { onTapped: if (view.armed) view.wakeRequested() }

    Rectangle { anchors.fill: parent; color: Theme.black }

    LockFrame {
        anchors.fill: parent
        topRight: "STANDBY"
        bottomLeft: "SESSION SECURED"
    }
    LockStatus {
        x: view.inset + view.cut + 12 * view.unit
        y: view.height - view.inset - 22 * view.unit - height - 26 * view.unit
        unit: view.unit
        held: view.held
        track: view.track
    }
    Text {
        x: view.width - view.inset - view.cut - 12 * view.unit - width
        y: view.height - view.inset - 22 * view.unit - height
        text: "ANY KEY // AUTHENTICATE"
        color: view.dim
        font { family: view.mono; pixelSize: Math.round(13 * view.unit) }
    }

    Column {
        id: block
        anchors.centerIn: parent
        anchors.horizontalCenterOffset: view.driftX
        anchors.verticalCenterOffset: view.driftY
        spacing: Math.round(14 * view.unit)
        Text {
            id: clock
            anchors.horizontalCenter: parent.horizontalCenter
            textFormat: Text.StyledText
            text: Qt.formatDateTime(view.now, "HH") + "<font color='" + Theme.a1 + "'>:</font>"
                + Qt.formatDateTime(view.now, "mm") + "<font color='" + Theme.a1 + "'>:</font>"
                + Qt.formatDateTime(view.now, "ss")
            color: view.ivory
            font { family: view.mono; pixelSize: Math.round(124 * view.unit); weight: Font.Light }
            renderType: Text.CurveRendering
        }
        Text {
            id: group
            anchors.horizontalCenter: parent.horizontalCenter
            text: Dtg.format(view.now)
            color: view.cyan
            font { family: view.mono; pixelSize: Math.round(30 * view.unit); letterSpacing: 6 * view.unit }
            renderType: Text.CurveRendering
        }
        Text {
            id: dateLine
            anchors.horizontalCenter: parent.horizontalCenter
            text: Dtg.weekday(view.now) + " // " + Dtg.date(view.now)
            color: view.grey
            font { family: view.mono; pixelSize: Math.round(18 * view.unit); letterSpacing: 3 * view.unit }
            renderType: Text.CurveRendering
        }
    }
}
