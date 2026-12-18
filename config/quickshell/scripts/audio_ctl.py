#!/usr/bin/env python3
"""Volume of each application, through PulseAudio / PipeWire (pactl).

  audio_ctl.py apps                  JSON: one entry per application playing sound
  audio_ctl.py step INDEX            the next volume of that application: 100, 75, 50, 25, 0, then 100
  audio_ctl.py set INDEX PERCENT     a volume from 0 to 150

Only sink inputs (what applications play) are touched, never the output devices.
Environment (tests): WILLE_PACTL=program
"""

import json
import os
import re
import subprocess
import sys

STEPS = [100, 75, 50, 25, 0]


def pactl(*args):
    program = os.environ.get("WILLE_PACTL", "pactl")
    try:
        result = subprocess.run([program, *args], capture_output=True, text=True, timeout=6)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout if result.returncode == 0 else None


def percent_of(volume):
    """The loudest channel, as a whole percentage."""
    best = 0
    if isinstance(volume, dict):
        for channel in volume.values():
            try:
                best = max(best, int(str(channel.get("value_percent", "0%")).strip().rstrip("%")))
            except (AttributeError, ValueError):
                continue
    return best


def applications():
    out = pactl("--format=json", "list", "sink-inputs")
    try:
        data = json.loads(out) if out else []
    except ValueError:
        return []
    apps = []
    for item in data if isinstance(data, list) else []:
        if not isinstance(item, dict) or not isinstance(item.get("index"), int):
            continue
        props = item.get("properties") or {}
        name = props.get("application.name") or props.get("media.name") or "Unknown"
        apps.append({
            "index": item["index"],
            "name": re.sub(r"[^\w .+\-]", "", str(name))[:32] or "Unknown",
            "volume": percent_of(item.get("volume")),
            "muted": bool(item.get("mute")),
        })
    return apps


def set_volume(index, percent):
    percent = max(0, min(150, percent))
    ok = pactl("set-sink-input-volume", str(index), f"{percent}%") is not None
    if ok and percent > 0:
        pactl("set-sink-input-mute", str(index), "0")
    return ok


def main(argv):
    command = argv[1] if len(argv) > 1 else ""
    if command == "apps":
        print(json.dumps({"apps": applications()}))
        return 0
    if command == "step" and len(argv) == 3 and argv[2].isdigit():
        index = int(argv[2])
        current = next((a for a in applications() if a["index"] == index), None)
        if current is None:
            print(json.dumps({"ok": False, "error": "that application stopped playing"}))
            return 1
        now = 0 if current["muted"] else current["volume"]
        lower = [s for s in STEPS if s < now - 2]
        target = lower[0] if lower else STEPS[0]
        ok = set_volume(index, target)
        print(json.dumps({"ok": ok, "volume": target}))
        return 0 if ok else 1
    if command == "set" and len(argv) == 4 and argv[2].isdigit() and argv[3].isdigit():
        ok = set_volume(int(argv[2]), int(argv[3]))
        print(json.dumps({"ok": ok}))
        return 0 if ok else 1
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
