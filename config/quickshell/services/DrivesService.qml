import QtQuick
import Quickshell
import Quickshell.Io

// Removable drives (scripts/drives_ctl.py). While `watching` is true the list is refreshed.
Scope {
    id: service

    required property string scriptPath
    property bool watching: false

    property var list: []
    property bool loaded: false
    property bool listing: true
    property string note: ""
    readonly property bool busy: proc.running

    function request(args, doneText) {
        if (busy) return
        listing = args[0] === "list"
        proc.doneText = doneText || ""
        proc.command = ["python3", "-S", scriptPath].concat(args)
        proc.running = true
    }
    function act(actionKey) {
        if (actionKey === "refresh") { note = ""; request(["list"]); return }
        if (actionKey.indexOf("drive:") !== 0) return
        var name = actionKey.substring(6)
        if (!/^[A-Za-z0-9_.-]+$/.test(name)) return
        var found = list.filter(function(d) { return d.name === name })[0]
        if (!found) return
        note = ""
        request([found.mounted ? "eject" : "mount", name], found.mounted ? "EJECTED \u00b7 SAFE TO UNPLUG" : "MOUNTED")
    }
    Process {
        id: proc
        property string doneText: ""
        running: false
        stdout: StdioCollector {
            onStreamFinished: {
                if (!service.listing) return
                try {
                    var result = JSON.parse(this.text)
                    if (Array.isArray(result.drives)) { service.list = result.drives; service.loaded = true }
                } catch (error) { }
            }
        }
        onExited: exitCode => {
            if (service.listing) return
            service.note = exitCode === 0 ? doneText : "FAILED \u00b7 STILL IN USE?"
            again.restart()
        }
    }
    Timer { id: again; interval: 300; onTriggered: service.request(["list"]) }
    Timer {
        interval: 4000; repeat: true
        running: service.watching
        onTriggered: service.request(["list"])
    }
}
