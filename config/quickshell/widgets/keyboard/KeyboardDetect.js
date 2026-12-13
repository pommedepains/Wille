.pragma library

// Which physical keyboard is this? One question settles AZERTY against QWERTY:
// "press the key labelled A". On a QWERTY keyboard that key sits where QWERTY
// has its A; on an AZERTY keyboard it sits where QWERTY has its Q.
//
// The answer comes from the key's position (its xkb keycode, the evdev code
// plus 8), not from the letter it typed, so it does not depend on which layout
// the compositor currently has loaded.

var POSITION_Q = 24;   // evdev KEY_Q (16) + 8
var POSITION_A = 38;   // evdev KEY_A (30) + 8
var KEY_A = 0x41;      // Qt.Key_A
var KEY_Q = 0x51;      // Qt.Key_Q

// Returns "us" (QWERTY), "fr" (AZERTY) or "" when the key says nothing.
// scanCode is the native scan code; it is 0 where the platform does not report
// one, in which case the typed key is used and the "us" layout is assumed.
function layoutFor(scanCode, key) {
    if (scanCode === POSITION_A) return "us";
    if (scanCode === POSITION_Q) return "fr";
    if (!scanCode) {
        if (key === KEY_A) return "us";
        if (key === KEY_Q) return "fr";
    }
    return "";
}

function name(layout) {
    return layout === "fr" ? "AZERTY" : layout === "us" ? "QWERTY" : "";
}

function isLayout(value) {
    return value === "us" || value === "fr";
}
