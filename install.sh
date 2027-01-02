#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════════
#   Wille installer — Hyprland + Quickshell + Waybar rice
#   Usage: bash <(curl -fsSL https://raw.githubusercontent.com/pommedepains/Wille/main/install.sh)
# ═══════════════════════════════════════════════════════════════════
set -euo pipefail

# ─── Configuration ──────────────────────────────────────────────────
# Run from a local checkout (a git clone or an unpacked archive), install that
# folder exactly as it is on disk, uncommitted edits included. Piped from curl
# there is no checkout, so the published repository is cloned instead; set
# WILLE_REPO_URL to install from a fork.
_wille_script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]:-$0}")" 2>/dev/null && pwd -P || true)
LOCAL_SOURCE=""
if [[ -z "${WILLE_REPO_URL:-}" && -n "$_wille_script_dir" \
    && -f "$_wille_script_dir/config/hypr/hyprland.lua" \
    && -d "$_wille_script_dir/packages" ]]; then
    LOCAL_SOURCE="$_wille_script_dir"
fi
readonly LOCAL_SOURCE
readonly REPO_URL="${WILLE_REPO_URL:-https://github.com/pommedepains/Wille.git}"
readonly REPO_BRANCH="${WILLE_BRANCH:-main}"
# A name nobody can guess, created private (mode 700) by clone_repo: a predictable name in a shared
# /tmp would let another account plant files in the copy that is about to be installed.
readonly CLONE_DIR="${TMPDIR:-/tmp}/Wille-install-$$-${RANDOM}${RANDOM}${RANDOM}"
readonly MIN_HYPRLAND_VERSION="0.55.2"
BACKUP_DIR="$HOME/.config-backup-$(date +%Y%m%d-%H%M%S)"
readonly BACKUP_DIR
readonly CONFIG_HOME="${XDG_CONFIG_HOME:-$HOME/.config}"

# Files that must NEVER be overwritten by re-running the installer.
# Relative to $CONFIG_HOME.
readonly PRESERVED_FILES=(
    "hypr/user.lua"
    # Retained only as migration input. Native Lua does not load this file, but
    # an upgrade must never destroy a user's legacy machine-specific settings.
    "hypr/user.conf"
    "quickshell/settings/Settings.qml"
)

# Add support for flags
PINNED_MODE=false
UPGRADE_SYSTEM=false        # pacman -Syu before the packages (latest mode, asked)
OPEN_PHONE_PORTS=false      # KDE Connect ports in an active firewall (asked)
FIREWALL_KIND=""
VM_GL_TWEAKS=false          # Mesa llvmpipe + software libgl for Quickshell/Kitty (VirtualBox and similar).
BOOT_WALLPAPER_VM=false     # Lua start callback applies the first wallpaper in VM mode

[[ "${WILLE_VM:-}" == "1" || "${WILLE_VM:-}" == "yes" ]] && VM_GL_TWEAKS=true

ROLLBACK_MODE=false
TEST_RESTORE_MODE=false
TEST_RESTORE_DIR=""
ASSUME_YES=false
DRY_RUN=false               # --dry-run: say what would happen, change nothing
SNAPSHOT_TOOL=""            # snapper or timeshift, when one is set up (offered)
TAKE_SNAPSHOT=false
SETTINGS_FRESH=false       # this run created wille.conf: a new computer, or a first install
REC_SAFE_SESSION=""           # the login-screen entry "Wille (safe mode)" written by the installer
REC_NVIDIA_CONF=""           # the modprobe file the installer wrote for the NVIDIA driver (for --rollback)
NEEDS_REBOOT=false         # a driver was installed: the computer must restart before the desktop

while (( $# > 0 )); do
    arg="$1"; shift
    case "$arg" in
        --pinned) PINNED_MODE=true ;;
        --latest) PINNED_MODE=false ;;
        --vm)     VM_GL_TWEAKS=true ;;
        --rollback) ROLLBACK_MODE=true ;;
        --yes|-y) ASSUME_YES=true ;;
        --dry-run) DRY_RUN=true ;;
        --test-restore)
            TEST_RESTORE_MODE=true
            if (( $# > 0 )) && [[ "$1" != -* ]]; then TEST_RESTORE_DIR="$1"; shift; fi
            ;;
        --help|-h)
            cat <<EOF
Usage: install.sh [options]

  --latest   Install latest versions of all packages (default).
  --pinned   Install exact versions tested by the maintainer.
             Requires packages/pinned-pacman.txt.
  --yes, -y  Ask nothing: every question gets its recommended answer (the NVIDIA driver is
             never installed this way). Without it the first question offers the same.
  --vm       VirtualBox / weak GPU: configure Quickshell + Kitty to use software OpenGL
             (llvmpipe), optional boot wallpaper. Or set env WILLE_VM=1. A virtual
             machine is detected by itself, so this is rarely needed.

  --dry-run  Show what an installation would install, replace and change,
             then stop. Nothing is installed, copied or asked of sudo.

  --rollback          Undo the last installation: put the backed-up configs back
                      (the current ones are moved aside, never deleted), remove the
                      SDDM theme, and restore the boot target and login manager that
                      were set before. Packages stay installed. Asks first; --yes skips.
  --test-restore [DIR]
                      Check that the backup could be restored (default: the backup of
                      the last installation). Changes nothing.

  Also: WILLE_VM=1 same effect as --vm for non-interactive installs.
EOF
            exit 0
            ;;
        *)
            printf 'Unknown option: %s\nRun install.sh --help for usage.\n' "$arg" >&2
            exit 2
            ;;
    esac
done

# Folders managed by this installer (touched in $CONFIG_HOME)
readonly MANAGED_DIRS=(hypr quickshell waybar kitty fastfetch btop)

# What this run changed, so that --rollback can undo exactly that.
readonly STATE_DIR="${XDG_STATE_HOME:-$HOME/.local/state}/wille"
REC_BACKED_UP=()          # managed folders moved into the backup
REC_FRESH=()              # managed folders that did not exist before
REC_DISABLED_DMS=()       # login managers this run turned off
REC_PROFILES=()           # "path|backup name" of login profiles edited
REC_PREV_TARGET=""        # boot target before the run
REC_SDDM_WAS_ENABLED=""   # yes/no, before the run
REC_SDDM_THEME=no
REC_BASHRC=no

# Temp dir used to stash preserved user files during install
PRESERVED_STASH=""
LEGACY_USER_CONF_ACTIVE=false

# ─── Colors & logging ───────────────────────────────────────────────
if [[ -t 1 ]]; then
    C_RED=$'\033[0;31m';   C_GREEN=$'\033[0;32m'
    C_YELLOW=$'\033[0;33m'; C_BLUE=$'\033[0;34m'
    C_BOLD=$'\033[1m';     C_RESET=$'\033[0m'
else
    C_RED='';C_GREEN='';C_YELLOW='';C_BLUE='';C_BOLD='';C_RESET=''
fi
log()   { printf "%s[*]%s %s\n" "$C_BLUE"   "$C_RESET" "$*"; }
ok()    { printf "%s[✓]%s %s\n" "$C_GREEN"  "$C_RESET" "$*"; }
warn()  { printf "%s[!]%s %s\n" "$C_YELLOW" "$C_RESET" "$*"; }
err()   { printf "%s[✗]%s %s\n" "$C_RED"    "$C_RESET" "$*" >&2; }
fatal() { err "$*"; exit 1; }

# Answered by itself with its default when --yes was given, or when "recommended choices" was
# accepted at the first question.
TAKE_DEFAULTS=false
ask_yn() {
    local prompt="$1" default="${2:-n}" reply hint="[y/N]"
    [[ "$default" == "y" ]] && hint="[Y/n]"
    if $ASSUME_YES || $TAKE_DEFAULTS; then
        printf '%s[?]%s %s %s %s\n' "$C_YELLOW" "$C_RESET" "$prompt" "$hint" "$default"
        [[ "$default" == "y" ]]
        return
    fi
    while true; do
        read -rp "$(printf '%s[?]%s %s %s ' "$C_YELLOW" "$C_RESET" "$prompt" "$hint")" reply
        reply="${reply:-$default}"
        case "${reply,,}" in
            y|yes) return 0 ;;
            n|no)  return 1 ;;
            *) warn "Please answer y or n." ;;
        esac
    done
}

cleanup() {
    [[ -d "$CLONE_DIR" ]] && rm -rf "$CLONE_DIR"
    [[ -n "$PRESERVED_STASH" && -d "$PRESERVED_STASH" ]] && rm -rf "$PRESERVED_STASH"
    return 0
}
trap cleanup EXIT

# ─── Pre-flight ─────────────────────────────────────────────────────
preflight() {
    log "Running pre-flight checks…"
    [[ $EUID -ne 0 ]] || fatal "Do not run this script as root. Run as your normal user; sudo will be invoked when needed."
    command -v pacman >/dev/null || fatal "pacman not found — this script is for Arch Linux only."
    command -v sudo   >/dev/null || fatal "sudo is required."
    command -v curl   >/dev/null || fatal "curl is required for connectivity checks and remote installation."
    command -v realpath >/dev/null || fatal "GNU realpath is required for safe symlink preservation."
    if ! realpath --canonicalize-missing --no-symlinks -- / >/dev/null 2>&1 \
        || ! realpath --canonicalize-existing -- / >/dev/null 2>&1; then
        fatal "GNU realpath with --canonicalize-missing, --no-symlinks, and --canonicalize-existing support is required for safe symlink preservation."
    fi
    log "Asking for sudo password upfront…"
    sudo -v || fatal "sudo authentication failed."
    # Keep sudo alive in background
    while true; do sudo -n true; sleep 60; kill -0 $$ 2>/dev/null || exit; done 2>/dev/null &
    log "Checking internet connectivity…"
    # Any HTTP answer proves the connection works; only a transport failure
    # counts. A strict check (-f on HEAD) failed on a healthy network whenever a
    # site answered 403/429 to curl, so try several hosts before giving up.
    local host reached=false
    for host in archlinux.org geo.mirror.pkgbuild.com github.com; do
        if curl -sS -o /dev/null --connect-timeout 5 --max-time 10 "https://$host/" 2>/dev/null; then
            reached=true
            break
        fi
    done
    $reached || fatal "No internet: could not reach archlinux.org, geo.mirror.pkgbuild.com or github.com."
    if [[ -n "${HYPRLAND_INSTANCE_SIGNATURE:-}" ]]; then
        warn "You are running this from inside Hyprland. You will need to log out / restart your session at the end."
    fi
    preflight_system
    ok "All checks passed."
}

# What a bare Arch install often lacks, found before anything is changed rather than half way:
# another pacman running, too little room, a clock that is wrong (HTTPS then fails), or another
# network manager that NetworkManager would fight with.
preflight_system() {
    local lock="${WILLE_PACMAN_LOCK:-/var/lib/pacman/db.lck}" reader="${WILLE_DF:-df}" free_kb
    local min_gb="${WILLE_MIN_FREE_GB:-5}" clock="${WILLE_TIMEDATECTL:-timedatectl}"
    if [[ -e "$lock" ]] && pgrep -x pacman >/dev/null 2>&1; then
        fatal "Another pacman is running. Wait for it to finish, then run this again."
    elif [[ -e "$lock" ]]; then
        warn "A stale pacman lock ($lock) is there and no pacman is running; remove it with: sudo rm $lock"
    fi
    if command -v "$reader" >/dev/null 2>&1; then
        free_kb=$("$reader" -Pk / 2>/dev/null | awk 'NR==2 {print $4}')
        if [[ "$free_kb" =~ ^[0-9]+$ ]] && (( free_kb < min_gb * 1048576 )); then
            fatal "Only $((free_kb / 1048576)) GB are free on /; the install needs about ${min_gb} GB. Free some room first (sudo pacman -Sc)."
        fi
    fi
    if command -v "$clock" >/dev/null 2>&1 && [[ "$("$clock" show -p NTPSynchronized --value 2>/dev/null)" == no ]]; then
        warn "The clock is not synchronised; downloads can fail with certificate errors. Fix it with: sudo timedatectl set-ntp true"
    fi
    return 0
}

# True when another program already manages the network: NetworkManager would take the
# connection away from it in the middle of the install.
other_network_manager() {
    local unit
    for unit in systemd-networkd.service dhcpcd.service iwd.service connman.service wpa_supplicant.service netctl.service; do
        systemctl is-enabled --quiet "$unit" 2>/dev/null && { printf '%s' "$unit"; return 0; }
    done
    return 1
}

# ─── Snapshot ───────────────────────────────────────────────────────
# A snapshot of the system before the first change. Only a tool that is already set up is
# used (snapper with a root config, or timeshift); none is ever installed or configured here.
detect_snapshot_tool() {
    if command -v snapper >/dev/null 2>&1 && snapper list-configs 2>/dev/null | grep -qE '^root[[:space:]]'; then
        printf 'snapper\n'
    elif command -v timeshift >/dev/null 2>&1; then
        printf 'timeshift\n'
    else
        return 1
    fi
}

take_snapshot() {
    log "Taking a snapshot with $SNAPSHOT_TOOL (needs sudo)…"
    local taken=false
    case "$SNAPSHOT_TOOL" in
        snapper)   sudo snapper -c root create --description "Before Wille install" && taken=true ;;
        timeshift) sudo timeshift --create --comments "Before Wille install" --tags O && taken=true ;;
    esac
    if $taken; then
        ok "Snapshot taken: \"Before Wille install\"."
        return 0
    fi
    warn "The snapshot failed."
    ask_yn "Install without it?" n || fatal "Stopped before changing anything."
}

