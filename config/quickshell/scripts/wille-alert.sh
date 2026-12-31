#!/usr/bin/env bash
# Readiness state for the status bar.
#   nominal   nothing is printed, so Waybar hides the module
#   advisory  something is degrading
#   alert     something needs action now
# What it watches: failed units (system and user), a discharging battery, the root disk, the
# findings of the start-up health check, and the number of pending updates.
# The text uses the precedence of the rest of the desktop: PRIORITY for an advisory (cyan),
# FLASH for an alert (orange).
# Output is one Waybar JSON object. The inputs can be redirected for tests:
#   WILLE_ALERT_POWER_DIR, WILLE_ALERT_SYSTEMCTL, WILLE_ALERT_DF, WILLE_ALERT_IGNORE_FILE,
#   WILLE_ALERT_TPM_DEVICE, WILLE_ALERT_FLASH_HOURS, WILLE_ALERT_NOW, WILLE_LOG_FILE,
#   WILLE_ALERT_LOG (the logbook script) and WILLE_ALERT_CTRL (what a click does when the logbook
#   has nothing new),
#   WILLE_HEALTH_FILE, WILLE_BOOT_ID_FILE, WILLE_ALERT_UPDATES_FILE,
#   WILLE_ALERT_UPDATES_CMD (the command that counts them; empty turns the refresh off)
#
#   wille-alert.sh --click   what a click on the pill does: open the logbook when it has a FLASH
#                            nobody read yet (that marks it read), the control center otherwise
set -u

power_dir=${WILLE_ALERT_POWER_DIR:-/sys/class/power_supply}
systemctl_bin=${WILLE_ALERT_SYSTEMCTL:-systemctl}
df_bin=${WILLE_ALERT_DF:-df}

alerts=()
advisories=()

# A FLASH written to the logbook lately and not read yet (wille-log.sh keeps `last-flash` and
# `flash-seen` beside the logbook). The health check's own alerts are shown from its record.
log_file=${WILLE_LOG_FILE:-${XDG_STATE_HOME:-$HOME/.local/state}/wille/logbook.log}
now=${WILLE_ALERT_NOW:-$(date +%s)}
unread_flash() {
    local dir flash_at flash_text seen_at=0 hours=${WILLE_ALERT_FLASH_HOURS:-12}
    dir=$(dirname -- "$log_file")
    [[ -r $dir/last-flash ]] || return 1
    IFS=$'\t' read -r flash_at flash_text <"$dir/last-flash"
    [[ ${flash_at:-} =~ ^[0-9]+$ && -n ${flash_text:-} ]] || return 1
    [[ -r $dir/flash-seen ]] && read -r seen_at <"$dir/flash-seen"
    [[ ${seen_at:-} =~ ^[0-9]+$ ]] || seen_at=0
    (( flash_at > seen_at && now - flash_at <= hours * 3600 )) || return 1
    printf '%s' "${flash_text:0:80}"
}

if [[ ${1:-} == --click ]]; then
    here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
    if unread_flash >/dev/null; then
        exec "${WILLE_ALERT_LOG:-$here/../wille-log.sh}" --view
    fi
    exec ${WILLE_ALERT_CTRL:-qs ipc call ctrl toggle}
fi

if flash_text=$(unread_flash); then
    alerts+=("LOGBOOK ${flash_text}")
fi

# Failed units, system and user. Two things are not worth a FLASH:
#  - a unit named in ~/.config/wille/ignored-units (one name or pattern per line, # for notes),
#    for what is known to fail and does not matter on this computer;
#  - the TPM measurement units of systemd (systemd-pcr*, systemd-tpm2-*) on a computer that has
#    no usable TPM (no /dev/tpmrm0): they cannot work there, and failing is all they do.
ignore_file=${WILLE_ALERT_IGNORE_FILE:-${XDG_CONFIG_HOME:-$HOME/.config}/wille/ignored-units}
tpm_device=${WILLE_ALERT_TPM_DEVICE:-/dev/tpmrm0}

