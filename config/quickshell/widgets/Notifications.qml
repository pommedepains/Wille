// notifications.qml
// Notification daemon with Wille styling.
//
// Installation :
//   1. Disable any other notification daemon (dunst, mako, swaync) via its own
//      service or autostart configuration; Wille never terminates them.
//   2. qs -p notifications.qml
//
// Tests :
//   notify-send "Test" "This is a notification"
//   notify-send -u critical "ATTENTION" "Critical level"
//   notify-send -u low "Info" "Low level"

import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import Quickshell.Services.Notifications
import Quickshell.Wayland
import "../services/NotifGroups.js" as NotifGroups
import "../settings"
import "../theme"

Scope {
    id: root

    readonly property int topOffsetPercent: 6
    readonly property int leftMargin: 24
    readonly property int notifWidth: 360
    readonly property int notifSpacing: 10
    readonly property int defaultTimeout: 5000
    readonly property int criticalTimeout: 10000

    NotificationServer {
        id: notifServer

        actionsSupported: true
        bodyMarkupSupported: true
        bodyImagesSupported: true
        bodyHyperlinksSupported: false
        imageSupported: true
        keepOnReload: true

        onNotification: (n) => {
            n.tracked = true;
            root.received++;

            // PRIORITY and FLASH get a short tone; routine messages stay silent.
            if (Settings.uiSounds !== false && n.urgency !== 0)
                Quickshell.execDetached(["bash",
                    Qt.resolvedUrl("../scripts/wille-sound.sh").toString().replace("file://", ""),
                    n.urgency === 2 ? "flash" : "priority"]);

            // Extract action names for display.
            var actionNames = []
            try {
                if (n.actions) {
                    for (var ai = 0; ai < n.actions.length; ai++) {
                        var a = n.actions[ai]
                        actionNames.push({
                            id: a.identifier || "",
                            text: a.text || ""
                        })
                    }
                }
            } catch(e) {}

            // Hints / category / urgency level.
            var urgencyLabel = "normal"
            if (n.urgency === 0) urgencyLabel = "low"
            else if (n.urgency === 2) urgencyLabel = "critical"

            // Add to history (FIFO 50).
            var entry = {
                id: n.id,
                summary: n.summary || "",
                body: n.body || "",
                app: n.appName || "",
                appIcon: n.appIcon || "",
                category: n.category || "",
                urgency: urgencyLabel,
                timeout: n.expireTimeout >= 0 ? n.expireTimeout : -1,
                desktopEntry: n.desktopEntry || "",
                hasImage: n.hasImage || false,
                actions: actionNames,
                ts: Date.now(),
                ref: n
            }
            var list = root.history.slice()
            list.unshift(entry)
            if (list.length > 50) list = list.slice(0, 50)
            root.history = list

            // Do Not Disturb holds everything; the quiet night (setting dnd-night) holds all
            // but the urgent ones. Held messages stay in the history.
            if (root.dndEnabled || (root.nightQuiet && urgencyLabel !== "critical")) {
                n.tracked = false
            }
        }
    }

    readonly property var tracked: notifServer.trackedNotifications

    Process {
        id: nightQuietProc
        command: [(Quickshell.env("XDG_CONFIG_HOME") || (Quickshell.env("HOME") + "/.config"))
                  + "/quickshell/scripts/wille-night.sh", "--quiet"]
        running: false
        stdout: StdioCollector {
            onStreamFinished: root.nightQuiet = this.text.trim() === "on"
        }
    }
    Timer {
        interval: 60000
        running: true
        repeat: true
        triggeredOnStart: true
        onTriggered: if (!nightQuietProc.running) nightQuietProc.running = true
    }

    // A burst from one application shows its newest cards and a count (services/NotifGroups.js).
    readonly property var popupRoles: {
        const items = root.tracked && root.tracked.values ? root.tracked.values : []
        const apps = []
        for (let i = 0; i < items.length; i++) apps.push(items[i] ? items[i].appName : "")
        return NotifGroups.collapse(apps, 2)
    }

    // ─── Persistent in-memory history (max 50, FIFO) ───
    property var history: []
    property bool dndEnabled: false
    // True during the night hours when the setting dnd-night is on (scripts/wille-night.sh --quiet).
    property bool nightQuiet: false
    // Every notification received since the shell started; the lock screen reads it to say
    // how many arrived while it was locked.
    property int received: 0

    // ─── IPC: expose history to the Control Center ───
    IpcHandler {
        target: "notifs"

        function getHistory(): string {
            var out = []
            for (var i = 0; i < root.history.length; i++) {
                var h = root.history[i]
                out.push({
                    id: h.id,
                    summary: h.summary,
                    body: h.body,
                    app: h.app,
                    appIcon: h.appIcon || "",
                    category: h.category || "",
                    urgency: h.urgency || "normal",
                    timeout: h.timeout >= 0 ? h.timeout : -1,
                    desktopEntry: h.desktopEntry || "",
                    hasImage: h.hasImage || false,
                    actions: h.actions || [],
                    ts: h.ts
                })
            }
            return JSON.stringify(out)
        }

        function getReceived(): int {
            return root.received
        }

        function getCount(): int {
            return root.history.length
        }

        function dismissAt(idx: int): void {
            if (idx < 0 || idx >= root.history.length) return
            var h = root.history[idx]
            if (h.ref) {
                try {
                    // If the notification has actions, invoke the first (default).
                    if (h.ref.actions && h.ref.actions.length > 0) {
                        h.ref.actions[0].invoke()
                    }
                    h.ref.dismiss()
                } catch(e) {}
            }
            var list = root.history.slice()
            list.splice(idx, 1)
            root.history = list
        }

        // Clear every message of one application (its appKey), without running their actions.
        function dismissApp(key: string): void {
            var list = []
            for (var i = 0; i < root.history.length; i++) {
                var h = root.history[i]
                if (NotifGroups.appKey(h.app) === key) {
                    if (h.ref) { try { h.ref.dismiss() } catch(e) {} }
                } else {
                    list.push(h)
                }
            }
            root.history = list
        }

        function clearAll(): void {
            for (var i = 0; i < root.history.length; i++) {
                var h = root.history[i]
                if (h.ref) { try { h.ref.dismiss() } catch(e) {} }
            }
            root.history = []
        }

        function setDnd(state: bool): void {
            root.dndEnabled = state
        }

        function getDnd(): bool {
            return root.dndEnabled
        }

        function getNightQuiet(): bool {
            return root.nightQuiet
        }

        function toggleDnd(): bool {
            root.dndEnabled = !root.dndEnabled
            return root.dndEnabled
        }
    }

    Variants {
        model: Quickshell.screens

        PanelWindow {
            id: panel
            required property ShellScreen modelData
            screen: modelData

            WlrLayershell.layer: WlrLayer.Overlay
            WlrLayershell.namespace: "notifications"
            WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
            WlrLayershell.exclusionMode: ExclusionMode.Ignore

            anchors {
                top: true
                left: true
                bottom: true
            }
            implicitWidth: root.notifWidth + root.leftMargin + 40
            color: "transparent"

            // ═══════════════════════════════════════════════════════════
            // INPUT MASK: capture clicks ONLY in the area
            // around the notification stack. When there are none,
            // The region becomes 0x0, so everything passes through.
            // ═══════════════════════════════════════════════════════════
            mask: Region {
                x: column.x
                y: column.y
                width: notifRepeater.count > 0 ? root.notifWidth : 0
                height: {
                    // Explicit dependency to force recalculation.
                    column.layoutTrigger;
                    let h = 0;
                    for (let i = 0; i < column.children.length; i++) {
                        const c = column.children[i];
                        if (c && c.isNotifItem === true && c.height > 0) {
                            h += c.height + root.notifSpacing;
                        }
                    }
                    return Math.max(0, h - root.notifSpacing);
                }
            }

            Item {
                id: column
                anchors.left: parent.left
                anchors.leftMargin: root.leftMargin
                anchors.top: parent.top
                anchors.topMargin: parent.height * root.topOffsetPercent / 100
                width: root.notifWidth
                height: parent.height - anchors.topMargin

                // Trigger to force reevaluation of the window mask.
                property int layoutTrigger: 0

                Repeater {
                    id: notifRepeater
                    model: root.tracked

                    onItemAdded: column.layoutTrigger++
                    onItemRemoved: column.layoutTrigger++

                    delegate: NotifItem {
                        required property var modelData
                        required property int index

                        notification: modelData
                        width: root.notifWidth
                        itemIndex: index

                        onHeightChanged: column.layoutTrigger++
                    }
                }
            }
        }
    }

    // ════════════════════════════════════════════════════════════════
    // Notification component.
    // ════════════════════════════════════════════════════════════════
    component NotifItem: Item {
        id: notif

        property var notification: null
        property int itemIndex: 0
        readonly property bool isNotifItem: true

        readonly property int urgency: notification ? notification.urgency : 1
        readonly property color accentColor: {
            if (urgency === 2) return Theme.alert;
            if (urgency === 0) return Theme.dim;
            return Theme.a1;
        }

        // Text on the accent colour: light on the grey tag, dark on cyan and orange.
        readonly property color accentInk: urgency === 0 ? Theme.fg : Theme.bg

        readonly property string urgencyLabel: {
            // Message precedence: routine, priority, flash.
            if (urgency === 2) return "FLASH";
            if (urgency === 0) return "ROUTINE";
            return "PRIORITY";
        }

        // Calculate Y by summing the heights of preceding siblings.
        y: {
            let acc = 0;
            const parentItem = parent;
            if (!parentItem) return 0;
            for (let i = 0; i < parentItem.children.length; i++) {
                const c = parentItem.children[i];
                if (c === notif) break;
                if (c && c.isNotifItem === true && c.height > 0) {
                    acc += c.height + root.notifSpacing;
                }
            }
            return acc;
        }

        Behavior on y {
            NumberAnimation { duration: Theme.durMed; easing.type: Easing.OutCubic }
        }

        // Older cards of a busy application wait out of sight; the newest one counts them.
        readonly property var role: root.popupRoles[itemIndex] || ({ hidden: false, extra: 0 })
        readonly property bool folded: role.hidden === true
        visible: !folded

        implicitHeight: folded ? 0 : card.implicitHeight
        height: implicitHeight

        state: "entering"

        states: [
            State {
                name: "entering"
                PropertyChanges { target: card; cardOpacity: 0; xOffset: -40 }
                PropertyChanges { target: scanLine; scanProgress: 0 }
            },
            State {
                name: "visible"
                PropertyChanges { target: card; cardOpacity: 1; xOffset: 0 }
                PropertyChanges { target: scanLine; scanProgress: 1 }
            },
            State {
                name: "closing"
                PropertyChanges { target: card; cardOpacity: 0; xOffset: 30 }
            }
        ]

        transitions: [
            Transition {
                from: "entering"; to: "visible"
                ParallelAnimation {
                    NumberAnimation {
                        target: card; property: "xOffset"
                        duration: Theme.durReveal; easing.type: Easing.OutCubic
                    }
                    NumberAnimation {
                        target: card; property: "cardOpacity"
                        duration: Theme.durMed
                    }
                    NumberAnimation {
                        target: scanLine; property: "scanProgress"
                        from: 0; to: 1
                        duration: 550; easing.type: Easing.OutQuad
                    }
                }
            },
            Transition {
                from: "visible"; to: "closing"
                SequentialAnimation {
                    NumberAnimation {
                        target: card; property: "xShake"
                        from: 0; to: 6; duration: 50
                    }
                    NumberAnimation {
                        target: card; property: "xShake"
                        from: 6; to: -4; duration: 50
                    }
                    NumberAnimation {
                        target: card; property: "xShake"
                        from: -4; to: 0; duration: 50
                    }
                    ParallelAnimation {
                        NumberAnimation {
                            target: card; property: "xOffset"
                            duration: Theme.durMed; easing.type: Easing.InCubic
                        }
                        NumberAnimation {
                            target: card; property: "cardOpacity"
                            duration: Theme.durMed
                        }
                    }
                    ScriptAction {
                        script: {
                            if (notif.notification) notif.notification.dismiss();
                        }
                    }
                }
            }
        ]

        Timer {
            id: closeTimer
            running: notif.state === "visible"
            repeat: false
            interval: {
                if (!notif.notification) return root.defaultTimeout;
                const t = notif.notification.expireTimeout;
                if (t < 0 || t === 0) {
                    return notif.urgency === 2 ? root.criticalTimeout : root.defaultTimeout;
                }
                return t;
            }
            onTriggered: notif.state = "closing"
        }

        // Transition from entering → visible on mount. A timer belongs to the card and dies with
        // it; a closure handed to Qt.callLater could run after the card is gone, which Qt reports
        // as "Attempted to evaluate an expression in an invalid context".
        Timer {
            interval: 0
            running: true
            onTriggered: if (notif.state === "entering") notif.state = "visible"
        }

        Rectangle {
            id: card
            property real xOffset: 0
            property real xShake: 0
            property real cardOpacity: 0

            x: xOffset + xShake
            opacity: cardOpacity
            width: parent.width
            implicitHeight: contentCol.implicitHeight + 12

            color: Theme.black
            border.color: notif.urgency === 2 ? Theme.alert : Theme.line
            border.width: 1

            // Colored left border.
            Rectangle {
                anchors.left: parent.left
                anchors.top: parent.top
                anchors.bottom: parent.bottom
                width: 3
                color: notif.accentColor
            }

            // Entry scanline.
            Rectangle {
                id: scanLine
                property real scanProgress: 0

                x: scanProgress * parent.width - 40
                y: 0
                width: 80
                height: parent.height
                gradient: Gradient {
                    orientation: Gradient.Horizontal
                    GradientStop { position: 0.0; color: "transparent" }
                    GradientStop { position: 0.5; color: Qt.alpha(Theme.a1, 0.25) }
                    GradientStop { position: 1.0; color: "transparent" }
                }
                opacity: scanProgress > 0 && scanProgress < 1 ? 1 : 0
                Behavior on opacity { NumberAnimation { duration: Theme.durFast } }
                clip: true
                z: 2
            }

            ColumnLayout {
                id: contentCol
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.top: parent.top
                anchors.leftMargin: 14
                anchors.rightMargin: 12
                anchors.topMargin: 10
                spacing: 6
                z: 1

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8

                    Rectangle {
                        Layout.preferredWidth: urgLabel.implicitWidth + 10
                        Layout.preferredHeight: 14
                        color: notif.accentColor

                        Text {
                            id: urgLabel
                            anchors.centerIn: parent
                            text: notif.urgencyLabel
                            color: notif.accentInk
                            font.family: "Iosevka"
                            font.pixelSize: 8
                            font.weight: Font.Medium
                            font.letterSpacing: 2
                        }
                    }

                    Text {
                        Layout.fillWidth: true
                        text: (notif.notification
                              ? (notif.notification.appName || "SYSTEM").toUpperCase()
                              : "SYSTEM") + (notif.role.extra > 0 ? "  +" + notif.role.extra + " MORE" : "")
                        color: Theme.dim
                        font.family: "Iosevka"
                        font.pixelSize: 8
                        font.letterSpacing: 2
                        elide: Text.ElideRight
                    }

                    Text {
                        text: {
                            const d = new Date();
                            const p = n => String(n).padStart(2, '0');
                            return `${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`;
                        }
                        color: Theme.dim
                        font.family: "Iosevka"
                        font.pixelSize: 8
                        font.letterSpacing: 1
                    }

                    Rectangle {
                        Layout.preferredWidth: 16
                        Layout.preferredHeight: 14
                        color: closeMouse.containsMouse ? notif.accentColor : "transparent"
                        border.color: Theme.a1
                        border.width: 1

                        Behavior on color { ColorAnimation { duration: Theme.durFast } }

                        Text {
                            anchors.centerIn: parent
                            text: "✕"
                            color: closeMouse.containsMouse ? notif.accentInk : Theme.a1
                            font.family: "Iosevka"
                            font.pixelSize: 9
                            Behavior on color { ColorAnimation { duration: Theme.durFast } }
                        }

                        MouseArea {
                            id: closeMouse
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: notif.state = "closing"
                        }
                    }
                }

                Rectangle {
                    Layout.fillWidth: true
                    Layout.preferredHeight: 1
                    color: Theme.a1
                    opacity: 0.2
                }

                // Content area: image on the left and text on the right.
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 12

                    // ═══ THUMBNAIL (image or icon) ═══
                    Item {
                        id: imageWrap
                        Layout.preferredWidth: 64
                        Layout.preferredHeight: 64
                        Layout.alignment: Qt.AlignTop

                        readonly property string imageSource: {
                            if (!notif.notification) return "";
                            // Prefer the embedded image, then appIcon.
                            const img = notif.notification.image || "";
                            if (img.length > 0) return img;
                            const appIcon = notif.notification.appIcon || "";
                            if (appIcon.length > 0) {
                                // If it is an absolute path.
                                if (appIcon.startsWith("/") || appIcon.startsWith("file://")) {
                                    return appIcon;
                                }
                                // Otherwise it is a theme icon name.
                                return Quickshell.iconPath(appIcon, true);
                            }
                            return "";
                        }

                        visible: imageSource.length > 0

                        // Wille-styled frame.
                        Rectangle {
                            anchors.fill: parent
                            color: "transparent"
                            border.color: Theme.a1
                            border.width: 1
                        }

                        // ID badge in the upper-left corner.
                        Rectangle {
                            anchors.top: parent.top
                            anchors.left: parent.left
                            width: 14
                            height: 10
                            color: notif.accentColor
                            z: 2

                            Text {
                                anchors.centerIn: parent
                                text: String(notif.itemIndex + 1).padStart(2, '0')
                                color: notif.accentInk
                                font.family: "Iosevka"
                                font.pixelSize: 7
                                font.letterSpacing: 0.5
                            }
                        }

                        // Image.
                        Image {
                            anchors.fill: parent
                            anchors.margins: 2
                            source: imageWrap.imageSource
                            fillMode: Image.PreserveAspectCrop
                            asynchronous: true
                            cache: true
                            sourceSize.width: 128
                            sourceSize.height: 128
                            smooth: true
                            visible: status === Image.Ready
                        }

                        // Small decorative corner markers.
                        Repeater {
                            model: 4
                            delegate: Item {
                                required property int index
                                width: 4
                                height: 4
                                x: (index % 2 === 0) ? 0 : parent.width - 4
                                y: (index < 2) ? 0 : parent.height - 4
                                z: 3

                                Rectangle {
                                    anchors.top: parent.top
                                    anchors.left: (parent.parent.x === 0 || index % 2 === 0) ? parent.left : undefined
                                    anchors.right: (index % 2 === 1) ? parent.right : undefined
                                    width: 4
                                    height: 1
                                    color: notif.accentColor
                                    visible: index === 0 || index === 1
                                }
                            }
                        }
                    }

                    // ═══ TEXT ═══
                    ColumnLayout {
                        Layout.fillWidth: true
                        Layout.alignment: Qt.AlignTop
                        spacing: 4

                        Text {
                            Layout.fillWidth: true
                            text: notif.notification ? notif.notification.summary : ""
                            color: Theme.fg
                            font.family: "Inter"
                            font.pixelSize: 13
                            font.weight: Font.Medium
                            font.letterSpacing: 0.8
                            wrapMode: Text.WordWrap
                            maximumLineCount: 2
                            elide: Text.ElideRight
                            visible: text.length > 0
                        }

                        Text {
                            Layout.fillWidth: true
                            text: notif.notification ? notif.notification.body : ""
                            color: Theme.a1
                            font.family: "Inter"
                            font.pixelSize: 11
                            font.weight: Font.Light
                            font.letterSpacing: 0.3
                            wrapMode: Text.WordWrap
                            maximumLineCount: 4
                            elide: Text.ElideRight
                            textFormat: Text.PlainText
                            visible: text.length > 0
                            lineHeight: 1.4
                        }
                    }
                }

                // Actions (the Repeater accepts the ObjectModel directly).
                RowLayout {
                    Layout.fillWidth: true
                    Layout.topMargin: 4
                    spacing: 6
                    visible: actionRepeater.count > 0

                    Repeater {
                        id: actionRepeater
                        model: notif.notification ? notif.notification.actions : null

                        delegate: Rectangle {
                            required property var modelData

                            Layout.preferredHeight: 22
                            Layout.preferredWidth: actionText.implicitWidth + 16
                            color: actMouse.containsMouse ? Theme.a1 : "transparent"
                            border.color: Theme.a1
                            border.width: 1

                            Behavior on color { ColorAnimation { duration: Theme.durFast } }

                            Text {
                                id: actionText
                                anchors.centerIn: parent
                                text: `▸ ${(modelData && modelData.text ? modelData.text : "").toUpperCase()}`
                                color: actMouse.containsMouse ? Theme.bg : Theme.a1
                                font.family: "Iosevka"
                                font.pixelSize: 9
                                font.letterSpacing: 1.5
                                Behavior on color { ColorAnimation { duration: Theme.durFast } }
                            }

                            MouseArea {
                                id: actMouse
                                anchors.fill: parent
                                hoverEnabled: true
                                cursorShape: Qt.PointingHandCursor
                                onClicked: {
                                    if (modelData && modelData.invoke) modelData.invoke();
                                    notif.state = "closing";
                                }
                            }
                        }
                    }
                }

                Item { Layout.preferredHeight: 4 }
            }

            // Timeout progress bar.
            Rectangle {
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.bottom: parent.bottom
                anchors.leftMargin: 3
                height: 1
                color: notif.accentColor
                opacity: 0.3
                z: 1

                Rectangle {
                    id: progressBar
                    anchors.left: parent.left
                    anchors.top: parent.top
                    anchors.bottom: parent.bottom
                    width: parent.width
                    color: notif.accentColor

                    NumberAnimation on width {
                        from: progressBar.parent.width
                        to: 0
                        duration: closeTimer.interval
                        running: notif.state === "visible"
                    }
                }
            }

            // Hover over the card → pause the timer.
            MouseArea {
                anchors.fill: parent
                hoverEnabled: true
                acceptedButtons: Qt.MiddleButton
                propagateComposedEvents: true
                z: 0

                onEntered: closeTimer.stop()
                onExited: {
                    if (notif.state === "visible") closeTimer.restart();
                }
                onClicked: (m) => {
                    if (m.button === Qt.MiddleButton) notif.state = "closing";
                }
            }
        }
    }
}
