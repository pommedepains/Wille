import QtQuick
import "../theme"

// ═════════════════════════════════════════════════════════════════════
//   The look of the taskbar: a thin handle on a screen edge that grows into a strip of
//   tiles, one per minimized window. It holds no state of its own and talks to no
//   program; widgets/Dock.qml feeds it and acts on its signals.
//
//   windows: the tiles, [{ address, app, title }] for a minimized window, and from dock.py
//            also { kind: "pinned", key, state: "open" | "away" | "closed", count } for a kept
//            application (a missing kind means a minimized window)
//   edge: "bottom" | "top" | "left" | "right"
//   expanded: whether the strip is open (otherwise only the handle shows)
//   hitZone: the rectangle that reacts to the mouse (handle plus strip), for the input mask
// ═════════════════════════════════════════════════════════════════════

Item {
    id: root

    property var windows: []
    property string edge: "bottom"
    property bool expanded: false
    property bool reducedMotion: false
    property bool thumbnails: false                    // try a live picture in the preview
    property string hoverAddress: ""                   // the tile under the pointer
    readonly property Item hitZone: zone
    readonly property bool hot: hover.hovered

    property string menuKey: ""                        // the tile whose right-click menu is open

    signal restoreRequested(string address)            // a minimized window was clicked
    signal activateRequested(string key)               // a kept application was clicked
    signal closeRequested(string address)
    signal restoreAllRequested()
    signal moveRequested(string key, int step)
    signal pinRequested(string address)
    signal unpinRequested(string key)

    function toggleMenu(key) { menuKey = menuKey === key ? "" : key }
    function closeMenu() { menuKey = "" }
    // A click: a minimized window comes back; a kept application is restored, focused or started.
    function activate(tile) {
        if ((tile.kind || "window") === "window") restoreRequested(tile.address)
        else activateRequested(tile.key)
    }
    function subtitle(tile) {
        if ((tile.kind || "window") !== "pinned") return tile.title || ""
        const more = tile.count > 1 ? "  \u00d7" + tile.count : ""
        if (tile.state === "closed") return "NOT RUNNING"
        return (tile.title || (tile.state === "away" ? "MINIMIZED" : "OPEN")) + more
    }
    function hint(tile) {
        if ((tile.kind || "window") === "window") return "CLICK RESTORE  \u00b7  MIDDLE CLICK CLOSE  \u00b7  RIGHT CLICK MORE"
        return (tile.state === "away" ? "CLICK RESTORE" : "CLICK FOCUS") + "  \u00b7  RIGHT CLICK MORE"
    }
    onHotChanged: if (!hot) closeMenu()
    onWindowsChanged: {
        // A menu for a tile that is gone closes with it.
        for (const w of windows) if ((w.key || ("win:" + w.address)) === menuKey) return
        menuKey = ""
    }

    readonly property bool horizontal: edge === "top" || edge === "bottom"
    readonly property int count: windows.length
    // The windows that are minimized right now (a kept application with no window is not).
    readonly property int awayCount: windows.filter(function(w) {
        return (w.kind || "window") === "window" || w.state === "away"
    }).length
    readonly property color ink: "#e8e8e8"
    readonly property color muted: "#969ca2"
    readonly property color accent: "#1ec8f0"
    readonly property color paper: Qt.rgba(0, 0, 0, 0.92)

    readonly property int peek: 12                     // the handle's thickness
    readonly property int handleLength: 140
    readonly property int pad: 10
    readonly property int gap: 6
    readonly property int headSize: 104                // the "MINIMIZED 03" label
    readonly property int allSize: 96                  // the "RESTORE ALL" button
    readonly property bool showAll: awayCount > 1

    // How big the tiles can be on this screen: they shrink before the strip runs off it.
    readonly property real room: (horizontal ? width : height) - 2 * pad - 60
    readonly property real fixedParts: headSize + (showAll ? allSize + gap : 0) + gap
    readonly property real tileMain: horizontal
        ? Math.max(60, Math.min(188, count > 0 ? (room - fixedParts - gap * count) / count : 188))
        : 190
    readonly property real tileCross: horizontal ? 40
        : Math.max(26, Math.min(40, count > 0 ? (room - fixedParts - gap * count) / count : 40))
    readonly property real tileW: horizontal ? tileMain : 190
    readonly property real tileH: horizontal ? 40 : tileCross

    // 0 closed, 1 open.
    property real prog: expanded ? 1 : 0
    Behavior on prog {
        NumberAnimation { duration: root.reducedMotion ? 0 : Theme.durMed; easing.type: Easing.OutQuart }
    }

    readonly property real barLength: horizontal ? bar.width : bar.height
    readonly property real barThick: horizontal ? bar.height : bar.width
    readonly property real alongNow: handleLength + prog * (Math.max(handleLength, barLength) - handleLength)
    readonly property real thickNow: peek + prog * barThick

    // ── Preview of the tile under the pointer: a card beside the strip, wiped open ──
    readonly property var hoverWindow: {
        // A kept application with no window has address "": it has nothing to show.
        if (hoverAddress === "") return null
        for (const w of windows) if (w.address === hoverAddress) return w
        return null
    }
    readonly property bool previewShown: expanded && prog > 0.6 && hoverWindow !== null && menuKey === ""
    property real wipe: previewShown ? 1 : 0
    Behavior on wipe {
        NumberAnimation { duration: root.reducedMotion ? 0 : Theme.durMed; easing.type: Easing.OutQuart }
    }
    function placePreview() {
        let tile = null
        for (let i = 0; i < windows.length; i++)
            if (windows[i].address === hoverAddress) tile = tiles.itemAt(i)
        if (!tile) return
        const at = tile.mapToItem(root, tile.width / 2, tile.height / 2)
        const gapToBar = 10
        if (horizontal) {
            preview.x = Math.max(8, Math.min(width - preview.width - 8, at.x - preview.width / 2))
            preview.y = edge === "bottom" ? zone.y - preview.height - gapToBar
                                          : zone.y + zone.height + gapToBar
        } else {
            preview.y = Math.max(8, Math.min(height - preview.height - 8, at.y - preview.height / 2))
            preview.x = edge === "left" ? zone.x + zone.width + gapToBar
                                        : zone.x - preview.width - gapToBar
        }
    }
    onHoverAddressChanged: placePreview()
    onProgChanged: if (hoverAddress !== "") placePreview()
    onWidthChanged: placePreview()
    onHeightChanged: placePreview()

    Item {
        id: preview
        objectName: "dockPreview"
        readonly property real full: 224
        width: full
        height: body.implicitHeight
        visible: root.wipe > 0.01
        clip: true
        // The card is wiped open from the side nearest the strip.
        Rectangle {
            id: sheet
            width: preview.width * root.wipe
            height: parent.height
            x: root.edge === "right" ? preview.width - width : 0
            clip: true
            color: root.paper
            border.width: 1
            border.color: Qt.alpha(root.accent, 0.55)

            Column {
                id: body
                x: root.edge === "right" ? sheet.width - preview.width : 0
                width: preview.width
                padding: 10
                spacing: 6
                Loader {
                    id: thumb
                    width: preview.width - 20
                    height: Math.round(width * 9 / 16)
                    active: root.thumbnails && root.previewShown
                    source: "DockThumb.qml"
                    visible: item !== null && item.ready
                    onLoaded: item.address = Qt.binding(function() { return root.hoverAddress })
                    // Nothing to show: the card stays text only.
                    onStatusChanged: if (status === Loader.Error) console.warn("DockBar: no window pictures here")
                }
                Text {
                    width: preview.width - 20
                    text: root.hoverWindow ? String(root.hoverWindow.app).toUpperCase() : ""
                    elide: Text.ElideRight
                    font.family: Theme.mono; font.pixelSize: 11; font.letterSpacing: 2
                    color: root.accent
                }
                Text {
                    width: preview.width - 20
                    text: root.hoverWindow ? (root.hoverWindow.title || "(no title)") : ""
                    wrapMode: Text.Wrap
                    maximumLineCount: 3
                    elide: Text.ElideRight
                    font.family: Theme.mono; font.pixelSize: 10
                    color: root.ink
                }
                Text {
                    text: root.hoverWindow ? root.hint(root.hoverWindow) : ""
                    font.family: Theme.mono; font.pixelSize: 8; font.letterSpacing: 1
                    color: root.muted
                }
            }
        }
    }

    // ── The area that reacts to the pointer ──
    Item {
        id: zone
        objectName: "dockZone"
        clip: true
        width:  root.horizontal ? root.alongNow : root.thickNow
        height: root.horizontal ? root.thickNow : root.alongNow
        x: root.horizontal ? (root.width - width) / 2
                           : (root.edge === "left" ? 0 : root.width - width)
        y: root.horizontal ? (root.edge === "top" ? 0 : root.height - height)
                           : (root.height - height) / 2

        HoverHandler { id: hover }

        // The strip itself.
        Rectangle {
            id: bar
            objectName: "dockBar"
            color: root.paper
            border.width: 1
            border.color: Qt.alpha(root.accent, 0.55)
            width:  strip.implicitWidth + 2 * root.pad
            height: strip.implicitHeight + 2 * root.pad
            x: root.horizontal ? (zone.width - width) / 2
                               : (root.edge === "left" ? zone.width - width : 0)
            y: root.horizontal ? (root.edge === "top" ? zone.height - height : 0)
                               : (zone.height - height) / 2

            Repeater {
                model: 4
                Rectangle {
                    // Chamfer marks on the corners, as on the menus.
                    required property int index
                    width: index % 2 === 0 ? 7 : 1
                    height: index % 2 === 0 ? 1 : 7
                    x: index < 2 ? 0 : bar.width - width
                    y: index < 2 ? 0 : bar.height - height
                    color: root.accent
                }
            }

            Grid {
                id: strip
                x: root.pad
                y: root.pad
                columns: root.horizontal ? 1000 : 1
                spacing: root.gap
                flow: Grid.LeftToRight

                // Label.
                Item {
                    width: root.horizontal ? root.headSize : root.tileW
                    height: root.horizontal ? root.tileH : 22
                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        text: "MINIMIZED  " + String(root.awayCount).padStart(2, "0")
                        font.family: Theme.mono
                        font.pixelSize: 10
                        font.letterSpacing: 1.5
                        color: root.muted
                    }
                }

                Repeater {
                    id: tiles
                    model: root.windows
                    delegate: Item {
                        id: tile
                        required property var modelData
                        required property int index
                        // Tiles from before kept applications existed are plain minimized windows.
                        readonly property string kind: modelData.kind || "window"
                        readonly property string key: modelData.key || ("win:" + modelData.address)
                        readonly property string phase: modelData.state || "away"
                        readonly property string address: modelData.address || ""
                        readonly property bool kept: kind === "pinned"
                        readonly property bool away: kind === "window" || phase === "away"
                        readonly property bool closed: kept && phase === "closed"
                        readonly property int several: modelData.count || 0
                        objectName: "tile_" + (address !== "" ? address : key)
                        width: root.tileW
                        height: root.tileH
                        readonly property bool menuOpen: root.menuKey === key
                        readonly property bool lit: tileArea.containsMouse || closeArea.containsMouse || menuBg.containsMouse
                        onLitChanged: {
                            if (address === "") return
                            if (lit) root.hoverAddress = address
                            else if (root.hoverAddress === address) root.hoverAddress = ""
                        }

                        Rectangle {
                            anchors.fill: parent
                            color: tile.lit ? root.accent : "transparent"
                            border.width: 1
                            border.color: tile.lit ? root.accent : Qt.alpha(root.accent, tile.closed ? 0.14 : 0.3)
                        }

                        // A kept application carries the corner marks of the strip.
                        Rectangle {
                            visible: tile.kept
                            objectName: "kept_" + tile.key
                            x: 0; y: 0; width: 7; height: 1
                            color: tile.lit ? "#0a0a0a" : root.accent
                        }
                        Rectangle {
                            visible: tile.kept
                            x: 0; y: 0; width: 1; height: 7
                            color: tile.lit ? "#0a0a0a" : root.accent
                        }
                        // A tick on the edge of a tile whose window is minimized.
                        Rectangle {
                            visible: tile.kept && tile.away
                            objectName: "away_" + tile.key
                            x: 0; anchors.verticalCenter: parent.verticalCenter
                            width: 2; height: 14
                            color: tile.lit ? "#0a0a0a" : root.accent
                        }

                        Rectangle {
                            id: letterBox
                            x: 7; anchors.verticalCenter: parent.verticalCenter
                            width: 24; height: 24
                            color: "transparent"
                            border.width: 1
                            border.color: tile.lit ? "#0a0a0a" : (tile.closed ? root.muted : root.accent)
                            Text {
                                anchors.centerIn: parent
                                text: String(tile.modelData.app || "?").charAt(0).toUpperCase()
                                font.family: Theme.mono
                                font.pixelSize: 13
                                font.weight: Font.Medium
                                color: tile.lit ? "#0a0a0a" : (tile.closed ? root.muted : root.accent)
                            }
                        }

                        Column {
                            anchors {
                                left: letterBox.right; leftMargin: 8
                                right: closeBox.left; rightMargin: 4
                                verticalCenter: parent.verticalCenter
                            }
                            Text {
                                width: parent.width
                                text: tile.modelData.app || "Window"
                                elide: Text.ElideRight
                                font.family: Theme.mono
                                font.pixelSize: 12
                                font.weight: Font.Medium
                                color: tile.lit ? "#0a0a0a" : (tile.closed ? root.muted : root.ink)
                            }
                            Text {
                                objectName: "sub_" + tile.key
                                width: parent.width
                                visible: tile.height >= 34
                                text: root.subtitle(tile.modelData)
                                elide: Text.ElideRight
                                font.family: Theme.mono
                                font.pixelSize: 9
                                color: tile.lit ? Qt.rgba(10 / 255, 10 / 255, 10 / 255, 0.65) : root.muted
                            }
                        }

                        // Close, shown while the pointer is on a tile that has a minimized window.
                        Item {
                            id: closeBox
                            objectName: "close_" + tile.address
                            anchors { right: parent.right; rightMargin: 4; verticalCenter: parent.verticalCenter }
                            width: 18; height: 18
                            visible: tile.lit && tile.away && !tile.menuOpen
                            Text {
                                anchors.centerIn: parent
                                text: "×"
                                font.family: Theme.mono
                                font.pixelSize: 15
                                color: "#0a0a0a"
                            }
                            MouseArea {
                                id: closeArea
                                anchors.fill: parent
                                hoverEnabled: true
                                enabled: closeBox.visible
                                onClicked: root.closeRequested(tile.address)
                            }
                        }

                        MouseArea {
                            id: tileArea
                            anchors.fill: parent
                            z: -1
                            hoverEnabled: true
                            acceptedButtons: Qt.LeftButton | Qt.MiddleButton | Qt.RightButton
                            onClicked: function(mouse) {
                                if (mouse.button === Qt.RightButton) root.toggleMenu(tile.key)
                                else if (mouse.button === Qt.MiddleButton) { if (tile.away) root.closeRequested(tile.address) }
                                else root.activate(tile.modelData)
                            }
                        }

                        // The tile's own menu, opened with the right button: move it, keep or
                        // drop it. It covers the tile, so it never reaches outside the strip.
                        Rectangle {
                            id: menu
                            objectName: "menu_" + tile.key
                            visible: tile.menuOpen
                            anchors.fill: parent
                            z: 5
                            color: root.paper
                            border.width: 1
                            border.color: root.accent

                            MouseArea {
                                id: menuBg
                                anchors.fill: parent
                                hoverEnabled: true
                                acceptedButtons: Qt.LeftButton | Qt.MiddleButton | Qt.RightButton
                                onClicked: root.closeMenu()
                            }

                            Row {
                                anchors.fill: parent
                                Repeater {
                                    model: [
                                        { id: "earlier", enabled: tile.index > 0 },
                                        { id: "later",   enabled: tile.index < root.count - 1 },
                                        { id: "pin",     enabled: true }
                                    ]
                                    delegate: Item {
                                        id: cell
                                        required property var modelData
                                        objectName: "menu_" + modelData.id + "_" + tile.key
                                        readonly property bool narrow: menu.width < 90       // symbols instead of words
                                        readonly property int arrow: narrow ? 18 : 24
                                        width: modelData.id === "pin" ? menu.width - 2 * arrow : arrow
                                        height: menu.height
                                        Rectangle {
                                            anchors { fill: parent; margins: 3 }
                                            color: cellArea.containsMouse && cell.modelData.enabled ? root.accent : "transparent"
                                            border.width: 1
                                            border.color: Qt.alpha(root.accent, cell.modelData.enabled ? 0.8 : 0.2)
                                            Text {
                                                anchors.centerIn: parent
                                                text: cell.modelData.id === "pin"
                                                    ? (cell.narrow ? (tile.kept ? "\u2212" : "+") : (tile.kept ? "UNPIN" : "PIN"))
                                                    : cell.modelData.id === "earlier" ? (root.horizontal ? "\u25c2" : "\u25b4")
                                                    : (root.horizontal ? "\u25b8" : "\u25be")
                                                font.family: Theme.mono
                                                font.pixelSize: cell.modelData.id === "pin" && !cell.narrow ? 9 : 12
                                                font.letterSpacing: cell.modelData.id === "pin" ? 1.2 : 0
                                                color: !cell.modelData.enabled ? Qt.alpha(root.ink, 0.25)
                                                     : cellArea.containsMouse ? "#0a0a0a" : root.accent
                                            }
                                            MouseArea {
                                                id: cellArea
                                                anchors.fill: parent
                                                hoverEnabled: true
                                                onClicked: {
                                                    if (!cell.modelData.enabled) return
                                                    if (cell.modelData.id === "pin") {
                                                        if (tile.kept) root.unpinRequested(tile.key)
                                                        else root.pinRequested(tile.address)
                                                    } else {
                                                        root.moveRequested(tile.key, cell.modelData.id === "earlier" ? -1 : 1)
                                                    }
                                                    root.closeMenu()
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }

                // Nothing put away.
                Item {
                    objectName: "dockEmpty"
                    visible: root.count === 0
                    width: root.horizontal ? 330 : root.tileW
                    height: root.count === 0 ? root.tileH : 0
                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        width: parent.width
                        text: "NOTHING MINIMIZED  ·  SUPER + H"
                        elide: Text.ElideRight
                        font.family: Theme.mono
                        font.pixelSize: 10
                        font.letterSpacing: 1
                        color: root.muted
                    }
                }

                Item {
                    objectName: "dockRestoreAll"
                    visible: root.showAll
                    width: root.showAll ? (root.horizontal ? root.allSize : root.tileW) : 0
                    height: root.showAll ? (root.horizontal ? root.tileH : 28) : 0
                    Rectangle {
                        anchors { fill: parent; topMargin: root.horizontal ? 6 : 0; bottomMargin: root.horizontal ? 6 : 0 }
                        color: allArea.containsMouse ? root.accent : "transparent"
                        border.width: 1
                        border.color: root.accent
                        Text {
                            anchors.centerIn: parent
                            text: "RESTORE ALL"
                            font.family: Theme.mono
                            font.pixelSize: 9
                            font.letterSpacing: 1.2
                            color: allArea.containsMouse ? "#0a0a0a" : root.accent
                        }
                        MouseArea {
                            id: allArea
                            anchors.fill: parent
                            hoverEnabled: true
                            onClicked: root.restoreAllRequested()
                        }
                    }
                }
            }
        }

        // The handle: always there while something is minimized, one tick per window.
        Rectangle {
            id: handle
            objectName: "dockHandle"
            z: 2
            width:  root.horizontal ? zone.width : root.peek
            height: root.horizontal ? root.peek : zone.height
            x: root.horizontal ? 0 : (root.edge === "left" ? 0 : zone.width - root.peek)
            y: root.horizontal ? (root.edge === "top" ? 0 : zone.height - root.peek) : 0
            color: root.paper
            Rectangle {
                // The line on the side facing the screen.
                width:  root.horizontal ? parent.width : 1
                height: root.horizontal ? 1 : parent.height
                x: root.horizontal ? 0 : (root.edge === "left" ? parent.width - 1 : 0)
                y: root.horizontal ? (root.edge === "top" ? parent.height - 1 : 0) : 0
                color: Qt.alpha(root.accent, root.awayCount > 0 ? 0.9 : 0.35)
            }
            Grid {
                anchors.centerIn: parent
                columns: root.horizontal ? 12 : 1
                spacing: 3
                Repeater {
                    model: Math.min(root.awayCount, 12)
                    Rectangle {
                        width: root.horizontal ? 8 : 4
                        height: root.horizontal ? 3 : 8
                        color: root.accent
                    }
                }
            }
        }
    }
}
