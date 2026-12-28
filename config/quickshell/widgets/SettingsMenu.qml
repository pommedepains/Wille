pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import "../components"
import "../services/KeyCombo.js" as KeyCombo
import "../services/Revert.js" as Revert
import "../services/SettingsList.js" as SettingsList
import "../settings"
import "../theme"

// ═════════════════════════════════════════════════════════════════════
//   Wille settings menu: a few choices (keyboard layout, sounds, motion, lock
//   limits) and the maintenance tools (health check, updates, logbook, wallpapers).
//   The updates are here and not in the Control Center: they are a task, not a state.
//   Opened by the gear in the bar or SUPER + I.
//   IPC : qs ipc call settings toggle | show | hide
//
//   The choices are not defined here: wille-settings.sh --list says what exists,
//   what each can be and when it applies, and wille-settings.sh --set stores it.
// ═════════════════════════════════════════════════════════════════════

Scope {
    id: root

    property bool open: false
    property bool openPending: false
    property real curtainFrac: 1       // 1 covers the panel, 0 leaves it uncovered
    property int current: 0
    property string monitorResult: ""
    property var settingRows: []       // from wille-settings.sh --list
    property var families: []          // [{ name, count }], the left column
    property string family: ""         // the one shown on the right
    property string pane: "family"     // which column has the keys: "family" or "rows"
    property var entries: []           // the settings and tools of that family, in display order
    property string updatesNote: ""    // "7 packages waiting · Wille current", from scripts/updates_ctl.py
    property string status: ""
    property bool statusWarn: false
    property bool pendingRestart: false
    property bool editing: false       // a text row is being typed into
    property string filter: ""         // what the search box holds
    property bool searching: false     // the search box has the keys
    property bool capturing: false     // a shortcut row is waiting for the keys
    property bool captureArmed: false  // Hyprland shortcuts are off; keys may be read
    property string captureText: ""    // what is held or chosen so far
    property string captureNote: ""    // why the last try was refused
    property var trial: null           // a setting just changed that goes back unless kept (Revert.js)
    property int trialLeft: 0          // whole seconds before it goes back
    property bool reverting: false     // the save that is running puts the old value back

    readonly property real s: Math.max(0.5, Settings.scale)
    readonly property bool reducedMotion: Quickshell.env("WILLE_REDUCED_MOTION") === "1"
    readonly property string home: Quickshell.env("HOME")
    readonly property string configHome: Quickshell.env("XDG_CONFIG_HOME") || (home + "/.config")
    readonly property string shellDir: configHome + "/quickshell"
    readonly property string settingsScript: shellDir + "/wille-settings.sh"
    readonly property string captureScript: shellDir + "/scripts/wille-capture.sh"
    readonly property color paper: Theme.black
    readonly property color ink: Theme.fg
    readonly property color muted: Theme.muted
    readonly property color line: Theme.line
    readonly property color accent: Theme.a1
    readonly property color alertColor: Theme.alert
    readonly property color darkInk: Theme.bg

    // Maintenance tools. Those that print something open a terminal and wait for Enter.
    readonly property var tools: [
        { key: "health", label: "RUN HEALTH CHECK", note: "Test the shell, the bar, the lock and the login",
          cmd: ["kitty", "sh", "-c",
                "\"$1\" --run; \"$1\" --status; printf '\\nPress Enter to close. '; read -r _",
                "sh", shellDir + "/wille-health.sh"] },
        { key: "selftest", label: "RUN SELF CHECK", note: "Test the taskbar, shortcuts, cursor, Bluetooth, speed and load on this computer",
          cmd: ["kitty", "sh", "-c",
                "python3 \"$1\"; printf '\\nPress Enter to close. '; read -r _",
                "sh", shellDir + "/selftest.py"] },
        { key: "backup", label: "BACK UP SETTINGS", note: "Keep a copy of your settings file (the ten newest are kept)",
          cmd: ["kitty", "sh", "-c",
                "\"$1\" --backup && printf 'Saved. '; printf '\\nPress Enter to close. '; read -r _",
                "sh", settingsScript] },
        { key: "restore", label: "RESTORE SETTINGS", note: "Choose a backup to put back; what you have now is kept too",
          cmd: ["kitty", "sh", "-c",
                "\"$1\" --restore-ui; printf '\\nPress Enter to close. '; read -r _",
                "sh", settingsScript] },
        { key: "update", label: "CHECK FOR UPDATES", note: updatesNote !== "" ? updatesNote : "System packages and Wille, compared with their sources",
          cmd: ["kitty", "sh", "-c",
                "\"$1\" upgrade --check; printf '\\nPress Enter to close. '; read -r _",
                "sh", shellDir + "/wille.sh"] },
        { key: "upgrade", label: "UPDATE EVERYTHING", note: "Snapshot, system update, Wille check and health check, in a terminal",
          cmd: ["kitty", "sh", "-c",
                "\"$1\" upgrade; printf '\\nPress Enter to close. '; read -r _",
                "sh", shellDir + "/wille.sh"] },
        { key: "logbook", label: "OPEN LOGBOOK", note: "What the system noted, newest last",
          cmd: [shellDir + "/wille-log.sh", "--view"] },
        { key: "wallpaper", label: "ADD A WALLPAPER", note: "Pick an image and add it to the wallpapers",
          cmd: [shellDir + "/add-wallpaper.sh", "--choose"] },
        { key: "keyboard", label: "TEST THE KEYBOARD AGAIN", note: "Press the key labelled A, as at the first start",
          cmd: [shellDir + "/wille-keyboard.sh", "--retest"] },
        { key: "restart", label: "RESTART THE SHELL", note: "Needed for the settings marked restart",
          cmd: [shellDir + "/restart.sh"] }
    ]

    // ── Reading the settings ──
    function parseValues(text) {
        const result = []
        for (const part of String(text).split(",")) {
            if (part === "") continue
            const at = part.indexOf(":")
            result.push(at < 0 ? { value: part, label: part }
                               : { value: part.slice(0, at), label: part.slice(at + 1) })
        }
        return result
    }
    function parseSettings(text) {
        const rows = []
        for (const raw of String(text).split("\n")) {
            const f = raw.split("\t")
            if (f.length < 7) continue
            // Values "@text:24" and "@bind" mean typed text (24 characters at most; keys).
            const editor = f[5].indexOf("@text") === 0 ? "text" : (f[5] === "@bind" ? "bind" : "")
            const max = editor === "text" ? (parseInt(f[5].slice(6)) || 24) : 40
            rows.push({ kind: "setting", key: f[0], group: f[1], label: f[2], note: f[3],
                        current: f[4], values: editor ? [] : parseValues(f[5]), applies: f[6],
                        editor: editor, max: max })
        }
        settingRows = rows
        rebuild()
    }
    function rebuild() {
        const keep = (current >= 0 && current < entries.length) ? entries[current].key : ""
        const list = SettingsList.families(settingRows, tools, filter)
        families = list
        // The family on screen stays unless a search left it without a match.
        let found = false
        for (const f of list) if (f.name === family) found = true
        if (!found) family = list.length > 0 ? list[0].name : ""
        entries = SettingsList.entries(settingRows, tools, family, filter)
        let at = -1
        for (let i = 0; i < entries.length; i++) if (entries[i].key === keep) at = i
        current = at >= 0 ? at : 0
    }
    function familyIndex() {
        for (let i = 0; i < families.length; i++) if (families[i].name === family) return i
        return 0
    }
    function setFamily(name) {
        if (name === family) return
        family = name
        entries = SettingsList.entries(settingRows, tools, family, filter)
        current = 0
        list.positionViewAtBeginning()
    }
    function setFilter(text) {
        if (text === filter) return
        filter = text
        rebuild()
        // A search shows its results at once.
        if (filter.trim() !== "") { current = 0; pane = "rows" }
    }
    function startSearch() {
        if (editing || capturing) return
        searching = true
    }
    function endSearch(clear) {
        searching = false
        if (clear) setFilter("")
        keys.forceActiveFocus()
    }
    function valueLabel(row) {
        // Heads and tools have no values; their text is hidden but still evaluated.
        if (!row || !row.values) return ""
        if (row.editor) return row.current
        for (const v of row.values) if (v.value === row.current) return v.label
        return row.current === "" ? "?" : row.current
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
        status = ""
        statusWarn = false
        loadProc.running = true
        updatesProc.running = true
        curtainCover.stop()
        curtainFrac = reducedMotion ? 0 : 1
        editing = false
        searching = false
        pane = "family"
        open = true
        keys.forceActiveFocus()
        if (!reducedMotion) curtainReveal.restart()
    }
    function hide() {
        if (trial) keepTrial()
        endCapture()
        searching = false
        if (filter !== "") setFilter("")
        if (!open) return
        open = false
        curtainReveal.stop()
        if (reducedMotion) curtainFrac = 1
        else curtainCover.restart()
    }

    // ── Moving and choosing ──
    function move(step) {
        if (pane === "family") {
            const f = families.length
            if (f > 0) setFamily(families[(familyIndex() + step + f) % f].name)
            return
        }
        const n = entries.length
        if (n === 0) return
        current = (current + step + n) % n
        const at = current
        list.positionViewAtIndex(at, ListView.Contain)
    }
    function enterRows() { if (entries.length > 0) pane = "rows" }
    function switchPane() {
        if (pane === "family") enterRows()
        else pane = "family"
    }
    function canCycle(index) {
        const row = entries[index]
        return !!row && row.kind === "setting" && !row.editor && row.values.length > 1
    }
    // Next (or previous) allowed value of a setting, saved at once.
    function cycle(index, step) {
        const row = entries[index]
        if (!row || row.kind !== "setting" || row.editor || row.values.length === 0) return
        let at = 0
        for (let i = 0; i < row.values.length; i++) if (row.values[i].value === row.current) at = i
        const next = row.values[(at + step + row.values.length) % row.values.length]
        if (setProc.running) return
        setProc.command = [settingsScript, "--set", row.key, next.value]
        setProc.pendingKey = row.key
        setProc.pendingValue = next.value
        setProc.pendingOld = row.current
        setProc.pendingName = row.label
        setProc.pendingLabel = row.label + " = " + next.label
        setProc.pendingApplies = row.applies
        setProc.running = true
    }
    // ── Shortcut capture ──
    // Hyprland keeps SUPER + key for itself, so for the moment of choosing the shortcuts are
    // switched off (wille-capture.sh); they come back when the choice ends, whichever way.
    function startCapture() {
        capturing = true
        captureArmed = false
        captureText = ""
        captureNote = ""
        captureStart.running = true
    }
    function endCapture() {
        if (!capturing && !captureArmed) return
        capturing = false
        captureArmed = false
        captureText = ""
        captureStop.running = true
        keys.forceActiveFocus()
    }
    function captureKey(event) {
        if (!captureArmed) return
        const result = KeyCombo.fromEvent(event.key, event.modifiers)
        if (result.state === "cancel") { endCapture(); return }
        if (result.state === "pending") { captureText = result.text; captureNote = ""; return }
        if (result.state === "refused") { captureNote = result.reason; return }
        const row = entries[current]
        const clash = KeyCombo.conflict(settingRows, row.key, result.text)
        if (clash) { captureText = result.text; captureNote = "ALREADY USED BY " + clash.label.toUpperCase(); return }
        const text = result.text
        endCapture()
        if (text === row.current || setProc.running) return
        setProc.command = [settingsScript, "--set", row.key, text]
        setProc.pendingKey = row.key
        setProc.pendingValue = text
        setProc.pendingLabel = row.label + " = " + text
        setProc.pendingApplies = row.applies
        setProc.running = true
    }

    Process {
        id: captureStart
        command: [root.captureScript, "--start"]
        onExited: { if (root.capturing) root.captureArmed = true }
    }
    Process {
        id: captureStop
        command: [root.captureScript, "--stop"]
    }

    // ── Trying a setting ──
    // A change to the look of the screen is applied at once and goes back after ten seconds
    // unless it is kept (Y), or the menu is closed. Z or Esc sends it back sooner.
    function startTrial(key, label, oldValue, newValue) {
        if (Revert.replaces(trial, key)) keepTrial()     // another setting: the first one is kept
        trial = Revert.begin(trial, key, label, oldValue, newValue, 10, Date.now())
        trialLeft = Revert.remaining(trial, Date.now())
        trialTick.restart()
    }
    function keepTrial() {
        trialTick.stop()
        if (trial) status = "KEPT  " + trial.label.toUpperCase()
        trial = null
        trialLeft = 0
    }
    function revertTrial() {
        trialTick.stop()
        const t = trial
        trial = null
        trialLeft = 0
        if (!t || setProc.running) return
        reverting = true
        setProc.command = [settingsScript, "--set", t.key, t.oldValue]
        setProc.pendingKey = t.key
        setProc.pendingValue = t.oldValue
        setProc.pendingOld = ""
        setProc.pendingName = t.label
        setProc.pendingLabel = t.label + " = " + t.oldValue
        setProc.pendingApplies = "now"
        setProc.running = true
    }
    Timer {
        id: trialTick
        interval: 250; repeat: true
        onTriggered: {
            root.trialLeft = Revert.remaining(root.trial, Date.now())
            if (Revert.expired(root.trial, Date.now())) root.revertTrial()
        }
    }

    // Typed rows: save the text, or give it up.
    function commitEdit(index, text) {
        const row = entries[index]
        editing = false
        keys.forceActiveFocus()
        const value = String(text).trim()
        if (!row || !row.editor || value === "" || value === row.current || setProc.running) return
        setProc.command = [settingsScript, "--set", row.key, value]
        setProc.pendingKey = row.key
        setProc.pendingValue = value
        setProc.pendingLabel = row.label + " = " + value
        setProc.pendingApplies = row.applies
        setProc.running = true
    }
    function stopEdit() {
        editing = false
        keys.forceActiveFocus()
    }
    function activate(index) {
        const row = entries[index]
        if (!row) return
        if (row.kind === "setting" && row.editor === "bind") { startCapture(); return }
        if (row.kind === "setting" && row.editor) { editing = true; return }
        if (row.kind === "setting") { cycle(index, 1); return }
        if (row.kind !== "tool") return
        hide()
        runTimer.pending = row.cmd
        runTimer.restart()
    }

    Timer {
        id: runTimer
        property var pending: []
        interval: 250       // let the menu give up the keyboard first
        onTriggered: {
            // A tool that prints something runs in the terminal chosen in the settings (APPS).
            if (pending.length > 0 && pending[0] === "kitty")
                Quickshell.execDetached(["python3", "-S", root.shellDir + "/scripts/defaults_ctl.py", "run-in-terminal"].concat(pending.slice(1)))
            else if (pending.length > 0)
                Quickshell.execDetached(pending)
            pending = []
        }
    }

    IpcHandler {
        target: "settings"
        function toggle(): void { root.toggle() }
        function show(): void   { root.show() }
        function hide(): void   { root.hide() }
    }

    Process {
        id: monitor
        command: ["/bin/sh", Qt.resolvedUrl("../active-monitor.sh").toString().replace("file://", "")]
        stdout: StdioCollector { onStreamFinished: { root.monitorResult = text.trim(); root.finishOpen() } }
        onExited: Qt.callLater(root.finishOpen)
    }
    Timer { id: monitorTimeout; interval: 800; onTriggered: { monitor.running = false; root.finishOpen() } }

    // What waits to be updated, for the note of CHECK FOR UPDATES. The answer is kept half an hour by
    // the script, so opening the menu does not wait for the network.
    Process {
        id: updatesProc
        command: ["python3", "-S", root.shellDir + "/scripts/updates_ctl.py", "check"]
        stdout: StdioCollector {
            onStreamFinished: {
                try {
                    const info = JSON.parse(text)
                    const packages = info.packages < 0 ? "System packages unknown"
                                   : info.packages === 0 ? "System up to date"
                                   : info.packages + (info.packages === 1 ? " package" : " packages") + " waiting"
                    const wille = ({ current: "Wille current", newer: "NEWER WILLE", offline: "Wille offline" })[info.wille] || "Wille unknown"
                    root.updatesNote = packages + "  \u00b7  " + wille
                    root.rebuild()
                } catch (error) { }
            }
        }
    }

    Process {
        id: loadProc
        command: [root.settingsScript, "--list"]
        stdout: StdioCollector { onStreamFinished: root.parseSettings(text) }
    }

    Process {
        id: setProc
        property string pendingKey: ""
        property string pendingValue: ""
        property string pendingLabel: ""
        property string pendingApplies: ""
        property string pendingOld: ""
        property string pendingName: ""
        onExited: (code) => {
            if (code === 0 && root.reverting) {
                root.reverting = false
                root.status = "WENT BACK  " + pendingLabel.toUpperCase()
                root.statusWarn = false
            } else if (code === 0) {
                if (Revert.eligible(pendingKey, pendingApplies) && pendingOld !== pendingValue) root.startTrial(pendingKey, pendingName, pendingOld, pendingValue)
                let note = ""
                if (pendingApplies === "restart") { root.pendingRestart = true; note = "  ·  RESTART THE SHELL TO APPLY" }
                else if (pendingApplies === "lock") note = "  ·  AT THE NEXT LOCK"
                root.status = "SAVED  " + pendingLabel.toUpperCase() + note
                root.statusWarn = pendingApplies === "restart"
            } else {
                root.status = "COULD NOT SAVE  " + pendingLabel.toUpperCase()
                root.statusWarn = true
            }
            loadProc.running = true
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
        WlrLayershell.namespace: "wille-settings"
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
                if (root.capturing) { root.captureKey(e); e.accepted = true; return }
                if (root.editing) return    // the text box has the keys
                if (k === Qt.Key_Slash || (k === Qt.Key_F && (e.modifiers & Qt.ControlModifier))) {
                    root.startSearch(); e.accepted = true
                }
                else if (root.trial && k === Qt.Key_Y) { root.keepTrial(); e.accepted = true }
                else if (root.trial && (k === Qt.Key_Z || k === Qt.Key_Escape)) { root.revertTrial(); e.accepted = true }
                else if (k === Qt.Key_Escape && root.filter !== "") { root.setFilter(""); e.accepted = true }
                else if (k === Qt.Key_Escape && root.pane === "rows") { root.pane = "family"; e.accepted = true }
                else if (k === Qt.Key_Escape) { root.hide(); e.accepted = true }
                else if (k === Qt.Key_Down || k === Qt.Key_S) { root.move(1); e.accepted = true }
                else if (k === Qt.Key_Up || k === Qt.Key_W) { root.move(-1); e.accepted = true }
                // Tab goes from one column to the other.
                else if (k === Qt.Key_Tab || k === Qt.Key_Backtab) { root.switchPane(); e.accepted = true }
                else if (k === Qt.Key_Right || k === Qt.Key_D) {
                    if (root.pane === "family") root.enterRows()
                    else root.cycle(root.current, 1)
                    e.accepted = true
                }
                else if (k === Qt.Key_Left || k === Qt.Key_A) {
                    if (root.pane === "rows" && root.canCycle(root.current)) root.cycle(root.current, -1)
                    else root.pane = "family"
                    e.accepted = true
                }
                else if (k === Qt.Key_Return || k === Qt.Key_Enter || k === Qt.Key_Space) {
                    if (root.pane === "family") root.enterRows()
                    else root.activate(root.current)
                    e.accepted = true
                }
            }

            Rectangle {
                id: card
                readonly property real headHeight: 64 * root.s
                // The line of messages at the bottom grows to hold a long message (three lines at most).
                readonly property real footHeight: Math.max(44 * root.s, footText.implicitHeight + 24 * root.s)
                readonly property real sideWidth: 200 * root.s
                // A fixed size: the card does not change shape from one family to the next.
                width: Math.min(900 * root.s, panel.width - 32)
                height: Math.min(560 * root.s, panel.height * 0.9)
                anchors.centerIn: parent
                color: root.paper
                border.color: Theme.line
                border.width: 1
                // Clicks on the card must not fall through to the click-away area behind it.
                MouseArea { anchors.fill: parent }

                PanelHeader {
                    id: header
                    width: parent.width; height: card.headHeight
                    uiScale: root.s
                    title: "SETTINGS"
                    subtitle: "SHELL CONFIGURATION"
                    precedence: root.trial ? "PRIORITY" : "ROUTINE"
                    // Search: "/" or Ctrl+F; Enter keeps the filter and goes to the list.
                    Rectangle {
                        anchors { right: parent.right; rightMargin: 24 * root.s; verticalCenter: parent.verticalCenter }
                        width: 190 * root.s; height: 28 * root.s
                        color: root.paper
                        border.color: root.searching ? root.accent : root.line
                        border.width: 1
                        Text {
                            visible: !root.searching && root.filter === ""
                            anchors { fill: parent; leftMargin: 8 * root.s }
                            verticalAlignment: Text.AlignVCenter
                            text: "/  SEARCH"
                            font.family: Theme.mono; font.pixelSize: 11 * root.s
                            font.letterSpacing: 2 * root.s; color: root.muted
                        }
                        TextInput {
                            id: searchBox
                            visible: root.searching || root.filter !== ""
                            anchors { fill: parent; leftMargin: 8 * root.s; rightMargin: 8 * root.s }
                            verticalAlignment: TextInput.AlignVCenter
                            clip: true
                            maximumLength: 40
                            color: root.accent
                            selectionColor: root.accent; selectedTextColor: root.darkInk
                            font.family: Theme.mono; font.pixelSize: 12 * root.s
                            font.letterSpacing: 1 * root.s
                            onTextChanged: root.setFilter(text)
                            onAccepted: root.endSearch(false)
                            Keys.onEscapePressed: root.endSearch(true)
                            Keys.onDownPressed: root.endSearch(false)
                            Connections {
                                target: root
                                function onSearchingChanged() {
                                    if (root.searching) { searchBox.forceActiveFocus() }
                                }
                                function onFilterChanged() {
                                    if (root.filter === "" && searchBox.text !== "") searchBox.text = ""
                                }
                            }
                        }
                    }
                }

                // ── Left: the families ──
                Item {
                    id: side
                    anchors { top: header.bottom; bottom: footer.top; left: parent.left }
                    width: card.sideWidth
                    Rectangle { anchors.right: parent.right; width: 1; height: parent.height; color: root.line }
                    Column {
                        anchors { top: parent.top; topMargin: 10 * root.s; left: parent.left; right: parent.right }
                        Repeater {
                            model: root.families
                            delegate: Item {
                                id: fam
                                required property int index
                                required property var modelData
                                readonly property bool shown: root.family === modelData.name
                                readonly property bool lit: shown && root.pane === "family"
                                width: side.width; height: 44 * root.s
                                opacity: entered

                                // Opening: the rows come one after the other, not all at once.
                                property real entered: root.open ? 1 : 0
                                Behavior on entered {
                                    enabled: !root.reducedMotion
                                    SequentialAnimation {
                                        PauseAnimation { duration: root.open ? fam.index * Theme.durStagger : 0 }
                                        NumberAnimation { duration: Theme.durMed }
                                    }
                                }
                                Rectangle {
                                    x: 6 * root.s; y: 2 * root.s
                                    width: parent.width - 12 * root.s; height: parent.height - 4 * root.s
                                    color: fam.lit ? root.accent : (famMA.containsMouse ? Theme.surface : "transparent")
                                    border.width: fam.shown && !fam.lit ? 1 : 0
                                    border.color: root.accent
                                }
                                // A small bar marks the family on screen.
                                Rectangle {
                                    visible: fam.shown
                                    x: 6 * root.s; y: 2 * root.s; width: 3 * root.s; height: parent.height - 4 * root.s
                                    color: fam.lit ? root.darkInk : root.accent
                                }
                                Text {
                                    anchors { left: parent.left; leftMargin: 24 * root.s; verticalCenter: parent.verticalCenter }
                                    text: fam.modelData.name
                                    font.family: Theme.mono; font.pixelSize: 12 * root.s
                                    font.letterSpacing: 3 * root.s
                                    color: fam.lit ? root.darkInk : (fam.shown ? root.accent : root.ink)
                                }
                                // During a search: how many rows of the family match.
                                Text {
                                    visible: root.filter !== ""
                                    anchors { right: parent.right; rightMargin: 16 * root.s; verticalCenter: parent.verticalCenter }
                                    text: fam.modelData.count
                                    font.family: Theme.mono; font.pixelSize: 10 * root.s
                                    color: fam.lit ? root.darkInk : root.muted
                                }
                                MouseArea {
                                    id: famMA; anchors.fill: parent; hoverEnabled: true
                                    cursorShape: Qt.PointingHandCursor
                                    onClicked: {
                                        if (root.editing) root.stopEdit()
                                        if (root.capturing) root.endCapture()
                                        root.pane = "family"
                                        root.setFamily(fam.modelData.name)
                                    }
                                }
                            }
                        }
                    }
                }

                // ── Right: the rows of the family ──
                Text {
                    id: familyTitle
                    anchors { top: header.bottom; left: side.right; leftMargin: 24 * root.s; topMargin: 14 * root.s }
                    text: root.family
                    font.family: Theme.mono; font.pixelSize: 10 * root.s
                    font.letterSpacing: 3 * root.s; color: root.accent
                }

                Text {
                    visible: root.entries.length === 0
                    anchors { horizontalCenter: parent.horizontalCenter; verticalCenter: parent.verticalCenter }
                    text: "NOTHING MATCHES \"" + root.filter.toUpperCase() + "\""
                    font.family: Theme.mono; font.pixelSize: 12 * root.s
                    font.letterSpacing: 2 * root.s; color: root.muted
                }

                ListView {
                    id: list
                    anchors { top: familyTitle.bottom; topMargin: 8 * root.s; bottom: footer.top; left: side.right; right: parent.right }
                    clip: true
                    interactive: contentHeight > height
                    boundsBehavior: Flickable.StopAtBounds
                    model: root.entries
                    currentIndex: root.current

                    delegate: Item {
                        id: row
                        required property int index
                        required property var modelData
                        readonly property bool isSetting: modelData.kind === "setting"
                        readonly property bool selected: root.pane === "rows" && root.current === index
                        readonly property bool warn: modelData.key === "restart" && root.pendingRestart
                        readonly property bool isEditing: selected && root.editing && !!modelData.editor
                        property real fill: selected ? 1 : 0
                        Behavior on fill {
                            NumberAnimation {
                                duration: root.reducedMotion ? 0 : Theme.durMed
                                easing.type: Easing.BezierSpline
                                easing.bezierCurve: Theme.curveCover
                            }
                        }
                        width: list.width
                        // A long note goes on to the next lines instead of being cut short with "...".
                        height: Math.max((isSetting ? 58 : 50) * root.s, textColumn.implicitHeight + 22 * root.s)

                        Rectangle {
                            x: 6 * root.s; y: 3 * root.s
                            width: (parent.width - 12 * root.s) * row.fill
                            height: parent.height - 6 * root.s
                            color: root.accent
                        }
                        Column {
                            id: textColumn
                            x: 24 * root.s; anchors.verticalCenter: parent.verticalCenter
                            width: parent.width - 220 * root.s
                            spacing: 4 * root.s
                            Text {
                                width: parent.width; elide: Text.ElideRight
                                text: row.modelData.label ? String(row.modelData.label).toUpperCase() : ""
                                font.family: Theme.mono; font.pixelSize: 13 * root.s
                                font.letterSpacing: 2 * root.s
                                color: row.fill > 0.5 ? root.darkInk : (row.warn ? root.alertColor : root.ink)
                            }
                            Text {
                                width: parent.width
                                wrapMode: Text.WordWrap
                                maximumLineCount: 6
                                elide: Text.ElideRight
                                text: row.warn ? "REQUIRED FOR THE SETTINGS YOU CHANGED" : (row.modelData.note || "")
                                font.family: Theme.mono; font.pixelSize: 10 * root.s
                                color: row.fill > 0.5 ? root.darkInk : (row.warn ? root.alertColor : root.muted)
                            }
                        }
                        Text {
                            visible: row.isSetting && !row.isEditing && !(row.selected && root.capturing)
                            width: Math.min(implicitWidth, 190 * root.s)
                            elide: Text.ElideLeft
                            horizontalAlignment: Text.AlignRight
                            anchors { right: parent.right; rightMargin: 24 * root.s; verticalCenter: parent.verticalCenter }
                            text: row.modelData.editor ? "[ " + root.valueLabel(row.modelData) + " ]  ↵"
                                                       : "◂  " + root.valueLabel(row.modelData) + "  ▸"
                            font.family: Theme.mono; font.pixelSize: 12 * root.s
                            font.letterSpacing: 1.5 * root.s
                            color: row.fill > 0.5 ? root.darkInk : root.accent
                        }
                        // A shortcut row waiting for the keys.
                        Rectangle {
                            visible: row.selected && root.capturing && row.modelData.editor === "bind"
                            anchors { right: parent.right; rightMargin: 24 * root.s; verticalCenter: parent.verticalCenter }
                            width: 230 * root.s; height: 28 * root.s
                            color: root.paper
                            border.color: root.captureNote !== "" ? root.alertColor : root.darkInk; border.width: 1
                            Text {
                                anchors { fill: parent; leftMargin: 8 * root.s; rightMargin: 8 * root.s }
                                verticalAlignment: Text.AlignVCenter
                                elide: Text.ElideLeft
                                text: root.captureText !== "" ? root.captureText
                                                              : (root.captureArmed ? "PRESS THE KEYS" : "...")
                                color: root.captureNote !== "" ? root.alertColor : root.accent
                                font.family: Theme.mono; font.pixelSize: 12 * root.s
                                font.letterSpacing: 1 * root.s
                            }
                        }
                        // The text box of a typed row.
                        Rectangle {
                            visible: row.isEditing
                            anchors { right: parent.right; rightMargin: 24 * root.s; verticalCenter: parent.verticalCenter }
                            width: 190 * root.s; height: 28 * root.s
                            color: root.paper
                            border.color: root.darkInk; border.width: 1
                            TextInput {
                                id: box
                                anchors { fill: parent; leftMargin: 8 * root.s; rightMargin: 8 * root.s }
                                verticalAlignment: TextInput.AlignVCenter
                                clip: true
                                color: root.accent
                                selectionColor: root.accent; selectedTextColor: root.darkInk
                                font.family: Theme.mono; font.pixelSize: 12 * root.s
                                font.letterSpacing: 1 * root.s
                                maximumLength: row.modelData.max || 40
                                validator: RegularExpressionValidator {
                                    regularExpression: row.modelData.editor === "bind" ? /[A-Za-z0-9_: +]*/ : /[^\n\t]*/
                                }
                                onAccepted: root.commitEdit(row.index, text)
                                Keys.onEscapePressed: root.stopEdit()
                                Connections {
                                    target: row
                                    function onIsEditingChanged() {
                                        if (row.isEditing) {
                                            box.text = row.modelData.current
                                            box.forceActiveFocus()
                                            box.selectAll()
                                        }
                                    }
                                }
                            }
                        }
                        Text {
                            visible: row.modelData.kind === "tool"
                            anchors { right: parent.right; rightMargin: 24 * root.s; verticalCenter: parent.verticalCenter }
                            text: "↵"
                            font.family: Theme.mono; font.pixelSize: 14 * root.s
                            color: row.fill > 0.5 ? root.darkInk : root.muted
                        }
                        Rectangle {
                            anchors.bottom: parent.bottom
                            x: 12 * root.s; width: parent.width - 24 * root.s; height: 1
                            color: root.line
                        }
                        MouseArea {
                            anchors.fill: parent
                            enabled: !row.isEditing
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onEntered: if (!root.editing && !root.capturing) { root.pane = "rows"; root.current = row.index }
                            onClicked: {
                                if (root.editing) root.stopEdit()
                                if (root.capturing) root.endCapture()
                                root.pane = "rows"
                                root.current = row.index
                                root.activate(row.index)
                            }
                        }
                    }
                }

                Item {
                    id: footer
                    anchors { bottom: parent.bottom; left: parent.left; right: parent.right }
                    height: card.footHeight
                    Rectangle { x: 12 * root.s; width: parent.width - 24 * root.s; height: 1; color: root.line }
                    Row {
                        visible: root.trial !== null
                        anchors { right: parent.right; rightMargin: 16 * root.s; verticalCenter: parent.verticalCenter }
                        spacing: 8 * root.s
                        MenuFooterButton { text: "Y  KEEP"; reducedMotion: root.reducedMotion; width: 104 * root.s; onClicked: root.keepTrial() }
                        MenuFooterButton { text: "Z  REVERT"; reducedMotion: root.reducedMotion; width: 112 * root.s; onClicked: root.revertTrial() }
                    }
                    Text {
                        id: footText
                        anchors.verticalCenter: parent.verticalCenter
                        x: 16 * root.s
                        width: parent.width - 32 * root.s - (root.trial ? 240 * root.s : 0)
                        horizontalAlignment: root.trial ? Text.AlignLeft : Text.AlignHCenter
                        wrapMode: Text.WordWrap
                        maximumLineCount: 3
                        elide: Text.ElideRight
                        text: root.trial ? Revert.message(root.trial, root.trialLeft) : root.capturing ? (root.captureNote !== "" ? root.captureNote + "  ·  TRY AGAIN, OR ESC TO CANCEL"
                                                      : "PRESS THE NEW KEYS · ESC CANCEL")
                          : root.editing ? "TYPE · ENTER SAVE · ESC CANCEL"
                                          : root.searching ? "TYPE TO FILTER · ENTER KEEP · ESC CLEAR"
                          : (root.status !== "" ? root.status
                             : (root.filter !== "" ? "FILTER  " + root.filter.toUpperCase() + "  ·  ESC CLEARS IT"
                                                   : (root.pane === "family"
                                                      ? "↑↓ FAMILY · → / ENTER OPEN · / SEARCH · ESC QUIT"
                                                      : "↑↓ SELECT · ←→ / ENTER CHANGE · TAB FAMILIES · / SEARCH · ESC BACK")))
                        font.family: Theme.mono; font.pixelSize: 10 * root.s
                        font.letterSpacing: 1.5 * root.s
                        color: (root.statusWarn || (root.capturing && root.captureNote !== "")) ? root.alertColor : (root.trial ? root.ink : root.muted)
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
