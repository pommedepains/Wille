#!/usr/bin/env bash
# Wille keyboard layout: AZERTY or QWERTY, asked once.
#
#   wille-keyboard.sh [--first-run]   ask on the first start only (autostart)
#   wille-keyboard.sh --retest        forget the answer and ask again
#   wille-keyboard.sh --set us|fr     store a layout and apply it (used by the test)
#   wille-keyboard.sh --seed          the installer: take the answer from the console keymap
#   wille-keyboard.sh --print         print the stored layout, or "unset"
#
# The answer is one word in $XDG_STATE_HOME/wille/keyboard-layout. hyprland.lua
# reads it, so every later login starts with the right layout, and the lock
# screen follows Hyprland. "us" is QWERTY and "fr" is AZERTY. The system layout
# (SDDM and the text console) is set through localectl, which asks polkit.
#
# A kb_layout set in ~/.config/hypr/user.lua is the user's own choice: nothing is
# asked and nothing is changed while it is there.
#
# The installer calls --seed: when /etc/vconsole.conf names a French (AZERTY) or a
# US (QWERTY) console keymap, that is taken as the answer and nothing is asked. No
# file, no KEYMAP line or any other keymap (be-latin1, de, uk...) means "unknown",
# so the question is asked at the first start.
#
# WILLE_KEYBOARD_SKIP_SYSTEM=1   leave localectl alone
# WILLE_VCONSOLE_CONF=path       read this file instead of /etc/vconsole.conf
# WILLE_KEYBOARD_SYNC=1          wait for localectl instead of running it in the background
set -u

script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P) || exit 0
config_home="${XDG_CONFIG_HOME:-$HOME/.config}"
state_home="${XDG_STATE_HOME:-$HOME/.local/state}"
state_dir="$state_home/wille"
state_file="$state_dir/keyboard-layout"
test_qml="$script_dir/widgets/keyboard.qml"

valid_layout() { [[ "${1-}" == us || "${1-}" == fr ]]; }

user_sets_layout() {
    grep -Eq '^[[:space:]]*[^[:space:]-].*kb_layout' "$config_home/hypr/user.lua" 2>/dev/null
}

stored_layout() {
    local value=""
    [[ -r "$state_file" ]] && IFS= read -r value <"$state_file"
    valid_layout "$value" && printf '%s\n' "$value"
}

run_test() {
    command -v qs >/dev/null 2>&1 || exit 0
    [[ -r "$test_qml" ]] || exit 0
    WILLE_KEYBOARD_SCRIPT="$script_dir/wille-keyboard.sh" \
        QT_QPA_PLATFORM=wayland QT_WAYLAND_DISABLE_WINDOWDECORATION=1 \
        exec qs --no-duplicate --path "$test_qml"
}

# "us" or "fr" when the console keymap is plainly QWERTY US or AZERTY France.
console_layout() {
    local conf="${WILLE_VCONSOLE_CONF:-/etc/vconsole.conf}" line value
    [[ -r "$conf" ]] || return 1
    line=$(grep -E '^[[:space:]]*KEYMAP[[:space:]]*=' "$conf" 2>/dev/null | tail -n 1) || return 1
    value=${line#*=}
    value=${value//\"/}
    value=${value//\'/}
    value=${value//[[:space:]]/}
    case "${value,,}" in
        fr|fr-*|fr_*|fr.*) echo fr ;;
        us|us-*|us_*|us.*) echo us ;;
        *) return 1 ;;
    esac
}

# Console and display-manager layout. Best effort: without a polkit agent or
# without systemd the desktop layout is still right.
apply_system_layout() {
    local layout="$1" scope="${2:-all}" console=""
    [[ "${WILLE_KEYBOARD_SKIP_SYSTEM:-0}" == 1 ]] && return 0
    command -v localectl >/dev/null 2>&1 || return 0
    # A console keymap that already means this layout (fr-latin9, us-acentos) is
    # kept as it is rather than replaced by the plain one.
    if [[ "$scope" == all ]]; then
        console=$(console_layout) || console=""
        [[ "$console" == "$layout" ]] && scope=x11
    fi
    if [[ "${WILLE_KEYBOARD_SYNC:-0}" == 1 ]]; then
        localectl set-x11-keymap "$layout" >/dev/null 2>&1 || true
        [[ "$scope" == all ]] && { localectl set-keymap "$layout" >/dev/null 2>&1 || true; }
    else
        ( setsid sh -c 'localectl set-x11-keymap "$1" >/dev/null 2>&1; [ "$2" = all ] && localectl set-keymap "$1" >/dev/null 2>&1' _ "$layout" "$scope" >/dev/null 2>&1 & )
    fi
}

set_layout() {
    local layout="$1" tmp
    valid_layout "$layout" || { printf 'wille-keyboard: layout must be us or fr, not "%s"\n' "$layout" >&2; exit 2; }
    mkdir -p -- "$state_dir" || exit 1
    tmp=$(mktemp "$state_dir/.keyboard-layout.XXXXXX") || exit 1
    printf '%s\n' "$layout" >"$tmp" && mv -f -- "$tmp" "$state_file" || { rm -f -- "$tmp"; exit 1; }

    # Re-reading the configuration is what applies the stored layout.
    if [[ -n "${HYPRLAND_INSTANCE_SIGNATURE:-}" ]] && command -v hyprctl >/dev/null 2>&1; then
        hyprctl reload >/dev/null 2>&1 || true
    fi
    apply_system_layout "$layout"
    "$script_dir/wille-log.sh" ROUTINE KEYBOARD "layout set to $layout ($([[ $layout == fr ]] && echo AZERTY || echo QWERTY))" 2>/dev/null || true
    printf '%s\n' "$layout"
}

case "${1:---first-run}" in
    --first-run)
        stored_layout >/dev/null && exit 0
        user_sets_layout && exit 0
        run_test
        ;;
    --retest)
        rm -f -- "$state_file"
        run_test
        ;;
    --set)
        set_layout "${2-}"
        ;;
    --seed)
        stored_layout >/dev/null && exit 0
        user_sets_layout && exit 0
        layout=$(console_layout) || exit 0
        mkdir -p -- "$state_dir" || exit 0
        printf '%s\n' "$layout" >"$state_file" || exit 0
        apply_system_layout "$layout" x11
        printf '%s\n' "$layout"
        ;;
    --print)
        stored_layout || echo unset
        ;;
    *)
        printf 'usage: wille-keyboard.sh [--first-run | --retest | --set us|fr | --seed | --print]\n' >&2
        exit 2
        ;;
esac
