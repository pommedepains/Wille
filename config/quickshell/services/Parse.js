.pragma library

// Small parsers for the text other programs print, kept out of the QML so they can
// be tested on their own.

// nmcli's terse mode (-t) separates fields with ":" and writes a literal ":" or "\"
// inside a field as "\:" and "\\". A plain split(":") cuts a network called "Home:5G"
// in two, so split only on the colons that are not escaped, then unescape.
function splitTerse(line) {
    var fields = []
    var current = ""
    for (var i = 0; i < line.length; i++) {
        var c = line.charAt(i)
        if (c === "\\" && i + 1 < line.length) {
            current += line.charAt(i + 1)
            i++
        } else if (c === ":") {
            fields.push(current)
            current = ""
        } else {
            current += c
        }
    }
    fields.push(current)
    return fields
}

// One line of the Bluetooth poll: "MAC|name|connected|paired|trusted". A device name
// may itself contain "|", so the MAC is the first field and the three flags are the
// last three; whatever is between is the name.
function parseBluetoothLine(line) {
    var parts = String(line).split("|")
    if (parts.length < 4) return null
    var mac = parts[0].trim()
    if (!/^([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}$/.test(mac)) return null
    // MAC|name|connected|paired|trusted|battery. The battery is digits or empty; lines
    // from before it existed end with the trusted flag.
    var last = parts[parts.length - 1].trim()
    var withBattery = last !== "yes" && last !== "no"
    var end = withBattery ? parts.length - 1 : parts.length
    if (end < 4) return null
    var flags = parts.slice(end - 3, end)
    var name = parts.slice(1, end - 3).join("|")
    var level = withBattery && /^\d{1,3}$/.test(last) ? parseInt(last, 10) : -1
    return {
        mac: mac,
        name: name || mac,
        connected: flags[0].trim() === "yes",
        paired: flags[1].trim() === "yes",
        trusted: flags[2].trim() === "yes",
        battery: level >= 0 && level <= 100 ? level : -1     // -1: the device does not tell
    }
}

// One entry per real device. BlueZ may list the same headset more than once (a classic
// and a low-energy address, an old pairing next to a new one, a copy found while
// scanning). Entries with the same name are merged: linked if any is linked, paired if
// any is paired. `mac` is the address to act on (the linked one, else a paired one, else
// the first); `macs` holds every address, for removing a pairing completely. A device
// that is only known by its address is never merged with another.
function mergeBluetoothDevices(devices) {
    var groups = []
    var byName = {}
    for (var i = 0; i < devices.length; i++) {
        var d = devices[i]
        var key = d.name && d.name !== d.mac ? String(d.name).trim().toLowerCase() : ""
        if (key !== "" && byName[key] !== undefined) {
            groups[byName[key]].push(d)
        } else {
            if (key !== "") byName[key] = groups.length
            groups.push([d])
        }
    }
    return groups.map(function(group) {
        var main = group[0]
        for (var j = 0; j < group.length; j++) {
            var g = group[j]
            if (g.connected && !main.connected) main = g
            else if (g.paired && !main.paired && !main.connected) main = g
        }
        // The level of the linked entry; a device that is not linked has none to show.
        var battery = -1
        for (var k = 0; k < group.length; k++)
            if (group[k].connected && group[k].battery !== undefined && group[k].battery >= 0) battery = group[k].battery
        return {
            mac: main.mac,
            battery: battery,
            macs: group.map(function(g) { return g.mac }),
            name: main.name,
            connected: group.some(function(g) { return g.connected }),
            paired: group.some(function(g) { return g.paired }),
            trusted: group.some(function(g) { return g.trusted })
        }
    })
}

// Text made safe to put between single quotes in a `sh -c` command.
function shellQuote(text) {
    return "'" + String(text).replace(/'/g, "'\\''") + "'"
}
