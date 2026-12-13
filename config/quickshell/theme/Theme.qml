pragma Singleton
import QtQuick

// Wille's one palette. Seven greys, one accent, one alert: nothing else is drawn in colour.
// The same values live in tools/normalize_palette.py, which brings every file back onto
// them, and in docs/style.md; a test keeps the three in step.
QtObject {
  // Greys, from the deepest to the lightest.
  readonly property color black:   "#000000"   // the void behind a panel, a curtain's edge
  readonly property color bg:      "#0a0a0a"   // a panel; dark ink on an accent fill
  readonly property color surface: "#151515"   // a row under the pointer, a raised block
  readonly property color line:    "#262627"   // rules, borders, empty bars
  readonly property color dim:     "#555c63"   // disabled, hints, tick marks
  readonly property color muted:   "#969ca2"   // secondary text
  readonly property color fg:      "#e8e8e8"   // text and icons

  // The accent marks what is active or selected, and nothing else.
  readonly property color a1:      "#1ec8f0"
  readonly property color a1hi:    "#81daf1"   // the accent on a dark ground, for small text
  // The alert marks what needs attention (FLASH).
  readonly property color alert:   "#ff8a1f"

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
