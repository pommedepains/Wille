.pragma library

// What dock.py list prints, made safe for the taskbar: an array of tiles, or null when the text
// is not a list at all. A tile is a minimized window ({ kind: "window", address }) or a kept
// application ({ kind: "pinned", key, state }) that may have no window (address "").
function parse(text) {
    let data
    try {
        data = JSON.parse(text)
    } catch (e) {
        return null
    }
    if (!Array.isArray(data)) return null
    const seen = {}
    const clean = []
    for (const w of data) {
        if (!w || typeof w !== "object") continue
        const kept = w.kind === "pinned"
        if (kept ? (typeof w.key !== "string" || w.key === "")
                 : (typeof w.address !== "string" || w.address === "")) continue
        const key = kept ? w.key : (typeof w.key === "string" && w.key !== "" ? w.key : "win:" + w.address)
        if (seen[key]) continue
        seen[key] = true
        clean.push({
            kind: kept ? "pinned" : "window",
            key: key,
            address: typeof w.address === "string" ? w.address : "",
            app: String(w.app || w.class || "Window"),
            title: String(w.title || ""),
            state: kept && ["open", "away", "closed"].indexOf(w.state) >= 0 ? w.state : "away",
            count: typeof w.count === "number" && w.count > 0 ? Math.floor(w.count) : 0
        })
    }
    return clean
}
