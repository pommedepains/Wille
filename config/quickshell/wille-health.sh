#!/usr/bin/env bash
# Wille health check: one test, 30 seconds after the desktop starts.
#
#   wille-health.sh --run      check now, record the findings, tell the person
#   wille-health.sh --status   print the findings of the last check
#
# Hyprland runs `sleep 30; wille-health.sh --run` at start, so everything that
# should be up has had time to come up. Nothing is restarted and nothing is
# changed here: the check only looks.
#
# Findings go to $XDG_STATE_HOME/wille/health, which the status-bar readiness
# indicator reads (wille-alert.sh), to the logbook (wille-log.sh), and, when
# something is wrong, to a notification: PRIORITY for an advisory, FLASH for an
# alert. A clean check is one quiet logbook line.
#
#   ALERT     the desktop or the lock cannot do its job
#   ADVISORY  something is off, but the desktop works
#
# Inputs that tests redirect: WILLE_HEALTH_FILE, WILLE_BOOT_ID_FILE, WILLE_PAM_DIR,
# WILLE_COMMANDS_FILE (the list of programs Wille calls, deployed by the installer),
# WILLE_QS_LOG_FILE (a Quickshell log to read instead of asking `qs log`), WILLE_JOURNALCTL (the
# journal reader), WILLE_SDDM_THEMES_DIR, WILLE_SDDM_CONF_DIR and WILLE_SDDM_REF_DIR (the login
# theme), WILLE_BOOTLOOP_WINDOW and WILLE_BOOTLOOP_LIMIT (seconds and count), WILLE_SYS_DIR and
# WILLE_PROC_DIR (instead of /sys and /proc), WILLE_DF and WILLE_PACMAN (the programs that read the
# disk and the package database), WILLE_DISK_MAX_PCT and WILLE_DISK_MIN_GB, WILLE_ORPHAN_LIMIT,
# WILLE_MIRRORLIST and WILLE_MIRROR_DAYS, WILLE_TIMEDATECTL and WILLE_LSPCI (the programs that
# read the clock setting and the graphics cards).
set -u

script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P) || exit 0
config_home="${XDG_CONFIG_HOME:-$HOME/.config}"
state_home="${XDG_STATE_HOME:-$HOME/.local/state}"
health_file="${WILLE_HEALTH_FILE:-$state_home/wille/health}"
boot_id_file="${WILLE_BOOT_ID_FILE:-/proc/sys/kernel/random/boot_id}"
pam_dir="${WILLE_PAM_DIR:-/etc/pam.d}"
shell_qml="$config_home/quickshell/shell.qml"
commands_file="${WILLE_COMMANDS_FILE:-$config_home/quickshell/commands.txt}"

alerts=()
advisories=()
checks=0

alert()    { alerts+=("$1"); }
advisory() { advisories+=("$1"); }

running() {
    # Number of processes of this user with exactly this name.
    local n
    n=$(pgrep -u "$(id -u)" -x -c -- "$1" 2>/dev/null) || n=0
    printf '%s' "${n:-0}"
}

# `required` is how bad a missing program is: alert or advisory. Two copies are
# always an advisory: they fight over the same screen, tray or socket.
check_program() {
    local label="$1" name="$2" required="$3" n
    checks=$((checks + 1))
    n=$(running "$name")
    # A program that is just starting (or restarting after a reload) is given a moment.
    if (( n == 0 )) && [[ "${WILLE_HEALTH_GRACE:-3}" != 0 ]]; then
        sleep "${WILLE_HEALTH_GRACE:-3}"
        n=$(running "$name")
    fi
    if (( n == 0 )); then
        "$required" "${label} NOT RUNNING"
    elif (( n > 1 )); then
        advisory "${label} x${n}"
    fi
}

