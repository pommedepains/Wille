import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import Quickshell.Hyprland
import "../services/DockList.js" as DockList
import "../services/DockEvents.js" as DockEvents

// ═════════════════════════════════════════════════════════════════════
//   The taskbar for minimized windows. SUPER + H puts the active window away (dock.py
//   moves it to a hidden workspace); this strip lists what is away, on the screen edge
//   chosen in the settings. It stays retracted to a thin handle, opens when the pointer
//   rests on the handle, and shows itself for a moment each time a window is minimized.
//
//   Kept applications (dock.py pin) have a tile of their own whether or not a window is
//   minimized, so the handle is always on the edge once one is kept. A click restores,
//   focuses or starts it; right click on any tile moves it or keeps / drops it.
//
//   IPC : qs ipc call dock toggle | show | hide | refresh | peek | reload
//         toggle/show/hide  open it by hand (it stays open until hidden)
//         refresh           read the list of minimized windows again
//         peek              refresh, then show it for a moment (dock.py calls this)
//         reload            read the settings again (wille-settings.sh calls this)
//
//   Settings (wille-settings.sh): dock-edge = bottom | top | left | right,
//   dock-mode = auto (retracts) | always (stays open while a window is minimized).
// ═════════════════════════════════════════════════════════════════════

Scope {
    id: root

    property var windows: []               // from dock.py list: { key, kind, address, app, title, state, count }
    property string edge: "bottom"
    property string mode: "auto"
    property bool pinned: false            // opened by hand
    property bool peeking: false           // shown for a moment after minimizing
    property bool hovered: false           // the pointer is on the handle or the strip
    property var hotByScreen: ({})

    readonly property bool reducedMotion: Quickshell.env("WILLE_REDUCED_MOTION") === "1"
    readonly property string home: Quickshell.env("HOME")
    readonly property string configHome: Quickshell.env("XDG_CONFIG_HOME") || (home + "/.config")
    readonly property string dockScript: Qt.resolvedUrl("../dock.py").toString().replace("file://", "")
    readonly property string settingsScript: configHome + "/quickshell/wille-settings.sh"
    readonly property int count: windows.length
    // Something to show: a minimized window, or the strip opened by hand.
    readonly property bool active: count > 0 || pinned
    readonly property bool expanded: pinned || peeking || hovered || (mode === "always" && count > 0)

    // ── Reading ──
    function refresh() {
        if (!listProc.running) listProc.running = true
    }
    function reload() {
        if (!settingsProc.running) settingsProc.running = true
    }
    function parseList(text) {
        const clean = DockList.parse(text)
        if (clean === null) {
            console.warn("Dock: dock.py gave no usable list")
            return
        }
        windows = clean
        if (clean.length === 0) { peeking = false; peekTimer.stop() }
    }
    function parseSettings(text) {
        for (const raw of String(text).split("\n")) {
            const f = raw.split("\t")
            if (f.length < 7) continue
            if (f[0] === "dock-edge" && ["bottom", "top", "left", "right"].indexOf(f[4]) >= 0) edge = f[4]
            if (f[0] === "dock-mode" && ["auto", "always"].indexOf(f[4]) >= 0) mode = f[4]
        }
    }

    // ── Showing ──
    function show()   { pinned = true }
    function hide()   { pinned = false; peeking = false; peekTimer.stop() }
    function toggle() { if (pinned) hide(); else show() }
    function peek() {
        refresh()
        peeking = true
        peekTimer.restart()
    }

    // The pointer is on one dock (one per screen): retract a moment after it leaves all of them.
    function noteHot(screenName, hot) {
        const map = Object.assign({}, hotByScreen)
        map[screenName] = hot
        hotByScreen = map
        let any = false
        for (const k in map) if (map[k]) any = true
        if (any) { retractTimer.stop(); hovered = true }
        else retractTimer.restart()
    }

    // ── Acting (dock.py tells the shell to refresh afterwards) ──
    function restore(address) {
        peeking = false
        Quickshell.execDetached(["python3", "-S", dockScript, "restore", address])
    }
    function closeWindow(address) {
        Quickshell.execDetached(["python3", "-S", dockScript, "close", address])
    }
    function activate(key) {
        peeking = false
        Quickshell.execDetached(["python3", "-S", dockScript, "activate", key])
    }
    function move(key, step) {
        Quickshell.execDetached(["python3", "-S", dockScript, "move", key, String(step)])
    }
    function keep(address) {
        Quickshell.execDetached(["python3", "-S", dockScript, "pin", address])
    }
    function unkeep(key) {
        Quickshell.execDetached(["python3", "-S", dockScript, "unpin", key])
    }
    function restoreAll() {
        peeking = false
        Quickshell.execDetached(["python3", "-S", dockScript, "restore-all"])
    }

    IpcHandler {
        target: "dock"
        function toggle(): void  { root.toggle() }
        function show(): void    { root.show() }
        function hide(): void    { root.hide() }
        function refresh(): void { root.refresh() }
        function peek(): void    { root.peek() }
        function reload(): void  { root.reload() }
    }

    Process {
        id: listProc
        command: ["python3", "-S", root.dockScript, "list"]
        stdout: StdioCollector { onStreamFinished: root.parseList(text) }
    }

    Process {
        id: settingsProc
        command: [root.settingsScript, "--list"]
        stdout: StdioCollector { onStreamFinished: root.parseSettings(text) }
    }

    Timer { id: peekTimer; interval: 2600; onTriggered: root.peeking = false }
    Timer { id: retractTimer; interval: 450; onTriggered: root.hovered = false }

    // Hyprland says when a window opens, closes or moves: the list is read then, a moment
    // after the last of a burst, and only when there is something on the strip to keep right.
    // Nothing is polled while idle. If no event ever arrives (the event socket is out of
    // reach), the list falls back to a look every few seconds while the strip is open.
    property bool eventsSeen: false
    Connections {
        target: Hyprland
        function onRawEvent(event) {
            root.eventsSeen = true
            // The minimize button of a window: put it on the strip, or bring it back.
            const request = DockEvents.minimizeRequest(event.name, event.data)
            if (request)
                Quickshell.execDetached(["python3", "-S", root.dockScript, request.minimize ? "minimize" : "restore", request.address])
            if (root.active && DockEvents.changesTiles(event.name)) changed.restart()
        }
    }
    Timer { id: changed; interval: 250; onTriggered: root.refresh() }
    Timer {
        interval: 4000; repeat: true
        running: root.active && root.expanded && !root.eventsSeen
        onTriggered: root.refresh()
    }
    onExpandedChanged: if (expanded) refresh()

    Component.onCompleted: { reload(); refresh() }

    Variants {
        model: Quickshell.screens

        PanelWindow {
            id: panel
            required property var modelData
            screen: modelData

            anchors {
                left:   root.edge !== "right"
                right:  root.edge !== "left"
                top:    root.edge !== "bottom"
                bottom: root.edge !== "top"
            }
            // Room beside the strip for the window preview; only the strip takes the pointer.
            implicitHeight: 110 + 170
            implicitWidth: 260 + 240
            color: "transparent"
            exclusionMode: ExclusionMode.Normal
            visible: root.active
            WlrLayershell.namespace: "wille-dock"
            WlrLayershell.layer: WlrLayer.Top
            WlrLayershell.keyboardFocus: WlrKeyboardFocus.None

            // Only the handle and the open strip take the pointer; the rest of the edge is
            // transparent and clicks go through to the windows below.
            mask: Region { item: dockBar.hitZone }

            DockBar {
                id: dockBar
                anchors.fill: parent
                edge: root.edge
                windows: root.windows
                expanded: root.expanded
                reducedMotion: root.reducedMotion
                thumbnails: true
                onHotChanged: root.noteHot(panel.modelData.name, hot)
                onRestoreRequested: function(address) { root.restore(address) }
                onActivateRequested: function(key) { root.activate(key) }
                onMoveRequested: function(key, step) { root.move(key, step) }
                onPinRequested: function(address) { root.keep(address) }
                onUnpinRequested: function(key) { root.unkeep(key) }
                onCloseRequested: function(address) { root.closeWindow(address) }
                onRestoreAllRequested: root.restoreAll()
            }
        }
    }
}
