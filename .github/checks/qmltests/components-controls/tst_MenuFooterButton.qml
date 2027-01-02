import QtQuick
import QtTest
import "../../../../config/quickshell/components"
import "../../../../config/quickshell/theme"

Item {
    id: scene
    width: 300; height: 100

    MenuFooterButton { id: button; text: "CLOSE"; reducedMotion: true }
    SignalSpy { id: clicks; target: button; signalName: "clicked" }

    TestCase {
        name: "MenuFooterButton"
        when: windowShown

        function init() { clicks.clear(); button.enabled = true; button.text = "CLOSE" }

        function test_it_is_named_by_its_text() {
            compare(button.Accessible.name, "CLOSE")
            button.text = "BACK"
            compare(button.Accessible.name, "BACK")
        }

        function test_a_click_is_announced_and_a_disabled_button_stays_quiet() {
            mouseClick(button)
            compare(clicks.count, 1)
            button.enabled = false
            mouseClick(button)
            compare(clicks.count, 1)
        }

        function test_the_keyboard_works_once_it_has_the_focus() {
            button.forceActiveFocus()
            verify(button.activeFocus)
            keyClick(Qt.Key_Space)
            compare(clicks.count, 1)
        }

        function test_it_is_never_narrower_than_the_minimum_and_grows_with_its_text() {
            verify(button.implicitWidth >= 88)
            var narrow = button.implicitWidth
            button.text = "A MUCH MUCH LONGER FOOTER LABEL"
            verify(button.implicitWidth > narrow)
            compare(button.implicitHeight, 32)
        }

        function test_the_label_turns_dark_on_the_filled_block_only_when_it_is_active() {
            verify(Qt.colorEqual(button.labelColor, button.interactionActive ? Theme.bg : Theme.muted))
            button.forceActiveFocus()
            verify(button.interactionActive)
            verify(Qt.colorEqual(button.labelColor, Theme.bg))
            tryCompare(button, "fillProgress", 1)
        }
    }
}
