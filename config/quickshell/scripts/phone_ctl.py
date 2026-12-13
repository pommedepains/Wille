#!/usr/bin/env python3
"""The phone link behind the Phone sub-menu of the Control Center: KDE Connect, without its own interface.

    phone_ctl.py status              {"ok":true,"available":true,"devices":[{...}]}
    phone_ctl.py ping ID             a notification on the phone
    phone_ctl.py ring ID             the phone rings, to be found
    phone_ctl.py share ID FILE       send a file
    phone_ctl.py clipboard ID        send what is in the clipboard (text) to the phone
    phone_ctl.py pair ID | unpair ID

A device is {"id", "name", "paired", "reachable", "battery" (percent, -1 when unknown),
"charging"}. Every command prints one line of JSON and exits 0, or prints {"ok":false,
"error":...} and exits 1. kdeconnect-cli and the kdeconnectd daemon (started on demand by
D-Bus) do the talking; the battery is read from the daemon with busctl. Nothing here is
shown by KDE's own windows. Standard library only.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys

TIMEOUT = 8
DEVICE_ID = re.compile(r"^[A-Za-z0-9_]{8,64}$")
LINE = re.compile(r"^-\s+(.*?):\s+([A-Za-z0-9_]{8,64})\s+\((.*)\)\s*$")
MAX_SHARE = 4 * 1024 ** 3


def run(argv: list[str], data: str | None = None) -> subprocess.CompletedProcess[str] | None:
    if shutil.which(argv[0]) is None:
        return None
    try:
        return subprocess.run(argv, input=data, capture_output=True, text=True, timeout=TIMEOUT, check=False)
    except (OSError, subprocess.SubprocessError):
        return None


def parse_devices(text: str) -> list[dict]:
    """kdeconnect-cli -l: "- Name: id (paired and reachable)"."""
    devices = []
    for line in text.splitlines():
        match = LINE.match(line)
        if not match:
            continue
        name, ident, state = match.groups()
        devices.append({"id": ident, "name": name, "paired": "paired" in state or "trusted" in state,
                        "reachable": "reachable" in state and "unreachable" not in state,
                        "battery": -1, "charging": False})
    return devices


def battery(ident: str) -> tuple[int, bool]:
    base = ["busctl", "--user", "get-property", "org.kde.kdeconnect",
            f"/modules/kdeconnect/devices/{ident}/battery", "org.kde.kdeconnect.device.battery"]
    charge = run(base + ["charge"])
    if charge is None or charge.returncode != 0:
        return -1, False
    found = re.match(r"^i\s+(-?\d+)", charge.stdout.strip())
    level = int(found.group(1)) if found else -1
    charging = run(base + ["isCharging"])
    return level, bool(charging and charging.returncode == 0 and charging.stdout.strip().endswith("true"))


def status() -> dict:
    listing = run(["kdeconnect-cli", "-l"])
    if listing is None or listing.returncode != 0:
        return {"ok": True, "available": False, "devices": []}
    devices = parse_devices(listing.stdout)
    for device in devices:
        if device["paired"] and device["reachable"]:
            device["battery"], device["charging"] = battery(device["id"])
    # Devices you can use come first, then the others, by name.
    devices.sort(key=lambda d: (not (d["paired"] and d["reachable"]), not d["paired"], d["name"].lower()))
    return {"ok": True, "available": True, "devices": devices}


def fail(message: str) -> int:
    print(json.dumps({"ok": False, "error": message}))
    return 1


def command(argv: list[str]) -> int:
    mode = argv[1]
    if len(argv) < 3 or not DEVICE_ID.match(argv[2]):
        return fail("that is not a device id")
    ident = argv[2]
    known = {d["id"]: d for d in status()["devices"]}
    if ident not in known:
        return fail("that device is not known to KDE Connect")
    device = known[ident]
    if mode in ("ping", "ring", "share", "clipboard") and not (device["paired"] and device["reachable"]):
        return fail("the phone is not paired and reachable")
    base = ["kdeconnect-cli", "-d", ident]
    if mode == "ping":
        done = run(base + ["--ping"])
    elif mode == "ring":
        done = run(base + ["--ring"])
    elif mode == "pair":
        done = run(base + ["--pair"])
    elif mode == "unpair":
        done = run(base + ["--unpair"])
    elif mode == "share":
        if len(argv) != 4:
            return fail("which file?")
        path = os.path.realpath(argv[3])
        if not os.path.isfile(path) or os.path.getsize(path) > MAX_SHARE:
            return fail("that is not a file I can send")
        done = run(base + ["--share", path])
    else:  # clipboard
        clip = run(["wl-paste", "--no-newline", "--type", "text/plain"])
        if clip is None or clip.returncode != 0 or not clip.stdout:
            return fail("the clipboard holds no text")
        done = run(base + ["--share-text", clip.stdout])
    if done is None or done.returncode != 0:
        return fail("KDE Connect did not accept it")
    print(json.dumps({"ok": True}))
    return 0


def main(argv: list[str]) -> int:
    mode = argv[1] if len(argv) > 1 else "status"
    if mode == "status" and len(argv) <= 2:
        print(json.dumps(status()))
        return 0
    if mode in ("ping", "ring", "share", "clipboard", "pair", "unpair"):
        return command(argv)
    print("usage: phone_ctl.py [status | ping ID | ring ID | share ID FILE | clipboard ID | pair ID | unpair ID]",
          file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
