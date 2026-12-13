pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import "../components"
import "../settings"
import "../theme"

// ═════════════════════════════════════════════════════════════════════
//   After a screenshot: a small panel in the bottom right corner with the picture and
//   the choices COPY, SAVE, OPEN and DISCARD (scripts/wille-shot.sh does the work).
//   IPC : qs ipc call shot show FILE | hide
//
//   Nothing is lost when it is ignored: after TTL seconds the picture is saved.
// ═════════════════════════════════════════════════════════════════════

Scope {
    id: root

    property bool open: false
    property string file: ""
    property real curtainFrac: 1          // 1 covers the card, 0 leaves it uncovered
    property string monitorResult: ""
    readonly property int ttl: 12         // seconds before the picture is saved on its own
    property int secondsLeft: ttl

    readonly property real s: Math.max(0.5, Settings.scale)
    readonly property bool reducedMotion: Quickshell.env("WILLE_REDUCED_MOTION") === "1"
    readonly property string configHome: Quickshell.env("XDG_CONFIG_HOME") || (Quickshell.env("HOME") + "/.config")
    readonly property string shotScript: configHome + "/quickshell/scripts/wille-shot.sh"
    readonly property color paper: Theme.black
    readonly property color muted: Theme.muted
    readonly property color line: Theme.line
    readonly property color accent: Theme.a1

    // A second picture before the first was chosen: the first is saved, not lost.
    function show(path: string): void {
        if (open && file !== "" && file !== path) run("--save", file)
        file = path
        secondsLeft = ttl
        monitorResult = ""
        monitor.running = true
    }
    function hide(): void { close() }

    function present() {
        let target = null
        for (const candidate of Quickshell.screens)
            if (candidate.name === monitorResult) target = candidate
        if (!target) target = panel.screen || Quickshell.screens[0]
        if (target) panel.screen = target
        curtainCover.stop()
        curtainFrac = reducedMotion ? 0 : 1
        open = true
        if (!reducedMotion) curtainReveal.restart()
        countdown.restart()
    }

    function close() {
        countdown.stop()
        if (!open) return
        open = false
        curtainReveal.stop()
        if (reducedMotion) curtainFrac = 1
        else curtainCover.restart()
    }

    function run(action, path) {
        Quickshell.execDetached([shotScript, action, path])
    }
    function choose(action) {
        if (file === "") return
        run(action, file)
        file = ""
        close()
    }

    IpcHandler {
        target: "shot"
        function show(path: string): void { root.show(path) }
        function hide(): void { root.hide() }
    }

    Process {
        id: monitor
        command: ["/bin/sh", Qt.resolvedUrl("../active-monitor.sh").toString().replace("file://", "")]
        stdout: StdioCollector { onStreamFinished: { root.monitorResult = text.trim(); root.present() } }
        onExited: Qt.callLater(function() { if (!root.open && root.file !== "") root.present() })
    }

    Timer {
        id: countdown
        interval: 1000; repeat: true
        onTriggered: {
            root.secondsLeft -= 1
            if (root.secondsLeft <= 0) root.choose("--save")
        }
    }

    NumberAnimation {
        id: curtainReveal
        target: root; property: "curtainFrac"; to: 0
        duration: Theme.durReveal; easing.type: Easing.OutExpo
    }
    NumberAnimation {
        id: curtainCover
        target: root; property: "curtainFrac"; to: 1
        duration: Theme.durCover
        easing.type: Easing.BezierSpline
        easing.bezierCurve: Theme.curveCover
    }

    PanelWindow {
        id: panel
        anchors { bottom: true; right: true }
        margins { bottom: 24 * root.s; right: 24 * root.s }
        implicitWidth: card.width
        implicitHeight: card.height
        color: "transparent"
        exclusionMode: ExclusionMode.Ignore
        visible: root.open || curtainCover.running
        WlrLayershell.namespace: "wille-shot"
        WlrLayershell.layer: WlrLayer.Overlay
        // Never takes the keyboard: the picture is chosen with the mouse, and typing goes on elsewhere.
        WlrLayershell.keyboardFocus: WlrKeyboardFocus.None

        Rectangle {
            id: card
            width: 392 * root.s
            height: (36 + 200 + 52 + 3) * root.s
            color: root.paper
            border.color: root.accent
            border.width: 1

            Text {
                x: 16 * root.s; y: 12 * root.s
                text: "SCREENSHOT"
                font.family: Theme.mono; font.pixelSize: 11 * root.s
                font.letterSpacing: 3 * root.s; color: root.accent
            }
            Text {
                anchors { right: parent.right; rightMargin: 16 * root.s }
                y: 12 * root.s
                text: "SAVED IN " + root.secondsLeft + " S"
                font.family: Theme.mono; font.pixelSize: 10 * root.s
                font.letterSpacing: 2 * root.s; color: root.muted
            }

            // The picture, whole, on a dark ground.
            Rectangle {
                id: frame
                x: 16 * root.s; y: 36 * root.s
                width: parent.width - 32 * root.s; height: 200 * root.s
                color: Theme.bg; border.color: root.line; border.width: 1
                Image {
                    anchors { fill: parent; margins: 1 }
                    source: root.file !== "" ? "file://" + root.file : ""
                    fillMode: Image.PreserveAspectFit
                    asynchronous: true
                    cache: false
                    sourceSize.width: 720
                    smooth: true
                }
            }

            Row {
                x: 16 * root.s
                y: frame.y + frame.height + 10 * root.s
                spacing: 6 * root.s
                MenuFooterButton { text: "COPY";    reducedMotion: root.reducedMotion; width: 84 * root.s; onClicked: root.choose("--copy") }
                MenuFooterButton { text: "SAVE";    reducedMotion: root.reducedMotion; width: 84 * root.s; onClicked: root.choose("--save") }
                MenuFooterButton { text: "OPEN";    reducedMotion: root.reducedMotion; width: 84 * root.s; onClicked: root.choose("--open") }
                MenuFooterButton { text: "DISCARD"; reducedMotion: root.reducedMotion; width: 96 * root.s; onClicked: root.choose("--discard") }
            }

            // The time left, as a line that shortens.
            Rectangle {
                anchors { bottom: parent.bottom; left: parent.left }
                height: 2
                width: parent.width * Math.max(0, root.secondsLeft) / root.ttl
                color: root.accent
                Behavior on width { NumberAnimation { duration: root.reducedMotion ? 0 : 900 } }
            }

            CurtainSurface {
                anchors { top: parent.top; bottom: parent.bottom; right: parent.right }
                width: parent.width * root.curtainFrac
                uiScale: root.s
                z: 50
                visible: width > 0
            }
        }
    }
}
