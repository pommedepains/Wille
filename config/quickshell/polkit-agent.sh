#!/usr/bin/env bash
# The polkit agent: the small window that asks for your password when a program
# needs more rights (mounting a disk, changing the network, a package manager).
#
#   polkit-agent.sh --start    start an agent unless one already runs (the default)
#   polkit-agent.sh --status   exit 0 if an agent runs, 1 if none does
#
# Any of the usual agents counts, so a desktop that already brought its own is left
# alone. If none can start, the reason goes to the logbook and to
# $XDG_STATE_HOME/wille/polkit-agent.log, so "it does not load" has an answer.
set -u

state_home="${XDG_STATE_HOME:-$HOME/.local/state}"
log_dir="$state_home/wille"
script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P) || exit 0
uid=$(id -u)

# The first letter is bracketed so the pattern never matches a shell whose own
# command line contains it.
running_pattern='[p]olkit-(kde|gnome|mate)-authentication-agent-1|[h]yprpolkitagent|[x]fce-polkit|[l]xqt-policykit-agent'

agent_running() { pgrep -u "$uid" -f "$running_pattern" >/dev/null 2>&1; }

log_event() {
    [[ -x "$script_dir/wille-log.sh" ]] && "$script_dir/wille-log.sh" "$1" POLKIT "$2" >/dev/null 2>&1
    return 0
}

candidates=(
    /usr/lib/polkit-kde-authentication-agent-1
    /usr/lib/hyprpolkitagent/hyprpolkitagent
    /usr/lib/polkit-gnome/polkit-gnome-authentication-agent-1
    /usr/lib/mate-polkit/polkit-mate-authentication-agent-1
    /usr/lib/xfce-polkit/xfce-polkit
    /usr/bin/lxqt-policykit-agent
)

# WILLE_POLKIT_CANDIDATES="path:path"   other programs to try (tests)
if [[ -n "${WILLE_POLKIT_CANDIDATES:-}" ]]; then
    IFS=: read -r -a candidates <<<"$WILLE_POLKIT_CANDIDATES"
fi

start_agent() {
    agent_running && exit 0
    local bin="" candidate
    for candidate in "${candidates[@]}"; do
        [[ -x "$candidate" ]] && { bin=$candidate; break; }
    done
    if [[ -z "$bin" && -z "${WILLE_POLKIT_CANDIDATES:-}" ]]; then
        # Not where it is usually put: look for any agent the package installed.
        bin=$(find /usr/lib /usr/libexec -maxdepth 2 -type f -perm -u+x \
            \( -name '*polkit*agent*' -o -name '*polkit*authentication*' \) 2>/dev/null | head -n 1)
    fi
    if [[ -z "$bin" ]]; then
        log_event PRIORITY "no polkit agent is installed (pacman -S polkit-kde-agent)"
        exit 0
    fi
    mkdir -p -- "$log_dir" 2>/dev/null
    local out="$log_dir/polkit-agent.log"
    if [[ ! -w "$log_dir" ]]; then out=/dev/null; fi
    "$bin" >"$out" 2>&1 &
    local pid=$!
    sleep "${WILLE_POLKIT_GRACE:-3}"       # how long it must stay up to count as started
    if kill -0 "$pid" 2>/dev/null; then
        log_event ROUTINE "agent started: ${bin##*/}"
        wait "$pid"
        exit 0
    fi
    # It ended within seconds. Another agent may have taken the session meanwhile.
    agent_running && exit 0
    log_event PRIORITY "${bin##*/} stopped at once; see $out"
    exit 1
}

case "${1:---start}" in
    --start) start_agent ;;
    --status) agent_running ;;
    *) printf 'usage: polkit-agent.sh [--start|--status]\n' >&2; exit 2 ;;
esac
