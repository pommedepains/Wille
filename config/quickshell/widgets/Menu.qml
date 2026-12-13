import QtQuick
import Quickshell
import Quickshell.Io
import "../components"
import "../services/AppSearch.js" as AppSearch
import "../theme"

Item {
    id: root

    readonly property int lw: 980
    readonly property int lh: 600
    property real screenW: 1920
    property real screenH: 1080

    property bool   menuOpen:        false
    property bool   wipeHideRunning: false  // stays true during the closing animation
    property string currentCat: "all"
    property string searchQuery: ""
    property int    focusIdx:   -1
    property string clockStr:   "--:--:--"

    implicitWidth:  screenW
    implicitHeight: screenH

    // Palette.
    readonly property color paper:    "#0a0a0a"   // opaque: no transparency
    readonly property color ink:       "#1ec8f0"
    readonly property color inkStrong: "#e8e8e8"
    readonly property color inkSoft:   "#969ca2"
    readonly property color lineSoft:  Qt.rgba(30/255,200/255,240/255,0.15)
    readonly property color accent:    "#1559a2"

    // Keep the app-list typography local to this widget.
    FontLoader {
        id: menuRegularFont
        source: Qt.resolvedUrl("../assets/fonts/ibm-plex-mono/IBMPlexMono-Regular.ttf")
    }
    FontLoader {
        id: menuMediumFont
        source: Qt.resolvedUrl("../assets/fonts/ibm-plex-mono/IBMPlexMono-Medium.ttf")
    }
    readonly property string listFont: menuRegularFont.status === FontLoader.Ready
                                       ? menuRegularFont.name : Theme.mono
    readonly property string listNameFont: menuMediumFont.status === FontLoader.Ready
                                           ? menuMediumFont.name : root.listFont

    // Apps
    property var  apps: []
    property bool appsLoaded: false

    readonly property var catLabels: ({
        "all":"ALL","dev":"DEVELOP","sys":"SYSTEM","net":"NETWORK",
        "media":"MEDIA","office":"OFFICE","graphics":"GRAPHICS",
        "games":"GAMES","other":"OTHER",
        "pinned":"PINNED","recent":"RECENT","hidden":"HIDDEN"
    })

    readonly property var catOrder: ["all","dev","sys","net","media","office","graphics","games","other"]

    // How many applications each list holds (a hidden one counts only under HIDDEN).
    readonly property var counts: {
        var c = {"all": 0, "pinned": 0, "recent": 0, "hidden": 0}
        var recent = 0
        for (var i = 0; i < apps.length; i++) {
            var a = apps[i]
            if (a.hidden) { c.hidden++; continue }
            c.all++
            c[a.cat] = (c[a.cat] || 0) + 1
            if (a.pinned >= 0) c.pinned++
            if (a.last > 0) recent++
        }
        c.recent = Math.min(recent, AppSearch.RECENT_LIMIT)
        return c
    }

    // ALL, the two personal lists, the categories that have something, then HIDDEN
    // when you hid something.
    readonly property var catKeys: {
        var keys = ["all", "pinned", "recent"]
        for (var i = 0; i < catOrder.length; i++)
            if (catOrder[i] !== "all" && counts[catOrder[i]] > 0) keys.push(catOrder[i])
        if (counts.hidden > 0) keys.push("hidden")
        return keys
    }

    // A list that empties (the last hidden app shown again) falls back to ALL.
    onCatKeysChanged: if (catKeys.indexOf(currentCat) < 0) currentCat = "all"

    // A thin gap in the sidebar before the categories and before HIDDEN.
    function gapBefore(key) {
        return key === "hidden" || (catKeys.length > 3 && key === catKeys[3])
    }

    // Best match first (name, generic name, keywords, id, comment; accents and case
    // ignored, every word must match); with nothing typed, the most used first.
    readonly property var filteredApps: AppSearch.rank(apps, searchQuery, currentCat)

    // apps.py reads the .desktop files, keeps a cache and the launch counts.
    readonly property string appsScript: Qt.resolvedUrl("../apps.py").toString().replace("file://", "")

    // ── Read .desktop entries (apps.py --list, a JSON array) ──
    Process {
        id: desktopReader
        command: ["python3", "-S", root.appsScript, "--list"]
        running: false
        stdout: StdioCollector {
            onStreamFinished: {
                var entries = []
                try {
                    entries = JSON.parse(this.text)
                } catch (e) {
                    console.warn("Menu: apps.py gave no usable list: " + e)
                }
                var result = []
                for (var i = 0; i < entries.length; i++) {
                    var e = entries[i]
                    if (!e || !e.name || !e.id) continue
                    var cat = e.cat || "other"
                    var nl = e.name.toLowerCase()
                    var ico = "·"
                    if (/terminal|kitty|alacritty|console/.test(nl)) ico = "▸"
                    else if (/firefox|chromium|browser/.test(nl))     ico = "○"
                    else if (/nvim|vim|editor|code|helix/.test(nl))   ico = "⌥"
                    else if (/file|yazi|ranger/.test(nl))             ico = "▤"
                    else if (/btop|htop|monitor/.test(nl))            ico = "▲"
                    else if (/music|audio|pulse/.test(nl))            ico = "♪"
                    else if (/video|mpv|vlc/.test(nl))                ico = "▶"
                    else if (/lock|hyprlock/.test(nl))                ico = "⬡"
                    else if (/libre|office|calc|writer/.test(nl))     ico = "≡"
                    else if (/gimp|inkscape|image/.test(nl))          ico = "⬜"
                    else if (cat === "dev")      ico = "⌥"
                    else if (cat === "net")      ico = "○"
                    else if (cat === "media")    ico = "▶"
                    else if (cat === "sys")      ico = "◈"
                    else if (cat === "office")   ico = "≡"

                    e.listNo    = String(i + 1).padStart(2, "0")
                    e.desktopId = e.id
                    e.icon      = ico
                    result.push(e)
                }
                // Keep the list on screen if a reload came back empty by accident.
                if (result.length > 0 || root.apps.length === 0) root.apps = result
                root.appsLoaded = true
            }
        }
    }

    function reloadApps() {
        if (!desktopReader.running) desktopReader.running = true
    }

    // One Process — use sh -c for the complete command.
    Process {
        id: launchProc
        property string pending: ""
        command: ["sh", "-c", pending]
        running: false
    }

    // Start an app by its desktop id. apps.py parses Exec= properly (field codes, quotes,
    // Terminal=true, Path=), detaches it, notes the launch for the ranking and logs a
    // failure in the logbook.
    function launchApp(desktopId) {
        if (!desktopId) return
        Quickshell.execDetached(["python3", "-S", root.appsScript, "--launch", desktopId])
        root.closeMenu()
    }

    // ── Pin and hide (apps.py keeps them in app-menu.json) ──
    Process {
        id: menuProc
        property var args: []
        command: ["python3", "-S", root.appsScript].concat(args)
        running: false
        onExited: root.reloadApps()
    }

    function changeMenu(args) {
        if (menuProc.running) return
        menuProc.args = args
        menuProc.running = true
    }

    function togglePin(app) {
        if (!app || app.hidden) return
        changeMenu([app.pinned >= 0 ? "--unpin" : "--pin", app.desktopId])
    }

    function toggleHidden(app) {
        if (!app) return
        changeMenu([app.hidden ? "--unhide" : "--hide", app.desktopId])
    }

    // CTRL+UP / CTRL+DOWN: move the highlighted pinned application, in the PINNED list.
    function moveFocused(direction) {
        var app = filteredApps[focusIdx]
        if (!app || app.pinned < 0 || currentCat !== "pinned" || searchQuery !== "") return
        changeMenu(["--move", app.desktopId, direction])
        focusIdx = Math.max(0, Math.min(filteredApps.length - 1, focusIdx + (direction === "up" ? -1 : 1)))
    }

    readonly property string emptyText: {
        if (searchQuery !== "") return "▸ NO RESULTS"
        if (currentCat === "pinned") return "▸ NOTHING PINNED — RIGHT-CLICK OR CTRL+P"
        if (currentCat === "recent") return "▸ NOTHING STARTED YET"
        if (currentCat === "hidden") return "▸ NOTHING HIDDEN"
        return "▸ NO RESULTS"
    }

    // The phone panel (KDE Connect), in place of the menu.
    function openPhone() {
        Quickshell.execDetached(["qs", "ipc", "call", "phone", "show"])
        root.closeMenu()
    }

    // Launch a direct command (footer).
    function launch(cmd) {
        if (!cmd || cmd === "") return
        launchProc.pending = "nohup " + cmd + " > /dev/null 2>&1 &"
        launchProc.running = true
        root.closeMenu()
    }

    // The clock is only on screen while the menu is open: no wake-up every second otherwise.
    Timer {
        interval: 1000; running: root.menuOpen; repeat: true; triggeredOnStart: true
        onTriggered: {
            var d = new Date()
            root.clockStr = String(d.getHours()).padStart(2,"0") + ":"
                + String(d.getMinutes()).padStart(2,"0") + ":"
                + String(d.getSeconds()).padStart(2,"0")
        }
    }

    Timer {
        id: focusTimer; interval: 50; repeat: true; running: false
        property int attempts: 0
        onTriggered: {
            searchInput.forceActiveFocus()
            attempts++
            if (attempts >= 8) { running = false; attempts = 0 }
        }
    }

    Component.onCompleted: {
        var d = new Date()
        clockStr = String(d.getHours()).padStart(2,"0") + ":"
            + String(d.getMinutes()).padStart(2,"0") + ":"
            + String(d.getSeconds()).padStart(2,"0")
        reloadApps()
    }

    // ── Click-away area (no dimming behind the menu) ──
    MouseArea {
        anchors.fill: parent
        enabled: root.menuOpen
        onClicked: root.closeMenu()
    }

    // ── Panel host (clip + wipe) ──
    Item {
        id: panelHost
        property real closeOffset: 0
        x: (root.screenW - root.lw) / 2
        y: (root.screenH - root.lh) / 2
        width:  root.lw
        height: root.lh
        clip:   true
        visible: root.menuOpen || wipeReveal.running || wipeHide.running

        // Content.
        Rectangle {
            id:     panelContent
            anchors.fill: parent
            transform: Translate { x: panelHost.closeOffset }
            color:  root.paper
            border.color: root.ink; border.width: 1

            // Click anywhere to focus search.
            MouseArea {
                anchors.fill: parent; z: -1
                onClicked: searchInput.forceActiveFocus()
                propagateComposedEvents: true
            }

            // Scan line
            Rectangle {
                id: scanLine; x:0; width:root.lw; height:2; z:20; opacity:0
                gradient: Gradient {
                    orientation: Gradient.Horizontal
                    GradientStop { position:0.0; color:"transparent" }
                    GradientStop { position:0.5; color:root.accent }
                    GradientStop { position:1.0; color:"transparent" }
                }
                NumberAnimation on y {
                    id: scanAnim; from:0; to:root.lh; duration:700; running:false
                    easing.type: Easing.Linear
                    onStarted:  scanLine.opacity = 1
                    onFinished: scanLine.opacity = 0
                }
            }

            // ── HEADER ──
            Item {
                id: header
                width: parent.width
                height: 52

                Row {
                    anchors { left:parent.left; leftMargin:24; verticalCenter:parent.verticalCenter }
                    spacing: 14

                    Item {
                        width: systemLabel.implicitWidth + 24
                        height: 28
                        Text {
                            id: systemLabel
                            anchors.centerIn: parent
                            text: "SYSTEM"
                            font.family: Theme.mono
                            font.pixelSize: 12
                            font.letterSpacing: 3
                            font.weight: Font.Medium
                            color: root.inkStrong
                        }
                        Rectangle { x:0; y:0; width:7; height:1; color:root.ink }
                        Rectangle { x:0; y:0; width:1; height:7; color:root.ink }
                        Rectangle { x:parent.width-7; y:parent.height-1; width:7; height:1; color:root.ink }
                        Rectangle { x:parent.width-1; y:parent.height-7; width:1; height:7; color:root.ink }
                    }
                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        text: "//"
                        font.family: Theme.mono
                        font.pixelSize: 11
                        color: root.ink
                    }
                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        text: "SYSTEM"
                        font.family: Theme.mono
                        font.pixelSize: 11
                        font.letterSpacing: 2
                        color: "#a0a5aa"
                    }
                }

                Row {
                    anchors { right:parent.right; rightMargin:24; verticalCenter:parent.verticalCenter }
                    spacing: 18

                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        text: "SYSTEM-03"
                        font.family: Theme.mono
                        font.pixelSize: 10
                        font.letterSpacing: 2
                        color: root.ink
                    }
                    Rectangle {
                        anchors.verticalCenter: parent.verticalCenter
                        width: 1; height: 14
                        color: Qt.alpha(root.ink, 0.4)
                    }
                    Row {
                        anchors.verticalCenter: parent.verticalCenter
                        spacing: 7
                        Text {
                            anchors.verticalCenter: parent.verticalCenter
                            text: root.appsLoaded ? String(root.apps.length).padStart(2, "0") : "--"
                            font.family: Theme.mono
                            font.pixelSize: 11
                            color: root.inkStrong
                        }
                        Text {
                            anchors.verticalCenter: parent.verticalCenter
                            text: "APPS"
                            font.family: Theme.mono
                            font.pixelSize: 9
                            font.letterSpacing: 1.5
                            color: root.inkSoft
                        }
                    }
                    Rectangle {
                        anchors.verticalCenter: parent.verticalCenter
                        width: 1; height: 14
                        color: Qt.alpha(root.ink, 0.4)
                    }
                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        text: root.clockStr
                        font.family: Theme.mono
                        font.pixelSize: 11
                        font.letterSpacing: 1
                        color: "#a6abb0"
                    }
                }
                Rectangle { anchors.bottom:parent.bottom; width:parent.width; height:1; color:root.lineSoft }
            }

            // ── BODY ──
            Item {
                id: body
                anchors { top:header.bottom; bottom:footer.top }
                width: parent.width

                // Sidebar
                Item {
                    id:sidebar; width:160; height:parent.height
                    Rectangle { anchors.right:parent.right; width:1; height:parent.height; color:root.lineSoft }
                    Column {
                        anchors { top:parent.top; topMargin:16 }
                        width:parent.width

                        Repeater {
                            model: root.catKeys
                            delegate: Item {
                                id: catRow
                                width:160
                                readonly property int gap: root.gapBefore(modelData) ? 10 : 0
                                height: 30 + gap
                                property bool isActive: root.currentCat === modelData

                                Rectangle {
                                    visible: catRow.gap > 0
                                    x: 22; y: 4; width: parent.width - 44; height: 1; color: root.lineSoft
                                }
                                Rectangle {
                                    anchors { left:parent.left; right:parent.right; bottom:parent.bottom }
                                    height: 30
                                    color: parent.isActive ? root.ink : (catMA.containsMouse ? Qt.rgba(232/255,232/255,232/255,0.05) : "transparent")
                                    Behavior on color { ColorAnimation { duration:Theme.durFast } }
                                }
                                Row {
                                    anchors { left:parent.left; leftMargin:22; bottom:parent.bottom; bottomMargin:(30 - implicitHeight) / 2 }
                                    spacing:8
                                    Rectangle {
                                        anchors.verticalCenter:parent.verticalCenter
                                        width: catMA.containsMouse || parent.parent.isActive ? 10 : 4; height:1
                                        color: parent.parent.isActive ? root.paper : root.inkSoft
                                        Behavior on width { NumberAnimation { duration:Theme.durMed; easing.type:Easing.OutQuart } }
                                        Behavior on color { ColorAnimation { duration:Theme.durFast } }
                                    }
                                    Text {
                                        anchors.verticalCenter:parent.verticalCenter
                                        text: root.catLabels[modelData] || modelData.toUpperCase()
                                        font.pixelSize:10; font.letterSpacing:2
                                        color: parent.parent.isActive ? root.paper : (catMA.containsMouse ? root.inkStrong : root.inkSoft)
                                        Behavior on color { ColorAnimation { duration:Theme.durFast } }
                                    }
                                }
                                Text {
                                    anchors { right:parent.right; rightMargin:12; bottom:parent.bottom; bottomMargin:(30 - implicitHeight) / 2 }
                                    text: String(root.counts[modelData] || 0).padStart(2,"0")
                                    font.pixelSize:9; font.letterSpacing:1
                                    color: parent.isActive ? Qt.rgba(30/255,200/255,240/255,0.20) : Qt.rgba(30/255,200/255,240/255,0.12)
                                }
                                MouseArea { id:catMA; anchors.fill:parent; hoverEnabled:true
                                    onClicked: { root.currentCat=modelData; root.focusIdx=-1; searchInput.forceActiveFocus() } }
                            }
                        }

                        Item {
                            width:160; height:48
                            Column {
                                anchors { left:parent.left; leftMargin:22; bottom:parent.bottom; bottomMargin:6 }
                                spacing:4
                                Text {
                                    text: root.filteredApps.length + "/" + root.counts.all + " NODES"
                                    font.family: root.listNameFont
                                    font.pixelSize: 10
                                    font.weight: Font.Medium
                                    font.letterSpacing: 1
                                    font.hintingPreference: Font.PreferFullHinting
                                    renderType: Text.NativeRendering
                                    color: root.inkSoft
                                }
                                Rectangle {
                                    width:72; height:2; color:root.lineSoft
                                    Rectangle {
                                        height:parent.height; color:root.accent
                                        SequentialAnimation on x { running:root.menuOpen; loops:Animation.Infinite
                                            NumberAnimation { from:0; to:44; duration:1400; easing.type:Easing.InOutSine }
                                            NumberAnimation { from:44; to:0; duration:1400; easing.type:Easing.InOutSine } }
                                        SequentialAnimation on width { running:root.menuOpen; loops:Animation.Infinite
                                            NumberAnimation { from:10; to:28; duration:1400; easing.type:Easing.InOutSine }
                                            NumberAnimation { from:28; to:10; duration:1400; easing.type:Easing.InOutSine } }
                                    }
                                }
                            }
                        }
                    }
                }

                // Right panel
                Item {
                    anchors { left:sidebar.right; right:parent.right; top:parent.top; bottom:parent.bottom }
                    Column {
                        anchors.fill:parent

                        // Search
                        Item {
                            width:parent.width; height:46
                            Rectangle {
                                anchors { fill:parent; leftMargin:14; rightMargin:14; topMargin:7; bottomMargin:7 }
                                color: "transparent"
                                border.width: 1
                                border.color: Qt.alpha(root.ink, 0.42)
                                Rectangle {
                                    anchors { left:parent.left; top:parent.top; bottom:parent.bottom }
                                    width: 3
                                    color: root.ink
                                }
                            }
                            Row {
                                anchors { left:parent.left; right:parent.right; verticalCenter:parent.verticalCenter
                                          leftMargin:24; rightMargin:24 }
                                spacing:10
                                Text { anchors.verticalCenter:parent.verticalCenter; text:"▸"; font.family:root.listFont; font.pixelSize:13; color:root.ink }
                                FocusScope {
                                    id:searchScope; width:parent.width-60; height:30
                                    anchors.verticalCenter:parent.verticalCenter
                                    focus: root.menuOpen

                                    TextInput {
                                        id:           searchInput
                                        anchors.fill: parent
                                        verticalAlignment: TextInput.AlignVCenter
                                        font.family:root.listFont
                                        font.pixelSize:15; font.weight:Font.Normal
                                        color:        root.inkStrong
                                        cursorVisible:activeFocus
                                        focus:        true
                                        selectByMouse:true
                                        text:         root.searchQuery

                                        onTextEdited: { root.searchQuery=text; root.focusIdx=0 }

                                        Keys.onEscapePressed: root.closeMenu()
                                        Keys.onUpPressed: (event) => {
                                            if (event.modifiers & Qt.ControlModifier) { root.moveFocused("up"); return }
                                            root.focusIdx=Math.max(0,root.focusIdx-1)
                                            appList.positionViewAtIndex(root.focusIdx, ListView.Contain)
                                        }
                                        Keys.onDownPressed: (event) => {
                                            if (event.modifiers & Qt.ControlModifier) { root.moveFocused("down"); return }
                                            root.focusIdx=Math.min(root.filteredApps.length-1,root.focusIdx+1)
                                            appList.positionViewAtIndex(root.focusIdx, ListView.Contain)
                                        }
                                        // CTRL+P pins or unpins the highlighted application, CTRL+H hides or
                                        // shows it again, CTRL+UP / CTRL+DOWN move a pinned one.
                                        Keys.onPressed: (event) => {
                                            if (!(event.modifiers & Qt.ControlModifier)) return
                                            if (event.key === Qt.Key_P) {
                                                root.togglePin(root.filteredApps[root.focusIdx]); event.accepted = true
                                            } else if (event.key === Qt.Key_H) {
                                                root.toggleHidden(root.filteredApps[root.focusIdx]); event.accepted = true
                                            }
                                        }
                                        Keys.onReturnPressed: {
                                            var a=root.filteredApps[root.focusIdx]
                                            if(a) root.launchApp(a.desktopId)
                                        }

                                        Text {
                                            visible:parent.text===""
                                            anchors.verticalCenter:parent.verticalCenter
                                            text:"Search application…"
                                            font:searchInput.font
                                            color:"#8d9399"
                                        }
                                    }
                                }
                            }
                            Rectangle { anchors.bottom:parent.bottom; width:parent.width; height:1; color:root.lineSoft }
                        }

                        // List
                        ListView {
                            id:appList; width:parent.width; height:parent.parent.height-46
                            clip:true; model:root.filteredApps; keyNavigationEnabled:false

                            HoverHandler {
                                parent: appList
                                // Watch the viewport, not individual rows or the scrolling content.
                                onHoveredChanged: {
                                    if (!hovered) root.focusIdx = -1
                                }
                            }

                            delegate: Item {
                                id:appDelegate; width:appList.width; height:46
                                readonly property var app: modelData
                                property bool isFocused: index===root.focusIdx

                                Rectangle {
                                    anchors.fill:parent; color:root.ink
                                    opacity: appDelegate.isFocused ? 1 : 0
                                    Behavior on opacity { NumberAnimation { duration:Theme.durFast } }
                                }
                                Rectangle {
                                    anchors { fill:parent; leftMargin:6; rightMargin:6; topMargin:5; bottomMargin:5 }
                                    color: "transparent"
                                    border.width: 1
                                    border.color: Qt.rgba(10/255,10/255,10/255,0.38)
                                    opacity: appDelegate.isFocused ? 1 : 0
                                    Behavior on opacity { NumberAnimation { duration:Theme.durFast } }
                                }

                                Item {
                                    id: appRow
                                    z: 2   // above the row's click area, so its buttons get their clicks
                                    readonly property bool highlighted: appDelegate.isFocused
                                    anchors {
                                        left: parent.left
                                        right: parent.right
                                        verticalCenter: parent.verticalCenter
                                        leftMargin: appRow.highlighted ? 32 : 24
                                        rightMargin: 24
                                    }
                                    height: parent.height

                                    Behavior on anchors.leftMargin {
                                        NumberAnimation {
                                            duration: Theme.durMed
                                            easing.type: Easing.OutQuart
                                        }
                                    }

                                    // A pinned application carries a small diamond in the margin.
                                    Rectangle {
                                        visible: modelData.pinned >= 0
                                        x: -14; anchors.verticalCenter: parent.verticalCenter
                                        width: 5; height: 5; rotation: 45
                                        color: appRow.highlighted ? "#0a0a0a" : root.ink
                                    }

                                    Text {
                                        id: appId
                                        anchors {
                                            left: parent.left
                                            verticalCenter: parent.verticalCenter
                                        }
                                        width: 22
                                        text: modelData.listNo
                                        font.family: root.listFont
                                        font.pixelSize: 11
                                        font.letterSpacing: 0.4
                                        color: appRow.highlighted
                                               ? "#0a0a0a" : "#a4aaaf"
                                        Behavior on color { ColorAnimation { duration:Theme.durFast } }
                                    }

                                    Item {
                                        id: appIcon
                                        property color ink: appRow.highlighted ? "#0a0a0a" : root.ink
                                        anchors {
                                            left: appId.right
                                            leftMargin: 14
                                            verticalCenter: parent.verticalCenter
                                        }
                                        width: 28
                                        height: 28
                                        Behavior on ink { ColorAnimation { duration:Theme.durFast } }

                                        Rectangle { x:0; y:0; width:7; height:1; color:appIcon.ink }
                                        Rectangle { x:0; y:0; width:1; height:7; color:appIcon.ink }
                                        Rectangle { x:parent.width-7; y:parent.height-1; width:7; height:1; color:appIcon.ink }
                                        Rectangle { x:parent.width-1; y:parent.height-7; width:1; height:7; color:appIcon.ink }

                                        Text {
                                            anchors.centerIn: parent
                                            text: modelData.icon
                                            font.family: root.listFont
                                            font.pixelSize: 16
                                            color: appIcon.ink
                                        }
                                    }

                                    Row {
                                        id: appRightInfo
                                        anchors {
                                            right: parent.right
                                            verticalCenter: parent.verticalCenter
                                        }
                                        spacing: 14

                                        Row {
                                            id: rowActions
                                            anchors.verticalCenter: parent.verticalCenter
                                            spacing: 6
                                            visible: appRow.highlighted
                                            Repeater {
                                                model: [
                                                    { label: modelData.pinned >= 0 ? "UNPIN" : "PIN", act: "pin",  show: !modelData.hidden },
                                                    { label: modelData.hidden ? "SHOW" : "HIDE",       act: "hide", show: true }
                                                ]
                                                delegate: Rectangle {
                                                    required property var modelData
                                                    visible: modelData.show
                                                    width: visible ? actionText.implicitWidth + 14 : 0
                                                    height: 20
                                                    color: actionMA.containsMouse ? "#0a0a0a" : "transparent"
                                                    border.width: 1; border.color: "#0a0a0a"
                                                    Text {
                                                        id: actionText
                                                        anchors.centerIn: parent
                                                        text: parent.modelData.label
                                                        font.pixelSize: 9; font.letterSpacing: 1.5
                                                        color: actionMA.containsMouse ? root.ink : "#0a0a0a"
                                                    }
                                                    MouseArea {
                                                        id: actionMA; anchors.fill: parent; hoverEnabled: true
                                                        onClicked: {
                                                            if (parent.modelData.act === "pin") root.togglePin(appDelegate.app)
                                                            else root.toggleHidden(appDelegate.app)
                                                            searchInput.forceActiveFocus()
                                                        }
                                                    }
                                                }
                                            }
                                        }

                                        Text {
                                            // Stable per app, including while filtering the list.
                                            readonly property int labelVariant: (parseInt(modelData.listNo, 10) || 0) % 9
                                            anchors.verticalCenter: parent.verticalCenter
                                            anchors.verticalCenterOffset: [-1, -4, 2, 5, -2, 3, -5, 1, 0][labelVariant]
                                            rightPadding: [0, 30, 9, 44, 18, 4, 36, 13, 24][labelVariant]
                                            text: (root.catLabels[modelData.cat] || modelData.cat).toUpperCase()
                                            font.pixelSize: 9
                                            font.letterSpacing: [2.1, 1.1, 2.7, 1.5, 3.1, 1.8, 2.4, 1.3, 2.9][labelVariant]
                                            color: appRow.highlighted
                                                   ? Qt.rgba(10/255,10/255,10/255,0.65)
                                                   : root.inkSoft
                                            Behavior on color { ColorAnimation { duration:Theme.durFast } }
                                        }

                                        Rectangle {
                                            anchors.verticalCenter: parent.verticalCenter
                                            width: 6
                                            height: width
                                            rotation: 45
                                            color: "#0a0a0a"
                                            opacity: appRow.highlighted ? 1 : 0
                                            Behavior on opacity { NumberAnimation { duration:Theme.durFast } }
                                        }
                                    }

                                    Text {
                                        id: appName
                                        readonly property real room: appRightInfo.x - appIcon.x - appIcon.width - 34
                                        anchors {
                                            left: appIcon.right
                                            leftMargin: 14
                                            verticalCenter: parent.verticalCenter
                                        }
                                        width: Math.min(implicitWidth, Math.max(40, room))
                                        text: modelData.name
                                        elide: Text.ElideRight
                                        font.family: root.listNameFont
                                        font.pixelSize: 14
                                        font.letterSpacing: -0.25
                                        font.weight: Font.Medium
                                        color: appRow.highlighted
                                               ? "#0a0a0a" : root.ink
                                        Behavior on color { ColorAnimation { duration:Theme.durFast } }
                                    }

                                    // The generic name ("Web Browser") in muted text, when it adds something.
                                    Text {
                                        anchors {
                                            left: appName.right
                                            leftMargin: 10
                                            right: appRightInfo.left
                                            rightMargin: 20
                                            verticalCenter: parent.verticalCenter
                                        }
                                        visible: text !== "" && width > 24
                                        text: (modelData.generic && modelData.generic.toLowerCase() !== modelData.name.toLowerCase())
                                              ? modelData.generic : ""
                                        elide: Text.ElideRight
                                        font.family: root.listFont
                                        font.pixelSize: 11
                                        color: appRow.highlighted
                                               ? Qt.rgba(10/255,10/255,10/255,0.6)
                                               : root.inkSoft
                                        Behavior on color { ColorAnimation { duration:Theme.durFast } }
                                    }
                                }

                                MouseArea {
                                    id:appMA; anchors.fill:parent; hoverEnabled:true
                                    acceptedButtons: Qt.LeftButton | Qt.RightButton
                                    onEntered: root.focusIdx=index
                                    // Right click: pin or unpin.
                                    onClicked: (mouse) => {
                                        if (mouse.button === Qt.RightButton) root.togglePin(modelData)
                                        else root.launchApp(modelData.desktopId)
                                    }
                                }
                            }

                            Item {
                                visible: root.filteredApps.length===0 && root.appsLoaded
                                width:appList.width; height:60
                                Text { anchors.centerIn:parent; text: root.emptyText; font.pixelSize:10; font.letterSpacing:3; color:root.inkSoft; opacity:0.5 }
                            }
                        }
                    }
                }
            }

            // ── FOOTER ──
            Item {
                id: footer
                anchors.bottom: parent.bottom
                width: parent.width
                height: 44
                readonly property bool reducedMotion: Quickshell.env("WILLE_REDUCED_MOTION") === "1"
                Keys.onEscapePressed: root.closeMenu()
                Rectangle { anchors.top:parent.top; width:parent.width; height:1; color:root.lineSoft }

                Row {
                    id: launchActions
                    anchors { left:parent.left; leftMargin:24; verticalCenter:parent.verticalCenter }
                    spacing: 8
                    MenuFooterButton {
                        text: "TERMINAL"
                        reducedMotion: footer.reducedMotion
                        onClicked: root.launch("kitty")
                    }
                    MenuFooterButton {
                        text: "FILES"
                        reducedMotion: footer.reducedMotion
                        onClicked: root.launch("kitty -e yazi")
                    }
                    MenuFooterButton {
                        text: "PHONE"
                        reducedMotion: footer.reducedMotion
                        onClicked: root.openPhone()
                    }
                }

                Text {
                    anchors.centerIn: parent
                    text: "RIGHT-CLICK / CTRL+P  PIN      CTRL+H  HIDE"
                    font.pixelSize: 9; font.letterSpacing: 1.5
                    color: root.inkSoft; opacity: 0.6
                }

                Row {
                    id: sessionActions
                    anchors { right:parent.right; rightMargin:24; verticalCenter:parent.verticalCenter }
                    spacing: 8
                    MenuFooterButton {
                        text: "LOCK"
                        reducedMotion: footer.reducedMotion
                        onClicked: root.launch("${XDG_CONFIG_HOME:-$HOME/.config}/quickshell/lock.sh")
                    }
                    MenuFooterButton {
                        text: "SHUTDOWN"
                        reducedMotion: footer.reducedMotion
                        onClicked: root.launch("systemctl poweroff")
                    }
                    MenuFooterButton {
                        text: "RESTART"
                        reducedMotion: footer.reducedMotion
                        onClicked: root.launch("systemctl reboot")
                    }
                }
            }
        }

        // Wipe curtain — sibling of the content.
        CurtainSurface {
            id:wipeCurtain
            anchors{top:parent.top;bottom:parent.bottom}
            transform: Translate { x: panelHost.closeOffset }
            z:50; width:2; x:root.lw-2
        }
    }

    // ── ANIMATIONS WIPE ──
    SequentialAnimation {
        id: wipeReveal
        onStarted: {
            panelHost.visible = true
            panelHost.closeOffset = 0
            panelHost.x       = (root.screenW - root.lw) / 2 + root.lw + 2
            wipeCurtain.x     = 0
            wipeCurtain.width = root.lw
        }
        NumberAnimation {
            target:panelHost; property:"x"
            from:(root.screenW-root.lw)/2+root.lw+2; to:(root.screenW-root.lw)/2
            duration:Theme.durCover; easing.type:Easing.OutExpo
        }
        ParallelAnimation {
            NumberAnimation { target:wipeCurtain; property:"x";     from:0;       to:root.lw-2; duration:Theme.durReveal; easing.type:Easing.OutExpo }
            NumberAnimation { target:wipeCurtain; property:"width"; from:root.lw; to:2;         duration:Theme.durReveal; easing.type:Easing.OutExpo }
        }
        onFinished: {
            wipeCurtain.width = 0
            scanAnim.start()
            focusTimer.attempts = 0
            focusTimer.restart()
        }
    }

    ParallelAnimation {
        id: wipeHide
        // Match the preview: right-edge cover, then a clipped slide with overlap.
        // 780 ms total, matching the opening transition.
        onStarted: wipeCurtain.x = root.lw - wipeCurtain.width
        ParallelAnimation {
            NumberAnimation {
                target: wipeCurtain; property: "x"; to: 0; duration: Theme.durCover
                easing.type: Easing.BezierSpline
                easing.bezierCurve: Theme.curveCover
            }
            NumberAnimation {
                target: wipeCurtain; property: "width"; to: root.lw; duration: Theme.durCover
                easing.type: Easing.BezierSpline
                easing.bezierCurve: Theme.curveCover
            }
        }
        SequentialAnimation {
            PauseAnimation { duration: Theme.durMed }
            NumberAnimation {
                target: panelHost; property: "closeOffset"; to: root.lw * 1.02; duration: 510
                easing.type: Easing.BezierSpline
                easing.bezierCurve: Theme.curveCover
            }
        }
        onFinished: { panelHost.visible=false; root.wipeHideRunning=false }
    }

    // ── API ──
    function openMenu() {
        if (menuOpen) return
        menuOpen    = true
        searchQuery = ""
        focusIdx    = -1
        currentCat  = "all"
        // Sync TextInput text with the empty property.
        searchInput.text = ""
        // Read again at each opening: new installs and the latest launch counts show up.
        reloadApps()
        wipeHide.stop()
        wipeReveal.start()
    }

    function closeMenu() {
        if (!menuOpen) return
        menuOpen         = false
        wipeHideRunning  = true
        wipeReveal.stop()
        wipeHide.start()
    }
}
