"""scripts/power_ctl.py: the power profile of power-profiles-daemon."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPT = REPO_ROOT / "config/quickshell/scripts/power_ctl.py"

LISTING = """  performance:
    CpuDriver:\tintel_pstate
    PlatformDriver:\tplatform_profile
    Degraded:\t{degraded}

* balanced:
    CpuDriver:\tintel_pstate
    PlatformDriver:\tplatform_profile

  power-saver:
    CpuDriver:\tintel_pstate
    PlatformDriver:\tplatform_profile
"""


class PowerTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="wille-power-")
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.state = self.root / "state"
        self.state.write_text("balanced\n")
        self.calls = self.root / "calls"
        self.install_tool("no")

    def install_tool(self, degraded: str, fail_set: bool = False) -> None:
        listing = self.root / "listing"
        listing.write_text(LISTING.format(degraded=degraded))
        tool = self.bin / "powerprofilesctl"
        tool.write_text(f"""#!/bin/sh
echo "$@" >> {self.calls}
case "$1" in
  list) cat {listing} ;;
  get) cat {self.state} ;;
  set) {'exit 1' if fail_set else f'echo "$2" > {self.state}'} ;;
esac
""")
        tool.chmod(0o755)

    def run_script(self, *args: str, path: str | None = None) -> subprocess.CompletedProcess[str]:
        env = {"PATH": path if path is not None else f"{self.bin}:/usr/bin:/bin"}
        return subprocess.run([sys.executable, "-I", str(SCRIPT), *args], env=env, text=True,
                              capture_output=True, timeout=30)

    def test_status_lists_the_profiles_slowest_first_and_the_active_one(self) -> None:
        out = json.loads(self.run_script("status").stdout)
        self.assertEqual(out["profiles"], ["power-saver", "balanced", "performance"])
        self.assertEqual((out["active"], out["available"], out["degraded"]), ("balanced", True, ""))

    def test_set_switches_and_reports_the_new_state(self) -> None:
        done = self.run_script("set", "performance")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout)["active"], "performance")
        self.assertIn("set performance", self.calls.read_text())

    def test_an_unknown_profile_is_refused_before_anything_runs(self) -> None:
        for bad in ("turbo", "../x", "performance; reboot", ""):
            done = self.run_script("set", bad)
            self.assertEqual(done.returncode, 1, bad)
            self.assertFalse(json.loads(done.stdout)["ok"])
        self.assertNotIn("set ", self.calls.read_text())

    def test_a_failing_daemon_is_reported(self) -> None:
        self.install_tool("no", fail_set=True)
        done = self.run_script("set", "power-saver")
        self.assertEqual(done.returncode, 1)
        self.assertFalse(json.loads(done.stdout)["ok"])

    def test_the_degraded_reason_is_shown(self) -> None:
        self.install_tool("yes (lap-detected)")
        self.assertEqual(json.loads(self.run_script("status").stdout)["degraded"], "lap-detected")

    def test_without_the_tool_it_says_not_available(self) -> None:
        out = json.loads(self.run_script("status", path="/nonexistent").stdout)
        self.assertEqual((out["ok"], out["available"], out["profiles"]), (True, False, []))

    def test_bad_usage_exits_with_two(self) -> None:
        self.assertEqual(self.run_script("frobnicate").returncode, 2)
        self.assertEqual(self.run_script("set").returncode, 2)


class WiringTests(unittest.TestCase):
    def test_the_control_center_uses_it_and_the_package_is_listed(self) -> None:
        center = (REPO_ROOT / "config/quickshell/widgets/ControlCenter.qml").read_text()
        self.assertIn("power_ctl.py", center)
        self.assertIn('"bottom.power"', center)
        view = (REPO_ROOT / "config/quickshell/components/controlcenter/ControlCenterView.qml").read_text()
        self.assertIn("onPowerStatusChanged", view)
        self.assertIn("power-profiles-daemon", (REPO_ROOT / "packages/pacman.txt").read_text().split())


if __name__ == "__main__":
    unittest.main()
