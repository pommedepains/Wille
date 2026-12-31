#!/usr/bin/env python3
"""The power profile behind the Control Center (power-profiles-daemon).

    power_ctl.py status        {"ok":true,"available":true,"active":"balanced",
                                "profiles":["power-saver","balanced","performance"],"degraded":"",
                                "sensors":[{"key":"cpu-temp","label":"CPU temperature","value":"54 C"}]}
    power_ctl.py set NAME      switch to NAME, then print the same status

Always one line of JSON. "available" is false when powerprofilesctl is not installed or the
daemon does not answer; the Control Center then says so instead of showing buttons that do
nothing. A profile name is checked against the list the daemon gave before it is used.
"sensors" are what can be read without any privilege: the processor temperature and the fans from
/sys/class/hwmon, and the temperature, fan and power of an NVIDIA card from nvidia-smi. A sensor
that is not there is simply left out. Environment (tests): WILLE_HWMON_DIR, WILLE_NVIDIA_SMI.
Standard library only.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys

TIMEOUT = 5
NAME = re.compile(r"^[a-z][a-z-]{0,30}$")


def run(*args: str) -> subprocess.CompletedProcess[str] | None:
    tool = shutil.which("powerprofilesctl")
    if tool is None:
        return None
    try:
        return subprocess.run([tool, *args], capture_output=True, text=True, timeout=TIMEOUT, check=False)
    except (OSError, subprocess.SubprocessError):
        return None


def parse_list(text: str) -> tuple[list[str], str]:
    """The profile names in the order powerprofilesctl lists them, and the reason the
    performance profile is degraded (empty when it is not)."""
    names: list[str] = []
    degraded = ""
    current = ""
    for line in text.splitlines():
        head = re.match(r"^[ *]\s*([A-Za-z][A-Za-z-]*):\s*$", line)
        if head:
            current = head.group(1)
            if NAME.match(current):
                names.append(current)
            continue
        flag = re.match(r"^\s+Degraded:\s*(.*)$", line)
        if flag and current == "performance":
            value = flag.group(1).strip()
            if value.lower() not in ("no", ""):
                degraded = re.sub(r"^yes\s*\(?|\)$", "", value).strip() or "yes"
    # Slowest first, whatever order the daemon printed.
    order = {"power-saver": 0, "balanced": 1, "performance": 2}
    names.sort(key=lambda n: order.get(n, 3))
    return names, degraded


CPU_CHIPS = ("k10temp", "coretemp", "zenpower", "cpu_thermal")


def read_text(path: str) -> str:
    try:
        with open(path, encoding="utf-8") as handle:
            return handle.read(64).strip()
    except OSError:
        return ""


def cpu_temperature(root: str) -> float | None:
    """Degrees Celsius of the processor, from the first hwmon chip that is one."""
    try:
        chips = sorted(os.listdir(root))
    except OSError:
        return None
    for chip in chips:
        folder = os.path.join(root, chip)
        if read_text(os.path.join(folder, "name")) not in CPU_CHIPS:
            continue
        best = None
        for index in range(1, 16):
            raw = read_text(os.path.join(folder, f"temp{index}_input"))
            if not raw.lstrip("-").isdigit():
                continue
            label = read_text(os.path.join(folder, f"temp{index}_label"))
            if label in ("Tctl", "Tdie", "Package id 0") or best is None:
                best = int(raw) / 1000
            if label in ("Tctl", "Tdie", "Package id 0"):
                break
        if best is not None and -20 < best < 150:
            return best
    return None


def fan_speed(root: str) -> int | None:
    """The fastest fan of the motherboard chips, in turns per minute (0 means stopped, and is shown)."""
    speeds = []
    try:
        chips = sorted(os.listdir(root))
    except OSError:
        return None
    for chip in chips:
        for index in range(1, 8):
            raw = read_text(os.path.join(root, chip, f"fan{index}_input"))
            if raw.isdigit():
                speeds.append(int(raw))
    return max(speeds) if speeds else None


def nvidia_readings() -> dict:
    """temperature (C), fan (percent) and power (W) of the first NVIDIA card; what is N/A is left out."""
    program = os.environ.get("WILLE_NVIDIA_SMI") or shutil.which("nvidia-smi")
    if not program:
        return {}
    try:
        done = subprocess.run([program, "--query-gpu=temperature.gpu,fan.speed,power.draw",
                               "--format=csv,noheader,nounits"], capture_output=True, text=True,
                              timeout=3, check=False)
    except (OSError, subprocess.SubprocessError):
        return {}
    if done.returncode != 0 or not done.stdout.strip():
        return {}
    parts = [p.strip() for p in done.stdout.splitlines()[0].split(",")]
    out = {}
    for name, raw in zip(("temperature", "fan", "power"), parts):
        if re.fullmatch(r"\d{1,4}(\.\d{1,2})?", raw):
            out[name] = float(raw)
    return out


def sensors() -> list[dict]:
    root = os.environ.get("WILLE_HWMON_DIR") or "/sys/class/hwmon"
    out = []
    cpu = cpu_temperature(root)
    if cpu is not None:
        out.append({"key": "cpu-temp", "label": "CPU temperature", "value": f"{cpu:.0f} C"})
    gpu = nvidia_readings()
    if "temperature" in gpu:
        out.append({"key": "gpu-temp", "label": "GPU temperature", "value": f"{gpu['temperature']:.0f} C"})
    if "fan" in gpu:
        out.append({"key": "gpu-fan", "label": "GPU fan", "value": f"{gpu['fan']:.0f} %"})
    if "power" in gpu:
        out.append({"key": "gpu-power", "label": "GPU power", "value": f"{gpu['power']:.0f} W"})
    fan = fan_speed(root)
    if fan is not None:
        out.append({"key": "case-fan", "label": "Fan", "value": f"{fan} RPM"})
    return out


def status() -> dict:
    listing = run("list")
    active = run("get")
    if listing is None or active is None or listing.returncode != 0 or active.returncode != 0:
        return {"ok": True, "available": False, "active": "", "profiles": [], "degraded": "",
                "sensors": sensors()}
    names, degraded = parse_list(listing.stdout)
    return {"ok": True, "available": bool(names), "active": active.stdout.strip(), "profiles": names,
            "degraded": degraded, "sensors": sensors()}


def main(argv: list[str]) -> int:
    mode = argv[1] if len(argv) > 1 else "status"
    if mode == "status" and len(argv) <= 2:
        print(json.dumps(status()))
        return 0
    if mode == "set" and len(argv) == 3:
        before = status()
        if argv[2] not in before["profiles"]:
            print(json.dumps({"ok": False, "error": f"{argv[2]} is not a profile of this computer"}))
            return 1
        done = run("set", argv[2])
        if done is None or done.returncode != 0:
            print(json.dumps({"ok": False, "error": "the power profile could not be changed"}))
            return 1
        print(json.dumps(status()))
        return 0
    print("usage: power_ctl.py [status | set NAME]", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