unit_is_ignored() {
    local unit=$1 pattern
    if [[ ! -e $tpm_device ]]; then
        case $unit in systemd-pcr*.service|systemd-tpm2-*.service) return 0 ;; esac
    fi
    [[ -r $ignore_file ]] || return 1
    while IFS= read -r pattern || [[ -n $pattern ]]; do
        pattern=${pattern%%#*}
        pattern=${pattern//[[:space:]]/}
        # shellcheck disable=SC2053
        [[ -n $pattern && $unit == $pattern ]] && return 0
    done <"$ignore_file"
    return 1
}

for scope in "" "--user"; do
    # shellcheck disable=SC2086
    while read -r unit _; do
        [[ -n $unit ]] || continue
        unit_is_ignored "$unit" && continue
        alerts+=("FAILED UNIT ${unit}")
    done < <("$systemctl_bin" $scope --failed --no-legend --plain 2>/dev/null)
done

# Batteries that are discharging.
for battery in "$power_dir"/BAT*; do
    [[ -r $battery/capacity && -r $battery/status ]] || continue
    read -r capacity <"$battery/capacity"
    read -r status <"$battery/status"
    [[ $capacity =~ ^[0-9]+$ && $status == Discharging ]] || continue
    if (( capacity <= 10 )); then
        alerts+=("BATTERY ${capacity}%")
    elif (( capacity <= 20 )); then
        advisories+=("BATTERY ${capacity}%")
    fi
done

# Root filesystem.
used=$("$df_bin" -P / 2>/dev/null | awk 'NR == 2 { gsub("%", "", $5); print $5 }')
if [[ ${used:-} =~ ^[0-9]+$ ]]; then
    if (( used >= 95 )); then
        alerts+=("ROOT DISK ${used}%")
    elif (( used >= 90 )); then
        advisories+=("ROOT DISK ${used}%")
    fi
fi

# Findings of the start-up health check (wille-health.sh). They belong to the boot
# that wrote them: after a restart the old ones are ignored until the next check.
health_file=${WILLE_HEALTH_FILE:-${XDG_STATE_HOME:-$HOME/.local/state}/wille/health}
boot_id_file=${WILLE_BOOT_ID_FILE:-/proc/sys/kernel/random/boot_id}
if [[ -r $health_file ]]; then
    current_boot=""
    [[ -r $boot_id_file ]] && IFS= read -r current_boot <"$boot_id_file"
    recorded_boot=""
    kind=""
    while IFS=$'\t' read -r kind text; do
        case $kind in
            boot=*) recorded_boot=${kind#boot=} ;;
            alert) [[ $recorded_boot == "$current_boot" ]] && alerts+=("HEALTH ${text}") ;;
            advisory) [[ $recorded_boot == "$current_boot" ]] && advisories+=("HEALTH ${text}") ;;
        esac
    done <"$health_file"
fi

# Pending updates. The count is kept in a small cache, refreshed in the background at most once
# an hour with checkupdates (package pacman-contrib), so the bar never waits for the network.
updates_file=${WILLE_ALERT_UPDATES_FILE:-${XDG_STATE_HOME:-$HOME/.local/state}/wille/updates}
updates_cmd=${WILLE_ALERT_UPDATES_CMD-checkupdates}
if [[ -n $updates_cmd ]] && command -v "${updates_cmd%% *}" >/dev/null 2>&1; then
    if [[ ! -e $updates_file || -n $(find "$updates_file" -mmin +60 2>/dev/null) ]]; then
        mkdir -p "$(dirname "$updates_file")" 2>/dev/null
        if mkdir "$updates_file.lock" 2>/dev/null; then
            (
                # shellcheck disable=SC2086
                count=$($updates_cmd 2>/dev/null | wc -l)
                printf '%s\n' "$count" >"$updates_file.tmp" && mv "$updates_file.tmp" "$updates_file"
                rmdir "$updates_file.lock"
            ) >/dev/null 2>&1 &
        elif [[ -n $(find "$updates_file.lock" -mmin +10 2>/dev/null) ]]; then
            rmdir "$updates_file.lock" 2>/dev/null     # a refresh that never finished
        fi
    fi
fi
if [[ -r $updates_file ]]; then
    read -r pending _ <"$updates_file"
    if [[ ${pending:-} =~ ^[0-9]+$ ]] && (( pending >= 25 )); then
        advisories+=("UPDATES ${pending} PENDING")
    fi
fi

json_escape() {
    local s=$1
    s=${s//\\/\\\\}
    s=${s//\"/\\\"}
    printf '%s' "$s"
}

total=$(( ${#alerts[@]} + ${#advisories[@]} ))
if (( total == 0 )); then
    printf '{"text":"","class":"nominal","tooltip":""}\n'
    exit 0
fi

if (( ${#alerts[@]} > 0 )); then
    class=alert
    text="FLASH // ${total}"
else
    class=advisory
    text="PRIORITY // ${total}"
fi

tooltip=""
for item in "${alerts[@]}"; do
    tooltip+="FLASH: $(json_escape "$item")\n"
done
for item in "${advisories[@]}"; do
    tooltip+="PRIORITY: $(json_escape "$item")\n"
done
tooltip=${tooltip%\\n}

printf '{"text":"%s","class":"%s","tooltip":"%s"}\n' "$text" "$class" "$tooltip"
