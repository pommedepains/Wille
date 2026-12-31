import QtQuick
import QtTest
import "../../../../config/quickshell/components"
import "../../../../config/quickshell/theme"

Item {
    id: scene
    width: 400; height: 200

    CornerKey { id: key; label: "CLEAR"; uiScale: 1 }
    SignalSpy { id: clicks; target: key; signalName: "clicked" }

    TestCase {
        name: "CornerKey"
        when: windowShown

        function init() { clicks.clear(); key.lit = false; key.filled = false; key.label = "CLEAR"; key.uiScale = 1 }

        function test_it_is_a_button_named_by_its_label() {
            compare(key.Accessible.name, "CLEAR")
            compare(key.Accessible.role, Accessible.Button)
            key.label = "MIC"
            compare(key.Accessible.name, "MIC")
        }

        function test_a_click_is_announced_once() {
            mouseClick(key)
            compare(clicks.count, 1)
        }

        function test_it_grows_with_its_label_and_with_the_scale() {
            var narrow = key.width
            key.label = "A MUCH LONGER LABEL"
            verify(key.width > narrow)
            var wide = key.height
            key.uiScale = 2
            compare(key.height, wide * 2)
        }

        function test_lit_and_filled_are_drawn_apart() {
            verify(Qt.colorEqual(key.border.color, Theme.line))            // at rest: the grey rule
            key.lit = true
            verify(Qt.colorEqual(key.border.color, Theme.a1))              // lit: the accent
            key.lit = false
            key.filled = true
            verify(Qt.colorEqual(key.border.color, Theme.a1))
            verify(Qt.colorEqual(key.color, Theme.a1))                     // filled: a solid block
        }
    }
}
