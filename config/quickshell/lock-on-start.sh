#!/usr/bin/env bash
# Lock the session at login only when nobody typed a password to get in.
#
# A display manager such as SDDM has just asked for the password, so locking
# right away would ask for it a second time. After an autologin nothing was
# asked, so the lock is the only thing standing between the desktop and
# whoever started the machine.
#
# WILLE_LOCK_ON_START=auto    decide from how the session was authenticated (default)
# WILLE_LOCK_ON_START=always  always lock at login
# WILLE_LOCK_ON_START=never   never lock at login
#
# "auto" looks at the PAM service logind recorded for this session. Services
# that ask for a password or a fingerprint skip the lock; autologin services,
# unknown services and an unreadable answer lock, because locking is the safe
# way to be wrong.
set -u

script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P) || exit 0
lock="$script_dir/lock.sh"

start_lock() { exec "$lock"; }

case "${WILLE_LOCK_ON_START:-auto}" in
    always) start_lock ;;
    never) exit 0 ;;
esac

service=""
if [[ -n "${XDG_SESSION_ID:-}" ]] && command -v loginctl >/dev/null 2>&1; then
    service=$(loginctl show-session "$XDG_SESSION_ID" -p Service --value 2>/dev/null) || service=""
fi

case "$service" in
    *autologin*) start_lock ;;
    sddm|login|greetd|lightdm|lxdm|ly|gdm-password|gdm-fingerprint|gdm-smartcard|cosmic-greeter)
        exit 0 ;;
    *) start_lock ;;
esac
