import QtQuick
import QtTest
import "../../../../config/quickshell/services/DockEvents.js" as DockEvents

TestCase {
    name: "DockEvents"

    function test_windows_opening_closing_and_moving_change_the_tiles() {
        verify(DockEvents.changesTiles("openwindow"))
        verify(DockEvents.changesTiles("closewindow"))
        verify(DockEvents.changesTiles("movewindow"))
        verify(DockEvents.changesTiles("movewindowv2"))
    }
    function test_the_noisy_events_change_nothing() {
        var noisy = ["activewindow", "activewindowv2", "windowtitle", "windowtitlev2", "workspace", "workspacev2",
                     "focusedmon", "urgent", "fullscreen", "monitoradded", "configreloaded", "submap", "mousemove"]
        for (var i = 0; i < noisy.length; i++) verify(!DockEvents.changesTiles(noisy[i]), noisy[i])
    }
    function test_names_match_exactly() {
        verify(!DockEvents.changesTiles("OPENWINDOW"))
        verify(!DockEvents.changesTiles("openwindowx"))
        verify(!DockEvents.changesTiles(""))
        verify(!DockEvents.changesTiles(undefined))
        verify(!DockEvents.changesTiles(null))
    }
}
