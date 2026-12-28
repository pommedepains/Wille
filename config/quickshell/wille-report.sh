#!/usr/bin/env bash
# Wille report: one text file that says what this machine is running and what the shell says.
#
#   wille-report.sh              write the report in your home folder and print its name
#   wille-report.sh --stdout     print it instead
#
# Meant to be sent when something does not work: versions, the last health check, the settings,
# the end of the Quickshell log and of the logbook. It is read-only; nothing is changed. Your user
# name, your home folder and the name of the machine are replaced, and the text of the bar
# (bar-text) and the words of the assistant's personality (ai-persona-text) are left out, so the file can be shared as it is. Read it before sending anyway.
#
# Inputs that tests redirect: WILLE_REPORT_DIR, WILLE_QS_LOG_FILE, WILLE_SETTINGS_FILE,
# WILLE_JOURNALCTL, WILLE_COREDUMPCTL.
set -u

script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P) || exit 1
config_home="${XDG_CONFIG_HOME:-$HOME/.config}"
state_home="${XDG_STATE_HOME:-$HOME/.local/state}"
settings_file="${WILLE_SETTINGS_FILE:-$config_home/wille/wille.conf}"
report_dir="${WILLE_REPORT_DIR:-$HOME}"

# sed pattern for a literal string.
literal() { printf '%s' "$1" | sed 's/[][\.*^$/]/\\&/g'; }

scrub() {
    local home_re user_re host_re host
    home_re=$(literal "$HOME")
    user_re=$(literal "${USER:-$(id -un 2>/dev/null)}")
    host=$(hostname 2>/dev/null || cat /etc/hostname 2>/dev/null || true)
    local script=(-e "s/${home_re}/~/g")
    [[ -n "${user_re}" ]] && script+=(-e "s/\\b${user_re}\\b/USER/g")
    if [[ -n "$host" ]]; then host_re=$(literal "$host"); script+=(-e "s/\\b${host_re}\\b/HOST/g"); fi
    sed "${script[@]}"
}

# A command's first lines, or a note when it is not there.
probe() {
    local label="$1"; shift
    command -v "$1" >/dev/null 2>&1 || { printf '%s: not installed\n' "$label"; return 0; }
    printf '%s: ' "$label"
    "$@" 2>&1 | head -n "${PROBE_LINES:-1}"
}

section() { printf '\n== %s ==\n' "$1"; }

# What the boot before this one did: how many boots lately, whether a desktop session ever started
# (a user with no journal entries never got past the login screen), what the login manager and the
# kernel complained about, and any crash dump. Needs the journal; says so when it is not there.
previous_boot() {
    local reader="${WILLE_JOURNALCTL:-journalctl}" dumps="${WILLE_COREDUMPCTL:-coredumpctl}" uid
    command -v "$reader" >/dev/null 2>&1 || { echo "journalctl not installed"; return 0; }
    uid=$(id -u 2>/dev/null || echo 0)
    printf 'boots on record: %s\n' "$("$reader" --list-boots --no-pager 2>/dev/null | grep -c .)"
    if ! "$reader" -b -1 --no-pager -n 1 >/dev/null 2>&1; then
        echo "no previous boot in the journal"
        return 0
    fi
    if [[ -n "$("$reader" -b -1 --no-pager -n 1 "_UID=${uid}" 2>/dev/null | grep -v '^-- ')" ]]; then
        echo "desktop session: started (it left entries in the journal)"
    else
        echo "desktop session: NEVER STARTED (nothing from this user; the login screen was the last thing shown)"
    fi
    echo "-- login manager, warnings and above (last 15) --"
    "$reader" -b -1 -u sddm -p warning --no-pager 2>/dev/null | tail -n 15
    echo "-- kernel, errors (last 15) --"
    "$reader" -b -1 -k -p err --no-pager 2>/dev/null | tail -n 15
    if command -v "$dumps" >/dev/null 2>&1; then
        echo "-- crash dumps, last 3 days (last 5) --"
        "$dumps" list --no-pager --since "-3days" 2>/dev/null | tail -n 5
    fi
}

report() {
    local logbook
    printf 'WILLE REPORT %s\n' "$(date '+%d%H%MZ %b %Y' -u | tr '[:lower:]' '[:upper:]')"

    section "VERSIONS"
    probe "kernel" uname -sr
    probe "hyprland" hyprctl version
    probe "quickshell" qs --version
    # Waybar prints a log line before its version.
    if command -v waybar >/dev/null 2>&1; then
        printf 'waybar: %s\n' "$(waybar --version 2>&1 | grep -m1 -i 'waybar' || echo '(version not printed)')"
    else
        printf 'waybar: not installed\n'
    fi
    if command -v pacman >/dev/null 2>&1; then
        printf 'packages: '
        pacman -Q qt6-base qt6-declarative quickshell hyprland waybar 2>/dev/null | paste -sd' ' -
    fi
    printf 'session: %s / %s\n' "${XDG_SESSION_TYPE:-?}" "${XDG_CURRENT_DESKTOP:-?}"

    section "PREVIOUS BOOT"
    previous_boot

    section "HEALTH (last check)"
    if [[ -x "$script_dir/wille-health.sh" ]]; then "$script_dir/wille-health.sh" --status 2>&1; else echo "wille-health.sh not found"; fi

    section "SETTINGS (wille.conf, bar-text and ai-persona-text left out)"
    if [[ -r "$settings_file" ]]; then grep -vE '^[[:space:]]*(bar-text|ai-persona-text)[[:space:]]*=' "$settings_file"; else echo "no settings file"; fi

    section "QUICKSHELL LOG (last 200 lines)"
    if [[ -n "${WILLE_QS_LOG_FILE:-}" ]]; then
        tail -n 200 -- "$WILLE_QS_LOG_FILE" 2>/dev/null || echo "no log"
    elif command -v qs >/dev/null 2>&1; then
        timeout 5 qs log 2>&1 | sed 's/\x1b\[[0-9;]*m//g' | tail -n 200
    else
        echo "qs not installed"
    fi

    section "WAYBAR LOG (this run, last 40 lines; the run before follows)"
    waybar_log="${WILLE_WAYBAR_LOG:-$state_home/wille/waybar.log}"
    if [[ -r "$waybar_log" ]]; then tail -n 40 -- "$waybar_log"; else echo "no waybar log (Waybar was not started by Wille)"; fi
    if [[ -r "$waybar_log.1" ]]; then echo "-- previous run --"; tail -n 20 -- "$waybar_log.1"; fi

    section "LOGBOOK (last 40 lines)"
    logbook=$("$script_dir/wille-log.sh" --path 2>/dev/null) || logbook="$state_home/wille/logbook.log"
    tail -n 40 -- "$logbook" 2>/dev/null || echo "no logbook"
}

case "${1:-}" in
    "")
        mkdir -p -- "$report_dir" || exit 1
        file="$report_dir/wille-report-$(date '+%Y%m%d-%H%M%S').txt"
        ( umask 077; report | scrub >"$file" ) || exit 1
        printf '%s\n' "$file"
        ;;
    --stdout) report | scrub ;;
    *) printf 'usage: wille-report.sh [--stdout]\n' >&2; exit 2 ;;
esac
