# Controls and keybindings

## Desktop shortcuts

| Shortcut | Action |
|---|---|
| `SUPER` | Open the application menu |
| `SUPER + Tab` | Open the Control Center |
| `SUPER + F1` | Show every shortcut (the sheet; the ones you changed are marked) |
| `SUPER + N` | Open or close quick notes on the focused monitor |
| `SUPER + C` | Open or close clipboard history on the focused monitor |
| `SUPER + L` | Lock the session |
| `SUPER + T` | Open Kitty |
| `SUPER + ²` (the key under Esc) | Slide the drop-down terminal in or out |
| `SUPER + Return` | Show or hide the player |
| `SUPER + R` | Restart only the desktop shell |
| `CTRL + ALT + SHIFT + R` | Same restart, but it also works while the screen is locked or a panel holds the keyboard |
| `SUPER + P` | Open the wallpaper picker |
| `SUPER + H` | Minimize the active window to the taskbar |
| `SUPER + SHIFT + H` | Bring back the window minimized last |
| `SUPER + CTRL + H` | Open or close the taskbar by hand |
| `SUPER + Q` | Close the active window |
| `SUPER + F` | Toggle fullscreen |
| `ALT + Tab` | Cycle through windows |
| `ALT + 1`, `2`, `3`... | Switch workspace |
| `Print`, `ALT + SHIFT + S` | Screenshot of an area you draw (see "Screenshots") |
| `SHIFT + Print` | Screenshot of the whole screen |
| `CTRL + Print` | Read the text in an area you draw and copy it (see "Screenshots") |

## Control Center

Open the Control Center with `SUPER + Tab`. Its four areas provide:

- **Connection:** Wi-Fi and Bluetooth
- **Audio and display:** output selection, volume, mute, per-monitor brightness, the power profile, the GPU and the screens
- **Phone link:** KDE Connect (ping, find, send a file or the clipboard)
- **Notifications:** history grouped by application, actions, Do Not Disturb, and Clear All

Use `W`, `A`, `S`, `D` or the arrow keys to move. Press `Enter` or `Space` to
open the selected item, and press `Esc` to go back or close the menu.

From the center, press a direction to open that side. Inside a panel, use the
same keys to move through its controls.

Choose Brightness to adjust the monitor where the Control Center opened. Drag
or scroll over the slider, or use the left and right keys. Each monitor keeps
its own level for the current login session.

### Power profile

In the audio and display area, `Power` lists the profiles of power-profiles-daemon: power
saver, balanced and performance. Choose one and it applies at once; the active one is marked
ACTIVE, and the performance profile says LIMITED when the daemon reports that the machine
holds it back (a hot laptop, for instance). The installer enables
`power-profiles-daemon.service`. Without the daemon the panel says "Not available" instead of
offering buttons that do nothing. From a terminal: `scripts/power_ctl.py status` and
`scripts/power_ctl.py set balanced`.

Below the profiles the page lists the temperatures and speeds it can read without any privilege:
CPU temperature (k10temp, coretemp, zenpower or cpu_thermal), the fastest fan, and, with an NVIDIA
card and `nvidia-smi`, the GPU temperature, fan and power draw. A reading that is missing or not
a number is left out, and the page still opens when the daemon is absent but a sensor exists.
`scripts/power_ctl.py status` shows the same values under `sensors`.

## Phone link

