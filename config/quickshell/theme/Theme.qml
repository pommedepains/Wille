pragma Singleton
import QtQuick

QtObject {
  // Main colors
  readonly property color bg:   "#0a0a0a"
  readonly property color fg:   "#e8e8e8"

  // Accents
  readonly property color a1:   "#1ec8f0"

  // Font
  readonly property string mono:  "JetBrainsMono Nerd Font"

  // Motion: a few durations and one curve, so every panel moves alike.
  readonly property int durFast:   120   // hover, press, small tick
  readonly property int durMed:    220   // rows, tiles, strips
  readonly property int durReveal: 340   // a curtain opening
  readonly property int durCover:  420   // a curtain closing
  readonly property var curveCover: [0.76, 0, 0.24, 1, 1, 1]   // the curtain's ease
}
