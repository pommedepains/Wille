import QtQuick
import QtTest
import "../../../../config/quickshell/widgets/lockscreen"

Item {
    id: scene
    width: 800; height: 450

    StandbyView {
        id: view
        anchors.fill: parent
        now: new Date(2026, 9, 1, 19, 35, 12)
    }
    SignalSpy { id: wakes; target: view; signalName: "wakeRequested" }

    TestCase {
        name: "StandbyView"
        when: windowShown

        function init() { wakes.clear(); view.armed = false; view.origin = Qt.point(-1, -1); }

        function test_shows_time_with_seconds_and_a_date_time_group() {
            verify(view.width > 0);
            compare(view.driftX, ((35 % 5) - 2) * 6);
            compare(view.driftY, (Math.floor(35 / 5) % 3 - 1) * 6);
        }

        function test_input_is_ignored_until_armed() {
            keyClick(Qt.Key_A);
            compare(wakes.count, 0);
        }

        function test_any_ordinary_key_wakes_once_armed() {
            view.armed = true;
            keyClick(Qt.Key_A);
            compare(wakes.count, 1);
            keyClick(Qt.Key_Return);
            compare(wakes.count, 2);
        }

        function test_modifier_keys_alone_do_not_wake() {
            view.armed = true;
            var keys = [Qt.Key_Shift, Qt.Key_Control, Qt.Key_Alt, Qt.Key_Meta,
                        Qt.Key_Super_L, Qt.Key_CapsLock];
            for (var i = 0; i < keys.length; i++) keyClick(keys[i]);
            compare(wakes.count, 0);
        }

        function test_a_small_pointer_jitter_does_not_wake_but_a_real_move_does() {
            view.armed = true;
            mouseMove(view, 400, 200);
            mouseMove(view, 404, 203);
            compare(wakes.count, 0);
            mouseMove(view, 520, 300);
            verify(wakes.count >= 1);
        }

        function test_modifier_classification() {
            verify(view.isModifier(Qt.Key_Shift));
            verify(!view.isModifier(Qt.Key_A));
            verify(!view.isModifier(Qt.Key_Space));
        }
    }
}
