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

    function test_the_minimize_button_of_a_window_is_a_request() {
        var put = DockEvents.minimizeRequest("minimized", "80864f0,1")
        compare(put.address, "0x80864f0")
        verify(put.minimize)
        var back = DockEvents.minimizeRequest("minimized", "0x80864f0,0")
        compare(back.address, "0x80864f0")
        verify(!back.minimize)
        verify(DockEvents.minimizeRequest("minimize", "abc,1") !== null)
    }
    function test_anything_else_is_not_a_minimize_request() {
        var bad = [["openwindow", "80864f0,1"], ["minimized", "80864f0"], ["minimized", "zz,1"], ["minimized", "80864f0,2"],
                   ["minimized", "a,b,1"], ["minimized", ""], ["minimized", "80;rm,1"], [undefined, "a,1"]]
        for (var i = 0; i < bad.length; i++) compare(DockEvents.minimizeRequest(bad[i][0], bad[i][1]), null, String(bad[i]))
    }
}
