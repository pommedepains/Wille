#!/usr/bin/env bash
# First start: what is worth setting up on this computer, said once.
#
#   wille-firstrun.sh --run      check now (waits a little for the network), say what is left to
#                                do in one notification and the logbook, and remember it was done
#   wille-firstrun.sh --again    forget that it was done, so that the next start says it again
#   wille-firstrun.sh --status   done or not yet
#
# Only what cannot be decided for the user is listed: no network yet, a clock still on UTC, what
# the health check found. Everything else (keyboard, screens, drivers, applications) was
# settled by the installer and the first start. Nothing is changed here.
#
# Environment (tests): WILLE_STATE_DIR, WILLE_NMCLI, WILLE_TIMEDATECTL, WILLE_FIRSTRUN_WAIT (seconds
# to wait for the network), WILLE_NOTIFY (instead of notify-send), WILLE_HEALTH_FILE, WILLE_BOOT_ID_FILE.
set -u

here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P) || exit 1
quickshell_dir=$(cd -- "$here/.." && pwd -P)
state_dir="${WILLE_STATE_DIR:-${XDG_STATE_HOME:-$HOME/.local/state}/wille}"
marker="$state_dir/first-run-done"
nmcli_bin="${WILLE_NMCLI:-nmcli}"
timedatectl_bin="${WILLE_TIMEDATECTL:-timedatectl}"
notify="${WILLE_NOTIFY:-notify-send}"
health_file="${WILLE_HEALTH_FILE:-$state_dir/health}"
boot_id_file="${WILLE_BOOT_ID_FILE:-/proc/sys/kernel/random/boot_id}"

logbook() { "$quickshell_dir/wille-log.sh" "$1" SETUP "$2" >/dev/null 2>&1 || true; }

online() { [[ "$("$nmcli_bin" -t -f STATE general 2>/dev/null)" == connected* ]]; }

case "${1:-}" in
    --status)
        if [[ -e "$marker" ]]; then echo "first start: done"; else echo "first start: not yet"; fi
        ;;
    --again) rm -f -- "$marker" ;;
    --run)
        [[ -e "$marker" ]] && exit 0
        items=()
        if command -v "$nmcli_bin" >/dev/null 2>&1; then
            waited=0
            until online || (( waited >= ${WILLE_FIRSTRUN_WAIT:-40} )); do sleep 2; waited=$((waited + 2)); done
            online || items+=("NO NETWORK: SUPER + Tab, then Wi-Fi")
        fi
        if command -v "$timedatectl_bin" >/dev/null 2>&1; then
            zone=$("$timedatectl_bin" show -p Timezone --value 2>/dev/null)
            case "$zone" in
                UTC|Etc/UTC) items+=("TIME ZONE IS UTC: sudo timedatectl set-timezone Area/City (list: timedatectl list-timezones)") ;;
            esac
        fi
        if [[ -r "$health_file" ]]; then
            current="" recorded="" found=0
            [[ -r "$boot_id_file" ]] && IFS= read -r current <"$boot_id_file"
            while IFS=$'\t' read -r kind _; do
                case "$kind" in
                    boot=*) recorded=${kind#boot=} ;;
                    alert|advisory) [[ "$recorded" == "$current" ]] && found=$((found + 1)) ;;
                esac
            done <"$health_file"
            (( found == 0 )) || items+=("${found} HEALTH FINDINGS: wille doctor")
        fi
        mkdir -p -- "$state_dir" 2>/dev/null && : >"$marker"
        if (( ${#items[@]} == 0 )); then
            logbook ROUTINE "first start: nothing left to set up"
            exit 0
        fi
        for item in "${items[@]}"; do logbook PRIORITY "$item"; done
        body=$(printf '%s\n' "${items[@]}")
        command -v "$notify" >/dev/null 2>&1 && "$notify" -a Wille "First start: ${#items[@]} to check" "$body" >/dev/null 2>&1
        exit 0
        ;;
    *) echo "usage: wille-firstrun.sh [--run | --again | --status]" >&2; exit 2 ;;
esac
