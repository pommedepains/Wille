#!/usr/bin/env bash
# The cursor theme chosen in the settings menu (Cursor, Cursor size).
#
#   wille-cursor.sh --apply   set it now in Hyprland and GTK (the settings menu calls this,
#                             and Hyprland at login)
#   wille-cursor.sh --print   "THEME SIZE", or only "SIZE" when the system cursor is kept
#
# "angular" is the Wille-Angular theme installed by install.sh. "custom" is the theme
# named in cursor-name (any cursor theme installed on the system); if that name is not an
# installed theme the angular one is used. "system" leaves the theme alone: a change back
# to it applies at the next login.
#
#   wille-cursor.sh --list    the cursor themes found on this computer
#
# Environment (tests): WILLE_CURSOR_DIRS=dir:dir  where to look for themes
set -u

script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P) || exit 1
settings="$script_dir/../wille-settings.sh"

get() { "$settings" --get "$1" 2>/dev/null; }

# The folders that can hold icon and cursor themes.
theme_dirs() {
    if [[ -n "${WILLE_CURSOR_DIRS:-}" ]]; then
        tr ':' '\n' <<<"$WILLE_CURSOR_DIRS"
        return
    fi
    printf '%s\n' "$HOME/.icons" "${XDG_DATA_HOME:-$HOME/.local/share}/icons"
    local dir
    while IFS= read -r dir; do
        [[ -n "$dir" ]] && printf '%s\n' "$dir/icons"
    done < <(tr ':' '\n' <<<"${XDG_DATA_DIRS:-/usr/local/share:/usr/share}")
}

# A cursor theme is a folder with a cursors/ folder inside.
installed() {
    local dir
    while IFS= read -r dir; do
        [[ -d "$dir/$1/cursors" ]] && return 0
    done < <(theme_dirs)
    return 1
}

choice=$(get cursor)
size=$(get cursor-size)
[[ "$size" =~ ^[0-9]+$ ]] || size=24
theme="Wille-Angular"
case "$choice" in
    system) theme="" ;;
    custom)
        name=$(get cursor-name)
        # Names are plain: letters, digits, dots, dashes, underscores and spaces.
        if [[ "$name" =~ ^[A-Za-z0-9._\ -]+$ ]] && installed "$name"; then
            theme="$name"
        fi
        ;;
esac

case "${1:-}" in
    --list)
        while IFS= read -r dir; do
            for found in "$dir"/*/cursors; do
                [[ -d "$found" ]] && basename -- "$(dirname -- "$found")"
            done
        done < <(theme_dirs) | sort -u
        ;;
    --print)
        printf '%s\n' "${theme:+$theme }$size"
        ;;
    --apply)
        [[ -n "$theme" ]] || exit 0
        command -v hyprctl >/dev/null 2>&1 && timeout 3 hyprctl setcursor "$theme" "$size" >/dev/null 2>&1
        if command -v gsettings >/dev/null 2>&1; then
            gsettings set org.gnome.desktop.interface cursor-theme "$theme" >/dev/null 2>&1
            gsettings set org.gnome.desktop.interface cursor-size "$size" >/dev/null 2>&1
        fi
        exit 0
        ;;
    *)
        printf 'usage: wille-cursor.sh [--apply | --print | --list]\n' >&2
        exit 2
        ;;
esac