# ─── Dry run ────────────────────────────────────────────────────────
# What an installation would do, from the same lists the installer uses. Reads the system, writes nothing
# (the checkout it reads is a temporary copy, removed on exit) and never calls sudo.
dry_run_report() {
    log "Dry run: nothing will be installed, copied or changed."
    clone_repo
    local list="$CLONE_DIR/packages/pacman.txt" package
    require_manifest "$list"
    local all=() missing=()
    mapfile -t all < <(grep -vE '^\s*(#|$)' "$list")
    if command -v pacman >/dev/null 2>&1; then
        for package in "${all[@]}"; do
            pacman -T "$package" >/dev/null 2>&1 || missing+=("$package")
        done
    else
        warn "pacman not found: this is not an Arch system, every package counts as missing."
        missing=("${all[@]}")
    fi
    echo
    printf '%sPackages%s  %d listed, %d already installed, %d to install\n' \
        "$C_BOLD" "$C_RESET" "${#all[@]}" "$(( ${#all[@]} - ${#missing[@]} ))" "${#missing[@]}"
    (( ${#missing[@]} == 0 )) || printf '  + %s\n' "${missing[@]}"
    if $PINNED_MODE; then
        echo "  pinned mode: exact versions from packages/pinned-pacman.txt"
    else
        echo "  latest mode: the system is updated first (pacman -Syu) if you accept"
    fi

    local program pkg need absent=()
    if [[ -r "$CLONE_DIR/packages/commands.txt" ]]; then
        while IFS='|' read -r program pkg need; do
            program=${program//[[:space:]]/}; pkg=${pkg//[[:space:]]/}; need=${need//[[:space:]]/}
            [[ -z "$program" || "$program" == \#* ]] && continue
            command -v "$program" >/dev/null 2>&1 || absent+=("$program ($pkg, ${need:-optional})")
        done < <(grep -vE '^\s*(#|$)' "$CLONE_DIR/packages/commands.txt")
    fi
    printf '%sPrograms%s  %d not found on this machine\n' "$C_BOLD" "$C_RESET" "${#absent[@]}"
    (( ${#absent[@]} == 0 )) || printf '  - %s\n' "${absent[@]}"
    if [[ -r "${XDG_DATA_HOME:-$HOME/.local/share}/blesh/.wille-pin" ]]; then
        printf '%sSuggestions%s  ble.sh is installed (terminal command suggestions)\n' "$C_BOLD" "$C_RESET"
    else
        printf '%sSuggestions%s  ble.sh %s would be built for the terminal (needs git, make, gawk and the network)\n' \
            "$C_BOLD" "$C_RESET" "${BLESH_COMMIT:0:7}"
    fi

    echo
    printf '%sConfiguration%s  in %s (the old copy goes to %s)\n' "$C_BOLD" "$C_RESET" "$CONFIG_HOME" "$BACKUP_DIR"
    local dir
    for dir in "${MANAGED_DIRS[@]}"; do
        if [[ -e "$CONFIG_HOME/$dir" || -L "$CONFIG_HOME/$dir" ]]; then
            printf '  replaced  %s\n' "$dir"
        else
            printf '  created   %s\n' "$dir"
        fi
    done
    for dir in "${PRESERVED_FILES[@]}"; do
        [[ -e "$CONFIG_HOME/$dir" ]] && printf '  kept      %s (yours, never overwritten)\n' "$dir"
    done

    echo
    printf '%sSystem%s  what you can accept or decline when you install\n' "$C_BOLD" "$C_RESET"
    echo "  - services: NetworkManager, pipewire"
    if [[ -r "$CLONE_DIR/packages/apps.txt" ]]; then
        local apps_wanted
        apps_wanted=$(grep -vE '^\s*(#|$)' "$CLONE_DIR/packages/apps.txt" | cut -d'|' -f1 | tr -d ' ' | tr '\n' ' ')
        echo "  - everyday applications: ${apps_wanted% } (a browser only if none is installed)"
    fi
    if command -v lspci >/dev/null 2>&1; then
        echo "  - graphics drivers for: $(gpu_vendors | tr '\n' ' ')(NVIDIA only if you ask for it)"
    fi
    echo "  - SDDM as the only login screen, starting Hyprland (sudo)"
    # No sudo here, so which firewall is active cannot be asked: say it is looked at when installing.
    if command -v ufw >/dev/null 2>&1 || command -v firewall-cmd >/dev/null 2>&1; then
        echo "  - KDE Connect ports in the firewall, if one is active (asked when you install)"
    fi
    local tool
    if tool=$(detect_snapshot_tool); then
        echo "  - a snapshot first, with $tool"
    else
        echo "  - no snapshot: neither snapper (root config) nor timeshift is set up"
    fi
    echo
    ok "Nothing was changed. Run the installer without --dry-run to install."
}

# ─── User prompts ───────────────────────────────────────────────────
collect_choices() {
    echo
    if ! $ASSUME_YES; then
        log "One question: the recommended choices install everything with sensible answers."
        if ask_yn "Install with the recommended choices (you can change anything later)? Answer n to choose item by item." y; then
            TAKE_DEFAULTS=true
        fi
    fi
    $ASSUME_YES || $TAKE_DEFAULTS || log "I'll ask a few questions before starting."
    echo
    BACKUP_OLD=true;          ask_yn "Backup existing configs to $BACKUP_DIR?" y || BACKUP_OLD=false
    if SNAPSHOT_TOOL=$(detect_snapshot_tool); then
        TAKE_SNAPSHOT=true
        ask_yn "Take a system snapshot first with $SNAPSHOT_TOOL, so the whole install can be undone?" y || TAKE_SNAPSHOT=false
    else
        SNAPSHOT_TOOL=""
    fi
    INSTALL_WALLPAPERS=true;  ask_yn "Install default wallpapers to ~/Pictures/wallpapers?" y || INSTALL_WALLPAPERS=false
    INSTALL_BASHRC=true;      ask_yn "Install Wille .bashrc (welcome banner + Wille prompt)?" y || INSTALL_BASHRC=false
    INSTALL_NAUTILUS=true;    ask_yn "Install Nautilus and its matching file-dialog theme (builds a small GTK module)?" y || INSTALL_NAUTILUS=false
    INSTALL_APPS=true;        ask_yn "Install the everyday applications (web browser, picture viewer, PDF reader, archives: packages/apps.txt)?" y || INSTALL_APPS=false
    INSTALL_GPU=true;         ask_yn "Install the graphics drivers this computer needs (Mesa for AMD and Intel; NVIDIA is asked separately)?" y || INSTALL_GPU=false
    ENABLE_SERVICES=true;     ask_yn "Enable system services (NetworkManager, pipewire)?" y || ENABLE_SERVICES=false
    if ! $PINNED_MODE; then
        UPGRADE_SYSTEM=true
        ask_yn "Update the system first (pacman -Syu)? Recommended: installing on an old package database fails with 404 errors." y || UPGRADE_SYSTEM=false
    fi
    if detect_firewall; then
        OPEN_PHONE_PORTS=true
        ask_yn "A firewall ($FIREWALL_KIND) is active. Open the KDE Connect ports (1714-1764, local network) for the phone link?" y || OPEN_PHONE_PORTS=false
    fi
    INSTALL_SDDM_THEME=true
    ask_yn "Make SDDM (Wille theme) the only login screen, starting Hyprland and nothing else (needs sudo)?" y || INSTALL_SDDM_THEME=false

    if $VM_GL_TWEAKS; then
        log "VirtualBox / software-GL mode enabled (--vm or WILLE_VM=1)."
    elif virtual_machine; then
        VM_GL_TWEAKS=true
        log "This is a virtual machine ($(systemd-detect-virt 2>/dev/null)): software OpenGL is applied for Quickshell and Kitty."
    elif ask_yn "VirtualBox or limited GPU? Apply software OpenGL for Quickshell + Kitty (fixes many VM crashes)" n; then
        VM_GL_TWEAKS=true
    fi
    if $VM_GL_TWEAKS && $INSTALL_WALLPAPERS; then
        BOOT_WALLPAPER_VM=false
        ask_yn "Apply the first bundled wallpaper automatically at each Hyprland login (awww)?" y && BOOT_WALLPAPER_VM=true || true
    fi
    echo
}

# True inside a virtual machine (systemd-detect-virt --vm), so nobody has to say so.
virtual_machine() {
    command -v systemd-detect-virt >/dev/null 2>&1 && systemd-detect-virt --vm --quiet 2>/dev/null
}

# ─── Everyday applications ──────────────────────────────────────────
# A web browser is on the machine when a known one is installed or one is the default.
browser_present() {
    local name
    for name in ${WILLE_BROWSER_NAMES:-firefox chromium vivaldi-stable vivaldi google-chrome-stable brave librewolf zen-browser qutebrowser epiphany}; do
        command -v "$name" >/dev/null 2>&1 && return 0
    done
    [[ -n "$(xdg-settings get default-web-browser 2>/dev/null)" ]]
}

install_apps() {
    ${INSTALL_APPS:-false} || return 0
    local list="$CLONE_DIR/packages/apps.txt" package _ kind wanted=()
    [[ -r "$list" ]] || { warn "No packages/apps.txt; skipping the everyday applications."; return 0; }
    while IFS='|' read -r package _ kind; do
        package=${package//[[:space:]]/}; kind=${kind//[[:space:]]/}
        [[ -z "$package" || "$package" == \#* ]] && continue
        if [[ "$kind" == browser ]] && browser_present; then
            ok "A web browser is already there; not adding $package."
            continue
        fi
        wanted+=("$package")
    done < <(grep -vE '^\s*(#|$)' "$list")
    (( ${#wanted[@]} > 0 )) || return 0
    log "Installing the everyday applications: ${wanted[*]}"
    $PINNED_MODE && warn "Everyday applications use current Arch versions, not the pinned desktop manifest."
    # Nothing here is needed by Wille: a failure only costs that application.
    ( install_repo_packages "${wanted[@]}" ) || warn "Some everyday applications could not be installed; the desktop works without them."
}

# Opens files with the applications that are installed, for every type that has no choice yet.
# Never changes a choice the user already made.
seed_default_apps() {
    ${INSTALL_APPS:-false} || return 0
    command -v xdg-mime >/dev/null 2>&1 || return 0
    local apps_dir="${WILLE_APPS_DIR:-/usr/share/applications}" entry type current seeded=0
    # desktop file : mime types it should open
    local -a table=(
        "org.gnome.Loupe.desktop:image/png image/jpeg image/gif image/webp image/svg+xml image/bmp image/tiff"
        "org.gnome.Papers.desktop:application/pdf"
        "org.gnome.FileRoller.desktop:application/zip application/x-tar application/x-compressed-tar application/x-7z-compressed application/vnd.rar"
        "org.gnome.Nautilus.desktop:inode/directory"
        "mpv.desktop:video/mp4 video/x-matroska video/webm audio/mpeg audio/flac audio/ogg"
    )
    for entry in "${table[@]}"; do
        local desktop=${entry%%:*}
        [[ -f "$apps_dir/$desktop" ]] || continue
        for type in ${entry#*:}; do
            current=$(xdg-mime query default "$type" 2>/dev/null)
            [[ -z "$current" ]] || continue
            xdg-mime default "$desktop" "$type" 2>/dev/null && seeded=$((seeded + 1))
        done
    done
    if [[ -z "$(xdg-settings get default-web-browser 2>/dev/null)" ]]; then
        for entry in firefox.desktop chromium.desktop vivaldi-stable.desktop; do
            [[ -f "$apps_dir/$entry" ]] || continue
            xdg-settings set default-web-browser "$entry" 2>/dev/null && seeded=$((seeded + 1))
            break
        done
    fi
    (( seeded == 0 )) || ok "Files and links now open with the installed applications ($seeded types set; your own choices were kept)."
    return 0
}

# ─── Graphics drivers ───────────────────────────────────────────────
# Packages that exist in the repositories right now (some Mesa parts were merged over the years).
existing_packages() {
    local package
    for package in "$@"; do
        pacman -Si "$package" >/dev/null 2>&1 && printf '%s\n' "$package"
    done
    return 0
}

# Which makers of graphics chips this computer has: amd, intel, nvidia (one per line).
gpu_vendors() {
    command -v lspci >/dev/null 2>&1 || return 0
    lspci -nn 2>/dev/null | grep -Ei 'vga compatible|3d controller|display controller' | grep -oE '\[(10de|1002|8086):' \
        | tr -d '[]:' | sed 's/10de/nvidia/; s/1002/amd/; s/8086/intel/' | sort -u
}

install_gpu_drivers() {
    ${INSTALL_GPU:-false} || return 0
    $VM_GL_TWEAKS && return 0
    local vendor vendors wanted=()
    # Read the list first: a question asked inside a loop fed by a pipe would read its answer from the pipe.
    mapfile -t vendors < <(gpu_vendors)
    for vendor in "${vendors[@]}"; do
        case "$vendor" in
            amd)   mapfile -t -O "${#wanted[@]}" wanted < <(existing_packages mesa vulkan-radeon libva-mesa-driver mesa-vdpau) ;;
            intel) mapfile -t -O "${#wanted[@]}" wanted < <(existing_packages mesa vulkan-intel intel-media-driver) ;;
            nvidia) install_nvidia_driver ;;
        esac
    done
    (( ${#wanted[@]} > 0 )) || return 0
    log "Graphics drivers for this computer: ${wanted[*]}"
    ( install_repo_packages "${wanted[@]}" ) || warn "The graphics drivers could not be installed; the desktop starts on what is already there."
}

# NVIDIA is the one driver that can leave a black screen when it does not fit the card, so it is
# never installed by itself: --yes and the recommended choices leave it out, and wille doctor says so.
install_nvidia_driver() {
    if [[ -d "${WILLE_SYS_DIR:-/sys}/module/nvidia" ]] || pacman -Qq nvidia nvidia-open nvidia-dkms nvidia-open-dkms nvidia-lts nvidia-open-lts >/dev/null 2>&1; then
        ok "The NVIDIA driver is already installed."
        return 0
    fi
    if $ASSUME_YES || $TAKE_DEFAULTS; then
        warn "An NVIDIA card was found without its driver. Not installed by default: run the installer again and answer n to the first question to choose it (wille doctor says this too)."
        return 0
    fi
    ask_yn "An NVIDIA card was found without the NVIDIA driver. Install nvidia-open (GeForce GTX 16 series, RTX and newer only; older cards need the AUR)?" n || return 0
    local kernel pkgbase packages=(nvidia-utils libva-nvidia-driver)
    kernel=$(uname -r)
    pkgbase=$(cat "/usr/lib/modules/$kernel/pkgbase" 2>/dev/null)
    case "$pkgbase" in
        linux)     packages=(nvidia-open "${packages[@]}") ;;
        "")        warn "The running kernel is not known to pacman; not installing the NVIDIA driver."; return 0 ;;
        *)         packages=(nvidia-open-dkms "$pkgbase-headers" "${packages[@]}") ;;
    esac
    log "Installing the NVIDIA driver: ${packages[*]}"
    ( install_repo_packages "${packages[@]}" ) || { warn "The NVIDIA driver could not be installed."; return 0; }
    local conf="${WILLE_MODPROBE_DIR:-/etc/modprobe.d}/wille-nvidia.conf"
    printf '# Written by the Wille installer: Wayland needs kernel mode setting.\noptions nvidia_drm modeset=1 fbdev=1\n' \
        | sudo tee "$conf" >/dev/null && { NEEDS_REBOOT=true; REC_NVIDIA_CONF="$conf"; }
    ok "The NVIDIA driver is installed; it loads at the next restart."
}

# ─── Hyprland user-config migration check ──────────────────────────
inspect_legacy_user_config() {
    local legacy="$CONFIG_HOME/hypr/user.conf"

    [[ -f "$legacy" ]] || return 0

    # Comments-only templates need no translation. Any other line may contain
    # a monitor, binding, or machine setting which the Lua entry point cannot
    # source, so fail closed unless a user.lua is already present.
    if awk '
        {
            line = $0
            sub(/^[[:space:]]*/, "", line)
            if (line != "" && line !~ /^#/) {
                found = 1
                exit
            }
        }
        END { exit(found ? 0 : 1) }
    ' "$legacy"; then
        LEGACY_USER_CONF_ACTIVE=true
        warn "Legacy Hyprland overrides detected in $legacy."
        warn "Native Hyprland Lua does not load user.conf; translate those settings to $CONFIG_HOME/hypr/user.lua."
        if [[ ! -f "$CONFIG_HOME/hypr/user.lua" ]]; then
            warn "No user.lua exists, so continuing would silently disable these overrides."
            warn "Installation stopped before package or configuration changes; user.conf is untouched."
            fatal "Migrate active hypr/user.conf overrides to user.lua before installing the Lua configuration."
        fi

        warn "The existing user.lua and dormant user.conf will both be preserved without modification."
        if [[ "${BACKUP_OLD:-false}" == "true" ]]; then
            warn "A second copy of user.conf will be kept under $BACKUP_DIR/hypr/."
        else
            warn "Backups are disabled; keep a manual copy until migration is complete."
        fi
    fi
}

# ─── Base setup ─────────────────────────────────────────────────────
install_base() {
    log "Installing git…"
    sudo pacman -S --needed --noconfirm git
}

# ─── Clone ──────────────────────────────────────────────────────────
clone_repo() {
    if [[ -n "$LOCAL_SOURCE" ]]; then
        log "Using the local checkout at $LOCAL_SOURCE…"
        mkdir -m 700 -- "$CLONE_DIR" || fatal "Could not create a private work folder at $CLONE_DIR."
        tar -C "$LOCAL_SOURCE" --exclude=./.git -cf - . | tar -C "$CLONE_DIR" -xf - \
            || fatal "Could not copy the local checkout."
        return 0
    fi
    log "Cloning Wille ($REPO_BRANCH)…"
    mkdir -m 700 -- "$CLONE_DIR" || fatal "Could not create a private work folder at $CLONE_DIR."
    # Never stop to ask for a password on the terminal: a wrong or private URL
    # should fail with advice, not with a prompt that cannot succeed.
    if ! GIT_TERMINAL_PROMPT=0 git clone --depth=1 --branch "$REPO_BRANCH" "$REPO_URL" "$CLONE_DIR"; then
        err "Could not clone $REPO_URL (branch $REPO_BRANCH)."
        err "Check the address, and that the repository is public."
        err "For a private repository: run 'gh auth setup-git', or clone it yourself and run ./install.sh from the folder."
        fatal "Clone failed."
    fi
}

# ─── Packages ───────────────────────────────────────────────────────
require_manifest() {
    local file="$1"
    [[ -f "$file" ]] || fatal "Required package manifest is missing: ${file#"$CLONE_DIR/"}. This checkout cannot perform the requested installation mode."
}

validate_pinned_manifest() {
    local source_manifest="$1" pinned_manifest="$2" label="$3"
    local expected actual invalid duplicates
    invalid=$(awk -F= '!/^[[:space:]]*(#|$)/ && (NF != 3 || $1 == "" || $2 == "" || $3 == "" || ($3 != "any" && $3 != "x86_64")) {print NR ":" $0}' "$pinned_manifest")
    [[ -z "$invalid" ]] || fatal "$label pinned manifest contains malformed records; expected package=version=architecture."
    expected=$(grep -vE '^\s*(#|$)' "$source_manifest" | sort)
    actual=$(awk -F= '!/^[[:space:]]*(#|$)/ {print $1}' "$pinned_manifest" | sort)
    duplicates=$(awk -F= '!/^[[:space:]]*(#|$)/ {count[$1]++} END {for (pkg in count) if (count[pkg] > 1) print pkg}' "$pinned_manifest")
    [[ -z "$duplicates" ]] || fatal "$label pinned manifest contains duplicate package records."
    [[ "$expected" == "$actual" ]] || fatal "$label pinned manifest does not exactly match its package manifest; use a reviewed manifest matching packages/pacman.txt."
}

# Installs the given packages from the official repositories. When the whole list fails,
# each package is tried alone to name the culprit, and an AUR helper that is already on the
# machine (paru or yay) is used for a package the repositories do not have. No AUR helper
# is ever installed or built by this script.
install_repo_packages() {
    (( $# > 0 )) || return 0
    sudo pacman -S --needed --noconfirm "$@" && return 0
    warn "The whole list failed; trying the packages one by one to find which one."
    local package helper failed=()
    for package in "$@"; do
        sudo pacman -S --needed --noconfirm "$package" && continue
        helper=$(command -v paru || command -v yay || true)
        if [[ -n "$helper" ]] && "$helper" -S --needed --noconfirm "$package"; then
            ok "$package came from the AUR (through $(basename "$helper"))."
            continue
        fi
        failed+=("$package")
    done
    (( ${#failed[@]} == 0 )) || fatal "Could not install: ${failed[*]}. Run 'sudo pacman -Syu' and try again; if the name is wrong or the package left the repositories, tell the maintainer."
}

# Every program Wille calls is listed in packages/commands.txt with its package. A program
# that is missing after the install is installed from that package; one marked required
# that is still missing stops the install before anything is deployed.
verify_dependencies() {
    local list="$CLONE_DIR/packages/commands.txt"
    [[ -r "$list" ]] || { warn "No packages/commands.txt; skipping the dependency check."; return 0; }
    local program package need missing_packages=()
    while IFS='|' read -r program package need; do
        program=${program//[[:space:]]/}; package=${package//[[:space:]]/}
        [[ -z "$program" || "$program" == \#* ]] && continue
        command -v "$program" >/dev/null 2>&1 && continue
        warn "Missing: $program (package $package)."
        [[ " ${missing_packages[*]} " == *" $package "* ]] || missing_packages+=("$package")
    done < <(grep -vE '^\s*(#|$)' "$list")
    if (( ${#missing_packages[@]} > 0 )); then
        log "Installing what is missing: ${missing_packages[*]}"
        install_repo_packages "${missing_packages[@]}" || true
        hash -r
    fi
    local still_required=() still_optional=()
    while IFS='|' read -r program package need; do
        program=${program//[[:space:]]/}; need=${need//[[:space:]]/}
        [[ -z "$program" ]] && continue
        command -v "$program" >/dev/null 2>&1 && continue
        if [[ "$need" == required ]]; then still_required+=("$program"); else still_optional+=("$program"); fi
    done < <(grep -vE '^\s*(#|$)' "$list")
    (( ${#still_optional[@]} == 0 )) || warn "Optional programs still missing (a panel says so when you use it): ${still_optional[*]}"
    (( ${#still_required[@]} == 0 )) || fatal "Required programs are still missing after the install: ${still_required[*]}. Nothing was deployed."
    ok "Every program Wille calls is installed."
}

# A firewall that would hide the phone from the computer (KDE Connect talks on ports 1714-1764).
detect_firewall() {
    FIREWALL_KIND=""
    if command -v ufw >/dev/null 2>&1 && sudo -n ufw status 2>/dev/null | grep -q "^Status: active"; then
        FIREWALL_KIND=ufw
    elif command -v firewall-cmd >/dev/null 2>&1 && [[ "$(sudo -n firewall-cmd --state 2>/dev/null)" == running ]]; then
        FIREWALL_KIND=firewalld
    fi
    [[ -n "$FIREWALL_KIND" ]]
}

open_phone_ports() {
    ${OPEN_PHONE_PORTS:-false} || return 0
    case "$FIREWALL_KIND" in
        ufw)
            sudo ufw allow 1714:1764/tcp >/dev/null && sudo ufw allow 1714:1764/udp >/dev/null \
                && ok "ufw: ports 1714-1764 open for the phone link (undo: sudo ufw delete allow 1714:1764/tcp, and /udp)." \
                || warn "ufw: could not open the KDE Connect ports." ;;
        firewalld)
            sudo firewall-cmd --permanent --add-service=kdeconnect >/dev/null && sudo firewall-cmd --reload >/dev/null \
                && ok "firewalld: kdeconnect service allowed (undo: sudo firewall-cmd --permanent --remove-service=kdeconnect)." \
                || warn "firewalld: could not allow the kdeconnect service." ;;
    esac
}

install_packages() {
    local pacman_list="$CLONE_DIR/packages/pacman.txt"

    require_manifest "$pacman_list"

    if $PINNED_MODE; then
        local pinned_pacman="$CLONE_DIR/packages/pinned-pacman.txt"
        log "Pinned mode: installing exact tested versions from Arch Archive."

        require_manifest "$pinned_pacman"
        validate_pinned_manifest "$pacman_list" "$pinned_pacman" "Pacman"

        local pinned_hyprland=""
        pinned_hyprland=$(awk -F= '$1 == "hyprland" {print $2; exit}' "$pinned_pacman")
        [[ -n "$pinned_hyprland" ]] || fatal "packages/pinned-pacman.txt does not pin Hyprland; refusing an unverifiable pinned install."
        log "Installing pinned pacman packages…"
        install_pinned_from_archive "$pinned_pacman"
    else
        # Latest mode (default)
        local pacman_pkgs
        mapfile -t pacman_pkgs < <(grep -vE '^\s*(#|$)' "$pacman_list")

        # Older Wille releases installed quickshell-git from the AUR. It
        # provides the same `quickshell` dependency but conflicts with the now
        # official package. Preserve a working provider instead of forcing a
        # destructive package replacement during an unattended upgrade.
        if pacman -T quickshell >/dev/null 2>&1; then
            local installed_qs_version=""
            installed_qs_version=$(qs --version 2>/dev/null | sed -n 's/.* \([0-9][0-9]*\.[0-9][0-9]*\.[0-9][0-9]*\).*/\1/p' | head -n 1)
            [[ -n "$installed_qs_version" ]] || fatal "The installed Quickshell provider has an unreadable version; install official quickshell 0.3 or newer."
            if [[ "$(vercmp "$installed_qs_version" 0.3.0)" == -* ]]; then
                fatal "The installed Quickshell provider is $installed_qs_version. Replace it with official quickshell 0.3 or newer before installing Wille."
            fi
            local filtered_pacman_pkgs=()
            local package
            for package in "${pacman_pkgs[@]}"; do
                [[ "$package" == "quickshell" ]] || filtered_pacman_pkgs+=("$package")
            done
            pacman_pkgs=("${filtered_pacman_pkgs[@]}")
            ok "An installed package already provides Quickshell; keeping it."
        fi

        if ${UPGRADE_SYSTEM:-false}; then
            log "Updating the system first (pacman -Syu)…"
            sudo pacman -Syu --noconfirm || fatal "The system update failed; fix it first (an old database makes every install fail)."
        fi
        if (( ${#pacman_pkgs[@]} > 0 )); then
            log "Installing ${#pacman_pkgs[@]} pacman packages (latest)…"
            install_repo_packages "${pacman_pkgs[@]}"
        fi
    fi
}

validate_font_assets() {
    local source_dir="$CLONE_DIR/assets/fonts/share-tech-mono"
    if [[ ! -s "$source_dir/ShareTechMono-Regular.ttf" ]]; then
        err "Looked for: ${LOCAL_SOURCE:-$REPO_URL}/assets/fonts/share-tech-mono/ShareTechMono-Regular.ttf"
        err "This copy of Wille is incomplete. It is usually a folder made from wille-update.zip alone"
        err "(that archive holds only changed files), or a repository whose binary files were not committed."
        err "Use the full Wille.zip, or run: git add -f assets config/quickshell/assets && git commit && git push"
        fatal "Bundled Share Tech Mono font is missing or empty."
    fi
    [[ -s "$source_dir/OFL.txt" ]] \
        || fatal "Bundled Share Tech Mono OFL license is missing or empty."
    local asset
    for asset in IBMPlexMono-Regular.ttf IBMPlexMono-Medium.ttf OFL.txt; do
        [[ -s "$CLONE_DIR/config/quickshell/assets/fonts/ibm-plex-mono/$asset" ]] \
            || fatal "Bundled IBM Plex Mono asset is missing or empty: $asset"
    done
    ok "Bundled fonts and licenses are present."
}

install_font_assets() {
    validate_font_assets
    local source_dir="$CLONE_DIR/assets/fonts/share-tech-mono"
    local font_source="$source_dir/ShareTechMono-Regular.ttf"
    local license_source="$source_dir/OFL.txt"
    local data_home="${XDG_DATA_HOME:-$HOME/.local/share}"
    local font_dir="$data_home/fonts/Wille"
    local font_tmp license_tmp

    [[ -s "$font_source" ]] || fatal "Bundled Share Tech Mono font is missing or empty."
    [[ -s "$license_source" ]] || fatal "Bundled Share Tech Mono OFL license is missing or empty."

    install -d -m 0755 -- "$font_dir"
    font_tmp=$(mktemp "$font_dir/.ShareTechMono-Regular.ttf.XXXXXX")
    license_tmp=$(mktemp "$font_dir/.OFL.txt.XXXXXX")
    if ! install -m 0644 -- "$font_source" "$font_tmp" \
        || ! install -m 0644 -- "$license_source" "$license_tmp"; then
        rm -f -- "$font_tmp" "$license_tmp"
        fatal "Could not prepare bundled Share Tech Mono assets."
    fi
    if ! mv -f -- "$font_tmp" "$font_dir/ShareTechMono-Regular.ttf" \
        || ! mv -f -- "$license_tmp" "$font_dir/OFL.txt"; then
        rm -f -- "$font_tmp" "$license_tmp"
        fatal "Could not install bundled Share Tech Mono assets."
    fi

    # QML loads these locally; install them for Waybar's font lookup too.
    local plex_source="$CLONE_DIR/config/quickshell/assets/fonts/ibm-plex-mono"
    local plex_dir="$font_dir/ibm-plex-mono"
    local asset staged_font
    install -d -m 0755 -- "$plex_dir"
    for asset in IBMPlexMono-Regular.ttf IBMPlexMono-Medium.ttf OFL.txt; do
        staged_font=$(mktemp "$plex_dir/.$asset.XXXXXX")
        if ! install -m 0644 -- "$plex_source/$asset" "$staged_font" \
            || ! mv -f -- "$staged_font" "$plex_dir/$asset"; then
            rm -f -- "$staged_font"
            fatal "Could not install bundled IBM Plex Mono asset: $asset"
        fi
    done

    if command -v fc-cache >/dev/null 2>&1; then
        fc-cache -f "$font_dir" >/dev/null 2>&1 \
            || warn "Font cache refresh failed; log out and back in before using the bundled fonts."
    else
        warn "fc-cache is unavailable; log out and back in before using the bundled fonts."
    fi
    ok "Installed bundled fonts: $font_dir"
}

# The angular cursor theme (assets/cursors/Wille-Angular). The files with a shape of their
# own are copied; the other names in "aliases" become links to them. Not fatal: without
# the theme the system cursor stays.
install_cursor_theme() {
    local source_dir="$CLONE_DIR/assets/cursors/Wille-Angular"
    local data_home="${XDG_DATA_HOME:-$HOME/.local/share}"
    local theme_dir="$data_home/icons/Wille-Angular"
    local name target

    if [[ ! -s "$source_dir/cursors/left_ptr" || ! -s "$source_dir/index.theme" ]]; then
        warn "The cursor theme is missing from this copy; the system cursor stays."
        return 0
    fi
    rm -rf -- "$theme_dir"
    install -d -m 0755 -- "$theme_dir/cursors" || { warn "Could not create $theme_dir"; return 0; }
    install -m 0644 -- "$source_dir/index.theme" "$theme_dir/index.theme" || true
    for name in "$source_dir"/cursors/*; do
        install -m 0644 -- "$name" "$theme_dir/cursors/$(basename -- "$name")" || true
    done
    if [[ -r "$source_dir/aliases" ]]; then
        while read -r name target; do
            [[ -n "$name" && -n "$target" && -e "$theme_dir/cursors/$target" ]] || continue
            ln -sf -- "$target" "$theme_dir/cursors/$name"
        done <"$source_dir/aliases"
    fi
    ok "Installed the angular cursor theme: $theme_dir"
}

# Hyprland prints its whole debug log for --verify-config, including an "ERR ... Couldn't bind the
# Hyprland Socket 2" that only means no session owns that runtime directory. That is noise when the
# configuration is fine, so the output is kept and shown only when the check fails.
verify_hyprland_config() {
    local runtime_dir=$1 config=$2 output
    if output=$(XDG_RUNTIME_DIR="$runtime_dir" Hyprland --verify-config --config "$config" 2>&1); then
        return 0
    fi
    printf '%s\n' "$output" >&2
    return 1
}

validate_hyprland_config() {
    local config="$CLONE_DIR/config/hypr/hyprland.lua"
    local installed_version candidate_root candidate_config runtime_dir runtime_tmp=""

    command -v Hyprland >/dev/null || fatal "Hyprland was not installed; cannot validate the bundled configuration."
    command -v vercmp >/dev/null || fatal "vercmp was not installed; cannot enforce the Hyprland compatibility floor."
    [[ -f "$config" ]] || fatal "Bundled Hyprland Lua configuration is missing."
    [[ -f "$CLONE_DIR/config/hypr/user.lua" ]] || fatal "Bundled Hyprland user.lua template is missing."
    [[ -f "$CLONE_DIR/config/hypr/wille_options.lua" ]] || fatal "Bundled installer options module is missing."

    installed_version=$(pacman -Q hyprland 2>/dev/null | awk 'NR == 1 { print $2 }')
    [[ -n "$installed_version" ]] || fatal "Could not determine the installed Hyprland package version."
    if [[ "$(vercmp "$installed_version" "$MIN_HYPRLAND_VERSION")" == -* ]]; then
        fatal "Hyprland $MIN_HYPRLAND_VERSION or newer is required for native Lua; found $installed_version."
    fi

    runtime_dir="${XDG_RUNTIME_DIR:-}"
    if [[ -z "$runtime_dir" || ! -d "$runtime_dir" ]]; then
        runtime_tmp=$(mktemp -d)
        chmod 700 "$runtime_tmp"
        runtime_dir="$runtime_tmp"
    fi

    log "Validating bundled Lua configuration with Hyprland $installed_version…"
    if ! verify_hyprland_config "$runtime_dir" "$config"; then
        [[ -z "$runtime_tmp" ]] || rm -rf "$runtime_tmp"
        fatal "The installed Hyprland cannot parse this Wille configuration. No user configuration has been replaced."
    fi

    # Validate the exact effective configuration before deployment. A preserved
    # user.lua is executable Lua and can fail even when the bundled template is
    # valid, so place it and the selected installer options in a private copy.
    candidate_root=$(mktemp -d)
    mkdir -p "$candidate_root/hypr"
    cp -a "$CLONE_DIR/config/hypr/." "$candidate_root/hypr/"
    if [[ -f "$CONFIG_HOME/hypr/user.lua" ]]; then
        # Dereference only this validation copy. A relative user.lua symlink is
        # valid at ~/.config/hypr but would point somewhere else from the
        # private candidate directory. Stash/restore deliberately keeps `cp -a`
        # so the deployed user-owned symlink itself is preserved.
        cp -L "$CONFIG_HOME/hypr/user.lua" "$candidate_root/hypr/user.lua"
    fi
    write_wille_options "$candidate_root/hypr/wille_options.lua" false
    candidate_config="$candidate_root/hypr/hyprland.lua"

    if ! verify_hyprland_config "$runtime_dir" "$candidate_config"; then
        rm -rf "$candidate_root"
        [[ -z "$runtime_tmp" ]] || rm -rf "$runtime_tmp"
        fatal "Hyprland cannot parse the candidate Lua configuration, including preserved user overrides. No user configuration has been replaced."
    fi

    rm -rf "$candidate_root"
    [[ -z "$runtime_tmp" ]] || rm -rf "$runtime_tmp"
    ok "Bundled and candidate Hyprland Lua configurations parsed successfully."
}

validate_wallpaper_runtime() {
    command -v awww >/dev/null || fatal "awww was not installed; the wallpaper picker requires the official awww package."
    command -v awww-daemon >/dev/null || fatal "awww-daemon was not installed; the wallpaper picker cannot operate without it."
    ok "Wallpaper client and daemon are installed."
}

validate_lock_runtime() {
    local lock_root="$CLONE_DIR/config/quickshell"
    local asset qs_version

    command -v qs >/dev/null || fatal "Quickshell was not installed; refusing to deploy a session whose lock client cannot start."
    command -v hyprlock >/dev/null || fatal "Hyprlock was not installed; its PAM service and fallback client are required."
    command -v flock >/dev/null || fatal "flock was not found; the lock launch guard requires util-linux."
    qs_version=$(qs --version 2>/dev/null | sed -n 's/.* \([0-9][0-9]*\.[0-9][0-9]*\.[0-9][0-9]*\).*/\1/p' | head -n 1)
    [[ -n "$qs_version" ]] || fatal "Could not determine the installed Quickshell version."
    [[ "$(vercmp "$qs_version" 0.3.0)" != -* ]] || fatal "Quickshell 0.3 or newer is required; found $qs_version."
    [[ -r /etc/pam.d/hyprlock ]] || fatal "The required PAM service /etc/pam.d/hyprlock is missing."
    [[ -r "$lock_root/widgets/lockscreen.qml" ]] || fatal "The secure Quickshell lockscreen is missing from the checkout."

    for asset in PromptView.qml StandbyView.qml LockFrame.qml Dtg.js PhaseArt.js PhaseLines.qml \
        PhaseCpuFallback.qml FormationCorner.qml shaders/lines.vert.qsb shaders/lines.frag.qsb; do
        [[ -s "$lock_root/widgets/lockscreen/$asset" ]] \
            || fatal "Required native-lock asset is missing or empty: $asset"
    done
    for asset in widgets/keyboard.qml widgets/keyboard/KeyboardDetect.js wille-keyboard.sh wille-log.sh \
        wille-health.sh wille-degrade.sh wille-update.sh add-wallpaper.sh polkit-agent.sh wille-settings.sh \
        widgets/PowerMenu.qml widgets/SettingsMenu.qml apps.py services/AppSearch.js dock.py bluetooth.py selftest.py wille-idle.sh widgets/Dock.qml widgets/DockBar.qml; do
        [[ -s "$CLONE_DIR/config/quickshell/$asset" ]] \
            || fatal "Required Wille helper is missing or empty: $asset"
    done
    ok "Secure lock runtime and native animation assets are present."
}

install_pinned_from_archive() {
    local pinned_file="$1"
    local archive_base="https://archive.archlinux.org/packages"
    local urls=()

    while IFS='=' read -r pkg version architecture; do
        [[ "$pkg" =~ ^[[:space:]]*# ]] && continue
        [[ -z "${pkg//[[:space:]]/}" ]] && continue
        [[ -n "$pkg" && -n "$version" && -n "$architecture" ]] || fatal "Malformed non-comment record in $pinned_file."
        [[ "$architecture" == "any" || "$architecture" == "x86_64" ]] || fatal "Unsupported pinned architecture for $pkg: $architecture"
        # Archive structure: /packages/<first-letter>/<pkg>/<pkg>-<version>-<architecture>.pkg.tar.zst
        local first="${pkg:0:1}"
        local url="$archive_base/$first/$pkg/$pkg-$version-$architecture.pkg.tar.zst"
        urls+=("$url")
    done < "$pinned_file"

    if (( ${#urls[@]} > 0 )); then
        sudo pacman -U --noconfirm "${urls[@]}"
    fi
}

# ─── Preserve user files across re-installs ─────────────────────────
path_is_within() {
    local candidate="$1" root="$2"
    if [[ "$root" == "/" ]]; then
        [[ "$candidate" == /* ]]
    else
        [[ "$candidate" == "$root" || "$candidate" == "$root/"* ]]
    fi
}

fatal_preserved_symlink_dependency() {
    local src="$1" link_target="$2" name="$3"
    fatal "Preserved symlink $src -> $link_target depends on $CONFIG_HOME/$name, and deployment would remove that dependency. Move the target outside installer-managed directories or replace the link with a regular file."
}

assert_relative_symlink_parent_is_stable() {
    local src="$1" link_target="$2"
    local source_parent lexical_parent canonical_parent canonical_config_home
    local name lexical_root managed_entry parent_suffix future_parent

    [[ "$link_target" != /* ]] || return 0

    source_parent=$(dirname -- "$src")
    lexical_parent=$(realpath --canonicalize-missing --no-symlinks -- "$source_parent")
    canonical_parent=$(realpath --canonicalize-existing -- "$source_parent")
    canonical_config_home=$(realpath --canonicalize-missing -- "$CONFIG_HOME")

    for name in "${MANAGED_DIRS[@]}"; do
        lexical_root=$(realpath --canonicalize-missing --no-symlinks -- "$CONFIG_HOME/$name")
        path_is_within "$lexical_parent" "$lexical_root" || continue

        # Deployment replaces the managed entry with a fresh tree. Build the
        # physical parent path that the restored relative link will use without
        # following any current symlink at or below that entry. If it differs
        # from today's parent, the link's anchor would change during deploy.
        managed_entry=$(realpath --canonicalize-missing --no-symlinks -- "$canonical_config_home/$name")
        parent_suffix="${lexical_parent#"$lexical_root"}"
        future_parent=$(realpath --canonicalize-missing --no-symlinks -- "$managed_entry$parent_suffix")
        if [[ "$canonical_parent" != "$future_parent" ]]; then
            fatal_preserved_symlink_dependency "$src" "$link_target" "$name"
        fi
        return 0
    done
}

assert_symlink_resolution_avoids_managed_dirs() {
    local src="$1" link_target="$2"
    local resolved pending component probe hop_target name
    local lexical_root canonical_root managed_entry canonical_config_home
    local symlink_hops=0

    # Follow the target one path component at a time. GNU realpath gives us the
    # two endpoint views checked by the caller, but a fully resolved endpoint
    # does not reveal an outside -> managed -> outside symlink chain. Start
    # relative targets at the link's existing parent; that parent is deliberately
    # not treated as a dependency because deployment recreates it before restore.
    canonical_config_home=$(realpath --canonicalize-missing -- "$CONFIG_HOME")
    if [[ "$link_target" == /* ]]; then
        resolved="/"
        pending="${link_target#/}"
    else
        resolved=$(realpath --canonicalize-existing -- "$(dirname -- "$src")")
        pending="$link_target"
    fi

    while [[ -n "$pending" ]]; do
        if [[ "$pending" == */* ]]; then
            component="${pending%%/*}"
            pending="${pending#*/}"
        else
            component="$pending"
            pending=""
        fi

        case "$component" in
            ""|.) continue ;;
            ..)
                if [[ "$resolved" != "/" ]]; then
                    resolved="${resolved%/*}"
                    [[ -n "$resolved" ]] || resolved="/"
                fi
                continue
                ;;
        esac

        if [[ "$resolved" == "/" ]]; then
            probe="/$component"
        else
            probe="$resolved/$component"
        fi

        for name in "${MANAGED_DIRS[@]}"; do
            lexical_root=$(realpath --canonicalize-missing --no-symlinks -- "$CONFIG_HOME/$name")
            canonical_root=$(realpath --canonicalize-missing -- "$CONFIG_HOME/$name")
            # If CONFIG_HOME is itself a symlink, this is the physical path of
            # the managed entry without following that entry's final symlink.
            managed_entry=$(realpath --canonicalize-missing --no-symlinks -- "$canonical_config_home/$name")
            if path_is_within "$probe" "$lexical_root" \
                || path_is_within "$probe" "$managed_entry"; then
                fatal_preserved_symlink_dependency "$src" "$link_target" "$name"
            fi
            # Replacing a managed-root symlink removes only the alias, not its
            # external target tree. Traversal through the alias was caught by
            # managed_entry above; a direct path to that external tree is safe.
            if [[ ! -L "$CONFIG_HOME/$name" ]] \
                && path_is_within "$probe" "$canonical_root"; then
                fatal_preserved_symlink_dependency "$src" "$link_target" "$name"
            fi
        done

        if [[ -L "$probe" ]]; then
            symlink_hops=$((symlink_hops + 1))
            (( symlink_hops <= 64 )) \
                || fatal "Could not safely resolve preserved symlink target after 64 symlink hops: $src"
            hop_target=$(readlink -- "$probe") \
                || fatal "Could not inspect preserved symlink dependency: $probe"
            if [[ "$hop_target" == /* ]]; then
                resolved="/"
                hop_target="${hop_target#/}"
            fi
            if [[ -n "$pending" ]]; then
                pending="$hop_target/$pending"
            else
                pending="$hop_target"
            fi
        else
            resolved="$probe"
        fi
    done
}

assert_preserved_symlink_survives_deploy() {
    local src="$1"
    local link_target lexical_destination canonical_target name
    local lexical_root canonical_root

    link_target=$(readlink -- "$src") || fatal "Could not read preserved symlink target: $src"
    if [[ "$link_target" == /* ]]; then
        lexical_destination="$link_target"
    else
        lexical_destination="$(dirname -- "$src")/$link_target"
    fi

    # Check both the written path and its resolved target: either can depend on
    # a managed directory even when the other points outside one.
    lexical_destination=$(realpath --canonicalize-missing --no-symlinks -- "$lexical_destination")
    canonical_target=$(realpath --canonicalize-existing -- "$src")
    for name in "${MANAGED_DIRS[@]}"; do
        lexical_root=$(realpath --canonicalize-missing --no-symlinks -- "$CONFIG_HOME/$name")
        canonical_root=$(realpath --canonicalize-missing -- "$CONFIG_HOME/$name")
        if path_is_within "$lexical_destination" "$lexical_root"; then
            fatal_preserved_symlink_dependency "$src" "$link_target" "$name"
        fi
        if [[ ! -L "$CONFIG_HOME/$name" ]] \
            && path_is_within "$canonical_target" "$canonical_root"; then
            fatal_preserved_symlink_dependency "$src" "$link_target" "$name"
        fi
    done
    assert_relative_symlink_parent_is_stable "$src" "$link_target"
    assert_symlink_resolution_avoids_managed_dirs "$src" "$link_target"
}

# Stash all files listed in PRESERVED_FILES to a temp dir BEFORE deploy_configs
# wipes the managed dirs. They will be restored AFTER the copy.
stash_preserved_files() {
    PRESERVED_STASH=$(mktemp -d)
    local count=0 rel
    for rel in "${PRESERVED_FILES[@]}"; do
        local src="$CONFIG_HOME/$rel"
        local stash="$PRESERVED_STASH/$rel"

        # Test symlinks lexically before testing their target. A relative link
        # copied into the private stash is normally dangling there, but `cp -a`
        # still preserves the exact link text for restoration. Reject links
        # that are already dangling, or resolve to anything except a regular
        # file, before deploy_configs replaces any managed directory.
        if [[ -L "$src" ]]; then
            [[ -f "$src" ]] || fatal "Preserved path is a dangling symlink or does not resolve to a regular file: $src"
            assert_preserved_symlink_survives_deploy "$src"
        elif [[ ! -e "$src" ]]; then
            continue
        elif [[ ! -f "$src" ]]; then
            fatal "Preserved path is not a regular file: $src"
        fi

        mkdir -p "$(dirname "$stash")"
        cp -a -- "$src" "$stash"
        count=$((count + 1))
    done
    if (( count > 0 )); then
        ok "Preserved $count user file(s) for restoration after install."
    fi
}

# Restore preserved files (overwrites whatever the repo copy put in their place).
restore_preserved_files() {
    [[ -z "$PRESERVED_STASH" || ! -d "$PRESERVED_STASH" ]] && return 0
    local rel
    for rel in "${PRESERVED_FILES[@]}"; do
        local stash="$PRESERVED_STASH/$rel"
        local dest="$CONFIG_HOME/$rel"
        # A stashed relative symlink can be dangling until it returns to its
        # original directory, so recognize the link object with -L. Remove the
        # freshly installed template first to avoid destination-dependent cp
        # behavior and then restore the preserved entry verbatim.
        if [[ -L "$stash" || -f "$stash" ]]; then
            mkdir -p "$(dirname "$dest")"
            rm -f -- "$dest"
            cp -a -- "$stash" "$dest"
            ok "Restored user file: $rel"
        fi
    done
}

# ─── Deploy configs ─────────────────────────────────────────────────
deploy_configs() {
    mkdir -p "$CONFIG_HOME"

    # 1. Stash files that must survive the install.
    stash_preserved_files

    # 2. Backup or remove existing managed dirs, then copy fresh from repo.
    for name in "${MANAGED_DIRS[@]}"; do
        local src="$CLONE_DIR/config/$name"
        local dest="$CONFIG_HOME/$name"
        # Terminal app configs share one source folder in the repository.
        case "$name" in
            kitty)     src="$CLONE_DIR/config/kitty/kitty.conf" ;;
            fastfetch) src="$CLONE_DIR/config/kitty/fastfetch.jsonc" ;;
            btop)      src="$CLONE_DIR/config/kitty/btop.conf" ;;
        esac
        [[ -e "$src" ]] || { warn "Skipping $name (not in repo)."; continue; }
        if [[ "$name" == "btop" && ! -f "$CLONE_DIR/config/kitty/wille-btop.theme" ]]; then
            fatal "Missing btop theme: config/kitty/wille-btop.theme"
        fi

        if [[ -e "$dest" ]]; then
            if $BACKUP_OLD; then
                mkdir -p "$BACKUP_DIR"
                log "Backing up $dest → $BACKUP_DIR/$name"
                mv "$dest" "$BACKUP_DIR/$name"
                REC_BACKED_UP+=("$name")
            else
                warn "Removing existing $dest (no backup)."
                rm -rf "$dest"
            fi
        else
            REC_FRESH+=("$name")
        fi
        log "Installing config: $name"
        case "$name" in
            kitty)
                install -Dm644 "$src" "$dest/kitty.conf"
                # The colours: both versions, and the one in use (dark until the colour scheme says otherwise).
                if [[ -f "$CLONE_DIR/config/kitty/wille-colors-dark.conf" && -f "$CLONE_DIR/config/kitty/wille-colors-light.conf" ]]; then
                    install -Dm644 "$CLONE_DIR/config/kitty/wille-colors-dark.conf" "$dest/wille-colors-dark.conf"
                    install -Dm644 "$CLONE_DIR/config/kitty/wille-colors-light.conf" "$dest/wille-colors-light.conf"
                    install -Dm644 "$CLONE_DIR/config/kitty/wille-colors-dark.conf" "$dest/wille-colors.conf"
                else
                    warn "The Kitty colour files are missing from this checkout; Kitty keeps its own colours."
                fi
                ;;
            fastfetch) install -Dm644 "$src" "$dest/config.jsonc" ;;
            btop)
                install -Dm644 "$src" "$dest/btop.conf"
                install -Dm644 "$CLONE_DIR/config/kitty/wille-btop.theme" "$dest/themes/wille.theme"
                ;;
            *) cp -r "$src" "$dest" ;;
        esac
    done

    # 3. Restore preserved user files (overwrites any template the repo provided).
    restore_preserved_files

    # 4. Make all .sh / .py executable.
    log "Setting executable bits on scripts…"
    find "$CONFIG_HOME/hypr" "$CONFIG_HOME/quickshell" "$CONFIG_HOME/waybar" \
        -type f \( -name '*.sh' -o -name '*.py' \) -exec chmod +x {} + 2>/dev/null || true

    # 5. Create the Lua user override file if it still doesn't exist
    #    (first-time install, nothing to restore).
    local user_lua="$CONFIG_HOME/hypr/user.lua"
    if [[ ! -f "$user_lua" ]]; then
        cat > "$user_lua" <<'EOF'
-- Personal Hyprland Lua overrides.
--
-- The installer preserves this file across upgrades. It loads after the
-- Wille defaults, so later hl.config calls override matching base values.
-- Replace an existing bind with hl.unbind("KEYS") followed by hl.bind(...).
--
-- Examples:
-- hl.monitor({ output = "DP-1", mode = "2560x1440@144", position = "0x0", scale = 1 })
-- hl.config({ input = { kb_layout = "us" } })
-- hl.bind("SUPER + B", hl.dsp.exec_cmd("firefox"))
EOF
        ok "Created user.lua for personal Hyprland overrides."
    else
        ok "Hyprland user.lua is ready; an existing file was preserved when present."
    fi

    if [[ -f "$CONFIG_HOME/hypr/user.conf" ]]; then
        warn "Preserved legacy hypr/user.conf; native Lua does not load it."
    fi

    # 6. Your settings file, ~/.config/wille/wille.conf. It lives outside every folder
    #    this installer manages, so it is never replaced, backed up away or rolled back.
    #    Created commented on the first install; choices from the older state file are
    #    brought over once.
    local wille_conf="$CONFIG_HOME/wille/wille.conf"
    if [[ -f "$wille_conf" ]]; then
        ok "Kept your settings file $wille_conf."
    elif XDG_CONFIG_HOME="$CONFIG_HOME" bash "$CONFIG_HOME/quickshell/wille-settings.sh" --init; then
        SETTINGS_FRESH=true
        ok "Created $wille_conf; your settings stay there from one update to the next."
    else
        warn "Could not create $wille_conf; the settings menu will create it on first use."
    fi
}

# Nautilus is optional. Keep its packages separate from the base desktop and
# build the GTK 3 module locally instead of distributing a machine-built .so.
prepare_nautilus_theme() {
    ${INSTALL_NAUTILUS:-false} || return 0
    log "Installing optional Nautilus theme dependencies from the Arch repositories..."
    $PINNED_MODE && warn "Optional Nautilus packages use current Arch versions, not the pinned desktop manifest."
    install_repo_packages nautilus nautilus-python gtk3 fontconfig gcc pkgconf
    build_nautilus_theme
}

build_nautilus_theme() {
    local flags
    flags=$(pkg-config --cflags --libs gtk+-3.0 fontconfig) \
        || fatal "GTK 3 and Fontconfig development files are required for the file-dialog theme."
    local -a gtk_flags
    read -r -a gtk_flags <<< "$flags"
    gcc -shared -fPIC -O2 -Wall -Wextra -Wl,-z,relro,-z,now \
        -o "$CLONE_DIR/filechooser-gtk3.so" \
        "$CLONE_DIR/config/nautilus/wille/filechooser-gtk3.c" "${gtk_flags[@]}" \
        || fatal "Could not build the GTK 3 file-dialog theme. No theme files were installed."
}

deploy_nautilus_theme() {
    ${INSTALL_NAUTILUS:-false} || return 0
    log "Installing Nautilus appearance and scoped GTK file-dialog styles..."
    python3 - "$CLONE_DIR" "$CONFIG_HOME" "${XDG_DATA_HOME:-$HOME/.local/share}" \
        "$BACKUP_DIR" "$BACKUP_OLD" <<'PY'
import os
from pathlib import Path
import shutil
import stat
import sys
import tempfile

source, config, data, backup = map(Path, sys.argv[1:5])
if not all(path.is_absolute() for path in (config, data, backup)):
    raise SystemExit("Nautilus installation requires absolute XDG directory paths.")
config, data = config.resolve(), data.resolve()
if any(char in str(config) for char in ":\n\r"):
    raise SystemExit("The GTK module path cannot contain a colon or newline.")

# Each entry is a file we own. Do not replace Nautilus, GTK or extension folders.
theme = source / "config/nautilus/wille"
files = {config / "nautilus/wille" / path.relative_to(theme): path
         for path in theme.rglob("*") if path.is_file() or path.is_symlink()}
files[data / "nautilus-python/extensions/wille.py"] = source / "config/nautilus/wille.py"
files[config / "nautilus/wille/filechooser-gtk3.so"] = source / "filechooser-gtk3.so"
css = config / "gtk-4.0/gtk.css"
environment = config / "environment.d/80-wille-filechooser.conf"

# Validate every destination before writing. Shared dotfile symlinks must be
# managed by their owner, and should never be replaced or followed silently.
for target in [*files, css, environment]:
    root = config if target.is_relative_to(config) else data
    for parent in target.parents:
        if parent == root:
            break
        if parent.is_symlink() or (parent.exists() and not parent.is_dir()):
            raise SystemExit(f"Manage this Nautilus theme destination manually: {parent}")
    if target.is_symlink():
        original = files.get(target)
        if not original or not original.is_symlink() or os.readlink(target) != os.readlink(original):
            raise SystemExit(f"Refusing to replace a custom symlink: {target}")
    elif target.exists() and not target.is_file():
        raise SystemExit(f"Refusing to replace a non-file: {target}")

contents = {}
for target, original in files.items():
    if original.is_symlink():
        if not original.resolve().is_relative_to(theme.resolve()) or not original.is_file():
            raise SystemExit(f"Invalid bundled icon alias: {original}")
        contents[target] = None
    else:
        contents[target] = original.read_bytes()

css_text = css.read_text() if css.exists() else ""
import_line = '@import url("../nautilus/wille/filechooser-gtk4.css");'
if import_line not in css_text.splitlines():
    css_text = import_line + "\n" + css_text
contents[css] = css_text.encode()

# environment.d expands these at login. Keep other GTK 3 modules and any
# unrelated settings in this dedicated fragment; never alter GTK_MODULES.
env_text = environment.read_text() if environment.exists() else ""
env_lines = [line for line in env_text.splitlines()
             if not line.lstrip().startswith("GTK3_MODULES=")]
env_lines.append('GTK3_MODULES="${GTK3_MODULES:+${GTK3_MODULES}:}${XDG_CONFIG_HOME:-${HOME}/.config}/nautilus/wille/filechooser-gtk3.so"')
contents[environment] = ("\n".join(env_lines) + "\n").encode()

for target, content in contents.items():
    if content is None and target.is_symlink():
        continue
    if content is not None and target.is_file() and target.read_bytes() == content:
        continue
    if sys.argv[5] == "true" and (target.exists() or target.is_symlink()):
        root = config if target.is_relative_to(config) else data
        saved = backup / ("config" if root == config else "data") / target.relative_to(root)
        saved.parent.mkdir(parents=True, exist_ok=True)
        if saved.exists() or saved.is_symlink():
            raise SystemExit(f"A Nautilus theme backup already exists: {saved}")
        shutil.copy2(target, saved, follow_symlinks=False)
    target.parent.mkdir(parents=True, exist_ok=True)
    if content is None:
        descriptor, temporary = tempfile.mkstemp(prefix=".wille-", dir=target.parent)
        os.close(descriptor)
        Path(temporary).unlink()
        try:
            Path(temporary).symlink_to(os.readlink(files[target]))
            os.replace(temporary, target)
        finally:
            Path(temporary).unlink(missing_ok=True)
        continue
    mode = stat.S_IMODE(target.stat().st_mode) if target.exists() else 0o644
    descriptor, temporary = tempfile.mkstemp(prefix=".wille-", dir=target.parent)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            os.fchmod(stream.fileno(), mode)
            stream.write(content)
        os.replace(temporary, target)
    finally:
        Path(temporary).unlink(missing_ok=True)
PY
    ok "Nautilus theme installed. Log out and back in to load the file-dialog module."
}

install_lock_background() {
    local bundled="$CLONE_DIR/assets/wallpapers/Wille1.png"
    local output="$CONFIG_HOME/hypr/lockbg.png"

    log "Installing the bundled Wille wallpaper for Hyprlock…"
    if [[ -s "$bundled" ]] && install -m 644 "$bundled" "$output"; then
        ok "Installed Hyprlock background: $output"
        return 0
    fi

    warn "Wille1.png is unavailable; Hyprlock will use its configured solid-color fallback."
}

warn_legacy_pam() {
    if [[ -e /etc/pam.d/qs-lock ]]; then
        warn "Legacy /etc/pam.d/qs-lock remains from an older Wille install. It is no longer used; review and remove it manually after confirming no local service depends on it."
    fi
}

# Render the installer-owned options module atomically, without ever modifying
# preserved user.lua. Re-rendering false values also removes stale --vm state.
write_wille_options() {
    local target="$1"
    local report_changes="${2:-true}"
    local vm_software_gl=false boot_wallpaper=false target_dir tmp

    $VM_GL_TWEAKS && vm_software_gl=true
    $BOOT_WALLPAPER_VM && boot_wallpaper=true

    target_dir=$(dirname -- "$target")
    mkdir -p "$target_dir"
    tmp=$(mktemp "$target_dir/.wille_options.lua.XXXXXX")
    {
        printf '%s\n' '-- Managed by the Wille installer. Personal settings belong in user.lua.'
        printf '%s\n' 'return {'
        printf '    vm_software_gl = %s,\n' "$vm_software_gl"
        printf '    boot_wallpaper = %s,\n' "$boot_wallpaper"
        printf '%s\n' '}'
    } >"$tmp"
    chmod 644 "$tmp"
    mv -f "$tmp" "$target"

    if [[ "$report_changes" == "true" ]]; then
        ok "Prepared installer options: vm_software_gl=$vm_software_gl, boot_wallpaper=$boot_wallpaper."
    fi
}

# ─── Shell config (.bashrc with welcome banner) ────────────────────
# The list of programs Wille calls, kept beside the shell so the health check can look for them.
deploy_commands_list() {
    local list="$CLONE_DIR/packages/commands.txt"
    [[ -r "$list" ]] || return 0
    install -Dm644 -- "$list" "$CONFIG_HOME/quickshell/commands.txt" \
        || warn "Could not copy the list of programs; the health check will not look for them."
}

deploy_shell_config() {
    $INSTALL_BASHRC || { warn "Skipping .bashrc installation."; return; }

    local bashrc_src="$CLONE_DIR/config/bash/.bashrc"
    local bashrc_dest="$HOME/.bashrc"

    [[ -f "$bashrc_src" ]] || { warn "No bundled .bashrc found in repo."; return; }

    # Inspect the entry itself, including dangling links, without following it.
    if [[ -e "$bashrc_dest" && ! -f "$bashrc_dest" && ! -L "$bashrc_dest" ]]; then
        fatal "Refusing to replace unexpected .bashrc destination: $bashrc_dest"
    fi
    if [[ -L "$bashrc_dest" || -f "$bashrc_dest" ]]; then
        if $BACKUP_OLD; then
            mkdir -p "$BACKUP_DIR"
            [[ ! -e "$BACKUP_DIR/.bashrc" && ! -L "$BACKUP_DIR/.bashrc" ]] \
                || fatal "A .bashrc backup already exists: $BACKUP_DIR/.bashrc"
            cp -a -- "$bashrc_dest" "$BACKUP_DIR/.bashrc"
            REC_BASHRC=yes
            log "Backed up existing ~/.bashrc"
        fi
    fi

    log "Installing Wille .bashrc (welcome banner enabled)…"
    local bashrc_stage
    bashrc_stage=$(mktemp "$HOME/.bashrc.XXXXXX")
    if ! install -m 644 -- "$bashrc_src" "$bashrc_stage" \
        || ! mv -fT -- "$bashrc_stage" "$bashrc_dest"; then
        rm -f -- "$bashrc_stage"
        fatal "Could not replace .bashrc: $bashrc_dest"
    fi

    # Create empty user override if missing
    if [[ ! -f "$HOME/.bashrc.local" ]]; then
        cat > "$HOME/.bashrc.local" <<'OVR'
# Wille user overrides — never touched by updates.
# Put your personal aliases, functions, exports here.
#
# Examples:
#   alias ll='ls -la'
#   export EDITOR=nano
#   export PATH="$PATH:$HOME/.local/bin"
OVR
        ok "Created empty ~/.bashrc.local for your personal overrides."
    fi

    ok "Bashrc installed."
}

# ─── Wallpapers & Pictures dir ─────────────────────────────────────
setup_user_dirs() {
    mkdir -p "$HOME/Pictures/wallpapers" "$HOME/Screenshots"
    if $INSTALL_WALLPAPERS && [[ -d "$CLONE_DIR/assets/wallpapers" ]]; then
        log "Installing default wallpapers…"
        cp -n "$CLONE_DIR/assets/wallpapers/"* "$HOME/Pictures/wallpapers/" 2>/dev/null || true
    fi
}

# ─── Services ──────────────────────────────────────────────────────
enable_services() {
    $ENABLE_SERVICES || { warn "Skipping service activation."; return; }
    log "Enabling system services…"
    local other
    if ! systemctl is-enabled --quiet NetworkManager.service 2>/dev/null && other=$(other_network_manager); then
        warn "NetworkManager is not turned on: $other already manages the network here, and two managers cut the connection. The Wi-Fi panel needs NetworkManager: switch when you are ready (sudo systemctl disable --now $other; sudo systemctl enable --now NetworkManager)."
    else
        sudo systemctl enable --now NetworkManager.service 2>/dev/null || warn "NetworkManager: skipped."
    fi
    sudo systemctl enable --now bluetooth.service 2>/dev/null || warn "Bluetooth: skipped."
    sudo systemctl enable --now power-profiles-daemon.service 2>/dev/null || warn "Power profiles: skipped (no daemon: the Control Center says so)."
    # Printing and scanning: on demand for CUPS (the socket starts it when a program prints), and
    # Avahi so that network printers and scanners are found without typing an address.
    if pacman -Q cups >/dev/null 2>&1; then
        sudo systemctl enable --now cups.socket 2>/dev/null || warn "Printing: cups.socket skipped."
    fi
    if pacman -Q avahi >/dev/null 2>&1; then
        sudo systemctl enable --now avahi-daemon.service 2>/dev/null || warn "Printer discovery: avahi skipped."
    fi
    log "Enabling user audio services…"
    systemctl --user enable --now pipewire pipewire-pulse wireplumber 2>/dev/null || warn "pipewire: skipped (this is fine if you'll start it from the session)."
}


# Command suggestions in the terminal, like fish or Garuda: ble.sh, built from one pinned commit
# so that what runs is what was read. It lives in ~/.local/share/blesh and is loaded by .bashrc.
# A failure here only costs the suggestions: the terminal works as before.
BLESH_URL="https://github.com/akinomyoga/ble.sh.git"
BLESH_COMMIT="152942758f567e51fd17bdc7b3783d27b3c476aa"

install_blesh() {
    [[ "${WILLE_SKIP_BLESH:-0}" != 1 ]] || return 0
    local dest="${XDG_DATA_HOME:-$HOME/.local/share}/blesh" tool work
    if [[ -r "$dest/ble.sh" && "$(cat -- "$dest/.wille-pin" 2>/dev/null)" == "$BLESH_COMMIT" ]]; then
        ok "Command suggestions (ble.sh) are already installed"
        return 0
    fi
    for tool in git make gawk; do
        if ! command -v "$tool" >/dev/null 2>&1; then
            warn "Command suggestions skipped: $tool is missing."
            return 0
        fi
    done
    log "Installing command suggestions (ble.sh ${BLESH_COMMIT:0:7})…"
    work=$(mktemp -d) || return 0
    if (
        set -e
        cd "$work"
        git init -q src
        cd src
        git remote add origin "$BLESH_URL"
        git fetch -q --depth 1 origin "$BLESH_COMMIT"
        git checkout -q FETCH_HEAD
        git submodule update -q --init --depth 1
        make -s install INSDIR="$dest"
    ) >/dev/null 2>&1; then
        printf '%s\n' "$BLESH_COMMIT" >"$dest/.wille-pin"
        ok "Command suggestions installed (turn them off with terminal-suggest = off in wille.conf)"
    else
        warn "Command suggestions could not be installed (no network?). The terminal works without them."
    fi
    rm -rf -- "$work"
}

# Short commands for the helpers.
deploy_cli_links() {
    local pair name target link
    mkdir -p "$HOME/.local/bin"
    for pair in wille:wille.sh wille-update:wille-update.sh wille-log:wille-log.sh wille-keyboard:wille-keyboard.sh wille-settings:wille-settings.sh; do
        name=${pair%%:*}; target="$CONFIG_HOME/quickshell/${pair#*:}"
        link="$HOME/.local/bin/$name"
        [[ -f "$target" ]] || continue
        [[ -L "$link" || -e "$link" ]] && rm -f "$link"
        ln -s "$target" "$link" && ok "Symlinked $name: $link"
    done
    # Quick Share is gone (KDE Connect replaced it): drop its old command link.
    if [[ -L "$HOME/.local/bin/qshare" ]]; then rm -f "$HOME/.local/bin/qshare"; fi

    if ! echo "$PATH" | tr ':' '\n' | grep -qFx "$HOME/.local/bin"; then
        warn "\$HOME/.local/bin is not in your PATH."
        warn "Add this line to ~/.bashrc.local:"
        warn "  export PATH=\"\$HOME/.local/bin:\$PATH\""
    fi
}

# ─── Final message ─────────────────────────────────────────────────
finalize() {
    echo
    ok "${C_BOLD}Installation complete!${C_RESET}"
    echo
    echo "  ${C_BOLD}Next steps:${C_RESET}"
    if $NEEDS_REBOOT; then
        echo "    1. Restart the computer (a graphics driver was installed), then log in."
    else
        echo "    1. Reboot or log out, then log back into Hyprland."
    fi
    if $VM_GL_TWEAKS; then
        echo "    - VirtualBox/software-GL: from TTY login, prefer: exec start-hyprland"
        echo "      (bare Hyprland prints a warning; start-hyprland sets session properly)."
    fi
    echo "    2. Customise via ~/.config/hypr/user.lua — keep personal changes out of hyprland.lua."
    echo "    3. Bashrc personal overrides go in ~/.bashrc.local"
    echo "    4. Wallpapers go in ~/Pictures/wallpapers/ (use SUPER+P to pick one)."
    if ${INSTALL_SDDM_THEME:-false}; then
        echo "    5. SDDM is now the only login screen, with the Wille theme, and it starts"
        echo "       Hyprland. The lock at login is skipped after a password login; set"
        echo "       WILLE_LOCK_ON_START=always in user.lua to keep it."
    fi
    echo "    6. The first Hyprland start asks which keyboard you have (press the key"
    echo "       labelled A). Ask again with: ~/.config/quickshell/wille-keyboard.sh --retest"
    if $LEGACY_USER_CONF_ACTIVE; then
        echo
        echo "  ${C_BOLD}Legacy Hyprland override reminder:${C_RESET}"
        echo "    $CONFIG_HOME/hypr/user.conf was preserved but remains dormant under Lua."
        echo "    Your existing $CONFIG_HOME/hypr/user.lua remains active and was not rewritten."
        echo "    Translate any remaining settings into user.lua, then archive user.conf."
        if $BACKUP_OLD; then
            echo "    Backup copy: $BACKUP_DIR/hypr/user.conf"
        fi
    fi
    if [[ -d "$BACKUP_DIR" ]]; then
        echo
        echo "  ${C_BOLD}Backup of your old configs:${C_RESET}"
        echo "    $BACKUP_DIR"
    fi
    echo
    echo "  ${C_BOLD}Docs & support:${C_RESET}"
    echo "    https://github.com/pommedepains/Wille#readme"
    echo
}

# ─── Settings from another computer ─────────────────────────────────
# An archive made by `wille settings --export` (wille-settings-DATE.tar.gz) in the home directory
# or in Downloads is offered once, on a computer that has no settings of its own yet.
newest_settings_archive() {
    local dir file newest=""
    for dir in ${WILLE_SETTINGS_SEARCH:-"$HOME" "$HOME/Downloads"}; do
        for file in "$dir"/wille-settings-*.tar.gz; do
            [[ -f "$file" ]] || continue
            [[ -z "$newest" || "$file" -nt "$newest" ]] && newest="$file"
        done
    done
    [[ -n "$newest" ]] && printf '%s' "$newest"
    return 0
}

offer_settings_import() {
    local archive helper="$CONFIG_HOME/quickshell/wille-settings.sh"
    $SETTINGS_FRESH || return 0
    [[ -x "$helper" ]] || return 0
    archive=$(newest_settings_archive)
    [[ -n "$archive" ]] || return 0
    ask_yn "Your settings from another computer were found ($archive). Restore them?" y || return 0
    "$helper" --import "$archive" >/dev/null && ok "Your settings were restored from $archive." \
        || warn "The settings could not be restored from $archive (the desktop starts on its defaults)."
}

# ─── Migration from the former "Tsugumori" name ─────────────────────
# Earlier releases used the name "tsugumori" for data, fonts, Nautilus assets
# and the GTK file-dialog module. Move what the user created, and remove only
# files that the installer itself created under the old name.
legacy_backup_and_remove() {
    local path="$1" root="$2" kind="$3" rel saved
    [[ -e "$path" || -L "$path" ]] || return 0
    if $BACKUP_OLD; then
        rel="${path#"$root"/}"
        saved="$BACKUP_DIR/$kind/$rel"
        mkdir -p -- "$(dirname -- "$saved")"
        if [[ ! -e "$saved" && ! -L "$saved" ]]; then
            cp -a -- "$path" "$saved" || warn "Could not back up $path before removing it."
        fi
    fi
    rm -rf -- "$path"
}

# User data (notes, clipboard history) is moved, never deleted.
migrate_legacy_data() {
    local data_home="${XDG_DATA_HOME:-$HOME/.local/share}"
    local old="$data_home/tsugumori" new="$data_home/wille"
    [[ -e "$old" || -L "$old" ]] || return 0
    if [[ -e "$new" || -L "$new" ]]; then
        warn "Both $old and $new exist; leaving the old data untouched."
        return 0
    fi
    log "Migrating notes and clipboard history to $new..."
    if mv -- "$old" "$new"; then
        ok "Moved $old to $new."
    else
        warn "Could not move $old; your notes and clipboard history stay at the old path."
    fi
}

# Run after deploy_configs: the preserved Settings.qml still holds the old
# default accent. Replace only that exact default, never a custom colour.
migrate_legacy_user_files() {
    local settings="$CONFIG_HOME/quickshell/settings/Settings.qml"
    if [[ -f "$settings" && ! -L "$settings" ]] \
        && grep -q 'curtainColor: "#cc1515"' "$settings"; then
        sed -i 's/curtainColor: "#cc1515"/curtainColor: "#1ec8f0"/' "$settings" \
            && ok "Updated the legacy curtain colour in Settings.qml to the Wille accent."
    fi
    local file
    for file in "$CONFIG_HOME/hypr/user.lua" "$CONFIG_HOME/hypr/user.conf" "$HOME/.bashrc.local"; do
        [[ -f "$file" ]] || continue
        if grep -qi 'tsugumori' "$file"; then
            warn "$file still mentions \"tsugumori\". It is yours and was not changed; rename those entries (IPC target: willeShell)."
        fi
    done
}

# Run after the new fonts and Nautilus assets are in place.
cleanup_legacy_install() {
    local data_home="${XDG_DATA_HOME:-$HOME/.local/share}"

    if [[ -e "$data_home/fonts/Tsugumori" ]]; then
        legacy_backup_and_remove "$data_home/fonts/Tsugumori" "$data_home" data
        command -v fc-cache >/dev/null 2>&1 && fc-cache -f "$data_home/fonts" >/dev/null 2>&1 || true
        ok "Removed the old bundled font folder."
    fi

    [[ -n "${HOME:-}" ]] && rm -rf -- "$HOME/.cache/tsugumori"
    [[ -n "${XDG_RUNTIME_DIR:-}" && -d "$XDG_RUNTIME_DIR/tsugumori" ]] \
        && rm -rf -- "$XDG_RUNTIME_DIR/tsugumori"

    ${INSTALL_NAUTILUS:-false} || return 0

    legacy_backup_and_remove "$CONFIG_HOME/nautilus/tsugumori" "$CONFIG_HOME" config
    legacy_backup_and_remove "$data_home/nautilus-python/extensions/tsugumori.py" "$data_home" data
    legacy_backup_and_remove "$CONFIG_HOME/environment.d/80-tsugumori-filechooser.conf" "$CONFIG_HOME" config

    local css="$CONFIG_HOME/gtk-4.0/gtk.css"
    if [[ -f "$css" && ! -L "$css" ]] && grep -q 'nautilus/tsugumori/' "$css"; then
        if $BACKUP_OLD; then
            mkdir -p -- "$BACKUP_DIR/config/gtk-4.0"
            [[ -e "$BACKUP_DIR/config/gtk-4.0/gtk.css" ]] || cp -a -- "$css" "$BACKUP_DIR/config/gtk-4.0/gtk.css"
        fi
        sed -i '\|nautilus/tsugumori/|d' "$css"
        ok "Removed the old GTK 4 file-dialog import."
    fi
}

# ─── SDDM login theme ───────────────────────────────────────────────
# The theme is the login face of Wille: the same black frame, clock and
# date-time group as the lock screen. After a password login at SDDM the lock
# is skipped (config/quickshell/lock-on-start.sh), so the password is asked once.
# Only a folder and a drop-in that Wille owns are written; nothing else under
# /etc/sddm* is edited. Both locations can be redirected for tests.
deploy_sddm_theme() {
    ${INSTALL_SDDM_THEME:-false} || return 0

    local themes_dir="${WILLE_SDDM_THEMES_DIR:-/usr/share/sddm/themes}"
    local conf_dir="${WILLE_SDDM_CONF_DIR:-/etc/sddm.conf.d}"
    local src="$CLONE_DIR/config/sddm/wille"
    local dest="$themes_dir/wille"
    local file

    for file in Main.qml Dtg.js theme.conf metadata.desktop; do
        [[ -f "$src/$file" ]] || { warn "SDDM theme skipped: $src/$file is missing."; return 0; }
    done

    log "Installing the SDDM login theme..."
    sudo rm -rf -- "$dest" || { warn "SDDM theme skipped: could not clear $dest."; return 0; }
    sudo install -d -m755 -- "$dest" "$conf_dir" \
        || { warn "SDDM theme skipped: could not create its folders."; return 0; }
    for file in Main.qml Dtg.js theme.conf metadata.desktop; do
        sudo install -m644 -- "$src/$file" "$dest/$file" \
            || { warn "SDDM theme skipped: could not copy $file."; return 0; }
    done
    printf '[Theme]\nCurrent=wille\n' | sudo tee "$conf_dir/10-wille.conf" >/dev/null \
        || { warn "SDDM theme copied, but the drop-in could not be written."; return 0; }
    REC_SDDM_THEME=yes
    # A copy beside the shell: the health check compares the installed theme with it, and
    # `wille sddm` installs from it (the clone is gone by then).
    for file in Main.qml Dtg.js theme.conf metadata.desktop; do
        install -Dm644 -- "$src/$file" "$CONFIG_HOME/wille/sddm-theme/$file" \
            || warn "Could not keep a copy of $file for the health check."
    done

    # A later or higher-priority setting wins over the drop-in.
    local other
    other=$(grep -rlE '^[[:space:]]*Current[[:space:]]*=' \
        "${WILLE_SDDM_MAIN_CONF:-/etc/sddm.conf}" "$conf_dir" 2>/dev/null \
        | grep -v -- '/10-wille.conf$' || true)
    if [[ -n "$other" ]]; then
        warn "Another file also sets the SDDM theme and may override Wille:"
        printf '      %s\n' $other
    fi
    ok "SDDM theme installed. It appears at the next login screen."
}

# ─── Keyboard layout from the console keymap ────────────────────────
# A French or US keymap in /etc/vconsole.conf already says which keyboard this
# is, so the first-start question is skipped and the password typed at SDDM on
# the very first login is on the right layout. Anything else is left to the
# question. Only the X11/SDDM layout is touched, and only when SDDM was chosen.
# A second entry on the login screen: Hyprland without the desktop shell, for the day the shell
# does not start. It only turns safe mode on (scripts/wille-safe.sh --session).
install_safe_session() {
    ${INSTALL_SDDM_THEME:-false} || return 0
    local dir="${WILLE_SESSIONS_DIR:-/usr/share/wayland-sessions}" script="$CONFIG_HOME/quickshell/scripts/wille-safe.sh"
    if [[ "$script" == *[[:space:]\"\'\\\$]* ]]; then
        warn "The login-screen entry for safe mode is skipped: $script has a space or a special character."
        return 0
    fi
    [[ -d "$dir" ]] || return 0
    printf '[Desktop Entry]\nName=Wille (safe mode)\nComment=Hyprland without the desktop shell panels, for when the desktop does not start\nExec=%s --session\nType=Application\n' "$script" \
        | sudo tee "$dir/wille-safe.desktop" >/dev/null \
        && { REC_SAFE_SESSION="$dir/wille-safe.desktop"; ok "The login screen also offers Wille (safe mode)."; } \
        || warn "Could not write the safe-mode entry of the login screen."
}

seed_keyboard_layout() {
    local helper="$CONFIG_HOME/quickshell/wille-keyboard.sh" layout
    [[ -x "$helper" ]] || return 0
    if ${INSTALL_SDDM_THEME:-false}; then
        layout=$("$helper" --seed 2>/dev/null) || layout=""
    else
        layout=$(WILLE_KEYBOARD_SKIP_SYSTEM=1 "$helper" --seed 2>/dev/null) || layout=""
    fi
    case "$layout" in
        fr) ok "Keyboard: AZERTY, taken from the console keymap. The first-start question is skipped." ;;
        us) ok "Keyboard: QWERTY, taken from the console keymap. The first-start question is skipped." ;;
        *)  log "Keyboard: the console keymap does not say; Hyprland will ask once at the first start." ;;
    esac
}

# ─── One way in: SDDM, then Hyprland ────────────────────────────────
# The machine must reach the Wille desktop by one path only. That means booting
# to the graphical target (not a text console), SDDM as the one enabled display
# manager, and no shell profile that also starts a compositor. Only systemd
# state is changed, and what is turned off is named; a profile line that starts
# Hyprland is neutralised in place (a backup is kept when backups are on).
OTHER_DISPLAY_MANAGERS=(gdm lightdm lxdm ly greetd plasmalogin cosmic-greeter slim xdm lemurs)

neutralise_profile_launchers() {
    local profile line_count backup_name
    local profiles=("$HOME/.bash_profile" "$HOME/.zprofile" "$HOME/.zlogin" "$HOME/.profile")
    local launcher='^[[:space:]]*(exec[[:space:]]+)?((start-)?[Hh]yprland|uwsm[[:space:]]+(start|check)[^#]*[Hh]yprland)([[:space:]]|$)'

    for profile in "${profiles[@]}"; do
        [[ -f "$profile" && ! -L "$profile" ]] || continue
        line_count=$(grep -cE "$launcher" "$profile" 2>/dev/null || true)
        [[ "${line_count:-0}" -gt 0 ]] || continue
        if $BACKUP_OLD; then
            mkdir -p "$BACKUP_DIR"
            backup_name="login-profile$(basename -- "$profile")"
            [[ -e "$BACKUP_DIR/$backup_name" ]] || cp -a -- "$profile" "$BACKUP_DIR/$backup_name"
            REC_PROFILES+=("$profile|$backup_name")
        fi
        # ":" keeps an "if ...; then <launch>; fi" block valid shell.
        sed -E -i "s/${launcher}.*/: # Disabled by Wille (SDDM starts Hyprland): &/" "$profile" \
            || { warn "Could not edit $profile; remove its Hyprland launch line by hand."; continue; }
        ok "Hyprland no longer starts from $profile (SDDM starts it)."
    done
}

enforce_sddm_login() {
    ${INSTALL_SDDM_THEME:-false} || return 0

    local dm state getty_dir
    log "Making SDDM the only way into the desktop..."

    REC_PREV_TARGET=$(systemctl get-default 2>/dev/null || true)
    state=$(systemctl is-enabled sddm.service 2>/dev/null || true)
    if [[ "$state" == enabled* ]]; then REC_SDDM_WAS_ENABLED=yes; else REC_SDDM_WAS_ENABLED=no; fi

    if [[ "$(systemctl get-default 2>/dev/null)" != "graphical.target" ]]; then
        sudo systemctl set-default graphical.target >/dev/null 2>&1 \
            && ok "Boot target set to graphical (it was a text console)." \
            || warn "Could not set the graphical boot target; run: sudo systemctl set-default graphical.target"
    fi

    for dm in "${OTHER_DISPLAY_MANAGERS[@]}"; do
        state=$(systemctl is-enabled "$dm.service" 2>/dev/null || true)
        [[ "$state" == enabled* ]] || continue
        if sudo systemctl disable "$dm.service" >/dev/null 2>&1; then
            REC_DISABLED_DMS+=("$dm")
            ok "Disabled the $dm login manager."
        else
            warn "Could not disable $dm.service; run: sudo systemctl disable $dm.service"
        fi
    done

    sudo systemctl enable --force sddm.service >/dev/null 2>&1 \
        && ok "SDDM is the enabled login manager." \
        || warn "Could not enable SDDM; run: sudo systemctl enable --force sddm.service"

    getty_dir="${WILLE_GETTY_DROPIN_DIR:-/etc/systemd/system}"
    if compgen -G "$getty_dir/getty@tty*.service.d/*.conf" >/dev/null; then
        if grep -lsE 'autologin|--skip-login' "$getty_dir"/getty@tty*.service.d/*.conf >/dev/null 2>&1; then
            warn "A text-console autologin is configured under $getty_dir/getty@tty*.service.d/. Remove it if you do not want the console to log in by itself."
        fi
    fi

    neutralise_profile_launchers
}

# ─── Installed version, install record, backup manifest ─────────────
# wille-update.sh compares the recorded commit with the repository.
record_installed_version() {
    local src commit=unknown dirty=no repo="$REPO_URL" branch="$REPO_BRANCH" found
    src="${LOCAL_SOURCE:-$CLONE_DIR}"
    if command -v git >/dev/null 2>&1 && git -C "$src" rev-parse --git-dir >/dev/null 2>&1; then
        commit=$(git -C "$src" rev-parse HEAD 2>/dev/null) || commit=unknown
        [[ -z "$(git -C "$src" status --porcelain 2>/dev/null)" ]] || dirty=yes
        if [[ -n "$LOCAL_SOURCE" ]]; then
            found=$(git -C "$src" remote get-url origin 2>/dev/null) && repo="$found"
            found=$(git -C "$src" symbolic-ref --short HEAD 2>/dev/null) && branch="$found"
        fi
    fi
    # An archive (zip) has no git history; it carries its commit in the COMMIT file.
    if [[ "$commit" == unknown && -r "$src/COMMIT" ]]; then
        found=$(head -n 1 "$src/COMMIT" 2>/dev/null)
        [[ "$found" =~ ^[0-9a-f]{40}$ ]] && commit="$found"
    fi
    mkdir -p -- "$STATE_DIR" || return 0
    {
        printf 'commit=%s\n' "$commit"
        printf 'repo=%s\n' "$repo"
        printf 'branch=%s\n' "$branch"
        printf 'dirty=%s\n' "$dirty"
        printf 'date=%s\n' "$(date --iso-8601=seconds)"
    } >"$STATE_DIR/installed-version" || true
}

# Hashes of every regular file in the backup, so --test-restore can tell whether
# the backup is still what it was.
write_backup_manifest() {
    [[ -d "$BACKUP_DIR" ]] || return 0
    ( cd "$BACKUP_DIR" && find . -type f ! -name MANIFEST.sha256 -print0 | sort -z \
        | xargs -0 -r sha256sum >MANIFEST.sha256 ) 2>/dev/null || warn "Could not write the backup manifest."
}

# Everything --rollback needs to know, one "key=value" per line.
write_install_record() {
    local item
    mkdir -p -- "$STATE_DIR" || return 0
    {
        printf 'date=%s\n' "$(date --iso-8601=seconds)"
        printf 'config_home=%s\n' "$CONFIG_HOME"
        printf 'backup_enabled=%s\n' "$($BACKUP_OLD && echo yes || echo no)"
        [[ -d "$BACKUP_DIR" ]] && printf 'backup_dir=%s\n' "$BACKUP_DIR"
        for item in "${REC_BACKED_UP[@]}"; do printf 'backed_up=%s\n' "$item"; done
        for item in "${REC_FRESH[@]}"; do printf 'fresh=%s\n' "$item"; done
        printf 'bashrc_backed_up=%s\n' "$REC_BASHRC"
        printf 'sddm_theme=%s\n' "$REC_SDDM_THEME"
        printf 'sddm_themes_dir=%s\n' "${WILLE_SDDM_THEMES_DIR:-/usr/share/sddm/themes}"
        printf 'sddm_conf_dir=%s\n' "${WILLE_SDDM_CONF_DIR:-/etc/sddm.conf.d}"
        [[ -n "$REC_PREV_TARGET" ]] && printf 'prev_target=%s\n' "$REC_PREV_TARGET"
        [[ -n "$REC_SDDM_WAS_ENABLED" ]] && printf 'sddm_was_enabled=%s\n' "$REC_SDDM_WAS_ENABLED"
        for item in "${REC_DISABLED_DMS[@]}"; do printf 'disabled_dm=%s\n' "$item"; done
        for item in "${REC_PROFILES[@]}"; do printf 'profile=%s\n' "$item"; done
        [[ -n "$REC_NVIDIA_CONF" ]] && printf 'nvidia_modprobe=%s\n' "$REC_NVIDIA_CONF"
        [[ -n "$REC_SAFE_SESSION" ]] && printf 'safe_session=%s\n' "$REC_SAFE_SESSION"
    } >"$STATE_DIR/last-install" || warn "Could not write the install record; --rollback will not be available."
    write_backup_manifest
}

record_value() { { sed -n "s/^$1=//p" "$STATE_DIR/last-install" 2>/dev/null || true; } | head -n 1; }
record_values() { sed -n "s/^$1=//p" "$STATE_DIR/last-install" 2>/dev/null || true; }

log_event() {
    local helper="$CONFIG_HOME/quickshell/wille-log.sh"
    [[ -x "$helper" ]] && "$helper" "$@" 2>/dev/null || true
}

# ─── Rollback ───────────────────────────────────────────────────────
# Undoes what the last install changed, and nothing else. Nothing is deleted:
# what is in the way is moved next to where it was, with a ".wille-rolled-back"
# suffix. Packages stay installed.
rollback_install() {
    local record="$STATE_DIR/last-install"
    [[ -f "$record" ]] || fatal "No installation record at $record; there is nothing to roll back."
    # WILLE_ALLOW_ROOT=1 exists for the test suite, which runs as root in a container.
    [[ $EUID -ne 0 || "${WILLE_ALLOW_ROOT:-}" == 1 ]] || fatal "Do not run this as root; sudo is used where needed."

    local backup_dir stamp name item dm profile backup_name themes conf prev_target target_now
    backup_dir=$(record_value backup_dir)
    stamp=$(date +%Y%m%d-%H%M%S)

    echo
    log "This will undo the installation made on $(record_value date):"
    if [[ -n "$backup_dir" && -d "$backup_dir" ]]; then
        echo "    - put back the configs saved in $backup_dir"
    else
        echo "    - NO config backup exists, so the configs cannot be put back (the Wille ones are moved aside)"
    fi
    [[ "$(record_value sddm_theme)" == yes ]] && echo "    - remove the Wille SDDM theme"
    prev_target=$(record_value prev_target)
    [[ -n "$prev_target" ]] && echo "    - boot target back to ${prev_target}"
    for dm in $(record_values disabled_dm); do echo "    - turn the $dm login manager back on"; done
    [[ "$(record_value sddm_was_enabled)" == no ]] && echo "    - turn SDDM off again"
    [[ -n "$(record_value nvidia_modprobe)" ]] && echo "    - put aside the NVIDIA setting the installer wrote ($(record_value nvidia_modprobe))"
    echo "    Current files are moved aside (*.wille-rolled-back-$stamp), never deleted."
    echo "    Packages are not uninstalled."
    echo
    if ! $ASSUME_YES; then
        ask_yn "Roll back now?" n || { log "Nothing was changed."; return 0; }
    fi

    local config_home
    config_home=$(record_value config_home); [[ -n "$config_home" ]] || config_home="$CONFIG_HOME"

    # Managed folders: the Wille copy moves aside, the old one comes back.
    for name in $(record_values backed_up) $(record_values fresh); do
        if [[ -e "$config_home/$name" ]]; then
            mv -- "$config_home/$name" "$config_home/$name.wille-rolled-back-$stamp" \
                && log "Moved $name aside."
        fi
    done
    for name in $(record_values backed_up); do
        if [[ -e "$backup_dir/$name" ]]; then
            cp -a -- "$backup_dir/$name" "$config_home/$name" && ok "Restored $name."
        else
            warn "The backup of $name is missing from $backup_dir."
        fi
    done

    if [[ "$(record_value bashrc_backed_up)" == yes && -e "$backup_dir/.bashrc" ]]; then
        [[ -e "$HOME/.bashrc" ]] && mv -- "$HOME/.bashrc" "$HOME/.bashrc.wille-rolled-back-$stamp"
        cp -a -- "$backup_dir/.bashrc" "$HOME/.bashrc" && ok "Restored .bashrc."
    fi

    while IFS='|' read -r profile backup_name; do
        [[ -n "$profile" && -e "$backup_dir/$backup_name" ]] || continue
        [[ -e "$profile" ]] && mv -- "$profile" "$profile.wille-rolled-back-$stamp"
        cp -a -- "$backup_dir/$backup_name" "$profile" && ok "Restored $profile (Hyprland starts from it again)."
    done < <(record_values profile)

    # System side. Failures are reported, never fatal: the rest is already undone.
    if [[ "$(record_value sddm_theme)" == yes ]]; then
        themes=$(record_value sddm_themes_dir); conf=$(record_value sddm_conf_dir)
        sudo rm -rf -- "${themes:?}/wille" && sudo rm -f -- "${conf:?}/10-wille.conf" \
            && ok "Removed the Wille SDDM theme." || warn "Could not remove the SDDM theme."
        rm -rf -- "${CONFIG_HOME:?}/wille/sddm-theme"   # the health check's copy goes with it
    fi
    if [[ -n "$prev_target" ]]; then
        target_now=$(systemctl get-default 2>/dev/null || true)
        if [[ "$target_now" != "$prev_target" ]]; then
            sudo systemctl set-default "$prev_target" >/dev/null 2>&1 \
                && ok "Boot target is $prev_target again." \
                || warn "Could not set the boot target; run: sudo systemctl set-default $prev_target"
        fi
    fi
    if [[ "$(record_value sddm_was_enabled)" == no ]]; then
        sudo systemctl disable sddm.service >/dev/null 2>&1 && ok "SDDM turned off again." \
            || warn "Could not disable SDDM; run: sudo systemctl disable sddm.service"
    fi
    local safe_entry nvidia_conf
    safe_entry=$(record_value safe_session)
    if [[ -n "$safe_entry" && -f "$safe_entry" ]]; then
        sudo rm -f -- "$safe_entry" && ok "Removed the safe-mode entry of the login screen." || warn "Could not remove $safe_entry."
    fi
    nvidia_conf=$(record_value nvidia_modprobe)
    if [[ -n "$nvidia_conf" && -f "$nvidia_conf" ]]; then
        sudo mv -- "$nvidia_conf" "$nvidia_conf.wille-rolled-back-$stamp" \
            && ok "Put aside $nvidia_conf; the NVIDIA packages stay (sudo pacman -Rns nvidia-open nvidia-utils removes them)." \
            || warn "Could not move $nvidia_conf aside."
    fi
    for dm in $(record_values disabled_dm); do
        sudo systemctl enable --force "$dm.service" >/dev/null 2>&1 && ok "Login manager $dm is on again." \
            || warn "Could not enable $dm; run: sudo systemctl enable --force $dm.service"
    done

    mv -- "$record" "$record.rolled-back-$stamp"
    log_event ROUTINE INSTALLER "rolled back the installation of $(record_value date)"
    echo
    ok "${C_BOLD}Rollback complete.${C_RESET} Log out or reboot for the login screen change to show."
    echo "    Wille files that were in the way are beside the restored ones (*.wille-rolled-back-$stamp)."
}

# ─── Restore test ───────────────────────────────────────────────────
# Can this backup be restored? Looks, copies into a scratch folder, checks. Never
# touches the real configuration.
test_restore() {
    local dir="${TEST_RESTORE_DIR:-}" failures=0 warnings=0 tmp f n checked
    if [[ -z "$dir" ]]; then
        dir=$(record_value backup_dir)
        [[ -n "$dir" ]] || dir=$(ls -dt "$HOME"/.config-backup-* 2>/dev/null | head -n 1 || true)
    fi
    pass() { printf '  %s[PASS]%s %s\n' "$C_GREEN" "$C_RESET" "$*"; }
    fail() { printf '  %s[FAIL]%s %s\n' "$C_RED" "$C_RESET" "$*"; failures=$((failures + 1)); }
    note() { printf '  %s[WARN]%s %s\n' "$C_YELLOW" "$C_RESET" "$*"; warnings=$((warnings + 1)); }

    echo
    log "Restore test"
    [[ -n "$dir" && -d "$dir" ]] || { fail "no backup folder found${dir:+ (looked at $dir)}"; echo; return 1; }
    log "Backup: $dir"

    if [[ -f "$dir/MANIFEST.sha256" ]]; then
        n=$(wc -l <"$dir/MANIFEST.sha256")
        if ( cd "$dir" && sha256sum --check --quiet MANIFEST.sha256 >/dev/null 2>&1 ); then
            pass "all $n files match their recorded hashes"
        else
            fail "files differ from the hashes recorded at backup time (damaged or edited)"
        fi
    else
        note "no MANIFEST.sha256 in the backup (made by an older installer): contents cannot be verified"
    fi

    tmp=$(mktemp -d) || { fail "cannot create a scratch folder"; return 1; }
    if cp -a -- "$dir/." "$tmp/" 2>/dev/null && diff -rq -- "$dir" "$tmp" >/dev/null 2>&1; then
        pass "a trial restore into a scratch folder is identical to the backup"
    else
        fail "the trial restore into a scratch folder differs from the backup (disk full or unreadable files)"
    fi

    checked=0
    while IFS= read -r -d '' f; do
        checked=$((checked + 1))
        if command -v luac >/dev/null 2>&1; then
            luac -p -- "$f" 2>/dev/null || fail "Lua syntax error in ${f#"$tmp/"}"
        fi
    done < <(find "$tmp" -type f -name '*.lua' -print0)
    command -v luac >/dev/null 2>&1 && pass "$checked Lua files parse" || note "luac not installed: Lua files were not checked"

    checked=0
    while IFS= read -r -d '' f; do
        checked=$((checked + 1))
        bash -n -- "$f" 2>/dev/null || fail "shell syntax error in ${f#"$tmp/"}"
    done < <(find "$tmp" -type f -name '*.sh' -print0)
    pass "$checked shell scripts parse"

    n=0
    while IFS= read -r -d '' f; do
        [[ -e "$f" ]] || { n=$((n + 1)); note "dangling link ${f#"$tmp/"} -> $(readlink -- "$f")"; }
    done < <(find "$tmp" -type l -print0)
    (( n > 0 )) || pass "no dangling links"

    rm -rf -- "$tmp"
    echo
    if (( failures > 0 )); then
        err "Restore test: $failures problem(s). Do not rely on this backup."
        log_event PRIORITY INSTALLER "restore test failed: $failures problem(s) in $dir"
        return 1
    fi
    ok "Restore test passed${warnings:+ ($warnings warning(s))}. This backup can be restored."
    log_event ROUTINE INSTALLER "restore test passed for $dir"
    return 0
}

main() {
    if $ROLLBACK_MODE; then rollback_install; return; fi
    if $TEST_RESTORE_MODE; then test_restore; return; fi
    if $DRY_RUN; then dry_run_report; return; fi
    preflight
    collect_choices
    inspect_legacy_user_config
    ! $TAKE_SNAPSHOT || take_snapshot
    install_base
    clone_repo
    install_packages
    verify_dependencies
    install_apps
    install_gpu_drivers
    validate_font_assets
    validate_wallpaper_runtime
    write_wille_options "$CLONE_DIR/config/hypr/wille_options.lua"
    validate_lock_runtime
    validate_hyprland_config
    prepare_nautilus_theme
    deploy_configs
    migrate_legacy_data
    migrate_legacy_user_files
    deploy_nautilus_theme
    install_font_assets
    install_cursor_theme
    cleanup_legacy_install
    install_lock_background
    warn_legacy_pam
    deploy_sddm_theme
    install_safe_session
    enforce_sddm_login
    seed_keyboard_layout
    seed_default_apps
    offer_settings_import
    deploy_commands_list
    deploy_shell_config
    install_blesh
    setup_user_dirs
    deploy_cli_links
    enable_services
    open_phone_ports
    record_installed_version
    write_install_record
    log_event ROUTINE INSTALLER "installed $(sed -n 's/^commit=//p' "$STATE_DIR/installed-version" 2>/dev/null | cut -c1-7)"
    finalize
}

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
    main "$@"
fi
