"""The login lock must not ask for a password that SDDM has just collected."""
from __future__ import annotations

import os
import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPT = REPO_ROOT / "config/quickshell/lock-on-start.sh"


class LockOnStartTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="wille-lock-on-start-")
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.scripts = self.root / "scripts"
        self.scripts.mkdir()
        shutil.copy(SCRIPT, self.scripts / "lock-on-start.sh")
        self.marker = self.root / "locked"
        self.write(self.scripts / "lock.sh", f'#!/bin/sh\necho locked > "{self.marker}"\n')

    @staticmethod
    def write(path: Path, text: str) -> None:
        path.write_text(text, encoding="utf-8")
        path.chmod(path.stat().st_mode | stat.S_IXUSR)

    def fake_loginctl(self, service: str, *, fail: bool = False) -> None:
        body = "exit 1\n" if fail else f'case "$*" in *"-p Service --value"*) echo "{service}" ;; esac\n'
        self.write(self.bin / "loginctl", "#!/bin/sh\n" + body)

    def run_script(self, **env_extra: str) -> subprocess.CompletedProcess:
        env = {"PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.root), "XDG_SESSION_ID": "3"}
        env.update(env_extra)
        return subprocess.run(["bash", str(self.scripts / "lock-on-start.sh")], env=env,
                              text=True, capture_output=True, check=False)

    def locked(self) -> bool:
        return self.marker.exists()

    def test_password_logins_do_not_lock_a_second_time(self) -> None:
        for service in ("sddm", "login", "greetd", "lightdm", "gdm-password", "gdm-fingerprint"):
            with self.subTest(service=service):
                self.marker.unlink(missing_ok=True)
                self.fake_loginctl(service)
                self.assertEqual(self.run_script().returncode, 0)
                self.assertFalse(self.locked())

    def test_autologin_locks(self) -> None:
        for service in ("sddm-autologin", "gdm-autologin", "lightdm-autologin"):
            with self.subTest(service=service):
                self.marker.unlink(missing_ok=True)
                self.fake_loginctl(service)
                self.assertEqual(self.run_script().returncode, 0)
                self.assertTrue(self.locked())

    def test_unknown_or_unreadable_answers_lock(self) -> None:
        for service in ("something-new", ""):
            with self.subTest(service=service):
                self.marker.unlink(missing_ok=True)
                self.fake_loginctl(service)
                self.run_script()
                self.assertTrue(self.locked())
        self.marker.unlink(missing_ok=True)
        self.fake_loginctl("sddm", fail=True)
        self.run_script()
        self.assertTrue(self.locked())

    def test_missing_session_id_or_loginctl_locks(self) -> None:
        self.fake_loginctl("sddm")
        self.run_script(XDG_SESSION_ID="")
        self.assertTrue(self.locked())
        self.marker.unlink()
        (self.bin / "loginctl").unlink()
        self.run_script()
        self.assertTrue(self.locked())

    def test_explicit_modes_win_over_detection(self) -> None:
        self.fake_loginctl("sddm")
        self.run_script(WILLE_LOCK_ON_START="always")
        self.assertTrue(self.locked())
        self.marker.unlink()
        self.fake_loginctl("sddm-autologin")
        self.run_script(WILLE_LOCK_ON_START="never")
        self.assertFalse(self.locked())

    def test_hyprland_starts_the_decision_script_not_the_lock_directly(self) -> None:
        lua = (REPO_ROOT / "config/hypr/hyprland.lua").read_text(encoding="utf-8")
        start = lua[lua.index('hl.on("hyprland.start"'):lua.index("-- Launcher and Quickshell panels.")]
        self.assertIn('quickshell_script("lock-on-start.sh")', start)
        self.assertNotIn('quickshell_script("lock.sh")', start)
        self.assertTrue(os.access(SCRIPT, os.X_OK))


class SddmThemeFilesTests(unittest.TestCase):
    THEME = REPO_ROOT / "config/sddm/wille"

    def test_theme_ships_every_file_the_installer_copies(self) -> None:
        for name in ("Main.qml", "Dtg.js", "theme.conf", "metadata.desktop"):
            self.assertTrue((self.THEME / name).is_file(), name)

    def test_date_time_group_helper_matches_the_lock_screen_copy(self) -> None:
        lock_copy = REPO_ROOT / "config/quickshell/widgets/lockscreen/Dtg.js"
        self.assertEqual(
            (self.THEME / "Dtg.js").read_text(encoding="utf-8"),
            lock_copy.read_text(encoding="utf-8"),
            "Dtg.js differs between the lock screen and the SDDM theme; copy one over the other",
        )

    def test_metadata_declares_a_qt6_theme_with_the_right_entry_point(self) -> None:
        meta = (self.THEME / "metadata.desktop").read_text(encoding="utf-8")
        for line in ("MainScript=Main.qml", "ConfigFile=theme.conf", "QtVersion=6", "Theme-Id=wille"):
            self.assertIn(line, meta)

    def test_theme_has_no_blur_shadow_or_japanese_text(self) -> None:
        text = (self.THEME / "Main.qml").read_text(encoding="utf-8")
        for word in ("blur", "shadow", "Blur", "Shadow", "MultiEffect"):
            self.assertNotIn(word, text)
        self.assertFalse(any("\u3040" <= c <= "\u9fff" for c in text))


if __name__ == "__main__":
    unittest.main()
