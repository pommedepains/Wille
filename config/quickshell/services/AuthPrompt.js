.pragma library

// The window that asks for a password (a polkit agent) opens under the panels that hold the
// keyboard, so it can neither be typed in nor clicked. When one opens, the panels step aside.
// "openwindow>>ADDRESS,WORKSPACE,CLASS,TITLE": the class is what tells it apart.
const classes = /polkit|hyprpolkitagent|policykit|authentication-agent/i

// {address: "0x…"} for an authentication window opening, else null.
function opening(name, data) {
    if (name !== "openwindow") return null
    const parts = String(data).split(",")
    if (parts.length < 4) return null
    if (!/^[0-9a-fA-F]+$/.test(parts[0]) || !classes.test(parts[2])) return null
    return { address: "0x" + parts[0] }
}
