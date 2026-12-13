#!/usr/bin/env python3
"""The Bluetooth devices BlueZ knows about, for the Control Center.

    bluetooth.py list
    bluetooth.py reconnect [--wait]

list prints the state the Control Center polls every few seconds:

    yes|no                                      the adapter is powered (first line)
    MAC|name|connected|paired|trusted|battery   one line per device; the flags are yes or no,
                                                the battery is a number 0-100 or empty
    #error: text                                only when something went wrong (the shell logs it)

reconnect connects the paired and trusted devices that are not linked, the ones used last
first, at most three, when the "bt-reconnect" setting is on (the default). It runs at login
and after Bluetooth is switched on in the Control Center. --wait gives the adapter up to
twenty seconds to show up, since BlueZ starts at the same time as the session.

It asks BlueZ once over D-Bus (busctl): one call returns the adapter and every device.
The old way, one `bluetoothctl info` per device every three seconds, started many
programs that each talk to BlueZ, and any of them failing left the list empty. If D-Bus
gives nothing usable, bluetoothctl is tried as a fallback, with no input attached (a
bluetoothctl inside a `while read` loop used to swallow the rest of the list).

Environment (tests): WILLE_BT_BUSCTL=program, WILLE_BT_CTL=program, WILLE_SETTINGS_FILE=file,
XDG_STATE_HOME=dir, WILLE_BT_WAIT=seconds between two looks. Standard library only.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

MAC = re.compile(r"^([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}$")
TIMEOUT = 6
CONNECT_TIMEOUT = 15     # a device out of range takes a while to give up
MOST_TRIED = 3           # devices tried at login
REMEMBERED = 8           # devices kept in the "used last" list


def run(command: list[str], timeout: int = TIMEOUT) -> subprocess.CompletedProcess[str] | None:
    try:
        return subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                              timeout=timeout, check=False)
    except (OSError, subprocess.SubprocessError):
        return None


def flag(value: object) -> str:
    return "yes" if value is True or str(value).strip().lower() in ("yes", "true") else "no"


def plain(value: object) -> object:
    """A D-Bus variant as busctl prints it ({"type": "b", "data": true}) or already plain."""
    if isinstance(value, dict) and "data" in value:
        return value["data"]
    return value


def clean(text: object) -> str:
    return re.sub(r"[\x00-\x1f\x7f]", " ", str(text)).strip()


def percent(value: object) -> str:
    """A battery level as digits (0-100), or "" when the device does not tell."""
    try:
        number = int(str(plain(value)).strip())
    except (TypeError, ValueError):
        return ""
    return str(number) if 0 <= number <= 100 else ""


def parse_objects(text: str) -> tuple[str, list[dict[str, str]]] | None:
    """(powered, devices) from busctl's JSON for GetManagedObjects, or None if unusable."""
    try:
        data = json.loads(text)["data"][0]
    except (ValueError, KeyError, IndexError, TypeError):
        return None
    if not isinstance(data, dict):
        return None
    powered = "no"
    adapter_seen = False
    devices: dict[str, dict[str, str]] = {}
    for path, interfaces in data.items():
        if not isinstance(interfaces, dict):
            continue
        adapter = interfaces.get("org.bluez.Adapter1")
        if isinstance(adapter, dict) and not adapter_seen:
            adapter_seen = True
            powered = flag(plain(adapter.get("Powered")))
        device = interfaces.get("org.bluez.Device1")
        if not isinstance(device, dict):
            continue
        mac = str(plain(device.get("Address")) or "")
        if not MAC.match(mac):
            # The path ends in dev_AA_BB_CC_DD_EE_FF when the address property is missing.
            tail = str(path).rsplit("/dev_", 1)[-1].replace("_", ":")
            if not MAC.match(tail):
                continue
            mac = tail
        name = clean(plain(device.get("Alias")) or plain(device.get("Name")) or mac)
        battery = interfaces.get("org.bluez.Battery1")
        devices[mac.upper()] = {
            "battery": percent(battery.get("Percentage")) if isinstance(battery, dict) else "",
            "mac": mac.upper(), "name": name or mac,
            "connected": flag(plain(device.get("Connected"))),
            "paired": "yes" if flag(plain(device.get("Paired"))) == "yes"
                      or flag(plain(device.get("Bonded"))) == "yes" else "no",
            "trusted": flag(plain(device.get("Trusted"))),
        }
    if not adapter_seen:
        return None
    return powered, list(devices.values())


def via_dbus() -> tuple[str, list[dict[str, str]]] | None:
    busctl = os.environ.get("WILLE_BT_BUSCTL", "busctl")
    done = run([busctl, "--system", "--json=short", "call", "org.bluez", "/",
                "org.freedesktop.DBus.ObjectManager", "GetManagedObjects"])
    if done is None or done.returncode != 0:
        return None
    return parse_objects(done.stdout)


def info_value(info: str, key: str) -> str:
    for line in info.splitlines():
        name, _, value = line.strip().partition(":")
        if name.strip().lower() == key.lower():
            return flag(value)
    return "no"


