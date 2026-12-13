"""selftest.py: the report people paste back, tested with stand-in programs."""
from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
SHELL = REPO_ROOT / "config/quickshell"
SELFTEST = SHELL / "selftest.py"
MASK = {"SUPER": 64, "SHIFT": 1, "CTRL": 4, "ALT": 8}


class SelfTestTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="wille-selftest-")
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.env = {
            "PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.root),
            "XDG_STATE_HOME": str(self.root / "state"), "XDG_CONFIG_HOME": str(self.root / "config"),
            "WILLE_SETTINGS_FILE": str(self.root / "wille.conf"),
            "WILLE_CURSOR_DIRS": str(self.root / "icons"),
            "HYPRLAND_INSTANCE_SIGNATURE": "test",
            "HYPRCTL": str(self.bin / "hyprctl"), "QS": str(self.bin / "qs"),
        }

    def fake(self, name: str, body: str) -> None:
        path = self.bin / name
        path.write_text("#!/bin/sh\n" + body)
        path.chmod(0o755)

    def selftest(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(["python3", str(SELFTEST), *args], env=self.env, capture_output=True,
                              text=True, timeout=60)

    def defaults(self) -> dict[str, str]:
        done = subprocess.run([str(SHELL / "wille-settings.sh"), "--list"], env=self.env,
                              capture_output=True, text=True, timeout=30)
        return {f[0]: f[4] for f in (l.split("\t") for l in done.stdout.splitlines()) if f[0].startswith("bind-")}

    def binds_json(self, skip: str = "") -> str:
        binds = []
        for name, value in self.defaults().items():
            if name == skip:
                continue
            *mods, key = [p.strip() for p in value.split("+")]
            binds.append({"modmask": sum(MASK[m] for m in mods), "key": key.lower(), "dispatcher": "exec"})
        return json.dumps(binds)

    def status(self, report: str, name: str) -> str:
        for line in report.splitlines():
            if line[7:].split() and line[7:].split()[0] == name:
                return line[1:5].strip()
        self.fail(f"no line for {name}:\n{report}")

    def test_it_lists_its_tests_and_refuses_an_unknown_one(self) -> None:
        listed = self.selftest("--list").stdout.split()
        for name in ("tools", "shell", "speed", "shortcuts", "dock", "bluetooth", "cursor", "load"):
            self.assertIn(name, listed)
        self.assertEqual(self.selftest("--only", "nonsense").returncode, 2)

    def test_the_report_is_printed_and_saved(self) -> None:
        done = self.selftest("--only", "settings,logbook")
        self.assertIn("WILLE SELF CHECK", done.stdout)
        self.assertEqual(self.status(done.stdout, "settings"), "OK")
        saved = (self.root / "state/wille/selftest.txt").read_text()
        self.assertEqual(saved.strip(), done.stdout.strip())
        self.assertRegex(done.stdout, r"\d+ ok, \d+ warning, \d+ failed, \d+ skipped")

    def test_shortcuts_all_bound_is_ok(self) -> None:
        self.fake("hyprctl", f"cat <<'JSON'\n{self.binds_json()}\nJSON\n")
        done = self.selftest("--only", "shortcuts")
        self.assertEqual(self.status(done.stdout, "shortcuts"), "OK", done.stdout)
        self.assertEqual(done.returncode, 0)

    def test_a_shortcut_missing_from_hyprland_fails_and_says_which(self) -> None:
        self.fake("hyprctl", f"cat <<'JSON'\n{self.binds_json(skip='bind-lock')}\nJSON\n")
        done = self.selftest("--only", "shortcuts")
        self.assertEqual(self.status(done.stdout, "shortcuts"), "KO")
        self.assertIn("bind-lock", done.stdout)
        self.assertEqual(done.returncode, 1)

    def test_a_stuck_capture_submap_is_reported(self) -> None:
        self.fake("hyprctl", 'case "$1" in submap) echo capture;; esac\n')
        done = self.selftest("--only", "shortcuts")
        self.assertEqual(self.status(done.stdout, "shortcuts"), "KO")
        self.assertIn("capture submap is stuck", done.stdout)

    def test_the_same_keys_on_two_actions_is_a_warning(self) -> None:
        subprocess.run([str(SHELL / "wille-settings.sh"), "--set", "bind-notes", "SUPER + B"],
                       env=self.env, capture_output=True, timeout=30)
        self.fake("hyprctl", f"cat <<'JSON'\n{self.binds_json()}\nJSON\n")
        done = self.selftest("--only", "shortcuts")
        self.assertIn("the same keys for two actions", done.stdout)
        self.assertIn("WARN", done.stdout)

    def test_a_slow_first_open_fails_the_speed_test(self) -> None:
        self.fake("pgrep", "echo 4242\n")
        self.fake("qs", 'case "$3" in ctrl) [ "$4" = show ] && sleep 0.4;; esac\nexit 0\n')
        self.env["WILLE_SELFTEST_SLOW_MS"] = "200"
        done = self.selftest("--only", "speed")
        self.assertEqual(self.status(done.stdout, "speed"), "KO", done.stdout)
        self.assertIn("ctrl", done.stdout)

    def test_a_fast_first_open_passes_and_reports_the_times(self) -> None:
        self.fake("pgrep", "echo 4242\n")
        self.fake("qs", "exit 0\n")
        done = self.selftest("--only", "speed")
        self.assertEqual(self.status(done.stdout, "speed"), "OK", done.stdout)
        self.assertRegex(done.stdout, r"settings \d+ ms; ctrl \d+ ms; power \d+ ms")

    def test_bluetooth_and_bar_and_cursor_findings(self) -> None:
        self.fake("busctl", "exit 1\n")
        self.fake("bluetoothctl", "exit 1\n")
        self.env["WILLE_BT_BUSCTL"] = str(self.bin / "busctl")
        self.env["WILLE_BT_CTL"] = str(self.bin / "bluetoothctl")
        self.fake("pgrep", 'case "$*" in *waybar*) echo 777;; *) exit 1;; esac\n')
        (self.root / "icons/Wille-Angular/cursors").mkdir(parents=True)
        done = self.selftest("--only", "bluetooth,bar,cursor")
        self.assertEqual(self.status(done.stdout, "bar"), "OK", done.stdout)
        self.assertEqual(self.status(done.stdout, "cursor"), "OK", done.stdout)
        self.assertEqual(self.status(done.stdout, "bluetooth"), "WARN", done.stdout)

    def test_bluetooth_check_counts_linked_devices_and_shows_the_battery(self) -> None:
        objects = {"type": "a{oa{sa{sv}}}", "data": [{
            "/org/bluez/hci0": {"org.bluez.Adapter1": {"Powered": {"type": "b", "data": True}}},
            "/org/bluez/hci0/dev_AA_BB_CC_DD_EE_01": {
                "org.bluez.Device1": {"Address": {"type": "s", "data": "AA:BB:CC:DD:EE:01"},
                                      "Alias": {"type": "s", "data": "Buds"},
                                      "Connected": {"type": "b", "data": True},
                                      "Paired": {"type": "b", "data": True}, "Trusted": {"type": "b", "data": True}},
                "org.bluez.Battery1": {"Percentage": {"type": "y", "data": 72}}},
            "/org/bluez/hci0/dev_AA_BB_CC_DD_EE_02": {
                "org.bluez.Device1": {"Address": {"type": "s", "data": "AA:BB:CC:DD:EE:02"},
                                      "Alias": {"type": "s", "data": "Mouse"},
                                      "Connected": {"type": "b", "data": False},
                                      "Paired": {"type": "b", "data": True}, "Trusted": {"type": "b", "data": True}}},
        }]}
        (self.root / "objects.json").write_text(json.dumps(objects))
        self.fake("busctl", f'cat "{self.root}/objects.json"\n')
        self.env["WILLE_BT_BUSCTL"] = str(self.bin / "busctl")
        done = self.selftest("--only", "bluetooth")
        self.assertEqual(self.status(done.stdout, "bluetooth"), "OK", done.stdout)
        self.assertIn("adapter on, 2 device(s), 1 linked (battery 72%)", done.stdout)

    def test_the_logbook_warns_about_priority_lines(self) -> None:
        log = self.root / "state/wille"
        log.mkdir(parents=True)
        (log / "logbook.log").write_text("070900ZDEC26 PRIORITY  BLUETOOTH  device list: x\n")
        done = self.selftest("--only", "logbook")
        self.assertEqual(self.status(done.stdout, "logbook"), "WARN")
        self.assertIn("device list: x", done.stdout)

    def test_the_menu_has_the_tool_and_the_installer_checks_the_file(self) -> None:
        menu = (SHELL / "widgets/SettingsMenu.qml").read_text()
        self.assertIn('key: "selftest"', menu)
        self.assertIn("selftest.py", menu)
        self.assertTrue(SELFTEST.stat().st_mode & 0o111)
        self.assertIn("selftest.py", (REPO_ROOT / "install.sh").read_text())


if __name__ == "__main__":
    unittest.main()
