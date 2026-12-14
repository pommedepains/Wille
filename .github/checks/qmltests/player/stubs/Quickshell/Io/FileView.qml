import QtQml

// QtTest cannot load Quickshell's executable-only plugin. Theme only reads a file's text, and an
// empty text means the dark palette.
QtObject {
    property string path: ""
    property bool blockLoading: false
    property bool watchChanges: false
    property bool printErrors: true
    signal fileChanged()
    function text() { return "" }
    function reload() {}
}