check_shell() {
    local n=0 list
    checks=$((checks + 1))
    # In safe mode the shell is left out on purpose; check_safe_mode says so.
    [[ -e "$state_home/wille/safe-mode" ]] && return 0
    if command -v qs >/dev/null 2>&1 && [[ -r "$shell_qml" ]]; then
        list=$(qs list --json --path "$shell_qml" 2>/dev/null) || list=""
        n=$(printf '%s\n' "$list" | grep -c '"pid"')
    else
        alert "QUICKSHELL NOT AVAILABLE"
        return
    fi
    if (( n == 0 )); then
        alert "DESKTOP SHELL NOT RUNNING"
    elif (( n > 1 )); then
        advisory "DESKTOP SHELL x${n}"
    fi
}

check_polkit() {
    checks=$((checks + 1))
    "$script_dir/polkit-agent.sh" --status || advisory "POLKIT AGENT NOT RUNNING"
}

# The way in: SDDM enabled and a graphical boot target.
check_login() {
    command -v systemctl >/dev/null 2>&1 || return 0
    checks=$((checks + 1))
    local state target
    state=$(systemctl is-enabled sddm.service 2>/dev/null || true)
    [[ "$state" == enabled* ]] || advisory "SDDM NOT ENABLED"
    target=$(systemctl get-default 2>/dev/null || true)
    [[ -z "$target" || "$target" == graphical.target ]] || advisory "BOOT TARGET ${target%.target}"
}

# The stored keyboard layout against the one Hyprland is really using.
check_keyboard() {
    local stored="" live=""
    [[ -n "${HYPRLAND_INSTANCE_SIGNATURE:-}" ]] && command -v hyprctl >/dev/null 2>&1 || return 0
    [[ -r "$state_home/wille/keyboard-layout" ]] && IFS= read -r stored <"$state_home/wille/keyboard-layout"
    [[ "$stored" == us || "$stored" == fr ]] || return 0
    live=$(hyprctl getoption input:kb_layout -j 2>/dev/null | sed -n 's/.*"str": *"\([^"]*\)".*/\1/p' | head -n 1)
    [[ -n "$live" ]] || return 0
    checks=$((checks + 1))
    [[ "$live" == "$stored" ]] || advisory "KEYBOARD ${live} NOT ${stored}"
}

# The lock must be able to start: its files and the PAM service it logs in with.
check_lock() {
    checks=$((checks + 1))
    if [[ -x "$script_dir/wave-check.sh" ]]; then
        "$script_dir/wave-check.sh" >/dev/null 2>&1 || alert "LOCK ASSETS MISSING"
    fi
    checks=$((checks + 1))
    [[ -r "$pam_dir/hyprlock" ]] || alert "LOCK PAM SERVICE MISSING"
}

# Features that fell back to a simpler version of themselves (wille-degrade.sh).
check_degraded() {
    local name
    [[ -x "$script_dir/wille-degrade.sh" ]] || return 0
    checks=$((checks + 1))
    while IFS= read -r name; do
        [[ -n "$name" ]] && advisory "DEGRADED MODE ${name}"
    done < <("$script_dir/wille-degrade.sh" --list 2>/dev/null)
}

