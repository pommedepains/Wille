"""Safe mode, the btrfs snapshot before an update, and the login theme command."""
from __future__ import annotations

import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
QS = REPO_ROOT / "config/quickshell"


def script(path: Path, text: str) -> Path:
    path.write_text(text)
    path.chmod(0o755)
    return path


def run(args: list, env: dict, stdin: str | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([str(a) for a in args], env=env, text=True, capture_output=True, timeout=60, input=stdin)


class SafeModeTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.tree = self.root / "qs"
        (self.tree / "scripts").mkdir(parents=True)
        for rel in ("scripts/wille-safe.sh", "wille-log.sh", "restart.sh"):
            shutil.copy(QS / rel, self.tree / rel)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.ran = self.root / "ran"
        self.hypr = self.root / "hypr"
        script(self.bin / "hyprctl", f'#!/bin/sh\necho "$@" >> {self.hypr}\n')
        self.setting = self.root / "setting"
        self.setting.write_text("auto\n")
        script(self.root / "settings.sh", f'#!/bin/sh\n[ "$1" = --get ] && cat {self.setting}\n')
        self.state = self.root / "state"
        self.env = {"PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.root), "XDG_CONFIG_HOME": str(self.root / "c"),
                    "WILLE_STATE_DIR": str(self.state), "WILLE_SETTINGS_SH": str(self.root / "settings.sh"),
                    "WILLE_HYPRCTL": str(self.bin / "hyprctl"), "WILLE_SAFE_NOTIFY_DELAY": "0",
                    "WILLE_LOG_FILE": str(self.root / "log")}

    def start(self) -> subprocess.CompletedProcess:
        shell = script(self.root / "shell.sh", f'#!/bin/sh\necho started >> {self.ran}\n')
        return run([self.tree / "scripts/wille-safe.sh", "--start-shell", shell], self.env)

    def started(self) -> int:
        return len(self.ran.read_text().splitlines()) if self.ran.exists() else 0

    def test_the_first_two_sessions_start_the_shell(self) -> None:
        self.start(); self.start()
        self.assertEqual(self.started(), 2)
        self.assertFalse((self.state / "safe-mode").exists())

    def test_the_third_session_within_fifteen_minutes_leaves_the_shell_out(self) -> None:
        for _ in range(3):
            self.start()
        time.sleep(0.5)
        self.assertEqual(self.started(), 2)
        self.assertTrue((self.state / "safe-mode").exists())
        self.assertIn("SAFE MODE", self.hypr.read_text())
        self.assertIn("SAFE", (self.root / "log").read_text())

    def test_it_stays_on_at_the_next_login_until_it_is_left(self) -> None:
        for _ in range(4):
            self.start()
        self.assertEqual(self.started(), 2)
        status = run([self.tree / "scripts/wille-safe.sh", "--status"], self.env).stdout
        self.assertIn("safe mode: ON", status)
        self.assertIn("3 sessions in 15 minutes", status)

    def test_old_sessions_do_not_count(self) -> None:
        self.state.mkdir(parents=True)
        old = int(time.time()) - 3600
        (self.state / "shell-starts").write_text(f"{old}\n{old + 1}\n{old + 2}\n")
        self.start()
        self.assertEqual(self.started(), 1)
        self.assertFalse((self.state / "safe-mode").exists())

    def test_the_setting_off_disables_it_and_clears_it(self) -> None:
        for _ in range(3):
            self.start()
        self.setting.write_text("off\n")
        self.start()
        self.assertFalse((self.state / "safe-mode").exists())
        self.assertEqual(self.started(), 3)

    def test_the_login_screen_entry_turns_safe_mode_on_and_starts_hyprland_without_the_shell(self) -> None:
        marker = script(self.root / "hyprland.sh", f'#!/bin/sh\necho session >> {self.ran}\n')
        env = dict(self.env, WILLE_SESSION_CMD=str(marker))
        done = run([self.tree / "scripts/wille-safe.sh", "--session"], env)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.ran.read_text().split(), ["session"])
        self.assertTrue((self.state / "safe-mode").exists())
        self.assertIn("chosen at the login screen", (self.state / "safe-mode").read_text())
        # then the session start leaves the shell out, even with the automatic entry turned off
        self.setting.write_text("off\n")
        self.ran.unlink()
        self.start()
        self.assertEqual(self.started(), 0)
        self.assertIn("safe mode: ON", run([self.tree / "scripts/wille-safe.sh", "--status"], self.env).stdout)

    def test_restarting_the_shell_by_hand_leaves_safe_mode(self) -> None:
        for _ in range(3):
            self.start()
        fake_qs = script(self.bin / "qs", f'#!/bin/sh\necho "qs $@" >> {self.root / "qs.log"}\n')
        self.assertTrue(fake_qs.exists())
        shell = self.root / "c/quickshell"
        shell.mkdir(parents=True)
        (shell / "shell.qml").write_text("// shell")
        result = run([self.tree / "restart.sh"], self.env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse((self.state / "safe-mode").exists())
        self.assertIn("--no-duplicate", (self.root / "qs.log").read_text())

    def test_stop_only_stops_the_shell(self) -> None:
        script(self.bin / "qs", f'#!/bin/sh\necho "qs $@" >> {self.root / "qs.log"}\n')
        shell = self.root / "c/quickshell"
        shell.mkdir(parents=True)
        (shell / "shell.qml").write_text("// shell")
        result = run([self.tree / "restart.sh", "--stop"], self.env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("--no-duplicate", (self.root / "qs.log").read_text() if (self.root / "qs.log").exists() else "")

    def test_safe_on_sets_the_flag_and_stops_the_shell(self) -> None:
        stop = script(self.root / "stop.sh", f'#!/bin/sh\necho "$@" > {self.root / "stopped"}\n')
        env = dict(self.env, WILLE_STOP_SH=str(stop))
        result = run([self.tree / "scripts/wille-safe.sh", "--on"], env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((self.state / "safe-mode").exists())
        self.assertEqual((self.root / "stopped").read_text().strip(), "--stop")

    def test_the_session_start_goes_through_safe_mode(self) -> None:
        lua = (REPO_ROOT / "config/hypr/hyprland.lua").read_text()
        start = lua.index('hl.on("hyprland.start"')
        first_exec = lua[start:].split("hl.exec_cmd(", 1)[1].split("hl.exec_cmd(", 1)[0]
        self.assertIn("wille-safe.sh", first_exec)
        self.assertIn("--start-shell", first_exec)
        self.assertIn("--no-duplicate", first_exec)


class WilleSnapshotTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.calls = self.root / "calls"
        script(self.bin / "sudo", f'#!/bin/sh\necho "sudo $@" >> {self.calls}\n[ -n "${{SUDO_FAIL:-}}" ] && exit 1\nexit 0\n')
        for name in ("pacman", "git"):
            script(self.bin / name, f'#!/bin/sh\necho "{name} $@" >> {self.calls}\nexit 0\n')
        script(self.bin / "btrfs", "#!/bin/sh\nexit 0\n")
        script(self.bin / "findmnt", '#!/bin/sh\necho "${FAKE_FS:-btrfs}"\n')
        self.snaps = self.root / "snaps"
        self.snaps.mkdir()
        self.theme_ref = self.root / "ref"
        self.themes = self.root / "themes"
        self.conf = self.root / "conf.d"
        self.env = {"PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.root),
                    "XDG_CONFIG_HOME": str(self.root / "c"), "XDG_STATE_HOME": str(self.root / "s"),
                    "WILLE_LOG_FILE": str(self.root / "log"), "WILLE_HEALTH_GRACE": "0",
                    "WILLE_REPO_URL": "https://example.invalid/Wille.git", "WILLE_CLONE_DIR": str(self.root / "clone"),
                    "WILLE_FINDMNT": str(self.bin / "findmnt"), "WILLE_BTRFS": str(self.bin / "btrfs"),
                    "WILLE_SNAPSHOT_DIR": str(self.snaps), "WILLE_UPDATE_TIMEOUT": "1",
                    "WILLE_SDDM_REF_DIR": str(self.theme_ref), "WILLE_SDDM_THEMES_DIR": str(self.themes),
                    "WILLE_SDDM_CONF_DIR": str(self.conf)}

    def wille(self, *args: str, stdin: str | None = None, **extra: str) -> subprocess.CompletedProcess:
        return run([QS / "wille.sh", *args], dict(self.env, **extra), stdin)

    def log(self) -> list[str]:
        return self.calls.read_text().splitlines() if self.calls.exists() else []

    def test_upgrade_takes_a_snapshot_before_the_update(self) -> None:
        result = self.wille("upgrade", stdin="n\n")
        calls = self.log()
        snap = next(i for i, l in enumerate(calls) if "subvolume snapshot -r /" in l)
        pac = next(i for i, l in enumerate(calls) if l.startswith("sudo pacman -Syu"))
        self.assertLess(snap, pac, result.stdout)
        self.assertIn("pre-upgrade-", calls[snap])

    def test_upgrade_saves_the_settings_first_and_the_setting_turns_that_off(self) -> None:
        result = self.wille("upgrade", stdin="n\n")
        saved = list((self.root / "c/wille/backups").glob("upgrade-*.tar.gz"))
        self.assertEqual(len(saved), 1, result.stdout)
        self.assertIn("Backup of your settings", result.stdout)
        self.assertLess(result.stdout.index("Backup of your settings"), result.stdout.index("System update"))
        conf = self.root / "c/wille"
        (conf / "wille.conf").write_text("upgrade-backup = off\n")
        self.wille("upgrade", stdin="n\n")
        self.assertEqual(len(list((conf / "backups").glob("upgrade-*.tar.gz"))), 1)       # nothing new

    def test_no_snapshot_when_the_system_is_not_btrfs(self) -> None:
        result = self.wille("upgrade", stdin="n\n", FAKE_FS="ext4")
        self.assertFalse([l for l in self.log() if "subvolume" in l])
        self.assertTrue([l for l in self.log() if l.startswith("sudo pacman -Syu")])
        self.assertIn("not on btrfs", result.stdout)

    def test_the_setting_turns_the_snapshot_off(self) -> None:
        conf = self.root / "c/wille"
        conf.mkdir(parents=True)
        (conf / "wille.conf").write_text("upgrade-snapshot = off\n")
        self.wille("upgrade", stdin="n\n")
        self.assertFalse([l for l in self.log() if "subvolume" in l])
        self.assertTrue([l for l in self.log() if l.startswith("sudo pacman -Syu")])

    def test_a_failed_snapshot_asks_before_updating(self) -> None:
        result = self.wille("upgrade", stdin="n\n", SUDO_FAIL="1")
        self.assertEqual(result.returncode, 1)
        self.assertIn("could not be made", result.stderr)
        self.assertIn("Nothing was done.", result.stdout)
        self.assertFalse([l for l in self.log() if l.startswith("sudo pacman")])

    def test_only_the_newest_snapshots_are_kept(self) -> None:
        for day in range(1, 7):
            (self.snaps / f"pre-upgrade-2026120{day}-100000").mkdir()
        (self.snaps / "not-ours").mkdir()
        result = self.wille("snapshot", WILLE_SNAPSHOT_KEEP="5")
        self.assertEqual(result.returncode, 0, result.stderr)
        deletes = [l for l in self.log() if "subvolume delete" in l]
        self.assertEqual(len(deletes), 1)
        self.assertIn("pre-upgrade-20261201-100000", deletes[0])
        self.assertFalse([l for l in deletes if "not-ours" in l])

    def test_snapshots_lists_and_points_to_the_way_back(self) -> None:
        (self.snaps / "manual-20261218-120000").mkdir()
        out = self.wille("snapshots").stdout
        self.assertIn("manual-20261218-120000", out)
        self.assertIn("docs/controls.md", out)

    def test_the_login_theme_is_installed_from_the_kept_copy(self) -> None:
        self.theme_ref.mkdir()
        (self.theme_ref / "Main.qml").write_text("new")
        result = self.wille("sddm")
        self.assertEqual(result.returncode, 0, result.stderr)
        calls = "\n".join(self.log())
        self.assertIn("install -m644", calls)
        self.assertIn("10-wille.conf", calls)

    def test_an_up_to_date_login_theme_is_left_alone(self) -> None:
        self.theme_ref.mkdir()
        (self.theme_ref / "Main.qml").write_text("same")
        (self.themes / "wille").mkdir(parents=True)
        (self.themes / "wille/Main.qml").write_text("same")
        self.conf.mkdir()
        (self.conf / "10-wille.conf").write_text("[Theme]\nCurrent=wille\n")
        result = self.wille("sddm")
        self.assertIn("up to date", result.stdout)
        self.assertEqual(self.log(), [])

    def test_without_a_kept_copy_sddm_explains(self) -> None:
        result = self.wille("sddm")
        self.assertEqual(result.returncode, 1)
        self.assertIn("installer", result.stderr)


if __name__ == "__main__":
    unittest.main()
