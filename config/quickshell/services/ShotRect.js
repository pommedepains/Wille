.pragma library

// The arithmetic of the screenshot selection (widgets/ShotSelect.qml), kept apart so that it can
// be tested. Lengths are in the overlay's own pixels until physical() turns them into the pixels
// of the picture.

var MIN_SIZE = 4

// The rectangle between two corners, whatever the direction of the drag.
function rect(ax, ay, bx, by) {
    return { x: Math.min(ax, bx), y: Math.min(ay, by), w: Math.abs(bx - ax), h: Math.abs(by - ay) }
}

// The part of the rectangle that is inside a width x height area.
function clamp(r, width, height) {
    var x0 = Math.max(0, Math.min(width, r.x))
    var y0 = Math.max(0, Math.min(height, r.y))
    var x1 = Math.max(0, Math.min(width, r.x + r.w))
    var y1 = Math.max(0, Math.min(height, r.y + r.h))
    return { x: x0, y: y0, w: x1 - x0, h: y1 - y0 }
}

// Big enough to be a selection and not a click.
function usable(r) {
    return !!r && r.w >= MIN_SIZE && r.h >= MIN_SIZE
}

// The same rectangle in the pixels of the picture, where `factor` is picture pixels per overlay
// pixel (2 on a screen scaled 200 %). Edges are rounded, so neighbouring selections never overlap.
function physical(r, factor) {
    var x0 = Math.round(r.x * factor)
    var y0 = Math.round(r.y * factor)
    var x1 = Math.round((r.x + r.w) * factor)
    var y1 = Math.round((r.y + r.h) * factor)
    return { x: x0, y: y0, w: x1 - x0, h: y1 - y0 }
}

function pad(n, width) {
    var s = String(Math.round(n))
    while (s.length < width) s = " " + s
    return s
}

// The small label that follows the cursor: its position, or the size of the selection.
function label(cursorX, cursorY, r) {
    if (r && r.w > 0 && r.h > 0) return "W " + pad(r.w, 4) + "  H " + pad(r.h, 4)
    return "X " + pad(cursorX, 4) + "  Y " + pad(cursorY, 4)
}

// REGION keeps a picture; TEXT reads the text in it.
function nextMode(mode) {
    return mode === "text" ? "region" : "text"
}

function modeTitle(mode) {
    return mode === "text" ? "TEXT" : "REGION"
}

// Where the label goes: beside the cursor, and on the other side when it would leave the screen.
function labelPosition(cursorX, cursorY, labelW, labelH, width, height, gap) {
    var x = cursorX + gap
    var y = cursorY + gap
    if (x + labelW > width) x = cursorX - gap - labelW
    if (y + labelH > height) y = cursorY - gap - labelH
    return { x: Math.max(0, x), y: Math.max(0, y) }
}
