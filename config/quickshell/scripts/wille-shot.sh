#!/usr/bin/env bash
# Screenshots with a choice afterwards: copy, save or open.
#
#   wille-shot.sh [region|screen]   take a screenshot (region: you draw a rectangle)
#   wille-shot.sh text              draw a rectangle; the text in it is read and copied
#   wille-shot.sh --copy FILE       put it in the clipboard, then drop the temporary file
#   wille-shot.sh --save FILE       move it to the Screenshots folder; prints the new path
#   wille-shot.sh --open FILE       save it and open it in the default image viewer
#   wille-shot.sh --discard FILE    throw it away
#   wille-shot.sh --area FILE MODE X Y W H   the overlay's answer (MODE: region|text)
#   wille-shot.sh --cancel FILE     the overlay was closed without a choice
#
# region and text first freeze the screen (grim) and ask the shell to show that picture with
# a line on each axis following the cursor (qs ipc call shotselect show FILE MODE MONITOR);
# the rectangle comes back through --area. Without the shell, slurp draws it instead.
# Text is read by tesseract (languages: WILLE_OCR_LANGS, default eng+fra) and copied.
#
# The picture is first written to a temporary file in $XDG_RUNTIME_DIR, and the shell shows
# a small panel with those choices (qs ipc call shot show FILE). Nothing is lost when the
# panel is ignored: after a few seconds it saves the picture. Without the shell running,
# the picture is saved at once and a notification says where.
#
# Environment (tests): WILLE_SHOT_DIR=dir  where pictures are saved (default ~/Screenshots)
#                      WILLE_SHOT_TMP=dir  where they wait (default $XDG_RUNTIME_DIR/wille-shot)
set -u

here=$(dirname "$(readlink -f "$0")")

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

# The picture is ready: the panel of the shell offers the choice; without it, keep the picture.
deliver() {
    local file="$1" dest
    if command -v qs >/dev/null 2>&1 && timeout 3 qs ipc call shot show "$file" >/dev/null 2>&1; then
        return 0
    fi
    dest=$(save "$file") && say "Screenshot saved" "$dest"
}

# The name of the monitor that has the focus, empty when it cannot be told.
focused_monitor() {
    command -v hyprctl >/dev/null 2>&1 && command -v python3 >/dev/null 2>&1 || return 1
    hyprctl -j monitors 2>/dev/null | python3 -c '
import json, re, sys
try:
    monitors = json.load(sys.stdin)
except ValueError:
    sys.exit(1)
chosen = [m for m in monitors if m.get("focused")] or monitors
name = chosen[0].get("name", "") if chosen else ""
if not re.fullmatch(r"[A-Za-z0-9_.:-]+", name):
    sys.exit(1)
print(name)'
}

# Freeze the screen and let the shell draw the selection on it. Fails (nothing left behind)
# when something is missing, and the caller falls back to slurp.
overlay() {
    local mode="$1" monitor frozen
    command -v qs >/dev/null 2>&1 || return 1
    monitor=$(focused_monitor) || return 1
    frozen="$tmp_dir/wille-frozen-$(stamp)-$$.png"
    grim -o "$monitor" "$frozen" || { rm -f -- "$frozen"; return 1; }
    if timeout 3 qs ipc call shotselect show "$frozen" "$mode" "$monitor" >/dev/null 2>&1; then
        return 0
    fi
    rm -f -- "$frozen"
    return 1
}

