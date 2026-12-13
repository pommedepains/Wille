"""Degraded mode: a failed graphics feature is remembered, expires, and never breaks the picker."""
from __future__ import annotations

import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
DAY = 24 * 3600


class DegradeTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="wille-degrade-")
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.scripts = self.root / "config/quickshell"
        self.scripts.mkdir(parents=True)
        for name in ("wille-degrade.sh", "wille-log.sh", "wallpaper.sh"):
            shutil.copy(REPO_ROOT / "config/quickshell" / name, self.scripts / name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.now = 1_790_000_000

    def run_script(self, *args: str, now: int | None = None, script: str = "wille-degrade.sh", **env_extra: str):
        env = {"PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.root),
               "XDG_CONFIG_HOME": str(self.root / "config"), "XDG_STATE_HOME": str(self.root / "state"),
               "WILLE_DEGRADE_NOW": str(now or self.now)}
        env.update(env_extra)
        return subprocess.run(["bash", str(self.scripts / script), *args], env=env,
                              text=True, capture_output=True, check=False)

    def test_nothing_is_degraded_at_first(self) -> None:
        self.assertEqual(self.run_script("--active", "shaders").returncode, 1)
        self.assertEqual(self.run_script("--list").stdout, "")

    def test_a_failure_is_remembered_and_logged(self) -> None:
        self.assertEqual(self.run_script("--set", "shaders", "link failed: bad varying").returncode, 0)
        self.assertEqual(self.run_script("--active", "shaders").returncode, 0)
        self.assertEqual(self.run_script("--list").stdout.split(), ["shaders"])
        log = (self.root / "state/wille/logbook.log").read_text(encoding="utf-8")
        self.assertIn("DEGRADE", log)
        self.assertIn("link failed", log)

    def test_the_same_failure_twice_is_one_entry(self) -> None:
        self.run_script("--set", "shaders", "a")
        self.run_script("--set", "shaders", "b")
        self.assertEqual(self.run_script("--list").stdout.split(), ["shaders"])

    def test_entries_expire_after_two_weeks(self) -> None:
        self.run_script("--set", "shaders", "x")
        self.assertEqual(self.run_script("--active", "shaders", now=self.now + 13 * DAY).returncode, 0)
        self.assertEqual(self.run_script("--active", "shaders", now=self.now + 15 * DAY).returncode, 1)

    def test_clear_forgets_one_or_all(self) -> None:
        self.run_script("--set", "shaders", "x")
        self.run_script("--set", "other", "y")
        self.run_script("--clear", "shaders")
        self.assertEqual(self.run_script("--list").stdout.split(), ["other"])
        self.run_script("--clear")
        self.assertEqual(self.run_script("--list").stdout, "")

    def test_names_and_reasons_are_checked(self) -> None:
        self.assertEqual(self.run_script("--set", "Bad Name").returncode, 2)
        self.assertEqual(self.run_script("--set", "../x").returncode, 2)
        self.run_script("--set", "shaders", "line one\nline two" + "x" * 400)
        entry = (self.root / "state/wille/degraded").read_text(encoding="utf-8")
        self.assertEqual(len(entry.splitlines()), 1)
        self.assertLessEqual(len(entry), 200)

    def test_the_picker_starts_on_the_static_artwork_after_a_failure(self) -> None:
        qs = self.bin / "qs"
        out = self.root / "qs.env"
        qs.write_text(f'#!/bin/sh\necho "FORCE=${{WILLE_FORCE_CPU:-}}" > "{out}"\n', encoding="utf-8")
        qs.chmod(qs.stat().st_mode | stat.S_IXUSR)
        (self.bin / "pgrep").write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        (self.bin / "pgrep").chmod(0o755)
        self.run_script(script="wallpaper.sh")
        self.assertEqual(out.read_text(encoding="utf-8").strip(), "FORCE=")
        self.run_script("--set", "shaders", "x")
        self.run_script(script="wallpaper.sh")
        self.assertEqual(out.read_text(encoding="utf-8").strip(), "FORCE=1")

    def test_the_picker_reports_failures_and_honours_the_flag(self) -> None:
        text = (REPO_ROOT / "config/quickshell/widgets/WallpaperPicker.qml").read_text(encoding="utf-8")
        self.assertIn('Quickshell.env("WILLE_FORCE_CPU") === "1"', text)
        self.assertIn('"--set", "shaders"', text)
        self.assertIn("GraphicsInfo.api !== GraphicsInfo.Software && !shaderFailed", text)


if __name__ == "__main__":
    unittest.main()
