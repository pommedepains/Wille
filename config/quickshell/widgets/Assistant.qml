pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Hyprland
import Quickshell.Wayland
import "../components"
import "../settings"
import "../theme"
import "../services/AssistantEvents.js" as Events

// ═════════════════════════════════════════════════════════════════════
//   The assistant: a small window in the corner that stays until it is closed.
//   IPC : qs ipc call assistant toggle | show | hide | listen | say TEXT  (answered in shell.qml)
//   Keys: Enter sends (empty: confirms the action that waits); Esc refuses it, or empties
//         the input. Esc does not close the window: the X in the corner or SUPER + A does.
//
//   Everything is done by scripts/assistant_ctl.py (model, actions, voice); this file only shows
//   the conversation. The model's words are shown as plain text, never as markup. An action it
//   asks for runs only after the confirmation bar below, and the script runs it itself: nothing
//   typed here or said by the model becomes a command line.
// ═════════════════════════════════════════════════════════════════════

Scope {
    id: root

    property bool open: false
    property real curtainFrac: 1
    property bool busy: false
    property bool listening: false
    property bool lastWasError: false
    property bool focusWanted: false
    property string waitingId: ""
    property string waitingText: ""
    property var status: null
    readonly property bool actionWaiting: waitingId !== ""
    readonly property bool hasProblems: status !== null && status.problems && status.problems.length > 0
    readonly property bool voiceOut: status !== null && status.voice === true
    readonly property bool micOn: status !== null && status.mic !== undefined && status.mic !== "off"
    readonly property real s: Math.max(0.5, Settings.scale)
    readonly property bool reducedMotion: Quickshell.env("WILLE_REDUCED_MOTION") === "1"
    readonly property string shellDir: (Quickshell.env("XDG_CONFIG_HOME") || (Quickshell.env("HOME") + "/.config")) + "/quickshell"
    readonly property string tool: shellDir + "/scripts/assistant_ctl.py"

    function runTool(process, args) {
        process.command = ["python3", "-S", root.tool].concat(args)
        process.running = true
    }

    function add(who: string, text: string): void {
        messages.append({ who: who, body: text })
    }

    function show(): void {
        if (open) { root.focusWanted = true; return }
        root.runTool(starter, ["status"])
    }
    function present(): void {
        curtainCover.stop()
        curtainFrac = reducedMotion ? 0 : 1
        open = true
        root.focusWanted = true
        if (!reducedMotion) curtainReveal.restart()
        input.forceActiveFocus()
    }
    function hide(): void {
        if (!open) return
        open = false
        root.focusWanted = false
        stopSpeaking()
        curtainReveal.stop()
        if (reducedMotion) curtainFrac = 1
        else curtainCover.restart()
    }
    function toggle(): void { if (open) hide(); else show() }

    function say(text: string): void {
        sayAfterOpen = text
        show()
        if (open) { send(text); sayAfterOpen = "" }
    }
    property string sayAfterOpen: ""
    property bool listenAfterOpen: false
    function listen(): void {
        listenAfterOpen = true
        show()
        if (open) { startListening(); listenAfterOpen = false }
    }

    function send(text: string): void {
        const clean = text.trim()
        if (clean === "" || busy) return
        stopSpeaking()
        root.waitingId = ""
        root.lastWasError = false
        add("you", clean)
        busy = true
        root.runTool(asker, ["ask", "--", clean])
    }
    function answer(yes: bool): void {
        if (!actionWaiting || busy) return
        root.waitingId = ""
        busy = true
        root.runTool(asker, ["confirm", yes ? "yes" : "no"])
    }
    function startListening(): void {
        if (listening || busy) return
        stopSpeaking()
        listening = true
        root.runTool(listener, ["listen"])
    }
    function stopSpeaking(): void {
        Quickshell.execDetached(["python3", "-S", root.tool, "speak", "--stop"])
    }
    function clearAll(): void {
        messages.clear()
        root.waitingId = ""
        root.lastWasError = false
        stopSpeaking()
        Quickshell.execDetached(["python3", "-S", root.tool, "clear"])
    }

    function handle(line: string): void {
        const event = Events.parse(line)
        if (!event) return
        if (event.type === "text") {
            add("wille", String(event.text))
            if (root.voiceOut) Quickshell.execDetached(["python3", "-S", root.tool, "speak", "--", String(event.text)])
        } else if (event.type === "action") {
            root.waitingId = String(event.id)
            root.waitingText = String(event.describe)
        } else if (event.type === "notice") {
            add("sys", String(event.text))
        } else if (event.type === "error") {
            root.lastWasError = true
            add("sys", "ERROR // " + String(event.text))
        }
        // The end of the run (onExited below) is what frees the window, not the "done" line: a
        // process still exiting cannot be started again.
    }

    ListModel { id: messages }

    // status, then the conversation so far, then the window opens
    Process {
        id: starter
        stdout: StdioCollector {
            onStreamFinished: {
                try { root.status = JSON.parse(text) } catch (error) { root.status = null }
                root.runTool(restorer, ["history"])
            }
        }
    }
    Process {
        id: restorer
        stdout: StdioCollector {
            onStreamFinished: {
                messages.clear()
                try {
                    const saved = JSON.parse(text)
                    for (const m of saved.messages || []) root.add(String(m.who), String(m.text))
                    if (saved.pending) { root.waitingId = String(saved.pending.id); root.waitingText = String(saved.pending.describe) }
                } catch (error) { }
                root.present()
                if (root.sayAfterOpen !== "") { const t = root.sayAfterOpen; root.sayAfterOpen = ""; root.send(t) }
                if (root.listenAfterOpen) { root.listenAfterOpen = false; root.startListening() }
            }
        }
    }
    // ask and confirm: JSON lines as they come
    Process {
        id: asker
        stdout: SplitParser { onRead: data => root.handle(data) }
        onExited: { root.busy = false }
    }
    Process {
        id: listener
        stdout: SplitParser {
            onRead: data => {
                const event = Events.parse(data)
                if (!event) return
                if (event.type === "heard") {
                    if (String(event.text).trim() === "") root.add("sys", "NOTHING HEARD")
                    else root.send(String(event.text))
                } else if (event.type === "error") {
                    root.lastWasError = true
                    root.add("sys", "ERROR // " + String(event.text))
                }
            }
        }
        onExited: root.listening = false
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

    HyprlandFocusGrab {
        windows: [panel]
        active: root.open && root.focusWanted
        onCleared: root.focusWanted = false
    }

    PanelWindow {
        id: panel
        anchors { bottom: true; right: true }
        margins { bottom: Math.round(24 * root.s); right: Math.round(24 * root.s) }
        implicitWidth: Math.round(430 * root.s)
        implicitHeight: Math.round(560 * root.s)
        color: "transparent"
        exclusionMode: ExclusionMode.Ignore
        visible: root.open || curtainCover.running
        WlrLayershell.namespace: "wille-assistant"
        WlrLayershell.layer: WlrLayer.Top
        WlrLayershell.keyboardFocus: root.open ? WlrKeyboardFocus.OnDemand : WlrKeyboardFocus.None
        mask: Region { width: root.open ? panel.width : 0; height: root.open ? panel.height : 0 }

        Rectangle {
            id: card
            anchors.fill: parent
            color: Theme.black
            border.color: Theme.line
            border.width: 1

            MouseArea {                               // a click inside takes the keyboard
                anchors.fill: parent
                onPressed: function(mouse) { root.focusWanted = true; input.forceActiveFocus(); mouse.accepted = false }
            }

            PanelHeader {
                id: head
                width: parent.width
                uiScale: root.s
                title: "ASSISTANT"
                subtitle: Events.subtitle(root.status)
                precedence: Events.precedence(root.actionWaiting, root.lastWasError)

                // The small controls on the right of the header.
                Row {
                    anchors { right: parent.right; rightMargin: 16 * root.s; top: parent.top; topMargin: 14 * root.s }
                    spacing: 6 * root.s
                    CornerKey { visible: root.voiceOut; label: "VOX"; lit: true; uiScale: root.s; onClicked: root.stopSpeaking() }
                    CornerKey { label: "CLEAR"; uiScale: root.s; onClicked: root.clearAll() }
                    CornerKey { label: "✕"; uiScale: root.s; onClicked: root.hide() }
                }
            }

            // What is missing (a key, a model, a voice), in the words of the script.
            Rectangle {
                id: problems
                visible: root.hasProblems
                anchors { top: head.bottom; left: parent.left; right: parent.right
                          leftMargin: 14 * root.s; rightMargin: 14 * root.s; topMargin: 4 * root.s }
                height: visible ? problemText.implicitHeight + 14 * root.s : 0
                color: "transparent"
                border.width: 1; border.color: Theme.alert
                Text {
                    id: problemText
                    anchors { fill: parent; margins: 7 * root.s }
                    text: root.hasProblems ? root.status.problems.join("\n") : ""
                    textFormat: Text.PlainText
                    wrapMode: Text.WordWrap
                    font.family: Theme.mono; font.pixelSize: 9 * root.s
                    font.letterSpacing: 1 * root.s
                    color: Theme.alert
                }
            }

            ListView {
                id: list
                anchors { top: problems.visible ? problems.bottom : head.bottom; bottom: waiting.top
                          left: parent.left; right: parent.right; topMargin: 6 * root.s }
                clip: true
                spacing: 10 * root.s
                boundsBehavior: Flickable.StopAtBounds
                model: messages
                onCountChanged: positionViewAtEnd()
                header: Item { height: 4 * root.s; width: 1 }
                footer: Item {
                    width: list.width
                    height: root.busy || root.listening ? 30 * root.s : 8 * root.s
                    Text {
                        visible: root.busy || root.listening
                        x: 24 * root.s; y: 6 * root.s
                        text: root.listening ? "▸ LISTENING…" : "▸ WORKING…"
                        font.family: Theme.mono; font.pixelSize: 10 * root.s
                        font.letterSpacing: 3 * root.s; color: Theme.a1
                    }
                }
                delegate: Item {
                    id: row
                    required property string who
                    required property string body
                    width: list.width
                    height: tag.height + words.implicitHeight + 4 * root.s

                    Rectangle {                        // the left rule: cyan for the assistant
                        x: 14 * root.s; width: 2 * root.s; height: parent.height
                        color: row.who === "wille" ? Theme.a1 : row.who === "sys" ? Theme.dim : Theme.line
                    }
                    Text {
                        id: tag
                        x: 24 * root.s
                        text: row.who === "wille" ? "WILLE" : row.who === "you" ? "YOU" : "SYSTEM"
                        font.family: Theme.mono; font.pixelSize: 9 * root.s
                        font.letterSpacing: 3 * root.s
                        color: row.who === "wille" ? Theme.a1hi : Theme.muted
                    }
                    Text {
                        id: words
                        anchors { top: tag.bottom; topMargin: 2 * root.s }
                        x: 24 * root.s
                        width: parent.width - 48 * root.s
                        text: row.body
                        textFormat: Text.PlainText
                        wrapMode: Text.Wrap
                        font.family: Theme.mono; font.pixelSize: 12 * root.s
                        color: row.who === "sys" ? Theme.muted : Theme.fg
                    }
                }
            }

            // An action waits for a yes: nothing has run yet.
            Rectangle {
                id: waiting
                anchors { left: parent.left; right: parent.right; bottom: inputBox.top
                          leftMargin: 14 * root.s; rightMargin: 14 * root.s; bottomMargin: 6 * root.s }
                height: root.actionWaiting ? waitingColumn.implicitHeight + 16 * root.s : 0
                visible: root.actionWaiting
                color: "transparent"
                border.width: 1; border.color: Theme.a1
                Column {
                    id: waitingColumn
                    anchors { left: parent.left; right: parent.right; top: parent.top; margins: 8 * root.s }
                    spacing: 6 * root.s
                    Text {
                        width: parent.width
                        text: "RUN //  " + root.waitingText.toUpperCase()
                        textFormat: Text.PlainText
                        wrapMode: Text.Wrap
                        font.family: Theme.mono; font.pixelSize: 10 * root.s
                        font.letterSpacing: 1 * root.s; color: Theme.a1hi
                    }
                    Row {
                        spacing: 8 * root.s
                        Rectangle {
                            width: yesText.implicitWidth + 18 * root.s; height: 24 * root.s
                            color: yesArea.containsMouse ? Theme.a1 : "transparent"
                            border.width: 1; border.color: Theme.a1
                            Text {
                                id: yesText; anchors.centerIn: parent; text: "CONFIRM  ⏎"
                                font.family: Theme.mono; font.pixelSize: 9 * root.s; font.letterSpacing: 2 * root.s
                                color: yesArea.containsMouse ? Theme.bg : Theme.a1
                            }
                            MouseArea { id: yesArea; anchors.fill: parent; hoverEnabled: true; onClicked: root.answer(true) }
                        }
                        Rectangle {
                            width: noText.implicitWidth + 18 * root.s; height: 24 * root.s
                            color: noArea.containsMouse ? Theme.surface : "transparent"
                            border.width: 1; border.color: Theme.line
                            Text {
                                id: noText; anchors.centerIn: parent; text: "DECLINE  ESC"
                                font.family: Theme.mono; font.pixelSize: 9 * root.s; font.letterSpacing: 2 * root.s
                                color: Theme.muted
                            }
                            MouseArea { id: noArea; anchors.fill: parent; hoverEnabled: true; onClicked: root.answer(false) }
                        }
                    }
                }
            }

            // The input, drawn like the search of the start menu.
            Item {
                id: inputBox
                anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
                height: 52 * root.s
                Rectangle {
                    anchors { fill: parent; leftMargin: 14 * root.s; rightMargin: 14 * root.s
                              topMargin: 8 * root.s; bottomMargin: 10 * root.s }
                    color: "transparent"
                    border.width: 1
                    border.color: Qt.alpha(Theme.a1, 0.5)
                    Rectangle { anchors { left: parent.left; top: parent.top; bottom: parent.bottom } width: 3 * root.s; color: Theme.a1 }
                }
                Text {
                    x: 26 * root.s; anchors.verticalCenter: parent.verticalCenter
                    text: "▸"; font.family: Theme.mono; font.pixelSize: 13 * root.s; color: Theme.a1
                }
                TextInput {
                    id: input
                    anchors { left: parent.left; right: micKey.left; verticalCenter: parent.verticalCenter
                              leftMargin: 46 * root.s; rightMargin: 8 * root.s }
                    clip: true
                    selectByMouse: true
                    font.family: Theme.mono; font.pixelSize: 13 * root.s
                    color: Theme.fg
                    selectionColor: Theme.a1; selectedTextColor: Theme.bg
                    maximumLength: 4000
                    Text {
                        visible: input.text === ""
                        anchors.verticalCenter: parent.verticalCenter
                        text: root.actionWaiting ? "Enter: confirm   Esc: decline" : "Ask, or give an order…"
                        font: input.font; color: Theme.muted
                    }
                    function submit(): void {
                        const what = Events.onEnter(text, root.actionWaiting, root.busy)
                        if (what === "send") { const t = text; text = ""; root.send(t) }
                        else if (what === "confirm") root.answer(true)
                    }
                    Keys.onReturnPressed: submit()
                    Keys.onEnterPressed: submit()
                    Keys.onEscapePressed: {
                        const what = Events.onEscape(text, root.actionWaiting)
                        if (what === "decline") root.answer(false)
                        else if (what === "clear") text = ""
                    }
                }
                CornerKey {
                    id: micKey
                    visible: root.micOn
                    anchors { right: parent.right; rightMargin: 22 * root.s; verticalCenter: parent.verticalCenter }
                    label: "MIC"
                    filled: root.listening
                    uiScale: root.s
                    onClicked: root.startListening()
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
