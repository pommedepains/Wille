#!/usr/bin/env python3
"""Removable drives: list them, mount them, eject them safely (udisks).

  drives_ctl.py list          JSON: {"drives": [{"name","disk","label","size","mount","mounted"}]}
  drives_ctl.py mount NAME    mount that partition (as the user, through udisksctl)
  drives_ctl.py eject NAME    unmount every partition of its drive, then power the drive off

Only drives the kernel reports as removable or hot-plugged are listed or touched, and NAME must be
one of those: a name that is not on the list (the system disk, a typo, a path) is refused.
Environment (tests): WILLE_LSBLK=program, WILLE_UDISKSCTL=program
"""

import json
import os
import re
import subprocess
import sys

NAME = re.compile(r"^[A-Za-z0-9_.-]+$")


def run(program, *args):
    try:
        result = subprocess.run([program, *args], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as error:
        return 1, str(error)
    return result.returncode, (result.stdout + result.stderr).strip()


def lsblk():
    program = os.environ.get("WILLE_LSBLK", "lsblk")
    code, out = run(program, "-J", "-o", "NAME,LABEL,SIZE,TYPE,RM,HOTPLUG,MOUNTPOINTS,FSTYPE")
    if code != 0:
        return []
    try:
        return json.loads(out).get("blockdevices", [])
    except ValueError:
        return []


def flag(value):
    return value is True or value in (1, "1", "true")


def mounts_of(node):
    points = node.get("mountpoints") or node.get("mountpoint") or []
    if isinstance(points, str):
        points = [points]
    return [p for p in points if p]


def drives():
    """Every partition (or bare disk) of a removable or hot-plugged disk."""
    found = []
    for disk in lsblk():
        if disk.get("type") != "disk" or not (flag(disk.get("rm")) or flag(disk.get("hotplug"))):
            continue
        parts = [c for c in disk.get("children") or [] if c.get("type") == "part"] or [disk]
        for part in parts:
            if not part.get("fstype"):
                continue  # no filesystem to mount (a swap, an empty disk)
            mounted = mounts_of(part)
            found.append({
                "name": part.get("name", ""),
                "disk": disk.get("name", ""),
                "label": part.get("label") or disk.get("label") or part.get("name", ""),
                "size": part.get("size", ""),
                "mount": mounted[0] if mounted else "",
                "mounted": bool(mounted),
            })
    return found


def find(name):
    if not NAME.match(name or ""):
        return None
    return next((d for d in drives() if d["name"] == name), None)


def mount(name):
    drive = find(name)
    if not drive:
        print("not a removable drive")
        return 1
    code, out = run(os.environ.get("WILLE_UDISKSCTL", "udisksctl"), "mount", "-b", f"/dev/{name}")
    print(out)
    return code


def eject(name):
    drive = find(name)
    if not drive:
        print("not a removable drive")
        return 1
    tool = os.environ.get("WILLE_UDISKSCTL", "udisksctl")
    for part in [d for d in drives() if d["disk"] == drive["disk"] and d["mounted"]]:
        code, out = run(tool, "unmount", "-b", f"/dev/{part['name']}")
        if code != 0:
            print(out or "could not unmount " + part["name"])  # in use: nothing is powered off
            return code
    code, out = run(tool, "power-off", "-b", f"/dev/{drive['disk']}")
    print(out or "ejected")
    return code


def main(argv):
    if len(argv) >= 2 and argv[1] == "list":
        print(json.dumps({"drives": drives()}))
        return 0
    if len(argv) == 3 and argv[1] == "mount":
        return mount(argv[2])
    if len(argv) == 3 and argv[1] == "eject":
        return eject(argv[2])
    print(__doc__.strip().splitlines()[0], file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
