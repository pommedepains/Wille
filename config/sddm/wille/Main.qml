import QtQuick
import QtQuick.Shapes
import "Dtg.js" as Dtg

// Wille login screen for SDDM. It is the same face as the lock screen: black, a
// chamfered frame, the time with seconds, and a date-time group. SDDM provides
// `sddm`, `userModel`, `sessionModel` and `config` as context properties.
Rectangle {
    id: root
    color: "#000000"
    width: 1280
    height: 720

    readonly property color cyan: config.accent ? config.accent : "#1ec8f0"
    readonly property color alert: config.alert ? config.alert : "#ff8a1f"
    readonly property color ivory: "#e8e8e8"
    readonly property color grey: "#969ca2"
    readonly property color dim: "#555c63"
    readonly property color line: "#262627"
    readonly property string mono: config.font ? config.font : "monospace"
    readonly property real unit: Math.max(0.6, Math.min(width / 1920, height / 1080))
    readonly property real inset: 28 * unit
    readonly property real cut: 36 * unit

    property date now: new Date()
    property bool pending: false
    property bool failed: false
    property string userName: ""
    property string realName: ""
    property string sessionName: ""
    property int userIndex: userModel.lastIndex >= 0 ? userModel.lastIndex : 0
    property int sessionIndex: sessionModel.lastIndex >= 0 ? sessionModel.lastIndex : 0
    // Indexes of the sessions this screen offers. Wille starts Hyprland and
    // nothing else: only Hyprland sessions are listed, unless there are none
    // (then everything is, so the machine can never be locked out of a login).
    property var allowedSessions: []
    // "reboot" or "poweroff" while waiting for the second click.
    property string confirming: ""

    readonly property string status: pending ? "AUTHENTICATING"
        : failed ? "ACCESS DENIED" : "AUTHENTICATION REQUIRED"

    function refresh() {
        var u = users.itemAt(userIndex);
        userName = u ? u.name : "";
        realName = u && u.realName ? u.realName : userName;
        var s = sessions.itemAt(sessionIndex);
        sessionName = s ? s.name : "";
    }
    onUserIndexChanged: refresh()
    onSessionIndexChanged: refresh()
    Component.onCompleted: { refresh(); password.forceActiveFocus(); }

    function cycleUser() {
        if (users.count > 1) { userIndex = (userIndex + 1) % users.count; password.text = ""; failed = false; }
    }
    function rebuildSessions() {
        var all = [], hypr = [];
        for (var i = 0; i < sessions.count; i++) {
            var s = sessions.itemAt(i);
            if (!s) return;
            all.push(i);
            if (/hyprland/i.test(s.name)) hypr.push(i);
        }
        allowedSessions = hypr.length > 0 ? hypr : all;
        if (allowedSessions.length > 0 && allowedSessions.indexOf(sessionIndex) < 0)
            sessionIndex = allowedSessions[0];
    }
    function cycleSession() {
        if (allowedSessions.length < 2) return;
        var at = allowedSessions.indexOf(sessionIndex);
        sessionIndex = allowedSessions[(at + 1) % allowedSessions.length];
    }
    function submit() {
        if (pending || userName === "" || password.text === "") return;
        failed = false;
        pending = true;
        sddm.login(userName, password.text, sessionIndex);
    }
    function power(action) {
        if (confirming !== action) { confirming = action; confirmTimer.restart(); return; }
        confirming = "";
        if (action === "reboot") sddm.reboot(); else sddm.powerOff();
    }

    Repeater {
        id: users
        model: userModel
        delegate: Item {
            required property string name
            required property string realName
        }
        onItemAdded: root.refresh()
        onItemRemoved: root.refresh()
    }
    Repeater {
        id: sessions
        model: sessionModel
        delegate: Item {
            required property string name
        }
        onItemAdded: { root.rebuildSessions(); root.refresh(); }
        onItemRemoved: { root.rebuildSessions(); root.refresh(); }
    }

    Connections {
        target: sddm
        function onLoginFailed() {
            root.pending = false;
            root.failed = true;
            password.text = "";
            password.forceActiveFocus();
        }
        function onLoginSucceeded() { root.pending = true; }
    }

    Timer { interval: 1000; running: true; repeat: true; onTriggered: root.now = new Date() }
    Timer { id: confirmTimer; interval: 4000; onTriggered: root.confirming = "" }

    Shape {
        anchors.fill: parent
        ShapePath {
            strokeColor: root.line
            strokeWidth: 1
            fillColor: "transparent"
            startX: root.inset + root.cut; startY: root.inset
            PathLine { x: root.width - root.inset - root.cut; y: root.inset }
            PathLine { x: root.width - root.inset; y: root.inset + root.cut }
            PathLine { x: root.width - root.inset; y: root.height - root.inset - root.cut }
            PathLine { x: root.width - root.inset - root.cut; y: root.height - root.inset }
            PathLine { x: root.inset + root.cut; y: root.height - root.inset }
            PathLine { x: root.inset; y: root.height - root.inset - root.cut }
            PathLine { x: root.inset; y: root.inset + root.cut }
            PathLine { x: root.inset + root.cut; y: root.inset }
        }
    }
    // Ruler marks along the two sides, like the margin of a map: a long mark every fifth one.
    Repeater {
        model: Math.max(0, Math.floor((root.height - 2 * (root.inset + root.cut)) / (24 * root.unit)))
        delegate: Item {
            id: mark
            required property int index
            readonly property bool major: index % 5 === 0
            readonly property real length: (major ? 12 : 6) * root.unit
            readonly property real at: root.inset + root.cut + index * 24 * root.unit
            Rectangle { x: root.inset + 8 * root.unit; y: mark.at; width: mark.length; height: 1; color: mark.major ? root.dim : root.line }
            Rectangle { x: root.width - root.inset - 8 * root.unit - mark.length; y: mark.at; width: mark.length; height: 1; color: mark.major ? root.dim : root.line }
        }
    }
    Rectangle {
        x: root.inset + root.cut; y: root.inset - 1
        width: 220 * root.unit; height: 2; color: root.ivory
    }
    Rectangle {
        x: root.width - root.inset - root.cut - width; y: root.height - root.inset - 1
        width: 220 * root.unit; height: 2; color: root.ivory
    }

    Text {
        x: root.inset + root.cut + 12 * root.unit; y: root.inset + 22 * root.unit
        text: "WILLE // NERV-C3"
        color: root.dim
        font { family: root.mono; pixelSize: Math.round(13 * root.unit) }
    }
    Text {
        x: root.width - root.inset - root.cut - 12 * root.unit - width; y: root.inset + 22 * root.unit
        text: String(sddm.hostName).toUpperCase()
        color: root.grey
        font { family: root.mono; pixelSize: Math.round(13 * root.unit); letterSpacing: 2 }
    }

    Column {
        anchors.centerIn: parent
        spacing: Math.round(14 * root.unit)

        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            textFormat: Text.StyledText
            text: Qt.formatDateTime(root.now, "HH") + "<font color='" + root.cyan + "'>:</font>"
                + Qt.formatDateTime(root.now, "mm") + "<font color='" + root.cyan + "'>:</font>"
                + Qt.formatDateTime(root.now, "ss")
            color: root.ivory
            font { family: root.mono; pixelSize: Math.round(112 * root.unit); weight: Font.Light }
        }
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: Dtg.format(root.now)
            color: root.cyan
            font { family: root.mono; pixelSize: Math.round(28 * root.unit); letterSpacing: 6 * root.unit }
        }
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: Dtg.weekday(root.now) + " // " + Dtg.date(root.now)
            color: root.grey
            font { family: root.mono; pixelSize: Math.round(17 * root.unit); letterSpacing: 3 * root.unit }
        }

        Item { width: 1; height: Math.round(28 * root.unit) }

        // Login panel.
        Item {
            id: panel
            anchors.horizontalCenter: parent.horizontalCenter
            width: Math.round(420 * root.unit)
            height: Math.round(172 * root.unit)
            readonly property real chamfer: 16 * root.unit

            Shape {
                anchors.fill: parent
                ShapePath {
                    strokeColor: password.activeFocus ? root.cyan : root.line
                    strokeWidth: 1
                    fillColor: "transparent"
                    startX: panel.chamfer; startY: 0
                    PathLine { x: panel.width - panel.chamfer; y: 0 }
                    PathLine { x: panel.width; y: panel.chamfer }
                    PathLine { x: panel.width; y: panel.height - panel.chamfer }
                    PathLine { x: panel.width - panel.chamfer; y: panel.height }
                    PathLine { x: panel.chamfer; y: panel.height }
                    PathLine { x: 0; y: panel.height - panel.chamfer }
                    PathLine { x: 0; y: panel.chamfer }
                    PathLine { x: panel.chamfer; y: 0 }
                }
            }

            Item {
                id: userRow
                x: 24 * root.unit; y: 18 * root.unit
                width: panel.width - 48 * root.unit; height: 24 * root.unit
                Text {
                    id: userLabel
                    text: "USER"
                    color: root.dim
                    font { family: root.mono; pixelSize: Math.round(12 * root.unit); letterSpacing: 2 }
                    anchors.verticalCenter: parent.verticalCenter
                }
                Text {
                    anchors { left: userLabel.right; leftMargin: 14 * root.unit; right: parent.right; verticalCenter: parent.verticalCenter }
                    text: root.realName.toUpperCase() + (users.count > 1 ? "  \u25B8" : "")
                    color: root.ivory
                    elide: Text.ElideRight
                    font { family: root.mono; pixelSize: Math.round(16 * root.unit); letterSpacing: 2 }
                }
                MouseArea { anchors.fill: parent; onClicked: root.cycleUser() }
            }

            Rectangle {
                id: field
                x: 24 * root.unit; y: 56 * root.unit
                width: panel.width - 48 * root.unit; height: Math.round(40 * root.unit)
                color: "transparent"
                border.color: password.activeFocus ? root.cyan : root.line
                border.width: 1
                TextInput {
                    id: password
                    objectName: "passwordInput"
                    anchors { fill: parent; leftMargin: 12 * root.unit; rightMargin: 12 * root.unit }
                    echoMode: TextInput.Password
                    passwordCharacter: "\u2022"
                    passwordMaskDelay: 0
                    clip: true
                    color: root.ivory
                    verticalAlignment: TextInput.AlignVCenter
                    enabled: !root.pending
                    font { family: root.mono; pixelSize: Math.round(16 * root.unit); letterSpacing: 2 }
                    cursorDelegate: Rectangle { width: 2; color: root.cyan; visible: password.activeFocus }
                    inputMethodHints: Qt.ImhHiddenText | Qt.ImhSensitiveData | Qt.ImhNoPredictiveText | Qt.ImhNoAutoUppercase
                    onTextEdited: root.failed = false
                    Keys.onReturnPressed: root.submit()
                    Keys.onEnterPressed: root.submit()
                    Keys.onEscapePressed: { text = ""; root.failed = false; }
                }
            }

            Text {
                x: 24 * root.unit; y: 108 * root.unit
                text: root.status
                color: root.failed ? root.alert : (root.pending ? root.cyan : root.grey)
                font { family: root.mono; pixelSize: Math.round(12 * root.unit); letterSpacing: 2 }
            }

            Item {
                id: sessionRow
                x: 24 * root.unit; y: 134 * root.unit
                width: panel.width - 48 * root.unit; height: 22 * root.unit
                Text {
                    id: sessionLabel
                    text: "SESSION"
                    color: root.dim
                    font { family: root.mono; pixelSize: Math.round(12 * root.unit); letterSpacing: 2 }
                    anchors.verticalCenter: parent.verticalCenter
                }
                Text {
                    anchors { left: sessionLabel.right; leftMargin: 14 * root.unit; right: parent.right; verticalCenter: parent.verticalCenter }
                    text: root.sessionName.toUpperCase() + (root.allowedSessions.length > 1 ? "  \u25B8" : "")
                    color: root.grey
                    elide: Text.ElideRight
                    font { family: root.mono; pixelSize: Math.round(13 * root.unit); letterSpacing: 2 }
                }
                MouseArea { anchors.fill: parent; onClicked: root.cycleSession() }
            }
        }
    }

    Row {
        x: root.width - root.inset - root.cut - 12 * root.unit - width
        y: root.height - root.inset - 22 * root.unit - height
        spacing: Math.round(28 * root.unit)
        Text {
            visible: sddm.canReboot
            text: root.confirming === "reboot" ? "CONFIRM REBOOT" : "REBOOT"
            color: root.confirming === "reboot" ? root.alert : root.dim
            font { family: root.mono; pixelSize: Math.round(13 * root.unit); letterSpacing: 2 }
            MouseArea { anchors.fill: parent; anchors.margins: -8; onClicked: root.power("reboot") }
        }
        Text {
            visible: sddm.canPowerOff
            text: root.confirming === "poweroff" ? "CONFIRM POWER OFF" : "POWER OFF"
            color: root.confirming === "poweroff" ? root.alert : root.dim
            font { family: root.mono; pixelSize: Math.round(13 * root.unit); letterSpacing: 2 }
            MouseArea { anchors.fill: parent; anchors.margins: -8; onClicked: root.power("poweroff") }
        }
    }
    Text {
        x: root.inset + root.cut + 12 * root.unit; y: root.height - root.inset - 22 * root.unit - height
        text: "SESSION SECURED"
        color: root.dim
        font { family: root.mono; pixelSize: Math.round(13 * root.unit) }
    }
}
