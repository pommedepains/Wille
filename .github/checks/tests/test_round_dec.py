"""Screens, automatic night, the shortcut sheet, export/import, the bar tooltip, terminal suggestions."""
from __future__ import annotations

import json
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
QS = REPO_ROOT / "config/quickshell"


def sh(script: Path, *args: str, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([str(script), *args], env=env, text=True, capture_output=True, timeout=60)


class Sandbox(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.config = self.root / "config"
        self.state = self.root / "state"
        self.env = {
            "PATH": "/usr/bin:/bin", "HOME": str(self.root),
            "XDG_CONFIG_HOME": str(self.config), "XDG_STATE_HOME": str(self.state),
            "WILLE_SETTINGS_FILE": str(self.config / "wille/wille.conf"),
            "WILLE_LOG_FILE": str(self.root / "logbook.log"),
            "WILLE_KEYBOARD_SKIP_SYSTEM": "1",
        }


MONITORS = [
    {"name": "DP-1", "description": "Main", "width": 2560, "height": 1440, "refreshRate": 143.97, "scale": 1.0,
     "x": 0, "y": 0, "availableModes": ["2560x1440@143.97Hz", "2560x1440@60.00Hz", "1920x1080@144.00Hz", "1920x1080@60.00Hz"]},
    {"name": "HDMI-A-1", "description": "Side", "width": 1920, "height": 1080, "refreshRate": 100.0, "scale": 1.0,
     "x": 2560, "y": 0, "availableModes": ["1920x1080@100.00Hz", "1920x1080@60.00Hz", "1280x720@60.00Hz"]},
]


class ScreensTests(Sandbox):
    def setUp(self) -> None:
        super().setUp()
        fake = self.root / "bin"
        fake.mkdir()
        (fake / "hyprctl").write_text(
            "#!/bin/sh\n"
            f"if [ \"$1\" = monitors ]; then cat {self.root / 'monitors.json'}; exit 0; fi\n"
            f"echo \"$@\" >> {self.root / 'hyprctl.log'}\n")
        (fake / "hyprctl").chmod(0o755)
        (self.root / "monitors.json").write_text(json.dumps(MONITORS))
        self.env.update({"WILLE_HYPRCTL": str(fake / "hyprctl"), "WILLE_MONITORS_WATCHDOG": "0"})
        self.script = QS / "scripts/monitors_ctl.py"
        self.conf = self.config / "wille/monitors.conf"

    def test_list_describes_every_screen(self) -> None:
        data = json.loads(sh(self.script, "list", env=self.env).stdout)
        self.assertEqual([m["name"] for m in data["monitors"]], ["DP-1", "HDMI-A-1"])
        self.assertEqual(data["monitors"][0]["modeLabel"], "2560x1440 144 HZ")
        self.assertEqual(data["monitors"][1]["positionLabel"], "RIGHT OF DP-1")
        self.assertFalse(data["pending"])

    def test_cycling_the_resolution_writes_it_down_and_reloads(self) -> None:
        self.assertEqual(sh(self.script, "cycle", "DP-1", "mode", env=self.env).returncode, 0)
        lines = self.conf.read_text().splitlines()
        self.assertIn("DP-1|1920x1080@144.00Hz|0x0|1", lines)
        self.assertIn("HDMI-A-1|1920x1080@100.00Hz|2560x0|1", lines)   # the other screen is kept as it is
        self.assertEqual((self.root / "hyprctl.log").read_text().strip(), "reload")

    def test_a_choice_made_here_switches_the_layout_to_manual(self) -> None:
        settings = str(QS / "wille-settings.sh")
        self.assertEqual(sh(settings, "--get", "screens", env=self.env).stdout.strip(), "best")
        sh(self.script, "cycle", "DP-1", "mode", env=self.env)
        self.assertEqual(sh(settings, "--get", "screens", env=self.env).stdout.strip(), "manual")

    def test_scale_and_place_have_their_own_choices(self) -> None:
        sh(self.script, "cycle", "DP-1", "scale", env=self.env)
        self.assertIn("DP-1|2560x1440@143.97Hz|0x0|1.25", self.conf.read_text().splitlines())
        sh(self.script, "cycle", "HDMI-A-1", "position", env=self.env)
        # It sits right of DP-1 now; the next place is left of it.
        self.assertIn("HDMI-A-1|1920x1080@100.00Hz|-1920x0|1", self.conf.read_text().splitlines())

    def test_revert_puts_the_screens_back_and_keep_stops_waiting(self) -> None:
        sh(self.script, "cycle", "DP-1", "mode", env=self.env)
        self.assertTrue(json.loads(sh(self.script, "list", env=self.env).stdout)["pending"])
        sh(self.script, "revert", env=self.env)
        self.assertFalse(self.conf.exists())      # there was no file before
        sh(self.script, "cycle", "DP-1", "mode", env=self.env)
        sh(self.script, "keep", env=self.env)
        self.assertTrue(self.conf.exists())
        self.assertFalse(json.loads(sh(self.script, "list", env=self.env).stdout)["pending"])

    def test_a_second_change_still_goes_back_to_the_first_state(self) -> None:
        sh(self.script, "cycle", "DP-1", "mode", env=self.env)
        sh(self.script, "cycle", "DP-1", "scale", env=self.env)
        sh(self.script, "revert", env=self.env)
        self.assertFalse(self.conf.exists())

    def test_bad_names_and_fields_are_refused(self) -> None:
        self.assertNotEqual(sh(self.script, "cycle", "DP-1", "refresh", env=self.env).returncode, 0)
        self.assertNotEqual(sh(self.script, "cycle", "../x", "mode", env=self.env).returncode, 0)
        self.assertNotEqual(sh(self.script, "cycle", "NOPE-1", "mode", env=self.env).returncode, 0)
        self.assertFalse(self.conf.exists())

    def test_hyprland_reads_the_choices_and_the_panel_has_the_sub_menu(self) -> None:
        lua = (REPO_ROOT / "config/hypr/hyprland.lua").read_text()
        self.assertIn("monitors.conf", lua)
        cc = (QS / "widgets/ControlCenter.qml").read_text()
        self.assertIn('{key:"screens",   label:"Screens"}', cc)
        self.assertIn("monitors_ctl.py", cc)
        self.assertIn("screensAct(actionKey)", cc)


class NightTests(Sandbox):
    def night(self, hour: str, *args: str) -> subprocess.CompletedProcess:
        env = dict(self.env, WILLE_NOW_HOUR=hour, WILLE_STATE_DIR=str(self.state / "wille"))
        return sh(QS / "scripts/wille-night.sh", *args, env=env)

    def settings(self, *args: str) -> str:
        return sh(QS / "wille-settings.sh", *args, env=self.env).stdout.strip()

    def test_the_period_follows_the_two_hours_across_midnight(self) -> None:
        self.assertEqual(self.night("21", "--period").stdout.strip(), "night")
        self.assertEqual(self.night("3", "--period").stdout.strip(), "night")
        self.assertEqual(self.night("7", "--period").stdout.strip(), "day")
        self.assertEqual(self.night("19", "--period").stdout.strip(), "day")
        self.assertEqual(self.night("20", "--period").stdout.strip(), "night")

    def test_nothing_changes_while_it_is_off(self) -> None:
        self.settings("--set", "color-scheme", "light")
        self.night("23", "--tick")
        self.assertEqual(self.settings("--get", "color-scheme"), "light")

    def test_it_sets_the_scheme_when_an_hour_is_crossed_and_leaves_a_manual_choice_alone(self) -> None:
        self.settings("--set", "night-mode", "auto")
        self.night("22", "--tick")
        self.assertEqual(self.settings("--get", "color-scheme"), "dark")
        self.settings("--set", "color-scheme", "light")     # by hand, in the middle of the night
        self.night("23", "--tick")
        self.assertEqual(self.settings("--get", "color-scheme"), "light")
        self.night("8", "--tick")                          # the morning hour
        self.assertEqual(self.settings("--get", "color-scheme"), "light")
        self.night("21", "--tick")
        self.assertEqual(self.settings("--get", "color-scheme"), "dark")

    def test_the_hours_come_from_the_settings(self) -> None:
        self.settings("--set", "night-from", "23")
        self.settings("--set", "night-until", "5")
        self.assertEqual(self.night("22", "--period").stdout.strip(), "day")
        self.assertEqual(self.night("4", "--period").stdout.strip(), "night")

    def test_hyprland_starts_one_watcher(self) -> None:
        lua = (REPO_ROOT / "config/hypr/hyprland.lua").read_text()
        self.assertIn("wille-night.sh", lua)
        self.assertIn("pgrep", lua.split("wille-night.sh")[0].splitlines()[-1])


class ShortcutSheetTests(Sandbox):
    def listing(self) -> list[list[str]]:
        out = sh(QS / "wille-binds.sh", "--list", env=self.env).stdout
        return [line.split("\t") for line in out.splitlines()]

    def test_every_shortcut_of_hyprland_is_on_the_sheet(self) -> None:
        lua = (REPO_ROOT / "config/hypr/hyprland.lua").read_text()
        bound = set(re.findall(r'hl\.bind\(shortcut\("[a-z]+", "([^"]+)"\)', lua))
        bound |= set(re.findall(r'hl\.bind\("([^"]+)"', lua))
        sheet = {row[1] for row in self.listing()}
        raw = (QS / "wille-binds.sh").read_text()
        skipped = {k for k in bound if "\" .. " in k}
        skipped.add("SUPER + Super_L")      # a tap on SUPER: the sheet says "SUPER (tap)"
        self.assertIn("SUPER (tap)", sheet)
        missing = []
        for keys in bound - skipped:
            if keys in raw or keys.replace("code:49", "KEY UNDER ESC") in sheet:
                continue
            missing.append(keys)
        # The loops (arrows, digits, super + tap) are written as one line each on the sheet.
        self.assertEqual(sorted(missing), [], "shortcuts bound in hyprland.lua but missing from wille-binds.sh")

    def test_a_changed_shortcut_is_marked_and_shown_as_chosen(self) -> None:
        self.assertTrue(all(row[3] == "0" for row in self.listing()))
        sh(QS / "wille-settings.sh", "--set", "bind-notes", "SUPER + SHIFT + N", env=self.env)
        row = next(r for r in self.listing() if r[2] == "Quick notes")
        self.assertEqual(row[1:], ["SUPER + SHIFT + N", "Quick notes", "1"])

    def test_the_sheet_is_a_panel_with_a_bind_and_a_setting(self) -> None:
        self.assertIn("Shortcuts { id: shortcutsSheet }", (QS / "shell.qml").read_text())
        self.assertIn("Shortcuts 1.0 Shortcuts.qml", (QS / "widgets/qmldir").read_text())
        panel = (QS / "widgets/Shortcuts.qml").read_text()
        self.assertIn('target: "shortcuts"', panel)
        self.assertIn("Qt.Key_Escape", panel)


class ExportImportTests(Sandbox):
    def run_settings(self, *args: str) -> subprocess.CompletedProcess:
        return sh(QS / "wille-settings.sh", *args, env=self.env)

    def test_an_export_carries_the_settings_and_the_screen_layout_back(self) -> None:
        self.run_settings("--set", "dock-edge", "left")
        (self.config / "wille/monitors.conf").write_text("DP-1|1920x1080@144.00Hz|0x0|1\n")
        archive = self.root / "mine.tar.gz"
        self.assertEqual(self.run_settings("--export", str(archive)).returncode, 0)
        names = subprocess.run(["tar", "-tzf", str(archive)], capture_output=True, text=True).stdout.split()
        self.assertEqual(sorted(names), ["monitors.conf", "wille.conf"])
        self.run_settings("--reset")
        (self.config / "wille/monitors.conf").unlink()
        result = self.run_settings("--import", str(archive))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.run_settings("--get", "dock-edge").stdout.strip(), "left")
        self.assertEqual((self.config / "wille/monitors.conf").read_text(), "DP-1|1920x1080@144.00Hz|0x0|1\n")

    def test_an_archive_with_anything_else_in_it_is_refused(self) -> None:
        work = self.root / "evil"
        work.mkdir()
        (work / "wille.conf").write_text("dock-edge = left\n")
        (work / ".bashrc").write_text("echo hello\n")
        archive = self.root / "evil.tar.gz"
        subprocess.run(["tar", "-czf", str(archive), "-C", str(work), "wille.conf", ".bashrc"], check=True)
        result = self.run_settings("--import", str(archive))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("not a setting", result.stderr)
        self.assertNotEqual(self.run_settings("--get", "dock-edge").stdout.strip(), "left")

    def test_a_path_that_climbs_out_is_refused(self) -> None:
        archive = self.root / "climb.tar.gz"
        subprocess.run(["tar", "-czf", str(archive), "--transform", "s|^wille.conf|../wille.conf|",
                        "-P", "-C", str(self.root), "--files-from", "/dev/null"], check=False)
        work = self.root / "w"
        work.mkdir()
        (work / "wille.conf").write_text("x = y\n")
        subprocess.run(["tar", "-czf", str(archive), "-C", str(work), "--transform", "s|^|../|", "-P", "wille.conf"], check=True)
        self.assertNotEqual(self.run_settings("--import", str(archive)).returncode, 0)

    def test_a_link_inside_an_archive_is_refused(self) -> None:
        work = self.root / "linked"
        work.mkdir()
        secret = self.root / "secret.txt"
        secret.write_text("dock-edge = left\n")
        (work / "wille.conf").symlink_to(secret)
        archive = self.root / "linked.tar.gz"
        subprocess.run(["tar", "-czf", str(archive), "-C", str(work), "wille.conf"], check=True)
        result = self.run_settings("--import", str(archive))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("not a plain file", result.stderr)
        self.assertNotEqual(self.run_settings("--get", "dock-edge").stdout.strip(), "left")

    def test_an_imported_program_with_shell_syntax_is_left_out_but_the_rest_is_kept(self) -> None:
        work = self.root / "shellish"
        work.mkdir()
        (work / "wille.conf").write_text(
            "browser = firefox; touch /tmp/pwned\nfile-manager = $(id)\nterminal = foot\ndock-edge = left\n")
        archive = self.root / "shellish.tar.gz"
        subprocess.run(["tar", "-czf", str(archive), "-C", str(work), "wille.conf"], check=True)
        result = self.run_settings("--import", str(archive))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("left out 2 setting", result.stderr)
        stored = (self.config / "wille/wille.conf").read_text()
        self.assertNotIn("touch", stored)
        self.assertNotIn("$(id)", stored)
        self.assertIn("terminal = foot", stored)
        self.assertEqual(self.run_settings("--get", "dock-edge").stdout.strip(), "left")

    def test_a_program_setting_takes_plain_words_only(self) -> None:
        for good in ("firefox", "firefox --private-window", "flatpak run org.mozilla.firefox",
                     "/usr/bin/flatpak run --branch=stable --command=firefox org.mozilla.firefox @@u"):
            self.assertEqual(self.run_settings("--set", "browser", good).returncode, 0, good)
        for bad in ("x; id", "x | y", "x && y", "$(id)", "`id`", "x > f", "x 'y'", 'x "y"'):
            self.assertNotEqual(self.run_settings("--set", "browser", bad).returncode, 0, bad)

    def test_what_is_not_an_archive_is_refused(self) -> None:
        junk = self.root / "junk.tar.gz"
        junk.write_text("not an archive")
        self.assertNotEqual(self.run_settings("--import", str(junk)).returncode, 0)
        self.assertNotEqual(self.run_settings("--import", str(self.root / "missing")).returncode, 0)


class BarTooltipTests(unittest.TestCase):
    def test_the_reading_and_the_three_busiest_programs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "ps").write_text("1 firefox 12.5 3.0\n2 code 8.0 9.1\n3 bash 1.0 0.1\n4 idle 0 0\n")
            (root / "mem").write_text("MemTotal: 1000 kB\nMemAvailable: 400 kB\n")
            (root / "stat").write_text("cpu  100 0 100 800 0 0 0 0 0 0\n")
            env = {"PATH": "/usr/bin:/bin", "WILLE_TOP_PS": str(root / "ps"), "WILLE_TOP_MEMINFO": str(root / "mem"),
                   "WILLE_TOP_STAT": str(root / "stat"), "WILLE_TOP_SAMPLE": "0"}
            data = json.loads(sh(QS / "scripts/wille-top.sh", "mem", env=env).stdout)
            self.assertIn(" 60", data["text"])
            self.assertEqual(data["tooltip"].count("\n"), 2)         # three lines
            self.assertIn("firefox", data["tooltip"])
            self.assertNotIn("idle", data["tooltip"])
            cpu = json.loads(sh(QS / "scripts/wille-top.sh", "cpu", env=env).stdout)
            self.assertTrue(cpu["text"].startswith("CPU"))

    def test_odd_program_names_cannot_break_the_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ps = Path(tmp) / "ps"
            ps.write_text('1 we"ird<b>\\name 5.0 1.0\n')
            env = {"PATH": "/usr/bin:/bin", "WILLE_TOP_PS": str(ps), "WILLE_TOP_STAT": "/proc/stat", "WILLE_TOP_SAMPLE": "0"}
            data = json.loads(sh(QS / "scripts/wille-top.sh", "cpu", env=env).stdout)
            self.assertNotIn("<", data["tooltip"])

    def test_the_bar_uses_the_two_custom_modules(self) -> None:
        config = (REPO_ROOT / "config/waybar/config.jsonc").read_text()
        self.assertIn('"custom/cpu"', config)
        self.assertIn('"custom/memory"', config)
        self.assertIn("wille-top.sh", config)


