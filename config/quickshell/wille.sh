#!/usr/bin/env bash
# wille: the commands of the system in one place.
#
#   wille health [--status]      check the desktop now and print what was found (--status: the last check)
#   wille doctor [--fix [--yes]] the findings of the health check, with the repair for each (--fix: one at a time)
#   wille preflight [--root DIR] does this configuration start? (dry run of Hyprland's Lua, the QML, the scripts)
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
#   wille restart                restart the shell (the lock stays); it also ends safe mode
#   wille defaults [ROLE [ID]]   the default applications; with a role, its choices; with an ID, set it
#   wille safe [on|off|status]   safe mode: the desktop without its panels (off: the whole shell again)
#   wille sddm                   install the login theme that goes with this Wille (asks for sudo)
#   wille snapshot [--home]      a read-only btrfs snapshot of the system now (--home: of /home)
#   wille snapshots              the snapshots, and how to go back to one
#   wille ai [ask TEXT | key | use AI | model NAME | models | voice [install] | status | clear]   the assistant (SUPER + A)
#   wille version                the installed version
#
# Environment (tests): WILLE_REPO_URL=url, WILLE_CLONE_DIR=dir, WILLE_FINDMNT, WILLE_BTRFS,
# WILLE_SNAPSHOT_DIR, WILLE_HOME_SNAPSHOT_DIR, WILLE_SNAPSHOT_KEEP, WILLE_SDDM_THEMES_DIR, WILLE_SDDM_CONF_DIR, WILLE_SDDM_REF_DIR.
set -u

here=$(cd -- "$(dirname -- "$(readlink -f -- "${BASH_SOURCE[0]}")")" && pwd -P) || exit 1
repo_url="${WILLE_REPO_URL:-https://github.com/pommedepains/Wille.git}"

COMMANDS="ai health doctor preflight update upgrade report log settings export import night shortcuts screens restart defaults safe sddm snapshot snapshots version help"

usage() { sed -n '2,28p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; }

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

# ─── Snapshots (btrfs) ──────────────────────────────────────────────
# A read-only snapshot of a subvolume, kept inside it: the system in /.wille-snapshots and, on
# request, /home in /home/.wille-snapshots (a separate subvolume). Only the newest few of each are
# kept. Going back to a system snapshot is done from a live USB: see docs/controls.md.
snapshot_dir="${WILLE_SNAPSHOT_DIR:-/.wille-snapshots}"
home_snapshot_dir="${WILLE_HOME_SNAPSHOT_DIR:-/home/.wille-snapshots}"
snapshot_keep="${WILLE_SNAPSHOT_KEEP:-5}"
system_name_re='^(pre-upgrade|manual)-[0-9]{8}-[0-9]{6}$'
home_name_re='^home-[0-9]{8}-[0-9]{6}$'

root_is_btrfs() { [[ "$("${WILLE_FINDMNT:-findmnt}" -no FSTYPE / 2>/dev/null)" == btrfs ]]; }
# /home counts only when it is a mount of its own (a subvolume); inside the root it is already in
# every system snapshot.
home_is_btrfs_mount() { [[ "$("${WILLE_FINDMNT:-findmnt}" -no FSTYPE /home 2>/dev/null)" == btrfs ]]; }

# snapshot_names DIR REGEX: the snapshots of ours in DIR, oldest first.
snapshot_names() {
    local dir=$1 re=$2 name
    [[ -d "$dir" ]] || return 0
    for name in "$dir"/*; do
        name=${name##*/}
        [[ "$name" =~ $re ]] && printf '%s\n' "$name"
    done | sort
}

