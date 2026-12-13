#!/usr/bin/env bash
# Idle lock: hypridle with the delay chosen in the settings menu ("Lock after idle").
#
#   wille-idle.sh --start     write the configuration and run hypridle (at login)
#   wille-idle.sh --apply     write it again and restart hypridle if it is running
#                             (wille-settings.sh calls this when the choice changes)
#   wille-idle.sh --print     the configuration that would be used
#
# The base is ~/.config/hypr/hypridle.conf: its first listener locks the session, the
# second turns the screen off. This script keeps everything else in that file and only
# replaces the two timeouts: the lock after the chosen number of minutes, the screen 30
# seconds after it. With "never" both listeners are left out, so the screen stays on and
# the session stays unlocked; the lock on suspend (before_sleep_cmd) still applies.
# The result is written to $XDG_RUNTIME_DIR/wille/hypridle.conf.
#
# Environment (tests): WILLE_IDLE_BASE=file, WILLE_IDLE_OUT=file, WILLE_IDLE_HYPRIDLE=program
set -u

config_home="${XDG_CONFIG_HOME:-$HOME/.config}"
state_home="${XDG_STATE_HOME:-$HOME/.local/state}"
script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P) || exit 1
base="${WILLE_IDLE_BASE:-$config_home/hypr/hypridle.conf}"
out="${WILLE_IDLE_OUT:-${XDG_RUNTIME_DIR:-$state_home}/wille/hypridle.conf}"
hypridle_bin="${WILLE_IDLE_HYPRIDLE:-hypridle}"

# Minutes before the lock; 0 means never. Anything odd counts as the default, five.
minutes() {
    local value
    value=$("$script_dir/wille-settings.sh" --get idle-lock 2>/dev/null)
    [[ "$value" =~ ^[0-9]+$ ]] || value=5
    printf '%s\n' "$value"
}

render() {
    local mins secs
    mins=$(minutes)
    secs=$((mins * 60))
    awk -v lock="$secs" -v off="$((secs + 30))" -v never="$([[ $mins -eq 0 ]] && echo 1 || echo 0)" '
        never == 1 && /^[[:space:]]*listener[[:space:]]*\{/ { exit }
        /^[[:space:]]*timeout[[:space:]]*=/ {
            n++
            if (n == 1) { print "    timeout = " lock; next }
            if (n == 2) { print "    timeout = " off; next }
        }
        { print }
    ' "$base"
}

write_config() {
    [[ -r "$base" ]] || return 1
    local dir tmp
    dir=$(dirname -- "$out")
    mkdir -p -- "$dir" || return 1
    tmp=$(mktemp -- "$dir/.hypridle.XXXXXX") || return 1
    render >"$tmp" || { rm -f -- "$tmp"; return 1; }
    mv -f -- "$tmp" "$out"
}

case "${1:-}" in
    --print)
        [[ -r "$base" ]] || { printf 'no %s\n' "$base" >&2; exit 1; }
        render
        ;;
    --start)
        # Without the base file hypridle starts with its own default configuration.
        if write_config; then
            exec "$hypridle_bin" -c "$out"
        fi
        exec "$hypridle_bin"
        ;;
    --apply)
        write_config || exit 1
        uid=$(id -u)
        # Not running (not installed, or not started yet): the next start uses the file.
        pgrep -u "$uid" -x hypridle >/dev/null 2>&1 || exit 0
        pkill -u "$uid" -x hypridle 2>/dev/null
        for _ in 1 2 3 4 5 6 7 8 9 10; do
            pgrep -u "$uid" -x hypridle >/dev/null 2>&1 || break
            sleep 0.1
        done
        setsid -f "$hypridle_bin" -c "$out" >/dev/null 2>&1
        ;;
    *)
        printf 'usage: wille-idle.sh [--start | --apply | --print]\n' >&2
        exit 2
        ;;
esac
