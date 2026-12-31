import QtQuick
import Quickshell
import Quickshell.Io

// Power profile (power-profiles-daemon) and the sensors, through scripts/power_ctl.py.
// The Control Center keeps the old names (powerStatus, powerRequest, ...) and forwards to this.
Scope {
    id: service

    property var status: ({ available: false, active: "", profiles: [], degraded: "" })
    property bool failed: false
    readonly property bool busy: proc.running

    function label(name) {
        return ({ "power-saver": "Power saver", "balanced": "Balanced", "performance": "Performance" })[name] || name
    }
    function badge(name) {
        var badges = []
        if (name === status.active) badges.push("ACTIVE")
        if (name === "performance" && status.degraded) badges.push("LIMITED")
        return badges.join(" · ")
    }
    function request(args) {
        if (busy) return
        proc.command = ["python3", "-S", Qt.resolvedUrl("../scripts/power_ctl.py").toString().replace("file://", "")].concat(args)
        proc.running = true
    }
    Process {
        id: proc
        running: false
        stdout: StdioCollector {
            onStreamFinished: {
                try {
                    var result = JSON.parse(this.text)
                    if (!result.ok) throw new Error(result.error || "Power profile unavailable.")
                    service.status = result
                    service.failed = false
                } catch (error) {
                    service.failed = true
                }
            }
        }
        onExited: exitCode => { if (exitCode !== 0) service.failed = true }
    }
}
