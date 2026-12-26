.pragma library

// What the assistant window does with what scripts/assistant_ctl.py prints, kept apart from the
// window so it can be tested without one.

// One JSON line into an event ({type: ...}), or null for anything else (a warning, a blank line).
function parse(line) {
    if (typeof line !== "string" || line.trim() === "") return null
    try {
        const event = JSON.parse(line)
        return event && typeof event === "object" && typeof event.type === "string" ? event : null
    } catch (error) {
        return null
    }
}

// The line under the title: "LOCAL // LLAMA3.2", or why it cannot answer.
function subtitle(status) {
    if (!status || typeof status !== "object") return "NOT READY"
    if (status.backend === "off") return "OFF // CHOOSE A BACKEND IN SETTINGS"
    const model = String(status.model || "").toUpperCase()
    return String(status.backend).toUpperCase() + " // " + model + (status.actions ? "" : " // CHAT ONLY")
}

// Return in the input: send what is typed; when nothing is typed, answer yes to an action waiting.
function onEnter(text, actionWaiting, busy) {
    if (text.trim() !== "") return busy ? "none" : "send"
    return actionWaiting && !busy ? "confirm" : "none"
}

// Escape in the input: refuse an action waiting; otherwise empty the input. It never closes the
// window: that stays open until the close button or the shortcut.
function onEscape(text, actionWaiting) {
    if (actionWaiting) return "decline"
    return text !== "" ? "clear" : "none"
}

// The precedence shown in the header: PRIORITY while an action asks for a yes, FLASH after an
// error, ROUTINE otherwise.
function precedence(actionWaiting, lastWasError) {
    if (actionWaiting) return "PRIORITY"
    return lastWasError ? "FLASH" : "ROUTINE"
}
