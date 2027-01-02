#!/usr/bin/env bash
# Safe mode: the desktop without its panels, for when the desktop shell cannot be used.
#
#   wille-safe.sh --start-shell CMD...   the session start: count it, then run CMD (the shell)
#                                        unless safe mode is on
#   wille-safe.sh --active               exit 0 when safe mode is on
#   wille-safe.sh --status               say whether it is on, and why
#   wille-safe.sh --on                   turn it on and stop the shell
#   wille-safe.sh --off                  turn it off and start the whole shell
#   wille-safe.sh --clear                forget it (restart.sh does this before it starts the shell)
#   wille-safe.sh --session              the "Wille (safe mode)" entry of the login screen: turn safe
#                                        mode on, then start Hyprland without the desktop shell
#
# Three sessions started within fifteen minutes mean the desktop was not usable and the machine
# was forced off or logged out again and again. The third one starts without the desktop shell,
# the part of Wille that draws full-screen panels and can hold the keyboard. What stays: Hyprland
# and its shortcuts, the bar, the lock, the terminal. It stays on, at every login, until you leave
# it: SUPER + R, or `wille safe off`. The setting safe-mode = off disables the automatic entry.
#
# Environment (tests): WILLE_STATE_DIR, WILLE_SETTINGS_SH, WILLE_HYPRCTL, WILLE_RESTART_SH,
# WILLE_STOP_SH, WILLE_SAFE_WINDOW (seconds), WILLE_SAFE_LIMIT, WILLE_SAFE_NOTIFY_DELAY,
# WILLE_SESSION_CMD (what --session starts).
set -u

here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P) || exit 1
quickshell_dir=$(cd -- "$here/.." && pwd -P)
settings="${WILLE_SETTINGS_SH:-$quickshell_dir/wille-settings.sh}"
state_dir="${WILLE_STATE_DIR:-${XDG_STATE_HOME:-$HOME/.local/state}/wille}"
flag="$state_dir/safe-mode"
starts="$state_dir/shell-starts"
window="${WILLE_SAFE_WINDOW:-900}"
limit="${WILLE_SAFE_LIMIT:-3}"

setting() { "$settings" --get "$1" 2>/dev/null; }
logbook() { "$quickshell_dir/wille-log.sh" "$1" SAFE "$2" >/dev/null 2>&1 || true; }

is_on() { [[ -e "$flag" ]]; }

reason() { sed -n '1s/^[^ ]* //p' "$flag" 2>/dev/null; }

turn_on() {
    mkdir -p -- "$state_dir" 2>/dev/null || return 1
    printf '%s %s\n' "$1" "$2" >"$flag"
}

clear_all() { rm -f -- "$flag" "$starts"; }

# The message on screen. Hyprland's own notice needs no notification daemon, and none is running
# without the shell. It waits a moment: the compositor is still starting when this runs.
announce() {
    local hyprctl="${WILLE_HYPRCTL:-hyprctl}"
    command -v "$hyprctl" >/dev/null 2>&1 || return 0
    ( sleep "${WILLE_SAFE_NOTIFY_DELAY:-3}"
      "$hyprctl" notify -1 15000 "rgb(ff8a1f)" "SAFE MODE: no panels. SUPER + R starts the whole shell." >/dev/null 2>&1 ) &
}

# Record this start; true when the shell should not be started.
decide() {
    local now cutoff count=0 t kept=()
    # Chosen at the login screen, safe mode stays even when the automatic entry is turned off.
    if [[ "$(setting safe-mode)" == off && "$(cut -d' ' -f1 "$flag" 2>/dev/null)" != manual ]]; then
        rm -f -- "$flag" "$starts"
        return 1
    fi
    now=$(date +%s)
    cutoff=$((now - window))
    if [[ -r "$starts" ]]; then
        while IFS= read -r t; do
            [[ "$t" =~ ^[0-9]+$ ]] && kept+=("$t")
        done <"$starts"
    fi
    kept+=("$now")
    (( ${#kept[@]} > 10 )) && kept=("${kept[@]: -10}")
    mkdir -p -- "$state_dir" 2>/dev/null && printf '%s\n' "${kept[@]}" >"$starts"
    for t in "${kept[@]}"; do (( t >= cutoff )) && count=$((count + 1)); done
    if is_on; then return 0; fi
    if (( count >= limit )); then
        turn_on auto "${count} sessions in $((window / 60)) minutes" && return 0
    fi
    return 1
}

case "${1:-}" in
    --start-shell)
        shift
        [[ $# -gt 0 ]] || { echo "usage: wille-safe.sh --start-shell CMD..." >&2; exit 2; }
        if decide; then
            logbook FLASH "SAFE MODE: the desktop shell was not started ($(reason))"
            announce
            exit 0
        fi
        exec "$@"
        ;;
    --active) is_on ;;
    --status)
        if is_on; then echo "safe mode: ON ($(reason))"; else echo "safe mode: off"; fi
        ;;
    --on)
        turn_on manual "turned on by hand" || exit 1
        logbook PRIORITY "SAFE MODE turned on by hand"
        "${WILLE_STOP_SH:-$quickshell_dir/restart.sh}" --stop
        echo "safe mode: ON (the desktop shell is stopped; SUPER + R or 'wille safe off' to leave)"
        ;;
    --off)
        clear_all
        logbook ROUTINE "SAFE MODE left; the whole shell is starting"
        "${WILLE_RESTART_SH:-$quickshell_dir/restart.sh}"
        ;;
    --clear) clear_all ;;
    --session)
        turn_on manual "chosen at the login screen" || exit 1
        logbook PRIORITY "SAFE MODE chosen at the login screen"
        if [[ -n "${WILLE_SESSION_CMD:-}" ]]; then
            # shellcheck disable=SC2086
            exec $WILLE_SESSION_CMD
        fi
        command -v start-hyprland >/dev/null 2>&1 && exec start-hyprland
        exec Hyprland
        ;;
    *) echo "usage: wille-safe.sh [--start-shell CMD... | --active | --status | --on | --off | --clear | --session]" >&2; exit 2 ;;
esac
