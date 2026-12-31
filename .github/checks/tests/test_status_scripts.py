"""Tests for the status-bar alert script, the interface tones and their generator."""
from __future__ import annotations

import json
import os
import stat
import subprocess
import tempfile
import time
import unittest
import wave
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
ALERT = REPO_ROOT / "config/quickshell/scripts/wille-alert.sh"
SOUND = REPO_ROOT / "config/quickshell/scripts/wille-sound.sh"
SOUNDS = REPO_ROOT / "config/quickshell/sounds"


class AlertScriptTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="wille-alert-test-")
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.power = self.root / "power"
        self.power.mkdir()
        self.set_failed([])
        self.set_disk(40)

    def fake(self, name: str, body: str) -> Path:
        path = self.root / name
        path.write_text("#!/bin/sh\n" + body, encoding="utf-8")
        path.chmod(path.stat().st_mode | stat.S_IXUSR)
        return path

    def set_failed(self, units: list[str], user_units: list[str] | None = None) -> None:
        system = "".join(f"{u} loaded failed failed Test\\n" for u in units)
        user = "".join(f"{u} loaded failed failed Test\\n" for u in (user_units or []))
        self.systemctl = self.fake(
            "systemctl",
            f'case "$*" in *--user*) printf "{user}" ;; *) printf "{system}" ;; esac\n',
        )

    def set_disk(self, percent: int) -> None:
        self.df = self.fake(
            "df",
            "printf 'Filesystem 1024-blocks Used Available Capacity Mounted on\\n"
            f"/dev/x 100 50 50 {percent}%% /\\n'\n",
        )

    def set_battery(self, capacity: int, status: str) -> None:
        bat = self.power / "BAT0"
        bat.mkdir(exist_ok=True)
        (bat / "capacity").write_text(f"{capacity}\n", encoding="utf-8")
        (bat / "status").write_text(f"{status}\n", encoding="utf-8")

    def run_alert(self, updates_cmd: str = "", **extra: str) -> dict:
        env = os.environ.copy()
        env.update(
            WILLE_ALERT_UPDATES_FILE=str(self.root / "updates"),
            WILLE_ALERT_UPDATES_CMD=updates_cmd,
            WILLE_ALERT_POWER_DIR=str(self.power),
            WILLE_ALERT_SYSTEMCTL=str(self.systemctl),
            WILLE_ALERT_DF=str(self.df),
            WILLE_ALERT_IGNORE_FILE=str(self.root / "ignored-units"),
            WILLE_ALERT_TPM_DEVICE=str(self.root / "tpmrm0"),
            WILLE_HEALTH_FILE=str(self.root / "health"),
            WILLE_BOOT_ID_FILE=str(self.root / "boot_id"),
            WILLE_LOG_FILE=str(self.root / "state/logbook.log"),
            **extra,
        )
        result = subprocess.run(["bash", str(ALERT)], env=env, text=True, capture_output=True, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def log(self, *words: str, at: int) -> None:
        env = dict(os.environ, WILLE_LOG_FILE=str(self.root / "state/logbook.log"), WILLE_LOG_NOW=str(at))
        subprocess.run(["bash", str(REPO_ROOT / "config/quickshell/wille-log.sh"), *words], env=env, check=True)

    def test_a_recent_flash_in_the_logbook_shows_until_it_is_read(self) -> None:
        now = 1_800_000_000
        self.log("FLASH", "LOCK", "3 wrong passwords in a row, locked out for 30 s", at=now - 600)
        out = self.run_alert(WILLE_ALERT_NOW=str(now))
        self.assertEqual(out["class"], "alert")
        self.assertEqual(out["text"], "FLASH // 1")
        self.assertIn("FLASH: LOGBOOK LOCK 3 wrong passwords in a row", out["tooltip"])
        self.log("--seen", at=now - 60)                                        # read in the logbook
        self.assertEqual(self.run_alert(WILLE_ALERT_NOW=str(now))["class"], "nominal")
        self.log("FLASH", "LOCK", "again", at=now - 30)                        # a newer one shows again
        self.assertEqual(self.run_alert(WILLE_ALERT_NOW=str(now))["class"], "alert")

    def test_an_old_flash_and_the_health_checks_own_flash_do_not_show(self) -> None:
        now = 1_800_000_000
        self.log("FLASH", "LOCK", "old", at=now - 13 * 3600)
        self.assertEqual(self.run_alert(WILLE_ALERT_NOW=str(now))["class"], "nominal")
        self.log("FLASH", "HEALTH", "ALERT WAYBAR NOT RUNNING", at=now - 60)   # shown from the health record instead
        self.assertEqual(self.run_alert(WILLE_ALERT_NOW=str(now))["class"], "nominal")
        self.log("PRIORITY", "LOCK", "only a priority", at=now - 60)
        self.assertEqual(self.run_alert(WILLE_ALERT_NOW=str(now))["class"], "nominal")

    def run_click(self, now: int) -> str:
        calls = self.root / "clicks"
        calls.unlink(missing_ok=True)
        env = dict(os.environ, WILLE_LOG_FILE=str(self.root / "state/logbook.log"), WILLE_ALERT_NOW=str(now),
                   WILLE_ALERT_LOG=str(self.fake("fake-log", f'echo "log $*" >> "{calls}"\n')),
                   WILLE_ALERT_CTRL=str(self.fake("fake-ctrl", f'echo "ctrl" >> "{calls}"\n')))
        subprocess.run(["bash", str(ALERT), "--click"], env=env, check=True)
        return calls.read_text(encoding="utf-8").strip()

    def test_a_click_opens_the_logbook_for_an_unread_flash_and_the_control_center_otherwise(self) -> None:
        now = 1_800_000_000
        self.assertEqual(self.run_click(now), "ctrl")
        self.log("FLASH", "SAFE", "the desktop shell was not started", at=now - 5)
        self.assertEqual(self.run_click(now), "log --view")
        self.log("--seen", at=now - 1)
        self.assertEqual(self.run_click(now), "ctrl")

    def test_nominal_state_prints_empty_text_so_waybar_hides_the_module(self) -> None:
        out = self.run_alert()
        self.assertEqual(out["text"], "")
        self.assertEqual(out["class"], "nominal")

    def write_health(self, boot: str, *lines: str) -> None:
        (self.root / "boot_id").write_text("boot-A\n", encoding="utf-8")
        (self.root / "health").write_text(f"boot={boot}\n" + "".join(l + "\n" for l in lines), encoding="utf-8")

    def test_health_findings_of_this_boot_reach_the_indicator(self) -> None:
        self.write_health("boot-A", "alert\tWAYBAR NOT RUNNING", "advisory\tIDLE DAEMON x2")
        out = self.run_alert()
        self.assertEqual(out["class"], "alert")
        self.assertEqual(out["text"], "FLASH // 2")
        self.assertIn("FLASH: HEALTH WAYBAR NOT RUNNING", out["tooltip"])
        self.assertIn("PRIORITY: HEALTH IDLE DAEMON x2", out["tooltip"])

    def test_health_findings_of_an_earlier_boot_are_ignored(self) -> None:
        self.write_health("boot-OLD", "alert\tWAYBAR NOT RUNNING")
        self.assertEqual(self.run_alert()["class"], "nominal")

    def test_a_clean_health_check_leaves_the_indicator_hidden(self) -> None:
        self.write_health("boot-A")
        self.assertEqual(self.run_alert()["class"], "nominal")

    def test_pending_updates_are_an_advisory_from_twenty_five(self) -> None:
        (self.root / "updates").write_text("24\n", encoding="utf-8")
        self.assertEqual(self.run_alert()["text"], "")
        (self.root / "updates").write_text("40\n", encoding="utf-8")
        out = self.run_alert()
        self.assertEqual((out["class"], out["text"]), ("advisory", "PRIORITY // 1"))
        self.assertIn("PRIORITY: UPDATES 40 PENDING", out["tooltip"])

    def test_a_damaged_updates_cache_is_ignored(self) -> None:
        (self.root / "updates").write_text("many\n", encoding="utf-8")
        self.assertEqual(self.run_alert()["text"], "")

    def test_the_updates_are_counted_in_the_background_and_kept(self) -> None:
        counter = self.fake("fake-checkupdates", "i=0; while [ $i -lt 30 ]; do echo pkg$i; i=$((i+1)); done\n")
        first = self.run_alert(str(counter))
        self.assertEqual(first["text"], "")                 # the bar does not wait for the count
        for _ in range(50):
            if (self.root / "updates").exists():
                break
            time.sleep(0.1)
        self.assertEqual((self.root / "updates").read_text(encoding="utf-8").strip(), "30")
        self.assertFalse((self.root / "updates.lock").exists())
        self.assertEqual(self.run_alert(str(counter))["text"], "PRIORITY // 1")

    def test_the_alert_class_carries_the_flash_precedence(self) -> None:
        self.set_failed(["foo.service"])
        out = self.run_alert()
        self.assertEqual((out["class"], out["text"]), ("alert", "FLASH // 1"))
        self.assertIn("FLASH: FAILED UNIT foo.service", out["tooltip"])

    def test_failed_units_raise_an_alert_and_are_listed(self) -> None:
        self.set_failed(["foo.service"], ["bar.service"])
        out = self.run_alert()
        self.assertEqual(out["class"], "alert")
        self.assertEqual(out["text"], "FLASH // 2")
        self.assertIn("FAILED UNIT foo.service", out["tooltip"])
        self.assertIn("FAILED UNIT bar.service", out["tooltip"])

    def test_the_tpm_units_do_not_flash_on_a_computer_without_a_tpm(self) -> None:
        tpm_units = ["systemd-pcrlogin@1000.service", "systemd-pcrproduct.service", "systemd-tpm2-setup-early.service"]
        self.set_failed(tpm_units + ["foo.service"])
        out = self.run_alert()
        self.assertEqual(out["text"], "FLASH // 1")
        self.assertIn("FAILED UNIT foo.service", out["tooltip"])
        self.assertNotIn("pcr", out["tooltip"])
        (self.root / "tpmrm0").write_text("", encoding="utf-8")       # a TPM exists: they count again
        self.assertEqual(self.run_alert()["text"], "FLASH // 4")

    def test_units_named_in_the_ignore_file_do_not_flash(self) -> None:
        (self.root / "ignored-units").write_text(
            "# known to fail here\nfoo.service  # a note\n\nbar-*.service\n", encoding="utf-8")
        self.set_failed(["foo.service", "bar-one.service", "baz.service"])
        out = self.run_alert()
        self.assertEqual(out["text"], "FLASH // 1")
        self.assertIn("FAILED UNIT baz.service", out["tooltip"])
        self.assertNotIn("foo.service", out["tooltip"])
        self.assertNotIn("bar-one", out["tooltip"])

    def test_battery_thresholds_only_apply_while_discharging(self) -> None:
        self.set_battery(8, "Discharging")
        self.assertEqual(self.run_alert()["class"], "alert")
        self.set_battery(18, "Discharging")
        self.assertEqual(self.run_alert()["class"], "advisory")
        self.set_battery(8, "Charging")
        self.assertEqual(self.run_alert()["class"], "nominal")
        self.set_battery(80, "Discharging")
        self.assertEqual(self.run_alert()["class"], "nominal")

    def test_disk_thresholds(self) -> None:
        self.set_disk(92)
        out = self.run_alert()
        self.assertEqual((out["class"], out["text"]), ("advisory", "PRIORITY // 1"))
        self.set_disk(96)
        self.assertEqual(self.run_alert()["class"], "alert")

    def test_an_alert_outranks_advisories_and_counts_both(self) -> None:
        self.set_disk(92)
        self.set_failed(["x.service"])
        out = self.run_alert()
        self.assertEqual((out["class"], out["text"]), ("alert", "FLASH // 2"))
        self.assertTrue(out["tooltip"].startswith("FLASH:"))
        self.assertIn("PRIORITY: ROOT DISK 92%", out["tooltip"])

    def test_unit_names_with_backslashes_still_produce_valid_json(self) -> None:
        self.set_failed(["dev-disk-by\\\\x2duuid.device"])
        self.assertEqual(self.run_alert()["class"], "alert")


class SoundScriptTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="wille-sound-test-")
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.log = self.root / "played"
        player = self.bin / "pw-play"
        player.write_text(f'#!/bin/sh\necho "$1" >> "{self.log}"\n', encoding="utf-8")
        player.chmod(0o755)

    def run_sound(self, *args: str, **env_extra: str) -> subprocess.CompletedProcess:
        env = {"PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.root), **env_extra}
        return subprocess.run(["bash", str(SOUND), *args], env=env, text=True, capture_output=True, check=False)

    def wait_for_log(self) -> str:
        for _ in range(50):
            if self.log.exists() and self.log.read_text(encoding="utf-8").strip():
                return self.log.read_text(encoding="utf-8")
            time.sleep(0.05)
        return ""

    def test_a_known_tone_is_played_with_the_bundled_file(self) -> None:
        result = self.run_sound("flash")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(self.wait_for_log().strip().endswith("sounds/flash.wav"))

    def test_unknown_or_unsafe_names_are_silent(self) -> None:
        for name in ("", "missing", "../flash", "flash.wav", "FLASH"):
            with self.subTest(name=name):
                result = self.run_sound(name)
                self.assertEqual(result.returncode, 0)
        time.sleep(0.2)
        self.assertFalse(self.log.exists())

    def test_the_mute_switch_wins(self) -> None:
        self.assertEqual(self.run_sound("flash", WILLE_UI_SOUNDS="0").returncode, 0)
        time.sleep(0.2)
        self.assertFalse(self.log.exists())

    def test_missing_players_are_not_an_error(self) -> None:
        env = {"PATH": "/nonexistent", "HOME": str(self.root)}
        result = subprocess.run(["/usr/bin/bash", str(SOUND), "flash"], env=env, text=True, capture_output=True, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)


class SoundAssetTests(unittest.TestCase):
    def test_tones_are_short_mono_16_bit_wav_files(self) -> None:
        for name, max_seconds in (("priority", 0.2), ("flash", 0.8)):
            with self.subTest(name=name), wave.open(str(SOUNDS / f"{name}.wav"), "rb") as w:
                self.assertEqual((w.getnchannels(), w.getsampwidth()), (1, 2))
                self.assertLess(w.getnframes() / w.getframerate(), max_seconds)
                self.assertGreater(w.getnframes(), 1000)

    def test_generator_reproduces_the_committed_files(self) -> None:
        before = {n: (SOUNDS / f"{n}.wav").read_bytes() for n in ("priority", "flash")}
        subprocess.run(["python3", str(REPO_ROOT / "tools/generate_sounds.py")], check=True, capture_output=True)
        after = {n: (SOUNDS / f"{n}.wav").read_bytes() for n in ("priority", "flash")}
        self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()
