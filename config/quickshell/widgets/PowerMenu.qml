pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import "../components"
import "../settings"
import "../theme"

// ═════════════════════════════════════════════════════════════════════
//   Wille power menu: shut down, restart, sleep, hybrid sleep, hibernate,
//   log out, lock. Opened by the power button of the bar.
//   IPC : qs ipc call power toggle | show | hide
//
//   Shut down, restart and log out ask twice (a second Enter or click), the way
//   the lock screen does. Sleep modes the machine cannot do are shown but greyed
//   (systemctl can-<action> says so).
// ═════════════════════════════════════════════════════════════════════

Scope {
    id: root

    property bool open: false
    property bool openPending: false
    property real curtainFrac: 1       // 1 covers the panel, 0 leaves it uncovered
    property int current: 0
    property string armed: ""          // the key waiting for its second press
    property var pendingCommand: []
    property string monitorResult: ""
    property var caps: ({})            // "suspend" -> true/false, from systemctl

    readonly property real s: Math.max(0.5, Settings.scale)
    readonly property bool reducedMotion: Quickshell.env("WILLE_REDUCED_MOTION") === "1"
    readonly property string home: Quickshell.env("HOME")
    readonly property string configHome: Quickshell.env("XDG_CONFIG_HOME") || (home + "/.config")
    readonly property string logbook: configHome + "/quickshell/wille-log.sh"
    // Writes the session report to the logbook (how long, updates waiting, what the health check found).
    readonly property string sessionReport: configHome + "/quickshell/scripts/wille-session.sh"
    readonly property color paper: Theme.black
    readonly property color ink: Theme.fg
    readonly property color muted: Theme.muted
    readonly property color line: Theme.line
    readonly property color accent: Theme.a1
    readonly property color alertColor: Theme.alert

    // Logging out: Hyprland's own exit first; if the session is still there a few
    // seconds later, ask logind to end it.
    readonly property string logoutScript:
        "hyprctl dispatch 'hl.dsp.exit()' >/dev/null 2>&1; sleep 3; "
        + "loginctl terminate-session \"${XDG_SESSION_ID:-self}\""

    readonly property var items: [
        { key: "poweroff",  label: "SHUT DOWN",    note: "Power the computer off",
          cmd: ["systemctl", "poweroff"],  needs: "poweroff",    confirm: true,  level: "PRIORITY" },
        { key: "reboot",    label: "RESTART",      note: "Restart the computer",
          cmd: ["systemctl", "reboot"],    needs: "reboot",      confirm: true,  level: "PRIORITY" },
        { key: "suspend",   label: "SLEEP",        note: "Suspend to memory, wakes in seconds",
          cmd: ["systemctl", "suspend"],   needs: "suspend",     confirm: false, level: "ROUTINE" },
        { key: "hybrid",    label: "HYBRID SLEEP", note: "Suspend, with a copy kept on disk",
          cmd: ["systemctl", "hybrid-sleep"], needs: "hybrid-sleep", confirm: false, level: "ROUTINE" },
        { key: "hibernate", label: "HIBERNATE",    note: "Extended sleep: save to disk, power off",
          cmd: ["systemctl", "hibernate"], needs: "hibernate",   confirm: false, level: "ROUTINE" },
        { key: "logout",    label: "LOG OUT",      note: "End this session, back to the login screen",
          cmd: ["sh", "-c", root.logoutScript], needs: "",       confirm: true,  level: "PRIORITY" },
        { key: "lock",      label: "LOCK",         note: "Lock the screen, keep everything running",
          cmd: [root.configHome + "/quickshell/lock.sh"], needs: "", confirm: false, level: "ROUTINE" }
    ]

    // ── Availability ──
    function available(item) {
        if (!item || item.needs === "") return true
        return root.caps[item.needs] !== false
    }
    function parseCaps(text) {
        const result = {}
        for (const raw of String(text).split("\n")) {
            const at = raw.indexOf("=")
            if (at < 1) continue
            const value = raw.slice(at + 1).trim()
            if (value === "") continue
            // "challenge" means allowed after a password prompt.
            result[raw.slice(0, at)] = (value === "yes" || value === "challenge")
        }
        root.caps = result
    }

    // ── Open and close ──
    function toggle() {
        if (open) hide()
        else requestOpen()
    }
    function show() { requestOpen() }
    function requestOpen() {
        if (open || openPending) return
        openPending = true
        monitorResult = ""
        monitorTimeout.restart()
        monitor.running = true
    }
    function finishOpen() {
        if (!openPending) return
        openPending = false
        monitorTimeout.stop()
        let target = null
        for (const candidate of Quickshell.screens)
            if (candidate.name === monitorResult) target = candidate
        if (!target) target = panel.screen || Quickshell.screens[0]
        if (!target) return
        panel.screen = target
        openNow()
    }
    function openNow() {
        current = 0
        armed = ""
        capsProc.running = true
        curtainCover.stop()
        curtainFrac = reducedMotion ? 0 : 1
        open = true
        if (!reducedMotion) curtainReveal.restart()
    }
    function hide() {
        if (!open) return
        open = false
        armed = ""
        curtainReveal.stop()
        if (reducedMotion) curtainFrac = 1
        else curtainCover.restart()
    }

    // ── Actions ──
    function move(step) {
        const n = items.length
        current = (current + step + n) % n
        armed = ""
    }
    function activate(index) {
        const item = items[index]
        if (!item || !available(item)) return
        if (item.confirm && armed !== item.key) {
            armed = item.key
            armTimer.restart()
            return
        }
        armed = ""
        Quickshell.execDetached([logbook, item.level, "POWER", item.label.toLowerCase() + " requested"])
        if (item.key === "poweroff" || item.key === "reboot" || item.key === "logout")
            Quickshell.execDetached([sessionReport, "--end", item.key])
        pendingCommand = item.cmd
        hide()
        // Let the menu give up the keyboard before a lock or a sleep takes over.
        runTimer.restart()
    }

    Timer { id: armTimer; interval: 4000; onTriggered: root.armed = "" }
    Timer {
        id: runTimer
        interval: 250
        onTriggered: {
            if (root.pendingCommand.length > 0) Quickshell.execDetached(root.pendingCommand)
            root.pendingCommand = []
        }
    }

    Process {
        id: monitor
        command: ["/bin/sh", Qt.resolvedUrl("../active-monitor.sh").toString().replace("file://", "")]
        stdout: StdioCollector { onStreamFinished: { root.monitorResult = text.trim(); root.finishOpen() } }
        onExited: Qt.callLater(root.finishOpen)
    }
    Timer { id: monitorTimeout; interval: 800; onTriggered: { monitor.running = false; root.finishOpen() } }

    Process {
        id: capsProc
        command: ["sh", "-c",
            "for a in suspend hibernate hybrid-sleep reboot poweroff; do "
            + "printf '%s=%s\\n' \"$a\" \"$(systemctl can-$a 2>/dev/null)\"; done"]
        stdout: StdioCollector { onStreamFinished: root.parseCaps(text) }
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
        WlrLayershell.namespace: "wille-power"
        WlrLayershell.layer: WlrLayer.Overlay
        WlrLayershell.keyboardFocus: root.open ? WlrKeyboardFocus.Exclusive : WlrKeyboardFocus.None
        // While the curtain is closing, clicks already go through to the desktop.
        mask: Region { width: root.open ? panel.width : 0; height: root.open ? panel.height : 0 }

        // No dimming behind the menu; a click beside it closes it.
        MouseArea { anchors.fill: parent; onClicked: root.hide() }

        Item {
            id: keys
            anchors.fill: parent
            focus: root.open
            Keys.onPressed: function(e) {
                const k = e.key
                if (k === Qt.Key_Escape) { root.hide(); e.accepted = true }
                else if (k === Qt.Key_Down || k === Qt.Key_S || k === Qt.Key_Tab) { root.move(1); e.accepted = true }
                else if (k === Qt.Key_Up || k === Qt.Key_W || k === Qt.Key_Backtab) { root.move(-1); e.accepted = true }
                else if (k === Qt.Key_Return || k === Qt.Key_Enter || k === Qt.Key_Space) {
                    root.activate(root.current); e.accepted = true
                }
                else if (k >= Qt.Key_1 && k <= Qt.Key_9 && (k - Qt.Key_1) < root.items.length) {
                    root.current = k - Qt.Key_1
                    root.armed = ""
                    root.activate(root.current)
                    e.accepted = true
                }
            }

            Rectangle {
                id: card
                readonly property real rowHeight: 56 * root.s
                readonly property real headHeight: 64 * root.s
                readonly property real footHeight: 40 * root.s
                width: Math.min(480 * root.s, panel.width - 32)
                height: headHeight + rowHeight * root.items.length + footHeight
                anchors.centerIn: parent
                color: root.paper
                border.color: Theme.line
                border.width: 1
                // Clicks on the card must not fall through to the click-away area behind it.
                MouseArea { anchors.fill: parent }

                Column {
                    anchors.fill: parent

                    PanelHeader {
                        width: parent.width; height: card.headHeight
                        uiScale: root.s
                        title: "POWER"
                        subtitle: "SESSION CONTROL"
                        precedence: "FLASH"      // what is done here cannot be undone
                    }

                    Repeater {
                        model: root.items
                        delegate: Item {
                            id: row
                            required property int index
                            required property var modelData
                            readonly property bool ok: root.available(modelData)
                            readonly property bool selected: root.current === index
                            readonly property bool arming: root.armed === modelData.key
                            readonly property color darkInk: Theme.bg
                            property real fill: selected && ok ? 1 : 0
                            Behavior on fill {
                                NumberAnimation {
                                    duration: root.reducedMotion ? 0 : Theme.durMed
                                    easing.type: Easing.BezierSpline
                                    easing.bezierCurve: Theme.curveCover
                                }
                            }
                            width: card.width; height: card.rowHeight
                            opacity: (ok ? 1 : 0.4) * entered

                            // Opening: the rows come one after the other, not all at once.
                            property real entered: root.open ? 1 : 0
                            Behavior on entered {
                                enabled: !root.reducedMotion
                                SequentialAnimation {
                                    PauseAnimation { duration: root.open ? row.index * Theme.durStagger : 0 }
                                    NumberAnimation { duration: Theme.durMed }
                                }
                            }

                            Rectangle {
                                x: 6 * root.s; y: 3 * root.s
                                width: (parent.width - 12 * root.s) * row.fill
                                height: parent.height - 6 * root.s
                                color: row.arming ? root.alertColor : root.accent
                            }
                            Text {
                                x: 24 * root.s; anchors.verticalCenter: parent.verticalCenter
                                text: String(row.index + 1).padStart(2, "0") + "//"
                                font.family: Theme.mono; font.pixelSize: 11 * root.s
                                color: row.fill > 0.5 ? row.darkInk : root.muted
                            }
                            Column {
                                x: 70 * root.s; anchors.verticalCenter: parent.verticalCenter
                                spacing: 4 * root.s
                                Text {
                                    text: row.modelData.label
                                    font.family: Theme.mono; font.pixelSize: 14 * root.s
                                    font.letterSpacing: 2 * root.s
                                    color: row.fill > 0.5 ? row.darkInk : root.ink
                                }
                                Text {
                                    text: row.ok ? row.modelData.note : "NOT AVAILABLE ON THIS MACHINE"
                                    font.family: Theme.mono; font.pixelSize: 10 * root.s
                                    color: row.fill > 0.5 ? row.darkInk : root.muted
                                }
                            }
                            Text {
                                anchors { right: parent.right; rightMargin: 24 * root.s; verticalCenter: parent.verticalCenter }
                                visible: row.arming
                                text: "CONFIRM?"
                                font.family: Theme.mono; font.pixelSize: 11 * root.s
                                font.letterSpacing: 2 * root.s
                                color: row.darkInk
                            }
                            Rectangle {
                                anchors.bottom: parent.bottom
                                x: 12 * root.s; width: parent.width - 24 * root.s; height: 1
                                color: root.line
                            }
                            MouseArea {
                                anchors.fill: parent
                                hoverEnabled: true
                                enabled: row.ok
                                cursorShape: Qt.PointingHandCursor
                                onEntered: if (root.current !== row.index) { root.current = row.index; root.armed = "" }
                                onClicked: { root.current = row.index; root.activate(row.index) }
                            }
                        }
                    }

                    Item {
                        width: parent.width; height: card.footHeight
                        Text {
                            anchors.centerIn: parent
                            text: "↑↓ SELECT · ENTER / 1-" + root.items.length + " DO · ESC QUIT"
                            font.family: Theme.mono; font.pixelSize: 10 * root.s
                            font.letterSpacing: 1.5 * root.s; color: root.muted
                        }
                    }
                }

                // The curtain over the card, right edge fixed, as in the SUPER menu.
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
