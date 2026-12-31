#!/usr/bin/env bash
# Wille settings: your choices, kept in one small file that updates never touch.
#
#   wille-settings.sh --list              one line per setting (tab separated, for the menu)
#   wille-settings.sh --get KEY           the value now, or its default
#   wille-settings.sh --set KEY VALUE     store a value (refused unless it is on the list)
#   wille-settings.sh --reset [KEY]       back to the default, for one key or all of them
#   wille-settings.sh --env               NAME=value for the settings that become environment
#   wille-settings.sh --exec COMMAND...   run COMMAND with that environment (shell, lock)
#   wille-settings.sh --path              where the file is
#   wille-settings.sh --init              create the file if it is missing (the installer does)
#   wille-settings.sh --backup [FILE]     copy the file (to backups/, or to FILE)
#   wille-settings.sh --backups           the backups, newest first
#   wille-settings.sh --restore [FILE]    put the newest backup (or FILE) back; undoable
#   wille-settings.sh --restore-ui        the same, choosing from a list in a terminal
#   wille-settings.sh --export [FILE]     everything that is yours in one archive: the settings,
#                                         the keyboard layout and the screen layout (default:
#                                         ~/wille-settings-<date>.tar.gz)
#   wille-settings.sh --auto-export       the same archive into backups/ (upgrade-<date>.tar.gz); the
#                                         last 5 are kept. wille upgrade does it before updating
#   wille-settings.sh --import FILE       put such an archive back (the present settings are kept
#                                         as pre-restore-*.conf first)
#
# The file is $XDG_CONFIG_HOME/wille/wille.conf (normally ~/.config/wille/wille.conf):
# "key = value" lines, "#" for comments. The installer never replaces it, so it stays
# the same from one update to the next. You can edit it by hand; comments, blank lines
# and keys this version does not know are kept when the menu changes a value. A value
# that is not allowed counts as unset, so a mistake can not break the shell.
# Earlier versions kept the choices in $XDG_STATE_HOME/wille/settings; the first run
# copies them over and keeps the old file as settings.migrated.
#
# The choices live in schema() and free_keys() below and nowhere else: the menu asks
# this script. Programs (free keys) are not in the menu; edit the file or use --set.
#
# Environment:
#   WILLE_SETTINGS_FILE=path   use another file (tests)
#   WILLE_LOG_FILE, WILLE_KEYBOARD_*   see wille-log.sh and wille-keyboard.sh
#   (dock-* settings also make the taskbar read them again: qs ipc call dock reload;
#   idle-lock restarts hypridle with the new delay: wille-idle.sh --apply)
set -u

state_home="${XDG_STATE_HOME:-$HOME/.local/state}"
config_home="${XDG_CONFIG_HOME:-$HOME/.config}"
settings_file="${WILLE_SETTINGS_FILE:-$config_home/wille/wille.conf}"
legacy_file="$state_home/wille/settings"
[[ -n "${WILLE_SETTINGS_FILE:-}" ]] && legacy_file="${WILLE_SETTINGS_FILE}.legacy"
script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P) || exit 1

