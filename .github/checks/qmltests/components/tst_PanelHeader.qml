import QtQuick
import QtTest
import "../../../../config/quickshell/components"
import "../../../../config/quickshell/theme"

Item {
    id: scene
    width: 600; height: 200

    PanelHeader { id: header; title: "SETTINGS"; subtitle: "SHELL CONFIGURATION"; width: 500 }

    TestCase {
        name: "PanelHeader"
        when: windowShown

        function init() { header.precedence = "ROUTINE"; header.uiScale = 1; header.rule = true; header.subtitle = "SHELL CONFIGURATION" }

        function test_the_precedence_tints_the_header_like_a_signal() {
            verify(Qt.colorEqual(header.tint, Theme.precedenceColor("ROUTINE")))
            header.precedence = "PRIORITY"
            verify(Qt.colorEqual(header.tint, Theme.precedenceColor("PRIORITY")))
            header.precedence = "FLASH"
            verify(Qt.colorEqual(header.tint, Theme.precedenceColor("FLASH")))
            verify(!Qt.colorEqual(Theme.precedenceColor("FLASH"), Theme.precedenceColor("ROUTINE")))
        }

        function test_the_size_follows_the_scale() {
            var width = header.implicitWidth
            var height = header.implicitHeight
            header.uiScale = 2
            compare(header.implicitWidth, width * 2)
            compare(header.implicitHeight, height * 2)
            compare(header.margin, 48)
        }

        function test_the_precedence_tag_sits_after_the_title() {
            var tag = findChild(header, "precedenceTag")
            verify(tag !== null)
            verify(tag.x > header.margin)
        }
    }
}
