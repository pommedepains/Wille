import QtQuick
import Quickshell
import Quickshell.Io

// Network diagnostic and speed test (scripts/netdiag.py).
Scope {
    id: service

    required property string scriptPath

    property var result: null
    property string speed: ""
    property string verdict: ""
    readonly property bool busy: proc.running
    property string mode: "run"

    function ms(part) {
        if (!part || part.ms === null || part.ms === undefined) return "NO ANSWER"
        return Math.round(part.ms) + " MS" + (part.lost > 0 ? " · " + part.lost + "/3 LOST" : "")
    }
    function act(actionKey) {
        if (busy) return
        if (actionKey !== "run" && actionKey !== "speed") return
        mode = actionKey
        if (actionKey === "speed") speed = "Measuring…"
        proc.command = ["python3", "-S", scriptPath, actionKey]
        proc.running = true
    }
    Process {
        id: proc
        running: false
        stdout: StdioCollector {
            onStreamFinished: {
                var answer = null
                try { answer = JSON.parse(this.text) } catch (error) { }
                if (service.mode === "speed") {
                    service.speed = answer && answer.ok ? answer.mbit + " MBIT/S" : "FAILED"
                } else if (answer && answer.verdict !== undefined) {
                    service.result = answer
                    service.verdict = answer.verdict
                }
            }
        }
    }
}