# The group is the family on the left of the settings menu.
# key|group|label|note|default|values (value or value:LABEL, comma separated)|applies
#   applies: now = at once, restart = after the shell restarts, lock = at the next lock
read -r -d '' SCHEMA_TEXT <<'EOF' || true
color-scheme|APPEARANCE|Color scheme|DARK tells applications that can ask (GTK, Firefox, Chromium, libadwaita, recent Qt) to use their dark theme; LIGHT the opposite and makes Wille's own panels and bar white; SYSTEM leaves it alone|system|system:SYSTEM,dark:DARK,light:LIGHT|now
color-depth|APPEARANCE|Color depth|10-BIT shows 1024 levels per colour instead of 256, so gradients have no visible bands. It needs a screen and a cable that carry it; if one does not, Hyprland falls back to 8-BIT by itself. A few programs cannot capture the screen in 10-BIT|10|8:8-BIT,10:10-BIT|now
screens|APPEARANCE|Screen layout|BEST puts every screen, now or plugged in later, in its best mode. MANUAL uses the resolution, scale and place chosen screen by screen in the Control Center (Screens), which switches this row to MANUAL when you change one|best|best:BEST,manual:MANUAL|now
screens-main|APPEARANCE|Main screen|The main screen is the left end of the layout, holds workspace 1 and starts with the focus. DISPLAYPORT is the main one when a DisplayPort screen is plugged in (DP-1); HDMI makes HDMI-A-1 the main one. The other screen goes to its right|dp|dp:DISPLAYPORT,hdmi:HDMI|now
screens-hdr|APPEARANCE|Fullscreen HDR|Hyprland can switch a screen to HDR by itself when a fullscreen video offers it. On a screen that is not a real HDR one, or with 10-BIT, the picture can then turn grey and washed out. OFF keeps every screen in SDR; AUTOMATIC leaves Hyprland to decide|off|off:OFF,auto:AUTOMATIC|now
screens-vrr|APPEARANCE|Adaptive sync|The screen follows the frame rate of what is shown (FreeSync, G-Sync compatible), which removes tearing and stutter in games. FULLSCREEN uses it only for a fullscreen program, ALWAYS for the whole desktop (can make some screens flicker). It needs a screen and a cable that support it|off|off:OFF,fullscreen:FULLSCREEN,always:ALWAYS|now
screens-best|APPEARANCE|Best means|RESOLUTION takes the highest resolution a screen supports, then its highest refresh rate. REFRESH takes the highest refresh rate first (for a game screen whose top resolution is slow). Used when the layout is BEST|resolution|resolution:RESOLUTION,refresh:REFRESH RATE|now
screens-scale|APPEARANCE|Screen scale|AUTO lets Hyprland pick the size of the interface from the density of each screen (sharp screens get a larger interface); the others set it by hand, for every screen without its own choice|1|auto:AUTO,1:100%,1.25:125%,1.5:150%,2:200%|now
night-mode|APPEARANCE|Automatic night|DARK from the evening hour to the morning hour and LIGHT the rest of the day; your choice above is replaced at each of those two hours, not in between|off|off:OFF,auto:AUTOMATIC|now
dnd-night|APPEARANCE|Quiet at night|During the night hours notifications are kept in the history without popping up; urgent ones (FLASH) still show|off|off:OFF,on:ON|now
night-from|APPEARANCE|Night starts|The hour when the interface turns DARK|20|18:18:00,19:19:00,20:20:00,21:21:00,22:22:00,23:23:00|now
night-until|APPEARANCE|Night ends|The hour when the interface turns LIGHT|7|5:05:00,6:06:00,7:07:00,8:08:00,9:09:00|now
motion|APPEARANCE|Motion|Reduced shows each panel at once, without the curtain|full|full:FULL,reduced:REDUCED|restart
cursor|APPEARANCE|Cursor|Angular is the Wille theme; CUSTOM uses the theme named below; system keeps your own (next login)|angular|angular:ANGULAR,custom:CUSTOM,system:SYSTEM|now
cursor-name|APPEARANCE|Custom cursor theme|Name of an installed cursor theme (a folder in ~/.icons or /usr/share/icons); press Enter to type|Adwaita|@text:48|now
cursor-size|APPEARANCE|Cursor size|Pixels; programs already open keep the old size until restarted|24|24,32,48|now
bar-title|DESKTOP|Bar title|Text in the middle of the top bar; CUSTOM shows the words of bar-text in wille.conf|wille|wille:WILLE,host:HOSTNAME,user:USERNAME,custom:CUSTOM,none:NONE|now
bar-text|DESKTOP|Bar text|Your words in the middle of the bar, up to 24 characters; type with Enter|WILLE|@text:24|now
dock-edge|DESKTOP|Taskbar edge|The screen edge where minimized windows are kept|bottom|bottom:BOTTOM,top:TOP,left:LEFT,right:RIGHT|now
dock-mode|DESKTOP|Taskbar|Retracts out of the way, or stays open while a window is minimized|auto|auto:RETRACTS,always:ALWAYS OPEN|now
terminal-suggest|DESKTOP|Command suggestions|The rest of a command shown in grey as you type in the terminal, from your history; Right arrow takes it|on|on:ON,off:OFF|restart
shot-dir|DESKTOP|Screenshot folder|Where screenshots are saved: a folder inside your home, as ~/Pictures/Shots or a full path. Anything else keeps ~/Screenshots. Press Enter to type|~/Screenshots|@text:120|now
safe-mode|DESKTOP|Safe mode|Three logins within fifteen minutes start the desktop without its panels (bar and shortcuts only) until you restart the shell with SUPER + R; OFF never does this|auto|auto:AUTOMATIC,off:OFF|restart
upgrade-backup|DESKTOP|Settings backup before updates|wille upgrade first saves your settings, keyboard layout and screen choices in an archive in ~/.config/wille/backups (the last 5 are kept). Put one back with wille settings --import FILE|on|on:ON,off:OFF|now
upgrade-snapshot|DESKTOP|Snapshot before updates|On a btrfs system, wille upgrade takes a read-only snapshot of the system before it updates|on|on:ON,off:OFF|now
panels|DESKTOP|Panel loading|When the control center, power menu and notes are built; on demand is lighter, first open slower|background|background:BACKGROUND,demand:ON DEMAND,eager:AT START|restart
app-browser|APPS|Web browser|Opens links and runs SUPER + B; the choice is made among the installed programs|-|@apps:browser|now
app-files|APPS|File manager|Opens folders and runs SUPER + E|-|@apps:files|now
app-terminal|APPS|Terminal|Runs SUPER + T and the updates from the Control Center|-|@apps:terminal|now
app-editor|APPS|Text editor|Opens text files|-|@apps:editor|now
app-image|APPS|Image viewer|Opens pictures|-|@apps:image|now
app-video|APPS|Video player|Opens videos|-|@apps:video|now
app-music|APPS|Music player|Opens music files|-|@apps:music|now
app-pdf|APPS|PDF viewer|Opens PDF documents|-|@apps:pdf|now
keyboard|KEYBOARD|Keyboard layout|AZERTY or QWERTY, for the session, the lock and the login screen|us|fr:AZERTY,us:QWERTY|now
bind-browser|KEYBOARD|Browser|Opens the web browser; keys joined by +, as in SUPER + SHIFT + B|SUPER + B|@bind|now
bind-files|KEYBOARD|File manager|Opens the file manager|SUPER + E|@bind|now
bind-terminal|KEYBOARD|Terminal|Opens a terminal|SUPER + T|@bind|now
bind-dropdown|KEYBOARD|Drop-down terminal|Slides a terminal in from the top (the key under Esc by default)|SUPER + code:49|@bind|now
bind-settings|KEYBOARD|Settings menu|Opens this menu|SUPER + I|@bind|now
bind-shortcuts|KEYBOARD|Shortcut sheet|Shows every keyboard shortcut, with the ones you changed|SUPER + F1|@bind|now
bind-record|KEYBOARD|Record a region|Starts and stops a video of a rectangle you draw|ALT + Print|@bind|now
bind-record-screen|KEYBOARD|Record the screen|Starts and stops a video of the whole screen|ALT + SHIFT + Print|@bind|now
bind-lock|KEYBOARD|Lock the session|Locks the screen|SUPER + L|@bind|now
bind-notes|KEYBOARD|Quick notes|Opens the notes panel|SUPER + N|@bind|now
bind-clipboard|KEYBOARD|Clipboard history|Opens the clipboard panel|SUPER + C|@bind|now
bind-minimize|KEYBOARD|Minimize window|Puts the active window in the taskbar|SUPER + H|@bind|now
bind-restore|KEYBOARD|Restore window|Brings back the last minimized window|SUPER + SHIFT + H|@bind|now
bind-taskbar|KEYBOARD|Show taskbar|Opens or closes the taskbar by hand|SUPER + CTRL + H|@bind|now
bind-assistant|KEYBOARD|Assistant|Opens or closes the assistant window|SUPER + A|@bind|now
bind-assistant-listen|KEYBOARD|Assistant: talk|Opens the assistant and listens|SUPER + SHIFT + A|@bind|now
sounds|DEVICES|Interface sounds|Short tones for PRIORITY and FLASH alerts|on|on:ON,off:OFF|now
bt-reconnect|DEVICES|Reconnect devices|Connects the paired devices you used last when the session starts and when Bluetooth is switched on|on|on:ON,off:OFF|now
idle-lock|LOCK|Lock after idle|Time without keyboard or mouse before the session locks; the screen turns off 30 seconds later|5|1:1 MINUTE,2:2 MINUTES,5:5 MINUTES,10:10 MINUTES,15:15 MINUTES,30:30 MINUTES,60:1 HOUR,0:NEVER|now
lock-attempts|LOCK|Wrong passwords before lockout|Counted on the lock screen|5|3,5,10,0:NEVER|lock
lock-seconds|LOCK|First lockout|Doubles after each further failure, up to five minutes|30|15,30,60,120|lock
ai-enabled|ASSISTANT|Assistant|The assistant is set aside while this is OFF: no window, no keys (SUPER + A), no microphone listening, and the other rows of this family are hidden. Turn it ON to use it|off|off:OFF,on:ON|now
ai-backend|ASSISTANT|AI|Which AI answers. LOCAL (Ollama), LM STUDIO and LLAMA.CPP run on this computer and send nothing out. ANTHROPIC and OPENAI go over the internet with a key (wille ai key). Open the assistant with SUPER + A|off|off:OFF,local:LOCAL OLLAMA,lmstudio:LM STUDIO,llamacpp:LLAMA.CPP,api:ANTHROPIC,openai:OPENAI|now
ai-model|ASSISTANT|AI model|The model to ask. AUTO picks one for the AI above. To see the names it offers, run: wille ai models. Press Enter to type|auto|@text:48|now
ai-endpoint|ASSISTANT|AI server address|Only to use another server than the usual one: a full https:// URL, or http:// to this computer. AUTO keeps the usual one. Press Enter to type|auto|@text:120|now
ai-actions|ASSISTANT|Actions|ASK FIRST: it may propose changes (volume, brightness, a setting, an application, a screenshot, lock) and nothing runs until you confirm. NONE: a chat only|ask|ask:ASK FIRST,off:NONE|now
ai-persona|ASSISTANT|Personality|The character of the assistant. WILLE: calm and exact, the result first, like a log entry. CALM: warm and patient. TERSE: one short sentence. PLAIN: no character. CUSTOM: your own words, in the next row|wille|wille:WILLE,calm:CALM,terse:TERSE,plain:PLAIN,custom:CUSTOM|now
ai-persona-text|ASSISTANT|Your personality|Describe how the assistant should talk and behave, in your own words (up to 500 characters). It never changes what the assistant is allowed to do. Press Enter to type|You are a friendly assistant who answers in a few words.|@text:500|now
ai-voice|ASSISTANT|Spoken answers|Reads the answers aloud with the voice that is installed (espeak-ng, or piper with a voice in ~/.local/share/wille/voices)|off|off:OFF,on:ON|now
ai-mic|ASSISTANT|Voice input|KEY: the MIC button and SUPER + SHIFT + A. WAKE WORD: it also listens for "Wille ..." all the time, on this computer only, and keeps or sends nothing before it hears the word. Needs whisper.cpp and a model, see docs/controls.md|off|off:OFF,key:KEY,wake:WAKE WORD|now
EOF

