<h1><samp>WILLE // NERV CONTINGENCY SHELL</samp></h1>

<p><samp>HYPRLAND DESKTOP // ARCH LINUX // BLACK, WHITE AND CYAN</samp></p>

![Wille: NERV-C3 / 3I](https://img.shields.io/badge/WILLE-NERV--C3%20%2F%203I-1ec8f0?style=flat-square&labelColor=0a0a0a)
![Hyprland: 0.55.2+](https://img.shields.io/badge/HYPRLAND-0.55.2%2B-1ec8f0?style=flat-square&labelColor=0a0a0a)
![License: MIT](https://img.shields.io/badge/LICENSE-MIT-1ec8f0?style=flat-square&labelColor=0a0a0a)

Wille is a Hyprland desktop written as if it were NERV's fallback console,
rebuilt by Wille for the day the primary systems are gone: black glass, white
type, one cyan signal, and every panel cut at the corners. Application windows
are chamfered too, border included.

> [!NOTE]
> The installer checks the configuration before replacing anything and keeps
> timestamped backups by default.

## Install

You need Arch Linux, Hyprland 0.55.2 or newer, a normal user account, and
`sudo` access.

```bash
bash <(curl -fsSL https://raw.githubusercontent.com/pommedepains/Wille/main/install.sh)
```

From a local checkout, run `./install.sh` instead; it installs that folder as it is on disk,
uncommitted edits included. The one-line command above needs a public repository.
For a private one, clone it with `gh repo clone pommedepains/Wille` and run
`./install.sh` from the folder, or run `gh auth setup-git` first so `git` can use
your GitHub login. Set `WILLE_REPO_URL` to install from a fork.

To see the available installer options without changing your system:

```bash
bash <(curl -fsSL https://raw.githubusercontent.com/pommedepains/Wille/main/install.sh) --help
```

The installer asks **one question**: install with the recommended choices (answer `y`, or pass
`--yes` to be asked nothing), or choose item by item. It detects a virtual machine by itself, and
besides the desktop it installs what a computer needs to be used the same day: the everyday
applications of [`packages/apps.txt`](packages/apps.txt) (a web browser only if none is installed,
a picture viewer, a PDF reader, archives), with files and links set to open in them unless you
already chose otherwise, and the graphics drivers of your computer (Mesa for AMD and Intel). The
NVIDIA driver is the one thing never installed by default, because a driver that does not fit the
card leaves a black screen: `wille doctor` tells you, and the installer offers it when you choose
item by item.

Wille uses official Arch packages. IBM Plex Mono and Share Tech Mono ship
with their licenses, so the installer does not need an AUR helper.

The installer fetches everything the desktop needs, in this order: it offers to update the
system first (`pacman -Syu`, because an old package database makes installs fail), installs
[`packages/pacman.txt`](packages/pacman.txt), then checks every program Wille calls against
[`packages/commands.txt`](packages/commands.txt). A missing program is installed from its
package; a required one that stays missing stops the install before anything is deployed. If
the whole list fails, each package is tried alone to name the culprit, and an AUR helper
that is already on the machine (`paru` or `yay`) is used for a package the repositories lack.
When `ufw` or `firewalld` is active it also offers to open the KDE Connect ports for the
phone link.

## What you get

- Hyprland with a native Lua configuration, custom keybindings, and chamfered window corners
- Military conventions: 24-hour clocks with seconds, a date-time group, a black standby screen as the face of the lock, an SDDM login theme with the same look and a single password at login, ROUTINE / PRIORITY / FLASH notification precedence with short tones, and a readiness indicator that appears when something needs attention
- One way in: SDDM starts Hyprland and nothing else, one instance of each background program, and a first-start question that detects an AZERTY or QWERTY keyboard
- A start-up health check, a DTG-stamped logbook, a lockout countdown after repeated wrong passwords, degraded mode for failed shaders, an update check, and installer rollback with a restore test
- Add wallpapers from the picker (`SUPER + P`, then `A`)
- A Control Center with a NERV-console look: chamfered panels, cyan telemetry
- Quickshell launcher with ranked search (names, keywords, initials, most-used first), lock screen, power menu (shut down, restart, sleep, hybrid sleep, hibernate, log out, lock), settings menu (cursor, bar title, shortcuts, lock delay), angular cursor theme, notifications, player, and wallpaper picker
- Minimize with `SUPER + H`: windows go to a retractable taskbar on the screen edge of your choice; keep applications in it and reorder the tiles with a right click
- Wi-Fi, Bluetooth, audio, per-monitor brightness, and phone link (KDE Connect) controls
- Standalone quick notes drawer on `SUPER + N`, with local autosave and deletion Undo
- Clipboard history on `SUPER + C`, with search, image previews, pins, and deletion Undo
- Compact music player with an artwork glyph matrix, hover colour reveal, and local track drawer
- Waybar and Kitty configurations, plus themed Fastfetch and btop
- Native lock and wallpaper-picker transitions, shared cyan curtains, and four bundled wallpapers
- Wille Home, a separate launcher for Android phones and tablets (Xiaomi first) with the same colours, date-time group and curtain: see [the Android guide](docs/android.md)

See [desktop design and runtime notes](docs/native-desktop.md) for the terminal,
widgets, fonts, and native animation details.

## Change the basics

| What you want to change | Where to look |
|---|---|
| Keybindings, monitors, or keyboard layout | [`config/hypr/user.lua`](config/hypr/user.lua) |
| Login screen (SDDM) | [`config/sddm/wille/`](config/sddm/wille) |
| Colors, fonts, or spacing | [`config/quickshell/theme/Theme.qml`](config/quickshell/theme/Theme.qml) |
| Quickshell options | [`config/quickshell/settings/Settings.qml`](config/quickshell/settings/Settings.qml) |
| Terminal appearance | [`config/kitty/kitty.conf`](config/kitty/kitty.conf) |
| Fastfetch layout | [`config/kitty/fastfetch.jsonc`](config/kitty/fastfetch.jsonc) |
| btop colors and layout | [`config/kitty/btop.conf`](config/kitty/btop.conf) and [`wille-btop.theme`](config/kitty/wille-btop.theme) |
| Waybar | [`config/waybar/`](config/waybar) |
| Installed applications | [`packages/pacman.txt`](packages/pacman.txt) |
| Wallpapers | [`assets/wallpapers/`](assets/wallpapers), regenerated by [`tools/generate_wallpapers.py`](tools/generate_wallpapers.py) |

The installer preserves `~/.config/hypr/user.lua`, `~/.config/wille/wille.conf`
(your settings) and Quickshell's `Settings.qml` during upgrades. See the [customization guide](docs/customize.md)
and the [configuration map](config/README.md) before editing other installed
files.

## Everyday shortcuts

| Shortcut | Action |
|---|---|
| `SUPER` | Open the application menu |
| `SUPER + Tab` | Open the Control Center |
| `SUPER + N` | Open or close Quick Notes on the focused monitor |
| `SUPER + C` | Open or close clipboard history on the focused monitor |
| `SUPER + Enter` | Show or hide the music player |
| `SUPER + L` | Lock the session |
| `SUPER + T` | Open Kitty |
| `SUPER + P` | Open the wallpaper picker |
| `SUPER + R` | Restart the desktop shell |
| `SUPER + Q` | Close the active window |
| `ALT + Tab` | Cycle through windows |
| `ALT + SHIFT + S` | Select an area for a screenshot |

See [controls and keybindings](docs/controls.md) for the complete guide.

Quick Notes is a standalone drawer, separate from the Control Center. Press
`SUPER + N` again to close it, or use the shortcut on another monitor to move
the same drawer there. Notes autosave locally, and deleted notes can be
restored with Undo during the current shell session.

## Help and project information

- [Common problems and recovery](docs/help.md)
- [Tested software versions](docs/versions.md)

## Folder guide

| Folder | Purpose |
|---|---|
| `config/` | Desktop configuration installed into `~/.config` |
| `assets/` | Wallpapers and the bundled font |
| `tools/` | Wallpaper and interface-tone generators |
| `packages/` | Applications installed by `install.sh` |
| `docs/` | Customization, controls, help, and software requirements |
| `android/` | Wille Home, the Android launcher; built by GitHub, never installed on the desktop |
| `.github/` | GitHub checks and issue templates; not installed on the desktop |

## Upgrading from Tsugumori

The project was renamed from Tsugumori to Wille. Run the installer over an
existing install and it will:

- move notes and clipboard history from `~/.local/share/tsugumori` to `~/.local/share/wille`;
- replace the managed configuration folders (the old ones are backed up unless you decline);
- remove the old `tsugumori` fonts, Nautilus theme, extension, and GTK file-dialog module;
- change `curtainColor` in `Settings.qml` to the new cyan, but only if it still has the old default.

Your own `user.lua`, `user.conf`, and `.bashrc.local` are never rewritten. If
they mention `tsugumori` (for example `qs ipc call tsugumoriShell`), the
installer lists them; rename those entries to `willeShell`.

## Window corners

Hyprland rounds corners with a superellipse. At power 2 that is a circle; at
power 1 the same mask becomes a straight diagonal, a chamfer. `hyprland.lua`
applies `rounding = 20, rounding_power = 1.0` to every window, which cuts each
corner by 10 px, and the border follows the cut. The global
`decoration:rounding_power` option is clamped to 2 or more on 0.55.x, so the bevel
is a window rule. Quickshell panels draw their own square frames and opt out.
To go back to rounded corners, add a later rule to `user.lua`, which loads after
the defaults:

```lua
hl.window_rule({ name = "my-round", match = { class = ".*" }, rounding = 8, rounding_power = 2.0 })
```

A wider bevel needs a larger `rounding` (the cut is `rounding * rounding_power / 2`
pixels per side; Hyprland caps `rounding` at 20, so 10 px is the maximum at power 1).
Raise `rounding_power` toward 2 for a softer corner. This needs Hyprland 0.55.2 or
newer, where the per-window rule accepts a power below 2; an older build would
fall back to ordinary rounded corners.

## Credits

Wille is derived from Tsugumori by Aleph1-9012 (MIT). Inspired by [caelestia-dots/shell](https://github.com/caelestia-dots/shell),
[flickowoa/dotfiles](https://github.com/flickowoa/dotfiles), and
[samyns/Unit-3](https://github.com/samyns/Unit-3).

## License

MIT