# The text in FILE, copied; a notification says what happened. FILE is left to the caller.
read_text() {
    local file="$1" prepared langs lang wanted="" installed text
    command -v tesseract >/dev/null 2>&1 || { say "Text capture" "tesseract is not installed"; return 1; }
    command -v python3 >/dev/null 2>&1 || { say "Text capture" "python3 is not installed"; return 1; }
    prepared="$tmp_dir/wille-ocr-$$.png"
    python3 "$here/shot_crop.py" "$file" "$prepared" 0 0 100000 100000 --ocr || { rm -f -- "$prepared"; return 1; }
    langs="${WILLE_OCR_LANGS:-eng+fra}"
    installed=$(tesseract --list-langs 2>/dev/null)
    for lang in ${langs//+/ }; do
        grep -qx -- "$lang" <<<"$installed" && wanted="${wanted:+$wanted+}$lang"
    done
    text=$(tesseract "$prepared" stdout -l "${wanted:-eng}" --psm 6 2>/dev/null)
    rm -f -- "$prepared"
    # Lines of spaces and the form feed tesseract adds are not text.
    text=$(printf '%s\n' "$text" | tr -d '\f' | sed -e 's/[[:space:]]*$//' -e '/./,$!d')
    if [[ -z "${text//[[:space:]]/}" ]]; then
        say "Text capture" "No text found"
        return 0
    fi
    command -v wl-copy >/dev/null 2>&1 || { say "Text capture" "wl-copy is not installed"; return 1; }
    printf '%s' "$text" | wl-copy || return 1
    say "Text copied" "$(printf '%s' "$text" | head -c 160)"
}

shoot() {
    local mode="${1:-region}" geometry="" file
    command -v grim >/dev/null 2>&1 || { say "Screenshot" "grim is not installed"; return 1; }
    if [[ "$mode" == text ]] && ! command -v tesseract >/dev/null 2>&1; then
        say "Text capture" "tesseract is not installed"
        return 1
    fi
    mkdir -p -- "$tmp_dir" && chmod 700 "$tmp_dir" 2>/dev/null
    if [[ "$mode" != screen ]]; then
        overlay "$mode" && return 0
        command -v slurp >/dev/null 2>&1 || { say "Screenshot" "slurp is not installed"; return 1; }
        geometry=$(slurp) || return 0       # Escape while drawing: nothing to do
        [[ -n "$geometry" ]] || return 0
    fi
    file="$tmp_dir/wille-$(stamp)-$$.png"
    if [[ -n "$geometry" ]]; then
        grim -g "$geometry" "$file" || { say "Screenshot" "grim could not capture the screen"; return 1; }
    else
        grim "$file" || { say "Screenshot" "grim could not capture the screen"; return 1; }
    fi
    if [[ "$mode" == text ]]; then
        read_text "$file"
        local status=$?
        rm -f -- "$file"
        return "$status"
    fi
    deliver "$file"
}

# The overlay's choice: cut the rectangle out of the frozen screen and carry on as usual.
area() {
    local frozen="$1" mode="$2" x="$3" y="$4" w="$5" h="$6" piece status
    own "$frozen" || { printf 'not a screenshot of mine: %s\n' "$frozen" >&2; return 1; }
    [[ "$mode" == region || "$mode" == text ]] || { rm -f -- "$frozen"; return 2; }
    local n
    for n in "$x" "$y" "$w" "$h"; do
        [[ "$n" =~ ^[0-9]{1,6}$ ]] || { rm -f -- "$frozen"; return 2; }
    done
    piece="$tmp_dir/wille-$(stamp)-$$.png"
    if ! python3 "$here/shot_crop.py" "$frozen" "$piece" "$x" "$y" "$w" "$h"; then
        rm -f -- "$frozen" "$piece"
        say "Screenshot" "Nothing to capture in that rectangle"
        return 1
    fi
    rm -f -- "$frozen"
    if [[ "$mode" == text ]]; then
        read_text "$piece"
        status=$?
        rm -f -- "$piece"
        return "$status"
    fi
    deliver "$piece"
}

case "${1:-region}" in
    region|screen|text) shoot "$1" ;;
    --area)
        area "${2:-}" "${3:-}" "${4:-}" "${5:-}" "${6:-}" "${7:-}"
        ;;
    --cancel)
        own "${2:-}" || exit 1
        rm -f -- "$2"
        ;;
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
        printf 'usage: wille-shot.sh [region | screen | text | --area FILE MODE X Y W H | --cancel FILE | --copy FILE | --save FILE | --open FILE | --discard FILE]\n' >&2
        exit 2
        ;;
esac
