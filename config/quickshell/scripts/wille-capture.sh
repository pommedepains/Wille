#!/usr/bin/env bash
# Key capture for the shortcut settings: Hyprland handles SUPER + key itself, so a
# program never sees those presses. While a shortcut is being chosen, Hyprland is put in
# an empty submap ("capture") where no shortcut is active, and brought back afterwards.
#
#   wille-capture.sh --start   switch to the empty submap (and arm a 20 s safety reset)
#   wille-capture.sh --stop    back to the normal shortcuts
#   wille-capture.sh --stuck   --stop, but only if the empty submap is still active
#                              (the safety reset runs this)
#
# Each switch is asked of Hyprland as a Lua dispatcher and then in the older text form;
# the second is harmless if the first worked. HYPRCTL=program for tests.
set -u

hyprctl_bin="${HYPRCTL:-hyprctl}"
command -v "$hyprctl_bin" >/dev/null 2>&1 || exit 0

switch() {
    "$hyprctl_bin" dispatch "hl.dsp.submap(\"$1\")" >/dev/null 2>&1
    "$hyprctl_bin" dispatch "submap $1" >/dev/null 2>&1
    return 0
}

case "${1:-}" in
    --start)
        switch capture
        # Whatever happens to the menu, the shortcuts come back.
        setsid -f sh -c 'sleep 20; exec "$0" --stuck' "${BASH_SOURCE[0]}" >/dev/null 2>&1
        ;;
    --stop)
        switch reset
        ;;
    --stuck)
        [[ "$("$hyprctl_bin" submap 2>/dev/null)" == capture ]] && switch reset
        exit 0
        ;;
    *)
        printf 'usage: wille-capture.sh [--start | --stop | --stuck]\n' >&2
        exit 2
        ;;
esac
exit 0
