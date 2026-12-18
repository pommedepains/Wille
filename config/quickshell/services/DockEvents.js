.pragma library

// Which Hyprland events can change what the taskbar shows. A window that opens, closes or moves
// (minimizing is a move to the hidden workspace) changes the tiles; focus, titles, workspaces
// and the many other events do not, so they cost nothing.
const relevant = ["openwindow", "closewindow", "movewindow", "movewindowv2"]

function changesTiles(name) {
    return relevant.indexOf(String(name)) >= 0
}

// A window's own minimize button (or a taskbar asking) is an event: "minimized>>ADDRESS,1" to put
// the window away, ",0" to bring it back. Older Hyprland versions call it "minimize". The address
// comes without the 0x that dock.py wants. Anything that does not read exactly so is ignored.
function minimizeRequest(name, data) {
    if (name !== "minimized" && name !== "minimize") return null
    const parts = String(data).split(",")
    if (parts.length !== 2) return null
    const raw = parts[0].trim()
    const state = parts[1].trim()
    if (!/^(0x)?[0-9a-fA-F]+$/.test(raw) || (state !== "0" && state !== "1")) return null
    return { address: raw.indexOf("0x") === 0 ? raw : "0x" + raw, minimize: state === "1" }
}
