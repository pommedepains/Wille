.pragma library

// Trying a setting: it is applied at once, and goes back by itself unless it is kept.
// A "trial" is { key, label, oldValue, newValue, deadline } (deadline in milliseconds).
//
//   var t = Revert.begin(trial, "cursor-size", "Cursor size", "24", "48", 10, Date.now())
//   Revert.remaining(t, Date.now())   // 10, then 9 ... 0
//   Revert.expired(t, Date.now())     // true once the time is up
//
// Only the settings you can lose your way with are tried this way (the cursor, where the dock is,
// motion); text and shortcut settings are saved as before. The color scheme is not: DARK and LIGHT
// are both readable, and a choice that went back by itself after ten seconds looked like a bug.

var TRIED = ["color-depth", "screens", "screens-main", "screens-hdr", "screens-vrr", "screens-best", "screens-scale", "motion", "cursor", "cursor-name", "cursor-size", "dock-edge", "dock-mode"]
var SECONDS = 10

// True when a change to this key, applied "now", is tried first.
function eligible(key, applies) {
    return TRIED.indexOf(key) >= 0 && applies === "now"
}

// A new trial. When another change of the same setting is still on trial, the value to go
// back to stays the first one, so changing a value twice and reverting returns to the start.
function begin(current, key, label, oldValue, newValue, seconds, now) {
    var back = (current && current.key === key) ? current.oldValue : oldValue
    return { key: key, label: label, oldValue: back, newValue: newValue,
             deadline: now + (seconds || SECONDS) * 1000 }
}

// Whole seconds left, never below zero.
function remaining(trial, now) {
    if (!trial) return 0
    return Math.max(0, Math.ceil((trial.deadline - now) / 1000))
}

function expired(trial, now) {
    return !!trial && now >= trial.deadline
}

// What the footer says, with the whole seconds left.
function message(trial, left) {
    if (!trial) return ""
    return "KEEP " + trial.label.toUpperCase() + "?  GOES BACK IN " + left + " S"
}

// Changing something else while a trial is open: that trial is kept, as if confirmed. Returns true
// when a different setting is on trial.
function replaces(current, key) {
    return !!current && current.key !== key
}