class TerminalSuggestionTests(unittest.TestCase):
    bashrc = (REPO_ROOT / "config/bash/.bashrc").read_text()

    def test_ble_is_loaded_first_and_attached_last(self) -> None:
        self.assertLess(self.bashrc.index("--noattach"), self.bashrc.index("wille-prompt.sh"))
        self.assertGreater(self.bashrc.index("ble-attach"), self.bashrc.index("bashrc.local"))

    def test_it_can_be_turned_off_and_is_only_used_when_installed(self) -> None:
        self.assertIn("terminal-suggest", self.bashrc)
        self.assertIn("[[ -r \"$_wille_ble\" ]]", self.bashrc)
        self.assertIn("[[ ${BLE_VERSION-} ]] && ble-attach", self.bashrc)

    def test_the_bashrc_still_works_without_ble(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env = {"PATH": "/usr/bin:/bin", "HOME": tmp, "XDG_CONFIG_HOME": f"{tmp}/c", "XDG_DATA_HOME": f"{tmp}/d"}
            result = subprocess.run(["bash", "--norc", "-i", "-c", f". {REPO_ROOT}/config/bash/.bashrc; echo reached"],
                                    env=env, capture_output=True, text=True, timeout=30)
            self.assertIn("reached", result.stdout)

    def test_the_installer_pins_a_commit_and_survives_a_failure(self) -> None:
        text = (REPO_ROOT / "install.sh").read_text()
        self.assertRegex(text, r'BLESH_COMMIT="[0-9a-f]{40}"')
        self.assertIn("WILLE_SKIP_BLESH", text)
        self.assertIn("The terminal works without them", text)
        self.assertIn("install_blesh\n", text.split("main()")[1])

    def test_the_setting_and_the_blerc_exist(self) -> None:
        self.assertIn("terminal-suggest|", (QS / "wille-settings.sh").read_text())
        blerc = (QS / "wille-blerc.sh").read_text()
        self.assertIn("complete_auto_complete=1", blerc)
        self.assertIn("auto_complete=", blerc)


if __name__ == "__main__":
    unittest.main()
