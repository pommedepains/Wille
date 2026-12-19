import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import "../services"
import "../services/Parse.js" as Parse
import "../services/NotifGroups.js" as NotifGroups
import "../components"
import "../components/controlcenter"
import "../theme"

// ═════════════════════════════════════════════════════════════════════
//   Wille Control Center — Quickshell module
//   Live services with the approved B2 control-center presentation
//   IPC : qs ipc call ctrl toggle | show | hide (see shell.qml)
// ═════════════════════════════════════════════════════════════════════

Scope {
    id: root

    // ── Paths ──
    property string home:          Quickshell.env("HOME")
    readonly property string logbookScript: (Quickshell.env("XDG_CONFIG_HOME") || (Quickshell.env("HOME") + "/.config")) + "/quickshell/wille-log.sh"
    readonly property string bluetoothScript: Qt.resolvedUrl("../bluetooth.py").toString().replace("file://", "")
    function logBluetooth(level, message) {
        Quickshell.execDetached([root.logbookScript, level, "BLUETOOTH", message])
    }
    property string xdgConfigHome: Quickshell.env("XDG_CONFIG_HOME") || (home + "/.config")
    readonly property string runtimeBase: Quickshell.env("XDG_RUNTIME_DIR") || (home + "/.cache/wille/runtime")
    readonly property string runtimeDir: runtimeBase + (Quickshell.env("XDG_RUNTIME_DIR") ? "/wille" : "")
    Process {
        id: runtimeInitProc
        command: ["install", "-d", "-m", "700", root.runtimeDir]
        running: true
    }

    // ── State ──
    property bool   open:    false
    property bool   closing: false   // intermediate state: slots return to center, then fade
    property int    level:   1
    property string slot:    "center"
    property string sub:     ""
    property string action:  ""
    property bool keyboardNavigation: false
    property bool reducedMotion: Quickshell.env("WILLE_REDUCED_MOTION") === "1"
    // The same curtain the SUPER menu, the clipboard and the notes use: 1 covers the
    // panel, 0 leaves it uncovered. It wipes away on open and back across on close.
    property real curtainFrac: 1
    property var lastSubs: ({})

    // ── Data ──
    readonly property var subs: ({
        top:    [ {key:"wifi",      label:"Wi-Fi"},
                  {key:"bluetooth", label:"Bluetooth"},
                  {key:"diagnose",  label:"Diagnose"} ],
        bottom: [ {key:"output",    label:"Output"},
                  {key:"volume",    label:"Volume"},
                  {key:"brightness",label:"Brightness"},
                  {key:"power",     label:"Power"},
                  {key:"gpu",       label:"GPU"},
                  {key:"screens",   label:"Screens"},
                  {key:"updates",   label:"Updates"} ],
        left:   [ {key:"phone",     label:"Phone"},
                  {key:"drives",    label:"Drives"} ],
        right:  [ {key:"history",   label:"History"},
                  {key:"dnd",       label:"Do Not Disturb"} ]
    })

    readonly property var details: ({
        "top.wifi":         {h3:"Wi-Fi",               status:"—",    on:false,
                              actions:[{key:"toggle",label:"Toggle Wi-Fi"}]},
        "top.bluetooth":    {h3:"Bluetooth",           status:"—",    on:false,
                              actions:[{key:"toggle",label:"Toggle Bluetooth"}]},
        "bottom.output":    {h3:"Audio Output",        status:"—",    on:false,
                              actions:[{key:"placeholder",label:"Sub-menu coming"}]},
        "bottom.volume":    {h3:"Volume",              status:"—",    on:false,
                              actions:[{key:"placeholder",label:"Sub-menu coming"}]},
        "bottom.brightness":{h3:"Brightness",          status:"—",    on:false,
                              actions:[]},
        "right.history":    {h3:"Notification History",status:"—",    on:false,
                              actions:[{key:"placeholder",label:"Sub-menu coming"}]},
        "right.dnd":        {h3:"Do Not Disturb",      status:"—",    on:false,
                              actions:[{key:"placeholder",label:"Sub-menu coming"}]}
    })

    function detailKey() { return slot + "." + sub }
    function subList(s)  { return root.subs[s] || [] }

    function summaryForSlot(key) {
        if (key === "top") return [
            wifiEnabled ? (wifiCurrentSSID || "Wi-Fi enabled") : "Wi-Fi disabled",
            "WI-FI " + (wifiEnabled ? "ON" : "OFF"), "BT " + (btEnabled ? "ON" : "OFF")]
        if (key === "bottom") {
            var sink = audioSinks.find(function(item) { return item.isDefault })
            return [sink ? sink.description : audioDefaultSink || "No output",
                "VOL " + (audioMuted ? "MUTE" : Math.round(audioVolume * 100) + "%"),
                "BRT " + (brightnessAvailable ? Math.round(brightnessLevel * 100) + "%" : "—")]
        }
        if (key === "right") return [notifications.length + " notifications", "HISTORY", "DND " + (dndEnabled ? "ON" : "OFF")]
        if (key === "left") {
            var current = phoneCurrent()
            return [current ? current.name : "No phone", phoneLinkedCount > 0 ? "LINKED" : "NO LINK",
                phoneLinkedCount > 0 ? "PHONE LINKED" : "NO PHONE"]
        }
        return ["", "", ""]
    }

    // ── Build the action list dynamically for the focused sub-menu ──
    function actList() {
        var key = detailKey()
        // Wi-Fi: toggle plus one button per scanned network.
        if (key === "top.wifi") {
            var acts = [{key:"toggle", label: wifiEnabled ? "Disable Wi-Fi" : "Enable Wi-Fi", primary:true}]
            if (wifiEnabled) {
                for (var i = 0; i < wifiNetworks.length; i++) {
                    var n = wifiNetworks[i]
                    acts.push({
                        key: "connect:" + n.ssid,
                        label: n.ssid, kind:"row", selected:!!n.active,
                        signalBars:n.signal >= 75 ? 3 : n.signal >= 50 ? 2 : n.signal >= 25 ? 1 : 0,
                        secured:!!n.security && n.security !== "--"
                    })
                }
            }
            return acts
        }
        // Bluetooth
        if (key === "top.bluetooth") {
            var acts2 = [{key:"toggle", label: btEnabled ? "Disable Bluetooth" : "Enable Bluetooth", primary:true}]
            if (btEnabled) {
                acts2.push({key: "scan", label: btScanning ? "Stop scanning" : "Scan for devices"})
                for (var j = 0; j < btDevices.length; j++) {
                    var d = btDevices[j]
                    var aKey
                    if (d.connected)      aKey = "disconnect:" + d.mac
                    else if (d.paired)    aKey = "connect:"    + d.mac
                    else                  aKey = "pair:"       + d.mac
                    acts2.push({key: aKey, identity:"device:" + d.mac, label:d.name, kind:"row", selected:!!d.connected,
                        metadata:d.connected ? "LINKED" + (d.battery >= 0 ? " \u00b7 " + d.battery + "%" : "") : d.paired ? "PAIRED" : "NEW"})
                    if (d.paired) {
                        acts2.push({key: "remove:" + (d.macs || [d.mac]).join(","), label: "Remove " + d.name})
                    }
                }
            }
            return acts2
        }
        // Audio output: list of sinks.
        if (key === "bottom.output") {
            var acts3 = []
            for (var k = 0; k < audioSinks.length; k++) {
                var s = audioSinks[k]
                acts3.push({key: "set-sink:" + s.name, label: s.description, kind:"row", selected:!!s.isDefault})
            }
            if (acts3.length === 0) acts3.push({key:"none", label:"No outputs found"})
            return acts3
        }
        // Audio volume: no list, only the separately rendered slider.
        if (key === "bottom.volume") {
            var volumeActs = [{key:"mute-toggle", label: audioMuted ? "Unmute audio" : "Mute audio", primary:true}]
            // One row per application that plays sound: Enter lowers it a step (100, 75, 50, 25, 0, 100).
            for (var va = 0; va < audioApps.length; ++va) {
                var app = audioApps[va]
                volumeActs.push({key:"app:" + app.index, identity:"app:" + app.index, kind:"row", label:app.name,
                    metadata: app.muted || app.volume === 0 ? "MUTED" : app.volume + "%", disabled:audioAppBusy})
            }
            return volumeActs
        }
        // Network diagnostic: two buttons, then what was measured.
        if (key === "top.diagnose") {
            var diagActs = [{key:"run", label: netBusy ? "Measuring…" : "Run the diagnostic", primary:true, disabled:netBusy},
                            {key:"speed", label:"Download speed (10 MB)", disabled:netBusy}]
            if (netResult) {
                diagActs.push({key:"info:wifi", kind:"row", label:"Wi-Fi", metadata: netResult.wifi === null ? "NOT WI-FI" : netResult.wifi + "%"})
                diagActs.push({key:"info:router", kind:"row", label:"Router", metadata: netResult.gateway === null ? "NONE" : netMs(netResult.router)})
                diagActs.push({key:"info:internet", kind:"row", label:"Internet", metadata:netMs(netResult.internet)})
                diagActs.push({key:"info:dns", kind:"row", label:"Names", metadata: netResult.dns === null ? "FAIL" : netResult.dns + " MS"})
            }
            if (netSpeed !== "") diagActs.push({key:"info:speed", kind:"row", label:"Download", metadata:netSpeed})
            return diagActs
        }
        // Power profile: one row per profile of power-profiles-daemon; a choice applies at once.
        if (key === "bottom.power") {
            var powerActions = []
            for (var q = 0; q < powerStatus.profiles.length; ++q) {
                var profile = powerStatus.profiles[q]
                powerActions.push({key:"set:" + profile, label:powerLabel(profile), kind:"row",
                    selected:powerStatus.active === profile, disabled:powerBusy,
                    metadata:powerBadge(profile)})
            }
            if (powerActions.length === 0)
                powerActions.push({key:"none", label:powerFailed ? "Power profiles failed" : "Power profiles not available"})
            powerActions.push({key:"refresh", label:"Refresh", disabled:powerBusy})
            return powerActions
        }
        // Drives: one row per partition of a removable disk; Enter ejects it, or mounts it when it is not.
        if (key === "left.drives") {
            var driveActs = []
            for (var dv = 0; dv < drivesList.length; ++dv) {
                var drv = drivesList[dv]
                driveActs.push({key:"drive:" + drv.name, identity:"drive:" + drv.name, kind:"row",
                    label:drv.label + " / " + drv.size, selected:drv.mounted,
                    metadata: drv.mounted ? "EJECT" : "MOUNT", disabled:drivesBusy})
            }
            if (driveActs.length === 0)
                driveActs.push({key:"none", label:drivesLoaded ? "No removable drive" : "Looking for drives…"})
            driveActs.push({key:"refresh", label:"Refresh", disabled:drivesBusy})
            return driveActs
        }
        // Updates: what waits (system packages, Wille), then the two buttons.
        if (key === "bottom.updates") {
            var updateActs = []
            if (updatesInfo) {
                updateActs.push({key:"info:packages", kind:"row", label:"System packages", metadata: updatesPackagesText()})
                for (var un = 0; un < (updatesInfo.names || []).length; ++un)
                    updateActs.push({key:"info:name:" + un, kind:"row", label:"  " + updatesInfo.names[un], metadata:""})
                updateActs.push({key:"info:wille", kind:"row", label:"Wille", metadata: updatesWilleText()})
            }
            updateActs.push({key:"upgrade", label:"Upgrade in a terminal", primary:true})
            updateActs.push({key:"check", label: updatesBusy ? "Checking…" : "Check now", disabled:updatesBusy})
            return updateActs
        }
        // Screens: three rows per monitor (resolution, scale, place); a change waits to be kept.
        if (key === "bottom.screens") {
            var screenActs = []
            var shownScreens = screensStatus.monitors || []
            for (var m = 0; m < shownScreens.length; ++m) {
                var mon = shownScreens[m]
                screenActs.push({key:"mode:" + mon.name, identity:"mode:" + mon.name, kind:"row",
                    label:mon.name + " / Resolution", metadata:mon.modeLabel, disabled:screensBusy || mon.modes < 2})
                screenActs.push({key:"scale:" + mon.name, identity:"scale:" + mon.name, kind:"row",
                    label:mon.name + " / Scale", metadata:mon.scale + "X", disabled:screensBusy})
                screenActs.push({key:"position:" + mon.name, identity:"position:" + mon.name, kind:"row",
                    label:mon.name + " / Place", metadata:mon.positionLabel, disabled:screensBusy || shownScreens.length < 2})
            }
            if (shownScreens.length === 0)
                screenActs.push({key:"none", label:screensLoaded ? "No screen found" : "Looking for screens…"})
            if (screensLeft > 0) {
                screenActs.push({key:"keep", label:"Keep these settings · " + screensLeft + " S", primary:true})
                screenActs.push({key:"revert", label:"Revert now"})
            }
            screenActs.push({key:"refresh", label:"Refresh", disabled:screensBusy})
            return screenActs
        }
        // GPU choices are staged until explicitly saved for the next login.
        if (key === "bottom.gpu") {
            var gpuActions = [{key:"select:auto", label:"Automatic", kind:"row",
                selected:gpuSelection === "auto", disabled:gpuBusy,
                metadata:gpuBadge("auto")}]
            for (var g = 0; g < gpuStatus.gpus.length; ++g) {
                var gpu = gpuStatus.gpus[g]
                gpuActions.push({key:"select:" + gpu.id, label:gpu.name + " / " + gpu.id,
                    kind:"row", selected:gpuSelection === gpu.id, disabled:gpuBusy,
                    metadata:gpuBadge(gpu.id)})
            }
            gpuActions.push({key:"save", label:"Save for next login", primary:true, disabled:!gpuCanSave})
            gpuActions.push({key:"refresh", label:"Refresh GPUs", disabled:gpuBusy})
            return gpuActions
        }
        // Phone link (KDE Connect, through scripts/phone_ctl.py): the phones, then what the chosen one can do.
        if (key === "left.phone") {
            var phoneActs = []
            for (var ph = 0; ph < phoneDevices.length; ph++) {
                var pd = phoneDevices[ph]
                phoneActs.push({key:"phone:" + pd.id, identity:"phone:" + pd.id, label:pd.name, kind:"row",
                    selected:pd.id === phoneCurrentId(), metadata:phoneState(pd)})
            }
            if (phoneDevices.length === 0)
                phoneActs.push({key:"none", label: !phoneStatus.available ? "KDE Connect is not installed"
                    : phoneLoaded ? "No phone found" : "Looking for phones…"})
            var cur = phoneCurrent()
            if (cur && cur.paired && cur.reachable) {
                phoneActs.push({key:"ping", label:"Ping the phone", primary:true, disabled:phoneBusy})
                phoneActs.push({key:"ring", label:"Make it ring", disabled:phoneBusy})
                phoneActs.push({key:"file", label:"Send a file", disabled:phoneBusy})
                phoneActs.push({key:"clipboard", label:"Send the clipboard", disabled:phoneBusy})
            }
            if (cur && cur.paired) phoneActs.push({key:"unpair", label:"Unpair " + cur.name, disabled:phoneBusy})
            else if (cur && cur.reachable) phoneActs.push({key:"pair", label:"Pair " + cur.name, primary:true, disabled:phoneBusy})
            phoneActs.push({key:"refresh", label:"Refresh", disabled:phoneBusy})
            return phoneActs
        }
        // Notifications History
        if (key === "right.history") {
            // One block per application: a header with the count (click clears the block),
            // its messages, and a "more" row when the block is long.
            var acts6 = []
            var blocks = NotifGroups.rows(notifications, openGroups)
            for (var b = 0; b < blocks.length; b++) {
                var row = blocks[b]
                if (row.kind === "group") {
                    acts6.push({key:"group:" + row.id, identity:"group:" + row.id, kind:"row",
                                label: row.app + " · " + row.count, metadata:"CLEAR"})
                    continue
                }
                if (row.kind === "more") {
                    acts6.push({key:"more:" + row.id, identity:"more:" + row.id, kind:"row",
                                label: row.open ? "Show less" : row.hidden + " more", metadata: row.open ? "FOLD" : "OPEN"})
                    continue
                }
                var p = row.notifIdx
                var n2 = notifications[p]
                acts6.push({
                    key: "notif:" + p,
                    identity:"notification:" + (n2.id === undefined ? p : n2.id),
                    label: n2.summary || "(empty)",
                    body: n2.body || "",
                    app: n2.app || "",
                    appIcon: n2.appIcon || "",
                    category: n2.category || "",
                    urgency: n2.urgency || "normal",
                    timeout: n2.timeout >= 0 ? n2.timeout : -1,
                    desktopEntry: n2.desktopEntry || "",
                    actions: n2.actions || [],
                    notifIdx: p
                })
            }
            return acts6
        }
        // Notifications DND
        if (key === "right.dnd") {
            return [{key:"toggle-dnd", label: dndEnabled ? "Disable do not disturb" : "Enable do not disturb", primary:true},
                    {key:"toggle-night-quiet", label: "Quiet at night: " + (dndNight ? "ON" : "OFF")}]
        }
        // Other slots: static actions from the details dictionary.
        var dd = root.details[key]
        return dd ? dd.actions : []
    }

    function detailH3() {
        var key = detailKey()
        if (key === "top.wifi")          return "Wi-Fi"
        if (key === "top.bluetooth")     return "Bluetooth"
        if (key === "bottom.output")     return "Audio Output"
        if (key === "bottom.volume")     return "Volume"
        if (key === "top.diagnose")      return "Network Diagnostic"
        if (key === "bottom.brightness") return "Brightness"
        if (key === "bottom.power")      return "Power Profile"
        if (key === "bottom.gpu")        return "GPU / Primary Renderer"
        if (key === "bottom.screens")    return "Screens"
        if (key === "left.phone")        return "Phone Link"
        if (key === "left.drives")       return "Drives"
        if (key === "bottom.updates")    return "Updates"
        if (key === "right.history")     return "Notifications"
        if (key === "right.dnd")         return "Do Not Disturb"
        var d = root.details[key]
        return d ? d.h3 : ""
    }
    function detailStatus() {
        var key = detailKey()
        if (key === "top.wifi") {
            if (!wifiEnabled) return "Disabled"
            if (wifiCurrentSSID) return "Connected · " + wifiCurrentSSID
            return "Enabled · Scanning"
        }
        if (key === "top.bluetooth") {
            if (!btEnabled) return "Disabled"
            var connected = btDevices.filter(function(d){return d.connected})
            if (connected.length) return "Connected · " + connected[0].name
            return "Enabled · " + btDevices.length + " device" + (btDevices.length !== 1 ? "s" : "")
        }
        if (key === "bottom.output") {
            // Find the default sink description.
            for (var i = 0; i < audioSinks.length; i++) {
                if (audioSinks[i].isDefault) return audioSinks[i].description
            }
            return audioDefaultSink || "—"
        }
        if (key === "top.diagnose") {
            if (netBusy) return "Measuring…"
            return netVerdict !== "" ? netVerdict : "Not run yet"
        }
        if (key === "bottom.volume") {
            if (audioMuted) return "Muted"
            return Math.round(audioVolume * 100) + "%"
        }
        if (key === "bottom.brightness") {
            if (!brightnessAvailable) return "Unavailable"
            return Math.round(brightnessLevel * 100) + "%"
        }
        if (key === "bottom.power") {
            if (powerBusy) return "Changing the power profile…"
            if (!powerStatus.available) return powerFailed ? "Failed" : "Not available"
            return powerLabel(powerStatus.active) + (powerStatus.degraded ? "\nPerformance limited · " + powerStatus.degraded : "")
        }
        if (key === "bottom.screens") {
            var found = screensStatus.monitors || []
            if (screensLeft > 0) return "Changed · keep or it is undone in " + screensLeft + " S"
            if (found.length === 0) return screensLoaded ? "No screen" : "Looking…"
            return found.map(function(mon) { return mon.name + " " + mon.modeLabel }).join("\n")
        }
        if (key === "bottom.gpu") {
            if (gpuBusy) return "Reading / saving GPU settings…"
            var gpuSummary = "Active · " + gpuActiveLabel()
            if (gpuFailed) return gpuSummary
            if (gpuSelection !== gpuStatus.saved) gpuSummary += "\nSelection not saved"
            else if (gpuStatus.pending) gpuSummary += "\nNext login · " + gpuLabel(gpuStatus.saved)
            return gpuSummary
        }
        if (key === "left.drives") {
            if (drivesNote !== "") return drivesNote
            if (drivesList.length === 0) return drivesLoaded ? "No removable drive" : "Looking…"
            var mountedDrives = drivesList.filter(function(d) { return d.mounted }).length
            return drivesList.length + " drive" + (drivesList.length !== 1 ? "s" : "") + " \u00b7 " + mountedDrives + " mounted"
        }
        if (key === "bottom.updates") {
            if (!updatesInfo) return updatesBusy ? "Checking…" : "Not checked"
            return updatesPackagesText() + "\nWille " + updatesWilleText()
        }
        if (key === "left.phone") {
            if (phoneNote !== "") return phoneNote
            var shown = phoneCurrent()
            if (!shown) return phoneStatus.available ? (phoneLoaded ? "No phone" : "Looking…") : "KDE Connect missing"
            return shown.name + " · " + phoneState(shown)
        }
        if (key === "right.history") {
            return notifications.length + " notification" + (notifications.length !== 1 ? "s" : "")
        }
        if (key === "right.dnd") {
            return dndEnabled ? "Active" : "Off"
        }
        var d2 = root.details[key]
        return d2 ? d2.status : ""
    }
    function detailOn() {
        var key = detailKey()
        if (key === "top.wifi")          return wifiEnabled
        if (key === "top.bluetooth")     return btEnabled
        if (key === "bottom.output")     return true
        if (key === "top.diagnose")      return netVerdict === "ALL GOOD"
        if (key === "bottom.volume")     return !audioMuted
        if (key === "bottom.brightness") return brightnessAvailable
        if (key === "bottom.power")      return powerStatus.available && !powerFailed
        if (key === "bottom.gpu")        return gpuActiveId !== ""
        if (key === "bottom.screens")    return (screensStatus.monitors || []).length > 0
        if (key === "left.phone")        return phoneLinkedCount > 0
        if (key === "left.drives")       return drivesList.length > 0
        if (key === "bottom.updates")    return updatesInfo !== null && updatesInfo.packages === 0 && updatesInfo.wille === "current"
        if (key === "right.history")     return notifications.length > 0
        if (key === "right.dnd")         return dndEnabled
        var d3 = root.details[key]
        return d3 ? d3.on : false
    }
    // ── Power profile (power-profiles-daemon, through scripts/power_ctl.py) ──
    property var powerStatus: ({ available: false, active: "", profiles: [], degraded: "" })
    property bool powerFailed: false
    readonly property bool powerBusy: powerProc.running

    function powerLabel(name) {
        return ({ "power-saver": "Power saver", "balanced": "Balanced", "performance": "Performance" })[name] || name
    }
    function powerBadge(name) {
        var badges = []
        if (name === powerStatus.active) badges.push("ACTIVE")
        if (name === "performance" && powerStatus.degraded) badges.push("LIMITED")
        return badges.join(" · ")
    }
    function powerRequest(args) {
        if (powerBusy) return
        powerProc.command = ["python3", "-S", Qt.resolvedUrl("../scripts/power_ctl.py").toString().replace("file://", "")].concat(args)
        powerProc.running = true
    }
    Process {
        id: powerProc
        running: false
        stdout: StdioCollector {
            onStreamFinished: {
                try {
                    var result = JSON.parse(this.text)
                    if (!result.ok) throw new Error(result.error || "Power profile unavailable.")
                    root.powerStatus = result
                    root.powerFailed = false
                } catch (error) {
                    root.powerFailed = true
                }
            }
        }
        onExited: exitCode => { if (exitCode !== 0) root.powerFailed = true }
    }

    // ── Volume of each application (scripts/audio_ctl.py) ──
    property var audioApps: []
    readonly property bool audioAppBusy: audioAppProc.running
    readonly property string audioScriptPath: xdgConfigHome + "/quickshell/scripts/audio_ctl.py"
    property bool audioAppListing: true
    function audioAppsRefresh() { audioAppRequest(["apps"]) }
    function audioAppRequest(args) {
        if (audioAppBusy) return
        audioAppListing = args[0] === "apps"
        audioAppProc.command = ["python3", "-S", audioScriptPath].concat(args)
        audioAppProc.running = true
    }
    function audioAppStep(index) {
        if (/^[0-9]+$/.test(index)) audioAppRequest(["step", index])
    }
    Process {
        id: audioAppProc
        running: false
        stdout: StdioCollector {
            onStreamFinished: {
                if (root.audioAppListing) {
                    try {
                        var result = JSON.parse(this.text)
                        if (Array.isArray(result.apps)) root.audioApps = result.apps
                    } catch (error) { }
                } else {
                    audioAppAgain.restart()
                }
            }
        }
    }
    Timer { id: audioAppAgain; interval: 200; onTriggered: root.audioAppsRefresh() }
    // While the volume sub-menu is in view, the list of applications follows what plays.
    Timer {
        interval: 3000; repeat: true; triggeredOnStart: true
        running: root.open && root.slot === "bottom" && root.sub === "volume"
        onTriggered: root.audioAppsRefresh()
    }

    // ── Removable drives (scripts/drives_ctl.py) ──
    property var drivesList: []
    property bool drivesLoaded: false
    property bool drivesListing: true
    property string drivesNote: ""
    readonly property bool drivesBusy: drivesProc.running
    readonly property string drivesScriptPath: xdgConfigHome + "/quickshell/scripts/drives_ctl.py"
    function drivesRequest(args, doneText) {
        if (drivesBusy) return
        drivesListing = args[0] === "list"
        drivesProc.doneText = doneText || ""
        drivesProc.command = ["python3", "-S", drivesScriptPath].concat(args)
        drivesProc.running = true
    }
    function drivesAct(actionKey) {
        if (actionKey === "refresh") { drivesNote = ""; drivesRequest(["list"]); return }
        if (actionKey.indexOf("drive:") !== 0) return
        var name = actionKey.substring(6)
        if (!/^[A-Za-z0-9_.-]+$/.test(name)) return
        var found = drivesList.filter(function(d) { return d.name === name })[0]
        if (!found) return
        drivesNote = ""
        drivesRequest([found.mounted ? "eject" : "mount", name], found.mounted ? "EJECTED \u00b7 SAFE TO UNPLUG" : "MOUNTED")
    }
    Process {
        id: drivesProc
        property string doneText: ""
        running: false
        stdout: StdioCollector {
            onStreamFinished: {
                if (!root.drivesListing) return
                try {
                    var result = JSON.parse(this.text)
                    if (Array.isArray(result.drives)) { root.drivesList = result.drives; root.drivesLoaded = true }
                } catch (error) { }
            }
        }
        onExited: exitCode => {
            if (root.drivesListing) return
            root.drivesNote = exitCode === 0 ? doneText : "FAILED \u00b7 STILL IN USE?"
            drivesAgain.restart()
        }
    }
    Timer { id: drivesAgain; interval: 300; onTriggered: root.drivesRequest(["list"]) }
    Timer {
        interval: 4000; repeat: true
        running: root.open && root.slot === "left" && root.sub === "drives"
        onTriggered: root.drivesRequest(["list"])
    }

    // ── Updates (scripts/updates_ctl.py; the answer is kept half an hour) ──
    property var updatesInfo: null
    readonly property bool updatesBusy: updatesProc.running
    readonly property string updatesScriptPath: xdgConfigHome + "/quickshell/scripts/updates_ctl.py"
    function updatesRequest(args) {
        if (updatesBusy) return
        updatesProc.command = ["python3", "-S", updatesScriptPath].concat(args)
        updatesProc.running = true
    }
    function updatesPackagesText() {
        if (!updatesInfo || updatesInfo.packages < 0) return "UNKNOWN"
        return updatesInfo.packages === 0 ? "UP TO DATE" : updatesInfo.packages + " WAITING"
    }
    function updatesWilleText() {
        var state = updatesInfo ? updatesInfo.wille : ""
        return ({current: "CURRENT", newer: "NEWER VERSION", offline: "OFFLINE", unknown: "UNKNOWN"})[state] || "UNKNOWN"
    }
    function updatesAct(actionKey) {
        if (actionKey === "check") { updatesRequest(["check", "--force"]); return }
        if (actionKey === "upgrade") {
            // The terminal chosen in the settings runs it; Enter closes it afterwards.
            upgradeProc.running = true
            close()
        }
    }
    Process {
        id: updatesProc
        running: false
        stdout: StdioCollector {
            onStreamFinished: {
                try { root.updatesInfo = JSON.parse(this.text) } catch (error) { }
            }
        }
    }
    Process {
        id: upgradeProc
        command: ["python3", "-S", root.xdgConfigHome + "/quickshell/scripts/defaults_ctl.py", "run-in-terminal",
                  "bash", "-c", root.xdgConfigHome + "/quickshell/wille.sh upgrade; echo; read -rp 'PRESS ENTER TO CLOSE ' _"]
        running: false
    }

    // ── Network diagnostic (scripts/netdiag.py) ──
    property var netResult: null
    property string netSpeed: ""
    property string netVerdict: ""
    readonly property bool netBusy: netProc.running
    readonly property string netScriptPath: xdgConfigHome + "/quickshell/scripts/netdiag.py"
    property string netMode: "run"
    function netMs(part) {
        if (!part || part.ms === null || part.ms === undefined) return "NO ANSWER"
        return Math.round(part.ms) + " MS" + (part.lost > 0 ? " · " + part.lost + "/3 LOST" : "")
    }
    function netAct(actionKey) {
        if (netBusy) return
        if (actionKey !== "run" && actionKey !== "speed") return
        netMode = actionKey
        if (actionKey === "speed") netSpeed = "Measuring…"
        netProc.command = ["python3", "-S", netScriptPath, actionKey]
        netProc.running = true
    }
    Process {
        id: netProc
        running: false
        stdout: StdioCollector {
            onStreamFinished: {
                var result = null
                try { result = JSON.parse(this.text) } catch (error) { }
                if (root.netMode === "speed") {
                    root.netSpeed = result && result.ok ? result.mbit + " MBIT/S" : "FAILED"
                } else if (result && result.verdict !== undefined) {
                    root.netResult = result
                    root.netVerdict = result.verdict
                }
            }
        }
    }

    // ── Screens (scripts/monitors_ctl.py) ──
    // A change is applied at once and undone by the helper itself after 15 s unless it is kept.
    property var screensStatus: ({ monitors: [], pending: false })
    property bool screensLoaded: false
    property int screensLeft: 0
    readonly property bool screensBusy: screensProc.running
    readonly property string screensScriptPath: xdgConfigHome + "/quickshell/scripts/monitors_ctl.py"

    function screensRequest(args) {
        if (screensBusy) return
        screensProc.isList = args[0] === "list"
        screensProc.command = ["python3", "-S", screensScriptPath].concat(args)
        screensProc.running = true
    }
    function screensAct(actionKey) {
        if (screensBusy) return
        if (actionKey === "refresh") { screensRequest(["list"]); return }
        if (actionKey === "keep") { screensLeft = 0; screensRequest(["keep"]); return }
        if (actionKey === "revert") { screensLeft = 0; screensRequest(["revert"]); return }
        var parts = actionKey.split(":")
        if (parts.length < 2) return
        var field = parts[0]
        var name = parts.slice(1).join(":")
        if (field !== "mode" && field !== "scale" && field !== "position") return
        screensLeft = 15
        screensRequest(["cycle", name, field])
    }
    Process {
        id: screensProc
        property bool isList: true
        running: false
        stdout: StdioCollector {
            onStreamFinished: {
                if (screensProc.isList) {
                    var result
                    try { result = JSON.parse(this.text) } catch (error) { result = null }
                    if (result && Array.isArray(result.monitors)) {
                        root.screensStatus = result
                        if (!result.pending) root.screensLeft = 0
                    }
                    root.screensLoaded = true
                } else {
                    screensAgain.restart()
                }
            }
        }
    }
    Timer { id: screensAgain; interval: 1500; onTriggered: root.screensRequest(["list"]) }
    // The wait: the helper puts the screens back by itself when it ends.
    Timer {
        interval: 1000; repeat: true; running: root.screensLeft > 0
        onTriggered: {
            root.screensLeft -= 1
            if (root.screensLeft <= 0) screensAgain.restart()
        }
    }

    // ── Phone link (KDE Connect, through scripts/phone_ctl.py) ──
    // The phones come from `phone_ctl.py status`; the actions act on the chosen one. KDE's own
    // windows are never opened.
    property var phoneStatus: ({ available: true, devices: [] })
    property bool phoneLoaded: false
    property string phoneSelectedId: ""
    property string phoneNote: ""          // what the last action did, shown as the status
    property string phoneFileFor: ""       // the phone that waits for the file yazi is picking
    readonly property bool phoneBusy: phoneProc.running
    readonly property var phoneDevices: phoneStatus.devices || []
    readonly property int phoneLinkedCount: phoneDevices.filter(function(d) { return d.paired && d.reachable }).length
    readonly property string phoneScriptPath: xdgConfigHome + "/quickshell/scripts/phone_ctl.py"

    function phoneCurrent() {
        for (var i = 0; i < phoneDevices.length; i++)
            if (phoneDevices[i].id === phoneSelectedId) return phoneDevices[i]
        return phoneDevices.length ? phoneDevices[0] : null
    }
    function phoneCurrentId() { var d = phoneCurrent(); return d ? d.id : "" }
    function phoneState(d) {
        if (d.paired && d.reachable) return "LINKED" + (d.battery >= 0 ? " \u00b7 " + d.battery + "%" + (d.charging ? " +" : "") : "")
        if (d.paired) return "AWAY"
        return d.reachable ? "NEW" : "\u2014"
    }
    function phoneRequest(args, doneText) {
        if (phoneBusy) return
        phoneProc.doneText = doneText || ""
        phoneProc.isStatus = args[0] === "status"
        phoneProc.command = ["python3", "-S", phoneScriptPath].concat(args)
        phoneProc.running = true
    }
    // The action chosen in the list.
    function phoneAct(actionKey) {
        var cur = phoneCurrent()
        if (actionKey.indexOf("phone:") === 0) { phoneSelectedId = actionKey.substring(6); phoneNote = ""; return }
        if (actionKey === "refresh") { phoneNote = ""; phoneRequest(["status"]); return }
        if (!cur) return
        var name = cur.name.toUpperCase()
        if (actionKey === "ping")           phoneRequest(["ping", cur.id], "PING SENT TO " + name)
        else if (actionKey === "ring")      phoneRequest(["ring", cur.id], name + " IS RINGING")
        else if (actionKey === "clipboard") phoneRequest(["clipboard", cur.id], "CLIPBOARD SENT TO " + name)
        else if (actionKey === "pair")      phoneRequest(["pair", cur.id], "PAIRING ASKED \u00b7 ACCEPT ON " + name)
        else if (actionKey === "unpair")    phoneRequest(["unpair", cur.id], name + " UNPAIRED")
        else if (actionKey === "file") {
            // yazi opens in a terminal; the chosen file goes to the phone (see yaziReadProc).
            phoneFileFor = cur.id
            yaziProc.running = true
            close()    // so that the yazi window can take the focus
        }
    }
    Process {
        id: phoneProc
        property bool isStatus: true
        property string doneText: ""
        running: false
        stdout: StdioCollector {
            onStreamFinished: {
                var result
                try { result = JSON.parse(this.text) } catch (error) { result = { ok: false, error: "no answer from the helper" } }
                if (phoneProc.isStatus) {
                    root.phoneLoaded = true
                    root.phoneStatus = { available: result.available !== false, devices: result.devices || [] }
                } else if (result.ok) {
                    root.phoneNote = phoneProc.doneText
                    phoneAgain.restart()
                } else {
                    root.phoneNote = String(result.error || "FAILED").toUpperCase()
                }
            }
        }
    }
    Timer { id: phoneAgain; interval: 400; onTriggered: root.phoneRequest(["status"]) }
    // The battery and the link change while the sub-menu is shown.
    Timer {
        interval: 6000; repeat: true
        running: root.open && root.slot === "left" && root.sub === "phone"
        onTriggered: root.phoneRequest(["status"])
    }
    // A file picked for the phone is sent by the helper; a notification says how it went.
    Process {
        id: phoneShare
        property string file: ""
        property string phoneName: ""
        running: false
        stdout: StdioCollector {
            onStreamFinished: {
                var ok = false
                try { ok = JSON.parse(this.text).ok === true } catch (error) { ok = false }
                var shortName = phoneShare.file.split("/").pop()
                Quickshell.execDetached(["notify-send", "-a", "Wille", "Phone link",
                    ok ? shortName + " sent to " + phoneShare.phoneName : "Could not send " + shortName + " to " + phoneShare.phoneName])
                root.phoneNote = ok ? shortName.toUpperCase() + " SENT" : "SEND FAILED"
            }
        }
    }

    // ── Desktop GPU preference (applied by UWSM at the next login) ──
    property var gpuStatus: ({ gpus: [], saved: "auto", session: "auto", active: null, supported: false })
    property string gpuSelection: "auto"
    property string gpuMessage: ""
    property bool gpuFailed: false
    readonly property bool gpuBusy: gpuProc.running
    readonly property string gpuActiveId: !gpuFailed && gpuStatus.active
        && gpuStatus.gpus.some(function(gpu) { return gpu.id === gpuStatus.active }) ? gpuStatus.active : ""
    readonly property bool gpuCanSave: !gpuBusy && !gpuFailed
        && gpuSelection !== gpuStatus.saved
        && ((gpuStatus.supported && gpuStatus.gpus.length > 1)
            || (gpuSelection === "auto" && gpuStatus.saved !== "auto"))

    function gpuLabel(id) {
        if (id === "auto") return "Automatic"
        for (var i = 0; i < gpuStatus.gpus.length; ++i)
            if (gpuStatus.gpus[i].id === id) return gpuStatus.gpus[i].name
        return "Unavailable GPU " + id
    }

    function gpuActiveLabel() {
        return gpuActiveId ? gpuLabel(gpuActiveId) : "UNKNOWN"
    }

    function gpuBadge(id) {
        if (gpuFailed) return ""
        var badges = []
        if (id === gpuActiveId) badges.push("ACTIVE")
        if (gpuStatus.pending && id === gpuStatus.saved) badges.push("NEXT LOGIN")
        return badges.join(" / ")
    }

    function gpuSelectionDetails() {
        if (gpuSelection === "auto") return "Let Hyprland choose its primary renderer."
        var gpu = gpuStatus.gpus.find(function(item) { return item.id === gpuSelection })
        if (!gpu) return "This GPU is unavailable; login will fall back to automatic selection."
        return gpu.name + "\n" + gpu.id + " / " + gpu.driver
            + (gpu.outputs.length ? "\nDisplays: " + gpu.outputs.join(", ") : "")
    }

    function gpuRequest(request) {
        if (gpuBusy || (request === "save" && !gpuCanSave)) return
        gpuMessage = ""
        gpuFailed = false
        gpuProc.command = ["python3", Qt.resolvedUrl("../scripts/gpu_ctl.py").toString().replace("file://", ""), request]
            .concat(request === "save" ? [gpuSelection] : [])
        gpuProc.running = true
        gpuTimeout.restart()
    }

    Process {
        id: gpuProc
        running: false
        stdout: StdioCollector {
            onStreamFinished: {
                gpuTimeout.stop()
                try {
                    var result = JSON.parse(this.text)
                    if (!result.ok) throw new Error(result.error || "GPU settings could not be read.")
                    if (!Array.isArray(result.gpus) || typeof result.saved !== "string")
                        throw new Error("Invalid GPU information returned.")
                    root.gpuStatus = result
                    root.gpuSelection = result.saved
                    root.gpuMessage = result.message || ""
                } catch (error) {
                    root.gpuFailed = true
                    root.gpuMessage = String(error.message || error)
                }
            }
        }
        onExited: exitCode => {
            gpuTimeout.stop()
            if (exitCode !== 0 && !root.gpuFailed) {
                root.gpuFailed = true
                root.gpuMessage = "GPU helper failed. No change was confirmed; refresh to check the saved choice."
            }
        }
    }
    Timer {
        id: gpuTimeout
        interval: 12000
        onTriggered: {
            gpuProc.running = false
            root.gpuFailed = true
            root.gpuMessage = "GPU helper timed out. Refresh to check the saved choice."
        }
    }

    // ── System data: Wi-Fi ──
    // Public names stay on root so the presentation and keyboard flow are unchanged.
    property alias wifiEnabled: wifiService.enabled
    property alias wifiCurrentSSID: wifiService.currentSsid
    property alias wifiNetworks: wifiService.networks
    property alias wifiPasswordInput: wifiService.passwordInput
    property int wifiPasswordClearSerial: 0
    property string wifiPromptSSID: ""   // SSID whose password is being entered (empty = no prompt)
    property string wifiError: ""        // error message after a failed connection

    WifiService {
        id: wifiService
        helperPath: root.networkScriptPath
        active: root.open

        onPasswordConnectionFinished: success => {
            if (success) {
                root.wifiPromptSSID = ""
                root.wifiError = ""
            } else {
                root.wifiError = "Connection failed"
            }
        }
        onPasswordConsumed: root.wifiPasswordClearSerial += 1
    }

    // ── System data: Bluetooth ──
    property bool   btEnabled: false
    property var    btDevices: []   // [{name, mac, connected, paired}]
    property bool   btScanning: false

    // ── System data: Audio ──
    property var    audioSinks: []        // [{name, description, default}]
    property string audioDefaultSink: ""
    property real   audioVolume: 0.5      // 0.0 - 1.0
    property bool   audioMuted: false
    property int pendingAudioPercent: -1

    Timer {
        interval: 1500; running: root.open; repeat: true; triggeredOnStart: true
        onTriggered: pollAudio.running = true
    }
    Process {
        id: pollAudio
        command: ["sh","-c",
            "echo \"DEFAULT:$(pactl get-default-sink 2>/dev/null)\"; " +
            "echo \"VOLUME:$(pactl get-sink-volume @DEFAULT_SINK@ 2>/dev/null | grep -oP '\\d+%' | head -1 | tr -d '%')\"; " +
            "echo \"MUTE:$(pactl get-sink-mute @DEFAULT_SINK@ 2>/dev/null | awk '{print $2}')\"; " +
            "pactl list short sinks 2>/dev/null | while read line; do " +
            "  id=$(echo \"$line\" | awk '{print $1}'); " +
            "  name=$(echo \"$line\" | awk '{print $2}'); " +
            "  desc=$(pactl list sinks 2>/dev/null | awk -v n=\"$name\" '$1==\"Name:\" && $2==n{f=1} f && /Description:/{$1=\"\"; print substr($0,2); exit}'); " +
            "  echo \"SINK:$name|$desc\"; " +
            "done"
        ]
        stdout: StdioCollector {
            onStreamFinished: {
                var lines = this.text.trim().split("\n")
                var sinks = []
                for (var i = 0; i < lines.length; i++) {
                    var line = lines[i]
                    if (line.indexOf("DEFAULT:") === 0) {
                        root.audioDefaultSink = line.substring(8).trim()
                    } else if (line.indexOf("VOLUME:") === 0) {
                        var v = parseInt(line.substring(7))
                        if (!isNaN(v) && root.pendingAudioPercent < 0 && !volumeWriteTimer.running && !setVolumeProc.running)
                            root.audioVolume = v / 100
                    } else if (line.indexOf("MUTE:") === 0) {
                        root.audioMuted = line.substring(5).trim() === "yes"
                    } else if (line.indexOf("SINK:") === 0) {
                        var parts = line.substring(5).split("|")
                        sinks.push({
                            name: parts[0],
                            description: parts[1] || parts[0],
                            isDefault: parts[0] === root.audioDefaultSink
                        })
                    }
                }
                // Mark the default sink on a second pass in case it was read after the sinks.
                for (var j = 0; j < sinks.length; j++) {
                    sinks[j].isDefault = sinks[j].name === root.audioDefaultSink
                }
                root.audioSinks = sinks
            }
        }
    }

    // Keep the last slider value even while a previous write is still running.
    function setAudioPercent(value) {
        var percent = Math.max(0, Math.min(100, Math.round(value)))
        audioVolume = percent / 100
        pendingAudioPercent = percent
        if (!volumeWriteTimer.running) volumeWriteTimer.start()
    }
    function flushVolume() {
        if (setVolumeProc.running || pendingAudioPercent < 0) return
        var percent = pendingAudioPercent
        pendingAudioPercent = -1
        setVolumeProc.command = ["pactl", "set-sink-volume", "@DEFAULT_SINK@", percent + "%"]
        setVolumeProc.running = true
    }
    Timer { id: volumeWriteTimer; interval: 60; onTriggered: root.flushVolume() }
    Process {
        id: setVolumeProc
        running: false
        onExited: exitCode => {
            if (exitCode !== 0) console.warn("ControlCenter: volume update failed")
            if (root.pendingAudioPercent >= 0) root.flushVolume()
            else pollAudio.running = true
        }
    }

    // ── System data: Display brightness ──
    property real   brightnessLevel: 1.0
    property bool   brightnessAvailable: false
    property string brightnessLoadingMonitor: ""
    property int    brightnessRequestedPercent: 100
    property int    brightnessPendingPercent: -1
    property string brightnessPendingMonitor: ""
    property var    brightnessByMonitor: ({})

    function monitorBrightness(name) {
        var value = brightnessByMonitor[name]
        return value === undefined ? 1.0 : Math.max(0.01, Math.min(1.0, value))
    }

    function rememberMonitorBrightness(name, value) {
        if (name === "") return
        var next = {}
        for (var key in brightnessByMonitor)
            next[key] = brightnessByMonitor[key]
        next[name] = Math.max(0.01, Math.min(1.0, value))
        brightnessByMonitor = next
    }

    function brightnessStatePath(name) {
        return runtimeDir + "/brightness-" + name
    }

    function loadBrightness() {
        if (setBrightnessProc.running || brightnessPendingPercent >= 0
                || loadBrightnessProc.running)
            return

        var monitor = activeMonitor
        if (monitor === "") return

        brightnessLoadingMonitor = monitor
        loadBrightnessProc.command = ["sh", "-c",
            "if [ -r \"$1\" ]; then cat -- \"$1\"; else printf '100\\n'; fi",
            "brightness-state", brightnessStatePath(monitor)]
        loadBrightnessProc.running = true
    }

    Process {
        id: loadBrightnessProc
        command: []
        running: false
        stdout: StdioCollector {
            onStreamFinished: {
                // Do not let a load overwrite a drag that is being applied.
                if (root.brightnessPendingPercent >= 0 || setBrightnessProc.running)
                    return
                root.brightnessAvailable = false

                var percent = parseInt(this.text.trim())
                if (isNaN(percent)) return
                percent = Math.max(1, Math.min(100, percent))
                root.brightnessLevel = percent / 100
                root.brightnessRequestedPercent = percent
                root.rememberMonitorBrightness(root.brightnessLoadingMonitor,
                    root.brightnessLevel)
                root.brightnessAvailable = true
            }
        }
    }

    Process {
        id: setBrightnessProc
        property int appliedPercent: -1
        property string appliedMonitor: ""
        command: []
        running: false
        stderr: StdioCollector { id: brightnessSetError }
        onExited: exitCode => {
            if (exitCode !== 0) {
                root.brightnessAvailable = false
                console.warn("Brightness write failed:", brightnessSetError.text.trim())
            }
            if (root.brightnessPendingPercent >= 0
                    && (root.brightnessPendingPercent !== appliedPercent
                        || root.brightnessPendingMonitor !== appliedMonitor)) {
                root.startBrightnessWrite()
                return
            }
            root.brightnessPendingPercent = -1
            root.brightnessPendingMonitor = ""
            if (exitCode === 0)
                root.brightnessAvailable = true
        }
    }

    function setBrightnessPercent(value, monitorName) {
        if (!brightnessAvailable) return
        var monitor = monitorName || activeMonitor
        if (monitor === "") return
        var percent = Math.max(1, Math.min(100, Math.round(value)))
        brightnessRequestedPercent = percent
        brightnessLevel = percent / 100
        rememberMonitorBrightness(monitor, brightnessLevel)
        brightnessPendingPercent = percent
        brightnessPendingMonitor = monitor
        if (!setBrightnessProc.running)
            startBrightnessWrite()
    }

    function startBrightnessWrite() {
        if (setBrightnessProc.running || brightnessPendingPercent < 0) return
        var monitor = brightnessPendingMonitor
        if (!/^[A-Za-z0-9_.:-]+$/.test(monitor)) {
            brightnessPendingPercent = -1
            brightnessPendingMonitor = ""
            brightnessAvailable = false
            return
        }

        setBrightnessProc.appliedPercent = brightnessPendingPercent
        setBrightnessProc.appliedMonitor = monitor
        brightnessPendingPercent = -1
        brightnessPendingMonitor = ""

        setBrightnessProc.command = ["sh", "-c", "printf '%s\\n' \"$1\" > \"$2\"",
            "brightness-state", String(setBrightnessProc.appliedPercent),
            brightnessStatePath(monitor)]
        setBrightnessProc.running = true
    }

    // ── Notifications via IPC to Notifications.qml (which owns the D-Bus bus) ──
    property bool dndEnabled: false
    // The setting dnd-night: at night only urgent messages pop up (the daemon holds the rest).
    property bool dndNight: false
    property var notifications: []     // [{id, summary, body, app, ts}]
    property int expandedNotifIdx: -1  // expanded notification index (-1 = none)
    property var openGroups: ({})      // applications whose long block is unfolded: { appKey: true }

    // Poll notification history from the Notifications.qml daemon via IPC.
    Timer {
        interval: 1500
        running: root.open
        repeat: true
        triggeredOnStart: true
        onTriggered: {
            pollNotifsHistory.running = true
            pollNotifsDnd.running = true
            pollDndNight.running = true
        }
    }
    Process {
        id: pollDndNight
        command: [root.xdgConfigHome + "/quickshell/wille-settings.sh", "--get", "dnd-night"]
        running: false
        stdout: StdioCollector {
            onStreamFinished: root.dndNight = this.text.trim() === "on"
        }
    }
    Process {
        id: pollNotifsHistory
        command: ["sh","-c","qs ipc call notifs getHistory 2>/dev/null"]
        running: false
        stdout: StdioCollector {
            onStreamFinished: {
                try {
                    var parsed = JSON.parse(this.text.trim() || "[]")
                    root.notifications = parsed
                } catch(e) {
                    root.notifications = []
                }
            }
        }
    }
    Process {
        id: pollNotifsDnd
        command: ["sh","-c","qs ipc call notifs getDnd 2>/dev/null"]
        running: false
        stdout: StdioCollector {
            onStreamFinished: {
                root.dndEnabled = this.text.trim() === "true"
            }
        }
    }
    // Process for actions sent to the notification daemon.
    Process {
        id: notifActProc
        command: ["sh","-c","true"]
        running: false
    }

    // Helpers: call the daemon IPC.
    function dismissNotif(idx) {
        notifActProc.command = ["sh","-c","qs ipc call notifs dismissAt " + idx]
        notifActProc.running = true
        // Refresh local state immediately (optimistic update).
        var list = root.notifications.slice()
        list.splice(idx, 1)
        root.notifications = list
        root.expandedNotifIdx = -1
    }
    // Clear every message of one application, without running their actions.
    function dismissGroup(key) {
        notifActProc.command = ["qs", "ipc", "call", "notifs", "dismissApp", key]
        notifActProc.running = true
        var gone = NotifGroups.indexesOf(root.notifications, key)
        var list = root.notifications.filter(function (n, i) { return gone.indexOf(i) < 0 })
        root.notifications = list
        root.expandedNotifIdx = -1
    }
    function toggleGroup(key) {
        var next = Object.assign({}, openGroups)
        if (next[key]) delete next[key]
        else next[key] = true
        openGroups = next
    }
    function dismissAllNotifs() {
        notifActProc.command = ["sh","-c","qs ipc call notifs clearAll"]
        notifActProc.running = true
        root.notifications = []
        root.expandedNotifIdx = -1
    }
    function invokeNotif(idx) {
        // The daemon invokes and dismisses in one call.
        dismissNotif(idx)
    }
    function setDndNight(state) {
        notifActProc.command = [root.xdgConfigHome + "/quickshell/wille-settings.sh", "--set", "dnd-night", state ? "on" : "off"]
        notifActProc.running = true
        dndNight = state
    }
    function setDnd(state) {
        notifActProc.command = ["sh","-c","qs ipc call notifs setDnd " + (state ? "true" : "false")]
        notifActProc.running = true
        dndEnabled = state
    }

    readonly property string networkScriptPath: xdgConfigHome + "/quickshell/scripts/network_ctl.py"
    readonly property string yaziScriptPath: xdgConfigHome + "/quickshell/scripts/launch_yazi_picker.py"
    // Opens the panel again where it was left (after yazi, which hides it).
    function reopenAt(slotKey, subKey) {
        curtainCover.stop()
        curtainFrac = reducedMotion ? 0 : 1
        if (!reducedMotion) curtainReveal.restart()
        open = true
        closing = false
        level = 3
        slot = slotKey
        sub = subKey
        action = firstAction()
    }

    // Process that launches Yazi to pick a file.
    Process {
        id: yaziProc
        running: false
        command: ["python3", root.yaziScriptPath]
        // Yazi writes the result to the private runtime directory.
        onExited: (exitCode, exitStatus) => {
            if (exitCode === 0) {
                yaziCheckTimer.count = 0
                yaziCheckTimer.running = true
            }
        }
    }
    // Timer that checks for the file selected by Yazi.
    Timer {
        id: yaziCheckTimer
        interval: 500
        repeat: true
        property int count: 0
        onTriggered: {
            count += 1
            yaziReadProc.running = true
            if (count >= 60) { running = false; count = 0 }   // 30s max
        }
    }
    Process {
        id: yaziReadProc
        command: ["python3", root.yaziScriptPath, "--read-choice"]
        running: false
        stdout: StdioCollector {
            onStreamFinished: {
                var path = this.text.trim()
                if (path && root.phoneFileFor !== "") {
                    // The file was picked for a phone.
                    yaziCheckTimer.running = false
                    yaziCheckTimer.count = 0
                    var target = root.phoneDevices.filter(function(d) { return d.id === root.phoneFileFor })[0]
                    phoneShare.file = path
                    phoneShare.phoneName = target ? target.name : "the phone"
                    phoneShare.command = ["python3", "-S", root.phoneScriptPath, "share", root.phoneFileFor, path]
                    phoneShare.running = true
                    root.phoneFileFor = ""
                    if (!root.open) root.reopenAt("left", "phone")
                }
            }
        }
    }

    Timer {
        interval: 3000; running: root.open; repeat: true; triggeredOnStart: true
        onTriggered: pollBt.running = true
    }
    Process {
        id: pollBt
        // The powered state, then every device (paired and discovered) with its connected,
        // paired and trusted flags: one question to BlueZ, in bluetooth.py.
        command: ["python3", "-S", Qt.resolvedUrl("../bluetooth.py").toString().replace("file://", ""), "list"]
        stdout: StdioCollector {
            onStreamFinished: {
                var lines = this.text.trim().split("\n")
                root.btEnabled = (lines[0] || "").trim() === "yes"
                var seen = ({})
                var problem = ""
                for (var i = 1; i < lines.length; i++) {
                    if (lines[i].indexOf("#error:") === 0) { problem = lines[i].slice(7).trim(); continue }
                    var device = Parse.parseBluetoothLine(lines[i])
                    if (!device || seen[device.mac]) continue
                    seen[device.mac] = device
                }
                var found = []
                for (var k in seen) found.push(seen[k])
                // One line per real device, whatever BlueZ lists.
                var devices = Parse.mergeBluetoothDevices(found)
                // A device that was paired a moment ago and is not any more: say so in
                // the logbook, with the Control Center's own actions around it.
                var wasPaired = root.btPairedSeen
                var nowPaired = ({})
                for (var pm in seen) {
                    nowPaired[pm] = seen[pm].paired
                    if (wasPaired[pm] === true && !seen[pm].paired)
                        root.logBluetooth("PRIORITY", "pairing lost: " + seen[pm].name + " (" + pm + ")")
                }
                root.btPairedSeen = nowPaired
                // Say it once in the logbook when the list could not be read properly.
                if (problem !== root.btLastProblem) {
                    root.btLastProblem = problem
                    if (problem !== "") root.logBluetooth("PRIORITY", "device list: " + problem)
                }
                // Sort: connected > paired > non-paired (discovered), then name.
                devices.sort(function(a,b){
                    if (a.connected !== b.connected) return a.connected ? -1 : 1
                    if (a.paired    !== b.paired)    return a.paired ? -1 : 1
                    return a.name.localeCompare(b.name)
                })
                root.btDevices = devices
            }
        }
    }

    // Process for Bluetooth scanning.
    Process {
        id: btScanProc
        command: ["sh","-c","bluetoothctl --timeout 30 scan on"]
        running: false
    }
    // Stop the automatic scan after 30s.
    Timer {
        id: btScanStopTimer
        interval: 30000
        repeat: false
        onTriggered: root.stopBtScan()
    }
    // Discovery must really be over before a device is connected or paired:
    // BlueZ links a headset badly (or drops it) while another bluetoothctl is
    // still scanning. Ending the scan means ending its process, because a
    // separate "scan off" cannot stop the discovery session of another client.
    function stopBtScan() {
        btScanStopTimer.stop()
        btScanProc.running = false
        btScanning = false
    }
    // A connect that has just been asked for must not be undone by a second click
    // on the same row: once the device is linked that row reads "disconnect".
    property string btLastProblem: ""
    property var    btPairedSeen: ({})   // mac -> was paired at the last poll
    property string btConnectingMac: ""
    property double btConnectingUntil: 0
    // Poll more frequently while scanning.
    Timer {
        interval: 1500
        running: root.btScanning && root.open
        repeat: true
        onTriggered: pollBt.running = true
    }

    // ── Process for executing actions ──
    Process { id: actProc; command: ["sh","-c","true"]; running: false }

    // Refresh state when changing slots.
    onSlotChanged: {
        cancelWifiPrompt()
        if (slot === "top")    { wifiService.refresh(); pollBt.running = true }
        if (slot === "bottom") {
            pollAudio.running = true
            root.loadBrightness()
            root.screensRequest(["list"])
            root.updatesRequest(["check"])
        }
        if (slot === "left")   { phoneRequest(["status"]); drivesRequest(["list"]) }
        if (slot === "right")  {
            pollNotifsHistory.running = true
            pollNotifsDnd.running = true
        }
    }
    onSubChanged: {
        cancelWifiPrompt()
        if (sub && slot !== "center") {
            var next = Object.assign({}, lastSubs)
            next[slot] = sub
            lastSubs = next
        }
    }
    onLevelChanged: { if (level !== 3) cancelWifiPrompt() }
    onOpenChanged: {
        if (!open) cancelWifiPrompt()
        else { loadBrightness(); keyboardNavigation = false; gpuRequest("status"); powerRequest(["status"]) }
    }

    // Cancel the Wi-Fi prompt cleanly (close TextInput and reset key-handler focus).
    function cancelWifiPrompt() {
        if (wifiPromptSSID === "") return
        wifiPromptSSID = ""
        wifiPasswordInput = ""
        wifiError = ""
    }

    function firstSub(s) { var l = subList(s); return lastSubs[s] || (l.length ? l[0].key : "") }
    function firstAction() { var l = actList(); return l.length ? l[0].key : "" }

    // ── Button action dispatcher ──
    function dispatchAction(slotKey, subKey, actionKey) {
        console.log("[ControlCenter] action:", slotKey + "." + subKey + "." + actionKey)
        var cmd = ""

        if (slotKey === "left" && subKey === "phone") { phoneAct(actionKey); return }
        if (slotKey === "left" && subKey === "drives") { drivesAct(actionKey); return }
        if (slotKey === "bottom" && subKey === "updates") { updatesAct(actionKey); return }
        if (slotKey === "bottom" && subKey === "screens") { screensAct(actionKey); return }
        if (slotKey === "top" && subKey === "diagnose") { netAct(actionKey); return }
        if (slotKey === "bottom" && subKey === "volume" && actionKey.indexOf("app:") === 0) { audioAppStep(actionKey.substring(4)); return }
        if (slotKey === "bottom" && subKey === "power") {
            if (powerBusy) return
            if (actionKey === "refresh") powerRequest(["status"])
            else if (actionKey.indexOf("set:") === 0) {
                var wanted = actionKey.substring(4)
                if (powerStatus.profiles.indexOf(wanted) >= 0) powerRequest(["set", wanted])
            }
            return
        }

        // GPU selection never changes the running desktop or logs out the user.
        if (slotKey === "bottom" && subKey === "gpu") {
            if (gpuBusy) return
            if (actionKey === "refresh") gpuRequest("status")
            else if (actionKey === "save") gpuRequest("save")
            else if (actionKey.indexOf("select:") === 0) {
                var choice = actionKey.substring(7)
                if (choice === "auto" || gpuStatus.gpus.some(function(gpu) { return gpu.id === choice })) {
                    gpuSelection = choice
                    if (!gpuFailed) gpuMessage = ""
                }
            }
            return
        }

        // ── Wi-Fi ──
        if (slotKey === "top" && subKey === "wifi") {
            if (actionKey === "toggle") {
                wifiService.toggle()
                return
            } else if (actionKey.indexOf("connect:") === 0) {
                var ssid = actionKey.substring(8)
                // Find the network in the list to check its security.
                var net = null
                for (var i = 0; i < wifiNetworks.length; i++) {
                    if (wifiNetworks[i].ssid === ssid) { net = wifiNetworks[i]; break }
                }
                // Disconnect if already active.
                if (net && net.active) {
                    wifiService.disconnect(ssid)
                    return
                }
                // Connect directly if the network is open.
                else if (net && (net.security === "" || net.security === "--")) {
                    wifiService.connectOpen(ssid)
                    return
                }
                // Open the prompt for a secured network.
                else {
                    wifiPromptSSID = ssid
                    wifiError = ""
                    return
                }
            } else if (actionKey === "submit-password") {
                // The service writes the secret to stdin after startup, then clears it.
                wifiService.connectWithPassword(wifiPromptSSID)
                return
            } else if (actionKey === "cancel-prompt") {
                wifiPromptSSID = ""
                wifiPasswordInput = ""
                wifiError = ""
                return
            }
        }
        // ── Bluetooth ──
        else if (slotKey === "top" && subKey === "bluetooth") {
            if (actionKey === "toggle") {
                cmd = "bluetoothctl power " + (btEnabled ? "off" : "on")
                // Switched on: the devices used last come back (when the setting allows it).
                if (!btEnabled) cmd += "; sleep 2; python3 -S " + Parse.shellQuote(root.bluetoothScript) + " reconnect"
                logBluetooth("ROUTINE", "control center: power " + (btEnabled ? "off" : "on"))
            } else if (actionKey === "scan") {
                if (btScanning) {
                    stopBtScan()
                } else {
                    btScanning = true
                    logBluetooth("ROUTINE", "control center: scan")
                    btScanProc.running = true
                    btScanStopTimer.restart()
                }
                return
            } else if (actionKey.indexOf("connect:") === 0) {
                var mac = actionKey.substring(8)
                logBluetooth("ROUTINE", "control center: connect " + mac)
                stopBtScan()
                btConnectingMac = mac; btConnectingUntil = Date.now() + 8000
                // The short sleep lets the scan's bluetoothctl exit first.
                cmd = "sleep 1; bluetoothctl trust " + mac + " 2>/dev/null; bluetoothctl connect " + mac
            } else if (actionKey.indexOf("disconnect:") === 0) {
                var mac2 = actionKey.substring(11)
                if (mac2 === btConnectingMac && Date.now() < btConnectingUntil) return
                logBluetooth("ROUTINE", "control center: disconnect " + mac2)
                cmd = "bluetoothctl disconnect " + mac2
            } else if (actionKey.indexOf("pair:") === 0) {
                var mac3 = actionKey.substring(5)
                logBluetooth("ROUTINE", "control center: pair " + mac3)
                stopBtScan()
                btConnectingMac = mac3; btConnectingUntil = Date.now() + 15000
                cmd = "sleep 1; bluetoothctl pair " + mac3 + " && bluetoothctl trust " + mac3 + " && sleep 0.5 && bluetoothctl connect " + mac3
            } else if (actionKey.indexOf("remove:") === 0) {
                // One device can have several addresses (merged in the list): remove them all.
                var macs4 = actionKey.substring(7).split(",").filter(function(m) {
                    return /^([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}$/.test(m)
                })
                if (macs4.length === 0) return
                logBluetooth("PRIORITY", "control center: remove " + macs4.join(" ") + " (the pairing is deleted)")
                cmd = macs4.map(function(m) {
                    return "bluetoothctl disconnect " + m + " 2>/dev/null; bluetoothctl remove " + m
                }).join("; ")
            }
        }
        // ── Audio Output ──
        else if (slotKey === "bottom" && subKey === "output") {
            if (actionKey.indexOf("set-sink:") === 0) {
                var sink = actionKey.substring(9)
                cmd = "pactl set-default-sink " + Parse.shellQuote(sink)
            }
        }
        // ── Audio Volume ──
        else if (slotKey === "bottom" && subKey === "volume") {
            if (actionKey === "mute-toggle") {
                cmd = "pactl set-sink-mute @DEFAULT_SINK@ toggle"
            } else if (actionKey.indexOf("set-volume:") === 0) {
                var vol = actionKey.substring(11)
                root.setAudioPercent(Number(vol))
                return
            }
        }
        // ── Notifications History ──
        else if (slotKey === "right" && subKey === "history") {
            if (actionKey === "clear-all") {
                dismissAllNotifs()
                return
            } else if (actionKey.indexOf("group:") === 0) {
                dismissGroup(actionKey.substring(6))
                return
            } else if (actionKey.indexOf("more:") === 0) {
                toggleGroup(actionKey.substring(5))
                return
            } else if (actionKey.indexOf("notif:") === 0) {
                var idx = parseInt(actionKey.substring(6))
                invokeNotif(idx)
                return
            } else if (actionKey === "none") {
                return
            }
        }
        // ── Notifications DND ──
        else if (slotKey === "right" && subKey === "dnd") {
            if (actionKey === "toggle-dnd") {
                setDnd(!dndEnabled)
                return
            }
            if (actionKey === "toggle-night-quiet") {
                setDndNight(!dndNight)
                return
            }
        }

        if (cmd) {
            actProc.command = ["sh","-c", cmd]
            actProc.running = true
            // Refresh state after one second.
            refreshTimer.restart()
            // Repeat refreshes for BT pair/connect/disconnect/remove actions.
            if (slotKey === "top" && subKey === "bluetooth" && actionKey !== "toggle" && actionKey !== "scan") {
                btRepeatRefresh.count = 0
                btRepeatRefresh.running = true
            }
        }
    }
    Timer {
        id: refreshTimer
        interval: 800; repeat: false
        onTriggered: { wifiService.refresh(); pollBt.running = true }
    }
    // Repeat BT refreshes after pair/connect actions (may take 5–10s).
    Timer {
        id: btRepeatRefresh
        interval: 1500
        repeat: true
        property int count: 0
        onTriggered: {
            pollBt.running = true
            count += 1
            if (count >= 6) { running = false; count = 0 }
        }
    }

    function activateCurrent() {
        if (level === 1 && slot !== "center") {
            sub = firstSub(slot); level = 3; action = firstAction()
            return
        }
        if (level === 3 && action) {
            // Notification special case: first Enter expands, second invokes.
            if (slot === "right" && sub === "history" && action.indexOf("notif:") === 0) {
                var idx = parseInt(action.substring(6))
                if (expandedNotifIdx === idx) {
                    invokeNotif(idx)
                } else {
                    expandedNotifIdx = idx
                }
                return
            }
            dispatchAction(slot, sub, action)
        }
    }

    // ── Toggle / IPC ──
    function toggle() {
        if (open || closing) close()
        else {
            curtainCover.stop()
            curtainFrac = reducedMotion ? 0 : 1
            open = true; closing = false
            level = 1; slot = "center"; sub = ""; action = ""
            if (!reducedMotion) curtainReveal.restart()
        }
    }
    // The panel is gone once the curtain has crossed it.
    function finishClose() {
        open = false
        closing = false
    }
    function close() {
        if (!open) return
        stopBtScan()
        // Phase 1: reset level to 1 (slot=center) and start closing.
        // Slots return to center while the center remains visible.
        level = 1; slot = "center"; sub = ""; action = ""
        closing = true
        closeTimer.start()
    }
    function back()  {
        if (level === 3) { level = 1; sub = ""; action = "" }
        else close()
    }

    // Timer that finalizes closing after the slots return to center.
    Timer {
        id: closeTimer
        interval: 290  // Wait for the slot animation to finish (250ms + margin).
        repeat: false
        onTriggered: {
            // Phase 2: the curtain crosses the panel, then it is hidden.
            if (root.reducedMotion) { root.finishClose(); return }
            curtainReveal.stop()
            curtainCover.restart()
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
        onFinished: root.finishClose()
    }

    // qs ipc call ctrl toggle | show | hide is answered by the wrapper in shell.qml, which
    // builds this panel on first use; these are what it calls.
    function show() { if (!root.open) root.toggle() }
    function hide() { root.close() }

    // ── Navigation ──
    function navigate(dir) {
        keyboardNavigation = true
        if (level === 1) {
            if (slot === "center") {
                var t = ({up:"top",down:"bottom",left:"left",right:"right"})[dir]
                if (t) { slot = t; level = 3; sub = firstSub(slot); action = firstAction() }
                return
            }
            var same = ((dir === "up"    && slot === "top")    ||
                        (dir === "down"  && slot === "bottom") ||
                        (dir === "left"  && slot === "left")   ||
                        (dir === "right" && slot === "right"))
            if (same) { level = 3; sub = firstSub(slot); action = firstAction(); return }
            var opp = ((dir === "down"  && slot === "top")    ||
                       (dir === "up"    && slot === "bottom") ||
                       (dir === "right" && slot === "left")   ||
                       (dir === "left"  && slot === "right"))
            if (opp) { slot = "center"; return }
            var t2 = ({up:"top",down:"bottom",left:"left",right:"right"})[dir]
            if (t2 && t2 !== slot) slot = t2
        }
        else if (level === 3) {
            if (slot === "bottom" && sub === "volume"
                    && (dir === "left" || dir === "right")) {
                setAudioPercent(audioVolume * 100 + (dir === "right" ? 5 : -5))
                return
            }
            if (slot === "bottom" && sub === "brightness"
                    && (dir === "left" || dir === "right")) {
                var brightnessStep = dir === "right" ? 5 : -5
                root.setBrightnessPercent(brightnessRequestedPercent + brightnessStep)
                return
            }
            var subs = subList(slot)
            var subKeys = subs.map(function(s){ return s.key })
            var subIdx = subKeys.indexOf(sub)
            var acts = actList()
            var actKeys = acts.map(function(a){ return a.key })
            var actIdx = actKeys.indexOf(action)

            if (dir === "up" || dir === "down") {
                if (dir === "up") {
                    if (subIdx > 0) { sub = subKeys[subIdx - 1]; action = firstAction() }
                    else            { level = 1; sub = ""; action = ""; slot = "center" }
                } else {
                    if (subIdx < subKeys.length - 1) { sub = subKeys[subIdx + 1]; action = firstAction() }
                    else                              { level = 1; sub = ""; action = ""; slot = "center" }
                }
            } else if (dir === "left" || dir === "right") {
                var towardsDetail = "right"
                if (dir === towardsDetail) {
                    if (actIdx < actKeys.length - 1) action = actKeys[actIdx + 1]
                } else {
                    if (actIdx > 0) action = actKeys[actIdx - 1]
                    else { level = 1; sub = ""; action = ""; slot = "center" }
                }
            }
        }
    }

    // ── Active screen detection ──
    property string activeMonitor: ""
    onActiveMonitorChanged: {
        root.brightnessAvailable = false
        if (root.open)
            root.loadBrightness()
    }
    Process {
        id: getMonitorProc
        running: root.open
        command: ["sh","-c","hyprctl cursorpos -j | python3 -c \"\nimport sys,json,subprocess\npos=json.load(sys.stdin)\nmons=json.loads(subprocess.check_output(['hyprctl','monitors','-j']))\nfor m in mons:\n    x,y=m['x'],m['y']\n    scale=float(m.get('scale') or 1)\n    w,h=m['width']/scale,m['height']/scale\n    if int(m.get('transform',0)) % 2:\n        w,h=h,w\n    if x<=pos['x']<x+w and y<=pos['y']<y+h:\n        print(m['name'])\n        break\n\""]
        stdout: StdioCollector {
            onStreamFinished: {
                var n = this.text.trim()
                if (n !== "") root.activeMonitor = n
            }
        }
    }

    // ═══════════════════════════════════
    //   PANEL
    // ═══════════════════════════════════

    // The available hardware brightness interfaces do not visibly affect both
    // panels, so each screen gets the same input-transparent dimming surface.
    Variants {
        model: Quickshell.screens
        PanelWindow {
            required property var modelData
            screen: modelData
            anchors.top: true
            anchors.bottom: true
            anchors.left: true
            anchors.right: true
            exclusionMode: ExclusionMode.Ignore
            color: "transparent"
            visible: root.monitorBrightness(modelData.name) < 0.999
            implicitWidth: modelData.width
            implicitHeight: modelData.height
            WlrLayershell.layer: WlrLayer.Top
            WlrLayershell.namespace: "wille-brightness-dimmer"
            WlrLayershell.keyboardFocus: WlrKeyboardFocus.None

            mask: Region { width: 0; height: 0 }

            Rectangle {
                anchors.fill: parent
                color: Theme.black
                opacity: 1.0 - root.monitorBrightness(modelData.name)
            }
        }
    }

    Variants {
        model: Quickshell.screens
        PanelWindow {
            id: controlPanel
            required property var modelData
            screen: modelData
            anchors.top: true; anchors.bottom: true; anchors.left: true; anchors.right: true
            exclusionMode: ExclusionMode.Ignore
            color: "transparent"
            implicitWidth: modelData.width
            implicitHeight: modelData.height
            WlrLayershell.layer: WlrLayer.Overlay
            WlrLayershell.keyboardFocus: (root.open && modelData.name === root.activeMonitor)
                ? WlrKeyboardFocus.Exclusive : WlrKeyboardFocus.None
            visible: root.open || root.closing
            readonly property bool isActive: modelData.name === root.activeMonitor

            // No dimming behind the panel; a click beside it closes it.
            MouseArea { anchors.fill: parent; onClicked: root.close() }

            // ── Keyboard container and cross ──
            Item {
                id: keyHandler
                anchors.fill: parent
                visible: isActive
                // Shown while the panel is open; the curtain does the hiding.
                opacity: root.open ? 1 : 0
                // Give focus to the Wi-Fi TextInput when the prompt opens.
                focus: root.open && !root.closing && isActive && root.wifiPromptSSID === ""

                // Restore keyboard focus when the Wi-Fi prompt closes.
                Connections {
                    target: root
                    function onWifiPromptSSIDChanged() {
                        if (root.wifiPromptSSID === "") {
                            keyHandler.forceActiveFocus()
                        }
                    }
                }

                Keys.onPressed: function(e) {
                    var k = e.key
                    if (k === Qt.Key_Escape)                          { root.back();          e.accepted = true }
                    else if (k === Qt.Key_Return || k === Qt.Key_Enter || k === Qt.Key_Space) {
                        root.activateCurrent(); e.accepted = true
                    }
                    else if (k === Qt.Key_W || k === Qt.Key_Up)       { root.navigate("up");    e.accepted = true }
                    else if (k === Qt.Key_S || k === Qt.Key_Down)     { root.navigate("down");  e.accepted = true }
                    else if (k === Qt.Key_A || k === Qt.Key_Left)     { root.navigate("left");  e.accepted = true }
                    else if (k === Qt.Key_D || k === Qt.Key_Right)    { root.navigate("right"); e.accepted = true }
                }

                ControlCenterView {
                    id: controlView
                    controller: root
                    width: Math.max(280, Math.min(936, parent.width - 80))
                    height: implicitHeight
                    availableHeight: parent.height - 80
                    reducedMotion: root.reducedMotion
                    anchors.centerIn: parent
                }

                // The curtain over the panel; its right edge stays put and its left
                // edge sweeps across, as in the SUPER menu.
                CurtainSurface {
                    anchors { top: controlView.top; bottom: controlView.bottom; right: controlView.right }
                    width: controlView.width * root.curtainFrac
                    uiScale: Math.max(0.6, Math.min(1.2, controlView.width / 936))
                    z: 50
                    visible: width > 0
                }

            }
        }
    }

}