# make_snapshot SOURCE DIR NAME REGEX: status 0 made, anything else a failure.
make_snapshot() {
    local source=$1 dir=$2 name=$3 re=$4 btrfs="${WILLE_BTRFS:-btrfs}" old total
    command -v "$btrfs" >/dev/null 2>&1 || { say "btrfs-progs is not installed: no snapshot." >&2; return 1; }
    if ! { sudo mkdir -p -- "$dir" && sudo "$btrfs" subvolume snapshot -r "$source" "$dir/$name" >/dev/null; }; then
        say "The snapshot could not be made." >&2
        return 1
    fi
    say "Snapshot $name made."
    total=$(snapshot_names "$dir" "$re" | wc -l)
    while (( total > snapshot_keep )); do
        old=$(snapshot_names "$dir" "$re" | head -n 1)
        sudo "$btrfs" subvolume delete "$dir/$old" >/dev/null 2>&1 || break
        say "Old snapshot $old removed."
        total=$((total - 1))
    done
    return 0
}

# Status: 0 made, 3 not applicable (not btrfs), anything else a failure.
# cmd_snapshot [KIND]        the system (KIND: manual, or pre-upgrade from wille upgrade)
# cmd_snapshot --home        /home, when it is a subvolume of its own
cmd_snapshot() {
    local stamp
    stamp=$(date +%Y%m%d-%H%M%S)
    if [[ "${1:-}" == --home ]]; then
        home_is_btrfs_mount || { say "/home is not a btrfs subvolume of its own (a system snapshot already holds it): no snapshot."; return 3; }
        make_snapshot /home "$home_snapshot_dir" "home-$stamp" "$home_name_re"
        return
    fi
    root_is_btrfs || { say "The system is not on btrfs: no snapshot."; return 3; }
    make_snapshot / "$snapshot_dir" "${1:-manual}-$stamp" "$system_name_re"
}

cmd_snapshots() {
    local names found=false
    names=$(snapshot_names "$snapshot_dir" "$system_name_re")
    if [[ -n "$names" ]]; then
        found=true
        say "System snapshots in $snapshot_dir (newest last; the last $snapshot_keep are kept):"
        printf '  %s\n' $names
    fi
    names=$(snapshot_names "$home_snapshot_dir" "$home_name_re")
    if [[ -n "$names" ]]; then
        found=true
        say "Home snapshots in $home_snapshot_dir (newest last; the last $snapshot_keep are kept):"
        printf '  %s\n' $names
    fi
    $found || say "No snapshot yet."
    say
    say "To go back to a system snapshot, start from a live USB; the steps are in docs/controls.md (Snapshot before updates)."
    say "A home snapshot is browsable as it is: its files are under $home_snapshot_dir/NAME."
}

# ─── Login theme ────────────────────────────────────────────────────
cmd_sddm() {
    local ref="${WILLE_SDDM_REF_DIR:-${XDG_CONFIG_HOME:-$HOME/.config}/wille/sddm-theme}"
    local dest="${WILLE_SDDM_THEMES_DIR:-/usr/share/sddm/themes}/wille"
    local conf_dir="${WILLE_SDDM_CONF_DIR:-/etc/sddm.conf.d}" file same=true
    [[ -d "$ref" ]] || { say "No Wille login theme was installed here: run the installer and accept the login screen." >&2; return 1; }
    for file in "$ref"/*; do
        [[ -f "$file" ]] && { cmp -s -- "$file" "$dest/${file##*/}" || same=false; }
    done
    if $same && [[ -r "$conf_dir/10-wille.conf" ]]; then
        say "The login theme is up to date."
        return 0
    fi
    say "Installing the login theme (sudo)."
    sudo install -d -m755 -- "$dest" "$conf_dir" || return 1
    for file in "$ref"/*; do
        [[ -f "$file" ]] && { sudo install -m644 -- "$file" "$dest/${file##*/}" || return 1; }
    done
    printf '[Theme]\nCurrent=wille\n' | sudo tee "$conf_dir/10-wille.conf" >/dev/null || return 1
    say "Done. It appears at the next login screen."
}

cmd_defaults() {
    local ctl="$here/scripts/defaults_ctl.py" role="${1:-}"
    if [[ -z "$role" ]]; then
        python3 -S "$ctl" show
    elif [[ -z "${2:-}" ]]; then
        python3 -S "$ctl" values "$role" | tr ',' '\n' | sed 's/:/   /'
    else
        "$here/wille-settings.sh" --set "app-$role" "$2" && say "$role: $2"
    fi
}

