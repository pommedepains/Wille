#!/usr/bin/env bash
# The session report: one logbook line when a session ends, so `wille log` tells how it went.
#
#   wille-session.sh --start          note the start of the session (Hyprland's start handler)
#   wille-session.sh --end [REASON]   write the report (the power menu, before a log out, a restart
#                                     or a shut down)
#
# The line says how long the session lasted, how many updates were waiting (what the last check
# found: nothing is asked of the network here) and what the last health check found. It is
# PRIORITY when that check had an alert, ROUTINE otherwise. If a new session starts and the one
# before never reported an end (a crash, a power cut), that is logged as PRIORITY.
#
# Environment (tests): WILLE_SESSION_FILE, WILLE_SESSION_NOW (epoch), WILLE_HEALTH_FILE,
# WILLE_UPDATES_CACHE.
set -u

here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P) || exit 0
state_home="${XDG_STATE_HOME:-$HOME/.local/state}"
session_file="${WILLE_SESSION_FILE:-$state_home/wille/session}"
health_file="${WILLE_HEALTH_FILE:-$state_home/wille/health}"
updates_cache="${WILLE_UPDATES_CACHE:-$state_home/wille/updates-info.json}"
log="$here/../wille-log.sh"

now() { printf '%s' "${WILLE_SESSION_NOW:-$(date +%s)}"; }

record() { [[ -x "$log" ]] && "$log" "$1" SESSION "$2" >/dev/null 2>&1; return 0; }

# 3h12m, 45m, 50s
span() {
    local seconds=$1
    if (( seconds >= 3600 )); then
        printf '%dh%02dm' $((seconds / 3600)) $((seconds % 3600 / 60))
    elif (( seconds >= 60 )); then
        printf '%dm' $((seconds / 60))
    else
        printf '%ds' "$seconds"
    fi
}

started_at() {
    local line
    [[ -r "$session_file" ]] || return 1
    IFS= read -r line <"$session_file" || true
    [[ "$line" =~ ^start=([0-9]+)$ ]] || return 1
    printf '%s' "${BASH_REMATCH[1]}"
}

case "${1:-}" in
    --start)
        if previous=$(started_at); then
            record PRIORITY "previous session never reported an end (started $(span $(($(now) - previous))) ago): crash or power cut?"
        fi
        mkdir -p -- "$(dirname -- "$session_file")" 2>/dev/null || exit 0
        printf 'start=%s\n' "$(now)" >"$session_file" 2>/dev/null
        ;;
    --end)
        reason=${2:-end}
        reason=${reason//[^A-Za-z0-9_-]/}
        start=$(started_at) || exit 0
        parts=("ended after $(span $(($(now) - start)))")
        if [[ -r "$updates_cache" ]]; then
            waiting=$(grep -o '"packages": *-\?[0-9]\+' "$updates_cache" 2>/dev/null | grep -o -- '-\?[0-9]\+$')
            if [[ "$waiting" =~ ^[0-9]+$ ]] && (( waiting > 0 )); then
                parts+=("${waiting} update(s) waiting")
            fi
        fi
        alerts=0
        advisories=0
        if [[ -r "$health_file" ]]; then
            alerts=$(grep -c '^alert'$'\t' "$health_file" 2>/dev/null) || alerts=0
            advisories=$(grep -c '^advisory'$'\t' "$health_file" 2>/dev/null) || advisories=0
            if (( alerts + advisories > 0 )); then
                parts+=("health: ${alerts} alert(s), ${advisories} advisory(ies)")
            else
                parts+=("health: nominal")
            fi
        fi
        line=$(IFS=,; printf '%s' "${parts[*]/#/ }")
        line=${line# }
        level=ROUTINE
        (( alerts > 0 )) && level=PRIORITY
        record "$level" "${line} (${reason})"
        rm -f -- "$session_file"
        ;;
    *)
        printf 'usage: wille-session.sh --start | --end [REASON]\n' >&2
        exit 2
        ;;
esac
exit 0
