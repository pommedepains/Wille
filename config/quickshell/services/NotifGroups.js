.pragma library

// Notifications grouped by the application that sent them.
//
// The history is a list of { app, ... } entries, newest first. Two views are built from it:
//   rows()      the history in the Control Center: one block per application, ordered by its
//               newest message, long blocks folded to their latest few.
//   collapse()  the popups: a burst from one application shows its newest messages and a
//               count, instead of a wall of cards.

const FOLDED = 3     // messages a block shows before it is folded
const POPUPS = 2     // cards of one application on screen at the same time

// The name that makes two spellings of one application the same block ("Signal ", "signal").
function appKey(app) {
    const name = String(app === undefined || app === null ? "" : app).trim().toLowerCase()
    return name === "" ? "system" : name
}

// The name shown for it.
function appLabel(app) {
    const name = String(app === undefined || app === null ? "" : app).trim()
    return name === "" ? "System" : name
}

// The Control Center rows. `open` maps appKey to true for the blocks the person unfolded.
// A block of one message has no header: the message already names its application.
//   { kind: "group", id, app, count }
//   { kind: "item",  id, notifIdx }          notifIdx is the place in the history
//   { kind: "more",  id, hidden, open }      folds or unfolds a long block
function rows(history, open, folded) {
    const keep = folded > 0 ? folded : FOLDED
    const unfolded = open || {}
    const order = []
    const blocks = {}
    for (let i = 0; i < history.length; i++) {
        const key = appKey(history[i] && history[i].app)
        if (!blocks[key]) {
            blocks[key] = { id: key, app: appLabel(history[i] && history[i].app), items: [] }
            order.push(key)
        }
        blocks[key].items.push(i)
    }
    const out = []
    for (const key of order) {
        const block = blocks[key]
        const count = block.items.length
        if (count > 1) out.push({ kind: "group", id: key, app: block.app, count: count })
        const shown = count > keep && !unfolded[key] ? keep : count
        for (let k = 0; k < shown; k++) out.push({ kind: "item", id: key, notifIdx: block.items[k] })
        if (count > keep) out.push({ kind: "more", id: key, hidden: count - keep, open: !!unfolded[key] })
    }
    return out
}

// The places in the history that belong to one application.
function indexesOf(history, key) {
    const out = []
    for (let i = 0; i < history.length; i++)
        if (appKey(history[i] && history[i].app) === key) out.push(i)
    return out
}

// For the popups: `apps` are the application names of the cards on screen, oldest first.
// Each application keeps its newest `keep` cards; older ones are hidden and the newest card
// of the application carries their number. Returns one { hidden, extra } per card.
function collapse(apps, keep) {
    const limit = keep > 0 ? keep : POPUPS
    const result = []
    const seen = {}
    for (let i = apps.length - 1; i >= 0; i--) {
        const key = appKey(apps[i])
        seen[key] = (seen[key] || 0) + 1
        result[i] = { hidden: seen[key] > limit, extra: 0, key: key }
    }
    const newest = {}
    for (let i = apps.length - 1; i >= 0; i--) {
        const r = result[i]
        if (r.hidden) { if (newest[r.key] !== undefined) result[newest[r.key]].extra++ }
        else if (newest[r.key] === undefined) newest[r.key] = i
    }
    return result.map(function (r) { return { hidden: r.hidden, extra: r.extra } })
}