cmd_safe() {
    case "${1:-status}" in
        on|off|status) "$here/scripts/wille-safe.sh" "--${1:-status}" ;;
        *) say "usage: wille safe [on|off|status]" >&2; return 2 ;;
    esac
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

    if [[ "$("$here/wille-settings.sh" --get upgrade-backup 2>/dev/null)" != off ]]; then
        step "Backup of your settings"
        if saved=$("$here/wille-settings.sh" --auto-export 2>/dev/null) && [[ -n "$saved" ]]; then
            say "Saved in $saved (the last 5 are kept; wille settings --import puts one back)."
        else
            say "Your settings could not be backed up; the update goes on." >&2
        fi
    fi

    if [[ "$("$here/wille-settings.sh" --get upgrade-snapshot 2>/dev/null)" != off ]]; then
        step "Snapshot before the update"
        cmd_snapshot pre-upgrade
        case $? in
            0|3) ;;
            *) ask "No snapshot was made. Update anyway?" || { say "Nothing was done."; return 1; } ;;
        esac
    fi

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
                git clone --depth 1 "$repo_url" "$clone/Wille" || return 1
                # The new version must start before it replaces the one that works.
                if ! python3 -S "$clone/Wille/config/quickshell/scripts/preflight.py" --root "$clone/Wille/config"; then
                    say "The new Wille does not pass the preflight: it was not installed. Nothing changed." >&2
                    return 1
                fi
                ( cd "$clone/Wille" && ./install.sh )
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

# The assistant: the window is SUPER + A; here the same assistant from a terminal.
#   wille ai ask "why does my wifi drop?"          a question (text piped in is added as context)
#   journalctl -b -p err | wille ai ask "explain"
cmd_ai() {
    local tool="$here/scripts/assistant_ctl.py" sub="${1:-status}" key
    [[ $# -gt 0 ]] && shift
    case "$sub" in
        ask)    [[ $# -gt 0 ]] || { say 'usage: wille ai ask "your question"'; return 2; }
                python3 -S "$tool" ask --plain -- "$*" ;;
        key)    read -r -s -p "API key (not shown): " key; echo
                printf '%s\n' "$key" | python3 -S "$tool" set-key ;;
        use)    case "${1:-}" in
                    off|local|lmstudio|llamacpp|api|openai) "$here/wille-settings.sh" --set ai-backend "$1" ;;
                    *) say "usage: wille ai use off|local|lmstudio|llamacpp|api|openai   (local: Ollama, api: Anthropic)"; return 2 ;;
                esac ;;
        models) python3 -S "$tool" models ;;
        voice)  python3 -S "$tool" voice "$@" ;;
        model)  [[ $# -eq 1 ]] || { say "usage: wille ai model NAME  (auto: the default of the backend)"; return 2; }
                "$here/wille-settings.sh" --set ai-model "$1" ;;
        status) python3 -S "$tool" status ;;
        clear)  python3 -S "$tool" clear ;;
        *)      say "usage: wille ai [ask TEXT | key | use AI | model NAME | models | voice [install] | status | clear]"; return 2 ;;
    esac
}

case "${1:-help}" in
    ai)       shift; cmd_ai "$@" ;;
    health)   shift; cmd_health "$@" ;;
    doctor)   shift; "$here/wille-doctor.sh" "$@" ;;
    preflight) shift; python3 -S "$here/scripts/preflight.py" "$@" ;;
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
    defaults) shift; cmd_defaults "$@" ;;
    safe)     shift; cmd_safe "$@" ;;
    sddm)     cmd_sddm ;;
    snapshot) shift; if [[ "${1:-}" == --home ]]; then cmd_snapshot --home; else cmd_snapshot manual; fi ;;
    snapshots) cmd_snapshots ;;
    version)  "$here/wille-update.sh" --version ;;
    commands) say "$COMMANDS" ;;
    help|-h|--help) usage ;;
    *) printf 'wille: unknown command %s (wille help)\n' "$1" >&2; exit 2 ;;
esac
