.pragma library

// Search and ranking for the SUPER menu. The apps come from apps.py with their
// searchable text already lower-cased and stripped of accents (nameF, genericF,
// keywordsF, commentF, idF) and a "frecency" (how often and how recently they were
// started). Every word typed must match something; the better the match, the higher
// the app, and among equal matches the ones you use most come first.

var ACCENTS = {
    "\u00e0": "a", "\u00e1": "a", "\u00e2": "a", "\u00e4": "a", "\u00e3": "a", "\u00e5": "a", "\u00e7": "c",
    "\u00e8": "e", "\u00e9": "e", "\u00ea": "e", "\u00eb": "e", "\u00ec": "i", "\u00ed": "i", "\u00ee": "i", "\u00ef": "i",
    "\u00f1": "n", "\u00f2": "o", "\u00f3": "o", "\u00f4": "o", "\u00f6": "o", "\u00f5": "o", "\u00f8": "o",
    "\u00f9": "u", "\u00fa": "u", "\u00fb": "u", "\u00fc": "u", "\u00fd": "y", "\u00ff": "y", "\u0153": "oe", "\u00e6": "ae"
}

function fold(text) {
    var lower = String(text).toLowerCase()
    var out = ""
    for (var i = 0; i < lower.length; i++) {
        var c = lower.charAt(i)
        out += ACCENTS[c] !== undefined ? ACCENTS[c] : c
    }
    return out
}

function tokens(query) {
    var folded = fold(query).trim()
    return folded === "" ? [] : folded.split(/\s+/)
}

function isBoundary(text, at) {
    if (at === 0) return true
    return " -_./:()".indexOf(text.charAt(at - 1)) >= 0
}

// 0 when TOKEN is not found in TEXT as a word start, a substring or an ordered
// sequence of letters; otherwise a score out of 600 (start of text) down to 40.
function matchText(text, token) {
    if (text === "" || token === "") return 0
    var at = text.indexOf(token)
    if (at === 0) return 600
    var best = 0
    var from = 0
    while (at >= 0) {
        if (isBoundary(text, at)) { best = 450; break }
        best = 300
        from = at + 1
        at = text.indexOf(token, from)
    }
    if (best > 0) return best
    // Initials of the words ("vsc" for "visual studio code").
    var initials = ""
    var words = text.split(/[\s\-_.]+/)
    for (var w = 0; w < words.length; w++) if (words[w] !== "") initials += words[w].charAt(0)
    if (token.length >= 2 && initials.indexOf(token) === 0) return 400
    // Letters in order, not too spread out ("ffx" for "firefox").
    if (token.length >= 3) {
        var pos = -1
        var first = -1
        for (var k = 0; k < token.length; k++) {
            pos = text.indexOf(token.charAt(k), pos + 1)
            if (pos < 0) return 0
            if (k === 0) first = pos
        }
        var span = pos - first + 1
        if (span <= token.length * 2 + 2) return Math.max(40, 150 - (span - token.length) * 12)
    }
    return 0
}

// The score of one token against an app: the best field, weighted.
function matchToken(app, token) {
    var name = matchText(app.nameF || "", token)
    var generic = Math.floor(matchText(app.genericF || "", token) * 0.5)
    var keywords = Math.floor(matchText(app.keywordsF || "", token) * 0.4)
    var id = Math.floor(matchText(app.idF || "", token) * 0.3)
    var comment = (app.commentF || "").indexOf(token) >= 0 ? 40 : 0
    return Math.max(name, generic, keywords, id, comment)
}

// The score of an app for the typed words, or -1 when one of them matches nothing.
function score(app, words, whole) {
    var total = 0
    for (var i = 0; i < words.length; i++) {
        var s = matchToken(app, words[i])
        if (s <= 0) return -1
        total += s
    }
    if ((app.nameF || "") === whole) total += 1000
    return total
}

function frecencyBonus(app) {
    return Math.min(40, (app.frecency || 0) * 6)
}

function byName(a, b) {
    var x = a.nameF || "", y = b.nameF || ""
    return x < y ? -1 : (x > y ? 1 : 0)
}

// How many applications the RECENT list shows.
var RECENT_LIMIT = 12

function isPinned(app) { return app.pinned !== undefined && app.pinned >= 0 }

// APPS filtered by CATEGORY and by QUERY, best first. CATEGORY is "all", a menu
// category, or one of the three personal lists: "pinned" (in the order you pinned
// them), "recent" (the last ones started, newest first) and "hidden" (the only place a
// hidden application shows; it is left out of everything else). Without a query the
// pinned applications come first, then the most used, then alphabetical.
function rank(apps, query, category) {
    var words = tokens(query)
    var whole = words.join(" ")
    var scored = []
    for (var i = 0; i < apps.length; i++) {
        var app = apps[i]
        if (category === "hidden") {
            if (!app.hidden) continue
        } else {
            if (app.hidden) continue
            if (category === "pinned" && !isPinned(app)) continue
            if (category === "recent" && !(app.last > 0)) continue
            if (category && category !== "all" && category !== "pinned" && category !== "recent"
                && app.cat !== category) continue
        }
        if (words.length === 0) {
            scored.push({ app: app, score: 0, use: app.frecency || 0 })
            continue
        }
        var s = score(app, words, whole)
        if (s < 0) continue
        scored.push({ app: app, score: s + frecencyBonus(app), use: app.frecency || 0 })
    }
    scored.sort(function(a, b) {
        if (category === "recent" && a.app.last !== b.app.last) return b.app.last - a.app.last
        if (words.length === 0 || category === "pinned") {
            var pa = isPinned(a.app), pb = isPinned(b.app)
            if (pa !== pb) return pa ? -1 : 1
            if (pa && a.app.pinned !== b.app.pinned) return a.app.pinned - b.app.pinned
        }
        if (b.score !== a.score) return b.score - a.score
        if (b.use !== a.use) return b.use - a.use
        return byName(a.app, b.app)
    })
    var result = []
    for (var j = 0; j < scored.length; j++) result.push(scored[j].app)
    if (category === "recent") result = result.slice(0, RECENT_LIMIT)
    return result
}
