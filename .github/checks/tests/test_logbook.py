"""The logbook: one DTG-stamped line per event, never a failure for the caller."""
from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPT = REPO_ROOT / "config/quickshell/wille-log.sh"
# 2026-10-01 17:35:00 UTC
NOW = "1790876100"


class LogbookTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="wille-log-")
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.file = self.root / "state/wille/logbook.log"

    def run_script(self, *args: str, **env_extra: str) -> subprocess.CompletedProcess:
        env = {"PATH": "/usr/bin:/bin", "HOME": str(self.root), "XDG_STATE_HOME": str(self.root / "state"),
               "WILLE_LOG_NOW": NOW, "TZ": "UTC"}
        env.update(env_extra)
        return subprocess.run(["bash", str(SCRIPT), *args], env=env, text=True, capture_output=True, check=False)

    def lines(self) -> list[str]:
        return self.file.read_text(encoding="utf-8").splitlines() if self.file.exists() else []

    def test_an_event_is_one_dtg_stamped_line(self) -> None:
        self.assertEqual(self.run_script("LOCK", "session", "locked", TZ="Etc/GMT-2").returncode, 0)
        self.assertEqual(self.lines(), ["011935BOCT26 ROUTINE  LOCK      session locked"])

    def test_the_level_is_optional_and_checked(self) -> None:
        self.run_script("FLASH", "lock", "five failed attempts")
        self.run_script("PRIORITY", "health", "waybar x0")
        self.run_script("loud", "x", "y")  # not a level: it is the source
        levels = [line.split()[1] for line in self.lines()]
        self.assertEqual(levels, ["FLASH", "PRIORITY", "ROUTINE"])

    def test_zone_letters_follow_the_lock_screen_rules(self) -> None:
        cases = {"UTC": "Z", "Etc/GMT-2": "B", "Etc/GMT-9": "I", "Etc/GMT-10": "K", "Etc/GMT-12": "M",
                 "Etc/GMT+1": "N", "Etc/GMT+5": "R", "Etc/GMT+12": "Y",
                 "Asia/Kolkata": "F", "America/St_Johns": "O"}
        for zone, letter in cases.items():
            with self.subTest(zone=zone):
                if not Path("/usr/share/zoneinfo", zone).exists():
                    self.skipTest("no tzdata")
                self.file.unlink(missing_ok=True)
                self.run_script("T", "x", TZ=zone)
                self.assertRegex(self.lines()[0], rf"^\d{{4}}\d{{2}}{letter}OCT26 ")

    def test_messages_cannot_forge_lines_or_escape_codes(self) -> None:
        self.run_script("LOCK", "a\nFAKE 000000ZJAN00 FLASH x y\x1b[31m red")
        self.assertEqual(len(self.lines()), 1)
        self.assertNotIn("\x1b", self.lines()[0])

    def test_the_source_is_cleaned_and_upper_cased(self) -> None:
        self.run_script("lo ck;rm", "x")
        self.assertRegex(self.lines()[0], r"^\S+ ROUTINE  LOCKRM    x$")

    def test_a_large_file_is_rotated(self) -> None:
        self.file.parent.mkdir(parents=True)
        self.file.write_text("x" * 600_000, encoding="utf-8")
        self.run_script("LOCK", "after")
        self.assertEqual(len(self.lines()), 1)
        self.assertTrue(self.file.with_name("logbook.log.1").exists())

    def test_show_prints_the_last_events(self) -> None:
        for i in range(5):
            self.run_script("LOCK", f"event {i}")
        out = self.run_script("--show", "2").stdout.splitlines()
        self.assertEqual([line.rsplit(" ", 2)[-2:] for line in out], [["event", "3"], ["event", "4"]])

    def test_an_unwritable_place_never_fails_the_caller(self) -> None:
        blocker = self.root / "blocked"
        blocker.write_text("file, not a folder", encoding="utf-8")
        result = self.run_script("LOCK", "x", WILLE_LOG_FILE=str(blocker / "a/b.log"))
        self.assertEqual(result.returncode, 0)

    def test_path_names_the_file(self) -> None:
        self.assertEqual(self.run_script("--path").stdout.strip(), str(self.file))


class LockWiringTests(unittest.TestCase):
    """The lock screen needs Wayland to run, so its lockout and logging wiring is checked in the source."""

    def setUp(self) -> None:
        self.text = (REPO_ROOT / "config/quickshell/widgets/lockscreen.qml").read_text(encoding="utf-8")

    def test_wrong_passwords_are_counted_and_logged(self) -> None:
        self.assertIn("root.registerFailure()", self.text)
        self.assertIn('root.logEvent("PRIORITY", "wrong password, attempt "', self.text)

    def test_lockout_defaults_and_overrides(self) -> None:
        self.assertIn('WILLE_LOCKOUT_ATTEMPTS', self.text)
        self.assertIn('WILLE_LOCKOUT_SECONDS', self.text)
        self.assertIn("isNaN(v) ? 5 :", self.text)
        self.assertIn("Math.min(300, root.lockoutBase * Math.pow(2, root.lockoutRound))", self.text)

    def test_authentication_is_refused_during_a_lockout(self) -> None:
        guard = self.text[self.text.index("function doAuth()"):self.text.index("function doHide()")]
        self.assertIn("root.lockedOut", guard)

    def test_a_correct_password_resets_the_count_and_is_logged(self) -> None:
        self.assertIn("root.failedAttempts = 0\n                root.lockoutRound = 0", self.text)
        self.assertIn("password accepted, session unlocked", self.text)

    def test_the_prompt_receives_the_countdown(self) -> None:
        self.assertIn("lockoutSeconds: root.lockoutRemaining", self.text)

    def test_the_lock_is_logged(self) -> None:
        self.assertIn('root.logEvent("ROUTINE", "session locked")', self.text)


class BluetoothWiringTests(unittest.TestCase):
    """A headset must not be linked while a scan runs, and a second click must not undo the link."""

    def setUp(self) -> None:
        self.text = (REPO_ROOT / "config/quickshell/widgets/ControlCenter.qml").read_text(encoding="utf-8")

    def test_connect_and_pair_end_the_scan_first(self) -> None:
        for marker in ('var mac = actionKey.substring(8)', 'var mac3 = actionKey.substring(5)'):
            block = self.text[self.text.index(marker):][:400]
            self.assertIn("stopBtScan()", block, marker)
            self.assertIn("sleep 1;", block, marker)

    def test_stopping_the_scan_ends_its_process(self) -> None:
        body = self.text[self.text.index("function stopBtScan()"):][:200]
        self.assertIn("btScanProc.running = false", body)
        self.assertNotIn("bluetoothctl --timeout 1 scan off", self.text)

    def test_closing_the_panel_stops_the_scan(self) -> None:
        body = self.text[self.text.index("    function close() {"):][:200]
        self.assertIn("stopBtScan()", body)

    def test_a_disconnect_right_after_a_connect_is_ignored(self) -> None:
        self.assertIn("mac2 === btConnectingMac && Date.now() < btConnectingUntil", self.text)

    def test_every_bluetooth_action_and_a_lost_pairing_reach_the_logbook(self) -> None:
        for marker in ('"control center: power "', '"control center: scan"', '"control center: connect "',
                       '"control center: disconnect "', '"control center: pair "', '"control center: remove "'):
            self.assertIn(marker, self.text, marker)
        self.assertIn('"pairing lost: "', self.text)
        self.assertIn('"BLUETOOTH"', self.text)


if __name__ == "__main__":
    unittest.main()
