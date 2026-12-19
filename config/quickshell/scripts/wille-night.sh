#!/usr/bin/env bash
# Automatic night: the interface turns DARK in the evening and LIGHT in the morning.
#
#   wille-night.sh --tick    once: change the colour scheme if an hour has been crossed
#   wille-night.sh --watch   keep doing that every minute (the session starts this once)
#   wille-night.sh --period  print "night" or "day" for the settings now
#   wille-night.sh --quiet   print "on" while notifications are to be held (setting dnd-night is
#                            on and it is night), else "off"; the notification daemon asks every minute
#
# It acts only when the period changes (day to night, night to day), so a scheme you pick by
# hand stays until the next of those two hours. Nothing happens while night-mode is off.
#
# Environment (tests): WILLE_NOW_HOUR=H  WILLE_STATE_DIR=dir  WILLE_SETTINGS_SH=program
set -u

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
settings="${WILLE_SETTINGS_SH:-$here/../wille-settings.sh}"
state_dir="${WILLE_STATE_DIR:-${XDG_STATE_HOME:-$HOME/.local/state}/wille}"
period_file="$state_dir/night-period"

setting() { "$settings" --get "$1" 2>/dev/null; }

hour_now() {
    if [[ -n "${WILLE_NOW_HOUR:-}" ]]; then printf '%d\n' "$((10#$WILLE_NOW_HOUR))"; else date '+%-H'; fi
}

period() {
    local from until hour
    from=$(setting night-from); until=$(setting night-until); hour=$(hour_now)
    [[ "$from" =~ ^[0-9]+$ ]] || from=20
    [[ "$until" =~ ^[0-9]+$ ]] || until=7
    if (( from > until )); then
        # The usual case: night runs across midnight.
        if (( hour >= from || hour < until )); then echo night; else echo day; fi
    else
        if (( hour >= from && hour < until )); then echo night; else echo day; fi
    fi
}

tick() {
    if [[ "$(setting night-mode)" != auto ]]; then
        rm -f -- "$period_file"   # so switching it on again acts at once
        return 0
    fi
    local now last scheme
    now=$(period)
    last=$(cat -- "$period_file" 2>/dev/null)
    [[ "$now" != "$last" ]] || return 0
    case "$now" in night) scheme=dark ;; *) scheme=light ;; esac
    "$settings" --set color-scheme "$scheme" >/dev/null 2>&1 || return 0
    mkdir -p -- "$state_dir" 2>/dev/null && printf '%s\n' "$now" >"$period_file"
}

case "${1:-}" in
    --tick)   tick ;;
    --period) period ;;
    --quiet)
        if [[ "$(setting dnd-night)" == on && "$(period)" == night ]]; then echo on; else echo off; fi
        ;;
    --watch)
        while :; do
            tick
            sleep 60
        done
        ;;
    *) printf 'usage: wille-night.sh --tick | --watch | --period | --quiet\n' >&2; exit 2 ;;
esac
