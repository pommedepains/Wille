import QtQuick
import QtTest
import "../../../../config/quickshell/services/KeyCombo.js" as KeyCombo

TestCase {
    name: "KeyCombo"

    readonly property int meta: Qt.MetaModifier
    readonly property int ctrl: Qt.ControlModifier
    readonly property int alt: Qt.AltModifier
    readonly property int shift: Qt.ShiftModifier

    function combo(key, mods) { return KeyCombo.fromEvent(key, mods) }

    function test_super_plus_letter() {
        const r = combo(Qt.Key_H, meta)
        compare(r.state, "combo")
        compare(r.text, "SUPER + H")
    }
    function test_modifiers_come_in_a_fixed_order() {
        compare(combo(Qt.Key_H, shift | meta | ctrl).text, "SUPER + CTRL + SHIFT + H")
        compare(combo(Qt.Key_Tab, alt).text, "ALT + Tab")
    }
    function test_holding_only_modifiers_is_pending() {
        const r = combo(Qt.Key_Meta, meta)
        compare(r.state, "pending")
        compare(r.text, "SUPER + ...")
        compare(combo(Qt.Key_Shift, shift | meta).text, "SUPER + SHIFT + ...")
    }
    function test_escape_alone_cancels_but_with_a_modifier_it_is_a_key() {
        compare(combo(Qt.Key_Escape, 0).state, "cancel")
        compare(combo(Qt.Key_Escape, meta).text, "")        // no name: refused below
    }
    function test_a_bare_letter_is_refused() {
        compare(combo(Qt.Key_A, 0).state, "refused")
        compare(combo(Qt.Key_A, shift).state, "refused")
        compare(combo(Qt.Key_5, 0).state, "refused")
    }
    function test_function_and_special_keys_may_stand_alone() {
        compare(combo(Qt.Key_F5, 0).text, "F5")
        compare(combo(Qt.Key_Print, 0).text, "Print")
        compare(combo(Qt.Key_Left, ctrl).text, "CTRL + Left")
        compare(combo(Qt.Key_F12, meta).text, "SUPER + F12")
    }
    function test_punctuation_uses_hyprland_names() {
        compare(combo(Qt.Key_Minus, meta).text, "SUPER + minus")
        compare(combo(Qt.Key_Equal, meta).text, "SUPER + equal")
        compare(combo(Qt.Key_Space, meta).text, "SUPER + space")
        compare(combo(Qt.Key_Return, meta | shift).text, "SUPER + SHIFT + Return")
        // Shift + 1 arrives as "!": the key is still 1.
        compare(combo(Qt.Key_Exclam, meta | shift).text, "SUPER + SHIFT + 1")
    }
    function test_normalize_ignores_case_spacing_order_and_aliases() {
        compare(KeyCombo.normalize("super+shift+h"), KeyCombo.normalize("SHIFT + SUPER + H"))
        compare(KeyCombo.normalize("CONTROL + Q"), KeyCombo.normalize("ctrl+q"))
        verify(KeyCombo.normalize("SUPER + H") !== KeyCombo.normalize("SUPER + SHIFT + H"))
    }
    function test_conflict_names_the_other_action_not_itself() {
        const rows = [
            { key: "bind-lock", label: "Lock", current: "SUPER + L" },
            { key: "bind-notes", label: "Quick notes", current: "SUPER + N" },
            { key: "sounds", label: "Sounds", current: "SUPER + L" }       // not a shortcut
        ]
        compare(KeyCombo.conflict(rows, "bind-notes", "super + l").label, "Lock")
        compare(KeyCombo.conflict(rows, "bind-lock", "SUPER + L"), null)
        compare(KeyCombo.conflict(rows, "bind-notes", "SUPER + K"), null)
    }
}
