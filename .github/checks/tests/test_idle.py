"""The idle lock: wille-idle.sh turns the "Lock after idle" setting into hypridle's
timeouts, and restarts hypridle when the choice changes."""
from __future__ import annotations

import os
import stat
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
SHELL = REPO_ROOT / "config/quickshell"
IDLE = SHELL / "wille-idle.sh"
SETTINGS = SHELL / "wille-settings.sh"
BASE = REPO_ROOT / "config/hypr/hypridle.conf"


class IdleTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="wille-idle-")
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.out = self.root / "run/hypridle.conf"
        self.calls = self.root / "hypridle.calls"
        self.running = self.root / "running"
        self.killed = self.root / "killed"
        self.stub("hypridle", f'echo "$@" >> {self.calls}\ntouch {self.running}')
        self.stub("pgrep", f'[ -e {self.running} ]')
        self.stub("pkill", f'rm -f {self.running}\ntouch {self.killed}')

    def stub(self, name: str, body: str) -> None:
        path = self.bin / name
        path.write_text(f"#!/bin/sh\n{body}\n")
        path.chmod(path.stat().st_mode | stat.S_IXUSR)

    def env(self, **extra: str) -> dict[str, str]:
        env = {
            "PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.root),
            "XDG_CONFIG_HOME": str(self.root / "config"), "XDG_STATE_HOME": str(self.root / "state"),
            "WILLE_IDLE_BASE": str(BASE), "WILLE_IDLE_OUT": str(self.out),
            "WILLE_IDLE_HYPRIDLE": str(self.bin / "hypridle"),
            "WILLE_LOG_FILE": str(self.root / "log"),
        }
        env.update(extra)
        return env

    def run_idle(self, *args: str, **extra: str) -> subprocess.CompletedProcess:
        return subprocess.run([str(IDLE), *args], env=self.env(**extra), text=True, capture_output=True, check=False)

    def choose(self, value: str) -> None:
        done = subprocess.run([str(SETTINGS), "--set", "idle-lock", value], env=self.env(), text=True,
                              capture_output=True, check=False)
        self.assertEqual(done.returncode, 0, done.stderr)

    def timeouts(self, text: str) -> list[int]:
        return [int(l.split("=")[1]) for l in text.splitlines() if l.strip().startswith("timeout")]

    # ── the configuration ──
    def test_the_default_is_five_minutes_and_thirty_seconds_more_for_the_screen(self) -> None:
        self.assertEqual(self.timeouts(self.run_idle("--print").stdout), [300, 330])

    def test_the_chosen_delay_replaces_both_timeouts(self) -> None:
        for value, lock in (("1", 60), ("10", 600), ("60", 3600)):
            with self.subTest(value=value):
                self.choose(value)
                self.assertEqual(self.timeouts(self.run_idle("--print").stdout), [lock, lock + 30])

    def test_everything_else_in_the_file_is_kept(self) -> None:
        self.choose("15")
        printed = self.run_idle("--print").stdout
        for line in ("lock_cmd = ${XDG_CONFIG_HOME:-$HOME/.config}/quickshell/lock.sh",
                     "before_sleep_cmd = loginctl lock-session", "on-timeout = loginctl lock-session",
                     "on-timeout = hyprctl dispatch dpms off", "on-resume = hyprctl dispatch dpms on"):
            self.assertIn(line, printed)
        self.assertEqual(printed.count("listener {"), 2)

    def test_never_leaves_out_both_listeners_but_keeps_the_lock_on_suspend(self) -> None:
        self.choose("0")
        printed = self.run_idle("--print").stdout
        self.assertNotIn("listener", printed)
        self.assertEqual(self.timeouts(printed), [])
        self.assertIn("before_sleep_cmd = loginctl lock-session", printed)

    def test_a_value_that_is_not_allowed_in_the_settings_file_means_five_minutes(self) -> None:
        conf = self.root / "config/wille/wille.conf"
        conf.parent.mkdir(parents=True)
        conf.write_text("idle-lock = 7\n")
        self.assertEqual(self.timeouts(self.run_idle("--print").stdout), [300, 330])

    # ── starting and restarting ──
    def test_start_runs_hypridle_with_the_written_file(self) -> None:
        self.choose("2")
        done = self.run_idle("--start")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.calls.read_text().strip(), f"-c {self.out}")
        self.assertEqual(self.timeouts(self.out.read_text()), [120, 150])

    def test_without_the_base_file_hypridle_starts_on_its_own_defaults(self) -> None:
        done = self.run_idle("--start", WILLE_IDLE_BASE=str(self.root / "missing.conf"))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.calls.read_text().strip(), "")
        self.assertFalse(self.out.exists())

    def test_apply_restarts_a_running_hypridle_with_the_new_delay(self) -> None:
        self.running.touch()
        self.choose("30")
        # The new hypridle starts detached: wait until the stand-in has finished writing.
        for _ in range(50):
            if self.calls.exists() and self.running.exists():
                break
            time.sleep(0.1)
        self.assertTrue(self.killed.exists())
        self.assertEqual(self.calls.read_text().strip(), f"-c {self.out}")
        self.assertEqual(self.timeouts(self.out.read_text()), [1800, 1830])

    def test_apply_with_hypridle_not_running_only_writes_the_file(self) -> None:
        self.choose("10")
        self.assertFalse(self.killed.exists())
        self.assertFalse(self.calls.exists())
        self.assertEqual(self.timeouts(self.out.read_text()), [600, 630])

    def test_bad_usage_exits_with_two(self) -> None:
        self.assertEqual(self.run_idle("--frobnicate").returncode, 2)
        self.assertEqual(self.run_idle().returncode, 2)

    # ── wiring ──
    def test_the_base_file_keeps_the_two_lines_the_script_replaces(self) -> None:
        text = BASE.read_text(encoding="utf-8")
        self.assertEqual(self.timeouts(text), [300, 330])
        self.assertLess(text.index("timeout = 300"), text.index("timeout = 330"))
        self.assertLess(text.index("loginctl lock-session\n}"), text.index("dpms off"))

    def test_hyprland_and_the_installer_use_the_script(self) -> None:
        lua = (REPO_ROOT / "config/hypr/hyprland.lua").read_text(encoding="utf-8")
        self.assertIn('once("hypridle", quickshell_script("wille-idle.sh") .. " --start")', lua)
        self.assertNotIn('once("hypridle", "hypridle")', lua)
        install = (REPO_ROOT / "install.sh").read_text(encoding="utf-8")
        self.assertIn("wille-idle.sh", install)
        self.assertTrue(os.access(IDLE, os.X_OK))

    def test_the_menu_row_exists_with_a_never_choice(self) -> None:
        listed = subprocess.run([str(SETTINGS), "--list"], env=self.env(), text=True, capture_output=True,
                                check=False).stdout
        row = next(r.split("\t") for r in listed.splitlines() if r.startswith("idle-lock\t"))
        self.assertEqual(row[1], "LOCK")
        self.assertEqual(row[4], "5")
        self.assertIn("0:NEVER", row[5])
        self.assertEqual(row[6], "now")


if __name__ == "__main__":
    unittest.main()
