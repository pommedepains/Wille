-- Wille's authoritative Hyprland configuration.
-- Requires Hyprland 0.55.2 or newer.
--
-- Window corners are cut, not rounded. A superellipse power of 1 turns
-- Hyprland's corner mask into a straight diagonal (a chamfer), and the border
-- follows it. The global decoration:rounding_power option is clamped to >= 2
-- on 0.55.x, but the per-window rule accepts 1, so the bevel is a window rule.
-- The cut is rounding * power / 2 pixels per leg; the rule caps rounding at 20.

local home = os.getenv("HOME")
assert(home and home ~= "", "HOME must be set")
local config_home = os.getenv("XDG_CONFIG_HOME")
if not config_home or config_home == "" then
    config_home = home .. "/.config"
end
local quickshell_dir = config_home .. "/quickshell"
local options = require("wille_options")

local function shell_quote(value)
    return "'" .. value:gsub("'", [['"'"']]) .. "'"
end

local function quickshell_script(name)
    return shell_quote(quickshell_dir .. "/" .. name)
end

local function exec(command)
    return hl.dsp.exec_cmd(command)
end

-- Keyboard layout chosen at the first start (wille-keyboard.sh): "us" is QWERTY,
-- "fr" is AZERTY. Anything else, or no answer yet, is "us". user.lua loads last
-- and can still set its own kb_layout.
local function saved_keyboard_layout()
    local state_home = os.getenv("XDG_STATE_HOME")
    if not state_home or state_home == "" then
        state_home = home .. "/.local/state"
    end
    local file = io.open(state_home .. "/wille/keyboard-layout", "r")
    if not file then
        return "us"
    end
    local value = file:read("l")
    file:close()
    if value == "us" or value == "fr" then
        return value
    end
    return "us"
end

-- The interface colour chosen in the settings (Color scheme: LIGHT): wille-appearance.sh writes
-- "light" or "dark" there, and reloads this file when it changes.
local function interface_is_light()
    local state_home = os.getenv("XDG_STATE_HOME")
    if not state_home or state_home == "" then
        state_home = home .. "/.local/state"
    end
    local file = io.open(state_home .. "/wille/appearance", "r")
    if not file then
        return false
    end
    local value = file:read("l")
    file:close()
    return value == "light"
end
local light_interface = interface_is_light()

-- A value from the user's own settings file, ~/.config/wille/wille.conf (see
-- wille-settings.sh): "key = value" lines, "#" starts a comment. The installer never
-- replaces that file, so these choices survive updates. nil when the key is not set.
local function wille_conf(key)
    local file = io.open(config_home .. "/wille/wille.conf", "r")
    if not file then
        return nil
    end
    local found
    for line in file:lines() do
        if not line:match("^%s*#") then
            local name, value = line:match("^%s*([^=]-)%s*=%s*(.-)%s*$")
            if name == key and value ~= "" then
                found = value
            end
        end
    end
    file:close()
    return found
end

-- A key combination chosen in the settings menu (SHORTCUTS), as "SUPER + SHIFT + H".
-- Anything that is not plain keys joined by " + " is ignored, so the default stays.
local function shortcut(name, default)
    local value = wille_conf("bind-" .. name)
    if value and not value:find("[^%w_:%s%+]") and value:match("^[%w_:]") then
        return value
    end
    return default
end

-- Start a background program only if this user is not already running it, so a
-- reload, a second login script or an old autostart can never double it up.
-- `name` is the exact process name that pgrep -x matches.
local function once(name, command)
    hl.exec_cmd("pgrep -u \"$(id -u)\" -x " .. name .. " >/dev/null || exec " .. command)
end

------------------
---- MONITORS ----
------------------

-- See https://wiki.hypr.land/Configuring/Basics/Monitors/
-- By default every screen gets its best mode (Settings > APPEARANCE: Screen layout = BEST), which is
-- the highest resolution, or the highest refresh rate, as chosen in "Best means"; the scale and the
-- color depth are settings too. With Screen layout = MANUAL the choices made in the Control Center
-- (Screens) are used instead: ~/.config/wille/monitors.conf, one "name|mode|position|scale" per line.
-- A predefined mode cannot be combined with another ("highres,highrr" is not a mode), so one is chosen.
local best_mode = wille_conf("screens-best") == "refresh" and "highrr" or "highres"
local best_scale = wille_conf("screens-scale") or "1"
if not best_scale:match("^[%d%.]+$") and best_scale ~= "auto" then
    best_scale = "1"
end
local manual = wille_conf("screens") == "manual"

-- The main screen (Settings > APPEARANCE > Main screen): the DisplayPort one unless HDMI is asked for.
-- It sits at 0x0 (the left end of the layout), holds workspace 1 and starts with the focus; the other
-- one goes to its right and holds workspace 2. The order below is the order they are placed in.
local main_screen = wille_conf("screens-main") == "hdmi" and "HDMI-A-1" or "DP-1"
local side_screen = main_screen == "DP-1" and "HDMI-A-1" or "DP-1"

local monitors = {
    [main_screen] = { mode = best_mode, position = "0x0", scale = best_scale },
    [side_screen] = { mode = best_mode, position = "auto", scale = best_scale },
}
local monitor_order = { main_screen, side_screen }

local function read_monitor_choices()
    local file = io.open(config_home .. "/wille/monitors.conf", "r")
    if not file then
        return
    end
    for line in file:lines() do
        local name, mode, position, scale = line:match("^([%w%-_:%.]+)|([%w%.@,]+)|([%w%-]+)|([%d%.]+)$")
        if name then
            if not monitors[name] then
                table.insert(monitor_order, name)
            end
            monitors[name] = { mode = mode, position = position, scale = scale }
        end
    end
    file:close()
end
if manual then
    read_monitor_choices()
end

-- Color depth chosen in the settings menu (Color depth): 10 bits unless 8 is asked for. A screen or
-- a cable that cannot carry 10 bits is dropped to 8 by Hyprland itself.
local bitdepth = wille_conf("color-depth") == "8" and 8 or 10

for _, name in ipairs(monitor_order) do
    local choice = monitors[name]
    hl.monitor({
        output   = name,
        mode     = choice.mode,
        position = choice.position,
        scale    = choice.scale,
        bitdepth = bitdepth,
    })
end

-- Any other screen, now or plugged in later, gets the best mode too, to the right of the others.
hl.monitor({
    output   = "",
    mode     = best_mode,
    position = "auto",
    scale    = best_scale,
    bitdepth = bitdepth,
})

-- Adaptive sync (Settings > APPEARANCE > Adaptive sync, FreeSync / G-Sync): OFF unless asked for.
-- misc:vrr is 0 (off), 1 (always) or 2 (fullscreen programs only).
local vrr_modes = { always = 1, fullscreen = 2 }
local vrr_mode = vrr_modes[wille_conf("screens-vrr") or ""]
if vrr_mode then
    hl.config({ misc = { vrr = vrr_mode } })
end

-- Fullscreen HDR (Settings > APPEARANCE > Fullscreen HDR). Hyprland switches a screen to HDR by itself
-- when a fullscreen program (a browser video, mpv) offers HDR content, and with 10 bits on, a screen
-- that is not a real HDR one, or one that does not come back, shows a washed-out grey picture. OFF
-- (the default) keeps the screens in SDR; AUTOMATIC leaves Hyprland's own behaviour.
if wille_conf("screens-hdr") ~= "auto" then
    hl.config({ render = { cm_auto_hdr = 0 } })
end

hl.workspace_rule({
    workspace = "1",
    monitor = main_screen,
    default = true,
    persistent = true,
})

hl.workspace_rule({
    workspace = "2",
    monitor = side_screen,
    persistent = true,
})

hl.env("PATH", "/usr/local/sbin:/usr/local/bin:/usr/bin:/usr/sbin:/bin:/sbin")
-- The cursor chosen in the settings menu: the angular Wille theme unless "system" is set.
local cursor_size = wille_conf("cursor-size")
if not (cursor_size and cursor_size:match("^%d+$")) then
    cursor_size = "24"
end
hl.env("XCURSOR_SIZE", cursor_size)
-- "custom" names an installed theme (cursor-name); if it is not found, the angular one.
local function cursor_theme_exists(name)
    local home = os.getenv("HOME") or ""
    local data = os.getenv("XDG_DATA_HOME") or (home .. "/.local/share")
    for _, dir in ipairs({ home .. "/.icons", data .. "/icons", "/usr/share/icons", "/usr/local/share/icons" }) do
        local file = io.open(dir .. "/" .. name .. "/cursors/left_ptr", "rb")
        if file then
            file:close()
            return true
        end
    end
    return false
end

local cursor_choice = wille_conf("cursor")
if cursor_choice ~= "system" then
    local theme = "Wille-Angular"
    local custom = wille_conf("cursor-name")
    if cursor_choice == "custom" and custom and custom:match("^[%w%._ %-]+$") and cursor_theme_exists(custom) then
        theme = custom
    end
    hl.env("XCURSOR_THEME", theme)
end
hl.env("QT_QPA_PLATFORM", "wayland")
hl.env("QT_WAYLAND_DISABLE_WINDOWDECORATION", "1")

hl.config({
    input = {
        kb_layout = saved_keyboard_layout(),
        follow_mouse = 1,
        sensitivity = 0,
        touchpad = {
            natural_scroll = true,
            -- A laptop works at once: a tap is a click, and the pad sleeps while you type.
            tap_to_click = true,
            disable_while_typing = true,
        },
    },
    general = {
        gaps_in = 4,
        gaps_out = 8,
        border_size = 1,
        col = {
            active_border = light_interface and "rgba(0a7d9aff)" or "rgba(1ec8f0ff)",
            inactive_border = light_interface and "rgba(cfcfd0aa)" or "rgba(151515aa)",
        },
        layout = "dwindle",
    },
    decoration = {
        rounding = 0,
        blur = {
            enabled = false,
        },
        shadow = {
            enabled = false,
        },
    },
    animations = {
        enabled = true,
    },
    dwindle = {
        preserve_split = true,
    },
    master = {
        new_status = "master",
        mfact = 0.55,
    },
    misc = {
        -- Lets the supervised launcher replace a crashed session-lock client
        -- with Hyprlock instead of leaving the compositor on its lockdead UI.
        allow_session_lock_restore = true,
    },
})

hl.curve("wille", {
    type = "bezier",
    points = { { 0.4, 0 }, { 0.2, 1 } },
})

hl.animation({ leaf = "windows", enabled = true, speed = 4, bezier = "wille", style = "slide" })
hl.animation({ leaf = "windowsOut", enabled = true, speed = 3, bezier = "wille", style = "slide" })
hl.animation({ leaf = "fade", enabled = true, speed = 4, bezier = "wille" })
hl.animation({ leaf = "workspaces", enabled = true, speed = 5, bezier = "wille", style = "slidevert" })
hl.animation({ leaf = "specialWorkspace", enabled = true, speed = 5, bezier = "wille", style = "slidevert" })

-- A program may ask to be maximized when it opens (kitty does, from its saved
-- window state). Ignore the request: windows open at their tiled size, and
-- SUPER + D / SUPER + F still maximize or fullscreen on demand.
hl.window_rule({
    name = "wille-suppress-maximize",
    match = { class = ".*" },
    suppress_event = "maximize",
})

hl.window_rule({
    name = "wille-bevel",
    match = { class = ".*" },
    rounding = 20,
    rounding_power = 1.0,
})

hl.window_rule({
    name = "wille-quickshell",
    match = { class = "^(quickshell)$" },
    float = true,
    pin = true,
    no_blur = true,
    no_shadow = true,
    -- HUD panels draw their own square frames; keep them uncut.
    rounding = 0,
})

hl.window_rule({
    name = "wille-spotify",
    match = { class = "^(Spotify)$" },
    workspace = "special:spotify",
    fullscreen = true,
})

-- The drop-down terminal (scripts/dropdown_ctl.py): kept on its own special workspace, which
-- slides in from the top. The script makes it a bar under the Waybar and hides it again when
-- another window gets the focus.
hl.window_rule({
    name = "wille-dropdown",
    match = { class = "^(wille-dropdown)$" },
    workspace = "special:dropdown",
    float = true,
    no_shadow = true,
})

hl.window_rule({
    name = "wille-yazi-picker",
    match = { class = "^(qs-yazi-picker)$" },
    float = true,
    size = { 900, 600 },
    center = true,
})

-- Applications.
-- A program chosen in the settings is run through a shell by Hyprland, and wille.conf can come from
-- an imported archive: only plain words (letters, digits and . _ / + = : @ - and spaces) are run, so no
-- ; | & $ ` quote or redirection ever reaches the shell. Anything else keeps the default.
local function safe_command(value, default)
    if value and value:match("^[%w%._/+ =:@-]+$") then
        return value
    end
    return default
end

local browser = safe_command(wille_conf("browser"), "vivaldi")
local fileManager = safe_command(wille_conf("file-manager"), "dolphin")
-- MALLOC_ARENA_MAX=2: glibc otherwise gives each thread its own memory arena, which
-- keeps a multi-threaded Qt program holding on to freed memory; two arenas use less RAM.
local quickshell_command = "env MALLOC_ARENA_MAX=2 "
if options.vm_software_gl then
    quickshell_command = quickshell_command .. "LIBGL_ALWAYS_SOFTWARE=1 GALLIUM_DRIVER=llvmpipe "
end
quickshell_command = quickshell_command
    .. "QT_QPA_PLATFORM=wayland "
    .. "QT_WAYLAND_DISABLE_WINDOWDECORATION=1 /usr/bin/qs"

hl.on("hyprland.start", function()
    -- --no-duplicate: a second desktop shell is refused, not stacked.
    -- wille-settings.sh --exec adds the choices made in the settings menu to the
    -- environment, then runs the command as it is.
    -- wille-safe.sh counts the session start and, after three in fifteen minutes, leaves the
    -- shell out (safe mode) until it is restarted by hand.
    hl.exec_cmd(quickshell_script("scripts/wille-safe.sh") .. " --start-shell "
        .. quickshell_script("wille-settings.sh") .. " --exec " .. quickshell_command .. " --no-duplicate")
    -- The session report (wille-session.sh): the start is noted here, the end by the power menu.
    hl.exec_cmd(quickshell_script("scripts/wille-session.sh") .. " --start")
    -- The assistant's wake word listener, only when the settings ask for it (ai-backend and ai-mic).
    hl.exec_cmd("python3 -S " .. shell_quote(quickshell_dir .. "/scripts/assistant_ctl.py") .. " wake-apply")
    hl.exec_cmd(quickshell_script("scripts/wille-cursor.sh") .. " --apply")
    hl.exec_cmd(quickshell_script("scripts/wille-appearance.sh") .. " --apply")
    -- The keyboard question comes first, so a password at the lock is typed on the
    -- right layout. Then lock at login only when no password was typed to get in
    -- (autologin). After an SDDM login the password was just entered. See
    -- lock-on-start.sh.
    hl.exec_cmd(quickshell_script("wille-keyboard.sh") .. " --first-run; " .. quickshell_script("lock-on-start.sh"))
    -- wille-idle.sh runs hypridle with the delay chosen in the settings menu.
    once("hypridle", quickshell_script("wille-idle.sh") .. " --start")
    once("udiskie", "udiskie")
    once("waybar", quickshell_script("scripts/wille-waybar.sh") .. " --start")
    -- Automatic night (setting night-mode): one watcher, started once.
    hl.exec_cmd("pgrep -u \"$(id -u)\" -f \"wille-night.sh --watch\" >/dev/null || exec setsid " .. quickshell_script("scripts/wille-night.sh") .. " --watch")
    -- Starts whichever polkit agent is installed, unless one already runs; if none
    -- can start, the reason goes to the logbook (wille-log.sh --show).
    hl.exec_cmd(quickshell_script("polkit-agent.sh") .. " --start")
    -- The Bluetooth devices used last come back (setting bt-reconnect; waits for BlueZ).
    hl.exec_cmd("python3 -S " .. quickshell_script("bluetooth.py") .. " reconnect --wait")
    hl.exec_cmd(quickshell_script("wave-check.sh"))
    -- One health check, 30 seconds in, when everything has had time to come up.
    hl.exec_cmd("sleep 30; " .. quickshell_script("wille-health.sh") .. " --run")
    -- Once, after the first health check: what is left to set up (network, time zone), in one notification.
    hl.exec_cmd("sleep 45; " .. quickshell_script("scripts/wille-firstrun.sh") .. " --run")
    once("awww-daemon", "awww-daemon")

    if options.boot_wallpaper then
        hl.exec_cmd([=[sleep 4; find "$HOME/Pictures/wallpapers" -maxdepth 1 -type f \( -iname '*.jpg' -o -iname '*.jpeg' -o -iname '*.png' -o -iname '*.webp' \) -print0 | sort -z | head -z -n 1 | xargs -0 -r awww img --]=])
    end
end)

-- Launcher and Quickshell panels.
hl.bind(shortcut("browser", "SUPER + B"), exec(browser))
hl.bind(shortcut("files", "SUPER + E"), exec(fileManager))
hl.bind("SUPER + Super_L", exec("qs ipc call willeShell toggleMenu"), { release = true })
hl.bind("SUPER + Tab", exec(quickshell_script("ctrl.sh")))
hl.bind(shortcut("notes", "SUPER + N"), exec("qs ipc --path " .. shell_quote(quickshell_dir .. "/shell.qml")
    .. " call willeShell toggleNotes"))
hl.bind(shortcut("clipboard", "SUPER + C"), exec("qs ipc --path " .. shell_quote(quickshell_dir .. "/shell.qml")
    .. " call willeShell toggleClipboard"))
-- The assistant is set aside until Settings > ASSISTANT > Assistant is ON: its keys are not bound.
if wille_conf("ai-enabled") == "on" then
    hl.bind(shortcut("assistant", "SUPER + A"), exec("qs ipc call assistant toggle"))
    hl.bind(shortcut("assistant-listen", "SUPER + SHIFT + A"), exec("qs ipc call assistant listen"))
end
hl.bind(shortcut("lock", "SUPER + L"), exec(quickshell_script("lock.sh")), { release = true })
hl.bind("SUPER + Return", exec("qs ipc call willeShell togglePlayer"))
hl.bind("SUPER + SHIFT + Return", exec("qs ipc call willeShell toggleFront"))

-- Applications.
local kitty_command = "/usr/bin/kitty"
if options.vm_software_gl then
    kitty_command = "env LIBGL_ALWAYS_SOFTWARE=1 GALLIUM_DRIVER=llvmpipe KITTY_GPU_DISABLED=1 /usr/bin/kitty"
end

-- Another terminal chosen in the settings (APPS, or `wille defaults terminal`) replaces kitty here.
local chosen_terminal = wille_conf("terminal")
if chosen_terminal and chosen_terminal ~= "kitty" and safe_command(chosen_terminal, nil) then
    kitty_command = chosen_terminal
end

hl.bind(shortcut("terminal", "SUPER + T"), exec(kitty_command))
-- The key under Esc (² on AZERTY, ` on QWERTY) slides a terminal in from the top.
hl.bind(shortcut("dropdown", "SUPER + code:49"), exec(quickshell_script("scripts/dropdown_ctl.py") .. " toggle"))
hl.bind("SUPER + M", function()
    if #hl.get_windows({ class = "Spotify" }) > 0 then
        hl.dispatch(hl.dsp.workspace.toggle_special("spotify"))
    else
        hl.exec_cmd("spotify")
    end
end)
hl.bind("SUPER + R", exec(quickshell_script("restart.sh")))
-- The way out when the shell holds the keyboard or an input inhibitor is up: restarts only the
-- desktop shell (never the lock), and works even while the screen is locked.
hl.bind("CTRL + ALT + SHIFT + R", exec(quickshell_script("restart.sh")), { locked = true })
hl.bind("SUPER + P", exec(quickshell_script("wallpaper.sh")))
hl.bind(shortcut("settings", "SUPER + I"), exec("qs ipc call settings toggle"))
hl.bind(shortcut("shortcuts", "SUPER + F1"), exec("qs ipc call shortcuts toggle"))
-- Minimize: Hyprland has none, so the window is kept on a hidden workspace and listed in
-- the taskbar (dock.py, widgets/Dock.qml).
hl.bind(shortcut("minimize", "SUPER + H"), exec(quickshell_script("dock.py") .. " minimize"))
hl.bind(shortcut("restore", "SUPER + SHIFT + H"), exec(quickshell_script("dock.py") .. " restore-last"))
hl.bind(shortcut("taskbar", "SUPER + CTRL + H"), exec("qs ipc call dock toggle"))
hl.bind("SUPER + SHIFT + J", exec(quickshell_script("wille-log.sh") .. " --view"))

-- Window management.
hl.bind("SUPER + Q", hl.dsp.window.close())
hl.bind("SUPER + F", hl.dsp.window.fullscreen())
hl.bind("SUPER + V", hl.dsp.window.float({ action = "toggle" }))
hl.bind("SUPER + Escape", hl.dsp.exit())
hl.bind("SUPER + D", hl.dsp.window.fullscreen({ mode = "maximized" }))
hl.bind("SUPER + W", function()
    hl.config({ general = { layout = "master" } })
end)
hl.bind("SUPER + SHIFT + W", function()
    hl.config({ general = { layout = "dwindle" } })
end)

-- Focus and directional movement.
hl.bind("ALT + Tab", hl.dsp.window.cycle_next())
hl.bind("ALT + SHIFT + Tab", hl.dsp.window.cycle_next({ next = false }))

local directions = {
    left = "left",
    right = "right",
    up = "up",
    down = "down",
}

for key, direction in pairs(directions) do
    hl.bind("SUPER + " .. key, hl.dsp.focus({ direction = direction }))
    hl.bind("SUPER + SHIFT + " .. key, hl.dsp.window.move({ direction = direction }))
end

-- Workspaces.
hl.bind("SUPER + S", hl.dsp.workspace.toggle_special("magic"))
hl.bind("SUPER + SHIFT + S", hl.dsp.window.move({ workspace = "special:magic" }))

for workspace = 1, 10 do
    local key = workspace % 10
    hl.bind("ALT + " .. key, hl.dsp.focus({ workspace = workspace }))
    hl.bind("SUPER + SHIFT + " .. key, hl.dsp.window.move({ workspace = workspace }))
end

hl.bind("SUPER + mouse_down", hl.dsp.focus({ workspace = "e+1" }))
hl.bind("SUPER + mouse_up", hl.dsp.focus({ workspace = "e-1" }))
hl.bind("SUPER + mouse:272", hl.dsp.window.drag(), { mouse = true })
hl.bind("SUPER + mouse:273", hl.dsp.window.resize(), { mouse = true })

-- Audio, brightness, and screenshots.
hl.bind("XF86AudioRaiseVolume", exec("wpctl set-volume @DEFAULT_AUDIO_SINK@ 5%+"))
hl.bind("XF86AudioLowerVolume", exec("wpctl set-volume @DEFAULT_AUDIO_SINK@ 5%-"))
hl.bind("XF86AudioMute", exec("wpctl set-mute @DEFAULT_AUDIO_SINK@ toggle"))
hl.bind("XF86MonBrightnessUp", exec("brightnessctl set 5%+"))
hl.bind("XF86MonBrightnessDown", exec("brightnessctl set 5%-"))
-- A screenshot, then a small panel to copy it, save it or open it (scripts/wille-shot.sh).
hl.bind("ALT + SHIFT + S", exec(quickshell_script("scripts/wille-shot.sh") .. " region"))
hl.bind("Print", exec(quickshell_script("scripts/wille-shot.sh") .. " region"))
hl.bind("SHIFT + Print", exec(quickshell_script("scripts/wille-shot.sh") .. " screen"))
hl.bind("CTRL + Print", exec(quickshell_script("scripts/wille-shot.sh") .. " text"))
-- A video of the screen: the same key starts and stops it (the bar shows REC while it runs).
hl.bind(shortcut("record", "ALT + Print"), exec(quickshell_script("scripts/wille-shot.sh") .. " record region"))
hl.bind(shortcut("record-screen", "ALT + SHIFT + Print"), exec(quickshell_script("scripts/wille-shot.sh") .. " record screen"))

-- Loaded last so machine-specific settings can override Wille defaults.
-- The installer always creates and preserves this module.
require("user")
