import QtQuick
import QtTest
import "../../../../config/quickshell/services/AuthPrompt.js" as AuthPrompt

TestCase {
    name: "AuthPrompt"

    function test_a_polkit_agent_window_is_recognised() {
        compare(AuthPrompt.opening("openwindow", "80864f0,1,org.kde.polkit-kde-authentication-agent-1,Authentication Required").address, "0x80864f0")
        compare(AuthPrompt.opening("openwindow", "1a2b,2,hyprpolkitagent,Authentication Required").address, "0x1a2b")
        compare(AuthPrompt.opening("openwindow", "1a2b,2,polkit-gnome-authentication-agent-1,Authenticate").address, "0x1a2b")
    }
    function test_ordinary_windows_and_events_are_not() {
        compare(AuthPrompt.opening("openwindow", "80864f0,1,kitty,Terminal"), null)
        compare(AuthPrompt.opening("closewindow", "80864f0"), null)
        compare(AuthPrompt.opening("openwindow", "bad address,1,polkit,x"), null)
        compare(AuthPrompt.opening("openwindow", "80864f0"), null)
        compare(AuthPrompt.opening(undefined, undefined), null)
    }
}
