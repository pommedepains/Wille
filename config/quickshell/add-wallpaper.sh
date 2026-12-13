#!/usr/bin/env bash
# Add wallpapers to the picker (SUPER+P) from files, without the terminal.
#
#   add-wallpaper.sh FILE_OR_URL...   copy the images into the wallpaper folder
#   add-wallpaper.sh --choose         pick files in a window, then copy them
#   add-wallpaper.sh --choose-and-reopen
#                                     what the picker's ADD button runs: wait for the
#                                     picker to close, choose, copy, open it again on
#                                     the first new picture
#
# The names of the pictures that are now in the folder are printed, one per line.
# Anything refused is reported on stderr with its reason and skipped. Only JPEG,
# PNG and WebP are accepted, judged by the file's content as well as its name,
# and nothing is ever overwritten: a different picture with the same name gets
# -1, -2... after it.
#
# WILLE_WALLPAPER_DIR=path   the folder (default ~/Pictures/wallpapers)
set -u

script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P) || exit 1
pictures="${XDG_PICTURES_DIR:-$HOME/Pictures}"
dest_dir="${WILLE_WALLPAPER_DIR:-$pictures/wallpapers}"
max_bytes=$((200 * 1024 * 1024))

skip() { printf 'add-wallpaper: skipped %s: %s\n' "$1" "$2" >&2; }

# file:///a%20b.png  ->  /a b.png
local_path() {
    local p="$1"
    case "$p" in
        file://*) p=${p#file://}; p=${p#localhost}; printf '%b' "${p//%/\\x}"; return ;;
    esac
    printf '%s' "$p"
}

clean_name() {
    local name="$1" base ext
    base=${name%.*}
    ext=${name##*.}
    base=${base//[^A-Za-z0-9._ -]/_}
    base=${base#"${base%%[!.]*}"}          # no leading dots
    base=${base%"${base##*[![:space:]]}"}  # no trailing spaces
    [[ -n "$base" ]] || base=wallpaper
    printf '%s.%s' "$base" "${ext,,}"
}

image_kind_ok() {
    local file="$1" mime
    command -v file >/dev/null 2>&1 || return 0
    mime=$(file -b --mime-type -- "$file" 2>/dev/null) || return 0
    case "$mime" in image/jpeg|image/png|image/webp) return 0 ;; *) return 1 ;; esac
}

# Prints the final file name, or nothing when the file was refused.
import_one() {
    local src name ext target stem n=0 size
    src=$(local_path "$1")
    [[ -f "$src" ]] || { skip "$1" "not a file"; return 1; }
    name=$(basename -- "$src")
    ext=${name##*.}
    case "${ext,,}" in jpg|jpeg|png|webp) ;; *) skip "$name" "not a JPEG, PNG or WebP picture"; return 1 ;; esac
    image_kind_ok "$src" || { skip "$name" "the content is not a JPEG, PNG or WebP picture"; return 1; }
    size=$(stat -L -c %s -- "$src" 2>/dev/null || echo 0)
    (( size > 0 && size <= max_bytes )) || { skip "$name" "empty or larger than 200 MB"; return 1; }

    mkdir -p -- "$dest_dir" || { skip "$name" "cannot create $dest_dir"; return 1; }
    name=$(clean_name "$name")
    stem=${name%.*}; ext=${name##*.}
    target="$dest_dir/$name"
    while [[ -e "$target" ]]; do
        # The same picture again is already there; a different one gets a new name.
        if cmp -s -- "$src" "$target"; then printf '%s\n' "$(basename -- "$target")"; return 0; fi
        n=$((n + 1)); target="$dest_dir/$stem-$n.$ext"
    done
    local tmp
    tmp=$(mktemp -- "$dest_dir/.add-wallpaper.XXXXXX") || { skip "$name" "cannot write to $dest_dir"; return 1; }
    if cp -L --no-preserve=mode,ownership -- "$src" "$tmp" && chmod 644 -- "$tmp" && mv -n -- "$tmp" "$target" && [[ ! -e "$tmp" ]]; then
        "$script_dir/wille-log.sh" ROUTINE WALLPAPER "added $(basename -- "$target")" 2>/dev/null || true
        printf '%s\n' "$(basename -- "$target")"
        return 0
    fi
    rm -f -- "$tmp"
    skip "$name" "could not copy it"
    return 1
}

import_all() {
    local added=0 f
    for f in "$@"; do
        [[ -n "$f" ]] || continue
        import_one "$f" && added=$((added + 1))
    done
    (( added > 0 ))
}

# Ask for files in a window. Paths come back one per line on stdout.
choose_files() {
    local start="$pictures" list
    [[ -d "$start" ]] || start="$HOME"
    if command -v yazi >/dev/null 2>&1 && command -v kitty >/dev/null 2>&1; then
        list=$(mktemp) || return 1
        kitty --class wille-wallpaper-chooser --title "WILLE // ADD WALLPAPER" \
            yazi --chooser-file="$list" "$start" >/dev/null 2>&1
        cat -- "$list"; rm -f -- "$list"
    elif command -v kdialog >/dev/null 2>&1; then
        kdialog --multiple --separate-output --getopenfilename "$start" \
            "*.png *.jpg *.jpeg *.webp|Pictures" 2>/dev/null
    elif command -v zenity >/dev/null 2>&1; then
        zenity --file-selection --multiple --separator=$'\n' --filename="$start/" 2>/dev/null
    else
        printf 'add-wallpaper: no file chooser found (yazi with kitty, kdialog or zenity)\n' >&2
        return 1
    fi
}

wait_for_picker_to_close() {
    local tries
    for ((tries = 0; tries < 50; tries++)); do
        pgrep -f WallpaperPicker.qml >/dev/null 2>&1 || return 0
        sleep 0.1
    done
}

case "${1:-}" in
    --choose)
        mapfile -t chosen < <(choose_files)
        import_all "${chosen[@]}"
        ;;
    --choose-and-reopen)
        wait_for_picker_to_close
        mapfile -t chosen < <(choose_files)
        mapfile -t added < <(import_all "${chosen[@]}")
        export WILLE_PICKER_SELECT="${added[0]:-}"
        exec "$script_dir/wallpaper.sh"
        ;;
    "")
        printf 'usage: add-wallpaper.sh FILE_OR_URL... | --choose | --choose-and-reopen\n' >&2
        exit 2
        ;;
    *)
        import_all "$@"
        ;;
esac
