pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import "keyboard/KeyboardDetect.js" as Detect
import "lockscreen"
import "../theme"

// First-start keyboard question. Started by wille-keyboard.sh, once, before the
// lock: a black screen asks for the key labelled A and reports which layout the
// answer means. Escape keeps QWERTY. The choice is stored by the script.
ShellRoot {
    id: root

    property string xdgConfigHome: Quickshell.env("XDG_CONFIG_HOME") || (Quickshell.env("HOME") + "/.config")
    property string script: Quickshell.env("WILLE_KEYBOARD_SCRIPT") || (xdgConfigHome + "/quickshell/wille-keyboard.sh")
    // "" while waiting, then the layout that was chosen.
    property string chosen: ""
    property bool unrecognised: false

    function choose(layout) {
        if (chosen !== "") return;
        chosen = layout;
        save.running = true;
        quitTimer.start();
    }

    // Both Hyprland keys and a stray modifier arrive here; only the two letter
    // positions answer the question.
    function handle(event) {
        if (chosen !== "") { event.accepted = true; return; }
        if (event.key === Qt.Key_Escape) { choose("us"); event.accepted = true; return; }
        if (event.key === Qt.Key_Shift || event.key === Qt.Key_Control
                || event.key === Qt.Key_Alt || event.key === Qt.Key_Meta
                || event.key === Qt.Key_Super_L || event.key === Qt.Key_Super_R
                || event.key === Qt.Key_CapsLock) {
            event.accepted = true;
            return;
        }
        var layout = Detect.layoutFor(event.nativeScanCode, event.key);
        if (layout === "") unrecognised = true; else choose(layout);
        event.accepted = true;
    }

    Process {
        id: save
        command: ["/bin/sh", root.script, "--set", root.chosen]
        onExited: quitTimer.interval = 700
    }
    Timer { id: quitTimer; interval: 2500; onTriggered: Qt.quit() }

    PanelWindow {
        id: window
        anchors { top: true; bottom: true; left: true; right: true }
        exclusionMode: ExclusionMode.Ignore
        color: "black"
        WlrLayershell.layer: WlrLayer.Overlay
        WlrLayershell.keyboardFocus: WlrKeyboardFocus.Exclusive
        WlrLayershell.namespace: "wille-keyboard"

        Item {
            id: stage
            objectName: "stage"
            anchors.fill: parent
            focus: true
            readonly property real unit: Math.max(0.6, Math.min(width / 1920, height / 1080))
            Component.onCompleted: forceActiveFocus()
            Keys.onPressed: event => root.handle(event)

            LockFrame {
                anchors.fill: parent
                topRight: "KEYBOARD"
                bottomLeft: root.chosen === "" ? "FIRST START" : "LAYOUT SET"
                topRightColor: root.unrecognised && root.chosen === "" ? Theme.alert : Theme.a1
            }

            Column {
                anchors.centerIn: parent
                spacing: 22 * stage.unit

                Text {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: root.chosen === ""
                        ? "PRESS THE KEY LABELLED  A"
                        : Detect.name(root.chosen) + (root.chosen === "fr" ? "  DETECTED" : "  SET")
                    color: Theme.fg
                    font.family: "JetBrains Mono"
                    font.pixelSize: 54 * stage.unit
                    font.letterSpacing: 6 * stage.unit
                }
                Text {
                    anchors.horizontalCenter: parent.horizontalCenter
                    visible: root.chosen === ""
                    text: root.unrecognised ? "THAT WAS NOT THE A KEY  //  TRY AGAIN" : "THIS IS ASKED ONCE"
                    color: root.unrecognised ? Theme.alert : Theme.a1
                    font.family: "JetBrains Mono"
                    font.pixelSize: 18 * stage.unit
                    font.letterSpacing: 4 * stage.unit
                }
                Text {
                    anchors.horizontalCenter: parent.horizontalCenter
                    visible: root.chosen !== ""
                    text: "APPLYING TO THE DESKTOP AND THE LOGIN SCREEN"
                    color: Theme.muted
                    font.family: "JetBrains Mono"
                    font.pixelSize: 18 * stage.unit
                    font.letterSpacing: 4 * stage.unit
                }
            }

            Text {
                anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: 96 * stage.unit }
                visible: root.chosen === ""
                text: "ESC  KEEP QWERTY"
                color: Theme.muted
                font.family: "JetBrains Mono"
                font.pixelSize: 16 * stage.unit
                font.letterSpacing: 4 * stage.unit
            }
        }
    }
}
