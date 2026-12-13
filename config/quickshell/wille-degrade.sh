#!/usr/bin/env bash
# Degraded mode: remember that a graphics feature failed, and stop trying it.
#
#   wille-degrade.sh --set NAME [reason]   record that NAME failed
#   wille-degrade.sh --active NAME         exit 0 if NAME is degraded (and not expired)
#   wille-degrade.sh --list                print the active entries, one per line
#   wille-degrade.sh --clear [NAME]        forget one entry, or all of them
#
# The only name in use today is "shaders": when the picker's line-art shaders fail
# to compile or link (a driver or a virtual GPU), the picker draws its static
# artwork instead (a black screen never happens) and this file keeps the next
# runs from paying for the same failure. wallpaper.sh reads it before it starts
# the picker. Entries expire after 14 days, so a fixed driver gets another try;
# --clear tries again at once.
#
# Entry: NAME<TAB>epoch<TAB>reason, in $XDG_STATE_HOME/wille/degraded.
#
# WILLE_DEGRADE_FILE=path   another file     WILLE_DEGRADE_NOW=epoch   fixed time (tests)
set -u

state_home="${XDG_STATE_HOME:-$HOME/.local/state}"
file="${WILLE_DEGRADE_FILE:-$state_home/wille/degraded}"
script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P) || exit 0
max_age=$((14 * 24 * 3600))

now() { printf '%s' "${WILLE_DEGRADE_NOW:-$(date +%s)}"; }
valid_name() { [[ "${1:-}" =~ ^[a-z][a-z0-9_-]{0,31}$ ]]; }

# Entries that have not expired.
fresh_entries() {
    local name stamp reason current
    current=$(now)
    [[ -r "$file" ]] || return 0
    while IFS=$'\t' read -r name stamp reason; do
        valid_name "$name" && [[ "$stamp" =~ ^[0-9]+$ ]] || continue
        (( current - stamp <= max_age )) || continue
        printf '%s\t%s\t%s\n' "$name" "$stamp" "$reason"
    done <"$file"
}

write_entries() {
    local tmp
    mkdir -p -- "$(dirname -- "$file")" 2>/dev/null || return 0
    tmp=$(mktemp "$file.XXXXXX" 2>/dev/null) || return 0
    cat >"$tmp" && mv -f -- "$tmp" "$file" || rm -f -- "$tmp"
}

case "${1:-}" in
    --set)
        valid_name "${2:-}" || { printf 'wille-degrade: bad name\n' >&2; exit 2; }
        name="$2"; shift 2
        reason="$*"
        reason=${reason//[^[:print:]]/ }
        reason=${reason:0:160}
        existing=$(fresh_entries | awk -F'\t' -v n="$name" '$1 != n')
        {
            [[ -n "$existing" ]] && printf '%s\n' "$existing"
            printf '%s\t%s\t%s\n' "$name" "$(now)" "$reason"
        } | write_entries
        "$script_dir/wille-log.sh" PRIORITY DEGRADE "$name failed, using the fallback: ${reason:-no detail}" 2>/dev/null || true
        ;;
    --active)
        valid_name "${2:-}" || exit 1
        fresh_entries | awk -F'\t' -v n="$2" '$1 == n { found = 1 } END { exit !found }'
        ;;
    --list)
        fresh_entries | cut -f1
        ;;
    --clear)
        if [[ -n "${2:-}" ]]; then
            valid_name "$2" || exit 2
            fresh_entries | awk -F'\t' -v n="$2" '$1 != n' | write_entries
        else
            rm -f -- "$file"
        fi
        ;;
    *)
        printf 'usage: wille-degrade.sh --set NAME [reason] | --active NAME | --list | --clear [NAME]\n' >&2
        exit 2
        ;;
esac
