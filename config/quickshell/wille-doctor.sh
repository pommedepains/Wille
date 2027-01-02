#!/usr/bin/env bash
# Wille doctor: what the health check found, and what can be done about it.
#
#   wille-doctor.sh               check now, then list every finding with the fix that goes with it
#   wille-doctor.sh --fix         the same, then offer each fix one at a time (y/N)
#   wille-doctor.sh --fix --yes   apply every fix without asking (nothing here is destructive)
#
# Only repairs that are safe are offered: starting a daemon that stopped, clearing a remembered
# failure, selecting the login theme, installing a missing package, restoring a layout. A finding
# with no safe repair (a disk to check, files missing from the install) is listed as MANUAL with
# what to do. Everything done goes to the logbook, and a last health check shows the result.
#
# Environment (tests): WILLE_DOCTOR_NO_RUN=1 (read the findings already recorded, do not check
# first), WILLE_HEALTH_FILE, WILLE_COMMANDS_FILE; programs are found through PATH.
set -u

here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P) || exit 1
config_home="${XDG_CONFIG_HOME:-$HOME/.config}"
state_home="${XDG_STATE_HOME:-$HOME/.local/state}"
health_file="${WILLE_HEALTH_FILE:-$state_home/wille/health}"
commands_file="${WILLE_COMMANDS_FILE:-$config_home/quickshell/commands.txt}"
log="$here/wille-log.sh"

fix=false
yes=false
for argument in "$@"; do
    case "$argument" in
        --fix) fix=true ;;
        --yes) yes=true ;;
        -h|--help) sed -n '2,15p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) printf 'usage: wille-doctor.sh [--fix [--yes]]\n' >&2; exit 2 ;;
    esac
done

detached() { nohup setsid "$@" >/dev/null 2>&1 & }

# The package that brings a program, from the list the installer deployed.
package_of() {
    local program package
    [[ -r "$commands_file" ]] || return 1
    while IFS='|' read -r program package _; do
        program=${program//[[:space:]]/}
        [[ "$program" == "$1" ]] || continue
        printf '%s' "${package//[[:space:]]/}"
        return 0
    done <"$commands_file"
    return 1
}

# fix_for FINDING sets fix_text (what it does) and fix_cmd (the command), or leaves fix_cmd empty
# and puts what to do by hand in fix_text.
fix_text=''
fix_cmd=()
fix_for() {
    local item="$1" name stored packages=() word
    fix_text=''
    fix_cmd=()
    case "$item" in
        "WAYBAR NOT RUNNING")           fix_text="start Waybar"; fix_cmd=(detached "$here/scripts/wille-waybar.sh" --start) ;;
        "IDLE DAEMON NOT RUNNING")      fix_text="start the idle daemon"; fix_cmd=(detached "$here/wille-idle.sh" --start) ;;
        "AUTOMOUNT NOT RUNNING")        fix_text="start udiskie"; fix_cmd=(detached udiskie) ;;
        "WALLPAPER DAEMON NOT RUNNING") fix_text="start awww-daemon"; fix_cmd=(detached awww-daemon) ;;
        "POLKIT AGENT NOT RUNNING")     fix_text="start a polkit agent"; fix_cmd=("$here/polkit-agent.sh" --start) ;;
        "DESKTOP SHELL NOT RUNNING")    fix_text="restart the desktop shell"; fix_cmd=("$here/restart.sh") ;;
        "SAFE MODE ON"*)                fix_text="leave safe mode (the whole shell again)"; fix_cmd=("$here/wille.sh" safe off) ;;
        "DEGRADED MODE "*)
            name=${item#DEGRADED MODE }
            fix_text="forget the failure of ${name} and try it again"
            fix_cmd=("$here/wille-degrade.sh" --clear "$name") ;;
        "SDDM THEME "*)                 fix_text="install the login theme of this Wille (asks for your password)"; fix_cmd=("$here/wille.sh" sddm) ;;
        "SDDM NOT ENABLED")             fix_text="enable the login screen"; fix_cmd=(sudo systemctl enable sddm.service) ;;
        "BOOT TARGET "*)                fix_text="boot to the graphical target"; fix_cmd=(sudo systemctl set-default graphical.target) ;;
        "KEYBOARD "*" NOT "*)
            stored=${item##* NOT }
            if [[ "$stored" == us || "$stored" == fr ]]; then
                fix_text="set the keyboard back to ${stored}"
                fix_cmd=("$here/wille-keyboard.sh" --set "$stored")
            fi ;;
        "MISSING PROGRAM "*)
            name=${item#MISSING PROGRAM }
            if stored=$(package_of "$name") && [[ "$stored" =~ ^[a-z0-9@_+][a-z0-9@._+-]*$ ]]; then
                fix_text="install ${stored} (asks for your password)"
                fix_cmd=(sudo pacman -S --needed --noconfirm -- "$stored")
            else
                fix_text="install the package that brings ${name}"
            fi ;;
        "OPTIONAL PROGRAMS MISSING "*)
            for word in ${item#OPTIONAL PROGRAMS MISSING }; do
                [[ "$word" =~ ^\(([a-z0-9@_+][a-z0-9@._+-]*)\),?$ ]] && packages+=("${BASH_REMATCH[1]}")
            done
            if (( ${#packages[@]} > 0 )); then
                fix_text="install ${packages[*]} (asks for your password)"
                fix_cmd=(sudo pacman -S --needed --noconfirm -- "${packages[@]}")
            fi ;;
        "UNCLEAN SHUTDOWN "*)           fix_text="unmount that partition and run fsck.fat -a on it: not done for you, a mounted disk must not be checked. If you did it already, this line is the boot log and goes away at the next boot" ;;
        "BOOT IN FSTAB BUT NOT MOUNTED") fix_text="mount /boot (asks for your password)"; fix_cmd=(sudo mount /boot) ;;
        "NVIDIA MODESET OFF")           fix_text="add nvidia_drm.modeset=1 to the kernel command line (nvidia, nvidia_modeset, nvidia_uvm and nvidia_drm to the initramfs modules too), rebuild the initramfs and restart: it is the bootloader, so not done for you" ;;
        "DISK ALMOST FULL"*)
            if command -v paccache >/dev/null 2>&1; then
                fix_text="drop old package versions from the cache, keeping the last three (asks for your password)"
                fix_cmd=(sudo paccache -r)
            else
                fix_text="free space by hand: sudo pacman -Sc, wille snapshots (old ones can be deleted), du -xh / --max-depth=2 | sort -h | tail"
            fi ;;
        "NO SWAP WITH "*|"SWAP ALMOST FULL"*) fix_text="add a swap file or enable zram (pacman -S zram-generator): not done for you, it depends on your disk layout" ;;
        *" ORPHAN PACKAGES")            fix_text="read the list with pacman -Qdtq, then remove what you do not want with sudo pacman -Rns \$(pacman -Qdtq): not done for you, one of them may be something you use" ;;
        "MIRROR LIST "*)
            if command -v reflector >/dev/null 2>&1; then
                fix_text="rank the fastest https mirrors again and save them (asks for your password, needs the network)"
                fix_cmd=(sudo reflector --latest 20 --protocol https --sort rate --save /etc/pacman.d/mirrorlist)
            else
                fix_text="install reflector (sudo pacman -S reflector) and run it, or edit /etc/pacman.d/mirrorlist by hand"
            fi ;;
        "CLOCK NOT SET BY THE NETWORK")
            fix_text="turn on network time (asks for your password)"
            fix_cmd=(sudo timedatectl set-ntp true) ;;
        "NO CPU MICROCODE ("*)
            package=${item#*(}; package=${package%)}
            fix_text="install ${package} (asks for your password). With GRUB, then run grub-mkconfig -o /boot/grub/grub.cfg; systemd-boot with mkinitcpio needs nothing more"
            fix_cmd=(sudo pacman -S --needed --noconfirm "$package") ;;
        "NVIDIA CARD WITHOUT ITS DRIVER")  fix_text="GeForce GTX 16 series, RTX and newer: sudo pacman -S nvidia-open nvidia-utils (another kernel than linux: nvidia-open-dkms and its headers), then restart. Older cards need the AUR. Not done for you: a wrong driver leaves a black screen" ;;
        "LOCK ASSETS MISSING"|"LOCK PAM SERVICE MISSING") fix_text="install Wille again (wille upgrade): files of the lock are missing" ;;
        *)                              fix_text="no safe repair: see wille report" ;;
    esac
}

