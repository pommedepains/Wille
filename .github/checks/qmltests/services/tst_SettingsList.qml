import QtQuick
import QtTest
import "../../../../config/quickshell/services/SettingsList.js" as SettingsList

TestCase {
    name: "SettingsList"

    function row(key, group, label, current, note) {
        return { kind: "setting", key: key, group: group, label: label, note: note || "", current: current,
                 values: [{ value: current, label: current.toUpperCase() }], editor: "" }
    }
    readonly property var rows: [
        row("keyboard-layout", "KEYBOARD", "Layout", "us"),
        row("bind-lock", "KEYBOARD", "Lock", "SUPER + L"),
        row("bind-notes", "KEYBOARD", "Quick notes", "SUPER + N"),
        row("volume", "SOUND", "Volume", "50", "Output level"),
        row("bar-title", "BAR", "Bar title", "wille"),
        row("bar-text", "BAR", "Bar text", "WILLE")
    ]
    readonly property var tools: [
        { key: "selftest", label: "RUN SELF CHECK", note: "Test the taskbar, shortcuts and speed", cmd: "x" },
        { key: "backup", label: "BACK UP SETTINGS", note: "Keep a copy", cmd: "y" }
    ]
    function keys(list) { return list.map(function(e) { return e.key }).join(",") }
    function names(list) { return list.map(function(e) { return e.name }).join(",") }
    function counts(list) { return list.map(function(e) { return e.count }).join(",") }

    function test_families_come_in_order_then_tools() {
        const list = SettingsList.families(rows, tools, "")
        compare(names(list), "KEYBOARD,SOUND,BAR,TOOLS")
        compare(counts(list), "3,1,1,2")      // the bar text hides until the title is custom
    }
    function test_a_family_lists_its_own_rows_only() {
        compare(keys(SettingsList.entries(rows, tools, "KEYBOARD", "")), "keyboard-layout,bind-lock,bind-notes")
        compare(keys(SettingsList.entries(rows, tools, "SOUND", "")), "volume")
    }
    function test_a_group_split_in_the_schema_is_still_one_family() {
        const split = [row("a", "ONE", "A", "x"), row("b", "TWO", "B", "x"), row("c", "ONE", "C", "x")]
        compare(names(SettingsList.families(split, [], "")), "ONE,TWO,TOOLS")
        compare(keys(SettingsList.entries(split, [], "ONE", "")), "a,c")
    }
    function test_tools_are_marked_as_tools() {
        const list = SettingsList.entries(rows, tools, "TOOLS", "")
        compare(keys(list), "selftest,backup")
        compare(list[0].kind, "tool")
        compare(list[0].group, "TOOLS")
    }
    function test_the_bar_text_only_shows_for_a_custom_title() {
        verify(keys(SettingsList.entries(rows, tools, "BAR", "")).indexOf("bar-text") < 0)
        const custom = rows.map(function(r) { return r.key === "bar-title" ? row("bar-title", "BAR", "Bar title", "custom") : r })
        compare(keys(SettingsList.entries(custom, tools, "BAR", "")), "bar-title,bar-text")
        compare(SettingsList.families(custom, tools, "")[2].count, 2)
    }
    function test_the_cursor_name_only_shows_for_a_custom_cursor() {
        const base = [row("cursor", "CURSOR", "Cursor", "angular"), row("cursor-name", "CURSOR", "Cursor theme", "x")]
        compare(keys(SettingsList.entries(base, [], "CURSOR", "")), "cursor")
        base[0] = row("cursor", "CURSOR", "Cursor", "custom")
        compare(keys(SettingsList.entries(base, [], "CURSOR", "")), "cursor,cursor-name")
    }
    function test_the_personality_words_only_show_for_a_custom_personality() {
        const base = [row("ai-enabled", "ASSISTANT", "Assistant", "on"), row("ai-persona", "ASSISTANT", "Personality", "wille"),
                      row("ai-persona-text", "ASSISTANT", "Your personality", "x")]
        compare(keys(SettingsList.entries(base, [], "ASSISTANT", "")), "ai-enabled,ai-persona")
        base[1] = row("ai-persona", "ASSISTANT", "Personality", "custom")
        compare(keys(SettingsList.entries(base, [], "ASSISTANT", "")), "ai-enabled,ai-persona,ai-persona-text")
    }
    function test_the_assistant_rows_and_keys_are_hidden_while_it_is_set_aside() {
        const base = [row("ai-enabled", "ASSISTANT", "Assistant", "off"), row("ai-backend", "ASSISTANT", "AI", "local"),
                      row("ai-persona", "ASSISTANT", "Personality", "custom"), row("ai-persona-text", "ASSISTANT", "Your personality", "x"),
                      row("ai-mic", "ASSISTANT", "Voice input", "off"), row("bind-assistant", "KEYBOARD", "Assistant", "SUPER + A")]
        compare(keys(SettingsList.entries(base, [], "ASSISTANT", "")), "ai-enabled")
        compare(keys(SettingsList.entries(base, [], "KEYBOARD", "")), "")
        base[0] = row("ai-enabled", "ASSISTANT", "Assistant", "on")
        compare(keys(SettingsList.entries(base, [], "ASSISTANT", "")), "ai-enabled,ai-backend,ai-persona,ai-persona-text,ai-mic")
    }
    function test_a_search_matches_label_note_key_group_and_value() {
        compare(keys(SettingsList.entries(rows, tools, "KEYBOARD", "quick")), "bind-notes")                    // label
        compare(keys(SettingsList.entries(rows, tools, "SOUND", "output level")), "volume")                    // note
        compare(keys(SettingsList.entries(rows, tools, "KEYBOARD", "keyboard-layout")), "keyboard-layout")     // key
        compare(keys(SettingsList.entries(rows, tools, "SOUND", "sound")), "volume")                           // group
        compare(keys(SettingsList.entries(rows, tools, "KEYBOARD", "super notes")), "bind-notes")              // value and label
    }
    function test_a_search_keeps_only_the_families_with_a_match_and_counts_them() {
        const list = SettingsList.families(rows, tools, "super")
        compare(names(list), "KEYBOARD")
        compare(counts(list), "2")
        compare(names(SettingsList.families(rows, tools, "copy")), "TOOLS")
    }
    function test_case_and_spaces_do_not_matter() {
        compare(keys(SettingsList.entries(rows, tools, "KEYBOARD", "  QUICK   NOTES ")), "bind-notes")
    }
    function test_every_word_must_match() {
        compare(SettingsList.families(rows, tools, "lock notes").length, 0)
        compare(SettingsList.entries(rows, tools, "KEYBOARD", "lock notes").length, 0)
    }
    function test_nothing_matches() {
        compare(SettingsList.families(rows, tools, "zzz").length, 0)
    }
    function test_missing_arguments_do_not_throw() {
        compare(names(SettingsList.families([], [], undefined)), "TOOLS")
        compare(SettingsList.families(null, null, null).length, 1)
        compare(SettingsList.entries(null, null, "KEYBOARD", null).length, 0)
        compare(SettingsList.entries(rows, undefined, "TOOLS", "").length, 0)
    }
}