def via_bluetoothctl() -> tuple[str, list[dict[str, str]]] | None:
    ctl = os.environ.get("WILLE_BT_CTL", "bluetoothctl")
    shown = run([ctl, "show"])
    if shown is None:
        return None
    powered = info_value(shown.stdout, "Powered")
    listing = run([ctl, "devices"])
    devices: list[dict[str, str]] = []
    for line in (listing.stdout if listing else "").splitlines():
        words = re.sub(r"\x1b\[[0-9;]*m", "", line).split(None, 2)
        if len(words) < 2 or words[0] != "Device" or not MAC.match(words[1]):
            continue
        details = run([ctl, "info", words[1]])
        info = details.stdout if details else ""
        level = re.search(r"Battery Percentage:.*\((\d+)\)", info)
        devices.append({
            "battery": percent(level.group(1)) if level else "",
            "mac": words[1].upper(), "name": clean(words[2]) if len(words) > 2 else words[1],
            "connected": info_value(info, "Connected"), "paired": info_value(info, "Paired"),
            "trusted": info_value(info, "Trusted"),
        })
    return powered, devices


def state_file() -> Path:
    home = os.environ.get("XDG_STATE_HOME") or os.path.join(os.path.expanduser("~"), ".local", "state")
    return Path(home) / "wille" / "bluetooth-recent"


def recent() -> list[str]:
    try:
        lines = state_file().read_text(encoding="utf-8").split()
    except OSError:
        return []
    return [m for m in lines if MAC.match(m)]


def remember(devices: list[dict[str, str]]) -> None:
    """Keep the addresses linked right now at the front of the "used last" list."""
    linked = [d["mac"] for d in devices if d["connected"] == "yes"]
    if not linked:
        return
    before = recent()
    after = (linked + [m for m in before if m not in linked])[:REMEMBERED]
    if after == before:
        return
    try:
        state_file().parent.mkdir(parents=True, exist_ok=True)
        state_file().write_text("\n".join(after) + "\n", encoding="utf-8")
    except OSError:
        pass


def setting(key: str, default: str) -> str:
    """The value of KEY in wille.conf ("key = value" lines), else the default."""
    config = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    path = os.environ.get("WILLE_SETTINGS_FILE") or os.path.join(config, "wille", "wille.conf")
    try:
        lines = Path(path).read_text(encoding="utf-8").splitlines()
    except OSError:
        return default
    value = default
    for line in lines:
        name, sep, text = line.partition("=")
        if sep and not line.lstrip().startswith("#") and name.strip() == key:
            value = text.strip()
    return value


def log(level: str, message: str) -> None:
    script = Path(__file__).resolve().parent / "wille-log.sh"
    if script.is_file() and os.access(script, os.X_OK):
        run([str(script), level, "BLUETOOTH", message])


def pending(devices: list[dict[str, str]]) -> list[dict[str, str]]:
    """Paired and trusted devices that are not linked, the ones used last first."""
    order = recent()
    wanted = [d for d in devices
              if d["paired"] == "yes" and d["trusted"] == "yes" and d["connected"] == "no"]
    wanted.sort(key=lambda d: order.index(d["mac"]) if d["mac"] in order else len(order))
    return wanted


def snapshot(wait: bool) -> tuple[str, list[dict[str, str]]] | None:
    """The adapter and its devices; with wait, the adapter gets up to twenty seconds to appear."""
    pause = float(os.environ.get("WILLE_BT_WAIT", "2"))
    for attempt in range(10 if wait else 1):
        result = via_dbus()
        if result is not None:
            return result
        if wait and attempt < 9:
            time.sleep(pause)
    return via_bluetoothctl()


def reconnect(wait: bool) -> int:
    # Anything but "off" is on, like the settings menu, which ignores a value it does not know.
    if setting("bt-reconnect", "on") == "off":
        print("off")
        return 0
    result = snapshot(wait)
    if result is None:
        print("#error: no answer from BlueZ")
        log("PRIORITY", "reconnect: BlueZ did not answer")
        return 0
    powered, devices = result
    if powered != "yes":
        print("adapter off")
        return 0
    wanted = pending(devices)[:MOST_TRIED]
    if not wanted:
        print("nothing to reconnect")
        return 0
    ctl = os.environ.get("WILLE_BT_CTL", "bluetoothctl")
    for device in wanted:
        done = run([ctl, "connect", device["mac"]], CONNECT_TIMEOUT)
        linked = done is not None and done.returncode == 0 and "Connection successful" in done.stdout
        print(f"{'connected' if linked else 'not reached'}|{device['mac']}|{device['name']}")
        log("ROUTINE", f"reconnect: {device['name']} {'linked' if linked else 'not in range'}")
    return 0


def main(argv: list[str]) -> int:
    if argv[1:2] == ["reconnect"]:
        return reconnect("--wait" in argv[2:])
    if argv[1:2] != ["list"]:
        print("usage: bluetooth.py list | reconnect [--wait]", file=sys.stderr)
        return 2
    result = via_dbus()
    problem = ""
    if result is None:
        problem = "BlueZ did not answer over D-Bus; using bluetoothctl"
        result = via_bluetoothctl()
    if result is None:
        print("no")
        print("#error: neither busctl nor bluetoothctl gave an answer")
        return 0
    powered, devices = result
    print(powered)
    for d in devices:
        print(f"{d['mac']}|{d['name']}|{d['connected']}|{d['paired']}|{d['trusted']}|{d['battery']}")
    remember(devices)
    if problem:
        print(f"#error: {problem}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
