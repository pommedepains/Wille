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
# "system" restores the neutral value (default) and removes the line it wrote, then stops
# touching anything.
#
# Environment (tests): WILLE_GTK_DIR=dir  replaces ~/.config for the settings.ini files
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
}

case "${1:-}" in
    --print) printf '%s\n' "$choice" ;;
    --apply) apply; exit 0 ;;
    *) printf 'usage: wille-appearance.sh [--apply | --print]\n' >&2; exit 2 ;;
esac
