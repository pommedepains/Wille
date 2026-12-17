#!/usr/bin/env bash
# The color scheme chosen in the settings menu (Color scheme), told to the applications.
#
#   wille-appearance.sh --apply   write it where applications look (the settings menu calls
#                                 this, and Hyprland at login)
#   wille-appearance.sh --print   dark, light or system
#
# How an application finds out:
#   - org.gnome.desktop.interface color-scheme (prefer-dark / prefer-light / default). The
#     xdg-desktop-portal-gtk portal serves it as org.freedesktop.appearance color-scheme,
#     which GTK 4, libadwaita, Firefox, Chromium and Electron programs and Qt 6.5 or
#     newer read, and they change at once, without a restart.
#   - the GTK 3 theme: Adwaita becomes Adwaita-dark (and back), only when that is the theme
#     in use, so a theme you chose yourself is left alone.
#   - gtk-application-prefer-dark-theme in the GTK 3 and 4 settings.ini, for programs that
#     read the file and not the portal.
#   - the colours of Wille itself: dark or light is written to $XDG_STATE_HOME/wille/appearance
#     (Theme.qml follows that file live) and the Waybar palette is swapped (Waybar reloads its
#     style), the Kitty colours (wille-colors.conf, Kitty reloads on SIGUSR1) and the Hyprland
#     borders (hyprland.lua reads the same file; Hyprland is reloaded when the choice changes).
#     LIGHT makes the interface white; DARK and SYSTEM keep it dark.
# "system" restores the neutral value (default) and removes the line it wrote, then stops
# touching anything.
#
# Environment (tests): WILLE_GTK_DIR=dir    replaces ~/.config for the settings.ini files and Waybar
#                      WILLE_STATE_DIR=dir  replaces $XDG_STATE_HOME/wille
#                      WILLE_NO_RELOAD=1    do not signal Waybar, Kitty or Hyprland
set -u

script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P) || exit 1
settings="$script_dir/../wille-settings.sh"
choice=$("$settings" --get color-scheme 2>/dev/null)
case "$choice" in dark|light) ;; *) choice=system ;; esac
config_dir="${WILLE_GTK_DIR:-${XDG_CONFIG_HOME:-$HOME/.config}}"

# Set gtk-application-prefer-dark-theme in FILE's [Settings] group; "remove" deletes it.
write_ini() {
    local file="$1" value="$2" tmp
    if [[ "$value" == remove ]]; then
        [[ -f "$file" ]] || return 0
        tmp=$(mktemp "${file}.XXXXXX") || return 0
        grep -v '^gtk-application-prefer-dark-theme=' "$file" >"$tmp"
        cat -- "$tmp" >"$file"
        rm -f -- "$tmp"
        return 0
    fi
    mkdir -p -- "$(dirname -- "$file")" || return 0
    [[ -f "$file" ]] || printf '[Settings]\n' >"$file"
    tmp=$(mktemp "${file}.XXXXXX") || return 0
    awk -v v="$value" '
        /^\[Settings\]/ { print; print "gtk-application-prefer-dark-theme=" v; seen = 1; next }
        /^gtk-application-prefer-dark-theme=/ { next }
        { print }
        END { if (!seen) { print "[Settings]"; print "gtk-application-prefer-dark-theme=" v } }
    ' "$file" >"$tmp" && cat -- "$tmp" >"$file"
    rm -f -- "$tmp"
}

# Copy colours/palette-MODE over colours/palette (the file a program includes); true when it changed.
swap_palette() {
    local dir="$1" base="$2" ext="$3" mode="$4"
    [[ -f "$dir/$base-$mode.$ext" ]] || return 1
    cmp -s -- "$dir/$base-$mode.$ext" "$dir/$base.$ext" 2>/dev/null && return 1
    cp -f -- "$dir/$base-$mode.$ext" "$dir/$base.$ext" || return 1
}

# Wille's own colours: the state file for the shell and Hyprland, the palette for Waybar and Kitty.
apply_interface() {
    local mode=dark state_dir="${WILLE_STATE_DIR:-${XDG_STATE_HOME:-$HOME/.local/state}/wille}" tmp changed=false
    [[ "$choice" == light ]] && mode=light
    mkdir -p -- "$state_dir" || return 0
    tmp=$(mktemp "$state_dir/appearance.XXXXXX") || return 0
    printf '%s\n' "$mode" >"$tmp"
    if cmp -s -- "$tmp" "$state_dir/appearance" 2>/dev/null; then
        rm -f -- "$tmp"
    else
        mv -f -- "$tmp" "$state_dir/appearance"
        changed=true
    fi
    local bar=false term=false
    swap_palette "$config_dir/waybar" palette css "$mode" && bar=true
    swap_palette "$config_dir/kitty" wille-colors conf "$mode" && term=true
    [[ "${WILLE_NO_RELOAD:-}" == 1 ]] && return 0
    # A reload has been known to kill Waybar: when it was running, check on it a moment later.
    if $bar && pkill -SIGUSR2 -x waybar >/dev/null 2>&1 && [[ "${WILLE_NO_WATCH:-}" != 1 ]]; then
        "$(dirname "${BASH_SOURCE[0]}")/wille-waybar.sh" --watch >/dev/null 2>&1 &
    fi
    ! $term || pkill -SIGUSR1 -x kitty >/dev/null 2>&1 || true
    # Hyprland reads the colour of its borders when its configuration loads.
    if $changed && command -v hyprctl >/dev/null 2>&1; then timeout 3 hyprctl reload >/dev/null 2>&1 || true; fi
}

apply() {
    local scheme theme ini
    case "$choice" in
        dark)  scheme=prefer-dark;  ini=1 ;;
        light) scheme=prefer-light; ini=0 ;;
        *)     scheme=default;      ini=remove ;;
    esac
    if command -v gsettings >/dev/null 2>&1; then
        gsettings set org.gnome.desktop.interface color-scheme "$scheme" >/dev/null 2>&1
        theme=$(gsettings get org.gnome.desktop.interface gtk-theme 2>/dev/null | tr -d "'")
        case "$choice:$theme" in
            dark:Adwaita|dark:"")   gsettings set org.gnome.desktop.interface gtk-theme Adwaita-dark >/dev/null 2>&1 ;;
            light:Adwaita-dark|system:Adwaita-dark)
                                    gsettings set org.gnome.desktop.interface gtk-theme Adwaita >/dev/null 2>&1 ;;
        esac
    fi
    write_ini "$config_dir/gtk-3.0/settings.ini" "$ini"
    write_ini "$config_dir/gtk-4.0/settings.ini" "$ini"
    apply_interface
}

case "${1:-}" in
    --print) printf '%s\n' "$choice" ;;
    --apply) apply; exit 0 ;;
    *) printf 'usage: wille-appearance.sh [--apply | --print]\n' >&2; exit 2 ;;
esac
