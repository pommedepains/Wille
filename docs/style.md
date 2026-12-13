# Style

Wille looks like a console: futuristic, military, efficient and angular. Everything that
follows serves one idea, the same thing looks the same everywhere.

## The palette

Seven greys, one accent, one alert. `config/quickshell/theme/Theme.qml` defines them,
`tools/normalize_palette.py` brings every file back onto them, and a test fails when a
colour is off the palette.

| Token | Value | Use |
|---|---|---|
| `black` | `#000000` | the void behind a panel, the edge of a curtain |
| `bg` | `#0a0a0a` | a panel; dark ink on an accent fill |
| `surface` | `#151515` | a row under the pointer, a raised block |
| `line` | `#262627` | rules, borders, empty bars |
| `dim` | `#555c63` | disabled, hints, tick marks |
| `muted` | `#969ca2` | secondary text |
| `fg` | `#e8e8e8` | text and icons |
| `a1` | `#1ec8f0` | the accent: what is active or selected |
| `a1hi` | `#81daf1` | the accent on a dark ground, for small text |
| `alert` | `#ff8a1f` | what needs attention |

To add a colour, add it to the palette first (Theme.qml and the tool, then this table), and
only then use it. The test fails if the three disagree.

## Contrast, not colour

The hierarchy is made with grey: `fg` for what matters, `muted` for what explains, `dim` for
what is only there. The accent is kept for the one thing that is active or selected in a
view; a border, a rule or a title is never cyan. The orange is kept for an alert and for the
FLASH precedence. If everything is coloured, nothing is.

## Shapes

Angular: square corners, and a chamfered corner (a cut of about 5 pixels) on blocks that
carry a fill, such as the Waybar segments and the window corners. No rounded rectangles; a
dot is the only round thing.
