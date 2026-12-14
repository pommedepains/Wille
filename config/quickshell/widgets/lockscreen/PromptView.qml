pragma ComponentBehavior: Bound
import QtQuick
import "Dtg.js" as Dtg
import "../../theme"

// Password prompt of the session lock. Visuals only: authentication and the
// compositor lock belong to lockscreen.qml. It matches the standby screen and
// the SDDM login theme: black, a chamfered frame, the time, and a date-time group.
FocusScope {
    id: view
    // 0 hides the prompt, 1 shows it fully. lockscreen.qml animates it.
    property real progress: 0
    property string userName: ""
    property string password: ""
    // Characters to draw while the field is disabled (checking, releasing), when
    // the typed text itself has already been handed to PAM and wiped.
    property int glyphLength: password.length
    property bool inputReady: false
    property bool pending: false
    property bool error: false
    property bool hiding: false
    property bool powerBusy: false
    property string powerError: ""
    property string powerConfirmation: ""
    // Seconds left of a lockout after repeated wrong passwords; 0 means none.
    // The password field is closed meanwhile, the power buttons are not.
    property int lockoutSeconds: 0
    readonly property bool lockedOut: lockoutSeconds > 0
    readonly property bool controlsReady: inputReady && !pending && !hiding && !powerBusy
    readonly property bool passwordReady: controlsReady && !lockedOut
    property date now: new Date()
    signal passwordEdited(string value)
    signal submitted()
    signal cleared()
    signal powerRequested(string action)
    property string held: ""
    property string track: ""

    readonly property color cyan: Theme.a1
    readonly property color alert: Theme.alert
    readonly property color ivory: Theme.fg
    readonly property color grey: Theme.muted
    readonly property color dim: Theme.dim
    readonly property color line: Theme.line
    readonly property string mono: "JetBrains Mono"
    readonly property real unit: Math.max(0.6, Math.min(width / 1920, height / 1080))
    readonly property int bodySize: Math.max(11, Math.round(14 * unit))
    readonly property int smallSize: Math.max(10, Math.round(12 * unit))
    readonly property real panelWidth: Math.min(Math.round(420 * unit * 1.2), Math.max(200, width - 32))

    readonly property string status: {
        if (powerError !== "") return powerError;
        if (hiding) return "ACCESS GRANTED";
        if (pending) return "AUTHENTICATING";
        if (lockedOut) return "LOCKED OUT  " + countdown(lockoutSeconds);
        if (error) return "ACCESS DENIED";
        if (!inputReady) return "LOCKING";
        return "AUTHENTICATION REQUIRED";
    }
    function countdown(total) {
        var m = Math.floor(total / 60), s = total % 60;
        return (m < 10 ? "0" : "") + m + ":" + (s < 10 ? "0" : "") + s;
    }
    readonly property color statusColor: (error || lockedOut || powerError !== "") ? alert
        : (pending || hiding) ? cyan : grey

    opacity: Math.max(0, Math.min(1, progress))
    focus: true

    function focusPassword() {
        if (passwordReady && powerConfirmation === "") passwordInput.forceActiveFocus();
    }
    function choosePower(action) {
        if (!controlsReady || (action !== "reboot" && action !== "poweroff")) return;
        if (powerConfirmation === action) {
            powerConfirmation = "";
            powerRequested(action);
        } else if (powerConfirmation !== "") {
            powerConfirmation = "";
            focusPassword();
        } else {
            powerConfirmation = action;
        }
    }
    function cancelPower() {
        powerConfirmation = "";
        focusPassword();
    }
    function submit() {
        if (!passwordReady || password === "") return;
        cancelPower();
        submitted();
    }

    onControlsReadyChanged: {
        if (!controlsReady) powerConfirmation = "";
        focusPassword();
    }
    onPasswordReadyChanged: focusPassword()
    onVisibleChanged: if (visible) focusPassword()
    Component.onCompleted: focusPassword()
    Keys.onEscapePressed: event => {
        if (powerConfirmation !== "") cancelPower();
        else cleared();
        event.accepted = true;
    }
    // Retry focus briefly: some compositors focus a newly mapped surface late.
    Timer {
        property int attempts: 0
        interval: 50
        repeat: true
        running: view.passwordReady && view.powerConfirmation === "" && attempts < 8
        onTriggered: { attempts++; view.focusPassword(); }
    }

    Rectangle { anchors.fill: parent; color: Theme.black }

    LockFrame {
        anchors.fill: parent
        topRight: "LOCKED"
        bottomLeft: "SESSION SECURED"
    }

    Column {
        anchors.centerIn: parent
        spacing: Math.round(12 * view.unit)

        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            textFormat: Text.StyledText
            text: Qt.formatDateTime(view.now, "HH") + "<font color='" + Theme.a1 + "'>:</font>"
                + Qt.formatDateTime(view.now, "mm") + "<font color='" + Theme.a1 + "'>:</font>"
                + Qt.formatDateTime(view.now, "ss")
            color: view.ivory
            font { family: view.mono; pixelSize: Math.max(40, Math.round(92 * view.unit)); weight: Font.Light }
            renderType: Text.CurveRendering
        }
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: Dtg.format(view.now)
            color: view.cyan
            font { family: view.mono; pixelSize: Math.max(14, Math.round(24 * view.unit)); letterSpacing: 5 * view.unit }
            renderType: Text.CurveRendering
        }
        Item { width: 1; height: Math.round(18 * view.unit) }

        Item {
            id: panel
            objectName: "loginPanel"
            anchors.horizontalCenter: parent.horizontalCenter
            width: view.panelWidth
            height: userRow.height + field.height + statusRow.height + 3 * gap + 2 * margin
            readonly property real margin: Math.round(22 * view.unit)
            readonly property real gap: Math.round(12 * view.unit)
            readonly property real chamfer: Math.round(16 * view.unit)

            // The outline turns orange on a refused password.
            Canvas {
                id: outline
                anchors.fill: parent
                property color stroke: (view.error || view.lockedOut) ? view.alert
                    : passwordInput.activeFocus ? view.cyan : view.line
                onStrokeChanged: requestPaint()
                onWidthChanged: requestPaint()
                onHeightChanged: requestPaint()
                onPaint: {
                    var ctx = getContext("2d"), c = panel.chamfer, w = width - 1, h = height - 1;
                    ctx.reset();
                    ctx.strokeStyle = stroke;
                    ctx.lineWidth = 1;
                    ctx.beginPath();
                    ctx.moveTo(c, 0); ctx.lineTo(w - c, 0); ctx.lineTo(w, c); ctx.lineTo(w, h - c);
                    ctx.lineTo(w - c, h); ctx.lineTo(c, h); ctx.lineTo(0, h - c); ctx.lineTo(0, c);
                    ctx.closePath();
                    ctx.stroke();
                }
            }

            Item {
                id: userRow
                x: panel.margin; y: panel.margin
                width: panel.width - 2 * panel.margin
                height: Math.round(24 * view.unit)
                Text {
                    id: userLabel
                    objectName: "userLabelCaption"
                    anchors.verticalCenter: parent.verticalCenter
                    text: "USER"
                    color: view.dim
                    font { family: view.mono; pixelSize: view.smallSize; letterSpacing: 2 }
                }
                Text {
                    objectName: "userLabel"
                    anchors { left: userLabel.right; leftMargin: 14; right: parent.right; verticalCenter: parent.verticalCenter }
                    text: view.userName.toUpperCase()
                    color: view.ivory
                    elide: Text.ElideRight
                    font { family: view.mono; pixelSize: view.bodySize + 2; letterSpacing: 2 }
                }
            }

            Rectangle {
                id: field
                objectName: "passwordRow"
                x: panel.margin; y: userRow.y + userRow.height + panel.gap
                width: panel.width - 2 * panel.margin
                height: Math.max(36, Math.round(42 * view.unit))
                color: "transparent"
                border.width: 1
                border.color: (view.error || view.lockedOut) ? view.alert : passwordInput.activeFocus ? view.cyan : view.line

                TextInput {
                    id: passwordInput
                    objectName: "passwordInput"
                    anchors { fill: parent; leftMargin: 12; rightMargin: submitButton.width + 16 }
                    text: view.password
                    enabled: view.passwordReady
                    echoMode: TextInput.Password
                    passwordCharacter: "•"
                    passwordMaskDelay: 0
                    clip: true
                    color: view.ivory
                    verticalAlignment: TextInput.AlignVCenter
                    font { family: view.mono; pixelSize: view.bodySize + 2; letterSpacing: 2 }
                    cursorDelegate: Rectangle { width: 2; color: view.cyan; visible: passwordInput.activeFocus }
                    inputMethodHints: Qt.ImhHiddenText | Qt.ImhSensitiveData | Qt.ImhNoPredictiveText | Qt.ImhNoAutoUppercase
                    onTextEdited: view.passwordEdited(text)
                    onAccepted: view.submit()
                    Keys.onEscapePressed: event => {
                        if (view.powerConfirmation !== "") view.cancelPower();
                        else view.cleared();
                        event.accepted = true;
                    }
                }
                // While the field is disabled the real text is gone; show its length.
                Text {
                    objectName: "maskedLength"
                    anchors { fill: parent; leftMargin: 12; rightMargin: submitButton.width + 16 }
                    visible: !passwordInput.enabled && view.glyphLength > 0
                    text: new Array(Math.min(view.glyphLength, 64) + 1).join("•")
                    color: view.grey
                    elide: Text.ElideRight
                    verticalAlignment: Text.AlignVCenter
                    font: passwordInput.font
                }
                Text {
                    anchors { fill: parent; leftMargin: 12 }
                    visible: passwordInput.text.length === 0 && passwordInput.enabled
                    text: "PASSWORD"
                    color: view.dim
                    verticalAlignment: Text.AlignVCenter
                    font { family: view.mono; pixelSize: view.smallSize + 1; letterSpacing: 3 }
                }

                Rectangle {
                    id: submitButton
                    objectName: "unlockButton"
                    readonly property bool active: view.passwordReady && view.password !== ""
                    enabled: active
                    anchors { right: parent.right; top: parent.top; bottom: parent.bottom; margins: 4 }
                    width: Math.round(46 * view.unit) + 18
                    color: active ? view.cyan : "transparent"
                    border.width: active ? 0 : 1
                    border.color: view.line
                    Text {
                        anchors.centerIn: parent
                        text: "▸"
                        color: submitButton.active ? Theme.bg : view.dim
                        font { family: view.mono; pixelSize: view.bodySize + 2 }
                    }
                    Accessible.role: Accessible.Button
                    Accessible.name: "Authenticate"
                    MouseArea {
                        anchors.fill: parent
                        enabled: submitButton.active
                        onClicked: view.submit()
                    }
                }
            }

            Item {
                id: statusRow
                x: panel.margin; y: field.y + field.height + panel.gap
                width: panel.width - 2 * panel.margin
                height: Math.round(20 * view.unit) + 2
                Text {
                    objectName: "authStatus"
                    anchors.verticalCenter: parent.verticalCenter
                    text: view.status
                    color: view.statusColor
                    font { family: view.mono; pixelSize: view.smallSize; letterSpacing: 2 }
                }
            }
        }
    }

    LockStatus {
        x: (28 + 36 + 12) * view.unit
        y: view.height - (28 + 22) * view.unit - height - 26 * view.unit
        unit: view.unit
        held: view.held
        track: view.track
    }

    Row {
        x: view.width - width - (28 + 36 + 12) * view.unit
        y: view.height - (28 + 22) * view.unit - height
        spacing: Math.round(28 * view.unit)
        Repeater {
            model: [
                { action: "reboot", idle: "RESTART", confirm: "RESTART?" },
                { action: "poweroff", idle: "SHUT DOWN", confirm: "SHUT DOWN?" }
            ]
            delegate: Text {
                id: powerLabel
                required property var modelData
                objectName: "power_" + modelData.action
                readonly property bool confirming: view.powerConfirmation === modelData.action
                readonly property bool otherConfirming: view.powerConfirmation !== "" && !confirming
                text: confirming ? modelData.confirm : otherConfirming ? "CANCEL" : modelData.idle
                color: confirming ? view.alert : otherConfirming ? view.grey : view.dim
                opacity: view.controlsReady ? 1 : 0.4
                font { family: view.mono; pixelSize: Math.max(11, Math.round(13 * view.unit)); letterSpacing: 2 }
                Accessible.role: Accessible.Button
                Accessible.name: text
                MouseArea {
                    anchors { fill: parent; margins: -8 }
                    enabled: view.controlsReady
                    onClicked: view.choosePower(powerLabel.modelData.action)
                }
            }
        }
    }
}
