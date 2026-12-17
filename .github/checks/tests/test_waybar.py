"""Waybar starts with a log, is brought back after a reload that kills it, and the report shows both."""
from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
QS = REPO_ROOT / "config/quickshell"
SCRIPT = QS / "scripts/wille-waybar.sh"


class WaybarScriptTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        self.state = self.root / "state"
        self.fake = self.root / "fake-waybar"
        self.fake.write_text("#!/bin/sh\necho \"started $MALLOC_ARENA_MAX\"\necho oops >&2\n")
        self.fake.chmod(0o755)
        self.env = {
            "PATH": "/usr/bin:/bin", "HOME": str(self.root), "WILLE_STATE_DIR": str(self.state),
            "XDG_STATE_HOME": str(self.root / "xdg"), "WILLE_WAYBAR": str(self.fake),
            "WILLE_LOG_FILE": str(self.root / "logbook.log"),
        }

    def run_script(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(["bash", str(SCRIPT), *args], env=self.env, text=True,
                              capture_output=True, timeout=30)

    def test_start_keeps_the_messages(self) -> None:
        self.assertEqual(self.run_script("--start").returncode, 0)
        log = (self.state / "waybar.log").read_text()
        self.assertIn("started 2", log)
        self.assertIn("oops", log)

    def test_the_run_before_is_kept_for_a_crash_to_be_read(self) -> None:
        self.state.mkdir(parents=True)
        (self.state / "waybar.log").write_text("the crash\n")
        self.run_script("--start")
        self.assertEqual((self.state / "waybar.log.1").read_text(), "the crash\n")
        self.assertNotIn("the crash", (self.state / "waybar.log").read_text())

    def test_waybar_starts_even_when_no_log_can_be_written(self) -> None:
        blocker = self.root / "blocker"
        blocker.write_text("a file, not a directory")
        self.env["WILLE_STATE_DIR"] = str(blocker / "state")
        result = self.run_script("--start")
        self.assertIn("started 2", result.stdout)

    def fake_bin(self, pkill_status: int) -> None:
        bindir = self.root / "bin"
        bindir.mkdir(exist_ok=True)
        (bindir / "pkill").write_text(f"#!/bin/sh\necho \"pkill $@\" >> {self.root / 'signals'}\nexit {pkill_status}\n")
        (bindir / "pgrep").write_text("#!/bin/sh\nexit 1\n")
        for name in ("pkill", "pgrep"):
            (bindir / name).chmod(0o755)
        self.env["PATH"] = f"{bindir}:/usr/bin:/bin"

    def test_restart_stops_waybar_with_a_plain_kill_and_starts_it_again(self) -> None:
        self.fake_bin(0)
        self.assertEqual(self.run_script("--restart").returncode, 0)
        self.assertEqual((self.root / "signals").read_text().strip(), "pkill -x waybar")
        for _ in range(50):
            if (self.state / "waybar.log").exists() and (self.state / "waybar.log").read_text():
                break
            subprocess.run(["sleep", "0.1"])
        self.assertIn("started 2", (self.state / "waybar.log").read_text())
        self.assertIn("restarted", (self.root / "logbook.log").read_text())

    def test_restart_does_nothing_when_waybar_is_not_running(self) -> None:
        self.fake_bin(1)
        self.run_script("--restart")
        self.assertFalse((self.state / "waybar.log").exists())

    def test_hyprland_starts_waybar_through_the_script(self) -> None:
        lua = (REPO_ROOT / "config/hypr/hyprland.lua").read_text()
        self.assertIn('once("waybar", quickshell_script("scripts/wille-waybar.sh") .. " --start")', lua)
        self.assertNotIn("/usr/bin/waybar", lua)

    def test_the_appearance_swap_watches_waybar_after_the_signal(self) -> None:
        text = (QS / "scripts/wille-appearance.sh").read_text()
        self.assertNotIn("SIGUSR2", text)   # a reload signal kills Waybar 0.16
        self.assertIn("wille-waybar.sh", text)
        self.assertIn("--restart", text)

    def test_the_report_shows_the_waybar_log_and_its_version_line(self) -> None:
        text = (QS / "wille-report.sh").read_text()
        self.assertIn("WAYBAR LOG", text)
        self.assertIn("grep -m1 -i 'waybar'", text)


class InstalledCommitFromAnArchiveTests(unittest.TestCase):
    def test_the_archive_carries_its_commit(self) -> None:
        attrs = (REPO_ROOT / ".gitattributes").read_text()
        self.assertIn("COMMIT export-subst", attrs)
        self.assertEqual((REPO_ROOT / "COMMIT").read_text().strip(), "$Format:%H$")
        self.assertIn('"$src/COMMIT"', (REPO_ROOT / "install.sh").read_text())


if __name__ == "__main__":
    unittest.main()


class ActiveWorkspaceCornersTests(unittest.TestCase):
    def test_the_marker_keeps_its_left_corners_square(self) -> None:
        css = (REPO_ROOT / "config/waybar/style.css").read_text()
        start = css.index("#workspaces button.active,")
        block = css[start:css.index("}", start)]
        self.assertNotIn("135deg", block)   # top left
        self.assertNotIn("45deg", block.replace("225deg", "").replace("315deg", ""))   # bottom left
        self.assertIn("225deg", block)
        self.assertIn("315deg", block)
