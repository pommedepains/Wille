import QtQuick
import QtTest
import "../../../../config/quickshell/widgets/lockscreen"

// Run with QT_QPA_PLATFORM=offscreen. This never loads WlSessionLock or PAM.
Item {
    id: scene
    width: 1280; height: 800

    PromptView {
        id: view
        anchors.fill: parent
        progress: 1
        userName: "testPilot"
        now: new Date(2026, 9, 1, 19, 35, 12)
        onPasswordEdited: value => password = value
        onCleared: password = ""
    }
    SignalSpy { id: submitted; target: view; signalName: "submitted" }
    SignalSpy { id: powers; target: view; signalName: "powerRequested" }

    TestCase {
        name: "PromptView"
        when: windowShown

        function init() {
            scene.width = 1280; scene.height = 800;
            view.progress = 1; view.password = ""; view.inputReady = true;
            view.pending = false; view.error = false; view.hiding = false;
            view.powerBusy = false; view.powerError = ""; view.powerConfirmation = ""; view.lockoutSeconds = 0;
            submitted.clear(); powers.clear(); wait(60);
        }

        function test_a_lockout_shows_a_countdown_and_closes_the_field() {
            view.lockoutSeconds = 27; wait(60);
            compare(findChild(view, "authStatus").text, "LOCKED OUT  00:27");
            compare(findChild(view, "authStatus").color, "#ff8a1f");
            compare(findChild(view, "passwordInput").enabled, false);
            compare(findChild(view, "unlockButton").active, false);
            view.password = "secret"; view.submit();
            compare(submitted.count, 0);
        }

        function test_the_countdown_counts_minutes() {
            view.lockoutSeconds = 125; wait(60);
            compare(findChild(view, "authStatus").text, "LOCKED OUT  02:05");
        }

        function test_the_field_opens_again_when_the_lockout_ends() {
            view.lockoutSeconds = 3; wait(60);
            view.lockoutSeconds = 0; wait(60);
            compare(findChild(view, "authStatus").text, "AUTHENTICATION REQUIRED");
            compare(findChild(view, "passwordInput").enabled, true);
        }

        function test_power_buttons_still_work_during_a_lockout() {
            view.lockoutSeconds = 40; wait(60);
            mouseClick(findChild(view, "power_reboot"));
            compare(findChild(view, "power_reboot").text.indexOf("RESTART?") >= 0 || view.powerConfirmation === "reboot", true);
        }

        function test_user_name_and_idle_status() {
            compare(findChild(view, "userLabel").text, "TESTPILOT");
            compare(findChild(view, "authStatus").text, "AUTHENTICATION REQUIRED");
        }

        function test_typing_is_masked_and_reported() {
            var input = findChild(view, "passwordInput");
            input.forceActiveFocus();
            keyClick(Qt.Key_A); keyClick(Qt.Key_B); keyClick(Qt.Key_C);
            compare(view.password, "abc");
            compare(input.echoMode, TextInput.Password);
            compare(input.passwordMaskDelay, 0);
            keyClick(Qt.Key_Backspace);
            compare(view.password, "ab");
        }

        function test_enter_submits_and_escape_clears() {
            var input = findChild(view, "passwordInput");
            input.forceActiveFocus();
            keyClick(Qt.Key_Return);
            compare(submitted.count, 0);               // nothing typed yet
            keyClick(Qt.Key_X);
            keyClick(Qt.Key_Return);
            compare(submitted.count, 1);
            keyClick(Qt.Key_Escape);
            compare(view.password, "");
        }

        function test_button_submits_only_when_there_is_a_password() {
            var button = findChild(view, "unlockButton");
            mouseClick(button);
            compare(submitted.count, 0);
            view.password = "secret"; wait(30);
            mouseClick(button);
            compare(submitted.count, 1);
        }

        function test_pending_disables_input_and_shows_the_length() {
            view.password = "abcd"; wait(30);
            view.pending = true; view.glyphLength = 4; wait(30);
            verify(!findChild(view, "passwordInput").enabled);
            verify(!findChild(view, "unlockButton").enabled);
            compare(findChild(view, "authStatus").text, "AUTHENTICATING");
            verify(findChild(view, "maskedLength").visible);
            compare(findChild(view, "maskedLength").text, "••••");
            view.password = "";   // lockscreen.qml wipes the typed text at submission
            view.pending = false;
        }

        function test_refused_password_is_reported_in_the_alert_colour() {
            view.error = true;
            var status = findChild(view, "authStatus");
            compare(status.text, "ACCESS DENIED");
            compare(status.color.toString(), "#ff8a1f");
            view.error = false;
            compare(findChild(view, "authStatus").text, "AUTHENTICATION REQUIRED");
        }

        function test_release_and_power_errors_take_over_the_status() {
            view.hiding = true;
            compare(findChild(view, "authStatus").text, "ACCESS GRANTED");
            view.hiding = false;
            view.powerError = "POWER REQUEST FAILED";
            compare(findChild(view, "authStatus").text, "POWER REQUEST FAILED");
        }

        function test_locking_state_until_the_compositor_lock_is_secure() {
            view.inputReady = false;
            compare(findChild(view, "authStatus").text, "LOCKING");
            verify(!findChild(view, "passwordInput").enabled);
        }

        function test_power_actions_need_a_second_click_and_escape_cancels() {
            var reboot = findChild(view, "power_reboot"), off = findChild(view, "power_poweroff");
            compare(reboot.text, "RESTART");
            mouseClick(reboot);
            compare(reboot.text, "RESTART?");
            compare(off.text, "CANCEL");
            compare(powers.count, 0);
            keyClick(Qt.Key_Escape);
            compare(reboot.text, "RESTART");
            mouseClick(off);
            mouseClick(off);
            compare(powers.count, 1);
            compare(powers.signalArguments[0][0], "poweroff");
        }

        function test_power_is_ignored_while_the_prompt_is_busy() {
            view.pending = true;
            mouseClick(findChild(view, "power_reboot"));
            compare(view.powerConfirmation, "");
            compare(powers.count, 0);
        }

        function test_progress_fades_the_whole_prompt() {
            view.progress = 0;
            compare(view.opacity, 0);
            view.progress = .5;
            fuzzyCompare(view.opacity, .5, .001);
            view.progress = 1;
            compare(view.opacity, 1);
        }

        function test_panel_is_centred_and_fits_a_narrow_screen() {
            var panel = findChild(view, "loginPanel");
            var mid = panel.mapToItem(view, panel.width / 2, 0).x;
            verify(Math.abs(mid - view.width / 2) <= 1, "panel must be horizontally centred");
            scene.width = 320; scene.height = 736; wait(100);
            var tl = panel.mapToItem(view, 0, 0), br = panel.mapToItem(view, panel.width, panel.height);
            verify(tl.x >= 0 && br.x <= view.width, "panel must fit horizontally");
            verify(tl.y >= 0 && br.y <= view.height, "panel must fit vertically");
            verify(findChild(view, "passwordInput").width > 90);
        }

        function test_render_is_black_without_a_password_glow() {
            wait(100);
            var img = grabImage(view);
            compare(img.red(4, 4), 0);
            compare(img.green(4, 4), 0);
            compare(img.blue(4, 4), 0);
        }
    }
}
