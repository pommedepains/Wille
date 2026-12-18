pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import "../components"
import "../settings"
import "../theme"

// ═════════════════════════════════════════════════════════════════════
//   The shortcut sheet: every keyboard shortcut in one list, the ones you changed marked.
//   IPC : qs ipc call shortcuts toggle | show | hide
//   Keys: Esc closes; Up and Down scroll. The list comes from wille-binds.sh.
//
//   Not a page of its own to visit: it opens over the desktop, reads, and goes away.
// ═════════════════════════════════════════════════════════════════════

Scope {
    id: root

    property bool open: false
    property real curtainFrac: 1
    property var rows: []                  // [{header: true, text}, {keys, action, changed}]
    readonly property real s: Math.max(0.5, Settings.scale)
    readonly property bool reducedMotion: Quickshell.env("WILLE_REDUCED_MOTION") === "1"
    readonly property string shellDir: (Quickshell.env("XDG_CONFIG_HOME") || (Quickshell.env("HOME") + "/.config")) + "/quickshell"

    // "GROUP<tab>KEYS<tab>ACTION<tab>CHANGED" lines into rows, a header row at each new group.
    function parse(text: string): var {
        const out = []
        let group = ""
        for (const line of text.split("\n")) {
            const f = line.split("\t")
            if (f.length < 4) continue
            if (f[0] !== group) { group = f[0]; out.push({ header: true, text: group, keys: "", action: "", changed: false }) }
            out.push({ header: false, text: "", keys: f[1], action: f[2], changed: f[3] === "1" })
        }
        return out
    }

    function show(): void {
        if (open) return
        loader.running = true
    }
    function present(): void {
        curtainCover.stop()
        curtainFrac = reducedMotion ? 0 : 1
        open = true
        if (!reducedMotion) curtainReveal.restart()
    }
    function hide(): void {
        if (!open) return
        open = false
        curtainReveal.stop()
        if (reducedMotion) curtainFrac = 1
        else curtainCover.restart()
    }
    function toggle(): void { if (open) hide(); else show() }

    IpcHandler {
        target: "shortcuts"
        function toggle(): void { root.toggle() }
        function show(): void { root.show() }
        function hide(): void { root.hide() }
    }

    Process {
        id: loader
        command: ["/bin/sh", root.shellDir + "/wille-binds.sh", "--list"]
        stdout: StdioCollector {
            onStreamFinished: { root.rows = root.parse(text); root.present() }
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
        anchors { top: true; bottom: true; left: true; right: true }
        color: "transparent"
        exclusionMode: ExclusionMode.Ignore
        visible: root.open || curtainCover.running
        WlrLayershell.namespace: "wille-shortcuts"
        WlrLayershell.layer: WlrLayer.Overlay
        WlrLayershell.keyboardFocus: root.open ? WlrKeyboardFocus.Exclusive : WlrKeyboardFocus.None
        mask: Region { width: root.open ? panel.width : 0; height: root.open ? panel.height : 0 }

        MouseArea { anchors.fill: parent; onClicked: root.hide() }

        Item {
            anchors.fill: parent
            focus: root.open
            Keys.onPressed: function(e) {
                if (e.key === Qt.Key_Escape || e.key === Qt.Key_Q || e.key === Qt.Key_F1) { root.hide(); e.accepted = true }
                else if (e.key === Qt.Key_Down || e.key === Qt.Key_S) { list.flick(0, -900 * root.s); e.accepted = true }
                else if (e.key === Qt.Key_Up || e.key === Qt.Key_W) { list.flick(0, 900 * root.s); e.accepted = true }
            }

            Rectangle {
                id: card
                anchors.centerIn: parent
                width: Math.min(620 * root.s, parent.width - 48 * root.s)
                height: Math.min(600 * root.s, parent.height - 96 * root.s)
                color: Theme.black
                border.color: Theme.line
                border.width: 1

                MouseArea { anchors.fill: parent }   // a click inside does not close it

                PanelHeader {
                    id: header
                    width: parent.width
                    uiScale: root.s
                    title: "SHORTCUTS"
                    subtitle: "KEYBOARD // ESC TO CLOSE"
                    precedence: "ROUTINE"
                }

                // The commonest reason for dead shortcuts is not Wille: many keyboards lock the SUPER key.
                Text {
                    id: hint
                    anchors { left: parent.left; right: parent.right; bottom: parent.bottom
                              leftMargin: 24 * root.s; rightMargin: 24 * root.s; bottomMargin: 10 * root.s }
                    text: "SUPER KEYS SILENT? CHECK THE FN + WIN LOCK ON YOUR KEYBOARD. CTRL+ALT+SHIFT+R RESTARTS THE SHELL."
                    wrapMode: Text.WordWrap
                    font.family: Theme.mono; font.pixelSize: 9 * root.s
                    color: Theme.muted
                }

                ListView {
                    id: list
                    anchors { top: header.bottom; bottom: parent.bottom; left: parent.left; right: parent.right
                              topMargin: 8 * root.s; bottomMargin: hint.height + 16 * root.s }
                    clip: true
                    boundsBehavior: Flickable.StopAtBounds
                    model: Math.max(0, root.rows.length)
                    delegate: Item {
                        id: row
                        required property int index
                        readonly property var item: root.rows[index] ?? ({ header: false, text: "", keys: "", action: "", changed: false })
                        width: list.width
                        height: (item.header ? 34 : 26) * root.s

                        Text {
                            visible: row.item.header
                            x: 24 * root.s; anchors.bottom: parent.bottom; anchors.bottomMargin: 5 * root.s
                            text: row.item.text
                            font.family: Theme.mono; font.pixelSize: 10 * root.s
                            font.letterSpacing: 3 * root.s; color: Theme.a1
                        }
                        Rectangle {
                            visible: row.item.header
                            anchors.bottom: parent.bottom
                            x: 24 * root.s; width: parent.width - 48 * root.s; height: 1
                            color: Theme.line
                        }
                        Text {
                            visible: !row.item.header
                            x: 24 * root.s; width: 250 * root.s; anchors.verticalCenter: parent.verticalCenter
                            text: row.item.keys
                            elide: Text.ElideRight
                            font.family: Theme.mono; font.pixelSize: 11 * root.s
                            color: row.item.changed ? Theme.a1 : Theme.fg
                        }
                        Text {
                            visible: !row.item.header
                            x: 286 * root.s; anchors.verticalCenter: parent.verticalCenter
                            width: parent.width - 286 * root.s - 70 * root.s
                            text: row.item.action
                            elide: Text.ElideRight
                            font.family: Theme.mono; font.pixelSize: 11 * root.s
                            color: Theme.muted
                        }
                        Text {
                            visible: !row.item.header && row.item.changed
                            anchors { right: parent.right; rightMargin: 24 * root.s; verticalCenter: parent.verticalCenter }
                            text: "YOURS"
                            font.family: Theme.mono; font.pixelSize: 9 * root.s
                            font.letterSpacing: 2 * root.s; color: Theme.a1
                        }
                    }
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
}
