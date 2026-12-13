pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import "../components"
import "../settings"
import "../theme"

// ═════════════════════════════════════════════════════════════════════
//   Phone link: Wille's own panel for KDE Connect. The KDE Connect programs do the talking
//   in the background; their windows are never opened (scripts/phone_ctl.py).
//   Opened by SUPER + K (setting "Phone link"), the PHONE button of the SUPER menu, or
//   IPC : qs ipc call phone toggle | show | hide (see shell.qml)
//
//   Devices on the left with their battery; on the right what can be done with the one
//   selected: ping it, make it ring, send a file or the clipboard, pair or unpair.
//   Keys: ↑↓ choose a phone, 1 to 5 run an action, Esc closes.
// ═════════════════════════════════════════════════════════════════════

Scope {
    id: root

    property bool open: false
    property bool openPending: false
    property real curtainFrac: 1
    property string monitorResult: ""
    property bool available: true
    property var devices: []
    property int current: 0
    property string status: ""
    property bool statusWarn: false
    property bool loaded: false          // the first answer has come

    readonly property real s: Math.max(0.5, Settings.scale)
    readonly property bool reducedMotion: Quickshell.env("WILLE_REDUCED_MOTION") === "1"
    readonly property string configHome: Quickshell.env("XDG_CONFIG_HOME") || (Quickshell.env("HOME") + "/.config")
    readonly property string phoneScript: configHome + "/quickshell/scripts/phone_ctl.py"
    readonly property string pickerScript: configHome + "/quickshell/scripts/launch_yazi_picker.py"
    readonly property color paper: "#000000"
    readonly property color ink: "#e8e8e8"
    readonly property color muted: "#969ca2"
    readonly property color line: "#262627"
    readonly property color accent: "#1ec8f0"
    readonly property color alertColor: "#ff8a1f"
    readonly property color darkInk: "#0a0a0a"

    readonly property var device: (current >= 0 && current < devices.length) ? devices[current] : null
    readonly property bool linked: !!device && device.paired && device.reachable

    // What can be done with the selected phone, in the order of the keys 1 to 5.
    readonly property var actions: {
        if (!device) return []
        if (linked) return [
            { key: "ping", label: "PING", note: "A notification on the phone" },
            { key: "ring", label: "FIND", note: "The phone rings, to be found" },
            { key: "file", label: "SEND FILE", note: "Pick a file on this computer" },
            { key: "clipboard", label: "SEND CLIPBOARD", note: "The text you copied last" },
            { key: "unpair", label: "UNPAIR", note: "Forget this phone" }
        ]
        if (device.paired) return [{ key: "unpair", label: "UNPAIR", note: "Forget this phone" }]
        if (device.reachable) return [{ key: "pair", label: "PAIR", note: "Then accept on the phone" }]
        return []
    }

    // ── Open and close ──
    function toggle() { if (open) hide(); else show() }
    function show() {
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
        status = ""
        statusWarn = false
        curtainCover.stop()
        curtainFrac = reducedMotion ? 0 : 1
        open = true
        keys.forceActiveFocus()
        if (!reducedMotion) curtainReveal.restart()
        refresh()
    }
    function hide() {
        if (!open) return
        open = false
        curtainReveal.stop()
        if (reducedMotion) curtainFrac = 1
        else curtainCover.restart()
    }

    // ── Talking to phone_ctl.py ──
    function refresh() { run(["status"], "") }
    function run(args, doneText) {
        if (ctl.running) return
        ctl.args = args
        ctl.doneText = doneText
        ctl.running = true
    }
    function answer(text) {
        let result
        try { result = JSON.parse(text) } catch (e) { result = { ok: false, error: "no answer from the helper" } }
        if (ctl.args[0] === "status") {
            loaded = true
            available = result.available !== false
            const keep = device ? device.id : ""
            devices = result.devices || []
            let at = 0
            for (let i = 0; i < devices.length; i++) if (devices[i].id === keep) at = i
            current = at
            return
        }
        if (result.ok) {
            status = ctl.doneText
            statusWarn = false
            refreshSoon.restart()
        } else {
            status = String(result.error || "FAILED").toUpperCase()
            statusWarn = true
        }
    }
    Process {
        id: ctl
        property var args: []
        property string doneText: ""
        command: ["python3", "-S", root.phoneScript].concat(args)
        stdout: StdioCollector { onStreamFinished: root.answer(text) }
        onExited: (code) => { if (code !== 0 && root.status === "" && args[0] !== "status") { root.status = "FAILED"; root.statusWarn = true } }
    }
    // The battery and the link change while the panel is open.
    Timer { interval: 6000; repeat: true; running: root.open; onTriggered: root.refresh() }
    // After an action: look again once the helper has finished.
    Timer { id: refreshSoon; interval: 400; onTriggered: root.refresh() }

    function runAction(index) {
        const entry = actions[index]
        if (!entry || !device) return
        const id = device.id
        const name = device.name.toUpperCase()
        if (entry.key === "ping")           run(["ping", id], "PING SENT TO " + name)
        else if (entry.key === "ring")      run(["ring", id], name + " IS RINGING")
        else if (entry.key === "clipboard") run(["clipboard", id], "CLIPBOARD SENT TO " + name)
        else if (entry.key === "pair")      run(["pair", id], "PAIRING ASKED · ACCEPT ON " + name)
        else if (entry.key === "unpair")    run(["unpair", id], name + " UNPAIRED")
        else if (entry.key === "file")      pickFile(id, device.name)
    }

    // A file: the panel gets out of the way, yazi opens in a terminal, the choice is sent and
    // a notification says how it went.
    property string sendTo: ""
    property string sendName: ""
    function pickFile(id, name) {
        sendTo = id
        sendName = name
        hide()
        picker.running = true
    }
    Process { id: picker; command: ["python3", root.pickerScript]
        onExited: (code) => { if (code === 0) { pickPoll.count = 0; pickPoll.running = true } } }
    Timer {
        id: pickPoll
        interval: 500; repeat: true
        property int count: 0
        onTriggered: {
            count += 1
            pickRead.running = true
            if (count >= 120) running = false      // a minute is long enough
        }
    }
    Process {
        id: pickRead
        command: ["python3", root.pickerScript, "--read-choice"]
        stdout: StdioCollector {
            onStreamFinished: {
                const path = text.trim()
                if (path === "" || root.sendTo === "") return
                pickPoll.running = false
                sendFile.command = ["python3", "-S", root.phoneScript, "share", root.sendTo, path]
                sendFile.path = path
                sendFile.running = true
            }
        }
    }
    Process {
        id: sendFile
        property string path: ""
        stdout: StdioCollector {
            onStreamFinished: {
                let ok = false
                try { ok = JSON.parse(text).ok === true } catch (e) { ok = false }
                const file = sendFile.path.split("/").pop()
                Quickshell.execDetached(["notify-send", "-a", "Wille", "Phone link",
                    ok ? file + " sent to " + root.sendName : "Could not send " + file + " to " + root.sendName])
                root.sendTo = ""
            }
        }
    }

    function move(step) {
        const n = devices.length
        if (n > 0) current = (current + step + n) % n
    }
    function stateText(d) {
        if (d.paired && d.reachable) return "LINKED" + (d.battery >= 0 ? "  ·  " + d.battery + "%" + (d.charging ? " +" : "") : "")
        if (d.paired) return "PAIRED  ·  AWAY"
        if (d.reachable) return "NEW  ·  NOT PAIRED"
        return "—"
    }

    Process {
        id: monitor
        command: ["/bin/sh", Qt.resolvedUrl("../active-monitor.sh").toString().replace("file://", "")]
        stdout: StdioCollector { onStreamFinished: { root.monitorResult = text.trim(); root.finishOpen() } }
        onExited: Qt.callLater(root.finishOpen)
    }
    Timer { id: monitorTimeout; interval: 800; onTriggered: { monitor.running = false; root.finishOpen() } }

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
        WlrLayershell.namespace: "wille-phone"
        WlrLayershell.layer: WlrLayer.Overlay
        WlrLayershell.keyboardFocus: root.open ? WlrKeyboardFocus.Exclusive : WlrKeyboardFocus.None
        mask: Region { width: root.open ? panel.width : 0; height: root.open ? panel.height : 0 }

        MouseArea { anchors.fill: parent; onClicked: root.hide() }

        Item {
            id: keys
            anchors.fill: parent
            focus: root.open
            Keys.onPressed: function(e) {
                const k = e.key
                if (k === Qt.Key_Escape) { root.hide(); e.accepted = true }
                else if (k === Qt.Key_Down || k === Qt.Key_S) { root.move(1); e.accepted = true }
                else if (k === Qt.Key_Up || k === Qt.Key_W) { root.move(-1); e.accepted = true }
                else if (k >= Qt.Key_1 && k <= Qt.Key_5) { root.runAction(k - Qt.Key_1); e.accepted = true }
            }

            Rectangle {
                id: card
                width: Math.min(640 * root.s, panel.width - 32)
                height: Math.min(400 * root.s, panel.height * 0.9)
                anchors.centerIn: parent
                color: root.paper
                border.color: root.accent
                border.width: 1
                MouseArea { anchors.fill: parent }

                Item {
                    id: header
                    width: parent.width; height: 64 * root.s
                    Text {
                        x: 24 * root.s; y: 14 * root.s
                        text: "PHONE LINK"
                        font.family: Theme.mono; font.pixelSize: 18 * root.s
                        font.letterSpacing: 4 * root.s; color: root.ink
                    }
                    Text {
                        x: 24 * root.s; y: 40 * root.s
                        text: "KDE CONNECT · THE PHONES ON THIS NETWORK"
                        font.family: Theme.mono; font.pixelSize: 10 * root.s
                        font.letterSpacing: 2 * root.s; color: root.muted
                    }
                    Rectangle {
                        anchors.bottom: parent.bottom
                        x: 12 * root.s; width: parent.width - 24 * root.s; height: 1
                        color: root.line
                    }
                }

                // ── Left: the phones ──
                Item {
                    id: side
                    anchors { top: header.bottom; bottom: footer.top; left: parent.left }
                    width: 270 * root.s
                    Rectangle { anchors.right: parent.right; width: 1; height: parent.height; color: root.line }
                    Column {
                        anchors { top: parent.top; topMargin: 8 * root.s; left: parent.left; right: parent.right }
                        Repeater {
                            model: root.devices
                            delegate: Item {
                                id: dev
                                required property int index
                                required property var modelData
                                readonly property bool picked: root.current === index
                                width: side.width; height: 56 * root.s
                                Rectangle {
                                    x: 6 * root.s; y: 2 * root.s
                                    width: parent.width - 12 * root.s; height: parent.height - 4 * root.s
                                    color: dev.picked ? root.accent : (devMA.containsMouse ? "#151515" : "transparent")
                                }
                                Column {
                                    x: 20 * root.s; anchors.verticalCenter: parent.verticalCenter
                                    width: parent.width - 36 * root.s
                                    spacing: 4 * root.s
                                    Text {
                                        width: parent.width; elide: Text.ElideRight
                                        text: dev.modelData.name.toUpperCase()
                                        font.family: Theme.mono; font.pixelSize: 13 * root.s
                                        font.letterSpacing: 2 * root.s
                                        color: dev.picked ? root.darkInk : root.ink
                                    }
                                    Text {
                                        width: parent.width; elide: Text.ElideRight
                                        text: root.stateText(dev.modelData)
                                        font.family: Theme.mono; font.pixelSize: 10 * root.s
                                        font.letterSpacing: 1 * root.s
                                        color: dev.picked ? root.darkInk : (dev.modelData.paired && dev.modelData.reachable ? root.accent : root.muted)
                                    }
                                }
                                MouseArea {
                                    id: devMA; anchors.fill: parent; hoverEnabled: true
                                    cursorShape: Qt.PointingHandCursor
                                    onClicked: root.current = dev.index
                                }
                            }
                        }
                    }
                }

                // ── Right: what can be done ──
                Column {
                    visible: root.device !== null
                    anchors { top: header.bottom; topMargin: 16 * root.s; left: side.right; leftMargin: 24 * root.s; right: parent.right; rightMargin: 24 * root.s }
                    spacing: 8 * root.s
                    Text {
                        text: root.device ? root.device.name.toUpperCase() : ""
                        font.family: Theme.mono; font.pixelSize: 10 * root.s
                        font.letterSpacing: 3 * root.s; color: root.accent
                    }
                    Repeater {
                        model: root.actions
                        delegate: Item {
                            id: act
                            required property int index
                            required property var modelData
                            width: parent.width; height: 40 * root.s
                            MenuFooterButton {
                                id: actButton
                                anchors { left: parent.left; verticalCenter: parent.verticalCenter }
                                width: 150 * root.s
                                text: (act.index + 1) + "  " + act.modelData.label
                                reducedMotion: root.reducedMotion
                                enabled: !ctl.running
                                onClicked: root.runAction(act.index)
                            }
                            Text {
                                anchors { left: actButton.right; leftMargin: 12 * root.s; right: parent.right; verticalCenter: parent.verticalCenter }
                                elide: Text.ElideRight
                                text: act.modelData.note
                                font.family: Theme.mono; font.pixelSize: 10 * root.s
                                color: root.muted
                            }
                        }
                    }
                }

                // Nothing to show: say why.
                Text {
                    visible: root.devices.length === 0
                    anchors { centerIn: parent; verticalCenterOffset: 12 * root.s }
                    width: parent.width - 80 * root.s
                    horizontalAlignment: Text.AlignHCenter
                    wrapMode: Text.WordWrap
                    lineHeight: 1.5
                    text: !root.loaded ? "LOOKING FOR PHONES…"
                        : !root.available ? "KDE CONNECT IS NOT INSTALLED\nInstall the kdeconnect package, and the KDE Connect app on the phone."
                        : "NO PHONE FOUND\nOpen KDE Connect on the phone, on the same network as this computer."
                    font.family: Theme.mono; font.pixelSize: 11 * root.s
                    font.letterSpacing: 1.5 * root.s; color: root.muted
                }

                Item {
                    id: footer
                    anchors { bottom: parent.bottom; left: parent.left; right: parent.right }
                    height: 44 * root.s
                    Rectangle { x: 12 * root.s; width: parent.width - 24 * root.s; height: 1; color: root.line }
                    Text {
                        anchors.centerIn: parent
                        width: parent.width - 32 * root.s
                        horizontalAlignment: Text.AlignHCenter
                        elide: Text.ElideRight
                        text: root.status !== "" ? root.status : "↑↓ PHONE · 1-5 ACTION · ESC CLOSE"
                        font.family: Theme.mono; font.pixelSize: 10 * root.s
                        font.letterSpacing: 1.5 * root.s
                        color: root.statusWarn ? root.alertColor : root.muted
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