# Every program Wille calls is listed (program | package | required or optional). One that is
# required and missing is an alert; the optional ones missing are one advisory that names them,
# with the package to install.
check_commands() {
    local program package need required=() optional=()
    [[ -r "$commands_file" ]] || return 0
    checks=$((checks + 1))
    while IFS='|' read -r program package need; do
        program=${program//[[:space:]]/}; package=${package//[[:space:]]/}; need=${need//[[:space:]]/}
        [[ -z "$program" || "$program" == \#* ]] && continue
        command -v "$program" >/dev/null 2>&1 && continue
        if [[ "$need" == required ]]; then required+=("$program"); else optional+=("$program ($package)"); fi
    done < "$commands_file"
    for program in "${required[@]}"; do alert "MISSING PROGRAM ${program}"; done
    if (( ${#optional[@]} > 0 )); then
        local IFS=,
        advisory "OPTIONAL PROGRAMS MISSING ${optional[*]}"
    fi
}

# What Quickshell itself says about the running shell. A Quickshell built for another Qt than the
# system's crashes in odd ways; that is the one line worth an advisory of its own, with the fix in
# docs/controls.md ("When the shell misbehaves"). Errors are counted, not listed: qs log lists them.
shell_log() {
    if [[ -n "${WILLE_QS_LOG_FILE:-}" ]]; then
        cat -- "$WILLE_QS_LOG_FILE" 2>/dev/null
    else
        command -v qs >/dev/null 2>&1 || return 1
        timeout 5 qs log 2>/dev/null
    fi | sed 's/\x1b\[[0-9;]*m//g'
}

check_shell_log() {
    local log errors=0 line
    log=$(shell_log) || return 0
    [[ -n "$log" ]] || return 0
    checks=$((checks + 1))
    if [[ "$log" =~ built\ against\ Qt\ ([0-9][0-9.]*)\ but\ the\ system\ has\ updated\ to\ Qt\ ([0-9][0-9.]*) ]]; then
        advisory "QUICKSHELL BUILT FOR QT ${BASH_REMATCH[1]}, SYSTEM HAS ${BASH_REMATCH[2]}"
    fi
    while IFS= read -r line; do
        [[ "$line" =~ ^[[:space:]]*ERROR ]] && errors=$((errors + 1))
    done <<<"$log"
    (( errors == 0 )) || advisory "SHELL LOG HAS ${errors} ERRORS (qs log)"
}

# After a forced power-off the kernel flags the FAT filesystem (the EFI partition) as dirty and says
# so at the next boot. The fix is one command, run from a console with the partition unmounted.
# That line stays in this boot's log after the repair, so when the partition can be read the dirty
# flag itself is the judge (FAT32: bit 0 of the byte at 0x41; FAT12/16: the byte at 0x25); when it
# cannot (a disk is root's), the advisory says it comes from the boot log.
fat_dirty_flag() {
    local device="${WILLE_DEV_DIR:-/dev}/$1" offset byte
    [[ "$1" =~ ^[A-Za-z0-9_-]+$ && -r "$device" ]] || return 2
    if [[ "$(dd if="$device" bs=1 skip=82 count=5 2>/dev/null)" == FAT32 ]]; then offset=65; else offset=37; fi
    byte=$(dd if="$device" bs=1 skip="$offset" count=1 2>/dev/null | od -An -tu1 | tr -d ' ')
    [[ "$byte" =~ ^[0-9]+$ ]] || return 2
    (( byte & 1 )) && return 0
    return 1
}

check_unclean_shutdown() {
    local reader="${WILLE_JOURNALCTL:-journalctl}" line dev state
    command -v "$reader" >/dev/null 2>&1 || return 0
    checks=$((checks + 1))
    line=$("$reader" -b -k --no-pager 2>/dev/null | grep -m1 'FAT-fs.*not properly unmounted') || return 0
    dev=$(printf '%s' "$line" | sed -n 's/.*FAT-fs (\([^)]*\)).*/\1/p')
    if [[ -n "$dev" ]]; then
        fat_dirty_flag "$dev"; state=$?
        (( state == 1 )) && return 0
        (( state == 0 )) && { advisory "UNCLEAN SHUTDOWN ${dev} NEEDS FSCK"; return 0; }
    fi
    advisory "UNCLEAN SHUTDOWN ${dev:-FAT} NEEDS FSCK (LOGGED AT BOOT, MAYBE DONE SINCE)"
}

# /boot is written in fstab but nothing is mounted there: the next kernel or UKI update would land
# on the root filesystem and the next boot would not see it.
check_boot_mount() {
    local fstab="${WILLE_FSTAB:-/etc/fstab}" mounts="${WILLE_MOUNTS_FILE:-/proc/mounts}" target
    [[ -r "$fstab" && -r "$mounts" ]] || return 0
    grep -qE '^[^#]*[[:space:]]/boot[[:space:]]' "$fstab" || return 0
    grep -E '^[^#]*[[:space:]]/boot[[:space:]]' "$fstab" | grep -qE '(^|[[:space:],])noauto([[:space:],]|$)' && return 0
    checks=$((checks + 1))
    while read -r _ target _; do
        [[ "$target" == /boot ]] && return 0
    done <"$mounts"
    advisory "BOOT IN FSTAB BUT NOT MOUNTED"
}

# Many boots in a short time: a desktop that cannot be used and is being forced off again and again.
check_boot_loop() {
    local reader="${WILLE_JOURNALCTL:-journalctl}" window="${WILLE_BOOTLOOP_WINDOW:-3600}"
    local limit="${WILLE_BOOTLOOP_LIMIT:-4}" now n=0 line ts
    command -v "$reader" >/dev/null 2>&1 || return 0
    checks=$((checks + 1))
    now=$(date +%s)
    while IFS= read -r line; do
        [[ "$line" =~ ([0-9]{4}-[0-9]{2}-[0-9]{2})\ ([0-9]{2}:[0-9]{2}:[0-9]{2}) ]] || continue
        ts=$(date -d "${BASH_REMATCH[1]} ${BASH_REMATCH[2]}" +%s 2>/dev/null) || continue
        (( now - ts <= window )) && n=$((n + 1))
    done < <("$reader" --list-boots --no-pager 2>/dev/null)
    (( n < limit )) || advisory "${n} BOOTS IN THE LAST $((window / 60)) MIN (wille report)"
}

# Safe mode is a state to know about, not a fault: the shell was left out on purpose.
check_safe_mode() {
    local flag="$state_home/wille/safe-mode" why
    [[ -e "$flag" ]] || return 0
    checks=$((checks + 1))
    why=$(sed -n '1s/^[^ ]* //p' "$flag" 2>/dev/null)
    advisory "SAFE MODE ON${why:+ (${why})}: SUPER + R OR wille safe off"
}

# The login theme installed in the system against the copy the installer kept beside the shell.
# The theme lives outside the home folder and is only replaced by `wille sddm` (or the installer),
# so a login screen can go on running an older version than the desktop.
check_sddm_theme() {
    local ref="${WILLE_SDDM_REF_DIR:-$config_home/wille/sddm-theme}"
    local themes="${WILLE_SDDM_THEMES_DIR:-/usr/share/sddm/themes}/wille"
    local conf="${WILLE_SDDM_CONF_DIR:-/etc/sddm.conf.d}/10-wille.conf" file
    [[ -d "$ref" ]] || return 0
    checks=$((checks + 1))
    if [[ ! -d "$themes" ]]; then
        advisory "SDDM THEME MISSING (wille sddm)"
        return 0
    fi
    for file in "$ref"/*; do
        [[ -f "$file" ]] || continue
        if ! cmp -s -- "$file" "$themes/$(basename -- "$file")"; then
            advisory "SDDM THEME OUTDATED (wille sddm)"
            return 0
        fi
    done
    [[ -r "$conf" ]] || advisory "SDDM THEME NOT SELECTED (wille sddm)"
}

# The NVIDIA driver without kernel mode setting: Wayland compositors need it, and without it the
# session starts with a black screen or a frozen one. Drivers from 560 turn it on by themselves.
check_nvidia_modeset() {
    local sys="${WILLE_SYS_DIR:-/sys}" modeset=""
    [[ -d "$sys/module/nvidia" ]] || return 0
    checks=$((checks + 1))
    [[ -r "$sys/module/nvidia_drm/parameters/modeset" ]] && IFS= read -r modeset <"$sys/module/nvidia_drm/parameters/modeset"
    [[ "$modeset" == Y ]] || advisory "NVIDIA MODESET OFF"
}

# The root filesystem nearly full: a failed update halfway, a desktop that cannot write its state.
check_disk_space() {
    local reader="${WILLE_DF:-df}" max="${WILLE_DISK_MAX_PCT:-90}" min_gb="${WILLE_DISK_MIN_GB:-5}"
    local line pct free_kb
    command -v "$reader" >/dev/null 2>&1 || return 0
    line=$("$reader" -Pk / 2>/dev/null | awk 'NR==2 {print $4, $5}') || return 0
    free_kb=${line%% *}
    pct=${line##* }
    pct=${pct%\%}
    [[ "$free_kb" =~ ^[0-9]+$ && "$pct" =~ ^[0-9]+$ ]] || return 0
    checks=$((checks + 1))
    if (( pct >= max || free_kb < min_gb * 1048576 )); then
        advisory "DISK ALMOST FULL: ${pct}% USED, $((free_kb / 1048576)) GB FREE"
    fi
}

# Little memory and no swap: the kernel kills programs instead of slowing down. Or swap nearly full.
check_swap() {
    local proc="${WILLE_PROC_DIR:-/proc}" key value _ mem_kb="" swap_kb="" free_kb=""
    [[ -r "$proc/meminfo" ]] || return 0
    while read -r key value _; do
        case "$key" in
            MemTotal:) mem_kb=$value ;;
            SwapTotal:) swap_kb=$value ;;
            SwapFree:) free_kb=$value ;;
        esac
    done <"$proc/meminfo"
    [[ "$mem_kb" =~ ^[0-9]+$ && "$swap_kb" =~ ^[0-9]+$ && "$free_kb" =~ ^[0-9]+$ ]] || return 0
    checks=$((checks + 1))
    if (( swap_kb == 0 )); then
        (( mem_kb < 8 * 1048576 )) && advisory "NO SWAP WITH $(( (mem_kb + 524288) / 1048576 )) GB OF MEMORY"
    elif (( (swap_kb - free_kb) * 100 / swap_kb >= 90 )); then
        advisory "SWAP ALMOST FULL: $(( (swap_kb - free_kb) * 100 / swap_kb ))% USED"
    fi
    return 0
}

# Packages installed as dependencies that nothing needs any more. Not a fault, but they pile up.
check_orphans() {
    local reader="${WILLE_PACMAN:-pacman}" limit="${WILLE_ORPHAN_LIMIT:-15}" n
    command -v "$reader" >/dev/null 2>&1 || return 0
    checks=$((checks + 1))
    n=$("$reader" -Qdtq 2>/dev/null | grep -c .) || n=0
    (( n < limit )) || advisory "${n} ORPHAN PACKAGES"
}

# A mirror list nobody refreshed for months: slow downloads, or mirrors that no longer exist.
check_mirrors() {
    local list="${WILLE_MIRRORLIST:-/etc/pacman.d/mirrorlist}" days="${WILLE_MIRROR_DAYS:-180}" age
    [[ -r "$list" ]] || return 0
    checks=$((checks + 1))
    age=$(( ( $(date +%s) - $(stat -c %Y -- "$list" 2>/dev/null || echo "$(date +%s)") ) / 86400 ))
    (( age < days )) || advisory "MIRROR LIST ${age} DAYS OLD"
}

# A clock that nobody keeps right: a few minutes of drift and HTTPS, updates and logins fail.
check_clock() {
    local reader="${WILLE_TIMEDATECTL:-timedatectl}" ntp
    command -v "$reader" >/dev/null 2>&1 || return 0
    ntp=$("$reader" show -p NTP --value 2>/dev/null) || return 0
    [[ "$ntp" == yes || "$ntp" == no ]] || return 0
    checks=$((checks + 1))
    [[ "$ntp" == yes ]] || advisory "CLOCK NOT SET BY THE NETWORK"
}

# The processor's microcode fixes: without the package, the security fixes of the maker never load.
check_microcode() {
    local proc="${WILLE_PROC_DIR:-/proc}" reader="${WILLE_PACMAN:-pacman}" vendor package
    [[ -r "$proc/cpuinfo" ]] || return 0
    command -v "$reader" >/dev/null 2>&1 || return 0
    grep -qw hypervisor "$proc/cpuinfo" && return 0          # a virtual machine gets it from its host
    vendor=$(sed -n 's/^vendor_id[[:space:]]*:[[:space:]]*//p' "$proc/cpuinfo" | head -n 1)
    case "$vendor" in
        GenuineIntel) package=intel-ucode ;;
        AuthenticAMD) package=amd-ucode ;;
        *) return 0 ;;
    esac
    checks=$((checks + 1))
    "$reader" -Q "$package" >/dev/null 2>&1 || advisory "NO CPU MICROCODE (${package})"
}

# An NVIDIA card running on the open driver (nouveau) or on nothing: slow, and a black screen in games.
check_nvidia_driver() {
    local sys="${WILLE_SYS_DIR:-/sys}" reader="${WILLE_LSPCI:-lspci}"
    command -v "$reader" >/dev/null 2>&1 || return 0
    "$reader" -nn 2>/dev/null | grep -Ei 'vga compatible|3d controller' | grep -q '\[10de:' || return 0
    checks=$((checks + 1))
    [[ -d "$sys/module/nvidia" ]] || advisory "NVIDIA CARD WITHOUT ITS DRIVER"
}

record() {
    local boot_id="" item
    [[ -r "$boot_id_file" ]] && IFS= read -r boot_id <"$boot_id_file"
    mkdir -p -- "$(dirname -- "$health_file")" 2>/dev/null || return 0
    {
        printf 'boot=%s\n' "$boot_id"
        for item in "${alerts[@]}"; do printf 'alert\t%s\n' "$item"; done
        for item in "${advisories[@]}"; do printf 'advisory\t%s\n' "$item"; done
    } >"$health_file.tmp" 2>/dev/null && mv -f -- "$health_file.tmp" "$health_file" 2>/dev/null
}

say() {
    # Level, title, body. The notification precedence is the one the shell uses.
    local urgency="$1" body="$2"
    command -v notify-send >/dev/null 2>&1 || return 0
    notify-send -u "$urgency" -a Wille "HEALTH CHECK" "$body" >/dev/null 2>&1 || true
}

run() {
    check_shell
    check_program "WAYBAR" waybar alert
    check_program "IDLE DAEMON" hypridle alert
    check_program "AUTOMOUNT" udiskie advisory
    check_program "WALLPAPER DAEMON" awww-daemon advisory
    check_polkit
    check_login
    check_keyboard
    check_lock
    check_degraded
    check_commands
    check_shell_log
    check_unclean_shutdown
    check_boot_mount
    check_boot_loop
    check_safe_mode
    check_sddm_theme
    check_nvidia_modeset
    check_disk_space
    check_swap
    check_orphans
    check_mirrors
    check_clock
    check_microcode
    check_nvidia_driver
    record

    local log="$script_dir/wille-log.sh" item summary=""
    if (( ${#alerts[@]} + ${#advisories[@]} == 0 )); then
        "$log" ROUTINE HEALTH "${checks} checks nominal" 2>/dev/null || true
        return 0
    fi
    for item in "${alerts[@]}"; do
        "$log" FLASH HEALTH "ALERT ${item}" 2>/dev/null || true
        summary+="${item}; "
    done
    for item in "${advisories[@]}"; do
        "$log" PRIORITY HEALTH "ADVISORY ${item}" 2>/dev/null || true
        summary+="${item}; "
    done
    summary=${summary%; }
    if (( ${#alerts[@]} > 0 )); then say critical "$summary"; else say normal "$summary"; fi
}

case "${1:---run}" in
    --run) run ;;
    --status)
        if [[ -r "$health_file" ]]; then grep -v '^boot=' "$health_file" || echo "nominal"; else echo "no check yet"; fi
        ;;
    *) printf 'usage: wille-health.sh [--run | --status]\n' >&2; exit 2 ;;
esac
exit 0
