"""The drop-down terminal: scripts/dropdown_ctl.py against a fake hyprctl."""
from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPT = REPO_ROOT / "config/quickshell/scripts/dropdown_ctl.py"
MONITOR = {"name": "DP-1", "x": 0, "y": 0, "width": 2560, "height": 1440, "scale": 1.0,
           "reserved": [0, 38, 0, 0], "focused": True, "specialWorkspace": {"name": ""}}


class DropdownTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="wille-dropdown-")
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.log = self.root / "calls.log"
        self.clients = self.root / "clients.json"
        self.monitors = self.root / "monitors.json"
        self.clients.write_text("[]")
        self.set_monitors([MONITOR])
        hyprctl = self.root / "hyprctl"
        hyprctl.write_text(f'''#!/bin/sh
echo "$*" >> "{self.log}"
case "$*" in
  "-j clients") cat "{self.clients}" ;;
  "-j monitors") cat "{self.monitors}" ;;
esac
''')
        hyprctl.chmod(hyprctl.stat().st_mode | stat.S_IXUSR)
        self.hyprctl = hyprctl

    def set_monitors(self, monitors: list[dict]) -> None:
        self.monitors.write_text(json.dumps(monitors))

    def window(self, workspace: str = "special:dropdown") -> None:
        self.clients.write_text(json.dumps([{"class": "wille-dropdown", "address": "0xabc", "workspace": {"name": workspace}}]))

    def run_script(self, *args: str, terminal: str = "true") -> subprocess.CompletedProcess:
        env = dict(os.environ, WILLE_HYPRCTL=str(self.hyprctl), WILLE_DROPDOWN_TERMINAL=terminal, WILLE_DROPDOWN_WAIT="1", WILLE_DROPDOWN_NOWATCH="1")
        return subprocess.run([sys.executable, str(SCRIPT), *args], env=env, text=True, capture_output=True)

    def calls(self) -> str:
        return self.log.read_text() if self.log.exists() else ""

    def test_the_first_toggle_starts_the_terminal_and_sizes_it_when_it_appears(self) -> None:
        marker = self.root / "started"
        appear = self.root / "appear.sh"
        appear.write_text(f'''#!/bin/sh
touch "{marker}"
printf '%s' '[{{"class":"wille-dropdown","address":"0xabc","workspace":{{"name":"special:dropdown"}}}}]' > "{self.clients}"
''')
        appear.chmod(0o755)
        done = self.run_script("toggle", terminal=str(appear))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue(marker.exists())
        self.assertIn("dispatch resizewindowpixel exact 2548 260,address:0xabc", self.calls())
        self.assertIn("dispatch movewindowpixel exact 6 44,address:0xabc", self.calls())
        self.assertNotIn("togglespecialworkspace", self.calls())     # the window rule already shows it

    def test_the_geometry_is_the_screen_width_and_a_bar_under_the_waybar(self) -> None:
        self.window()
        self.run_script("toggle")
        self.assertIn("exact 2548 260,address:0xabc", self.calls())   # a bar: 260 px, far below 40 % of the screen

    def test_a_scaled_screen_is_measured_in_layout_pixels(self) -> None:
        self.set_monitors([dict(MONITOR, scale=2.0, width=3840, height=2160, reserved=[0, 38, 0, 0])])
        self.window()
        self.run_script("toggle")
        self.assertIn("exact 1908 260,address:0xabc", self.calls())

    def test_a_toggle_with_the_window_present_slides_the_special_workspace(self) -> None:
        self.window()
        self.run_script("toggle")
        self.assertIn("dispatch togglespecialworkspace dropdown", self.calls())

    def test_it_is_placed_on_the_focused_screen(self) -> None:
        other = dict(MONITOR, name="HDMI-A-1", x=2560, focused=False)
        focused = dict(MONITOR, name="DP-2", x=5120, focused=True)
        self.set_monitors([other, focused])
        self.window()
        self.run_script("toggle")
        self.assertIn("exact 5126 44,address:0xabc", self.calls())

    def test_status_says_absent_hidden_or_shown(self) -> None:
        self.assertEqual(self.run_script("status").stdout.strip(), "absent")
        self.window()
        self.assertEqual(self.run_script("status").stdout.strip(), "hidden")
        self.set_monitors([dict(MONITOR, specialWorkspace={"name": "special:dropdown"})])
        self.assertEqual(self.run_script("status").stdout.strip(), "shown")

    def test_a_terminal_that_cannot_start_is_reported(self) -> None:
        done = self.run_script("toggle", terminal="/nonexistent/terminal")
        self.assertEqual(done.returncode, 1)
        self.assertIn("could not start", done.stderr)

    def test_an_unknown_command_prints_the_usage(self) -> None:
        done = self.run_script("dance")
        self.assertEqual(done.returncode, 2)
        self.assertIn("dropdown_ctl.py toggle", done.stderr)


class WiringTests(unittest.TestCase):
    def test_hyprland_has_the_rule_the_bind_and_the_animation(self) -> None:
        text = (REPO_ROOT / "config/hypr/hyprland.lua").read_text()
        self.assertIn('class = "^(wille-dropdown)$"', text)
        self.assertIn('workspace = "special:dropdown"', text)
        self.assertIn('shortcut("dropdown", "SUPER + code:49")', text)
        self.assertIn("dropdown_ctl.py", text)
        self.assertIn('leaf = "specialWorkspace"', text)

    def test_the_shortcut_can_be_changed_in_the_settings(self) -> None:
        self.assertIn("bind-dropdown|KEYBOARD|Drop-down terminal", (REPO_ROOT / "config/quickshell/wille-settings.sh").read_text())


if __name__ == "__main__":
    unittest.main()
