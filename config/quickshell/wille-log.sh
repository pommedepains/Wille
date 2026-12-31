#!/usr/bin/env bash
# Wille logbook: one line per event, stamped with a date-time group.
#
#   wille-log.sh [LEVEL] SOURCE message...   append an event (LEVEL: ROUTINE, PRIORITY, FLASH)
#   wille-log.sh --show [N]                  print the last N events (default 50)
#   wille-log.sh --follow                    print the last events and keep following
#   wille-log.sh --view                      open the logbook in a terminal window
#   wille-log.sh --path                      print the logbook file name
#   wille-log.sh --seen                      mark the last FLASH as read (the bar pill goes away)
#
# 011935BOCT26 ROUTINE  LOCK      session locked
#
# A FLASH line (apart from the health check's, which the bar shows from its own record) is also
# remembered in `last-flash` beside the logbook, and the bar pill (scripts/wille-alert.sh) shows
# it for 12 hours or until it is read: --view and --seen mark it read.
#
# The level is optional and defaults to ROUTINE. Writing never fails the caller:
# whatever goes wrong, the exit status is 0. The file stays small: past 512 KiB
# it is moved to logbook.log.1 and a new one starts.
#
# WILLE_LOG_FILE=path   use another file     WILLE_LOG_NOW=epoch   fixed time (tests)
set -u

state_home="${XDG_STATE_HOME:-$HOME/.local/state}"
log_file="${WILLE_LOG_FILE:-$state_home/wille/logbook.log}"
max_bytes=524288

months=(JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC)

# Same letters as Dtg.js: Z is UTC, A-I are +1..+9, K-M are +10..+12, N-Y are -1..-12.
zone_letter() {
    local offset="$1" sign=1 minutes hours code
    [[ "$offset" =~ ^([+-])([0-9]{2})([0-9]{2})$ ]] || { echo Z; return; }
    [[ "${BASH_REMATCH[1]}" == - ]] && sign=-1
    minutes=$(( sign * (10#${BASH_REMATCH[2]} * 60 + 10#${BASH_REMATCH[3]}) ))
    # Round to whole hours, halves upward, as Math.round does.
    hours=$(( (minutes + 30 + 6000) / 60 - 100 ))
    if (( hours == 0 )); then code=90
    elif (( hours >= 1 && hours <= 9 )); then code=$(( 64 + hours ))
    elif (( hours >= 10 && hours <= 12 )); then code=$(( 65 + hours ))
    elif (( hours <= -1 && hours >= -12 )); then code=$(( 77 - hours ))
    else code=90
    fi
    printf "\\x$(printf '%x' "$code")"
}

dtg() {
    local at="$1" day hour minute month year offset
    if [[ -n "$at" ]]; then
        read -r day hour minute month year offset < <(date -d "@$at" '+%d %H %M %m %y %z')
    else
        read -r day hour minute month year offset < <(date '+%d %H %M %m %y %z')
    fi
    printf '%s%s%s%s%s%s' "$day" "$hour" "$minute" "$(zone_letter "$offset")" "${months[10#$month - 1]}" "$year"
}

append() {
    local level=ROUTINE source message line size
    case "${1:-}" in ROUTINE|PRIORITY|FLASH) level="$1"; shift ;; esac
    source="${1:-LOG}"; shift || true
    message="$*"
    # One event, one line, nothing a terminal would act on.
    message=${message//$'\n'/ }
    message=${message//[^[:print:]]/ }
    source=${source//[^A-Za-z0-9_-]/}
    source=${source^^}
    [[ -n "$source" ]] || source=LOG
    line=$(printf '%s %-8s %-9s %s' "$(dtg "${WILLE_LOG_NOW:-}")" "$level" "$source" "$message")
    mkdir -p -- "$(dirname -- "$log_file")" 2>/dev/null || return 0
    size=$(stat -c %s -- "$log_file" 2>/dev/null || echo 0)
    if (( size > max_bytes )); then
        mv -f -- "$log_file" "$log_file.1" 2>/dev/null || true
    fi
    printf '%s\n' "$line" >>"$log_file" 2>/dev/null || true
    if [[ "$level" == FLASH && "$source" != HEALTH ]]; then
        printf '%s\t%s %s\n' "${WILLE_LOG_NOW:-$(date +%s)}" "$source" "$message" >"$(dirname -- "$log_file")/last-flash" 2>/dev/null || true
    fi
}

mark_seen() {
    mkdir -p -- "$(dirname -- "$log_file")" 2>/dev/null || return 0
    printf '%s\n' "${WILLE_LOG_NOW:-$(date +%s)}" >"$(dirname -- "$log_file")/flash-seen" 2>/dev/null || true
}

case "${1:-}" in
    --show)
        count="${2:-50}"
        [[ "$count" =~ ^[0-9]+$ ]] || count=50
        [[ -r "$log_file" ]] && tail -n "$count" -- "$log_file"
        exit 0
        ;;
    --follow)
        mkdir -p -- "$(dirname -- "$log_file")" 2>/dev/null; touch -- "$log_file" 2>/dev/null
        exec tail -n 50 -F -- "$log_file"
        ;;
    --seen)
        mark_seen
        exit 0
        ;;
    --view)
        mark_seen
        self=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)/$(basename -- "${BASH_SOURCE[0]}")
        command -v kitty >/dev/null 2>&1 || { "$self" --show 200; exit 0; }
        exec kitty --title "WILLE // LOGBOOK" "$self" --follow
        ;;
    --path)
        printf '%s\n' "$log_file"
        exit 0
        ;;
    "")
        printf 'usage: wille-log.sh [LEVEL] SOURCE message... | --show [N] | --follow | --view | --seen | --path\n' >&2
        exit 0
        ;;
    *)
        append "$@"
        exit 0
        ;;
esac
