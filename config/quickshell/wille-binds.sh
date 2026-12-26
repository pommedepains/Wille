#!/usr/bin/env bash
# The keyboard shortcuts of Wille, for the shortcut sheet (SUPER + F1).
#
#   wille-binds.sh --list    GROUP <tab> KEYS <tab> ACTION <tab> CHANGED   (CHANGED is 1 when the
#                            keys are not the default: you chose them in the settings menu)
#
# The table below is the one place that describes them in words. hyprland.lua owns the keys; a
# test checks that every key combination bound there appears here, so the two can not drift apart.
# A line is: setting-name|default keys|action. The setting name is empty for a fixed shortcut.
set -u

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)

read -r -d '' TABLE <<'TABLE_END' || true
## APPLICATIONS
terminal|SUPER + T|Terminal
dropdown|SUPER + code:49|Drop-down terminal
browser|SUPER + B|Web browser
files|SUPER + E|File manager
|SUPER + M|Spotify
## PANELS
|SUPER (tap)|Start menu
|SUPER + Tab|Control Center
settings|SUPER + I|Settings
shortcuts|SUPER + F1|This sheet
notes|SUPER + N|Quick notes
assistant|SUPER + A|Assistant window
assistant-listen|SUPER + SHIFT + A|Assistant: talk to it
clipboard|SUPER + C|Clipboard history
|SUPER + Return|Music player
|SUPER + SHIFT + Return|Player: front or back
|SUPER + P|Wallpaper picker
|SUPER + SHIFT + J|Logbook
|SUPER + R|Restart the shell
|CTRL + ALT + SHIFT + R|Restart the shell, even when the screen is locked or the keyboard seems dead
lock|SUPER + L|Lock the session
## WINDOWS
|SUPER + Q|Close the window
|SUPER + F|Fullscreen
|SUPER + D|Maximize
|SUPER + V|Floating or tiled
|SUPER + W|Master layout
|SUPER + SHIFT + W|Dwindle layout
minimize|SUPER + H|Minimize to the taskbar
restore|SUPER + SHIFT + H|Restore the last minimized window
taskbar|SUPER + CTRL + H|Show or hide the taskbar
|ALT + Tab|Next window
|ALT + SHIFT + Tab|Previous window
|SUPER + Arrows|Focus the window in that direction
|SUPER + SHIFT + Arrows|Move the window in that direction
|SUPER + S|Scratchpad
|SUPER + SHIFT + S|Send the window to the scratchpad
|SUPER + mouse_down|Next workspace
|SUPER + mouse_up|Previous workspace
|SUPER + mouse:272|Drag a window
|SUPER + mouse:273|Resize a window
|ALT + 1 to 0|Go to workspace 1 to 10
|SUPER + SHIFT + 1 to 0|Send the window to workspace 1 to 10
|SUPER + Escape|Leave the session
## CAPTURE
|ALT + SHIFT + S|Screenshot of a region
|Print|Screenshot of a region
|SHIFT + Print|Screenshot of the screen
|CTRL + Print|Capture text from the screen
record|ALT + Print|Record a region of the screen; again to stop
record-screen|ALT + SHIFT + Print|Record the whole screen; again to stop
## KEYS OF THE KEYBOARD
|XF86AudioRaiseVolume|Volume up
|XF86AudioLowerVolume|Volume down
|XF86AudioMute|Mute
|XF86MonBrightnessUp|Brightness up
|XF86MonBrightnessDown|Brightness down
TABLE_END

settings_script="${WILLE_SETTINGS_SH:-$here/wille-settings.sh}"

# "SUPER + code:49" is not a thing to read: show the key by what it is.
pretty() {
    local keys="$1"
    keys=${keys//code:49/KEY UNDER ESC}
    keys=${keys//mouse_down/WHEEL DOWN}
    keys=${keys//mouse_up/WHEEL UP}
    keys=${keys//mouse:272/LEFT BUTTON}
    keys=${keys//mouse:273/RIGHT BUTTON}
    printf '%s\n' "$keys"
}

cmd_list() {
    local group="" name keys action now changed
    while IFS='|' read -r name keys action; do
        [[ -n "$name$keys$action" ]] || continue
        if [[ "$name" == "## "* ]]; then group="${name#\#\# }"; continue; fi
        now="$keys"; changed=0
        if [[ -n "$name" ]]; then
            now=$("$settings_script" --get "bind-$name" 2>/dev/null)
            [[ -n "$now" ]] || now="$keys"
            [[ "$now" == "$keys" ]] || changed=1
        fi
        printf '%s\t%s\t%s\t%s\n' "$group" "$(pretty "$now")" "$action" "$changed"
    done <<<"$TABLE"
}

case "${1:---list}" in
    --list) cmd_list ;;
    --table) printf '%s\n' "$TABLE" ;;
    *) printf 'usage: wille-binds.sh --list\n' >&2; exit 2 ;;
esac
