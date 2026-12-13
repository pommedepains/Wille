#!/usr/bin/env bash
# Screenshots with a choice afterwards: copy, save or open.
#
#   wille-shot.sh [region|screen]   take a screenshot (region: you draw a rectangle)
#   wille-shot.sh --copy FILE       put it in the clipboard, then drop the temporary file
#   wille-shot.sh --save FILE       move it to the Screenshots folder; prints the new path
#   wille-shot.sh --open FILE       save it and open it in the default image viewer
#   wille-shot.sh --discard FILE    throw it away
#
# The picture is first written to a temporary file in $XDG_RUNTIME_DIR, and the shell shows
# a small panel with those choices (qs ipc call shot show FILE). Nothing is lost when the
# panel is ignored: after a few seconds it saves the picture. Without the shell running,
# the picture is saved at once and a notification says where.
#
# Environment (tests): WILLE_SHOT_DIR=dir  where pictures are saved (default ~/Screenshots)
#                      WILLE_SHOT_TMP=dir  where they wait (default $XDG_RUNTIME_DIR/wille-shot)
set -u

save_dir="${WILLE_SHOT_DIR:-$HOME/Screenshots}"
tmp_dir="${WILLE_SHOT_TMP:-${XDG_RUNTIME_DIR:-/tmp}/wille-shot}"

# Only the files this script made are touched: a name under the temporary folder, ending in .png.
own() {
    case "$1" in
        "$tmp_dir"/wille-*.png) [[ -f "$1" && "$1" != *..* ]] ;;
        *) return 1 ;;
    esac
}

say() { command -v notify-send >/dev/null 2>&1 && notify-send -a Wille "$@" >/dev/null 2>&1; return 0; }

stamp() { date '+%Y%m%d_%H%M%S'; }

# Move FILE into the Screenshots folder under a free name; the new path on stdout.
save() {
    own "$1" || { printf 'not a screenshot of mine: %s\n' "$1" >&2; return 1; }
    mkdir -p -- "$save_dir" || return 1
    local base dest n=1
    base="$save_dir/$(stamp)"
    dest="$base.png"
    while [[ -e "$dest" ]]; do
        n=$((n + 1))
        dest="$base-$n.png"
    done
    mv -- "$1" "$dest" || return 1
    printf '%s\n' "$dest"
}

shoot() {
    local mode="${1:-region}" geometry="" file
    command -v grim >/dev/null 2>&1 || { say "Screenshot" "grim is not installed"; return 1; }
    if [[ "$mode" == region ]]; then
        command -v slurp >/dev/null 2>&1 || { say "Screenshot" "slurp is not installed"; return 1; }
        geometry=$(slurp) || return 0       # Escape while drawing: nothing to do
        [[ -n "$geometry" ]] || return 0
    fi
    mkdir -p -- "$tmp_dir" && chmod 700 "$tmp_dir" 2>/dev/null
    file="$tmp_dir/wille-$(stamp)-$$.png"
    if [[ -n "$geometry" ]]; then
        grim -g "$geometry" "$file" || { say "Screenshot" "grim could not capture the screen"; return 1; }
    else
        grim "$file" || { say "Screenshot" "grim could not capture the screen"; return 1; }
    fi
    # The panel of the shell offers the choice; without it, keep the picture.
    if command -v qs >/dev/null 2>&1 && timeout 3 qs ipc call shot show "$file" >/dev/null 2>&1; then
        return 0
    fi
    local dest
    dest=$(save "$file") && say "Screenshot saved" "$dest"
}

case "${1:-region}" in
    region|screen) shoot "$1" ;;
    --copy)
        own "${2:-}" || exit 1
        command -v wl-copy >/dev/null 2>&1 || { say "Screenshot" "wl-copy is not installed"; exit 1; }
        wl-copy --type image/png <"$2" || exit 1
        rm -f -- "$2"
        ;;
    --save)
        dest=$(save "${2:-}") || exit 1
        printf '%s\n' "$dest"
        ;;
    --open)
        dest=$(save "${2:-}") || exit 1
        printf '%s\n' "$dest"
        command -v xdg-open >/dev/null 2>&1 && setsid -f xdg-open "$dest" >/dev/null 2>&1
        exit 0
        ;;
    --discard)
        own "${2:-}" || exit 1
        rm -f -- "$2"
        ;;
    *)
        printf 'usage: wille-shot.sh [region | screen | --copy FILE | --save FILE | --open FILE | --discard FILE]\n' >&2
        exit 2
        ;;
esac
