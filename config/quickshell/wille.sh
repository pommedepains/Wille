#!/usr/bin/env bash
# wille: the commands of the system in one place.
#
#   wille health [--status]      check the desktop now and print what was found (--status: the last check)
#   wille update                 is there a newer Wille? (nothing is installed)
#   wille upgrade [--check]      update the whole system: pacman -Syu, then Wille if it has a new
#                                version, then a health check (--check: only list what is waiting)
#   wille report                 a report to attach to a bug (no password, no host name)
#   wille log [N | --follow]     the logbook
#   wille settings ARGS          wille-settings.sh (list, get, set, reset, backup, restore)
#   wille export [FILE]          all your settings in one archive
#   wille import FILE            put such an archive back
#   wille night [--period]       the automatic night: what it does now
#   wille shortcuts              every keyboard shortcut
#   wille screens                the screens, as the Control Center sees them
#   wille restart                restart the shell (the lock stays)
#   wille version                the installed version
#
# Environment (tests): WILLE_REPO_URL=url, WILLE_CLONE_DIR=dir.
set -u

here=$(cd -- "$(dirname -- "$(readlink -f -- "${BASH_SOURCE[0]}")")" && pwd -P) || exit 1
repo_url="${WILLE_REPO_URL:-https://github.com/pommedepains/Wille.git}"

COMMANDS="health update upgrade report log settings export import night shortcuts screens restart version help"

usage() { sed -n '2,20p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; }

say() { printf '%s\n' "$*"; }
step() { printf '\n== %s ==\n' "$*"; }
ask() { local answer; read -r -p "$1 [y/N] " answer; [[ "$answer" == [yY]* ]]; }

cmd_health() {
    if [[ "${1:-}" == --status ]]; then "$here/wille-health.sh" --status; return; fi
    "$here/wille-health.sh" --run
    "$here/wille-health.sh" --status
}

# What is waiting, without changing anything.
pending_updates() {
    if command -v checkupdates >/dev/null 2>&1; then
        checkupdates 2>/dev/null
    else
        say "(install pacman-contrib for the list of waiting updates; 'wille upgrade' still works)"
    fi
}

cmd_upgrade() {
    case "${1:-}" in
        --check)
            step "System updates waiting"
            pending_updates
            step "Wille"
            "$here/wille-update.sh" --check
            return 0
            ;;
        "") ;;
        *) say "usage: wille upgrade [--check]" >&2; return 2 ;;
    esac
    command -v pacman >/dev/null 2>&1 || { say "wille upgrade needs pacman: this is not an Arch system." >&2; return 1; }

    step "System update (pacman -Syu)"
    say "The whole system is updated at once, never the package lists alone."
    if ! sudo pacman -Syu; then
        say "The system update did not finish. Nothing else was done." >&2
        return 1
    fi

    step "Wille"
    "$here/wille-update.sh" --check
    local status=$?
    case "$status" in
        10)
            if ask "A newer Wille is available. Install it now?"; then
                local clone="${WILLE_CLONE_DIR:-$(mktemp -d)}"
                git clone --depth 1 "$repo_url" "$clone/Wille" && ( cd "$clone/Wille" && ./install.sh )
            fi
            ;;
        0) say "Wille is up to date." ;;
        *) say "Wille: no answer about a newer version (status $status)." ;;
    esac

    step "Health"
    "$here/wille-health.sh" --run
    "$here/wille-health.sh" --status
    say
    say "If the kernel, Hyprland, Quickshell or Qt were updated, log out and in again."
}

cmd_shortcuts() { "$here/wille-binds.sh" --list | awk -F'\t' '$1 != g { g = $1; printf "\n%s\n", g } { printf "  %-34s %s%s\n", $2, $3, ($4 == 1 ? "  (yours)" : "") }'; }

cmd_log() {
    case "${1:-}" in
        --follow) "$here/wille-log.sh" --follow ;;
        "") "$here/wille-log.sh" --show 50 ;;
        *) "$here/wille-log.sh" --show "$1" ;;
    esac
}

case "${1:-help}" in
    health)   shift; cmd_health "$@" ;;
    update)   "$here/wille-update.sh" --check ;;
    upgrade)  shift; cmd_upgrade "$@" ;;
    report)   shift; "$here/wille-report.sh" "$@" ;;
    log)      shift; cmd_log "$@" ;;
    settings) shift; "$here/wille-settings.sh" "$@" ;;
    export)   shift; "$here/wille-settings.sh" --export "$@" ;;
    import)   shift; "$here/wille-settings.sh" --import "$@" ;;
    night)    shift; "$here/scripts/wille-night.sh" "${1:---period}" ;;
    shortcuts) cmd_shortcuts ;;
    screens)  python3 -S "$here/scripts/monitors_ctl.py" list ;;
    restart)  "$here/restart.sh" ;;
    version)  "$here/wille-update.sh" --version ;;
    commands) say "$COMMANDS" ;;
    help|-h|--help) usage ;;
    *) printf 'wille: unknown command %s (wille help)\n' "$1" >&2; exit 2 ;;
esac
