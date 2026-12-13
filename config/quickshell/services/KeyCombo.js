.pragma library

// Key combinations for the shortcut settings: turn a key press into Hyprland's text
// ("SUPER + SHIFT + H"), and find two actions that would share the same keys.
// Qt key codes are written as numbers so this works in a library without the Qt object.

var SHIFT = 0x02000000, CTRL = 0x04000000, ALT = 0x08000000, META = 0x10000000

var NAMED = {
    0x20: "space", 0x01000001: "Tab", 0x01000003: "BackSpace", 0x01000004: "Return",
    0x01000005: "Return", 0x01000006: "Insert", 0x01000007: "Delete", 0x01000009: "Print",
    0x01000010: "Home", 0x01000011: "End", 0x01000012: "Left", 0x01000013: "Up",
    0x01000014: "Right", 0x01000015: "Down", 0x01000016: "Prior", 0x01000017: "Next",
    0x27: "apostrophe", 0x2c: "comma", 0x2d: "minus", 0x2e: "period", 0x2f: "slash",
    0x3b: "semicolon", 0x3d: "equal", 0x5b: "bracketleft", 0x5c: "backslash",
    0x5d: "bracketright", 0x60: "grave",
    // Shifted symbols: the key itself, as Hyprland names it.
    0x21: "1", 0x40: "2", 0x23: "3", 0x24: "4", 0x25: "5", 0x5e: "6", 0x26: "7", 0x2a: "8",
    0x28: "9", 0x29: "0", 0x5f: "minus", 0x2b: "equal", 0x7b: "bracketleft",
    0x7d: "bracketright", 0x7c: "backslash", 0x3a: "semicolon", 0x22: "apostrophe",
    0x3c: "comma", 0x3e: "period", 0x3f: "slash", 0x7e: "grave"
}
var MODIFIER_KEYS = [0x01000020, 0x01000021, 0x01000022, 0x01000023, 0x01000053, 0x01000054,
                     0x01001103, 0x01000025]

// The modifiers held, in a fixed order.
function modifierWords(modifiers) {
    var words = []
    if (modifiers & META) words.push("SUPER")
    if (modifiers & CTRL) words.push("CTRL")
    if (modifiers & ALT) words.push("ALT")
    if (modifiers & SHIFT) words.push("SHIFT")
    return words
}

function keyName(key) {
    if (key >= 0x41 && key <= 0x5a) return String.fromCharCode(key)          // letters
    if (key >= 0x30 && key <= 0x39) return String.fromCharCode(key)          // digits
    if (key >= 0x01000030 && key <= 0x0100003b) return "F" + (key - 0x01000030 + 1)
    return NAMED[key] || ""
}

// One key press -> { state, text, reason }.
//   pending: only modifiers so far (text shows them)   cancel: Escape alone
//   refused: not usable (reason says why)               combo: text is the result
function fromEvent(key, modifiers) {
    if (MODIFIER_KEYS.indexOf(key) >= 0) {
        var held = modifierWords(modifiers)
        return { state: "pending", text: held.length ? held.join(" + ") + " + ..." : "", reason: "" }
    }
    var mods = modifierWords(modifiers)
    if (key === 0x01000000 && mods.length === 0) return { state: "cancel", text: "", reason: "" }
    var name = keyName(key)
    if (name === "") return { state: "refused", text: "", reason: "THAT KEY HAS NO NAME FOR HYPRLAND" }
    var special = key >= 0x01000000      // function keys, arrows, Print ...
    if (mods.length === 0 && !special)
        return { state: "refused", text: "", reason: "ADD SUPER, CTRL OR ALT" }
    // Shift alone with a letter would block capitals.
    if (mods.length === 1 && mods[0] === "SHIFT" && !special)
        return { state: "refused", text: "", reason: "SHIFT ALONE IS NOT ENOUGH" }
    mods.push(name)
    return { state: "combo", text: mods.join(" + "), reason: "" }
}

// The same keys, however they are written: "super+shift+h" and "SUPER + SHIFT + H".
function normalize(value) {
    var parts = String(value).split("+").map(function(p) { return p.trim().toUpperCase() })
    var key = parts.pop()
    var alias = { CONTROL: "CTRL", MOD4: "SUPER", META: "SUPER" }
    var mods = parts.map(function(m) { return alias[m] || m }).sort()
    return mods.concat([key]).join("+")
}

// The row (not `ownKey`) that already uses these keys, or null.
function conflict(rows, ownKey, text) {
    var wanted = normalize(text)
    for (var i = 0; i < rows.length; i++) {
        var r = rows[i]
        if (r.key !== ownKey && String(r.key).indexOf("bind-") === 0 && normalize(r.current) === wanted)
            return r
    }
    return null
}
