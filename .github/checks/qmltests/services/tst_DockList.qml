import QtQuick
import QtTest
import "../../../../config/quickshell/services/DockList.js" as DockList

TestCase {
    name: "DockList"

    function parse(list) { return DockList.parse(JSON.stringify(list)) }

    function test_a_minimized_window_keeps_its_address_and_gets_a_key() {
        var r = parse([{ address: "0xa1", app: "Kitty", title: "~" }])
        compare(r.length, 1)
        compare(r[0].kind, "window")
        compare(r[0].key, "win:0xa1")
        compare(r[0].address, "0xa1")
        compare(r[0].app, "Kitty")
        compare(r[0].state, "away")
    }
    function test_the_class_names_a_window_that_has_no_app_name() {
        compare(parse([{ address: "0x1", class: "mpv" }])[0].app, "mpv")
        compare(parse([{ address: "0x1" }])[0].app, "Window")
    }
    function test_a_kept_application_with_no_window_is_kept() {
        var r = parse([{ kind: "pinned", key: "pin:firefox", address: "", app: "Firefox", state: "closed", count: 0 }])
        compare(r.length, 1)
        compare(r[0].kind, "pinned")
        compare(r[0].address, "")
        compare(r[0].state, "closed")
    }
    function test_a_kept_application_needs_a_key() {
        compare(parse([{ kind: "pinned", address: "0x1", app: "X", state: "open" }]).length, 0)
        compare(parse([{ kind: "pinned", key: "", app: "X" }]).length, 0)
        compare(parse([{ kind: "pinned", key: 5, app: "X" }]).length, 0)
    }
    function test_a_window_needs_an_address() {
        compare(parse([{ app: "X" }]).length, 0)
        compare(parse([{ address: "", app: "X" }]).length, 0)
        compare(parse([{ address: 7, app: "X" }]).length, 0)
    }
    function test_an_unknown_state_means_minimized() {
        compare(parse([{ kind: "pinned", key: "pin:a", app: "A", state: "sleeping" }])[0].state, "away")
        compare(parse([{ kind: "pinned", key: "pin:a", app: "A" }])[0].state, "away")
        compare(parse([{ address: "0x1", state: "closed" }])[0].state, "away")     // a plain window is never "closed"
    }
    function test_the_three_states_pass() {
        var r = parse([{ kind: "pinned", key: "pin:a", state: "open" }, { kind: "pinned", key: "pin:b", state: "away" },
                       { kind: "pinned", key: "pin:c", state: "closed" }])
        compare(r.map(function(t) { return t.state }).join(","), "open,away,closed")
    }
    function test_the_count_is_a_whole_positive_number() {
        compare(parse([{ kind: "pinned", key: "pin:a", count: 3 }])[0].count, 3)
        compare(parse([{ kind: "pinned", key: "pin:a", count: 2.9 }])[0].count, 2)
        compare(parse([{ kind: "pinned", key: "pin:a", count: -4 }])[0].count, 0)
        compare(parse([{ kind: "pinned", key: "pin:a", count: "many" }])[0].count, 0)
    }
    function test_order_is_kept_and_repeats_are_dropped() {
        var r = parse([{ address: "0x2" }, { kind: "pinned", key: "pin:a" }, { address: "0x2" }, { address: "0x1" }])
        compare(r.map(function(t) { return t.key }).join(","), "win:0x2,pin:a,win:0x1")
    }
    function test_junk_entries_are_skipped_not_fatal() {
        var r = parse([null, 4, "x", [], { address: "0x1" }])
        compare(r.length, 1)
    }
    function test_text_that_is_not_a_list_is_refused() {
        compare(DockList.parse("not json"), null)
        compare(DockList.parse(""), null)
        compare(DockList.parse("{\"address\": \"0x1\"}"), null)
        compare(DockList.parse("null"), null)
    }
    function test_an_empty_list_is_an_empty_list() {
        compare(DockList.parse("[]").length, 0)
    }
    function test_titles_are_text() {
        compare(parse([{ address: "0x1", title: 42 }])[0].title, "42")
        compare(parse([{ address: "0x1" }])[0].title, "")
    }
}
