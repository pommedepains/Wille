#!/bin/bash
# Source from .bashrc. Keep Bash and Kitty's existing command hooks intact.
if [[ $- != *i* || ! -t 1 || ${TERM-} == dumb ]]; then
    return 0 2>/dev/null || exit 0
fi

_wille_months=(JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC)
_wille_zones_east=ABCDEFGHIKLM
_wille_zones_west=NOPQRSTUVWXY

# The date-time group, the same as the lock screen and the logbook: 191542ZDEC26. Only Bash
# builtins, so the prompt starts no program. Sets _wille_prompt_dtg.
_wille_dtg() {
    local stamp offset sign minutes hours letter
    printf -v stamp '%(%d%H%M %m %y %z)T' -1
    read -r _wille_prompt_dtg _wille_dtg_month _wille_dtg_year offset <<<"$stamp"
    letter=Z
    if [[ $offset =~ ^([+-])([0-9]{2})([0-9]{2})$ ]]; then
        sign=1
        [[ ${BASH_REMATCH[1]} == - ]] && sign=-1
        minutes=$((sign * (10#${BASH_REMATCH[2]} * 60 + 10#${BASH_REMATCH[3]})))
        hours=$(((minutes + 30 + 6000) / 60 - 100))
        # Z is UTC, A-I are +1..+9, K-M are +10..+12, N-Y are -1..-12.
        if ((hours >= 1 && hours <= 12)); then
            letter=${_wille_zones_east:hours-1:1}
        elif ((hours <= -1 && hours >= -12)); then
            minutes=$((-hours - 1))
            letter=${_wille_zones_west:minutes:1}
        fi
    fi
    _wille_prompt_dtg="${_wille_prompt_dtg}${letter}${_wille_months[10#${_wille_dtg_month} - 1]}${_wille_dtg_year}"
}

# How long the last command ran: 0.4s, 12.3s, 2m05s. Empty when nothing ran or it was instant.
# PS0 notes the start time in the shell itself (no subshell, no program).
_wille_duration() {
    local started=${_wille_t0-} now elapsed tenths seconds
    _wille_t0=''
    _wille_prompt_duration=''
    _wille_prompt_seconds=0
    [[ $started =~ ^[0-9]+$ ]] || return 0
    now=${EPOCHREALTIME//[.,]/}
    [[ $now =~ ^[0-9]+$ ]] || return 0
    elapsed=$((now - started))
    ((elapsed >= 0)) || return 0
    _wille_prompt_seconds=$((elapsed / 1000000))
    if ((elapsed >= 60000000)); then
        seconds=$((elapsed / 1000000))
        printf -v _wille_prompt_duration '%dm%02ds' $((seconds / 60)) $((seconds % 60))
    else
        tenths=$((elapsed / 100000))
        # Under a tenth of a second is noise: say nothing.
        ((tenths > 0)) || return 0
        printf -v _wille_prompt_duration '%d.%ds' $((tenths / 10)) $((tenths % 10))
    fi
}

_wille_prompt() {
    # Capture the command result before any formatting or Git commands run.
    local status=$? path=$PWD branch width=80 rule_width pad_width left_width right_width
    # Byte lengths leave conservative spacing for non-ASCII directory names.
    local LC_ALL=C
    if [[ -n ${HOME-} ]]; then
        # shellcheck disable=SC2088  # the tilde is meant literally: it is what the prompt shows
        case "$path" in
            "$HOME") path='~' ;;
            "$HOME/"*) path="~/${path#"$HOME/"}" ;;
        esac
    fi
    _wille_prompt_parent=''
    _wille_prompt_directory=$path
    if [[ $path == */* && $path != / ]]; then
        _wille_prompt_parent="${path%/*}/"
        _wille_prompt_directory=${path##*/}
    fi
    _wille_prompt_branch=''
    if command -v git >/dev/null 2>&1; then
        if branch=$(command git symbolic-ref --quiet --short HEAD 2>/dev/null); then
            _wille_prompt_branch=$branch
        elif branch=$(command git rev-parse --short HEAD 2>/dev/null); then
            _wille_prompt_branch="detached:$branch"
        fi
    fi
    _wille_prompt_error=''
    (( status == 0 )) || _wille_prompt_error="FLASH $status"
    # Only a short piece of rule is left; the right-hand side of the line is the status:
    # date-time group and the time the last command took, in the military style of the shell.
    rule_width=4
    if [[ ${COLUMNS-} =~ ^[0-9]{1,4}$ ]] && (( 10#$COLUMNS > 0 )); then
        width=$((10#$COLUMNS))
    fi
    printf -v _wille_prompt_rule '%*s' "$rule_width" ''
    _wille_prompt_rule=${_wille_prompt_rule// /─}
    _wille_duration
    _wille_dtg
    # The precedence of the system on the status: ROUTINE grey; PRIORITY (a command that ran
    # WILLE_PRIORITY_SECONDS or more, 10 by default) cyan; FLASH (the command failed) is the
    # badge on the left, the same as in the welcome panel.
    _wille_prompt_tone='146;144;141'
    if (( _wille_prompt_seconds >= ${WILLE_PRIORITY_SECONDS:-10} )); then
        _wille_prompt_tone='30;200;240'
    fi
    _wille_prompt_status=$_wille_prompt_dtg
    [[ -z $_wille_prompt_duration ]] || _wille_prompt_status+=" // $_wille_prompt_duration"
    # Keep the bracket pair visible even when there is no Git branch.
    left_width=$((${#path} + rule_width + ${#_wille_prompt_branch} + 6))
    [[ -z $_wille_prompt_error ]] || (( left_width += ${#_wille_prompt_error} + 3 ))
    right_width=${#_wille_prompt_status}
    pad_width=$((width - left_width - right_width - 1))
    if (( pad_width >= 2 )); then
        printf -v _wille_prompt_pad '%*s' "$pad_width" ''
    else
        # Too narrow for the status: leave it out rather than wrap the line.
        _wille_prompt_pad=''
        _wille_prompt_status=''
    fi

    # P4: directory, a short divider, branch, then the status at the right; a cyan corner starts the command.
    # Expand values as data at render time, never interpolate them into prompt code.
    PS1='\n\[\e[38;2;146;144;141m\]${_wille_prompt_parent}'
    PS1+='\[\e[38;2;232;232;232m\]${_wille_prompt_directory}'
    PS1+=' \[\e[38;2;60;64;68m\]${_wille_prompt_rule}'
    PS1+=' \[\e[38;2;30;200;240m\][ \[\e[38;2;146;144;141m\]${_wille_prompt_branch}\[\e[38;2;30;200;240m\] ]'
    if (( status != 0 )); then
        PS1+=' \[\e[38;2;10;10;10;48;2;30;200;240m\] ${_wille_prompt_error} '
    fi
    PS1+='\[\e[0m\]\[\e[38;2;${_wille_prompt_tone}m\]${_wille_prompt_pad}${_wille_prompt_status}'
    PS1+='\[\e[0m\]\n\[\e[38;2;30;200;240m\]└\[\e[0m\] '

    return "$status"
}

_wille_install_prompt() {
    local hook
    local -a retained_hooks=()
    for hook in "${PROMPT_COMMAND[@]}"; do
        case "$hook" in
            _wille_prompt|_tsugumori_prompt|_nier_prompt_cmd|'') continue ;;
            '_nier_prompt_cmd;'*) hook=${hook#'_nier_prompt_cmd;'} ;;
        esac
        retained_hooks+=("$hook")
    done
    PROMPT_COMMAND=(_wille_prompt "${retained_hooks[@]}")
    # PS0 is shown just before a command runs. The arithmetic notes the start time (microseconds)
    # in this shell and prints nothing: the substring it is applied to has length 0.
    case "$PS0" in
        *_wille_t0*) ;;
        *) PS0+='${_wille_t0:0:$((_wille_t0=${EPOCHREALTIME//[.,]/},0))}' ;;
    esac
}

_wille_install_prompt
unset -f _wille_install_prompt _nier_prompt_cmd
