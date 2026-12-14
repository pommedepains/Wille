#!/usr/bin/env python3
"""The drop-down terminal: one kitty window kept on a Hyprland special workspace.

    dropdown_ctl.py toggle     slide it in or out; start it the first time
    dropdown_ctl.py status     "shown", "hidden" or "absent"

The window has its own class (wille-dropdown), so the rest of the desktop treats it as any
other terminal. Hyprland's window rule sends it to the special workspace "dropdown"; this
script gives it the width of the screen and 45 % of its height under the bar. Hyprland's
workspace animation does the sliding.

Environment, for tests: WILLE_HYPRCTL (the hyprctl program), WILLE_DROPDOWN_TERMINAL (the command
that opens the terminal), WILLE_DROPDOWN_WAIT (seconds to wait for the window, default 4).
"""
from __future__ import annotations

import json
import os
import shlex
import subprocess
import sys
import time

CLASS = "wille-dropdown"
WORKSPACE = "dropdown"
HEIGHT = 0.45


def hyprctl(*args: str) -> str:
    program = os.environ.get("WILLE_HYPRCTL", "hyprctl")
    try:
        done = subprocess.run([program, *args], capture_output=True, text=True, timeout=5, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return done.stdout


def hyprctl_json(*args: str):
    text = hyprctl("-j", *args)
    try:
        return json.loads(text)
    except ValueError:
        return None


def find_window() -> dict | None:
    clients = hyprctl_json("clients")
    if not isinstance(clients, list):
        return None
    for client in clients:
        if client.get("class") == CLASS:
            return client
    return None


def shown_special() -> bool:
    """True when the special workspace is on a screen right now."""
    monitors = hyprctl_json("monitors")
    if not isinstance(monitors, list):
        return False
    return any((m.get("specialWorkspace") or {}).get("name") == f"special:{WORKSPACE}" for m in monitors)


def target_monitor() -> dict | None:
    monitors = hyprctl_json("monitors")
    if not isinstance(monitors, list) or not monitors:
        return None
    focused = [m for m in monitors if m.get("focused")]
    return (focused or monitors)[0]


def geometry(monitor: dict) -> tuple[int, int, int, int]:
    """x, y, width, height in layout pixels: the width of the screen, under the bar."""
    scale = float(monitor.get("scale") or 1) or 1.0
    width = int(monitor["width"] / scale)
    height = int(monitor["height"] / scale)
    reserved = monitor.get("reserved") or [0, 0, 0, 0]
    top = int(reserved[1]) if len(reserved) > 1 else 0
    return int(monitor["x"]), int(monitor["y"]) + top, width, int((height - top) * HEIGHT)


def place(window: dict) -> None:
    monitor = target_monitor()
    if monitor is None:
        return
    x, y, width, height = geometry(monitor)
    selector = f"address:{window['address']}"
    hyprctl("dispatch", "resizewindowpixel", f"exact {width} {height},{selector}")
    hyprctl("dispatch", "movewindowpixel", f"exact {x} {y},{selector}")


def start() -> bool:
    command = os.environ.get("WILLE_DROPDOWN_TERMINAL") or f"kitty --class {CLASS}"
    try:
        subprocess.Popen(shlex.split(command), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError:
        return False
    return True


def toggle() -> int:
    window = find_window()
    if window is None:
        if not start():
            print("dropdown_ctl: could not start the terminal", file=sys.stderr)
            return 1
        deadline = time.monotonic() + float(os.environ.get("WILLE_DROPDOWN_WAIT", "4"))
        while window is None and time.monotonic() < deadline:
            time.sleep(0.1)
            window = find_window()
        if window is not None:
            place(window)           # the window rule has already put it on the special workspace
        return 0
    if not shown_special():
        place(window)               # the screen may have changed since the last time
    hyprctl("dispatch", "togglespecialworkspace", WORKSPACE)
    return 0


def status() -> str:
    window = find_window()
    if window is None:
        return "absent"
    return "shown" if shown_special() else "hidden"


def main(argv: list[str]) -> int:
    if len(argv) == 2 and argv[1] == "toggle":
        return toggle()
    if len(argv) == 2 and argv[1] == "status":
        print(status())
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