confirm() {
    $yes && return 0
    local answer
    read -r -p "  apply it? [y/N] " answer || return 1
    [[ "$answer" == [yY]* ]]
}

[[ -n "${WILLE_DOCTOR_NO_RUN:-}" ]] || "$here/wille-health.sh" --run

findings=()
if [[ -r "$health_file" ]]; then
    while IFS=$'\t' read -r level item; do
        [[ "$level" == alert || "$level" == advisory ]] && findings+=("${level}"$'\t'"${item}")
    done <"$health_file"
fi

if (( ${#findings[@]} == 0 )); then
    echo "DOCTOR: nothing to repair, the last check was nominal"
    exit 0
fi

fixed=0
manual=0
declined=0
printf 'DOCTOR: %d finding(s)\n' "${#findings[@]}"
for entry in "${findings[@]}"; do
    level=${entry%%$'\t'*}
    item=${entry#*$'\t'}
    fix_for "$item"
    if (( ${#fix_cmd[@]} == 0 )); then
        manual=$((manual + 1))
        printf '\n[MANUAL] %s %s\n  %s\n' "${level^^}" "$item" "$fix_text"
        continue
    fi
    printf '\n[FIX]    %s %s\n  %s\n' "${level^^}" "$item" "$fix_text"
    $fix || continue
    if confirm; then
        if "${fix_cmd[@]}"; then
            fixed=$((fixed + 1))
            "$log" ROUTINE DOCTOR "FIXED ${item}" >/dev/null 2>&1 || true
        else
            printf '  it did not work: wille report has the details\n'
            "$log" PRIORITY DOCTOR "FIX FAILED ${item}" >/dev/null 2>&1 || true
        fi
    else
        declined=$((declined + 1))
    fi
done

if $fix; then
    printf '\nDOCTOR: %d repaired, %d declined, %d by hand\n' "$fixed" "$declined" "$manual"
    if (( fixed > 0 )) && [[ -z "${WILLE_DOCTOR_NO_RUN:-}" ]]; then
        sleep 2
        "$here/wille-health.sh" --run
        "$here/wille-health.sh" --status
    fi
else
    printf '\nDOCTOR: wille doctor --fix applies these one at a time\n'
fi
exit 0