# Programs and free values (a model name, a URL): plain words only. key|default|note
read -r -d '' FREE_TEXT <<'EOF' || true
browser|vivaldi|Started by SUPER + B
file-manager|dolphin|Started by SUPER + E
terminal|kitty|Started by SUPER + T
EOF

schema() { printf '%s\n' "$SCHEMA_TEXT"; }
free_keys() { printf '%s\n' "$FREE_TEXT"; }

# Everything below is looked up in memory, without starting a program: this script runs
# at every lock and every start of the shell, and the menu calls it once per row.
declare -A SCHEMA_REST=() FREE_DEFAULT=() CONF=()

load_schema() {
    local key rest default
    while IFS='|' read -r key rest; do
        [[ -n "$key" ]] && SCHEMA_REST[$key]="$rest"
    done <<<"$SCHEMA_TEXT"
    while IFS='|' read -r key default _; do
        [[ -n "$key" ]] && FREE_DEFAULT[$key]="$default"
    done <<<"$FREE_TEXT"
}

# The settings file into CONF: the last "key = value" line for each key wins; spaces
# around the key and the value are ignored, lines starting with # are comments.
load_conf() {
    CONF=()
    [[ -r "$settings_file" ]] || return 0
    local line name value
    while IFS= read -r line || [[ -n "$line" ]]; do
        [[ "$line" =~ ^[[:space:]]*# || "$line" != *=* ]] && continue
        name=${line%%=*}
        value=${line#*=}
        name=${name#"${name%%[![:space:]]*}"}
        name=${name%"${name##*[![:space:]]}"}
        value=${value#"${value%%[![:space:]]*}"}
        value=${value%"${value##*[![:space:]]}"}
        [[ -n "$name" ]] && CONF[$name]="$value"
    done <"$settings_file"
    return 0
}

# The APPS rows are not stored in wille.conf: the system keeps the choice (xdg-mime), and the
# list of choices is whatever is installed. scripts/defaults_ctl.py reads and changes both.
defaults_ctl() { python3 -S "$script_dir/scripts/defaults_ctl.py" "$@"; }
is_app() { [[ "$1" == app-* ]]; }

is_free() { [[ -n "${FREE_DEFAULT[$1]+x}" ]]; }
known_key() { [[ -n "${SCHEMA_REST[$1]+x}" ]] || is_free "$1"; }
free_default() { printf '%s\n' "${FREE_DEFAULT[$1]-}"; }

# Field n of the schema line for KEY (empty when KEY is unknown); n=1 is the key itself.
field() {
    local key="$1" n="$2"
    local -a parts
    [[ -n "${SCHEMA_REST[$key]+x}" ]] || return 0
    if (( n == 1 )); then
        printf '%s\n' "$key"
        return 0
    fi
    IFS='|' read -r -a parts <<<"${SCHEMA_REST[$key]}"
    printf '%s\n' "${parts[n - 2]-}"
}

allowed_value() {
    local key="$1" value="$2" item
    local -a parts items
    if is_free "$key"; then
        # A program with its options: plain words only (letters, digits and . _ / + = : @ - and spaces).
        # Hyprland runs it through a shell, so no ; | & $ ` quote or redirection is accepted.
        [[ "$value" =~ ^[A-Za-z0-9._/+=:@\ -]+$ ]]
        return
    fi
    [[ -n "${SCHEMA_REST[$key]+x}" ]] || return 1
    IFS='|' read -r -a parts <<<"${SCHEMA_REST[$key]}"
    case "${parts[4]-}" in
        @apps:*)
            defaults_ctl valid "${parts[4]#@apps:}" "$value" >/dev/null 2>&1
            return
            ;;
        @text:*)
            # Free words: one line, something in it, at most N characters.
            [[ -n "$value" && "$value" != *[[:cntrl:]]* && ${#value} -le ${parts[4]#@text:} ]]
            return
            ;;
        @bind)
            # Hyprland keys joined by " + ": SUPER + SHIFT + H, ALT + Tab, XF86AudioMute.
            [[ "$value" =~ ^[A-Za-z0-9_:]+(\ \+\ [A-Za-z0-9_:]+)*$ ]]
            return
            ;;
    esac
    IFS=',' read -r -a items <<<"${parts[4]-}"
    for item in "${items[@]}"; do
        [[ "${item%%:*}" == "$value" ]] && return 0
    done
    return 1
}

log_event() {
    [[ -x "$script_dir/wille-log.sh" ]] && "$script_dir/wille-log.sh" ROUTINE SETTINGS "$1" >/dev/null 2>&1
    return 0
}

# Some settings are picked up by a running program only when it is told to: the taskbar
# reads its two again, hypridle restarts with the new delay. Nothing happens when that
# program is not running.
tell_dock() {
    case "$1" in
        dock-*)
            command -v qs >/dev/null 2>&1 || return 0
            timeout 3 qs ipc call dock reload >/dev/null 2>&1 || true
            ;;
        bar-*)
            [[ -x "$script_dir/scripts/wille-title.sh" ]] && "$script_dir/scripts/wille-title.sh" --refresh >/dev/null 2>&1
            ;;
        ai-enabled|ai-backend|ai-mic)
            # The keys of the assistant are only bound while it is on, so Hyprland reads its file again.
            if [[ "$1" == ai-enabled ]] && command -v hyprctl >/dev/null 2>&1; then
                timeout 5 hyprctl reload >/dev/null 2>&1 || true
            fi
            [[ -f "$script_dir/scripts/assistant_ctl.py" ]] && python3 -S "$script_dir/scripts/assistant_ctl.py" wake-apply >/dev/null 2>&1
            ;;
        night-*)
            [[ -x "$script_dir/scripts/wille-night.sh" ]] && "$script_dir/scripts/wille-night.sh" --tick >/dev/null 2>&1
            ;;
        color-depth|screens|screens-*)
            command -v hyprctl >/dev/null 2>&1 || return 0
            timeout 5 hyprctl reload >/dev/null 2>&1 || true
            ;;
        color-scheme)
            [[ -x "$script_dir/scripts/wille-appearance.sh" ]] && "$script_dir/scripts/wille-appearance.sh" --apply >/dev/null 2>&1
            ;;
        cursor*)
            [[ -x "$script_dir/scripts/wille-cursor.sh" ]] && "$script_dir/scripts/wille-cursor.sh" --apply >/dev/null 2>&1
            ;;
        bind-*)
            command -v hyprctl >/dev/null 2>&1 || return 0
            timeout 3 hyprctl reload >/dev/null 2>&1 || true
            ;;
        idle-*)
            [[ -x "$script_dir/wille-idle.sh" ]] && "$script_dir/wille-idle.sh" --apply >/dev/null 2>&1
            ;;
    esac
    return 0
}

