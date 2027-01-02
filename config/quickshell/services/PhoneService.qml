import QtQuick
import Quickshell
import Quickshell.Io

// Phone link (KDE Connect, through scripts/phone_ctl.py). The phones come from `status`; the
// actions act on the chosen one. KDE's own windows are never opened. Picking a file for a phone
// needs a file picker of the shell: the service only says so (fileWanted) and later sends the
// file it is given (share).
Scope {
    id: service

    required property string scriptPath
    property bool watching: false

    signal fileWanted()

    property var status: ({ available: true, devices: [] })
    property bool loaded: false
    property string selectedId: ""
    property string note: ""          // what the last action did, shown as the status
    property string fileFor: ""       // the phone that waits for the file being picked
    readonly property bool busy: proc.running
    readonly property var devices: status.devices || []
    readonly property int linkedCount: devices.filter(function(d) { return d.paired && d.reachable }).length

    function current() {
        for (var i = 0; i < devices.length; i++)
            if (devices[i].id === selectedId) return devices[i]
        return devices.length ? devices[0] : null
    }
    function currentId() { var d = current(); return d ? d.id : "" }
    function state(d) {
        if (d.paired && d.reachable) return "LINKED" + (d.battery >= 0 ? " \u00b7 " + d.battery + "%" + (d.charging ? " +" : "") : "")
        if (d.paired) return "AWAY"
        return d.reachable ? "NEW" : "\u2014"
    }
    function request(args, doneText) {
        if (busy) return
        proc.doneText = doneText || ""
        proc.isStatus = args[0] === "status"
        proc.command = ["python3", "-S", scriptPath].concat(args)
        proc.running = true
    }
    // The action chosen in the list.
    function act(actionKey) {
        var cur = current()
        if (actionKey.indexOf("phone:") === 0) { selectedId = actionKey.substring(6); note = ""; return }
        if (actionKey === "refresh") { note = ""; request(["status"]); return }
        if (!cur) return
        var name = cur.name.toUpperCase()
        if (actionKey === "ping")           request(["ping", cur.id], "PING SENT TO " + name)
        else if (actionKey === "ring")      request(["ring", cur.id], name + " IS RINGING")
        else if (actionKey === "clipboard") request(["clipboard", cur.id], "CLIPBOARD SENT TO " + name)
        else if (actionKey === "pair")      request(["pair", cur.id], "PAIRING ASKED \u00b7 ACCEPT ON " + name)
        else if (actionKey === "unpair")    request(["unpair", cur.id], name + " UNPAIRED")
        else if (actionKey === "file") {
            fileFor = cur.id
            fileWanted()
        }
    }
    // The file picked for the phone that waits for it.
    function share(path) {
        var target = devices.filter(function(d) { return d.id === fileFor })[0]
        shareProc.file = path
        shareProc.phoneName = target ? target.name : "the phone"
        shareProc.command = ["python3", "-S", scriptPath, "share", fileFor, path]
        shareProc.running = true
        fileFor = ""
    }

    Process {
        id: proc
        property bool isStatus: true
        property string doneText: ""
        running: false
        stdout: StdioCollector {
            onStreamFinished: {
                var result
                try { result = JSON.parse(this.text) } catch (error) { result = { ok: false, error: "no answer from the helper" } }
                if (proc.isStatus) {
                    service.loaded = true
                    service.status = { available: result.available !== false, devices: result.devices || [] }
                } else if (result.ok) {
                    service.note = proc.doneText
                    again.restart()
                } else {
                    service.note = String(result.error || "FAILED").toUpperCase()
                }
            }
        }
    }
    Timer { id: again; interval: 400; onTriggered: service.request(["status"]) }
    // The battery and the link change while the sub-menu is shown.
    Timer {
        interval: 6000; repeat: true
        running: service.watching
        onTriggered: service.request(["status"])
    }
    // A file picked for the phone is sent by the helper; a notification says how it went.
    Process {
        id: shareProc
        property string file: ""
        property string phoneName: ""
        running: false
        stdout: StdioCollector {
            onStreamFinished: {
                var ok = false
                try { ok = JSON.parse(this.text).ok === true } catch (error) { ok = false }
                var shortName = shareProc.file.split("/").pop()
                Quickshell.execDetached(["notify-send", "-a", "Wille", "Phone link",
                    ok ? shortName + " sent to " + shareProc.phoneName : "Could not send " + shortName + " to " + shareProc.phoneName])
                service.note = ok ? shortName.toUpperCase() + " SENT" : "SEND FAILED"
            }
        }
    }
}
