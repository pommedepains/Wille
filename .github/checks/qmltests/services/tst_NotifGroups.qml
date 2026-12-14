import QtQuick
import QtTest
import "../../../../config/quickshell/services/NotifGroups.js" as NotifGroups

TestCase {
    name: "NotifGroups"

    function hist(apps) {
        var h = []
        for (var i = 0; i < apps.length; i++) h.push({ app: apps[i], summary: "m" + i })
        return h
    }
    function shape(list) {
        return list.map(function (r) {
            return r.kind + ":" + r.id + (r.notifIdx !== undefined ? "#" + r.notifIdx : "")
                + (r.hidden !== undefined ? "+" + r.hidden : "")
        })
    }

    function test_spellings_of_one_application_are_one_block() {
        compare(NotifGroups.appKey(" Signal "), "signal")
        compare(NotifGroups.appKey(""), "system")
        compare(NotifGroups.appKey(undefined), "system")
        compare(NotifGroups.appLabel(""), "System")
        compare(NotifGroups.appLabel(" Signal "), "Signal")
    }
    function test_a_lone_message_has_no_header() {
        compare(JSON.stringify(shape(NotifGroups.rows(hist(["a", "b"]), {}))), JSON.stringify(["item:a#0", "item:b#1"]))
    }
    function test_blocks_follow_their_newest_message() {
        // history is newest first: b, a, b, a  →  b's block comes first
        var out = shape(NotifGroups.rows(hist(["b", "a", "b", "a"]), {}))
        compare(JSON.stringify(out), JSON.stringify(["group:b", "item:b#0", "item:b#2", "group:a", "item:a#1", "item:a#3"]))
    }
    function test_a_long_block_is_folded_and_can_be_opened() {
        var h = hist(["x", "x", "x", "x", "x"])
        var folded = shape(NotifGroups.rows(h, {}))
        compare(JSON.stringify(folded), JSON.stringify(["group:x", "item:x#0", "item:x#1", "item:x#2", "more:x+2"]))
        var open = NotifGroups.rows(h, { x: true })
        compare(open.length, 1 + 5 + 1)
        compare(open[open.length - 1].open, true)
        compare(open[open.length - 1].hidden, 2)
    }
    function test_a_block_of_exactly_the_fold_size_is_not_folded() {
        var out = NotifGroups.rows(hist(["x", "x", "x"]), {})
        compare(out.length, 4)
        compare(out[out.length - 1].kind, "item")
    }
    function test_an_empty_history_is_no_rows() {
        compare(NotifGroups.rows([], {}).length, 0)
        compare(NotifGroups.rows(hist(["a"]), undefined).length, 1)
    }
    function test_the_places_of_an_application() {
        compare(JSON.stringify(NotifGroups.indexesOf(hist(["a", "B", "a", ""]), "a")), JSON.stringify([0, 2]))
        compare(JSON.stringify(NotifGroups.indexesOf(hist(["a", "b", ""]), "system")), JSON.stringify([2]))
    }
    function test_a_burst_of_popups_keeps_the_newest_cards_and_counts_the_rest() {
        // oldest first: five from a, one from b
        var r = NotifGroups.collapse(["a", "a", "a", "b", "a", "a"], 2)
        compare(JSON.stringify(r.map(function (x) { return x.hidden })), JSON.stringify([true, true, true, false, false, false]))
        compare(r[5].extra, 3)       // the newest card of a says "+3"
        compare(r[4].extra, 0)
        compare(r[3].extra, 0)
    }
    function test_popups_of_different_applications_do_not_hide_each_other() {
        var r = NotifGroups.collapse(["a", "b", "c", "a", "b", "c"], 2)
        for (var i = 0; i < r.length; i++) {
            compare(r[i].hidden, false)
            compare(r[i].extra, 0)
        }
    }
    function test_no_popups() {
        compare(NotifGroups.collapse([], 2).length, 0)
    }
}
