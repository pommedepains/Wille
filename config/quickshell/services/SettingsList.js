.pragma library

// What the settings menu lists: the families on the left, and the setting rows or tools of one
// family on the right, filtered by the search. Pure functions, so they can be tested alone.

// Rows that only matter while another setting has a given value.
const dependent = [
    { key: "bar-text", on: "bar-title", value: "custom" },
    { key: "cursor-name", on: "cursor", value: "custom" },
    { key: "ai-persona-text", on: "ai-persona", value: "custom" },
    // While the assistant is set aside (Assistant: OFF) the rest of its family and its keys are hidden.
    { key: "ai-backend", on: "ai-enabled", value: "on" },
    { key: "ai-model", on: "ai-enabled", value: "on" },
    { key: "ai-endpoint", on: "ai-enabled", value: "on" },
    { key: "ai-actions", on: "ai-enabled", value: "on" },
    { key: "ai-persona", on: "ai-enabled", value: "on" },
    { key: "ai-persona-text", on: "ai-enabled", value: "on" },
    { key: "ai-voice", on: "ai-enabled", value: "on" },
    { key: "ai-mic", on: "ai-enabled", value: "on" },
    { key: "bind-assistant", on: "ai-enabled", value: "on" },
    { key: "bind-assistant-listen", on: "ai-enabled", value: "on" }
]

function words(filter) {
    return String(filter || "").trim().toLowerCase().split(/\s+/).filter(function(w) { return w !== "" })
}

// Every word must appear in the label, the note, the key, the group, the value or its label.
function matches(row, list) {
    if (list.length === 0) return true
    const labels = (row.values || []).map(function(v) { return v.label }).join(" ")
    const text = [row.label, row.note, row.key, row.group, row.current, labels].join(" ").toLowerCase()
    return list.every(function(w) { return text.indexOf(w) >= 0 })
}

function visibleRows(rows) {
    const value = {}
    for (const row of rows) value[row.key] = row.current
    return rows.filter(function(row) {
        for (const d of dependent) if (row.key === d.key && value[d.on] !== d.value) return false
        return true
    })
}

// The families on the left of the menu: the groups of settings in the order they first
// appear, then TOOLS, each with the number of rows it holds. A search keeps only the
// families that have a match, and counts only the matches.
function families(rows, tools, filter) {
    const list = words(filter)
    const order = []
    const count = {}
    for (const row of visibleRows(rows || [])) {
        if (count[row.group] === undefined) { count[row.group] = 0; order.push(row.group) }
        if (matches(row, list)) count[row.group]++
    }
    count["TOOLS"] = (tools || []).filter(function(tool) { return matches(toolRow(tool), list) }).length
    order.push("TOOLS")
    const out = []
    for (const name of order)
        if (list.length === 0 || count[name] > 0) out.push({ name: name, count: count[name] })
    return out
}

function toolRow(tool) {
    return { kind: "tool", key: tool.key, label: tool.label, note: tool.note, cmd: tool.cmd, group: "TOOLS" }
}

// The rows on the right: those of one family (the ones that match, during a search).
function entries(rows, tools, family, filter) {
    const list = words(filter)
    if (family === "TOOLS")
        return (tools || []).map(toolRow).filter(function(row) { return matches(row, list) })
    return visibleRows(rows || []).filter(function(row) {
        return row.group === family && matches(row, list)
    })
}
