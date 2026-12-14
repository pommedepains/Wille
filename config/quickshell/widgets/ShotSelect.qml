pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import "../services/ShotRect.js" as ShotRect
import "../settings"
import "../theme"

// ═════════════════════════════════════════════════════════════════════
//   Choosing the area of a screenshot. scripts/wille-shot.sh takes a picture of the screen
//   first, this overlay shows that frozen picture, and you draw the rectangle on it.
//   A line follows the cursor on both axes, with its position next to it; while you drag, the
//   label shows the size.
//
//   Drag: choose.  Tab (or R / T): REGION keeps a picture, TEXT reads the text in it.
//   Esc or right click: cancel.
//   IPC : qs ipc call shotselect show FILE MODE MONITOR | hide
// ═════════════════════════════════════════════════════════════════════

Scope {
    id: root

    property bool open: false
    property string file: ""            // the frozen picture of the screen
    property string mode: "region"      // "region" | "text"
    property string wanted: ""          // the monitor the picture was taken on

    property real mx: -1                // the cursor, in overlay pixels; -1 until it moves
    property real my: -1
    property bool dragging: false
    property real ax: 0                 // where the drag started
    property real ay: 0

    readonly property string configHome: Quickshell.env("XDG_CONFIG_HOME") || (Quickshell.env("HOME") + "/.config")
    readonly property string shotScript: configHome + "/quickshell/scripts/wille-shot.sh"
    readonly property bool hasCursor: mx >= 0 && my >= 0
    readonly property var selection: dragging
        ? ShotRect.clamp(ShotRect.rect(ax, ay, mx, my), panel.width, panel.height)
        : null

    function show(path: string, how: string, monitor: string): void {
        file = path
        mode = how === "text" ? "text" : "region"
        wanted = monitor
        mx = -1; my = -1
        dragging = false
        let target = null
        for (const candidate of Quickshell.screens)
            if (candidate.name === monitor) target = candidate
        if (!target) target = Quickshell.screens[0]
        if (!target) { cancel(); return }
        panel.screen = target
        open = true
        keys.forceActiveFocus()
    }
    function hide(): void { cancel() }

    function cancel() {
        if (file !== "") Quickshell.execDetached([shotScript, "--cancel", file])
        finish()
    }
    function finish() {
        open = false
        dragging = false
        file = ""
    }
    function choose() {
        const r = selection
        dragging = false
        if (!ShotRect.usable(r)) return
        // Picture pixels per overlay pixel: 2 on a screen scaled to 200 %.
        const factor = frozen.status === Image.Ready && panel.width > 0 ? frozen.sourceSize.width / panel.width : 1
        const p = ShotRect.physical(r, factor)
        Quickshell.execDetached([shotScript, "--area", file, mode, String(p.x), String(p.y), String(p.w), String(p.h)])
        finish()
    }

    PanelWindow {
        id: panel
        anchors { top: true; bottom: true; left: true; right: true }
        color: "transparent"
        exclusionMode: ExclusionMode.Ignore
        visible: root.open
        WlrLayershell.namespace: "wille-shot-select"
        WlrLayershell.layer: WlrLayer.Overlay
        WlrLayershell.keyboardFocus: root.open ? WlrKeyboardFocus.Exclusive : WlrKeyboardFocus.None

        Item {
            id: keys
            anchors.fill: parent
            focus: root.open
            Keys.onPressed: function(e) {
                if (e.key === Qt.Key_Escape) { root.cancel(); e.accepted = true }
                else if (e.key === Qt.Key_Tab) { root.mode = ShotRect.nextMode(root.mode); e.accepted = true }
                else if (e.key === Qt.Key_R) { root.mode = "region"; e.accepted = true }
                else if (e.key === Qt.Key_T) { root.mode = "text"; e.accepted = true }
            }

            // The screen as it was a moment ago.
            Image {
                id: frozen
                anchors.fill: parent
                source: root.file !== "" ? "file://" + root.file : ""
                fillMode: Image.Stretch
                cache: false
                asynchronous: false
            }

            // A veil over everything but the selection.
            Rectangle { visible: !root.selection; anchors.fill: parent; color: Qt.rgba(0, 0, 0, 0.35) }
            Item {
                visible: !!root.selection
                anchors.fill: parent
                readonly property var r: root.selection || ({ x: 0, y: 0, w: 0, h: 0 })
                Rectangle { x: 0; y: 0; width: parent.width; height: parent.r.y; color: Qt.rgba(0, 0, 0, 0.55) }
                Rectangle { x: 0; y: parent.r.y + parent.r.h; width: parent.width; height: parent.height - y; color: Qt.rgba(0, 0, 0, 0.55) }
                Rectangle { x: 0; y: parent.r.y; width: parent.r.x; height: parent.r.h; color: Qt.rgba(0, 0, 0, 0.55) }
                Rectangle { x: parent.r.x + parent.r.w; y: parent.r.y; width: parent.width - x; height: parent.r.h; color: Qt.rgba(0, 0, 0, 0.55) }
                Rectangle {
                    x: parent.r.x; y: parent.r.y; width: parent.r.w; height: parent.r.h
                    color: "transparent"; border.color: Theme.a1; border.width: 1
                }
            }

            // The two lines that follow the cursor.
            Rectangle { visible: root.hasCursor; x: root.mx; y: 0; width: 1; height: parent.height; color: Qt.alpha(Theme.a1, 0.85) }
            Rectangle { visible: root.hasCursor; x: 0; y: root.my; width: parent.width; height: 1; color: Qt.alpha(Theme.a1, 0.85) }

            // Its position, or the size of the selection, beside the cursor.
            Rectangle {
                id: tag
                visible: root.hasCursor
                width: tagText.width + 16; height: tagText.height + 10
                readonly property var at: ShotRect.labelPosition(root.mx, root.my, width, height, parent.width, parent.height, 14)
                x: at.x; y: at.y
                color: Theme.bg; border.color: Theme.line; border.width: 1
                Text {
                    id: tagText
                    anchors.centerIn: parent
                    text: ShotRect.label(root.mx, root.my, root.selection)
                    font.family: Theme.mono; font.pixelSize: 11
                    font.letterSpacing: 1; color: Theme.fg
                }
            }

            // What the pointer will do, at the top of the screen.
            Rectangle {
                anchors { top: parent.top; topMargin: 24; horizontalCenter: parent.horizontalCenter }
                width: hint.width + 32; height: hint.height + 16
                color: Theme.bg; border.color: Theme.line; border.width: 1
                Row {
                    id: hint
                    anchors.centerIn: parent
                    spacing: 12
                    Rectangle {
                        width: 6; height: 6; rotation: 45
                        color: root.mode === "text" ? Theme.a1 : Theme.muted
                        anchors.verticalCenter: parent.verticalCenter
                    }
                    Text {
                        text: ShotRect.modeTitle(root.mode)
                        font.family: Theme.mono; font.pixelSize: 12
                        font.letterSpacing: 3; color: Theme.fg
                    }
                    Text {
                        text: root.mode === "text" ? "THE TEXT IS COPIED" : "A PICTURE IS KEPT"
                        font.family: Theme.mono; font.pixelSize: 10
                        font.letterSpacing: 1.5; color: Theme.muted
                    }
                    Text {
                        text: "DRAG · TAB MODE · ESC CANCEL"
                        font.family: Theme.mono; font.pixelSize: 10
                        font.letterSpacing: 1.5; color: Theme.dim
                    }
                }
            }

            MouseArea {
                anchors.fill: parent
                hoverEnabled: true
                acceptedButtons: Qt.LeftButton | Qt.RightButton
                cursorShape: Qt.CrossCursor
                onPositionChanged: (mouse) => { root.mx = mouse.x; root.my = mouse.y }
                onPressed: (mouse) => {
                    if (mouse.button === Qt.RightButton) { root.cancel(); return }
                    root.mx = mouse.x; root.my = mouse.y
                    root.ax = mouse.x; root.ay = mouse.y
                    root.dragging = true
                }
                onReleased: (mouse) => {
                    if (mouse.button === Qt.LeftButton && root.dragging) root.choose()
                }
            }
        }
    }

    IpcHandler {
        target: "shotselect"
        function show(file: string, mode: string, monitor: string): void { root.show(file, mode, monitor) }
        function hide(): void { root.hide() }
    }
}
