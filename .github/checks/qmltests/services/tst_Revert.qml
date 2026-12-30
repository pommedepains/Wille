import QtQuick
import QtTest
import "../../../../config/quickshell/services/Revert.js" as Revert

TestCase {
    name: "Revert"

    function test_only_the_settings_you_can_lose_your_way_with_are_tried() {
        compare(Revert.eligible("cursor-size", "now"), true)
        compare(Revert.eligible("color-scheme", "now"), false)     // kept at once: it never goes back by itself
        compare(Revert.eligible("dock-edge", "now"), true)
        compare(Revert.eligible("screens", "now"), true)
        compare(Revert.eligible("screens-main", "now"), true)
        compare(Revert.eligible("screens-hdr", "now"), true)
        compare(Revert.eligible("screens-vrr", "now"), true)
        compare(Revert.eligible("screens-best", "now"), true)
        compare(Revert.eligible("screens-scale", "now"), true)
        compare(Revert.eligible("color-depth", "now"), true)      // a screen that cannot show 10 bits goes black: the net stays
        compare(Revert.eligible("bar-title", "now"), false)
        compare(Revert.eligible("bind-files", "now"), false)
    }
    function test_a_setting_that_needs_a_restart_is_not_tried() {
        compare(Revert.eligible("cursor-size", "restart"), false)
        compare(Revert.eligible("color-scheme", "lock"), false)
    }
    function test_a_trial_remembers_where_to_go_back_to() {
        var t = Revert.begin(null, "cursor-size", "Cursor size", "24", "48", 10, 1000)
        compare(t.oldValue, "24")
        compare(t.newValue, "48")
        compare(t.deadline, 11000)
    }
    function test_changing_the_same_setting_again_keeps_the_first_value_to_go_back_to() {
        var first = Revert.begin(null, "cursor-size", "Cursor size", "24", "32", 10, 0)
        var second = Revert.begin(first, "cursor-size", "Cursor size", "32", "48", 10, 4000)
        compare(second.oldValue, "24")
        compare(second.newValue, "48")
        compare(second.deadline, 14000)
    }
    function test_another_setting_starts_from_its_own_value() {
        var first = Revert.begin(null, "cursor-size", "Cursor size", "24", "32", 10, 0)
        var other = Revert.begin(first, "motion", "Motion", "full", "reduced", 10, 0)
        compare(other.oldValue, "full")
        compare(Revert.replaces(first, "motion"), true)
        compare(Revert.replaces(first, "cursor-size"), false)
        compare(Revert.replaces(null, "motion"), false)
    }
    function test_the_seconds_count_down_and_stop_at_zero() {
        var t = Revert.begin(null, "motion", "Motion", "full", "reduced", 10, 0)
        compare(Revert.remaining(t, 0), 10)
        compare(Revert.remaining(t, 1), 10)
        compare(Revert.remaining(t, 1001), 9)
        compare(Revert.remaining(t, 9500), 1)
        compare(Revert.remaining(t, 10000), 0)
        compare(Revert.remaining(t, 99999), 0)
        compare(Revert.remaining(null, 0), 0)
    }
    function test_the_trial_expires_exactly_at_its_deadline() {
        var t = Revert.begin(null, "motion", "Motion", "full", "reduced", 10, 0)
        compare(Revert.expired(t, 9999), false)
        compare(Revert.expired(t, 10000), true)
        compare(Revert.expired(null, 10000), false)
    }
    function test_the_footer_names_the_setting_and_the_time() {
        var t = Revert.begin(null, "cursor-size", "Cursor size", "24", "32", 10, 0)
        compare(Revert.message(t, 7), "KEEP CURSOR SIZE?  GOES BACK IN 7 S")
        compare(Revert.message(null, 7), "")
    }
}