The phone link lives in the Control Center (`SUPER + Tab`), on the left, alone in
its slot (it replaced Quick Share). It uses [KDE Connect](https://kdeconnect.kde.org/) in the
background; none of its windows is opened. The phones on the network are listed with their
link state and battery; choose one, then:

| Action | What it does |
|---|---|
| Ping the phone | a notification on the phone |
| Make it ring | the phone rings, to be found |
| Send a file | pick a file in a terminal file manager (yazi); it is sent and a notification says how it went |
| Send the clipboard | sends the text you copied last |
| Unpair | forgets the phone |

A phone seen for the first time shows Pair instead; accept the request on the phone. The list
refreshes every few seconds while the sub-menu is shown.

To use it, install the KDE Connect app on the phone (Android or iOS) and join the same Wi-Fi.
The installer lists the `kdeconnect` package; the daemon starts on demand. If the phone is
never found, the firewall must let ports 1714 to 1764 (TCP and UDP) through on the local
network (the installer offers to do it for `ufw` and `firewalld`). From a terminal:
`scripts/phone_ctl.py status|ping|ring|share|clipboard|pair|unpair`.

## Quick notes

`SUPER + N` opens the standalone drawer on the focused monitor. Pressing it
again closes it. From another monitor it moves the same drawer
there without changing your note. Escape, the top-right × button, or clicking outside
the drawer closes it.

Opening and closing use the shared cyan illustrated curtain.
The cyan hover and selection animations inside the note list are independent.

Choose `+ NEW NOTE`, then type a title and body. Rows use `01// title`
numbering. The selected row stays cyan; choosing another row lets the previous
row's fill retract. Use the separate X to delete a note and `UNDO` to restore
the last deletion. Undo survives closing the drawer, but ends when the shell
restarts.

Edits save automatically. `SAVING` means a write is pending; `SAVED` means the
latest edit has been acknowledged by storage. `SAVE FAILED` keeps your draft
in memory and offers Retry. Wait for `SAVED` before restarting the shell.

The COPY button beside the save status copies only the note body, not its title.

Notes are stored as private, unencrypted text at
`$XDG_DATA_HOME/wille/notes.json`, or
`~/.local/share/wille/notes.json` when that variable is unset. Notes do not
belong to the installed config or the Git repository.

The drawer uses the existing `Settings.scale`. Set
`WILLE_REDUCED_MOTION=1` in the desktop shell's launch environment to make
the drawer and row/button fill changes immediate. No new Settings fields are
required.

## Clipboard history

`SUPER + C` opens the clipboard drawer on the focused monitor. Press it again
to close, or use it on another monitor to move the drawer there. Escape and
the top-right × button also close it.

Search copied text and links, preview images, or filter to pinned entries.
Use the arrow keys to select an entry and `Ctrl + F` to focus search. Press
`Enter` from the search field or history list, or choose `USE`, to restore
the entry to the clipboard and close the drawer. Paste it in your application
as usual.

Pin entries to keep them out of automatic history cleanup, and they stay after a restart: `Ctrl + P`
(or the PIN button) pins or unpins the highlighted copy, and pinned copies are listed first, marked
`/ PIN`. Up to 40 can be pinned. Delete removes one
entry; Clear removes unpinned history after confirmation. `UNDO` restores
the latest deletion for 30 seconds.

History is stored locally in an unencrypted database at
`$XDG_DATA_HOME/wille/clipboard/history.sqlite3`, or
`~/.local/share/wille/clipboard/history.sqlite3` when that variable is
unset. This data is not part of the configuration or repository.

The clipboard panel is solid black with a light-on-dark palette. The old
`clipboardDark` option is gone; a leftover line in your `Settings.qml` is
ignored.

## Lock screen: messages and music

While the session is locked, a line at the bottom left says `3 MESSAGES HELD` in orange when
notifications arrived since the lock started: only the number, never their content. A second
line shows what is playing (`PLAYING // ARTIST - TITLE`, or `PAUSED`). The media keys (play,
pause, next, previous) act on that player without waking the password prompt. Fingerprint
unlock is not built in: it changes the PAM stack that guards the session, and a reader that
makes the password wait for its timeout is worse than none.

## Lock screen power controls

The bottom-right RESTART and SHUT DOWN buttons require a second press to
confirm. Choose CANCEL or press Escape to cancel. A failed power request leaves
the session locked and allows another password attempt. System permissions
determine whether shutdown or restart is available.

## Clocks and dates

All clocks use 24-hour time with seconds: the Waybar clock, the lock screen,
the notification timestamp, and the btop header. Click the Waybar clock to
switch to the date in military format, `01 Oct 2026`. Month and weekday names
are always English, whatever the session language. The lock screen and the
standby screen also show a date-time group: day, hour, minute, a time-zone
letter, month, and year, so 1 October 2026 at 19:35 in UTC+2 reads
`011935BOCT26`. Zulu (`Z`) is UTC, `A` to `I` are UTC+1 to +9, `K` to `M` are
+10 to +12, and `N` to `Y` are -1 to -12. Half-hour zones are rounded to the
nearest hour.

## Standby screen

A locked session rests on the standby screen: solid black, the time with
seconds, the date-time group, and the date, inside a chamfered frame. It has no
password field. Press any key (modifier keys alone do not count), click, or move
the pointer to wake it, and the password prompt appears with the usual
animation. The standby time block shifts a few pixels every five minutes so an
OLED panel never keeps the same cells lit.

The session stays locked at the compositor level the whole time. Standby only
changes what is shown, so there is nothing to unlock without the password, and
neither authentication nor the reboot and power-off buttons can be used from the
standby screen. A prompt left untouched returns to standby after 20 seconds, and
the typed text is cleared. It does not return while a password is being checked,
after a failed attempt, or while a power request runs.

Set `WILLE_STANDBY_TIMEOUT` to change the delay in seconds. `0` keeps the prompt
on screen once woken. The lock launcher inherits the variable from Hyprland, so
put it in `~/.config/hypr/user.lua`:

```lua
hl.env("WILLE_STANDBY_TIMEOUT", "45")
```

Input is ignored until the lock is fully shown, so the key release that started
it (`SUPER + L`) cannot wake it at once. Hypridle starts the lock after five
idle minutes, as before.

## One password at login (SDDM)

Logging in through SDDM already asks for the password, so locking the session
right afterwards would ask for it again. Wille avoids that in two parts.

**The lock at login is skipped after a password login.** Hyprland starts
`lock-on-start.sh`, which asks logind which PAM service opened the session.
A password or fingerprint login (`sddm`, `login`, `greetd`, `lightdm`,
`gdm-password` and a few more) skips the lock. An autologin (`sddm-autologin`
and the like), an unknown service, or an answer it cannot read locks the
session, because nothing proved who started the machine. Override the choice in
`~/.config/hypr/user.lua`:

```lua
hl.env("WILLE_LOCK_ON_START", "always")   -- or "never"; the default is "auto"
```

**SDDM looks like the lock screen.** The installer offers SDDM as the login screen, with a theme of its own: black, the chamfered frame, the clock with seconds, the
date-time group, a user and session picker, and confirmed reboot and power-off.
It lives in `config/sddm/wille/` and installs to
`/usr/share/sddm/themes/wille` with a drop-in, `/etc/sddm.conf.d/10-wille.conf`.
Nothing else under `/etc/sddm*` is edited; if another file also sets
`Current=`, the installer lists it, because it may win. To try it without
logging out: `sddm-greeter-qt6 --test-mode --theme /usr/share/sddm/themes/wille`.
After a theme update, copy `Dtg.js` between the lock screen and the theme; a test
fails if the two copies differ.

SDDM cannot lock a session that is already running. `SUPER + L` and the idle
lock still use the Wille lock and its standby screen, and you type the password
there once. Only the login is shared.

If you log in with autologin and want to type the password only at the lock
screen, that is the `auto` behaviour: the lock starts at login and the standby
screen waits for you.

## Keyboard layout (AZERTY or QWERTY)

The first time Hyprland starts, before the lock, a black screen says
`PRESS THE KEY LABELLED A`. The answer settles the layout, because the key
labelled A sits in a different place on each keyboard: where QWERTY has A, or
where QWERTY has Q (AZERTY). Wille reads the key's position, not the letter, so
it works whatever layout is loaded. Escape keeps QWERTY.

The installer can answer for you. If `/etc/vconsole.conf` has a French keymap
(`fr`, `fr-latin9`...) or a US one (`us`, `us-acentos`...), that becomes the answer
and the question is skipped, so the first SDDM password is typed on the right
layout. A missing file or any other keymap (`be-latin1`, `de`, `uk`...) is not
guessed: the question is asked at the first start.

The answer is one word, `us` (QWERTY) or `fr` (AZERTY), in
`~/.local/state/wille/keyboard-layout`. `hyprland.lua` reads it at every start
and the lock screen follows Hyprland. The installed system layout (SDDM and the
text console) is set at the same time with `localectl`, which may show a polkit
password prompt; if it is refused, the desktop layout is still right.

```sh
~/.config/quickshell/wille-keyboard.sh --retest   # ask again
~/.config/quickshell/wille-keyboard.sh --print    # us, fr or unset
```

A `kb_layout` set in `~/.config/hypr/user.lua` is your own choice: the question
is not asked and nothing is changed while that line is there. Only AZERTY (`fr`)
and QWERTY (`us`) are detected. For another variant (Belgian, Swiss, QWERTZ),
set it in `user.lua`.

## One way in: SDDM, then Hyprland

The desktop starts by one path only. When you accept the SDDM question, the
installer:

- sets the boot target to `graphical.target`, so the machine never rests at a
  text console;
- turns off any other display manager (gdm, lightdm, lxdm, ly, greetd,
  plasmalogin, cosmic-greeter, slim, xdm, lemurs) and enables SDDM;
- comments out, in `~/.bash_profile`, `~/.zprofile`, `~/.zlogin` and
  `~/.profile`, any line that starts Hyprland from a console login, keeping a
  copy in the backup folder;
- reports, without removing it, a console autologin it finds under
  `/etc/systemd/system/getty@tty*.service.d/`.

The login theme lists Hyprland sessions only (all sessions if none is named
Hyprland, so a login always exists). Inside Hyprland each background program
starts only if it is not already running (`hypridle`, `udiskie`, `waybar`,
`awww-daemon`, the polkit agent), the desktop shell is started with
`--no-duplicate`, and the lock keeps its own single-instance guard.

## Health check

Thirty seconds after Hyprland starts, `wille-health.sh --run` looks once at the
desktop. It checks that exactly one copy of the desktop shell, Waybar and the idle
daemon are running, that automount, the wallpaper daemon and the polkit agent are
up, that SDDM is enabled with a graphical boot target, that the stored keyboard
layout is the one Hyprland uses, that the lock's files and its PAM service exist,
that every program Wille calls is installed (the list is `~/.config/quickshell/commands.txt`;
a missing required program is an alert, missing optional ones are one advisory naming
them and their packages, for example `tesseract` for text capture), and that no feature is
in degraded mode.

Boot and system findings:

| Finding | What it means | What to do |
|---|---|---|
| `UNCLEAN SHUTDOWN nvme0n1p1 NEEDS FSCK` | After a forced power-off the kernel flagged a FAT partition (usually the EFI one) as dirty. | From a console, with the partition unmounted, run `sudo fsck.vfat -a /dev/nvme0n1p1` (use the name shown). |
| `UNCLEAN SHUTDOWN nvme0n1p1 NEEDS FSCK (LOGGED AT BOOT, MAYBE DONE SINCE)` | Same line in this boot's kernel log, but the partition is root's to read, so the dirty flag could not be checked. | If you already ran `fsck.fat -a`, nothing more to do: the line goes away at the next boot. When the partition is readable, the check reads the dirty flag itself and stays silent once it is clean. |
| `BOOT IN FSTAB BUT NOT MOUNTED` | `/boot` is written in `/etc/fstab` but nothing is mounted there, so a kernel or UKI update would land on the root filesystem. | `wille doctor` offers `sudo mount /boot`. Do it before any `pacman -Syu`. |
| `5 BOOTS IN THE LAST 60 MIN` | Four or more boots in an hour: something stops the desktop from being used and the machine is being forced off again and again. | Run `wille report`, then read its `PREVIOUS BOOT` section. |
| `NVIDIA MODESET OFF` | The NVIDIA driver is loaded without kernel mode setting, which Wayland needs (a black or frozen session). Drivers from 560 on turn it on by themselves. | Add `nvidia_drm.modeset=1` to the kernel command line, put `nvidia nvidia_modeset nvidia_uvm nvidia_drm` in the initramfs modules, rebuild it and restart. Not done for you: it is the bootloader. |
| `DISK ALMOST FULL: 95% USED, 4 GB FREE` | The root filesystem is 90% full or has under 5 GB left (`WILLE_DISK_MAX_PCT`, `WILLE_DISK_MIN_GB`). | `wille doctor` offers `sudo paccache -r` (old package versions, the last three kept). Then `wille snapshots` and `du -xh / --max-depth=2 \| sort -h \| tail`. |
| `NO SWAP WITH 4 GB OF MEMORY` / `SWAP ALMOST FULL: 95% USED` | Under 8 GB of memory and no swap at all, or swap at least 90% used. A computer with plenty of memory and no swap is left alone. | Add a swap file, or enable zram (`zram-generator`). Not done for you: it depends on your disk layout. |
| `20 ORPHAN PACKAGES` | 15 or more packages installed as dependencies that nothing needs any more (`WILLE_ORPHAN_LIMIT`). | Read `pacman -Qdtq`, then `sudo pacman -Rns $(pacman -Qdtq)` for what you do not use. Never done for you. |
| `MIRROR LIST 400 DAYS OLD` | `/etc/pacman.d/mirrorlist` was not changed for 180 days (`WILLE_MIRROR_DAYS`): slow downloads or mirrors that are gone. | `wille doctor` offers `sudo reflector --latest 20 --protocol https --sort rate --save /etc/pacman.d/mirrorlist` when reflector is installed. |
| `CLOCK NOT SET BY THE NETWORK` | Network time (NTP) is off: a clock that drifts breaks HTTPS, updates and logins. | `wille doctor` offers `sudo timedatectl set-ntp true`. |
| `NO CPU MICROCODE (intel-ucode)` | The processor's microcode package (`intel-ucode` or `amd-ucode`) is not installed; a virtual machine is left alone. | `wille doctor` installs it. With GRUB, run `grub-mkconfig -o /boot/grub/grub.cfg` afterwards. |
| `NVIDIA CARD WITHOUT ITS DRIVER` | An NVIDIA card is present but the `nvidia` module is not loaded (nouveau or nothing). | `sudo pacman -S nvidia-open nvidia-utils` for a GTX 16 series, RTX or newer, then restart. Never done for you: a wrong driver leaves a black screen. |

`wille report` has a `PREVIOUS BOOT` section: how many boots are on record, whether a
desktop session ever started in the boot before this one (a user with no journal entries
never got past the login screen), the login manager's warnings, the kernel's errors and any
crash dump of the last three days. It reads the journal and changes nothing.

The shortcut sheet (`SUPER + F1`) ends with a reminder: when every `SUPER` shortcut is
silent, check the `Fn + Win` lock on the keyboard before anything else.

Findings are either an ALERT (the desktop or the lock cannot do its job: a missing
shell, bar, idle daemon or lock file) or an ADVISORY (something is off, but the
desktop works: a copy running twice, a missing automount). They show in the
readiness indicator in the bar, in the logbook, and as a notification: FLASH for an
alert, PRIORITY for an advisory. A clean check is one quiet logbook line. Findings
belong to the boot that wrote them. The check only looks; it never restarts
anything. Run it again with `~/.config/quickshell/wille-health.sh --run`, or read
the last result with `--status`.

The indicator also lists every failed systemd unit, system and user, as a FLASH. Two kinds are left
out: the TPM measurement units of systemd (`systemd-pcr*`, `systemd-tpm2-*`) on a computer with no
usable TPM (no `/dev/tpmrm0`), where failing is all they can do; and any unit you name in
`~/.config/wille/ignored-units`, one name or pattern per line (`#` starts a note):

    # fails on this laptop, and does not matter
    systemd-pcrlogin@*.service
    foo.service

A FLASH written to the logbook lately also shows in the same pill, as `LOGBOOK SOURCE message`: a safe
mode start, a lock-screen lockout, anything that logged at FLASH level (the health check's own alerts
are already counted from its record). It stays for 12 hours (`WILLE_ALERT_FLASH_HOURS`) or until it
is read. A click on the pill opens the logbook when there is such a line, which marks it read
(`wille-log.sh --seen` does the same without opening it); otherwise a click opens the Control Center.

## Logbook

`wille-log.sh` keeps one line per event, stamped with a date-time group:

```
161130BOCT26 FLASH    LOCK      5 wrong passwords in a row, locked out for 30 s
```

Events come from the lock (locked, each wrong password, lockouts, unlock), the
health check, degraded mode, the keyboard question, added wallpapers, the update
check, and the installer. Read it with `SUPER + SHIFT + J` (a terminal that follows
new lines), or `wille-log --show 100`. The file is
`~/.local/state/wille/logbook.log`, rotated at 512 KiB. Removable-drive events are
not logged yet.

## Lock lockout

Five wrong passwords in a row close the password field with an orange countdown:
30 seconds, then 60, 120, and so on up to 5 minutes. The power buttons keep
working. A correct password starts over. Each wrong password and each lockout is in
the logbook, and a lockout plays the FLASH tone. Change it in `user.lua`:

```lua
hl.env("WILLE_LOCKOUT_ATTEMPTS", "5")   -- 0 turns the lockout off
hl.env("WILLE_LOCKOUT_SECONDS", "30")   -- the first lockout, up to 300
```

## Adding wallpapers

In the wallpaper picker (`SUPER + P`), press `A` or click `+ ADD WALLPAPER`. The
picker closes, a Yazi window opens (or kdialog or zenity if Yazi is not installed),
you choose one or more pictures, and the picker opens again on the first new one.
Only JPEG, PNG and WebP are accepted, judged by the file's content as well as its
name, up to 200 MB. Pictures are copied to `~/Pictures/wallpapers`; nothing is
overwritten (a different picture with the same name becomes `name-1.png`). From a
terminal: `~/.config/quickshell/add-wallpaper.sh file1.png file2.jpg`.

## Degraded mode

If the picker's line-art shaders fail to compile (a driver or a virtual GPU), the
picker draws its static artwork instead and `wille-degrade.sh` remembers the failure
for 14 days, so the next pickers go straight to it. The failure is in the logbook
and the readiness indicator. `wille-degrade.sh --clear` tries the shaders again.

## Update check

`wille-update --check` compares the commit the installer recorded with the head of
the repository and lists the commits in between. It installs nothing. Exit status
0 means up to date, 10 an update (or a version that differs), 3 the repository
cannot be reached, 4 the installed version is unknown (installed from an archive).
To update, run the installer again; your `user.lua` and settings are kept.

## Updates (in the settings)

`SUPER + I`, **TOOLS**: **CHECK FOR UPDATES** says what waits (system packages and Wille) in a
terminal, and its note already shows the answer (`7 packages waiting  ·  Wille current`) when the
menu opens. **UPDATE EVERYTHING** runs `wille upgrade` there: snapshot, `pacman -Syu`, Wille check,
health check. Both wait for Enter at the end. The note comes from a check that is kept for half an
hour, so opening the menu never waits on the network. Packages are counted by `checkupdates`
(pacman-contrib), which needs no password; without it, `pacman -Qu` is used and only knows what the
last sync saw. The tools that open a terminal use the terminal chosen in APPS (kitty by default).

## Drives

`SUPER + Tab`, left slot, **Drives**: the partitions of removable disks (USB keys, SD cards). A row
says EJECT when the partition is mounted and MOUNT when it is not. Eject unmounts every partition of
that drive, then powers it off, so the line says when it is safe to unplug; a drive that is still
in use is not powered off and the panel says so. Only disks the kernel reports as removable or
hot-plugged are listed, and nothing else can be named. It uses `udisksctl`, as your user.

## Default applications

Settings (`SUPER + I`), **APPS**: the web browser, file manager, terminal, text editor, image
viewer, video player, music player and PDF viewer, each chosen among the programs installed that can
do the job. The choice is made for the whole system (`xdg-mime`, and `xdg-settings` for the browser),
and Wille's own shortcuts follow: `SUPER + B`, `SUPER + E` and `SUPER + T` start the program you
picked (the settings `browser`, `file-manager` and `terminal` in `wille.conf`). The terminal has no
system-wide default to set: it is the one Wille starts, including for the updates. From a terminal:
`wille defaults` shows the choices, `wille defaults browser` lists the installed browsers and
`wille defaults browser firefox.desktop` sets one. A terminal other than kitty needs a line in
`defaults_ctl.py` if it does not take `-e` (kitty, foot, alacritty, konsole, xterm, ghostty, wezterm,
gnome-terminal, xfce4-terminal and tilix are known).

## Screen recording

`ALT + Print` records a rectangle you draw, `ALT + SHIFT + Print` the whole screen; the same key
stops it. While it runs the bar shows `REC 00:12` (click it to stop). The video goes to
`~/Videos/Wille` (`wille-shot.sh record [region|screen] [audio]`; `audio` adds the default audio
source, which is the microphone unless you changed it). It uses `wf-recorder`; a notification says
where the file is. The keys can be changed in the settings (KEYBOARD).

## Quiet at night

Settings, APPEARANCE, **Quiet at night** (or the second button of the Do Not Disturb panel): during
the night hours (the same `night-from` and `night-until` as the automatic night mode) notifications
do not pop up, except urgent ones (FLASH). Everything still lands in the history. The daemon looks
at the hour once a minute, so a change of period is felt within a minute. Do Not Disturb stays
stronger: it holds everything, urgent ones included.

## Safe mode

When the desktop shell cannot be used (it holds the keyboard, or it crashes), Wille can start
without it: no full-screen panels, only Hyprland and its shortcuts, the bar, the lock and the
terminal.

- **Automatic.** Three sessions started within fifteen minutes mean the desktop was not usable and
  was left again and again. The third one starts without the shell. A message from Hyprland says so
  on screen, the logbook has a FLASH line, and the health check lists `SAFE MODE ON`.
- **It stays.** Safe mode is on at every login until you leave it, so a bad state is not forgotten
  by one more restart.
- **Leave it.** `SUPER + R` (or `Ctrl + Alt + Shift + R`) restarts the whole shell and ends safe
  mode. `wille safe off` does the same from a terminal.
- **By hand.** `wille safe on` stops the shell and turns it on; `wille safe status` says where it is.
- **Turn the automatic entry off.** Settings, DESKTOP, Safe mode: OFF (`safe-mode = off` in
  `wille.conf`). Starting sessions is then never counted.
- **From the login screen.** The installer adds a second session, **Wille (safe mode)**, next to
  the normal one: choose it at the SDDM session menu when the desktop does not start at all. It
  turns safe mode on and starts Hyprland without the shell, and stays on (even with the automatic
  entry off) until you leave it as above. `wille-safe.sh --session` is what it runs; the entry is
  `/usr/share/wayland-sessions/wille-safe.desktop`, and `install.sh --rollback` removes it.

## First start, and a computer that is ready at once

The installer asks one question (recommended choices) and works out the rest. See the README for
what it installs; what is specific to the first day:

- **First start.** Once, 45 seconds after the first login, `scripts/wille-firstrun.sh` says in
  one notification (and in the logbook) what is left to do: no network yet, a clock still on UTC, what
  the health check found. If nothing is left, it only writes that to the logbook. `wille-firstrun.sh
  --again` makes it speak again.
- **Settings from another computer.** A `wille-settings-DATE.tar.gz` in your home folder or in
  Downloads (made by `wille settings --export`) is offered once, when the installer has just
  created an empty settings file.
- **Before it starts.** The installer stops if another pacman is running or if less than 5 GB is
  free on `/`, and warns about an unsynchronised clock. It does not switch NetworkManager on over
  systemd-networkd, dhcpcd, iwd, connman or wpa_supplicant, because two managers cut the connection.
- **Printing and scanning.** CUPS (on demand, through its socket), Avahi for network printers, SANE
  with driverless scanning and a scanning program come with the everyday applications.
- **Laptops.** A tap is a click and the pad sleeps while you type (`tap_to_click`,
  `disable_while_typing`); the battery is in the bar and an empty one raises the FLASH pill; closing the lid is
  handled by systemd-logind, and the lock follows from the idle settings.
- **Undoing it.** `install.sh --rollback` also puts aside the NVIDIA setting the installer wrote
  (`/etc/modprobe.d/wille-nvidia.conf`), and removes the safe-mode session. Packages stay.

## Login theme

The login screen's theme lives outside your home folder (`/usr/share/sddm/themes/wille`), so
only `sudo` can replace it. The installer keeps a copy beside the shell
(`~/.config/wille/sddm-theme`). The health check compares the two and says
`SDDM THEME OUTDATED`, `SDDM THEME MISSING` or `SDDM THEME NOT SELECTED`. `wille sddm` installs the
kept copy and selects it (it asks for sudo, and does nothing when it is already current). Removing the
install with the installer's rollback removes the kept copy too.

## Snapshot before updates

On a btrfs system, `wille upgrade` takes a read-only snapshot of the system before `pacman -Syu`,
in `/.wille-snapshots` (inside the root subvolume), named `pre-upgrade-DATE-TIME`. The last five
are kept; older ones are deleted. `wille snapshot` makes one by hand (`manual-...`), `wille snapshots`
lists them. Your files in `/home` are a separate subvolume and are not part of it: `wille snapshot --home`
takes a read-only snapshot of `/home` into `/home/.wille-snapshots` (`home-DATE-TIME`, the last five
kept, apart from the system ones). It is only for when `/home` is a subvolume of its own; inside the root
it is already in every system snapshot. A home snapshot is browsable as it is, so a deleted file is
copied back from `/home/.wille-snapshots/NAME/...`; it protects against your own mistakes, not against
a failing disk (it is on the same disk). If the system is not btrfs nothing happens. If the snapshot fails, `wille upgrade` asks before it goes on.
Settings, DESKTOP, Snapshot before updates: OFF turns it off.

## Settings backup before updates

Before the snapshot, `wille upgrade` saves your settings (wille.conf, the keyboard layout and the
screen choices) in an archive in `~/.config/wille/backups`, named `upgrade-DATE-TIME-N.tar.gz`
(mode 0600). The last five are kept. Put one back with `wille settings --import FILE`; the archive is
made by `wille settings --auto-export`. If the backup fails, `wille upgrade` warns and goes on.
Settings, DESKTOP, Settings backup before updates: OFF turns it off.

Going back is done from a live USB (the steps below are not tested on a real machine; read them
first, and take your time):

1. Start the Arch live USB. Open the volume group and mount the top level of the btrfs filesystem
   (your root volume is `/dev/ArchinstallVg/root` if it was made by archinstall):
   `vgchange -ay`, then `mount -o subvolid=5 /dev/ArchinstallVg/root /mnt`.
2. `ls /mnt` shows the subvolumes: `@` is the system. Keep the broken one aside and make a writable
   copy of the snapshot in its place:
   `mv /mnt/@ /mnt/@broken` then
   `btrfs subvolume snapshot /mnt/@broken/.wille-snapshots/pre-upgrade-DATE-TIME /mnt/@`.
3. Mount the new system and the EFI partition and rebuild the boot image. Your kernel image lives
   on the EFI partition and is not part of the snapshot, so it must match the restored system:
   `umount /mnt`, `mount -o subvol=@ /dev/ArchinstallVg/root /mnt`, `mount /dev/<EFI partition> /mnt/boot`,
   `arch-chroot /mnt`, then `mkinitcpio -P`, `exit`.
4. `reboot`. When it works, `btrfs subvolume delete /mnt/@broken` (after mounting the top level again)
   gives the space back.

## When the shell misbehaves

The health check (`wille-health.sh --run`, also run 30 seconds after login) now reads what
Quickshell says about itself and puts the findings in the bar's readiness tooltip:

| Finding | What it means | What to do |
|---|---|---|
| `QUICKSHELL BUILT FOR QT 6.12.0, SYSTEM HAS 6.12.1` | The system's Qt was updated and Quickshell was not rebuilt. Crashes are likely. | Update the system (`sudo pacman -Syu`) to get the rebuilt package; if it is not published yet, build `quickshell-git` from the AUR, or wait. |
| `SHELL LOG HAS n ERRORS (qs log)` | Something in the QML failed at run time. | `qs log` shows the lines. |

To ask for help, run `~/.config/quickshell/wille-report.sh`. It writes one text file in your home
folder (`wille-report-DATE-TIME.txt`): versions, the last health check, your settings, the end of the
Quickshell log and of the logbook. Your user name, home folder and machine name are replaced and
the text of the bar is left out. Read it, then send it. `--stdout` prints it instead.

## Dry run and snapshot

```sh
./install.sh --dry-run           # what would be installed, replaced and changed; changes nothing
```

The report lists the packages still to install, the programs not found, which configuration
folders are replaced or created (and which of your files are kept), and the system changes you
can accept or decline. It never calls `sudo`. When `snapper` (with a `root` configuration) or
`timeshift` is already set up, the installer also offers a snapshot before the first change; it
never installs or configures either tool.

## Rollback and restore test

```sh
./install.sh --rollback          # undo the last installation (asks first, --yes skips)
./install.sh --test-restore      # check that the last backup could be restored
```

The installer writes a record of what it changed
(`~/.local/state/wille/last-install`). `--rollback` puts the backed-up configs and
login profiles back, removes the SDDM theme, and restores the boot target and the
login manager that were on before. Whatever is in the way is moved aside with a
`.wille-rolled-back-<time>` suffix, never deleted, and packages stay installed.
Without a config backup (you answered no to it), the system side is still undone and
the Wille configs are moved aside. `--test-restore` verifies the backup's hashes,
does a trial restore into a scratch folder, and checks that the Lua and shell files
in it still parse. It changes nothing; run it before a big update.

## Message precedence

Notifications use military message precedence instead of generic levels:

| Level | Meaning | Accent | Tone |
| --- | --- | --- | --- |
| ROUTINE | Low urgency | Grey | None |
| PRIORITY | Normal urgency | Cyan | Short blip |
| FLASH | Critical | Orange | Three pulses |

Orange is the only colour outside black, white, and cyan. It marks a state
that needs attention, and appears on FLASH notifications, low batteries, and
the readiness indicator below.

## Readiness indicator

A module at the right end of the status bar stays hidden while everything is
nominal. It appears as `PRIORITY // n` (cyan text) or `FLASH // n` (solid
orange) when:

| Condition | Advisory | Alert |
| --- | --- | --- |
| Failed systemd units, system or user | | any |
| Discharging battery | 20% or less | 10% or less |
| Root filesystem usage | 90% or more | 95% or more |
| Pending updates (`checkupdates`) | 25 or more | |

Hover it for the list; a click opens the Control Center. It refreshes every 10 seconds. The
updates are counted in the background at most once an hour and kept in
`~/.local/state/wille/updates`, so the bar never waits for the network.
`config/quickshell/scripts/wille-alert.sh` prints the Waybar JSON, so you can
run it by hand.

## Interface tones

PRIORITY and FLASH notifications play a short tone through `pw-play`, falling
back to `paplay` and then `aplay`. Routine notifications are silent. Set
`readonly property bool uiSounds: false` in `Settings.qml` to mute them, or
export `WILLE_UI_SOUNDS=0`. A Settings file from an older install has no such
line and counts as enabled. `tools/generate_sounds.py` rebuilds the two files in
`config/quickshell/sounds/`.

## Password prompts (polkit) and terminals

`polkit-agent.sh` starts whichever polkit agent is installed (the KDE one by default,
`polkit-kde-agent`) unless one already runs. If none can start, the reason is in the
logbook (`wille-log --show`, source `POLKIT`) and in `~/.local/state/wille/polkit-agent.log`.

Terminals (kitty) open tiled like any other window. Alone on a workspace, a tiled window
fills the space left by the bar and the gaps; with a second window they share it.
`SUPER + F` makes a window fullscreen, `SUPER + D` maximizes it.

## Drop-down terminal

The key under `Esc` (`²` on AZERTY, `` ` `` on QWERTY; `SUPER + code:49`, changeable in the
KEYBOARD family) slides a small kitty terminal in from the top: a plate across the screen, just
under the Waybar (6 px gap, corners cut like every window), about 260 px high (never more than 40 % of
the screen), for one or two commands. It opens without the start panel (the shell is told with `WILLE_DROPDOWN=1`) and keeps a
little transparency (92 %) where the normal terminal is solid. **Click anywhere else, or let
another window take the focus, and the bar slides away**; press the key again and it comes
back, still running, with everything you typed. It is one window on Hyprland's special workspace
`dropdown`, started the first time you ask. `scripts/dropdown_ctl.py toggle|status` does the
work, and `watch` (started by `toggle` while the bar is shown, ends after one hide) listens to
Hyprland's events to hide it; the sliding is Hyprland's own workspace animation.

## Terminal look

The terminal (kitty, `config/kitty/kitty.conf`) is solid, in the Wille palette. Tabs show from the
second one (`Ctrl + Shift + T` opens one) as angular, slanted tabs: cyan for the active one, grey
for the others; their colours are in `wille-colors.conf`, so they follow the dark/light mode. The
prompt (`wille-prompt.sh`) keeps a short piece of rule after the directory; the right of the line is
a status in the military style: the date-time group (`191542ZDEC26`, the same as the lock screen and
the logbook) and, when the last command took a tenth of a second or more, how long it ran
(`// 1.2s`, `// 2m05s`). It follows the precedence of the system: ROUTINE is grey; **PRIORITY** (a
command that ran 10 seconds or more, `WILLE_PRIORITY_SECONDS` in `~/.bashrc.local` changes that) turns
the status cyan; **FLASH** (the command failed) is a cyan badge with the code, `FLASH 127`, after the
branch. A terminal too narrow for it leaves the status out. The duration comes from `PS0`, so it is
measured by the shell itself.

## Doctor

`wille doctor` runs the health check and lists every finding with the repair that goes with it.
`wille doctor --fix` offers each repair one at a time (`y` applies it); `--fix --yes` applies them all.
Only safe repairs are offered: starting Waybar, the idle daemon, udiskie, the wallpaper daemon or a
polkit agent again; restarting the shell; leaving safe mode; forgetting a degraded feature; installing
the login theme (`wille sddm`); enabling SDDM; setting the graphical boot target; restoring the stored
keyboard layout; installing a missing package. A finding with no safe repair (a disk to check after an
unclean shutdown, files missing from the install) is listed as MANUAL with what to do. Every repair
goes to the logbook (`DOCTOR`), and a last health check shows the result. `scripts/wille-doctor.sh`
does the work.

## Preflight

`wille preflight` answers "will this configuration start?" without starting it: every script parses
(`bash -n`, Python compile), `hyprland.lua` is **run** with a stand-in for Hyprland that records the
binds and the programs started (so a typo or a nil call shows up here, not as a desktop with no
keybinds), a key bound twice is reported, every Wille script that a bind or the autostart calls must
exist, the QML files must find their imports and the `qmldir` files their components, and `qmllint`
must find no syntax error. `--root DIR` checks another configuration (the repository's `config/`);
`--only lua,qml` runs some of the checks. `wille upgrade` runs it on the new version **before**
installing it, and keeps the version you have if it fails. `scripts/preflight.py` does the work.

## Session report

When a session starts, Hyprland notes the time (`scripts/wille-session.sh --start`). When you log out,
restart or shut down from the power menu, the logbook gets one line: how long the session lasted, how
many updates were waiting (what the last check found), and what the last health check found, for
example `ended after 3h03m, 12 update(s) waiting, health: 0 alert(s), 1 advisory(ies) (logout)`. It
is PRIORITY when the health check had an alert. If a session starts and the one before never
reported an end (a crash, a power cut), that is a PRIORITY line too. Read them with `wille log`.

## Assistant

The assistant is **set aside by default**: the first row of the ASSISTANT family, `Assistant`, is OFF, and while it is
OFF there is no window, no keys (`SUPER + A` and `SUPER + SHIFT + A` are not even bound), no listening microphone and
the other rows of the family (and its two key rows in KEYBOARD) are hidden. Turn it ON to use it; everything chosen
before is kept.

`SUPER + A` opens a small window in the corner of the screen, in the style of the start menu. It stays
open, over the windows, until you close it (the X in its corner, or `SUPER + A` again). **Esc does not
close it**: it refuses a waiting action, or empties the input. It is off until you choose an AI in
the settings, **ASSISTANT**.

The AI is chosen in the first row, **AI**:

- **LOCAL OLLAMA**, **LM STUDIO**, **LLAMA.CPP**: a model run on this computer by a server you started
  (Ollama on port 11434, LM Studio on 1234, llama.cpp on 8080). Nothing leaves the computer.
- **ANTHROPIC**, **OPENAI**: a service over the internet. The key is set with `wille ai key` and kept in
  `~/.config/wille/ai-key` (mode 600), never in `wille.conf`, so an export does not carry it. It is sent
  only over HTTPS (or to this computer or a private address), and a redirect is never followed.

The row **AI model** is the model to ask; **AUTO** picks one for the chosen AI (`llama3.2`, `claude-sonnet-5-5`,
`gpt-4o-mini`, or the model a local server has loaded). Press Enter to type another name, and see the names the
server offers with `wille ai models`. The row **AI server address** is only for another server than the usual
one: a full URL, `https://`, or `http://` to this computer or a private address. A URL ending in `/messages` speaks the
Anthropic API; any other is an OpenAI-style `chat/completions` server. The row **Personality** is the character of the assistant: **WILLE** (the default: calm and exact, the result
first, like an entry in a log), **CALM** (warm and patient), **TERSE** (one short sentence), **PLAIN** (no
character) or **CUSTOM**. With CUSTOM a row **Your personality** appears: press Enter and write, in your own
words, how it should talk (up to 500 characters, one line). It changes the style only: the rules that come
after it always apply (answer in your language, call a tool to do anything, wait for your confirmation before
a change), so no wording can make the assistant act without asking. The words are left out of `wille report`.
The same assistant answers in a terminal
(`wille ai use ...`, `wille ai ask "why does my wifi drop?"`), and
`journalctl -b -p err | wille ai ask "explain"` adds the piped text as context.

The notes under each setting in the menu go on to the next lines when they are long (six at most),
instead of being cut short.

**Actions.** It can read and change a short, fixed list of things, each a program with checked
arguments: the volume and mute, the screen brightness, the music player, a screenshot, an
installed application, the lock, suspend, and the desktop settings (except the assistant's own, the
programs, the shortcuts, the default applications and the keyboard layout). Anything that changes
something waits: the window shows `RUN // ...` and you press Enter (or CONFIRM), or Esc. There is no way
to run any other command. **Actions: NONE** makes it a chat only.

**Voice.** *Spoken answers* reads the replies aloud with `espeak-ng` (small, installed with Wille), or with
`piper` if it is installed and a voice (`*.onnx`, with its `.json`) is in `~/.local/share/wille/voices`
(`piper-tts` from the AUR; a voice weighs about 60 MB and speaks faster than real time on the processor).
A free voice is one command away: `wille ai voice` lists them and `wille ai voice install` downloads the
French one (`fr_FR-siwis-medium`, about 60 MB, licence CC BY 4.0: the voice is credited to the SIWIS project of
the University of Edinburgh). The download goes over https only, and it is thrown away unless its size and
SHA-256 are exactly those written in the program. It needs `piper` itself, which is in the AUR and not in the
official repositories (`yay -S piper-tts-bin`, or `piper-tts`, whose program is called `piper-tts`: both names are
found). Without it `espeak-ng` keeps speaking.
*Voice input* needs `whisper.cpp` (`whisper-cli`, AUR) and a model such as `ggml-base.bin` in the same
folder. **KEY**: the MIC button and `SUPER + SHIFT + A` record until you stop talking, then send the text.
**WAKE WORD**: a small program also listens all the time for "Wille ..." (it opens the window, sends what
follows, or listens for the next sentence). It runs on this computer only, keeps nothing, and sends
nothing before the wake word; it does use some processor each time someone speaks, and a word that sounds like
"Wille" can wake it by mistake, so leave it on KEY if that bothers you.

The conversation (without the key) is kept in `~/.local/state/wille/assistant/history.json` (mode 600),
the **CLEAR** button forgets it. `wille ai status` says what is missing.

## Screens

Control Center, bottom slot, **Screens**: for each monitor three lines, Resolution, Scale and
Place. Enter on a line goes to the next choice and applies it at once (Hyprland reloads). Resolution
lists one mode per size, the fastest refresh rate of each; Place puts the screen automatically, or
right of, left of, above or below the first other screen. A change is **undone by itself after
15 seconds** unless you choose `Keep these settings`: a mode a screen cannot show never leaves you
without a picture. The helper does the undoing, so it works even if the shell is stuck. The choices are
written to `~/.config/wille/monitors.conf` (`name|mode|position|scale`, one line per screen) and
read by `hyprland.lua`, so they hold after a login and travel with `wille-settings.sh --export`.
`scripts/monitors_ctl.py list|cycle|keep|revert` does the work.

## The wille command

`wille` is the system's own command, linked into `~/.local/bin` by the installer, with Tab completion:

| Command | What it does |
|---|---|
| `wille health` | checks the desktop now and prints what it found (`--status`: the last check) |
| `wille doctor [--fix [--yes]]` | the findings with their repairs; `--fix` applies them one at a time (see Doctor) |
| `wille preflight [--root DIR]` | does this configuration start? a dry run, nothing is started (see Preflight) |
| `wille update` | says whether a newer Wille exists; installs nothing |
| `wille upgrade` | updates the whole system (`sudo pacman -Syu`, never the lists alone), then offers the new Wille if there is one, then runs a health check. `--check` only lists what is waiting |
| `wille report` | a report to attach to a bug (no password, no host name) |
| `wille log [N]` | the logbook (`--follow` to watch it) |
| `wille settings ...`, `export`, `import` | the settings tool |
| `wille night`, `shortcuts`, `screens`, `restart`, `version` | the matching tools |

## A password window above the panels

A window that asks for your password (a polkit agent: changing the keyboard layout for the login
screen, a network or power change) opens under any panel that holds the keyboard, and then
nothing could be typed or clicked in it. When such a window opens, the Control Center, the power
menu, notes, settings, the shortcut sheet and the clipboard close by themselves and the window
takes the focus.

## The minimize button of windows

A window with its own minimize button (GTK, Firefox...) now goes to the taskbar when it is pressed.
Hyprland announces the request (`minimized` event) and the taskbar acts on it. A program that does
not send the request has no effect; `SUPER + H` always works.

## Volume of each application

Control Center, bottom slot, **Volume**: under the mute button, one line per application playing
sound. Enter lowers that application one step (100, 75, 50, 25, 0 and back to 100). The list
follows what plays. Only applications are changed, never the output devices.

## Network diagnostic

Control Center, top slot, **Diagnose**: `Run the diagnostic` measures the Wi-Fi signal, the router,
the internet and a name lookup in about five seconds and gives a verdict that names the first
thing wrong (no route, weak Wi-Fi, router silent, no internet, names fail, slow internet).
`Download speed` fetches 10 MB from speed.cloudflare.com, so it is a separate button.

## Automatic night

Settings, APPEARANCE: `Automatic night` AUTOMATIC turns the interface DARK at `Night starts`
(20:00 by default) and LIGHT at `Night ends` (07:00). It acts only at those two hours: a scheme
you pick by hand stays until the next one. A watcher (`scripts/wille-night.sh --watch`, started
by Hyprland, one minute between looks) does it; `--tick` and `--period` show what it would do now.

## Shortcut sheet

`SUPER + F1` (changeable) opens a list of every keyboard shortcut over the desktop; `Esc` closes
it. Keys you changed in the settings menu are marked `YOURS`. The list is `wille-binds.sh`; a test
checks that every key bound in `hyprland.lua` is on it.

## Export and import of your settings

`wille-settings.sh --export [FILE]` puts everything that is yours in one archive (default
`~/wille-settings-<date>.tar.gz`): the settings file, the keyboard layout and the screen layout.
`--import FILE` puts it back, after keeping the present settings as `pre-restore-*.conf`. An
archive may hold only those three files under their own names; anything else, or a path that
climbs out, is refused, and so is a link. A setting whose value is not an allowed one is left
out (the default applies), and a program (browser, file manager, terminal) takes plain words only:
no `;`, `|`, `&`, `$`, quote or redirection, because Hyprland runs it through a shell.

## Command suggestions in the terminal

Like fish or Garuda: as you type, the rest of the command appears in grey, taken from your history.
`→` or `End` takes all of it, `Ctrl + →` the next word; `Tab` completes the word and a second
`Tab` opens a menu of the choices. The installer builds [ble.sh](https://github.com/akinomyoga/ble.sh)
from one pinned commit into `~/.local/share/blesh` (it needs `git`, `make`, `gawk` and the network;
without them the terminal works as before). `.bashrc` loads it first and attaches it last.
Turn it off with `terminal-suggest = off` in `wille.conf` (settings menu, DESKTOP) and open a new
terminal. The colours are in `~/.config/quickshell/wille-blerc.sh`; your own go in `~/.blerc`.

## Notifications by application

In the Control Center history, messages from the same application sit in one block. A block
of two or more starts with a header (`SIGNAL · 4`, with CLEAR on its right): choosing it
clears the whole block without running the actions of its messages. A block longer than three
messages shows the latest three and a row `5 MORE`; choosing the row opens the rest, and
`SHOW LESS` folds it again. Blocks are ordered by their newest message, and a lone message has
no header. On screen, a burst from one application shows its two newest cards, and the newest
one says `+3 MORE`; the older cards are not lost, they stay in the history.

## Screenshots

`Print` (or `ALT + SHIFT + S`) lets you draw a rectangle; `SHIFT + Print` takes the whole
screen. A small panel then appears in the bottom right corner with the picture and four
choices: COPY (to the clipboard, nothing is kept on disk), SAVE (to `~/Screenshots`, or the folder of
Settings, DESKTOP, Screenshot folder, named by date and time), OPEN (saves it, then opens it in your image viewer) and DISCARD. The panel
does not take the keyboard; click a button. If you ignore it, the picture is saved after 12
seconds, so a screenshot is never lost. A second screenshot before the first was chosen saves
the first. Without the shell running, the picture is saved at once and a notification says
where. From a terminal: `scripts/wille-shot.sh region|screen|text`.

The folder is Settings, DESKTOP, Screenshot folder (`shot-dir` in wille.conf): `~/Pictures/Shots`, or a
full path. It must be inside your home directory and have no `..`; anything else keeps `~/Screenshots`,
so a mistyped value never loses a picture. The folder is created when the first picture is saved.

### Choosing the area

The screen freezes and the pointer becomes a cross: a thin line on each axis follows it, with
its position (`X 1204  Y  633`) beside it. While you drag, the label shows the size
(`W  640  H  360`) and everything outside the rectangle is dimmed. Release to take it.
`Tab` switches between REGION (a picture) and TEXT (read the text); `R` and `T` pick one
directly; `Esc` or a right click cancels. The frozen picture is the screen as it was when you
pressed the key, so a moving video can be captured exactly. Without the shell running,
`slurp` draws the rectangle instead, without the lines.

### Text capture

`CTRL + Print`, or `Tab` in the area chooser, reads the text in the rectangle with
`tesseract` and copies it to the clipboard; a notification shows the first characters, or
says `No text found`. Languages are English and French by default (`WILLE_OCR_LANGS=eng+fra`;
add the matching `tesseract-data-*` package for another). Light text on a dark ground is
turned round before reading. The picture itself is not kept.

## Power menu

The power button at the right end of the bar opens a menu: SHUT DOWN, RESTART, SLEEP,
HYBRID SLEEP, HIBERNATE (extended sleep), LOG OUT and LOCK. Use the mouse, or the arrow
keys and Enter, or the keys 1 to 7; Escape closes it. SHUT DOWN, RESTART and LOG OUT ask
for a second Enter or click. A sleep mode the machine cannot do (hibernation needs a swap
area set up for it) is greyed out. From a terminal: `qs ipc call power toggle`.

Every panel of the shell, the Control Center included, opens and closes with the same
curtain as the SUPER menu instead of a fade.

## Settings menu

The gear at the right end of the bar, or `SUPER + I`, opens the settings menu. It has two
columns, as in the settings of a phone or of Windows: the families on the left, the
settings of the selected family on the right.

| Family | What is in it |
| --- | --- |
| APPEARANCE | color scheme, motion, cursor |
| DESKTOP | bar title, taskbar, panel loading |
| KEYBOARD | layout and the eleven shortcuts |
| DEVICES | interface sounds, Bluetooth reconnection |
| LOCK | idle delay and lockout |
| TOOLS | health check, backups, updates, logbook, wallpapers, restart |

Up and down choose a family; the right arrow, Enter or Tab go to its settings (or just move
the mouse over them), where up and down select, left and right change a value and Enter
types text or starts a tool. Tab (or Escape) goes back to the families; Escape on the
families closes the menu. Choices are saved at once in `~/.config/wille/wille.conf`, the
file that updates never replace (see "Your settings file" below).

| Setting | Values | Applies |
| --- | --- | --- |
| Keyboard layout | AZERTY, QWERTY | at once (also the lock and the login screen) |
| Color scheme | system, dark, light | at once (see "Dark mode") |
| Screen layout | best, manual | at once, on trial for ten seconds (see "Screens") |
| Main screen | displayport, hdmi | at once, on trial |
| Fullscreen HDR | off, automatic | at once, on trial |
| Adaptive sync | off, fullscreen, always | at once, on trial |
| Best means | resolution, refresh rate | at once, on trial |
| Screen scale | auto, 100%, 125%, 150%, 200% | at once, on trial |
| Color depth | 8-bit, 10-bit | at once, on trial for ten seconds (see "Color depth") |
| Interface sounds | on, off | at once |
| Reconnect Bluetooth | on, off | at once (see "Reconnecting") |
| Panel loading | background, on demand, at start | after the shell restarts |
| Motion | full, reduced (no curtain sweep) | after the shell restarts |
| Lock after idle | 1, 2, 5 (default), 10, 15, 30 minutes, 1 hour, never | at once |
| Cursor | angular (Wille), system | at once (system: next login) |
| Custom cursor theme | name of an installed theme, shown when Cursor is CUSTOM | at once |
| Cursor size | 24, 32, 48 | at once |
| Bar title | WILLE, hostname, username, custom, none | at once |
| Bar text | your words (24 characters at most), shown when the title is CUSTOM | at once |
| Taskbar edge | bottom, top, left, right | at once |
| Taskbar | retracts, always open | at once |
| Wrong passwords before lockout | 3, 5, 10, never | at the next lock |
| First lockout | 15, 30, 60, 120 seconds | at the next lock |
| Shortcuts (KEYBOARD family) | browser, file manager, terminal, settings, lock, notes, clipboard, minimize, restore, taskbar: type the keys, for example `SUPER + SHIFT + H` | at once (Hyprland reloads) |

### Search

Press `/` (or `Ctrl + F`) to search: type a few words and the left column keeps only the
families that have a match (with the number of rows), and the right column the rows that
match all the words, looking at the name, the note, the setting's key, the family name and
the current value. Enter keeps the filter and returns to the list; Escape clears it (a
further Escape goes back, then closes the menu). Closing the menu always clears the search.

The TOOLS family: run the health check, check for updates, open the logbook, add a
wallpaper, test the keyboard again, and restart the shell (the menu turns that line orange
when a setting you changed needs it).

From a terminal: `wille-settings --list`, `--get KEY`, `--set KEY VALUE`, `--reset [KEY]`.
A value that is not on the list is refused, and a hand-edited bad value is ignored.


### Trying a change

Changes to the look of the screen are tried first: the colour scheme, motion, the cursor
(theme, name, size) and the dock position. The new value is applied at once, the header turns
to PRIORITY and the footer asks `KEEP <SETTING>? GOES BACK IN <N> S`. `Y` (or the KEEP
button) keeps it; `Z`, `Esc` or the REVERT button, or ten seconds without an answer, put the
old value back. Closing the menu keeps the change. Changing another setting keeps the first
one. Nothing else (typed values, shortcuts, settings that need a restart) is tried.

### Dark mode

### Screens

By default (`Screen layout` = **BEST**) every screen, the two you have now and any plugged in later, is put in its
best mode without any choice from you. `Best means` says what best is: **RESOLUTION** takes the highest
resolution a screen supports, then its highest refresh rate; **REFRESH RATE** takes the highest refresh rate
first, for a game screen whose top resolution is slow. `Screen scale` is 100% for every screen, or **AUTO** to let
Hyprland choose the size of the interface from the density of each screen (sharp screens get a larger one).
`Color depth` below adds 10 bits. A change to any of these rows is on trial for ten seconds (KEEP with `Y`), so a
screen that cannot show it comes back by itself.

`Main screen` says which screen is the main one: **DISPLAYPORT** (`DP-1`, the default) or HDMI (`HDMI-A-1`). The main
screen is the left end of the layout (position 0x0), holds workspace 1 and the other screen goes to its right and holds
workspace 2.

`Fullscreen HDR` is **OFF** by default. Hyprland switches a screen to HDR by itself when a fullscreen program (a browser
video, mpv) offers HDR content; on a screen that is not a real HDR one, or with 10 bits on, the picture can then turn
grey and washed out, and it does not always come back. OFF keeps every screen in SDR (`render:cm_auto_hdr = 0`);
AUTOMATIC leaves Hyprland to decide. If a fullscreen video in the browser looks grey, check this row first.

`Adaptive sync` (FreeSync / G-Sync compatible) is **OFF** by default: **FULLSCREEN** uses it for a fullscreen program only,
**ALWAYS** for the whole desktop (some screens flicker with it). It needs a screen and a cable that support it.

For one screen, the Control Center (Screens) still sets the resolution, scale and place screen by screen. The first
such choice switches `Screen layout` to **MANUAL**, because BEST ignores `~/.config/wille/monitors.conf`; set it back
to BEST to return to the automatic mode (the file is kept). A screen that has no choice of its own in MANUAL gets
the best mode too.

### Color depth

`Color depth` in APPEARANCE sets every screen to 10 bits per colour (1024 levels instead of 256), which removes
the visible bands in gradients and dark scenes. It is **10-BIT by default**; choose 8-BIT to go back. The
screen, the cable and the graphics driver all have to carry it: when one cannot, Hyprland falls back to 8 bits
by itself, and the change is on trial for ten seconds (KEEP with `Y`, or it goes back) in case a screen goes
black. Hyprland's own border colours are still 8-bit, and a few programs cannot capture the screen in 10 bits
(try a screenshot after the change). To check what a screen really uses: `hyprctl monitors | grep -i format`
shows `XRGB2101010` for 10 bits and `XRGB8888` for 8.

`Color scheme` in APPEARANCE tells the applications whether you want a dark or a light
theme. DARK sets `org.gnome.desktop.interface color-scheme` to `prefer-dark`, which the
xdg-desktop-portal-gtk portal passes on as the freedesktop setting
`org.freedesktop.appearance color-scheme`: GTK 4 and libadwaita programs, Firefox,
Chromium and Electron programs and Qt 6.5 or newer read it, and most follow it at once,
without a restart. It also switches the GTK 3 theme from Adwaita to Adwaita-dark (a theme
you chose yourself is left alone) and writes `gtk-application-prefer-dark-theme` in the GTK
3 and 4 `settings.ini`, for programs that read the file. LIGHT does the opposite and SYSTEM
puts the neutral value back and touches nothing afterwards. The choice is applied again at
each login by `scripts/wille-appearance.sh`. The installer lists `xdg-desktop-portal-gtk`
and `gnome-themes-extra` for this. A program that does its own theming (some Qt and KDE
applications without the portal) can ignore it; in that case set its own theme once.
With LIGHT, Wille's own panels and Waybar turn white too, live (see docs/style.md, "The white interface"); the lock screen and the login screen stay dark. Kitty and the window borders turn white too.

## Application menu (SUPER)

Type to search; the best match comes first and Enter starts it. The search ignores case
and accents and looks at the name, the generic name ("Web Browser"), the keywords, the
desktop id and the description of every application. Each word you type must match, so
`libre writer` finds LibreOffice Writer. Initials work too (`vsc` for Visual Studio Code),
and so do a few letters in order (`ffx` for Firefox). A name that starts with what you
typed beats a word that merely contains it.

The menu is opaque, with no grid behind it. The left column lists ALL, then two lists of
yours, then the categories:

| List | What it shows |
|---|---|
| PINNED | The applications you pinned, in the order you pinned them |
| RECENT | The last twelve you started, newest first |
| HIDDEN | The applications you hid. It only appears once you hid one, and it is the only place they show |

Pin with a right click on a row, the PIN button that appears on the highlighted row, or
`Ctrl + P`. Hide with the HIDE button or `Ctrl + H` (SHOW brings it back). A hidden
application leaves every list and every search; pinning a hidden one shows it again, and
hiding a pinned one unpins it. In PINNED, `Ctrl + ↑` and `Ctrl + ↓` move the highlighted
application. Pinned applications also come first in ALL and in the categories, marked by a
small diamond. Your choices are kept in `~/.local/state/wille/app-menu.json`. The PHONE
button at the bottom opens the phone panel (see "Phone link").

With nothing typed, the applications you start most, and most recently, come first. The
count fades with a half-life of 14 days, so a program you stopped using drifts down. It is
kept in `~/.local/state/wille/app-usage.json`; delete the file to start over.

The list comes from `apps.py`, which reads the `.desktop` files as the freedesktop
specification says: your own applications override the system ones, Flatpak and Snap
applications are included, entries marked Hidden or NoDisplay stay out, as do those meant
for another desktop, and a program whose TryExec is not installed. Names appear in your
language. It reads again each time the menu opens, and keeps a cache in
`~/.cache/wille/apps-index.json` that is rebuilt whenever a `.desktop` file changes.

Starting an application goes through the same script: the Exec line is split properly
(quotes, `%f`/`%u` and similar codes), `Path=` is used, and programs marked Terminal=true
open in your terminal (`$TERMINAL`, then kitty, foot, alacritty, wezterm, xterm). A program
that cannot start, or stops at once, leaves a PRIORITY line in the logbook (source APPS).

From a terminal: `python3 ~/.config/quickshell/apps.py --list`, `--exec ID` (shows the
command without running it), `--launch ID`, `--pin ID`, `--unpin ID`, `--move ID up|down`,
`--hide ID` and `--unhide ID`.

## Taskbar for minimized windows

Hyprland has no minimize, so Wille adds one. `SUPER + H` puts the active window away; it
disappears from the workspace and appears as a tile in the taskbar. The taskbar stays
retracted to a thin handle on a screen edge (one small tick per minimized window) and
shows itself for a moment each time you minimize something.

- Put the pointer on the handle to open the strip. Click a tile to bring the window back
  to the workspace you are on and focus it; middle-click, or the `×` that appears on the
  tile, closes it; RESTORE ALL brings everything back.
- Rest the pointer on a tile for a preview card beside the strip: the application, the
  full window title and, when Hyprland provides one, a live picture of the window. If it
  does not (it depends on the compositor), the card shows the text only.
- `SUPER + SHIFT + H` brings back the window minimized last, without the mouse.
- `SUPER + CTRL + H` opens the strip by hand, even when nothing is minimized, and closes
  it again.
- Settings (gear, or `SUPER + I`), group TASKBAR: the edge (bottom, top, left or right)
  and whether it retracts or stays open while a window is minimized. They apply at once.
- Only the handle and the open strip react to the pointer; the rest of the edge lets
  clicks through. With reduced motion the strip opens without the slide.

### Kept applications and the order of the tiles

Right-click a tile and it turns into a small menu: ◂ ▸ (▴ ▾ on a side edge) move the tile
one place along the strip, and PIN keeps the application of a minimized window in the
taskbar; on a kept application the same cell reads UNPIN. On a narrow tile the cell shows
`+` and `−` instead of the words. Right-click again, or leave the strip, to close the menu.

A kept application has a tile of its own whether or not a window is minimized, marked
with small corner brackets. What a click does depends on where the application is:

| Tile reads | The application is | A click |
|---|---|---|
| a tick on the edge, the window title | minimized | brings the window back |
| the window title, no tick | open on a workspace | goes to it and focuses it |
| greyed, NOT RUNNING | closed | starts it |

A second window of a kept application folds into the same tile (×2). Middle-click and `×`
close a minimized window only; they do nothing on a tile with nothing minimized. Since a
kept application stays in the strip, the handle is always on the edge once you keep one,
and with ALWAYS OPEN the strip stays open. Kept applications are matched to windows by
window class, and started from their `.desktop` file (the same ones the SUPER menu shows);
if an application has none, the command line of the running window is kept instead.

To keep an application without the mouse: `dock.py pin` (the active window),
`dock.py pin ADDRESS`, or `dock.py pin-app DESKTOP_ID`, for example from a key binding in
`~/.config/hypr/user.lua`. `dock.py unpin pin:ID` drops it, `dock.py pins` lists them.
The list is `~/.config/wille/dock-pinned.json`, plain JSON you can edit or keep in your
dotfiles (`classes` are lowercase window classes). It is not part of "BACK UP SETTINGS",
which saves `wille.conf` only. The order of the tiles is in
`~/.local/state/wille/dock-layout.json`; a new tile goes last, and a tile that goes away
takes its place with it.

Under the hood a minimized window sits on the hidden workspace `special:minimized`, and
`dock.py` does the moving: `dock.py list`, `minimize [ADDRESS]`, `restore ADDRESS`,
`restore-last`, `restore-all`, `close ADDRESS`, plus `pin`, `pin-app`, `unpin`, `pins`,
`activate KEY` and `move KEY STEP` for the kept applications. The order in which windows
were minimized (what SUPER + SHIFT + H brings back) is kept in
`~/.local/state/wille/dock-order.json` and is not changed by moving tiles. Moves and
failures are logged in the logbook (source DOCK). The list is read when the strip opens
and whenever Hyprland reports a window opening, closing or moving (a burst counts once),
so a window that closes on its own leaves the strip at once. Nothing is polled while idle,
and nothing is read at all while there is no tile on the strip. Only if no Hyprland event
ever arrives does the strip look every four seconds while it is open.

## Your settings file

Everything the settings menu changes is written to `~/.config/wille/wille.conf`. It lives
outside every folder the installer manages, so a reinstall or an update never replaces,
backs up away or rolls back it: your choices stay the same from one version to the next.
Keep it in your dotfiles if you like; it is plain text.

The installer creates it the first time, as a commented template listing every choice
with its default. Nothing is active until a line loses its `#`. Edit it by hand or use the
menu, they work on the same file:

```
# Format: key = value, one per line. Comments on their own line.
sounds = off
dock-edge = left
lock-seconds = 60
browser = firefox --private-window
file-manager = thunar
```

- A value that is not allowed is ignored (the default applies), so a typo cannot break
  the shell. If a key appears twice, the last one wins.
- When the menu changes a value, your comments, blank lines and any keys this version
  does not know are kept.
- `browser` and `file-manager` are the programs started by `SUPER + B` and `SUPER + E`;
  they are not in the menu. Hyprland reads them when it loads its configuration, so run
  `hyprctl reload` (or log in again) after changing them.
- The keyboard layout is not in the file: the lock screen and the login screen also use
  it, so `wille-keyboard.sh` keeps it separately (in `~/.local/state/wille`, which updates
  also leave alone).
- Versions before this one kept the choices in `~/.local/state/wille/settings`. The first
  run copies the valid ones into the new file and renames the old one `settings.migrated`.

From a terminal: `wille-settings.sh --path` (where the file is), `--get KEY`,
`--set KEY VALUE`, `--reset [KEY]`, `--init`.

## Bar title

The word in the middle of the top bar is WILLE by default. The settings menu has "Bar
title" (BAR group): WILLE, the host name, your user name, CUSTOM, or NONE. With CUSTOM,
a "Bar text" line appears under it: press Enter on it, type the words (24 characters at
most), Enter saves and Escape gives up. They are kept as `bar-text` in
`~/.config/wille/wille.conf`, which you can also edit by hand (markup characters are shown
as plain text):

    bar-title = custom
    bar-text = GARDE-VOIR

The bar refreshes at once (`wille-title.sh --refresh` sends Waybar signal 9).

## Shortcuts

The KEYBOARD family of the settings menu lists eleven keys you can change: browser, file
manager, terminal, drop-down terminal, settings menu, lock, quick notes, clipboard history, minimize,
restore and taskbar. Press Enter on a line, then press the new keys together (SUPER + SHIFT + H);
the line shows what you hold, and the shortcut is saved as soon as you press the last key.
Escape cancels. A combination already used by another action is refused with its name, and
a bare letter (no SUPER, CTRL or ALT) is refused too. While the keys are awaited, Hyprland's
shortcuts are switched off (so SUPER + L does not lock the screen); they come back when the
choice ends, and a safety timer brings them back after 20 s if the menu is closed in some
other way (`scripts/wille-capture.sh --stop` does it by hand; the self check reports it if
they stay off). Hyprland reloads its configuration at once. Hand-edited values in
`wille.conf` may only use letters, digits, `_`, `:` and ` + `; anything else is refused,
and a bad value leaves the default key in place. The line is
`bind-lock = SUPER + SHIFT + L` in the file; `wille-settings.sh --reset bind-lock` brings
the default back. Wille does not check that a key is free: if two actions share one,
Hyprland keeps both and the first one wins.

## Cursor

The cursor is the angular Wille theme (`Wille-Angular`): straight edges, bevelled corners,
near-black with a white outline and one cyan face; nothing is rounded. `install.sh` puts it
in `~/.local/share/icons/Wille-Angular`. The settings menu has "Cursor" (angular, custom or
system) and "Cursor size" (24, 32, 48). A change applies at once to Hyprland and GTK;
programs that are already open keep their old cursor until they restart, and going back to
"system" takes effect at the next login. Shapes: arrow, hand, text, crosshair, busy,
working, help, forbidden, move, grab, closed grab and the resize arrows, with the usual
names (`hand2`, `xterm`, `sb_h_double_arrow`, ...) linked to them. `assets/cursors/Wille-Angular/preview.png`
shows them; `python3 tools/make-cursors.py` redraws the theme (it needs Pillow).

CUSTOM uses any cursor theme installed on the computer: choose CUSTOM, then press Enter on
"Custom cursor theme" and type its folder name (`NieR-Cursors`, `Bibata-Modern-Classic`,
...; letters, digits, dots, dashes, underscores and spaces). It is looked for in `~/.icons`,
`~/.local/share/icons` and the system `icons` folders; if it is not found, the angular
theme is used. `scripts/wille-cursor.sh --list` shows the installed themes. In
`wille.conf`: `cursor = custom` and `cursor-name = NieR-Cursors`.

To base the cursor on another theme with a licence that allows changes, such as
[NieR-Cursors](https://github.com/Beinsezii/NieR-Cursors) (MIT), unpack its release (or find
it in `~/.icons` or `/usr/share/icons`) and run:

    python3 tools/restyle-cursors.py PATH/TO/NieR-Cursors --notice PATH/TO/LICENSE

(needs `python-pillow`, `python-numpy`, `python-opencv`). Every cursor and animation frame
is recoloured to black, white and cyan and redrawn with straight sides and bevels, then
written to `assets/cursors/Wille-Angular`, the licence copied beside it as `NOTICE-...`.
Run `./install.sh` again to install the result.

## Lock after idle

The settings menu has "Lock after idle" in the LOCK group: how long without keyboard or
mouse before the session locks (1, 2, 5, 10, 15 or 30 minutes, 1 hour, or never; five by
default). The screen turns off 30 seconds after the lock. With "never" the session is not
locked and the screen is not turned off by idle time; it is still locked when the computer
goes to sleep.

The choice applies at once: `wille-idle.sh --apply` rewrites the timeouts and restarts
hypridle, which starts counting from zero. At login, `wille-idle.sh --start` runs hypridle
with the same timeouts. They are written into `$XDG_RUNTIME_DIR/wille/hypridle.conf` from
`~/.config/hypr/hypridle.conf`, which stays the base. `wille-idle.sh --print` shows the
result. The line in `wille.conf` is `idle-lock = 10` (minutes, 0 for never).

## Memory

Quickshell and Waybar start with `MALLOC_ARENA_MAX=2`. Without it glibc gives every thread
of these multi-threaded programs its own memory arena, and each keeps freed memory it does
not give back; two arenas hold less. To see what they use now:
`ps -o pid,rss,cmd -C quickshell,waybar,Hyprland` (RSS is in kilobytes).

### Panel loading

The Control Center, the power menu and the notes drawer are the large panels. By default
(BACKGROUND) the shell builds each one a few seconds after it starts, one at a time, while
you are not asking for anything, so the first opening is as quick as the next ones and the
start of the session is not slowed down. The setting `Panel loading` in the DESKTOP family
changes this:

| Value | What happens | First opening |
| --- | --- | --- |
| BACKGROUND (default) | each panel is built about 4 to 6 seconds after the shell starts | immediate |
| ON DEMAND | a panel is built the first time you open it, and not before | slower, once per session |
| AT START | everything is built at once, as before | immediate |

ON DEMAND keeps the shell lighter in memory; the price is paid once, at the first opening.
`RUN SELF CHECK` (settings menu) times one opening of each panel, "speed", and reports more
than one second as a failure, so you can see what your machine does with each value. The notification area, the settings menu, the taskbar and the clipboard
are never delayed: a notification can arrive at any moment, the settings menu is the way
back if a panel misbehaves, and the clipboard records what you copy from the start. A
panel that is closed does nothing: its checks (audio, Bluetooth, notifications) run only
while it is open. The line in `wille.conf` is `panels = demand` (or `eager`).

## No dimming behind menus

The Control Center, the SUPER menu, the power menu and the settings menu no longer darken
the screen behind them; the windows underneath stay as they are. A click beside the menu
still closes it. (The brightness slider's own dimming of the screen is unrelated and stays.)

## Bluetooth list

The Control Center asks BlueZ for its devices with one D-Bus call (`bluetooth.py list`)
every three seconds while it is open; `bluetoothctl` is only a fallback. If the list could
not be read properly, the logbook gets one PRIORITY line, "device list: ...", which says
which way was used. Run `python3 ~/.config/quickshell/bluetooth.py list` in a terminal to
see exactly what the panel sees: the first line is `yes` or `no` (powered), then one line
per device (`MAC|name|connected|paired|trusted|battery`).

BlueZ sometimes lists one device several times (a classic and a low-energy address, an old
pairing beside a new one, a copy found while scanning). The Bluetooth list merges entries
with the same name into one line: LINKED if one of them is linked, PAIRED if one is paired.
Connect and disconnect act on the right address, and "Remove" deletes the pairing of all of
them. Devices known only by their address are never merged.

### Battery level

A linked device that reports its battery shows it beside LINKED, as "LINKED · 80%". The
level comes from BlueZ (`org.bluez.Battery1`), so it appears only when the device tells:
most Bluetooth Low Energy keyboards, mice and earbuds do; some headsets only report it
over a profile BlueZ may need its experimental mode for (`bluetoothd -E`). A device that
does not tell shows plain LINKED. A device that is not linked has no level to show.

### Reconnecting

The BLUETOOTH group of the settings menu has **Reconnect devices** (ON by default). While
it is on, `bluetooth.py reconnect` connects the devices that are paired and trusted but not
linked, when the session starts (it waits up to twenty seconds for BlueZ) and right after
you switch Bluetooth on in the Control Center. It tries the devices linked most recently
first, at most three, and gives each fifteen seconds. A device that is out of range is
skipped quietly; each try is one ROUTINE line in the logbook. It never switches the adapter
on by itself, never pairs, and never touches a device that is not trusted: connecting a
device from the Control Center trusts it. With the setting OFF nothing is connected for you.
Run `python3 ~/.config/quickshell/bluetooth.py reconnect` in a terminal to see what it does.
