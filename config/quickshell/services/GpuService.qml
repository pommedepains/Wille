import QtQuick
import Quickshell
import Quickshell.Io

// Desktop GPU preference (applied by UWSM at the next login), through scripts/gpu_ctl.py.
Scope {
    id: service

    property var status: ({ gpus: [], saved: "auto", session: "auto", active: null, supported: false })
    property string selection: "auto"
    property string message: ""
    property bool failed: false
    readonly property bool busy: proc.running
    readonly property string activeId: !failed && status.active
        && status.gpus.some(function(gpu) { return gpu.id === status.active }) ? status.active : ""
    readonly property bool canSave: !busy && !failed
        && selection !== status.saved
        && ((status.supported && status.gpus.length > 1)
            || (selection === "auto" && status.saved !== "auto"))

    function label(id) {
        if (id === "auto") return "Automatic"
        for (var i = 0; i < status.gpus.length; ++i)
            if (status.gpus[i].id === id) return status.gpus[i].name
        return "Unavailable GPU " + id
    }

    function activeLabel() {
        return activeId ? label(activeId) : "UNKNOWN"
    }

    function badge(id) {
        if (failed) return ""
        var badges = []
        if (id === activeId) badges.push("ACTIVE")
        if (status.pending && id === status.saved) badges.push("NEXT LOGIN")
        return badges.join(" / ")
    }

    function selectionDetails() {
        if (selection === "auto") return "Let Hyprland choose its primary renderer."
        var gpu = status.gpus.find(function(item) { return item.id === selection })
        if (!gpu) return "This GPU is unavailable; login will fall back to automatic selection."
        return gpu.name + "\n" + gpu.id + " / " + gpu.driver
            + (gpu.outputs.length ? "\nDisplays: " + gpu.outputs.join(", ") : "")
    }

    function request(request) {
        if (busy || (request === "save" && !canSave)) return
        message = ""
        failed = false
        proc.command = ["python3", Qt.resolvedUrl("../scripts/gpu_ctl.py").toString().replace("file://", ""), request]
            .concat(request === "save" ? [selection] : [])
        proc.running = true
        timeout.restart()
    }

    Process {
        id: proc
        running: false
        stdout: StdioCollector {
            onStreamFinished: {
                timeout.stop()
                try {
                    var result = JSON.parse(this.text)
                    if (!result.ok) throw new Error(result.error || "GPU settings could not be read.")
                    if (!Array.isArray(result.gpus) || typeof result.saved !== "string")
                        throw new Error("Invalid GPU information returned.")
                    service.status = result
                    service.selection = result.saved
                    service.message = result.message || ""
                } catch (error) {
                    service.failed = true
                    service.message = String(error.message || error)
                }
            }
        }
        onExited: exitCode => {
            timeout.stop()
            if (exitCode !== 0 && !service.failed) {
                service.failed = true
                service.message = "GPU helper failed. No change was confirmed; refresh to check the saved choice."
            }
        }
    }
    Timer {
        id: timeout
        interval: 12000
        onTriggered: {
            proc.running = false
            service.failed = true
            service.message = "GPU helper timed out. Refresh to check the saved choice."
        }
    }
}
