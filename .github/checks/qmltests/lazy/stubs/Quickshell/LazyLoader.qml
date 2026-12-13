import QtQuick

// Stand-in for Quickshell's LazyLoader: builds its component when active (or loading) is
// set, and destroys it when active is cleared. Nothing is asynchronous here.
QtObject {
    id: stub
    property Component component
    property bool active: false
    property bool loading: false
    property var item: null

    onActiveChanged: build()
    onLoadingChanged: if (loading && !active) active = true
    Component.onCompleted: build()

    function build() {
        if (active && item === null && component) {
            item = component.createObject(stub)
        } else if (!active && item) {
            item.destroy()
            item = null
        }
    }
}
