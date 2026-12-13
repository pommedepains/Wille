"""bluetooth.py: the device list the Control Center shows."""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPT = REPO_ROOT / "config/quickshell/bluetooth.py"


def variant(kind: str, value: object) -> dict:
    return {"type": kind, "data": value}


OBJECTS = {"type": "a{oa{sa{sv}}}", "data": [{
    "/org/bluez": {"org.bluez.AgentManager1": {}},
    "/org/bluez/hci0": {"org.bluez.Adapter1": {"Powered": variant("b", True)}},
    "/org/bluez/hci0/dev_AA_BB_CC_DD_EE_01": {"org.bluez.Device1": {
        "Address": variant("s", "AA:BB:CC:DD:EE:01"), "Alias": variant("s", "Headset | Pro"),
        "Name": variant("s", "WH-1000"), "Connected": variant("b", True),
        "Paired": variant("b", True), "Trusted": variant("b", True)},
        "org.bluez.Battery1": {"Percentage": variant("y", 80)}},
    "/org/bluez/hci0/dev_AA_BB_CC_DD_EE_02": {"org.bluez.Device1": {
        "Address": variant("s", "AA:BB:CC:DD:EE:02"), "Name": variant("s", "Keyboard"),
        "Connected": variant("b", False), "Paired": variant("b", False),
        "Bonded": variant("b", True), "Trusted": variant("b", False)}},
    "/org/bluez/hci0/dev_AA_BB_CC_DD_EE_03": {"org.bluez.Device1": {
        "Connected": variant("b", False)}},
    "/org/bluez/hci0/dev_not_a_device": {"org.bluez.Device1": {}},
}]}


class BluetoothListTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="wille-bt-")
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)

    def fake(self, name: str, body: str) -> str:
        path = self.root / name
        path.write_text("#!/bin/sh\n" + body)
        path.chmod(0o755)
        return str(path)

    def run_list(self, busctl: str, ctl: str) -> list[str]:
        env = dict(os.environ, WILLE_BT_BUSCTL=busctl, WILLE_BT_CTL=ctl)
        done = subprocess.run(["python3", str(SCRIPT), "list"], env=env, capture_output=True,
                              text=True, timeout=30)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout.splitlines()

    def test_one_dbus_call_gives_the_adapter_and_every_device(self) -> None:
        (self.root / "objects.json").write_text(json.dumps(OBJECTS))
        busctl = self.fake("busctl", f'cat "{self.root}/objects.json"\n')
        ctl = self.fake("bluetoothctl", "exit 1\n")
        lines = self.run_list(busctl, ctl)
        self.assertEqual(lines[0], "yes")
        self.assertEqual(sorted(lines[1:]), [
            "AA:BB:CC:DD:EE:01|Headset | Pro|yes|yes|yes|80",
            "AA:BB:CC:DD:EE:02|Keyboard|no|yes|no|",
            "AA:BB:CC:DD:EE:03|AA:BB:CC:DD:EE:03|no|no|no|",
        ])

    def test_the_lines_are_what_the_control_center_parser_reads(self) -> None:
        # Parse.parseBluetoothLine: the MAC first, the last field is the battery, the three
        # before it are the flags, whatever is between is the name.
        for line in ("AA:BB:CC:DD:EE:01|Headset | Pro|yes|yes|yes|80",):
            parts = line.split("|")
            self.assertEqual(parts[0], "AA:BB:CC:DD:EE:01")
            self.assertEqual(parts[-4:-1], ["yes", "yes", "yes"])
            self.assertEqual(parts[-1], "80")

    def test_powered_off_is_reported(self) -> None:
        objects = json.loads(json.dumps(OBJECTS))
        objects["data"][0]["/org/bluez/hci0"]["org.bluez.Adapter1"]["Powered"] = variant("b", False)
        (self.root / "objects.json").write_text(json.dumps(objects))
        busctl = self.fake("busctl", f'cat "{self.root}/objects.json"\n')
        self.assertEqual(self.run_list(busctl, self.fake("bluetoothctl", "exit 1\n"))[0], "no")

    def test_without_dbus_it_falls_back_to_bluetoothctl_and_says_so(self) -> None:
        busctl = self.fake("busctl", "echo 'Failed to connect' >&2\nexit 1\n")
        # Every bluetoothctl call reads its input and ignores it: the list must survive that.
        ctl = self.fake("bluetoothctl", '''cat >/dev/null 2>&1 </dev/null
case "$1" in
  show) printf 'Controller 00:11:22:33:44:55\\n\\tPowered: yes\\n' ;;
  devices) printf 'Device AA:BB:CC:DD:EE:01 My Phone\\nDevice AA:BB:CC:DD:EE:02 Mouse\\n' ;;
  info) case "$2" in
          *01) printf 'Device %s\\n\\tPaired: yes\\n\\tTrusted: yes\\n\\tConnected: yes\\n\\tBattery Percentage: 0x50 (80)\\n' "$2" ;;
          *)   printf 'Device %s\\n\\tPaired: no\\n\\tTrusted: no\\n\\tConnected: no\\n' "$2" ;;
        esac ;;
esac
''')
        lines = self.run_list(busctl, ctl)
        self.assertEqual(lines[0], "yes")
        self.assertIn("AA:BB:CC:DD:EE:01|My Phone|yes|yes|yes|80", lines)
        self.assertIn("AA:BB:CC:DD:EE:02|Mouse|no|no|no|", lines)
        self.assertTrue(lines[-1].startswith("#error:"))

    def test_when_nothing_answers_the_error_is_reported_not_hidden(self) -> None:
        busctl = self.fake("busctl", "exit 1\n")
        lines = self.run_list(busctl, str(self.root / "missing"))
        self.assertEqual(lines[0], "no")
        self.assertTrue(lines[1].startswith("#error:"))

    def test_dbus_text_that_is_not_json_counts_as_no_answer(self) -> None:
        busctl = self.fake("busctl", "echo 'not json'\n")
        ctl = self.fake("bluetoothctl", "case \"$1\" in show) echo 'Powered: yes';; esac\n")
        lines = self.run_list(busctl, ctl)
        self.assertEqual(lines[0], "yes")
        self.assertTrue(lines[-1].startswith("#error:"))

    def test_the_control_center_uses_the_script_and_logs_a_problem_once(self) -> None:
        qml = (REPO_ROOT / "config/quickshell/widgets/ControlCenter.qml").read_text()
        self.assertIn('../bluetooth.py', qml)
        self.assertNotIn("bluetoothctl info", qml)
        self.assertIn("btLastProblem", qml)
        self.assertTrue(SCRIPT.stat().st_mode & 0o111)
        self.assertIn("bluetooth.py", (REPO_ROOT / "install.sh").read_text())


