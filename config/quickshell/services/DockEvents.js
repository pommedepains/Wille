.pragma library

// Which Hyprland events can change what the taskbar shows. A window that opens, closes or moves
// (minimizing is a move to the hidden workspace) changes the tiles; focus, titles, workspaces
// and the many other events do not, so they cost nothing.
const relevant = ["openwindow", "closewindow", "movewindow", "movewindowv2"]

function changesTiles(name) {
    return relevant.indexOf(String(name)) >= 0
}
