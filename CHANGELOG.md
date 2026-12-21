# Changelog

Wille is a Hyprland / Quickshell / Waybar desktop for Arch Linux: futuristic, military, efficient,
angular. The versions below mark the milestones of its history; `tools/make-releases.sh` turns each
one into a Git tag and a GitHub release (the text of a release is its section here), or run the
"Release" workflow from the Actions tab.

## v0.6.0 — 2026-12-20

Commit `6577ef5`.

- **Doctor.** `wille doctor` lists what the health check found with the safe repair for each;
  `--fix` applies them one at a time (`--yes`: all), and logs them.
- **Preflight.** `wille preflight` answers "does this configuration start?" without starting it: scripts
  parse, `hyprland.lua` is run against a stand-in for Hyprland, binds bound twice are reported, called
  scripts must exist, QML imports must resolve. `wille upgrade` runs it on the new version first and
  keeps the working one if it fails.
- **Session report.** One logbook line when a session ends (duration, updates waiting, health).
- **Prompt.** Short rule, right-hand status with the date-time group and the last command's duration;
  PRIORITY (a long command) turns it cyan, FLASH is a badge with the exit code.
- **Terminal.** Solid kitty background, slanted angular tabs from the second one, and a drop-down
  terminal reduced to a plate under the Waybar (no start panel, hides when another window gets the
  focus).
- **Clipboard.** `Ctrl + P` pins a copy; pinned copies come first.
- **Fixes.** A custom bar text with a backslash was altered by gawk; `install.sh --dry-run` called
  `sudo`; CI runs green again (Arch container, Python 3.10 to 3.13, Android build).

## v0.5.0 — 2026-12-19

Commit `1ae0e44`.

- Updates move into the settings tools (`CHECK FOR UPDATES`, `UPDATE EVERYTHING`).
- Drives in the Control Center (mount and eject), screen recording (`ALT + Print`), quiet nights for
  notifications, default applications by role, a home snapshot (`wille snapshot --home`).
- Terminal redesign: solid kitty, angular tabs, status line, drop-down bar.

## v0.4.0 — 2026-12-18

Commit `881ca87`.

- **Safe mode**: three session starts within 15 minutes keep only the essentials until you restart.
- **Rescue bind** `Ctrl + Alt + Shift + R` that works while locked and restarts only the shell.
- **Boot health**: unclean shutdown, boot loop, previous-boot report, login theme check
  (`wille sddm`), a btrfs snapshot before every upgrade (`wille snapshots`).
- The `wille` command, volume per application, network diagnostic, minimize button.

## v0.3.0 — 2026-12-17

Commit `12d138a`.

- Screens panel, automatic night light, shortcut sheet, settings export/import, bar tooltip,
  command suggestions in the terminal.
- KDE Connect phone link replaces Quick Share in the Control Center; every grid background removed.
- Health reads the Quickshell log; `wille-report.sh`; Waybar is restarted instead of reloaded.

## v0.2.0 — 2026-12-15

Commit `65cfd54`.

- White interface mode (light palette for the shell, Waybar, kitty and the Hyprland borders).
- Drop-down terminal on a special workspace, frozen area chooser with x/y cursor lines, text capture
  (OCR), notifications grouped by application, lock screen messages and now playing.
- Installer: `--dry-run` report, snapshot offer; health check for missing programs.

## v0.1.0 — 2026-12-13

Commit `cdd9bf1`.

- One palette (seven greys, one accent, one alert), one header style, precedence wording
  (ROUTINE / PRIORITY / FLASH), curtain-style transitions, bevels, military date-time groups.
- Phone link in the Control Center, alert banner for pending updates.
- The installer fetches every dependency.
