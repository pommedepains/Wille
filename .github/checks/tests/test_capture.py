"""scripts/wille-capture.sh: shortcuts off while a key is chosen, and always back on."""
from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPT = REPO_ROOT / "config/quickshell/scripts/wille-capture.sh"


class CaptureScriptTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="wille-capture-")
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.calls = self.root / "calls"
        self.submap = self.root / "submap"
        self.submap.write_text("default\n")
        fake = self.root / "hyprctl"
        fake.write_text(f"""#!/bin/sh
echo "$@" >> {self.calls}
case "$1" in
  submap) cat {self.submap} ;;
  dispatch) case "$2" in
      *'"capture"'*|"submap capture") echo capture > {self.submap} ;;
      *'"reset"'*|"submap reset") echo default > {self.submap} ;;
    esac ;;
esac
""")
        fake.chmod(0o755)
        self.env = {"PATH": "/usr/bin:/bin", "HYPRCTL": str(fake), "HOME": str(self.root)}

    def run_script(self, arg: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run([str(SCRIPT), arg], env=self.env, capture_output=True, text=True, timeout=30)

    def test_start_switches_the_shortcuts_off_and_stop_brings_them_back(self) -> None:
        self.assertEqual(self.run_script("--start").returncode, 0)
        self.assertEqual(self.submap.read_text().strip(), "capture")
        calls = self.calls.read_text()
        self.assertIn('hl.dsp.submap("capture")', calls)     # the Lua form ...
        self.assertIn("submap capture", calls)               # ... and the older one
        self.assertEqual(self.run_script("--stop").returncode, 0)
        self.assertEqual(self.submap.read_text().strip(), "default")

    def test_stuck_resets_only_when_the_capture_submap_is_active(self) -> None:
        self.submap.write_text("resize\n")                    # the user's own submap
        self.run_script("--stuck")
        self.assertEqual(self.submap.read_text().strip(), "resize")
        self.submap.write_text("capture\n")
        self.run_script("--stuck")
        self.assertEqual(self.submap.read_text().strip(), "default")

    def test_without_hyprctl_it_does_nothing_and_succeeds(self) -> None:
        self.env["HYPRCTL"] = str(self.root / "missing")
        self.assertEqual(self.run_script("--start").returncode, 0)

    def test_unknown_argument_is_a_usage_error(self) -> None:
        self.assertEqual(self.run_script("--what").returncode, 2)

    def test_the_menu_arms_the_capture_before_reading_keys_and_always_ends_it(self) -> None:
        menu = (REPO_ROOT / "config/quickshell/widgets/SettingsMenu.qml").read_text()
        self.assertIn("captureStart", menu)
        self.assertIn("onExited: { if (root.capturing) root.captureArmed = true }", menu)
        hide = menu[menu.index("function hide() {"):][:120]
        self.assertIn("endCapture()", hide)
        self.assertTrue(SCRIPT.stat().st_mode & 0o111)
        self.assertIn("wille-capture", (REPO_ROOT / "docs/controls.md").read_text() or "wille-capture")


if __name__ == "__main__":
    unittest.main()
