import QtQuick
import Quickshell
import Quickshell.Io

// Screens (scripts/monitors_ctl.py). A change is applied at once and undone by the helper itself
// after 15 s unless it is kept.
Scope {
    id: service

    required property string scriptPath

    property var status: ({ monitors: [], pending: false })
    property bool loaded: false
    property int left: 0
    readonly property bool busy: proc.running

    function request(args) {
        if (busy) return
        proc.isList = args[0] === "list"
        proc.command = ["python3", "-S", scriptPath].concat(args)
        proc.running = true
    }
    function act(actionKey) {
        if (busy) return
        if (actionKey === "refresh") { request(["list"]); return }
        if (actionKey === "keep") { left = 0; request(["keep"]); return }
        if (actionKey === "revert") { left = 0; request(["revert"]); return }
        var parts = actionKey.split(":")
        if (parts.length < 2) return
        var field = parts[0]
        var name = parts.slice(1).join(":")
        if (field !== "mode" && field !== "scale" && field !== "position") return
        left = 15
        request(["cycle", name, field])
    }
    Process {
        id: proc
        property bool isList: true
        running: false
        stdout: StdioCollector {
            onStreamFinished: {
                if (proc.isList) {
                    var result
                    try { result = JSON.parse(this.text) } catch (error) { result = null }
                    if (result && Array.isArray(result.monitors)) {
                        service.status = result
                        if (!result.pending) service.left = 0
                    }
                    service.loaded = true
                } else {
                    again.restart()
                }
            }
        }
    }
    Timer { id: again; interval: 1500; onTriggered: service.request(["list"]) }
    // The wait: the helper puts the screens back by itself when it ends.
    Timer {
        interval: 1000; repeat: true; running: service.left > 0
        onTriggered: {
            service.left -= 1
            if (service.left <= 0) again.restart()
        }
    }
}
