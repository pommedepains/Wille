import QtQuick
import Quickshell
import Quickshell.Io

// Volume of each application (scripts/audio_ctl.py). While `watching` is true (the volume
// sub-menu is in view) the list follows what plays.
Scope {
    id: service

    required property string scriptPath
    property bool watching: false

    property var apps: []
    readonly property bool busy: proc.running
    property bool listing: true

    function refresh() { request(["apps"]) }
    function request(args) {
        if (busy) return
        listing = args[0] === "apps"
        proc.command = ["python3", "-S", scriptPath].concat(args)
        proc.running = true
    }
    function step(index) {
        if (/^[0-9]+$/.test(index)) request(["step", index])
    }
    Process {
        id: proc
        running: false
        stdout: StdioCollector {
            onStreamFinished: {
                if (service.listing) {
                    try {
                        var result = JSON.parse(this.text)
                        if (Array.isArray(result.apps)) service.apps = result.apps
                    } catch (error) { }
                } else {
                    again.restart()
                }
            }
        }
    }
    Timer { id: again; interval: 200; onTriggered: service.refresh() }
    Timer {
        interval: 3000; repeat: true; triggeredOnStart: true
        running: service.watching
        onTriggered: service.refresh()
    }
}
