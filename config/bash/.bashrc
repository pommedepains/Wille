# ═══════════════════════════════════════════════════════════════════
# Wille default .bashrc
# Personal overrides go in ~/.bashrc.local — never touched by updates.
# ═══════════════════════════════════════════════════════════════════

# Source system bashrc if it exists
[ -f /etc/bash.bashrc ] && . /etc/bash.bashrc

# Stop here if not running interactively
[[ $- != *i* ]] && return

# ─── Standard aliases ──────────────────────────────────────────────
alias ls='ls --color=auto'
alias grep='grep --color=auto'

# ─── Wille terminal ────────────────────────────────────────────
_wille_shell_dir="${XDG_CONFIG_HOME:-$HOME/.config}/quickshell"

# Command suggestions: ble.sh (installed by the installer) shows the rest of the command in grey
# as you type, from your history; Right arrow takes it, Tab completes. Loaded first and attached
# last, as ble.sh asks. Turned off by the setting terminal-suggest = off in wille.conf.
_wille_ble="${XDG_DATA_HOME:-$HOME/.local/share}/blesh/ble.sh"
if [[ -r "$_wille_ble" ]] \
    && ! grep -qs '^[[:space:]]*terminal-suggest[[:space:]]*=[[:space:]]*off' \
        "${XDG_CONFIG_HOME:-$HOME/.config}/wille/wille.conf"; then
    # shellcheck disable=SC1090
    source "$_wille_ble" --noattach --rcfile "$_wille_shell_dir/wille-blerc.sh"
fi
if [[ -r "$_wille_shell_dir/wille-prompt.sh" ]]; then
    . "$_wille_shell_dir/wille-prompt.sh"
fi

# Show the header once per interactive Bash process, including new windows. Not in the drop-down
# terminal (WILLE_DROPDOWN=1): that one is a bar for a command or two, the panel would fill it.
if [[ -x "$_wille_shell_dir/wille-welcome.sh" && ${_wille_welcome_pid-} != "$BASHPID" \
    && ${WILLE_DROPDOWN-} != 1 ]]; then
    _wille_welcome_pid=$BASHPID
    "$_wille_shell_dir/wille-welcome.sh"
fi
unset _wille_shell_dir

# ─── User-specific overrides ───────────────────────────────────────
[ -f ~/.bashrc.local ] && . ~/.bashrc.local

# Tab completion for the wille command (the list is `wille commands`; a test keeps them equal).
complete -W "ai health doctor preflight update upgrade report log settings export import night shortcuts screens restart defaults safe sddm snapshot snapshots version help" wille

# Add user-local executables to PATH
export PATH="$HOME/.local/bin:$PATH"

# Last: ble.sh takes over the line editor (see the top of this file).
[[ ${BLE_VERSION-} ]] && ble-attach
unset _wille_ble