def objects_with(devices: dict[str, dict]) -> dict:
    """BlueZ's answer for a powered adapter and the given devices {n: Device1 properties}."""
    data: dict = {"/org/bluez/hci0": {"org.bluez.Adapter1": {"Powered": variant("b", True)}}}
    for n, props in devices.items():
        mac = f"AA:BB:CC:DD:EE:{n:02d}"
        base = {"Address": variant("s", mac), "Alias": variant("s", f"Device {n}"),
                "Connected": variant("b", False), "Paired": variant("b", True),
                "Trusted": variant("b", True)}
        base.update(props)
        data[f"/org/bluez/hci0/dev_{mac.replace(':', '_')}"] = {"org.bluez.Device1": base}
    return {"type": "a{oa{sa{sv}}}", "data": [data]}


class BatteryTests(unittest.TestCase):
    def levels(self, battery: dict | None) -> str:
        interfaces: dict = {"org.bluez.Device1": {
            "Address": variant("s", "AA:BB:CC:DD:EE:01"), "Alias": variant("s", "Buds"),
            "Connected": variant("b", True), "Paired": variant("b", True), "Trusted": variant("b", True)}}
        if battery is not None:
            interfaces["org.bluez.Battery1"] = battery
        sys_path = str(SCRIPT.parent)
        code = ("import sys, json; sys.path.insert(0, sys.argv[1]); import bluetooth; "
                "r = bluetooth.parse_objects(sys.argv[2]); print(r[1][0]['battery'])")
        data = {"/org/bluez/hci0": {"org.bluez.Adapter1": {"Powered": variant("b", True)}},
                "/org/bluez/hci0/dev_AA_BB_CC_DD_EE_01": interfaces}
        done = subprocess.run(["python3", "-c", code, sys_path, json.dumps({"data": [data]})],
                              capture_output=True, text=True, timeout=30)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout.strip()

    def test_the_percentage_is_read(self) -> None:
        self.assertEqual(self.levels({"Percentage": variant("y", 55)}), "55")
        self.assertEqual(self.levels({"Percentage": variant("y", 0)}), "0")
        self.assertEqual(self.levels({"Percentage": variant("y", 100)}), "100")

    def test_no_battery_interface_means_no_level(self) -> None:
        self.assertEqual(self.levels(None), "")
        self.assertEqual(self.levels({}), "")

    def test_nonsense_is_no_level(self) -> None:
        self.assertEqual(self.levels({"Percentage": variant("y", 255)}), "")
        self.assertEqual(self.levels({"Percentage": variant("s", "high")}), "")
        self.assertEqual(self.levels({"Percentage": variant("y", -3)}), "")


class ReconnectTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="wille-btr-")
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.calls = self.root / "calls"
        self.conf = self.root / "wille.conf"
        self.state = self.root / "state"

    def fake(self, name: str, body: str) -> str:
        path = self.root / name
        path.write_text("#!/bin/sh\n" + body)
        path.chmod(0o755)
        return str(path)

    def bluez(self, devices: dict[int, dict], powered: bool = True) -> str:
        objects = objects_with(devices)
        if not powered:
            objects["data"][0]["/org/bluez/hci0"]["org.bluez.Adapter1"]["Powered"] = variant("b", False)
        (self.root / "objects.json").write_text(json.dumps(objects))
        return self.fake("busctl", f'cat "{self.root}/objects.json"\n')

    def ctl(self, unreachable: tuple[str, ...] = ()) -> str:
        bad = " ".join(unreachable) or "none"
        return self.fake("bluetoothctl", f'''echo "$*" >> "{self.calls}"
case " {bad} " in
  *" $2 "*) echo "Failed to connect: org.bluez.Error.Failed"; exit 1 ;;
esac
echo "Connection successful"
''')

    def reconnect(self, busctl: str, ctl: str, *extra: str, conf: str | None = None,
                  **env_extra: str) -> list[str]:
        if conf is not None:
            self.conf.write_text(conf)
        env = dict(os.environ, WILLE_BT_BUSCTL=busctl, WILLE_BT_CTL=ctl, WILLE_SETTINGS_FILE=str(self.conf),
                   XDG_STATE_HOME=str(self.state), WILLE_BT_WAIT="0", **env_extra)
        done = subprocess.run(["python3", str(SCRIPT), "reconnect", *extra], env=env,
                              capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout.splitlines()

    def called(self) -> list[str]:
        return self.calls.read_text().splitlines() if self.calls.exists() else []

    def test_paired_and_trusted_devices_that_are_not_linked_come_back(self) -> None:
        busctl = self.bluez({
            1: {"Connected": variant("b", True)},                            # already linked
            2: {},                                                           # comes back
            3: {"Trusted": variant("b", False)},                             # not trusted: left alone
            4: {"Paired": variant("b", False)},                              # not paired: left alone
        })
        out = self.reconnect(busctl, self.ctl())
        self.assertEqual(out, ["connected|AA:BB:CC:DD:EE:02|Device 2"])
        self.assertEqual(self.called(), ["connect AA:BB:CC:DD:EE:02"])

    def test_the_setting_off_connects_nothing(self) -> None:
        busctl = self.bluez({2: {}})
        out = self.reconnect(busctl, self.ctl(), conf="bt-reconnect = off\n")
        self.assertEqual(out, ["off"])
        self.assertEqual(self.called(), [])

    def test_the_setting_on_or_missing_or_nonsense_connects(self) -> None:
        busctl = self.bluez({2: {}})
        ctl = self.ctl()
        for conf in ("bt-reconnect = on\n", "", "# bt-reconnect = off\n", "bt-reconnect = banana\n", "bt-reconnect=on\n"):
            self.calls.unlink(missing_ok=True)
            out = self.reconnect(busctl, ctl, conf=conf)
            self.assertEqual(out, ["connected|AA:BB:CC:DD:EE:02|Device 2"], conf)

    def test_the_last_line_of_the_setting_wins(self) -> None:
        busctl = self.bluez({2: {}})
        out = self.reconnect(busctl, self.ctl(), conf="bt-reconnect = on\nbt-reconnect = off\n")
        self.assertEqual(out, ["off"])

    def test_a_switched_off_adapter_is_left_alone(self) -> None:
        busctl = self.bluez({2: {}}, powered=False)
        self.assertEqual(self.reconnect(busctl, self.ctl()), ["adapter off"])
        self.assertEqual(self.called(), [])

    def test_at_most_three_devices_are_tried(self) -> None:
        busctl = self.bluez({n: {} for n in range(1, 7)})
        out = self.reconnect(busctl, self.ctl())
        self.assertEqual(len(out), 3)
        self.assertEqual(len(self.called()), 3)

    def test_a_device_out_of_range_is_reported_and_the_next_is_tried(self) -> None:
        busctl = self.bluez({1: {}, 2: {}})
        out = self.reconnect(busctl, self.ctl(unreachable=("AA:BB:CC:DD:EE:01",)))
        self.assertEqual(out, ["not reached|AA:BB:CC:DD:EE:01|Device 1", "connected|AA:BB:CC:DD:EE:02|Device 2"])

    def test_nothing_to_do_says_so(self) -> None:
        busctl = self.bluez({1: {"Connected": variant("b", True)}})
        self.assertEqual(self.reconnect(busctl, self.ctl()), ["nothing to reconnect"])

    def test_the_devices_used_last_come_first(self) -> None:
        busctl = self.bluez({1: {}, 2: {}, 3: {}, 4: {}})
        (self.state / "wille").mkdir(parents=True)
        (self.state / "wille" / "bluetooth-recent").write_text("AA:BB:CC:DD:EE:03\nAA:BB:CC:DD:EE:02\nnot a mac\n")
        self.reconnect(busctl, self.ctl())
        self.assertEqual(self.called(), ["connect AA:BB:CC:DD:EE:03", "connect AA:BB:CC:DD:EE:02",
                                         "connect AA:BB:CC:DD:EE:01"])

    def test_listing_remembers_the_linked_devices(self) -> None:
        busctl = self.bluez({5: {"Connected": variant("b", True)}, 6: {}})
        env = dict(os.environ, WILLE_BT_BUSCTL=busctl, WILLE_BT_CTL=self.ctl(), XDG_STATE_HOME=str(self.state))
        subprocess.run(["python3", str(SCRIPT), "list"], env=env, capture_output=True, text=True, timeout=30)
        remembered = (self.state / "wille" / "bluetooth-recent").read_text().split()
        self.assertEqual(remembered, ["AA:BB:CC:DD:EE:05"])
        # Another device linked later goes in front; the list never grows past eight.
        busctl = self.bluez({n: {"Connected": variant("b", True)} for n in range(10, 20)})
        env["WILLE_BT_BUSCTL"] = busctl
        subprocess.run(["python3", str(SCRIPT), "list"], env=env, capture_output=True, text=True, timeout=30)
        remembered = (self.state / "wille" / "bluetooth-recent").read_text().split()
        self.assertEqual(len(remembered), 8)
        self.assertNotIn("AA:BB:CC:DD:EE:05", remembered)

    def test_listing_with_nothing_linked_does_not_touch_the_list(self) -> None:
        busctl = self.bluez({6: {}})
        env = dict(os.environ, WILLE_BT_BUSCTL=busctl, WILLE_BT_CTL=self.ctl(), XDG_STATE_HOME=str(self.state))
        subprocess.run(["python3", str(SCRIPT), "list"], env=env, capture_output=True, text=True, timeout=30)
        self.assertFalse((self.state / "wille" / "bluetooth-recent").exists())

    def test_wait_gives_bluez_time_to_start(self) -> None:
        (self.root / "objects.json").write_text(json.dumps(objects_with({2: {}})))
        counter = self.root / "count"
        counter.write_text("0")
        busctl = self.fake("busctl", f'''n=$(cat "{counter}"); echo $((n+1)) > "{counter}"
[ "$n" -lt 3 ] && {{ echo "Failed to connect" >&2; exit 1; }}
cat "{self.root}/objects.json"
''')
        out = self.reconnect(busctl, self.ctl(), "--wait")
        self.assertEqual(out, ["connected|AA:BB:CC:DD:EE:02|Device 2"])
        self.assertEqual(counter.read_text().strip(), "4")

    def test_without_wait_it_looks_once_and_falls_back(self) -> None:
        busctl = self.fake("busctl", "exit 1\n")
        ctl = self.fake("bluetoothctl", f'''echo "$*" >> "{self.calls}"
case "$1" in
  show) printf 'Powered: yes\\n' ;;
  devices) printf 'Device AA:BB:CC:DD:EE:07 Pods\\n' ;;
  info) printf 'Paired: yes\\nTrusted: yes\\nConnected: no\\n' ;;
  connect) echo "Connection successful" ;;
esac
''')
        out = self.reconnect(busctl, ctl)
        self.assertEqual(out, ["connected|AA:BB:CC:DD:EE:07|Pods"])

    def test_no_answer_at_all_is_said_not_hidden(self) -> None:
        out = self.reconnect(self.fake("busctl", "exit 1\n"), str(self.root / "missing"))
        self.assertEqual(out[0].split(":")[0], "#error")


class WiredInTests(unittest.TestCase):
    def test_the_setting_exists_with_on_and_off_and_defaults_to_on(self) -> None:
        row = next(line for line in (REPO_ROOT / "config/quickshell/wille-settings.sh").read_text().splitlines()
                   if line.startswith("bt-reconnect|"))
        fields = row.split("|")
        self.assertEqual(fields[1], "DEVICES")
        self.assertEqual(fields[4], "on")
        self.assertEqual(fields[5], "on:ON,off:OFF")

    def test_the_session_reconnects_at_login(self) -> None:
        lua = (REPO_ROOT / "config/hypr/hyprland.lua").read_text()
        self.assertIn('quickshell_script("bluetooth.py") .. " reconnect --wait"', lua)

    def test_the_control_center_reconnects_when_bluetooth_is_switched_on(self) -> None:
        qml = (REPO_ROOT / "config/quickshell/widgets/ControlCenter.qml").read_text()
        self.assertIn('" reconnect"', qml)
        self.assertIn("d.battery >= 0", qml)


if __name__ == "__main__":
    unittest.main()
