"""wille-settings.sh --backup, --backups, --restore: keeping and returning settings."""
from __future__ import annotations

import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
SETTINGS = REPO_ROOT / "config/quickshell/wille-settings.sh"


class BackupTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="wille-backup-")
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.conf = self.root / "config/wille/wille.conf"
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.calls = self.root / "calls"
        for name in ("hyprctl", "qs"):
            fake = self.bin / name
            fake.write_text(f'#!/bin/sh\necho "{name} $@" >> {self.calls}\n')
            fake.chmod(0o755)
        self.env = {"PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.root),
                    "XDG_CONFIG_HOME": str(self.root / "config"),
                    "XDG_STATE_HOME": str(self.root / "state")}

    def run_settings(self, *args: str, stdin: str | None = None) -> subprocess.CompletedProcess[str]:
        return subprocess.run([str(SETTINGS), *args], env=self.env, capture_output=True, text=True,
                              input=stdin, timeout=30)

    def test_a_backup_is_a_private_copy_in_backups(self) -> None:
        self.run_settings("--set", "sounds", "off")
        done = self.run_settings("--backup")
        self.assertEqual(done.returncode, 0, done.stderr)
        path = Path(done.stdout.strip())
        self.assertEqual(path.parent, self.conf.parent / "backups")
        self.assertEqual(path.read_text(), self.conf.read_text())
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_backup_to_a_chosen_file(self) -> None:
        self.run_settings("--set", "motion", "reduced")
        target = self.root / "copy.conf"
        self.assertEqual(self.run_settings("--backup", str(target)).returncode, 0)
        self.assertIn("motion = reduced", target.read_text())

    def test_restore_brings_the_values_back_applies_them_and_keeps_the_old_file(self) -> None:
        self.run_settings("--set", "cursor-size", "32")
        self.run_settings("--backup")
        self.run_settings("--set", "cursor-size", "48")
        self.run_settings("--set", "bind-lock", "SUPER + SHIFT + L")
        done = self.run_settings("--restore")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.run_settings("--get", "cursor-size").stdout.strip(), "32")
        self.assertEqual(self.run_settings("--get", "bind-lock").stdout.strip(), "SUPER + L")
        self.assertIn("hyprctl reload", self.calls.read_text())      # shortcuts applied again
        kept = list((self.conf.parent / "backups").glob("pre-restore-*.conf"))
        self.assertEqual(len(kept), 1)
        self.assertIn("cursor-size = 48", kept[0].read_text())
        # ... so the restore itself can be undone.
        self.run_settings("--restore", kept[0].name)
        self.assertEqual(self.run_settings("--get", "cursor-size").stdout.strip(), "48")

    def test_restore_from_any_file_and_comments_survive(self) -> None:
        source = self.root / "elsewhere.conf"
        source.write_text("# mine\nsounds = off\nsome-future-key = x\n")
        self.assertEqual(self.run_settings("--restore", str(source)).returncode, 0)
        self.assertEqual(self.run_settings("--get", "sounds").stdout.strip(), "off")
        self.assertEqual(self.conf.read_text(), source.read_text())

    def test_it_refuses_what_is_not_a_settings_file(self) -> None:
        self.run_settings("--init")
        before = self.conf.read_text()
        binary = self.root / "binary.conf"
        binary.write_bytes(b"sounds = off\n\x00\x01")
        huge = self.root / "huge.conf"
        huge.write_text("# x\n" * 40000)
        for bad in (binary, huge, self.root / "missing.conf"):
            self.assertEqual(self.run_settings("--restore", str(bad)).returncode, 1, bad.name)
        self.assertEqual(self.run_settings("--restore").returncode, 1)     # no backup yet
        self.assertEqual(self.conf.read_text(), before)

    def test_only_the_ten_newest_backups_are_kept(self) -> None:
        self.run_settings("--init")
        for i in range(12):
            done = self.run_settings("--backup")
            self.assertEqual(done.returncode, 0)
            when = time.time() - (12 - i) * 60
            os.utime(done.stdout.strip(), (when, when))
        listed = self.run_settings("--backups").stdout.splitlines()
        self.assertEqual(len(listed), 10)
        name, date, size = listed[0].split("\t")
        self.assertTrue(name.startswith("wille-") and size.isdigit() and len(date) == 16)

    def test_the_terminal_menu_restores_the_chosen_backup(self) -> None:
        self.run_settings("--set", "sounds", "off")
        first = Path(self.run_settings("--backup").stdout.strip()).name
        self.run_settings("--set", "sounds", "on")
        done = self.run_settings("--restore-ui", stdin="1\n")
        self.assertIn(first, done.stdout)
        self.assertEqual(self.run_settings("--get", "sounds").stdout.strip(), "off")
        cancelled = self.run_settings("--restore-ui", stdin="\n")
        self.assertIn("Nothing changed", cancelled.stdout)

    def test_the_menu_offers_both_tools(self) -> None:
        menu = (REPO_ROOT / "config/quickshell/widgets/SettingsMenu.qml").read_text()
        self.assertIn('key: "backup"', menu)
        self.assertIn('key: "restore"', menu)
        self.assertIn("--restore-ui", menu)


if __name__ == "__main__":
    unittest.main()
