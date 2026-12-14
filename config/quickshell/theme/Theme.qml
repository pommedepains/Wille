pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io

// Wille's one palette. Seven greys, one accent, one alert: nothing else is drawn in colour.
// The same values live in tools/normalize_palette.py, which brings every file back onto
// them, and in docs/style.md; a test keeps the three in step.
//
// Two versions: dark, and light (white). Each line reads  light ? "<light>" : "<dark>".
// The light one is chosen by the colour scheme setting (LIGHT); wille-appearance.sh writes the
// choice to $XDG_STATE_HOME/wille/appearance and this file follows it as it changes. The lock
// screen stays dark whatever the choice (WILLE_THEME_DARK_ONLY=1, set by lock.sh).
QtObject {
  id: theme

  readonly property bool light: Quickshell.env("WILLE_THEME_DARK_ONLY") !== "1"
                                && String(choice.text()).trim() === "light"

  readonly property FileView choice: FileView {
    path: (Quickshell.env("XDG_STATE_HOME") || (Quickshell.env("HOME") + "/.local/state")) + "/wille/appearance"
    blockLoading: true
    watchChanges: true
    printErrors: false
    onFileChanged: reload()
  }

  // Greys, from the deepest to the lightest.
  readonly property color black:   light ? "#ffffff" : "#000000"   // the void behind a panel, a curtain's edge
  readonly property color bg:      light ? "#f2f2f2" : "#0a0a0a"   // a panel; dark ink on an accent fill
  readonly property color surface: light ? "#e6e6e6" : "#151515"   // a row under the pointer, a raised block
  readonly property color line:    light ? "#cfcfd0" : "#262627"   // rules, borders, empty bars
  readonly property color dim:     light ? "#8a9096" : "#555c63"   // disabled, hints, tick marks
  readonly property color muted:   light ? "#5c6268" : "#969ca2"   // secondary text
  readonly property color fg:      light ? "#0a0a0a" : "#e8e8e8"   // text and icons

  // The accent marks what is active or selected, and nothing else.
  readonly property color a1:      light ? "#0a7d9a" : "#1ec8f0"
  readonly property color a1hi:    light ? "#0a6a84" : "#81daf1"   // the accent on a dark ground, for small text
  // The alert marks what needs attention (FLASH).
  readonly property color alert:   light ? "#c25a00" : "#ff8a1f"

  // Font
  readonly property string mono:  "JetBrainsMono Nerd Font"

  // Precedence, as in a signal: ROUTINE is grey, PRIORITY is cyan, FLASH is orange.
  function precedenceColor(level) {
    return level === "FLASH" ? alert : level === "PRIORITY" ? a1 : muted
  }

  // Motion: a few durations and one curve, so every panel moves alike.
  readonly property int durFast:   120   // hover, press, small tick
  readonly property int durMed:    220   // rows, tiles, strips
  readonly property int durReveal: 340   // a curtain opening
  readonly property int durCover:  420   // a curtain closing
  readonly property int durSlide:  510   // a panel sliding away behind its curtain
  readonly property int durStagger: 40   // the delay between one row and the next on opening
  readonly property var curveCover: [0.76, 0, 0.24, 1, 1, 1]   // the curtain's ease
}
