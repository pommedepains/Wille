#!/usr/bin/env bash
# Starts Waybar with its messages kept, and brings it back when a reload kills it.
#
#   wille-waybar.sh --start   run Waybar in place of this shell; its messages go to waybar.log
#                             (the run before goes to waybar.log.1, so a crash stays readable)
#   wille-waybar.sh --watch   after a reload signal: wait, and start Waybar again if it is gone
#   wille-waybar.sh --log     print the log file name
#
# Environment (tests): WILLE_STATE_DIR=dir  WILLE_WAYBAR=program  WILLE_WAYBAR_SETTLE=seconds
set -u

state_dir="${WILLE_STATE_DIR:-${XDG_STATE_HOME:-$HOME/.local/state}/wille}"
log_file="$state_dir/waybar.log"
waybar_bin="${WILLE_WAYBAR:-/usr/bin/waybar}"
settle="${WILLE_WAYBAR_SETTLE:-2}"
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
logbook="$here/../wille-log.sh"

start() {
    if mkdir -p -- "$state_dir" 2>/dev/null; then
        [[ ! -s "$log_file" ]] || mv -f -- "$log_file" "$log_file.1" 2>/dev/null
        if : >"$log_file" 2>/dev/null; then
            exec env MALLOC_ARENA_MAX=2 "$waybar_bin" >"$log_file" 2>&1
        fi
    fi
    # No place for a log: Waybar still starts.
    exec env MALLOC_ARENA_MAX=2 "$waybar_bin"
}

watch() {
    sleep "$settle"
    pgrep -u "$(id -u)" -x waybar >/dev/null 2>&1 && return 0
    "$logbook" PRIORITY BAR "waybar did not survive a reload, started again" >/dev/null 2>&1 || true
    setsid "${BASH_SOURCE[0]}" --start >/dev/null 2>&1 &
}

case "${1:-}" in
    --start) start ;;
    --watch) watch ;;
    --log)   printf '%s\n' "$log_file" ;;
    *) printf 'usage: wille-waybar.sh --start | --watch | --log\n' >&2; exit 2 ;;
esac
