from __future__ import annotations

import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

REPO = Path(__file__).parents[3]
SHELL = REPO / "config/quickshell"


class NativeIntegrationTests(unittest.TestCase):
    def test_registered_types_and_singleton_members_exist(self) -> None:
        for qmldir in SHELL.rglob("qmldir"):
            for line in qmldir.read_text().splitlines():
                fields = line.split()
                if fields and fields[-1].endswith(".qml"):
                    self.assertTrue((qmldir.parent / fields[-1]).is_file(), line)
        sources = list(SHELL.rglob("*.qml")) + list(SHELL.rglob("*.js"))
        for name, folder in (("Settings", "settings"), ("Theme", "theme")):
            text = (SHELL / folder / (name + ".qml")).read_text()
            members = set(re.findall(r"property\s+\w+\s+(\w+)\s*:", text))
            members.update(re.findall(r"function\s+(\w+)\s*\(", text))
            for path in sources:
                refs = set(re.findall(r"\b" + name + r"\.(\w+)", path.read_text()))
                self.assertFalse(refs - members, (path, refs - members))

    def test_startup_check_accepts_native_files_without_videos(self) -> None:
        with tempfile.TemporaryDirectory(prefix="wille-native-check-") as temp:
            env = {**os.environ, "XDG_CONFIG_HOME": str(REPO / "config"), "XDG_CACHE_HOME": temp}
            result = subprocess.run(["bash", str(SHELL / "wave-check.sh")], env=env,
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse((SHELL / "videos").exists())
            self.assertIn("Native lockscreen and picker assets verified",
                          (Path(temp) / "quickshell/wave-check.log").read_text())

    def test_startup_check_rejects_missing_or_empty_native_assets(self) -> None:
        assets = (
            "lockscreen.qml", "lockscreen/PromptView.qml", "lockscreen/StandbyView.qml",
            "lockscreen/LockFrame.qml", "lockscreen/Dtg.js", "lockscreen/PhaseArt.js",
            "lockscreen/PhaseLines.qml", "lockscreen/PhaseCpuFallback.qml",
            "lockscreen/FormationCorner.qml", "lockscreen/shaders/lines.vert.qsb",
            "lockscreen/shaders/lines.frag.qsb", "WallpaperPicker.qml",
        )
        for asset in assets:
            for empty in (False, True):
                with self.subTest(asset=asset, empty=empty), tempfile.TemporaryDirectory(
                    prefix="wille-native-assets-"
                ) as temp:
                    root = Path(temp)
                    widgets = root / "config/quickshell/widgets"
                    shutil.copytree(SHELL / "widgets", widgets)
                    if empty:
                        (widgets / asset).write_bytes(b"")
                    else:
                        (widgets / asset).unlink()
                    env = {**os.environ, "XDG_CONFIG_HOME": str(root / "config"),
                           "XDG_CACHE_HOME": str(root / "cache")}
                    result = subprocess.run(["bash", str(SHELL / "wave-check.sh")], env=env,
                                            capture_output=True, text=True, timeout=5)
                    self.assertEqual(result.returncode, 1, result.stderr)
                    self.assertIn("widgets/" + asset,
                                  (root / "cache/quickshell/wave-check.log").read_text())

    def test_clipboard_keeps_keyboard_routing_and_live_bounds(self) -> None:
        source = (SHELL / "widgets/Clipboard.qml").read_text()
        self.assertIn("keyNavigationEnabled: false", source)
        self.assertIn("root.store.moveSelection(event.key", source)
        self.assertIn("CurtainSurface {", source)
        service = source
        self.assertIn("Math.max(0, Math.min(entriesModel.count - 1, selectedIndex + step))", service)

    def test_notes_copy_feedback_and_same_size_button_remain(self) -> None:
        source = (SHELL / "widgets/QuickNotes.qml").read_text()
        self.assertIn("Quickshell.clipboardText = copyText", source)
        self.assertIn("Layout.preferredWidth: newButton.implicitWidth", source)
        self.assertIn("onCopyTextChanged: resetCopyFeedback()", source)

    def test_left_volume_popup_is_removed_but_audio_controls_remain(self) -> None:
        self.assertFalse((SHELL / "widgets/VolumeBar.qml").exists())
        self.assertNotIn("VolumeBar", (SHELL / "shell.qml").read_text())
        self.assertNotIn("VolumeBar", (SHELL / "widgets/qmldir").read_text())
        controller = (SHELL / "widgets/ControlCenter.qml").read_text()
        self.assertIn('"set-sink-volume"', controller)
        bindings = (REPO / "config/hypr/hyprland.lua").read_text()
        for key in ("XF86AudioRaiseVolume", "XF86AudioLowerVolume", "XF86AudioMute"):
            self.assertIn(key, bindings)

    def test_power_button_opens_the_power_menu(self) -> None:
        bar = (REPO / "config/waybar/config.jsonc").read_text(encoding="utf-8")
        power = bar[bar.index('"custom/power"'):]
        self.assertIn("qs ipc call power toggle", power)
        self.assertNotIn("lock.sh", power)
        self.assertIn("\uf011", power)            # power icon, no longer the padlock
        self.assertNotIn("\uf023", power)
        menu = (SHELL / "widgets/PowerMenu.qml").read_text(encoding="utf-8")
        # The IPC target is answered by shell.qml, which builds the menu on its first use.
        self.assertIn('target: "power"', (SHELL / "shell.qml").read_text(encoding="utf-8"))
        self.assertIn("function toggle()", menu)
        for command in ('"poweroff"', '"reboot"', '"suspend"', '"hybrid-sleep"', '"hibernate"'):
            self.assertIn(command, menu)
        self.assertIn("quickshell/lock.sh", menu)
        self.assertIn("PowerMenu 1.0 PowerMenu.qml", (SHELL / "widgets/qmldir").read_text())
        self.assertIn("PowerMenu {}", (SHELL / "shell.qml").read_text())

    def test_control_center_uses_the_curtain_not_a_fade(self) -> None:
        source = (SHELL / "widgets/ControlCenter.qml").read_text(encoding="utf-8")
        self.assertIn("CurtainSurface {", source)
        self.assertIn("curtainFrac", source)
        self.assertNotIn("Behavior on opacity { NumberAnimation { duration: 220 } }", source)
        self.assertNotIn("Behavior on opacity { NumberAnimation { duration: 400 } }", source)

    def test_programs_cannot_maximize_themselves_on_open(self) -> None:
        lua = (REPO / "config/hypr/hyprland.lua").read_text(encoding="utf-8")
        self.assertIn('suppress_event = "maximize"', lua)
        self.assertNotIn("wille-terminal", lua)   # terminals are tiled, not floating

    def test_waybar_formats_use_no_numeric_specifiers(self) -> None:
        # Newer Waybar passes some fields (workspace id, cpu usage) as text, and a
        # spec such as {id:02d} then crashes it: "format specifier requires numeric
        # argument".
        bar = (REPO / "config/waybar/config.jsonc").read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"\{[a-z_]+:[0-9.+#-]*[a-z]?\}", bar))

    def test_super_menu_is_opaque_without_a_grid_and_has_pin_hide_recent(self) -> None:
        menu = (SHELL / "widgets/Menu.qml").read_text(encoding="utf-8")
        self.assertNotIn("Fine grid", menu)
        self.assertNotIn("lineVsoft", menu)
        paper = re.search(r"readonly property color paper:\s*(.+)", menu)
        self.assertIsNotNone(paper)
        self.assertRegex(paper.group(1), r'^(Theme\.[a-z]+|"#[0-9a-fA-F]{6}")')   # a palette colour, no alpha channel
        for flag in ('"--pin"', '"--unpin"', '"--hide"', '"--unhide"', '"--move"'):
            self.assertIn(flag, menu)
        for key in ('"pinned"', '"recent"', '"hidden"'):
            self.assertIn(key, menu)
        self.assertIn("Qt.Key_P", menu)
        self.assertIn("Qt.Key_H", menu)

    def test_super_menu_uses_the_app_index_and_ranking(self) -> None:
        menu = (SHELL / "widgets/Menu.qml").read_text(encoding="utf-8")
        self.assertIn('import "../services/AppSearch.js" as AppSearch', menu)
        self.assertIn("AppSearch.rank(apps, searchQuery, currentCat)", menu)
        self.assertIn('"--list"]', menu)
        self.assertIn('"--launch", desktopId]', menu)
        self.assertNotIn("list-apps.sh", menu)
        self.assertFalse((SHELL / "list-apps.sh").exists())
        self.assertTrue((SHELL / "apps.py").stat().st_mode & 0o111)
        self.assertTrue((SHELL / "services/AppSearch.js").is_file())
        self.assertIn(".pragma library", (SHELL / "services/AppSearch.js").read_text(encoding="utf-8"))
        self.assertIn("apps.py services/AppSearch.js", (REPO / "install.sh").read_text(encoding="utf-8"))

    def test_taskbar_for_minimized_windows_is_wired_everywhere(self) -> None:
        dock = (SHELL / "widgets/Dock.qml").read_text(encoding="utf-8")
        self.assertIn('target: "dock"', dock)
        for call in ("toggle", "show", "hide", "refresh", "peek", "reload"):
            self.assertIn(f"function {call}(): void", dock)
        self.assertIn("dock.py", dock)
        self.assertIn("dockBar.hitZone", dock)               # only the handle and strip take the pointer
        self.assertIn('WlrLayershell.keyboardFocus: WlrKeyboardFocus.None', dock)
        self.assertIn("DockBar 1.0 DockBar.qml", (SHELL / "widgets/qmldir").read_text())
        self.assertIn("Dock 1.0 Dock.qml", (SHELL / "widgets/qmldir").read_text())
        self.assertIn("Dock {}", (SHELL / "shell.qml").read_text())
        self.assertTrue((SHELL / "dock.py").stat().st_mode & 0o111)
        lua = (REPO / "config/hypr/hyprland.lua").read_text(encoding="utf-8")
        self.assertIn('hl.bind(shortcut("minimize", "SUPER + H"), exec(quickshell_script("dock.py") .. " minimize"))', lua)
        self.assertIn('hl.bind(shortcut("restore", "SUPER + SHIFT + H"), exec(quickshell_script("dock.py") .. " restore-last"))', lua)
        self.assertIn('hl.bind(shortcut("taskbar", "SUPER + CTRL + H"), exec("qs ipc call dock toggle"))', lua)
        install = (REPO / "install.sh").read_text(encoding="utf-8")
        for asset in ("dock.py", "widgets/Dock.qml", "widgets/DockBar.qml"):
            self.assertIn(asset, install)
        self.assertIn("services dock", (REPO / ".github/checks/validate.sh").read_text(encoding="utf-8"))
        # The edge and the mode are settings, and the menu shows them.
        script = (SHELL / "wille-settings.sh").read_text(encoding="utf-8")
        self.assertIn("dock-edge|DESKTOP|", script)
        self.assertIn("dock-mode|DESKTOP|", script)

    def test_hyprland_reads_programs_from_the_settings_file(self) -> None:
        lua = (REPO / "config/hypr/hyprland.lua").read_text(encoding="utf-8")
        self.assertIn('config_home .. "/wille/wille.conf"', lua)
        self.assertIn('local browser = wille_conf("browser") or "vivaldi"', lua)
        self.assertIn('local fileManager = wille_conf("file-manager") or "dolphin"', lua)

    def test_menus_do_not_dim_the_screen_behind_them(self) -> None:
        for name, close in (("Menu", "root.closeMenu()"), ("ControlCenter", "root.close()"),
                            ("PowerMenu", "root.hide()"), ("SettingsMenu", "root.hide()")):
            with self.subTest(menu=name):
                text = (SHELL / f"widgets/{name}.qml").read_text(encoding="utf-8")
                self.assertNotIn("Dim:", text)
                self.assertNotIn("Dim background", text)
                self.assertNotIn("Qt.rgba(10/255,10/255,10/255,0.75)", text)
                self.assertNotIn("width: parent.width * (1 - root.curtainFrac)", text)   # the old dim's size
                self.assertIn(f"onClicked: {close}", text)       # a click beside the menu still closes it
        # The brightness slider's dimming surface is a different thing and stays.
        self.assertIn("wille-brightness-dimmer", (SHELL / "widgets/ControlCenter.qml").read_text(encoding="utf-8"))

    def test_less_memory_for_the_long_running_programs(self) -> None:
        lua = (REPO / "config/hypr/hyprland.lua").read_text(encoding="utf-8")
        self.assertIn('local quickshell_command = "env MALLOC_ARENA_MAX=2 "', lua)
        self.assertIn('once("waybar", quickshell_script("scripts/wille-waybar.sh") .. " --start")', lua)
        self.assertIn("MALLOC_ARENA_MAX=2", (SHELL / "scripts/wille-waybar.sh").read_text())

    def test_settings_menu_is_wired_everywhere(self) -> None:
        menu = (SHELL / "widgets/SettingsMenu.qml").read_text(encoding="utf-8")
        self.assertIn('target: "settings"', menu)
        self.assertIn("wille-settings.sh", menu)
        self.assertIn("CurtainSurface {", menu)
        for tool in ("wille-health.sh", "wille-update.sh", "wille-log.sh", "add-wallpaper.sh",
                     "wille-keyboard.sh", "restart.sh"):
            self.assertIn(tool, menu, tool)
        self.assertIn("SettingsMenu 1.0 SettingsMenu.qml", (SHELL / "widgets/qmldir").read_text())
        self.assertIn("SettingsMenu { id: settingsMenu }", (SHELL / "shell.qml").read_text())
        bar = (REPO / "config/waybar/config.jsonc").read_text(encoding="utf-8")
        gear = bar[bar.index('"custom/settings": {'):bar.index('"custom/power": {')]
        self.assertIn("qs ipc call settings toggle", gear)
        self.assertIn("\uf013", gear)
        lua = (REPO / "config/hypr/hyprland.lua").read_text(encoding="utf-8")
        self.assertIn('hl.bind(shortcut("settings", "SUPER + I"), exec("qs ipc call settings toggle"))', lua)
        # The shell, the restart and the lock all start with the chosen settings as environment.
        self.assertIn('quickshell_script("wille-settings.sh") .. " --exec "', lua)
        self.assertIn("--exec qs", (SHELL / "restart.sh").read_text())
        self.assertIn("--exec qs", (SHELL / "lock.sh").read_text())

    def test_terminal_noninteractive_use_is_silent(self) -> None:
        for name in ("wille-welcome.sh", "wille-prompt.sh"):
            result = subprocess.run(["bash", str(SHELL / name)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout, "")

    def test_deployed_code_has_no_machine_paths_or_video_players(self) -> None:
        for path in SHELL.rglob("*"):
            if path.suffix not in (".qml", ".js", ".sh", ".py"):
                continue
            text = path.read_text()
            self.assertNotRegex(text, r"/home/[^/\s]+/", str(path))
            self.assertNotIn("import QtMultimedia", text, str(path))
            self.assertNotIn("MediaPlayer {", text, str(path))


if __name__ == "__main__":
    unittest.main()
