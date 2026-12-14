.pragma library

// What the locked screen says about the world outside, without opening anything:
// how many messages arrived since it locked (never their content), and what is playing.

// received: the daemon's running total now; baseline: the total when the lock started.
function held(received, baseline) {
    const n = Math.floor(Number(received)) - Math.floor(Number(baseline))
    return isFinite(n) && n > 0 ? n : 0
}

function heldLabel(n) {
    if (!(n > 0)) return ""
    return n + (n === 1 ? " MESSAGE" : " MESSAGES") + " HELD"
}

// The player to show: one that is playing, else the first that has a title.
function pick(players) {
    let fallback = null
    for (let i = 0; i < (players ? players.length : 0); i++) {
        const p = players[i]
        if (!p) continue
        if (p.isPlaying) return p
        if (!fallback && String(p.trackTitle || "").trim() !== "") fallback = p
    }
    return fallback
}

// "PLAYING // ARTIST - TITLE", or "" when nothing is worth showing.
function trackLine(player) {
    if (!player) return ""
    const title = String(player.trackTitle || "").trim()
    if (title === "") return ""
    const artist = String(player.trackArtist || "").trim()
    const state = player.isPlaying ? "PLAYING" : "PAUSED"
    return state + " // " + (artist !== "" ? artist + " - " : "") + title
}
