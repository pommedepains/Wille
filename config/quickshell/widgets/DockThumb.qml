import QtQuick
import Quickshell
import Quickshell.Hyprland
import Quickshell.Wayland

// ═════════════════════════════════════════════════════════════════════
//   A live picture of one window, for the taskbar preview. Loaded only by DockBar, and
//   only when the shell offers it: if the compositor will not give a picture of a window
//   that is put away, `ready` stays false and the preview shows the text alone.
//
//   address: the Hyprland address of the window, as dock.py prints it ("0x...")
// ═════════════════════════════════════════════════════════════════════

Item {
    id: root

    property string address: ""
    readonly property bool ready: view.visible && view.hasContent

    function plain(value) {
        return String(value || "").replace(/^0x/, "").toLowerCase()
    }

    // The wayland handle of the Hyprland window with this address, or null.
    readonly property var handle: {
        const wanted = plain(address)
        if (wanted === "") return null
        const list = Hyprland.toplevels ? Hyprland.toplevels.values : []
        for (const t of list)
            if (plain(t.address) === wanted) return t.wayland
        return null
    }

    ScreencopyView {
        id: view
        anchors.fill: parent
        captureSource: root.handle
        live: true
        visible: root.handle !== null
    }
}