# The stored value for KEY, only when it is allowed.
stored() {
    local value="${CONF[$1]-}"
    [[ -n "$value" ]] && allowed_value "$1" "$value" && printf '%s\n' "$value"
    return 0
}

# The value of KEY now, in REPLY: what is stored, else the default.
resolve() {
    local key="$1" value default
    local -a parts
    REPLY=""
    if [[ "$key" == keyboard ]]; then
        value=$("$script_dir/wille-keyboard.sh" --print 2>/dev/null)
        case "$value" in us|fr) REPLY="$value"; return 0 ;; esac
    elif is_app "$key"; then
        REPLY=$(defaults_ctl get "${key#app-}" 2>/dev/null)
        return 0
    else
        value="${CONF[$key]-}"
        if [[ -n "$value" ]] && allowed_value "$key" "$value"; then
            REPLY="$value"
            return 0
        fi
    fi
    if is_free "$key"; then
        REPLY="${FREE_DEFAULT[$key]}"
    elif [[ -n "${SCHEMA_REST[$key]+x}" ]]; then
        IFS='|' read -r -a parts <<<"${SCHEMA_REST[$key]}"
        REPLY="${parts[3]-}"
    fi
    return 0
}

current_value() {
    resolve "$1"
    printf '%s\n' "$REPLY"
}

