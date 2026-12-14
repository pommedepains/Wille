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

## The white interface

Choose **Color scheme: LIGHT** in the settings and the interface turns white: the panels of
the shell and Waybar, live, without a restart. DARK and SYSTEM keep it dark. Applications that
read the desktop colour scheme follow too (see "Color scheme" in the controls guide).
Every token has a light value; the roles stay the same, so a panel that reads well in one
reads well in the other.

| Token | Light | Token | Light |
|---|---|---|---|
| `black` | `#ffffff` | `muted` | `#5c6268` |
| `bg` | `#f2f2f2` | `fg` | `#0a0a0a` |
| `surface` | `#e6e6e6` | `a1` | `#0a7d9a` |
| `line` | `#cfcfd0` | `a1hi` | `#0a6a84` |
| `dim` | `#8a9096` | `alert` | `#c25a00` |

The lock screen stays black on purpose: it is a resting screen, and a white one would light up
a dark room. The login screen (SDDM) keeps its dark colours. Kitty and the window borders turn
white with the rest.
Mechanics: `wille-appearance.sh --apply` writes `dark` or `light` to
`~/.local/state/wille/appearance` (Theme.qml watches it; `hyprland.lua` reads it for the borders
and Hyprland is reloaded when the choice changes), copies `palette-dark.css` or
`palette-light.css` over Waybar's `palette.css`, and `wille-colors-dark.conf` or
`wille-colors-light.conf` over Kitty's `wille-colors.conf` (Kitty reloads on a signal). In QML, write colours as `Theme.<name>` and
transparencies as `Qt.alpha(Theme.<name>, a)`, never as `Qt.rgba` of fixed numbers.

To add a colour, add it to the palette first (Theme.qml, both versions, and the tool, then these tables), and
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

## One header

Every panel starts with the same header (`components/PanelHeader.qml`): the title in capitals,
a grey line under it saying what the panel is for, a thin rule at the bottom, and the
panel's precedence beside the title.

## Precedence

The three levels of a signal, shown by a diamond and a word beside the title:

| Level | Colour | Means |
|---|---|---|
| `ROUTINE` | grey | the everyday state |
| `PRIORITY` | cyan | asks to be looked at (the Settings panel while a change is on trial) |
| `FLASH` | orange | cannot be undone, cannot wait (the Power menu) |

Notifications carry the same three levels, from the urgency the sender gave.

## Motion

One vocabulary, in `Theme.qml`: `durFast` (hover), `durMed` (rows), `durReveal` and `durCover`
(a curtain opening and closing), `durSlide` (a panel sliding away), `durStagger` (the delay
between one row and the next when a panel opens) and one curve for the curtain. A panel
never writes a duration of its own; a test fails on a literal one. With reduced motion every
duration is zero.

## Numbers

A number that changes is set in a monospaced font and padded to a fixed width, so nothing
moves when `9` becomes `10`: the Waybar readings use `{usage:>3}`, counters use `padStart`,
and every counter in a panel uses `Theme.mono`.

## Bevelled blocks

Waybar's readings are flat surface blocks whose four corners are cut in the colour of the bar:
four corner gradients laid over the fill. If a GTK version refuses the gradients, the blocks
stay square and nothing else changes.

## Lock screen and login

The same frame on both: a cut-corner outline, two bright rules, ruler marks along both sides
(a long mark every fifth one), the date-time group, and the machine's name at the corner.

## Trying a setting

A change to the look of the screen (colour scheme, motion, cursor, dock position) is applied
at once, and goes back after ten seconds unless it is kept: `Y` keeps it, `Z` or `Esc` sends
it back, closing the menu keeps it. Settings that are typed, or that need a restart, are
saved as before.
