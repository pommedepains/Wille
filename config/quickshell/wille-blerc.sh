# shellcheck shell=bash
# Wille settings for ble.sh, the line editor that gives the terminal its suggestions.
# Read by ble.sh when ~/.bashrc starts it (--rcfile). Your own choices go in ~/.blerc, which
# ble.sh also reads, or in ~/.bashrc.local.

# The suggestion: what you typed so far, completed from your history, in grey, ahead of the cursor.
#   Right arrow or End   take all of it       Ctrl + Right   take the next word
#   Tab                  complete the word; press again for a menu of the choices
bleopt complete_auto_complete=1
bleopt complete_auto_history=1
bleopt complete_menu_complete=1
bleopt complete_ambiguous=1

# Grey, as everything that is a hint in Wille (the suggestion is never mistaken for typed text).
ble-face auto_complete='fg=240'
ble-face command_builtin='fg=252'
ble-face command_function='fg=252'
ble-face command_file='fg=252'
ble-face command_alias='fg=252'
ble-face command_keyword='fg=252'
ble-face argument_error='fg=208'
ble-face syntax_error='fg=208'