# The commented file written the first time: every choice with its default, so there is
# something to edit. Nothing is active until a line loses its "#".
template() {
    cat <<'EOF'
# Wille settings.
#
# This file is yours: updates and reinstalls never replace it. The settings menu
# (SUPER + I) writes to it, and so can you; lines starting with # are comments.
# Format: key = value, one per line. Comments go on their own line, not after a value.
# A value that is not allowed is ignored.
# The keyboard layout is not here (wille-keyboard.sh keeps it, since the lock and the
# login screen use it too); change it in the settings menu.
#
EOF
    local key group label note default values applies last=""
    while IFS='|' read -r key group label note default values applies; do
        [[ "$key" == keyboard ]] && continue
        is_app "$key" && continue   # kept by the system, not in this file
        if [[ "$group" != "$last" ]]; then
            printf '\n# -- %s --\n' "$group"
            last="$group"
        fi
        printf '# %s: %s\n#   one of: %s   (default %s; applies %s)\n# %s = %s\n' \
            "$label" "$note" "$(describe_values "$values")" "$default" "$applies" "$key" "$default"
    done < <(schema)
    printf '\n# -- PROGRAMS --\n'
    while IFS='|' read -r key default note; do
        printf '# %s. Any command line works.\n# %s = %s\n' "$note" "$key" "$default"
    done < <(free_keys)
}

# What a "values" field means in the comments of the file.
describe_values() {
    case "$1" in
        @text:*) printf 'any words, %s characters at most' "${1#@text:}" ;;
        @bind)   printf 'keys joined by " + ", for example SUPER + SHIFT + H' ;;
        @apps:*) printf 'one of the installed programs' ;;
        *)       sed 's/:/ = /g; s/,/, /g' <<<"$1" ;;
    esac
}

