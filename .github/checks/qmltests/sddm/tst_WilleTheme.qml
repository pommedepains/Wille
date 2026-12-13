import QtQuick
import QtTest

// Loads the real SDDM theme against stand-ins for the objects the greeter injects.
Item {
    id: scene
    width: 960; height: 540

    QtObject {
        id: sddm
        property string hostName: "garde-fou"
        property bool canReboot: true
        property bool canPowerOff: true
        property var logins: []
        property var actions: []
        signal loginFailed()
        signal loginSucceeded()
        function login(user, password, session) { logins.push([user, password, session]); }
        function reboot() { actions.push("reboot"); }
        function powerOff() { actions.push("poweroff"); }
    }
    ListModel {
        id: userModel
        property int lastIndex: 1
        ListElement { name: "alice"; realName: "Alice Martin" }
        ListElement { name: "bob"; realName: "" }
    }
    ListModel {
        id: sessionModel
        property int lastIndex: 0
        ListElement { name: "Hyprland" }
        ListElement { name: "Plasma" }
        ListElement { name: "Hyprland (uwsm-managed)" }
    }
    QtObject { id: config; property string accent: ""; property string alert: ""; property string font: "" }

    Loader { id: loader; anchors.fill: parent; source: "../../../../config/sddm/wille/Main.qml" }

    TestCase {
        name: "WilleSddmTheme"
        when: windowShown && loader.status === Loader.Ready

        function theme() { return loader.item; }
        function init() {
            sddm.logins = []; sddm.actions = [];
            theme().failed = false; theme().pending = false; theme().confirming = "";
            theme().userIndex = 1; theme().sessionIndex = 0;
            theme().refresh();
            findChild(theme(), "passwordInput").text = "";
        }

        function test_theme_loads_and_picks_the_last_user_and_session() {
            compare(loader.status, Loader.Ready);
            compare(theme().userName, "bob");
            compare(theme().sessionName, "Hyprland");
            compare(theme().status, "AUTHENTICATION REQUIRED");
        }

        function test_real_name_falls_back_to_the_login_name() {
            compare(theme().realName, "bob");
            theme().userIndex = 0;
            compare(theme().userName, "alice");
            compare(theme().realName, "Alice Martin");
        }

        function test_submit_sends_user_password_and_session_once() {
            var field = findChild(theme(), "passwordInput");
            field.text = "hunter2";
            theme().submit();
            theme().submit();
            compare(sddm.logins.length, 1);
            compare(sddm.logins[0][0], "bob");
            compare(sddm.logins[0][1], "hunter2");
            compare(sddm.logins[0][2], 0);
            compare(theme().status, "AUTHENTICATING");
        }

        function test_an_empty_password_is_not_submitted() {
            theme().submit();
            compare(sddm.logins.length, 0);
        }

        function test_failure_clears_the_field_and_reports_denied_access() {
            var field = findChild(theme(), "passwordInput");
            field.text = "wrong";
            theme().submit();
            sddm.loginFailed();
            compare(theme().pending, false);
            compare(theme().status, "ACCESS DENIED");
            compare(field.text, "");
            field.text = "right";
            theme().submit();
            compare(sddm.logins.length, 2);
        }

        function test_users_cycle() {
            theme().cycleUser();
            compare(theme().userName, "alice");
        }

        function test_only_hyprland_sessions_are_offered() {
            compare(theme().allowedSessions.length, 2);
            compare(theme().sessionName, "Hyprland");
            theme().cycleSession();
            compare(theme().sessionName, "Hyprland (uwsm-managed)");
            compare(theme().sessionIndex, 2);
            theme().cycleSession();
            compare(theme().sessionName, "Hyprland");
        }

        function test_a_remembered_non_hyprland_session_is_replaced() {
            theme().sessionIndex = 1;
            theme().rebuildSessions();
            compare(theme().sessionIndex, 0);
            compare(theme().sessionName, "Hyprland");
        }

        function test_login_uses_the_session_index_of_a_hyprland_session() {
            theme().cycleSession();
            findChild(theme(), "passwordInput").text = "pw";
            theme().submit();
            compare(sddm.logins[0][2], 2);
        }

        function test_power_actions_need_a_second_click() {
            theme().power("poweroff");
            compare(sddm.actions.length, 0);
            compare(theme().confirming, "poweroff");
            theme().power("reboot");
            compare(sddm.actions.length, 0);
            theme().power("reboot");
            compare(sddm.actions[0], "reboot");
        }
    }
}
