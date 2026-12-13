#!/usr/bin/env python3
"""The power profile behind the Control Center (power-profiles-daemon).

    power_ctl.py status        {"ok":true,"available":true,"active":"balanced",
                                "profiles":["power-saver","balanced","performance"],"degraded":""}
    power_ctl.py set NAME      switch to NAME, then print the same status

Always one line of JSON. "available" is false when powerprofilesctl is not installed or the
daemon does not answer; the Control Center then says so instead of showing buttons that do
nothing. A profile name is checked against the list the daemon gave before it is used.
Standard library only.
"""
from __future__ import annotations

import json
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


def status() -> dict:
    listing = run("list")
    active = run("get")
    if listing is None or active is None or listing.returncode != 0 or active.returncode != 0:
        return {"ok": True, "available": False, "active": "", "profiles": [], "degraded": ""}
    names, degraded = parse_list(listing.stdout)
    return {"ok": True, "available": bool(names), "active": active.stdout.strip(), "profiles": names,
            "degraded": degraded}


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
