import Quickshell
import QtQuick

// A panel that is built when it is first asked for, not when the shell starts.
//
//   LazyPanel {
//       id: center
//       panel: Component { ControlCenter {} }
//       mode: "background"
//       IpcHandler { target: "ctrl"; function toggle(): void { center.call("toggle") } }
//   }
//
// The panel keeps its own functions (toggle, show, hide...); the wrapper stays loaded, so
// IPC and key bindings always have something to talk to. call() builds the panel first if
// it is not built yet, so a first request is never lost; building takes a fraction of a
// second at most (the speed self check in the settings menu measures it).
//
//   mode "eager"       build at start, as before
//   mode "background"  build a few seconds after start, without blocking frames (default),
//                      or at once if the panel is asked for before that
//   mode "demand"      build on first use only; saves the memory of a panel never used
Scope {
    id: lazy

    required property Component panel
    property string mode: "background"
    property int preloadDelay: 4000          // ms after start, "background" mode
    // loader.active, not loader.item: asking for the item while the panel is still being built
    // in the background would stop and wait for it.
    readonly property bool built: loader.active
    readonly property var item: loader.item

    // Run a function of the panel, building the panel first. False if there is no such function.
    function call(name) {
        loader.active = true                 // builds to completion on the spot
        const target = loader.item
        if (!target || typeof target[name] !== "function") {
            console.warn("LazyPanel: the panel has no function " + name)
            return false
        }
        target[name]()
        return true
    }

    LazyLoader {
        id: loader
        component: lazy.panel
        active: lazy.mode === "eager"
    }

    Timer {
        interval: lazy.preloadDelay
        running: lazy.mode === "background" && !lazy.built
        onTriggered: loader.loading = true   // asynchronous: between frames
    }
}
