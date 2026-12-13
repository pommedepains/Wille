#!/usr/bin/env bash
# Play a bundled interface tone without blocking the caller.
# Usage: wille-sound.sh <priority|flash>
# Silent when the name is unknown, no player is installed, or WILLE_UI_SOUNDS=0.
name=${1:-}
[[ $name =~ ^[a-z]+$ ]] || exit 0
[[ ${WILLE_UI_SOUNDS:-1} == 0 ]] && exit 0

dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P) || exit 0
# The settings menu can turn the tones off.
if [[ -x "$dir/../wille-settings.sh" ]]; then
    [[ $("$dir/../wille-settings.sh" --get sounds 2>/dev/null) == off ]] && exit 0
fi
file="$dir/../sounds/$name.wav"
[[ -f $file ]] || exit 0

for player in pw-play paplay aplay; do
    command -v "$player" >/dev/null 2>&1 || continue
    if [[ $player == aplay ]]; then
        "$player" -q "$file" >/dev/null 2>&1 &
    else
        "$player" "$file" >/dev/null 2>&1 &
    fi
    disown 2>/dev/null
    exit 0
done
exit 0
