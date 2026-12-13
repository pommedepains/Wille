import QtQuick
import QtTest
import "../../../../config/quickshell/widgets/keyboard/KeyboardDetect.js" as Detect

TestCase {
    name: "KeyboardDetect"

    function test_the_a_position_is_qwerty() { compare(Detect.layoutFor(38, 0), "us"); }
    function test_the_q_position_is_azerty() { compare(Detect.layoutFor(24, 0), "fr"); }

    function test_position_wins_over_the_typed_letter() {
        // An AZERTY keyboard under a loaded "fr" layout types "a" from the Q position.
        compare(Detect.layoutFor(24, 0x41), "fr");
        compare(Detect.layoutFor(38, 0x51), "us");
    }

    function test_the_typed_key_is_used_only_without_a_scan_code() {
        compare(Detect.layoutFor(0, 0x41), "us");
        compare(Detect.layoutFor(0, 0x51), "fr");
        compare(Detect.layoutFor(0, 0x5a), "");
    }

    function test_other_keys_say_nothing() {
        compare(Detect.layoutFor(25, 0x57), "");
        compare(Detect.layoutFor(65, 0x20), "");
    }

    function test_names_and_validation() {
        compare(Detect.name("us"), "QWERTY");
        compare(Detect.name("fr"), "AZERTY");
        compare(Detect.name("de"), "");
        verify(Detect.isLayout("us") && Detect.isLayout("fr"));
        verify(!Detect.isLayout("de") && !Detect.isLayout(""));
    }
}
