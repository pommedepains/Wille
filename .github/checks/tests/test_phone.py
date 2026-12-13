"""scripts/phone_ctl.py: KDE Connect behind the Phone sub-menu of the Control Center."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPT = REPO_ROOT / "config/quickshell/scripts/phone_ctl.py"

LISTING = """- Pixel 8: a1b2c3d4_e5f6_0000_1111_222233334444 (paired and reachable)
- Old tablet: ffffffff_aaaa_bbbb_cccc_ddddeeeeffff (paired)
- Stranger: 99999999_8888_7777_6666_555544443333 (reachable)
- Alpha: 00000000_1111_2222_3333_444455556666 (paired and reachable)
1 device found
"""
PIXEL = "a1b2c3d4_e5f6_0000_1111_222233334444"
TABLET = "ffffffff_aaaa_bbbb_cccc_ddddeeeeffff"


class PhoneTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="wille-phone-")
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.calls = self.root / "calls"
        listing = self.root / "listing"
        listing.write_text(LISTING)
        self.fake("kdeconnect-cli", f'echo "$@" >> {self.calls}\n[ "$1" = -l ] && cat {listing}\nexit 0')
        self.fake("busctl", 'case "$6" in charge) echo "i 85";; isCharging) echo "b true";; esac; exit 0')
        self.fake("wl-paste", 'printf "hello phone"')

    def fake(self, name: str, body: str) -> None:
        path = self.bin / name
        path.write_text(f"#!/bin/sh\n{body}\n")
        path.chmod(0o755)

    def run_script(self, *args: str, path: str | None = None) -> subprocess.CompletedProcess[str]:
        env = {"PATH": path if path is not None else f"{self.bin}:/usr/bin:/bin"}
        return subprocess.run([sys.executable, "-I", str(SCRIPT), *args], env=env, text=True,
                              capture_output=True, timeout=30)

    def log(self) -> str:
        return self.calls.read_text() if self.calls.exists() else ""

    def test_status_lists_devices_usable_first_with_battery(self) -> None:
        out = json.loads(self.run_script("status").stdout)
        self.assertTrue(out["available"])
        self.assertEqual([d["name"] for d in out["devices"]], ["Alpha", "Pixel 8", "Old tablet", "Stranger"])
        pixel = out["devices"][1]
        self.assertEqual((pixel["paired"], pixel["reachable"], pixel["battery"], pixel["charging"]),
                         (True, True, 85, True))
        tablet = out["devices"][2]
        self.assertEqual((tablet["paired"], tablet["reachable"], tablet["battery"]), (True, False, -1))
        stranger = out["devices"][3]
        self.assertEqual((stranger["paired"], stranger["reachable"]), (False, True))

    def test_without_kde_connect_it_says_not_available(self) -> None:
        out = json.loads(self.run_script("status", path="/nonexistent").stdout)
        self.assertEqual((out["ok"], out["available"], out["devices"]), (True, False, []))

    def test_ping_and_ring_go_to_the_right_device(self) -> None:
        self.assertEqual(self.run_script("ping", PIXEL).returncode, 0)
        self.assertEqual(self.run_script("ring", PIXEL).returncode, 0)
        self.assertIn(f"-d {PIXEL} --ping", self.log())
        self.assertIn(f"-d {PIXEL} --ring", self.log())

    def test_a_phone_that_is_away_gets_no_commands_but_can_be_unpaired(self) -> None:
        done = self.run_script("ping", TABLET)
        self.assertEqual(done.returncode, 1)
        self.assertIn("not paired and reachable", json.loads(done.stdout)["error"])
        self.assertEqual(self.run_script("unpair", TABLET).returncode, 0)
        self.assertIn(f"-d {TABLET} --unpair", self.log())

    def test_pairing_a_stranger(self) -> None:
        stranger = "99999999_8888_7777_6666_555544443333"
        self.assertEqual(self.run_script("pair", stranger).returncode, 0)
        self.assertIn(f"-d {stranger} --pair", self.log())

    def test_share_sends_a_real_file_only(self) -> None:
        photo = self.root / "photo.jpg"
        photo.write_text("x")
        self.assertEqual(self.run_script("share", PIXEL, str(photo)).returncode, 0)
        self.assertIn(f"--share {photo}", self.log())
        for bad in (str(self.root), str(self.root / "missing"), ""):
            self.assertEqual(self.run_script("share", PIXEL, bad).returncode, 1, bad)

    def test_the_clipboard_text_is_sent(self) -> None:
        self.assertEqual(self.run_script("clipboard", PIXEL).returncode, 0)
        self.assertIn("--share-text hello phone", self.log())
        self.fake("wl-paste", "exit 1")
        done = self.run_script("clipboard", PIXEL)
        self.assertEqual(done.returncode, 1)
        self.assertIn("no text", json.loads(done.stdout)["error"])

    def test_ids_are_checked_and_must_be_known(self) -> None:
        for bad in ("short", "x; reboot", "../../etc", "a1b2c3d4 --ping", ""):
            done = self.run_script("ping", bad)
            self.assertEqual(done.returncode, 1, bad)
        done = self.run_script("ping", "12345678_unknown")
        self.assertEqual(done.returncode, 1)
        self.assertNotIn("--ping", self.log())

    def test_a_refusal_by_kde_connect_is_reported(self) -> None:
        self.fake("kdeconnect-cli", f'[ "$1" = -l ] && cat {self.root}/listing\n[ "$3" = --ping ] && exit 1\nexit 0')
        done = self.run_script("ping", PIXEL)
        self.assertEqual(done.returncode, 1)
        self.assertFalse(json.loads(done.stdout)["ok"])

    def test_bad_usage_exits_with_two(self) -> None:
        self.assertEqual(self.run_script("frobnicate").returncode, 2)


class WiringTests(unittest.TestCase):
    CENTER = REPO_ROOT / "config/quickshell/widgets/ControlCenter.qml"

    def test_the_phone_lives_in_the_control_center_not_in_a_page_of_its_own(self) -> None:
        center = self.CENTER.read_text()
        self.assertIn('{key:"phone",     label:"Phone"}', center)
        self.assertIn('key === "left.phone"', center)
        self.assertIn("phone_ctl.py", center)
        self.assertFalse((REPO_ROOT / "config/quickshell/widgets/PhonePanel.qml").exists())
        self.assertNotIn("PhonePanel", (REPO_ROOT / "config/quickshell/shell.qml").read_text())
        self.assertNotIn("PhonePanel", (REPO_ROOT / "config/quickshell/widgets/qmldir").read_text())
        self.assertNotIn("ipc call phone", (REPO_ROOT / "config/hypr/hyprland.lua").read_text())
        self.assertNotIn('"phone"', (REPO_ROOT / "config/quickshell/widgets/Menu.qml").read_text())
        self.assertNotIn("bind-phone", (REPO_ROOT / "config/quickshell/wille-settings.sh").read_text())

    def test_the_view_refreshes_when_the_phones_change(self) -> None:
        view = (REPO_ROOT / "config/quickshell/components/controlcenter/ControlCenterView.qml").read_text()
        for name in ("PhoneStatus", "PhoneBusy", "PhoneSelectedId", "PhoneNote"):
            self.assertIn(f"on{name}Changed", view)

    def test_kde_connects_own_windows_are_never_opened(self) -> None:
        center = self.CENTER.read_text()
        self.assertNotIn("kdeconnect-app", center)
        self.assertNotIn("kdeconnect-settings", center)
        self.assertIn("kdeconnect", (REPO_ROOT / "packages/pacman.txt").read_text().split())


if __name__ == "__main__":
    unittest.main()
