import QtQuick
import QtTest
import "../../../../config/quickshell/services/AssistantEvents.js" as Events

TestCase {
    name: "AssistantEvents"

    function test_a_json_line_is_an_event() {
        const e = Events.parse('{"type":"text","text":"Hello"}')
        compare(e.type, "text")
        compare(e.text, "Hello")
    }
    function test_anything_else_is_ignored() {
        compare(Events.parse(""), null)
        compare(Events.parse("   "), null)
        compare(Events.parse("warning: something"), null)
        compare(Events.parse("[1,2]"), null)
        compare(Events.parse('{"text":"no type"}'), null)
        compare(Events.parse(undefined), null)
    }
    function test_the_subtitle_says_what_answers() {
        compare(Events.subtitle({ backend: "local", model: "llama3.2", actions: true }), "LOCAL // LLAMA3.2")
        compare(Events.subtitle({ backend: "api", model: "claude-sonnet-5-5", actions: false }),
                "API // CLAUDE-SONNET-5-5 // CHAT ONLY")
        compare(Events.subtitle({ backend: "off", model: "x", actions: true }), "OFF // CHOOSE A BACKEND IN SETTINGS")
        compare(Events.subtitle(null), "NOT READY")
    }
    function test_enter_sends_text_or_confirms_an_action() {
        compare(Events.onEnter("hello", false, false), "send")
        compare(Events.onEnter("hello", true, false), "send")
        compare(Events.onEnter("hello", false, true), "none")
        compare(Events.onEnter("", true, false), "confirm")
        compare(Events.onEnter("  ", true, false), "confirm")
        compare(Events.onEnter("", false, false), "none")
        compare(Events.onEnter("", true, true), "none")
    }
    function test_escape_declines_or_clears_and_never_closes() {
        compare(Events.onEscape("abc", true), "decline")
        compare(Events.onEscape("abc", false), "clear")
        compare(Events.onEscape("", false), "none")
    }
    function test_precedence() {
        compare(Events.precedence(true, true), "PRIORITY")
        compare(Events.precedence(false, true), "FLASH")
        compare(Events.precedence(false, false), "ROUTINE")
    }
}