# Create the file if it is missing; bring the old settings file along once.
ensure_file() {
    [[ -e "$settings_file" ]] && return 0
    local dir tmp
    dir=$(dirname -- "$settings_file")
    mkdir -p -- "$dir" || return 1
    tmp=$(mktemp -- "$dir/.wille.conf.XXXXXX") || return 1
    template >"$tmp"
    if [[ -r "$legacy_file" ]]; then
        local line key value
        printf '\n# -- Moved from %s --\n' "$legacy_file" >>"$tmp"
        while IFS= read -r line; do
            [[ "$line" == *=* ]] || continue
            key=${line%%=*}; value=${line#*=}
            known_key "$key" && [[ "$key" != keyboard ]] && allowed_value "$key" "$value" \
                && printf '%s = %s\n' "$key" "$value" >>"$tmp"
        done <"$legacy_file"
    fi
    chmod 600 "$tmp" 2>/dev/null
    mv -f -- "$tmp" "$settings_file" || return 1
    if [[ -r "$legacy_file" ]]; then
        mv -f -- "$legacy_file" "$legacy_file.migrated" 2>/dev/null
        log_event "settings moved to $settings_file"
    fi
    return 0
}

# Change or add one "key = value" line; everything else in the file stays as it is.
write_value() {
    local key="$1" value="$2" dir tmp
    ensure_file || return 1
    dir=$(dirname -- "$settings_file")
    tmp=$(mktemp -- "$dir/.wille.conf.XXXXXX") || return 1
    # The value goes through the environment: awk -v would read backslash sequences in it
    # (gawk turns "\ " into " " and "\n" into a line break), and the value is the user's own text.
    WILLE_KEY="$key" WILLE_VALUE="$value" awk '
        BEGIN { k = ENVIRON["WILLE_KEY"]; v = ENVIRON["WILLE_VALUE"] }
        /^[[:space:]]*#/ { print; next }
        {
            i = index($0, "=")
            if (i > 0) {
                name = substr($0, 1, i - 1); gsub(/^[[:space:]]+|[[:space:]]+$/, "", name)
                if (name == k) { if (!done) { print k " = " v; done = 1 } ; next }
            }
            print
        }
        END { if (!done) print k " = " v }
    ' "$settings_file" >"$tmp" 2>/dev/null || { rm -f -- "$tmp"; return 1; }
    chmod 600 "$tmp" 2>/dev/null
    mv -f -- "$tmp" "$settings_file" && load_conf
}

# Remove the line(s) for KEY, which brings the default back.
remove_value() {
    local key="$1" tmp
    [[ -r "$settings_file" ]] || return 0
    tmp=$(mktemp -- "$(dirname -- "$settings_file")/.wille.conf.XXXXXX") || return 1
    awk -v k="$key" '
        /^[[:space:]]*#/ { print; next }
        {
            i = index($0, "=")
            if (i > 0) {
                name = substr($0, 1, i - 1); gsub(/^[[:space:]]+|[[:space:]]+$/, "", name)
                if (name == k) next
            }
            print
        }
    ' "$settings_file" >"$tmp" 2>/dev/null || { rm -f -- "$tmp"; return 1; }
    chmod 600 "$tmp" 2>/dev/null
    mv -f -- "$tmp" "$settings_file" && load_conf
}

cmd_list() {
    local key group label note _default values applies
    while IFS='|' read -r key group label note _default values applies; do
        resolve "$key"
        [[ "$values" == @apps:* ]] && values=$(defaults_ctl values "${values#@apps:}" 2>/dev/null)
        printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\n' \
            "$key" "$group" "$label" "$note" "$REPLY" "$values" "$applies"
    done < <(schema)
}

cmd_get() {
    known_key "${1:-}" || { printf 'unknown setting: %s\n' "${1:-}" >&2; return 2; }
    current_value "$1"
}

cmd_set() {
    local key="${1:-}" value="${2:-}"
    known_key "$key" || { printf 'unknown setting: %s\n' "$key" >&2; return 2; }
    allowed_value "$key" "$value" || { printf '%s: %s is not one of: %s\n' "$key" "$value" "$(is_app "$key" && defaults_ctl values "${key#app-}" || field "$key" 6)" >&2; return 2; }
    if [[ "$key" == keyboard ]]; then
        "$script_dir/wille-keyboard.sh" --set "$value" >/dev/null 2>&1 \
            || { printf 'could not set the keyboard layout\n' >&2; return 1; }
    elif is_app "$key"; then
        defaults_ctl set "${key#app-}" "$value" >&2 || { printf 'could not set %s\n' "$key" >&2; return 1; }
    else
        write_value "$key" "$value" || { printf 'could not write %s\n' "$settings_file" >&2; return 1; }
    fi
    log_event "$key = $value"
    tell_dock "$key"
}

cmd_reset() {
    local key="${1:-}"
    if [[ -n "$key" ]]; then
        known_key "$key" || { printf 'unknown setting: %s\n' "$key" >&2; return 2; }
        [[ "$key" == keyboard ]] && { printf 'the keyboard layout has no default; use wille-keyboard --retest\n' >&2; return 2; }
        remove_value "$key" || return 1
        log_event "$key reset"
        tell_dock "$key"
    else
        local k
        while IFS='|' read -r k _; do
            [[ "$k" == keyboard ]] || remove_value "$k"
        done < <(schema; free_keys)
        log_event "all settings reset"
        apply_everything
    fi
}

# Tell every program that reads a setting to read it again.
apply_everything() {
    local prefix
    for prefix in dock- idle- bar- bind- cursor color-scheme color-depth screens night- ai-mic; do
        tell_dock "$prefix"
    done
}

# ── Backups of the settings file ──
# Kept next to it, in backups/: the ten newest "wille-*.conf" and the five newest
# "pre-restore-*.conf" (the file as it was just before a restore, so a restore can be undone).
backup_dir() { printf '%s/backups\n' "$(dirname -- "$settings_file")"; }

newest() { # newest PATTERN: the file names that match, newest first
    local dir
    dir=$(backup_dir)
    [[ -d "$dir" ]] || return 0
    (cd -- "$dir" && ls -1t -- $1 2>/dev/null)
}

prune() { # prune PATTERN KEEP
    local dir name n=0
    dir=$(backup_dir)
    while IFS= read -r name; do
        n=$((n + 1))
        (( n > $2 )) && rm -f -- "$dir/$name"
    done < <(newest "$1")
    return 0
}

stamp() { date '+%Y%m%d-%H%M%S'; }

# A file name in the backup folder that is not taken: PREFIX-<time>.conf, then -2, -3 ...
free_name() {
    local dir="$1" prefix="$2" base candidate n=1
    base="$prefix-$(stamp)"
    candidate="$dir/$base.conf"
    while [[ -e "$candidate" ]]; do
        n=$((n + 1))
        candidate="$dir/$base-$n.conf"
    done
    printf '%s\n' "$candidate"
}

# --backup [FILE]: copy the settings file; without FILE into backups/.
cmd_backup() {
    local dest="${1:-}" dir
    ensure_file || return 1
    if [[ -z "$dest" ]]; then
        dir=$(backup_dir)
        mkdir -p -- "$dir" || return 1
        dest=$(free_name "$dir" wille)
        cp -- "$settings_file" "$dest" || return 1
        chmod 600 "$dest" 2>/dev/null
        prune 'wille-*.conf' 10
    else
        cp -- "$settings_file" "$dest" || return 1
        chmod 600 "$dest" 2>/dev/null
    fi
    log_event "settings saved to $dest"
    printf '%s\n' "$dest"
}

# --backups: name, date and size of each backup, newest first (tab separated).
cmd_backups() {
    local dir name
    dir=$(backup_dir)
    while IFS= read -r name; do
        printf '%s\t%s\t%s\n' "$name" "$(date -r "$dir/$name" '+%Y-%m-%d %H:%M')" "$(stat -c %s -- "$dir/$name")"
    done < <(newest '*.conf')
}

# --restore [FILE|latest]: put a backup back. The present file is saved first.
# Copy a settings file, leaving out any "key = value" line whose key is known but whose value is
# not an allowed one. A backup or an imported archive can come from someone else, and some values
# end up in a command line: a refused line is simply not restored, and the default applies.
sanitized_copy() {
    local src="$1" dest="$2" line name value dropped=0
    : >"$dest" || return 1
    while IFS= read -r line || [[ -n "$line" ]]; do
        if [[ "$line" != *=* || "$line" =~ ^[[:space:]]*# ]]; then
            printf '%s\n' "$line" >>"$dest"
            continue
        fi
        name=${line%%=*}
        value=${line#*=}
        name=${name#"${name%%[![:space:]]*}"}
        name=${name%"${name##*[![:space:]]}"}
        value=${value#"${value%%[![:space:]]*}"}
        value=${value%"${value##*[![:space:]]}"}
        if known_key "$name" && ! is_app "$name" && ! allowed_value "$name" "$value"; then
            dropped=$((dropped + 1))
            continue
        fi
        printf '%s\n' "$line" >>"$dest"
    done <"$src"
    (( dropped == 0 )) || printf 'left out %d setting(s) with a value that is not allowed\n' "$dropped" >&2
    return 0
}

cmd_restore() {
    local src="${1:-latest}" dir tmp
    dir=$(backup_dir)
    if [[ "$src" == latest ]]; then
        src=$(newest 'wille-*.conf' | head -n 1)
        [[ -n "$src" ]] || { printf 'no backup in %s\n' "$dir" >&2; return 1; }
        src="$dir/$src"
    elif [[ "$src" != */* && -f "$dir/$src" ]]; then
        src="$dir/$src"        # a name from --backups
    fi
    [[ -f "$src" && -r "$src" ]] || { printf 'cannot read %s\n' "$src" >&2; return 1; }
    [[ "$(stat -c %s -- "$src")" -le 65536 ]] || { printf '%s is too big for a settings file\n' "$src" >&2; return 1; }
    tr -d '\000' <"$src" | cmp -s - "$src" || { printf '%s is not a text file\n' "$src" >&2; return 1; }
    if [[ -e "$settings_file" ]]; then
        mkdir -p -- "$dir" || return 1
        cp -- "$settings_file" "$(free_name "$dir" pre-restore)" 2>/dev/null
        prune 'pre-restore-*.conf' 5
    fi
    mkdir -p -- "$(dirname -- "$settings_file")" || return 1
    tmp=$(mktemp -- "$(dirname -- "$settings_file")/.wille.conf.XXXXXX") || return 1
    sanitized_copy "$src" "$tmp" || { rm -f -- "$tmp"; return 1; }
    chmod 600 "$tmp" 2>/dev/null
    mv -f -- "$tmp" "$settings_file" || return 1
    load_conf
    log_event "settings restored from $src"
    apply_everything
    printf 'restored %s\n' "$src"
}

# --restore-ui: for a terminal. List the backups, ask which one, restore it.
cmd_restore_ui() {
    local -a names=()
    local name date size choice i=0
    while IFS=$'\t' read -r name date size; do
        i=$((i + 1))
        names+=("$name")
        printf '%2d  %s  %s  (%s bytes)\n' "$i" "$date" "$name" "$size"
    done < <(cmd_backups)
    if (( i == 0 )); then
        printf 'No backup yet. Use BACK UP SETTINGS first.\n'
        return 0
    fi
    printf '\nNumber to restore, or Enter to cancel: '
    read -r choice
    [[ "$choice" =~ ^[0-9]+$ ]] && (( choice >= 1 && choice <= i )) || { printf 'Nothing changed.\n'; return 0; }
    cmd_restore "${names[choice - 1]}" && printf 'The settings you had before are kept as pre-restore-*.conf.\n'
}

# ── Export and import ──
# An archive holds at most three plain files, under fixed names: wille.conf, keyboard-layout and
# monitors.conf. Anything else in an archive is refused, so a file from someone else can not write
# outside these three places.
state_dir="$state_home/wille"
monitors_file="$config_home/wille/monitors.conf"
keyboard_file="$state_dir/keyboard-layout"

cmd_export() {
    local dest="${1:-$HOME/wille-settings-$(date '+%Y%m%d').tar.gz}" work member
    ensure_file || return 1
    work=$(mktemp -d) || return 1
    cp -- "$settings_file" "$work/wille.conf"
    [[ -r "$keyboard_file" ]] && cp -- "$keyboard_file" "$work/keyboard-layout"
    [[ -r "$monitors_file" ]] && cp -- "$monitors_file" "$work/monitors.conf"
    member=$(cd -- "$work" && ls -1)
    # shellcheck disable=SC2086
    (cd -- "$work" && tar -czf "$dest" $member) || { rm -rf -- "$work"; return 1; }
    rm -rf -- "$work"
    chmod 600 "$dest" 2>/dev/null
    log_event "settings exported to $dest"
    printf '%s\n' "$dest"
}

# --auto-export: an archive for a safe update, kept next to the other backups, the newest five.
cmd_auto_export() {
    local dir dest
    dir=$(backup_dir)
    mkdir -p -- "$dir" || return 1
    dest="$dir/upgrade-$(stamp)-$$.tar.gz"      # the process number keeps two in one second apart
    cmd_export "$dest" >/dev/null || return 1
    prune 'upgrade-*.tar.gz' 5
    printf '%s\n' "$dest"
}

cmd_import() {
    local src="${1:-}" work name
    [[ -n "$src" && -f "$src" && -r "$src" ]] || { printf 'cannot read %s\n' "${src:-(no file)}" >&2; return 1; }
    [[ "$(stat -c %s -- "$src")" -le 262144 ]] || { printf '%s is too big to be a settings archive\n' "$src" >&2; return 1; }
    while IFS= read -r name; do
        case "$name" in
            wille.conf|keyboard-layout|monitors.conf) ;;
            *) printf 'refused: %s holds %s, which is not a setting\n' "$src" "$name" >&2; return 1 ;;
        esac
    done < <(tar -tzf "$src" 2>/dev/null)
    tar -tzf "$src" >/dev/null 2>&1 || { printf '%s is not a settings archive\n' "$src" >&2; return 1; }
    work=$(mktemp -d) || return 1
    tar -xzf "$src" -C "$work" --no-same-owner --no-same-permissions 2>/dev/null \
        || { rm -rf -- "$work"; printf 'could not open %s\n' "$src" >&2; return 1; }
    # Only plain files: a link inside the archive could point at any file of the account.
    if find "$work" -mindepth 1 ! -type f | grep -q .; then
        rm -rf -- "$work"
        printf 'refused: %s holds something that is not a plain file\n' "$src" >&2
        return 1
    fi
    if [[ -f "$work/wille.conf" ]]; then
        cmd_restore "$work/wille.conf" >/dev/null || { rm -rf -- "$work"; return 1; }
    fi
    if [[ -f "$work/keyboard-layout" ]]; then
        name=$(head -n 1 "$work/keyboard-layout")
        case "$name" in us|fr) "$script_dir/wille-keyboard.sh" --set "$name" >/dev/null 2>&1 ;; esac
    fi
    if [[ -f "$work/monitors.conf" ]]; then
        mkdir -p -- "$(dirname -- "$monitors_file")" && cp -- "$work/monitors.conf" "$monitors_file"
        command -v hyprctl >/dev/null 2>&1 && timeout 3 hyprctl reload >/dev/null 2>&1
    fi
    rm -rf -- "$work"
    log_event "settings imported from $src"
    printf 'imported %s\n' "$src"
}

# Only keys that were chosen become environment: an untouched setting leaves whatever
# hyprland.lua or the user's own environment says.
cmd_env() {
    local value
    value=$(stored motion);        [[ "$value" == reduced ]] && printf 'WILLE_REDUCED_MOTION=1\n'
    value=$(stored panels);        [[ "$value" == demand || "$value" == eager ]] && printf 'WILLE_PANELS=%s\n' "$value"
    value=$(stored lock-attempts); [[ -n "$value" ]] && printf 'WILLE_LOCKOUT_ATTEMPTS=%s\n' "$value"
    value=$(stored lock-seconds);  [[ -n "$value" ]] && printf 'WILLE_LOCKOUT_SECONDS=%s\n' "$value"
    return 0
}

cmd_exec() {
    [[ $# -gt 0 ]] || { printf 'usage: wille-settings.sh --exec COMMAND...\n' >&2; return 2; }
    local line
    while IFS= read -r line; do
        # shellcheck disable=SC2163  # "$line" is NAME=value on purpose
        [[ "$line" == WILLE_*=* ]] && export "$line"
    done < <(cmd_env)
    exec "$@"
}

# Bring the old settings along (or create the file) before anything reads it, so the
# first read after an update already sees the choices made before it.
load_schema
[[ "${1:-}" == --path ]] || ensure_file 2>/dev/null || true
load_conf

case "${1:---list}" in
    --list)  cmd_list ;;
    --get)   shift; cmd_get "$@" ;;
    --set)   shift; cmd_set "$@" ;;
    --reset) shift; cmd_reset "$@" ;;
    --env)   cmd_env ;;
    --path)  printf '%s\n' "$settings_file" ;;
    --init)  ensure_file || { printf 'could not create %s\n' "$settings_file" >&2; exit 1; } ;;
    --exec)  shift; cmd_exec "$@" ;;
    --backup)     shift; cmd_backup "$@" ;;
    --backups)    cmd_backups ;;
    --restore)    shift; cmd_restore "$@" ;;
    --restore-ui) cmd_restore_ui ;;
    --export)     shift; cmd_export "$@" ;;
    --auto-export) cmd_auto_export ;;
    --import)     shift; cmd_import "$@" ;;
    *) printf 'usage: wille-settings.sh [--list|--get KEY|--set KEY VALUE|--reset [KEY]|--env|--exec CMD...|--path|--init|--backup [FILE]|--backups|--restore [FILE]|--restore-ui|--export [FILE]|--auto-export|--import FILE]\n' >&2; exit 2 ;;
esac
