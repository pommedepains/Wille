#!/usr/bin/env bash
# The text in the middle of the Waybar, for its custom/wille module (JSON on one line).
#
#   wille-title.sh             print it
#   wille-title.sh --refresh   ask Waybar to redraw it (the settings script does this)
#
# The settings "bar-title" (WILLE, HOSTNAME, USERNAME, CUSTOM or NONE) and "bar-text"
# (the words shown for CUSTOM) are in ~/.config/wille/wille.conf, see wille-settings.sh.
# Waybar reads markup, so the text is escaped for it, and for JSON; 24 characters at most.
set -u
# bash 5.2 reads & in a replacement as "the matched text"; here it is a plain character.
shopt -u patsub_replacement 2>/dev/null

script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P) || exit 1
settings="$script_dir/../wille-settings.sh"
signal=9    # custom/wille has "signal": 9 in config.jsonc

if [[ "${1:-}" == --refresh ]]; then
    pkill -u "$(id -u)" "-RTMIN+$signal" -x waybar 2>/dev/null
    exit 0
fi

get() { "$settings" --get "$1" 2>/dev/null; }

case "$(get bar-title)" in
    none)   text="" ;;
    host)   text=$(</proc/sys/kernel/hostname) 2>/dev/null || text="${HOSTNAME:-}"; text=${text^^} ;;
    user)   text="${USER:-$(id -un)}"; text=${text^^} ;;
    custom) text=$(get bar-text) ;;
    *)      text="WILLE" ;;
esac

text=${text//[[:cntrl:]]/}          # one line, nothing odd
text=${text:0:24}
text=${text//&/&amp;}
text=${text//</&lt;}
text=${text//>/&gt;}
text=${text//\\/\\\\}
text=${text//\"/\\\"}
printf '{"text":"%s"}\n' "$text"
