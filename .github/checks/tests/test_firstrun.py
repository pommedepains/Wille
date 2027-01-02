"""The first start says once what is left to set up, and changes nothing."""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

QS = Path(__file__).resolve().parents[3] / "config/quickshell"


def script(path: Path, body: str) -> Path:
    path.write_text("#!/bin/sh\n" + body + "\n", encoding="utf-8")
    path.chmod(0o755)
    return path


class FirstRunTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.tree = self.root / "qs"
        (self.tree / "scripts").mkdir(parents=True)
        for rel in ("scripts/wille-firstrun.sh", "wille-log.sh"):
            shutil.copy(QS / rel, self.tree / rel)
        self.state = self.root / "state"
        self.notified = self.root / "notified"
        self.env = {
            "PATH": "/usr/bin:/bin", "HOME": str(self.root), "WILLE_STATE_DIR": str(self.state),
            "WILLE_LOG_FILE": str(self.root / "log"), "WILLE_FIRSTRUN_WAIT": "0",
            "WILLE_NMCLI": str(script(self.root / "nmcli", "echo connected")),
            "WILLE_TIMEDATECTL": str(script(self.root / "timedatectl", "echo Europe/Paris")),
            "WILLE_NOTIFY": str(script(self.root / "notify", f'echo "$@" >> "{self.notified}"')),
            "WILLE_HEALTH_FILE": str(self.root / "no-health"), "WILLE_BOOT_ID_FILE": str(self.root / "boot"),
        }
        (self.root / "boot").write_text("b1\n", encoding="utf-8")

    def run_script(self, *args: str, **extra: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run([str(self.tree / "scripts/wille-firstrun.sh"), *args], env=dict(self.env, **extra),
                              text=True, capture_output=True, timeout=30)

    def log(self) -> str:
        path = self.root / "log"
        return path.read_text(encoding="utf-8") if path.exists() else ""

    def test_a_computer_that_is_ready_says_so_only_in_the_logbook(self) -> None:
        self.assertEqual(self.run_script("--run").returncode, 0)
        self.assertIn("nothing left to set up", self.log())
        self.assertFalse(self.notified.exists())
        self.assertIn("done", self.run_script("--status").stdout)

    def test_no_network_and_a_utc_clock_are_one_notification_with_two_lines(self) -> None:
        env = {"WILLE_NMCLI": str(script(self.root / "nmcli2", "echo disconnected")),
               "WILLE_TIMEDATECTL": str(script(self.root / "td2", "echo Etc/UTC"))}
        self.run_script("--run", **env)
        said = self.notified.read_text(encoding="utf-8")
        self.assertIn("First start: 2 to check", said)
        self.assertIn("NO NETWORK", said)
        self.assertIn("TIME ZONE IS UTC", said)
        self.assertIn("NO NETWORK", self.log())

    def test_health_findings_of_this_boot_are_counted_and_those_of_another_boot_are_not(self) -> None:
        health = self.root / "health"
        health.write_text("boot=b1\nalert\tX\nadvisory\tY\n", encoding="utf-8")
        self.run_script("--run", WILLE_HEALTH_FILE=str(health))
        self.assertIn("2 HEALTH FINDINGS: wille doctor", self.notified.read_text(encoding="utf-8"))
        shutil.rmtree(self.state)
        self.notified.unlink()
        health.write_text("boot=old\nalert\tX\n", encoding="utf-8")
        self.run_script("--run", WILLE_HEALTH_FILE=str(health))
        self.assertFalse(self.notified.exists())

    def test_it_speaks_once_and_again_on_request(self) -> None:
        env = {"WILLE_TIMEDATECTL": str(script(self.root / "td2", "echo UTC"))}
        self.run_script("--run", **env)
        self.notified.unlink()
        self.run_script("--run", **env)
        self.assertFalse(self.notified.exists())
        self.run_script("--again")
        self.run_script("--run", **env)
        self.assertTrue(self.notified.exists())

    def test_it_waits_for_the_network_before_calling_it_missing(self) -> None:
        counter = self.root / "count"
        nmcli = script(self.root / "nmcli3", f'n=$(cat "{counter}" 2>/dev/null || echo 0); echo $((n+1)) > "{counter}"\n'
                                             'if [ "$n" -ge 2 ]; then echo connected; else echo connecting; fi')
        self.run_script("--run", WILLE_NMCLI=str(nmcli), WILLE_FIRSTRUN_WAIT="10")
        self.assertFalse(self.notified.exists())
        self.assertIn("nothing left", self.log())

    def test_the_launch_is_wired_after_the_health_check(self) -> None:
        lua = (QS.parents[1] / "config/hypr/hyprland.lua").read_text(encoding="utf-8")
        self.assertLess(lua.index("wille-health.sh"), lua.index("wille-firstrun.sh"))
        self.assertTrue(os.access(QS / "scripts/wille-firstrun.sh", os.X_OK))


if __name__ == "__main__":
    unittest.main()
