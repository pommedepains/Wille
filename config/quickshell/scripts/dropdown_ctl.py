#!/usr/bin/env python3
"""The drop-down terminal: one kitty window kept on a Hyprland special workspace.

    dropdown_ctl.py toggle     slide it in or out; start it the first time
    dropdown_ctl.py status     "shown", "hidden" or "absent"
    dropdown_ctl.py watch      (started by toggle) hide it as soon as another window gets focus

The window has its own class (wille-dropdown), so the rest of the desktop treats it as any
other terminal. Hyprland's window rule sends it to the special workspace "dropdown"; this
script makes it a bar: across the screen, just under the Waybar (a 6 px gap, corners cut like every
window), a few lines high, enough
for one or two commands. It opens without the start panel (WILLE_DROPDOWN=1 tells the shell)
and with some transparency; clicking anywhere else hides it. Hyprland's workspace animation
does the sliding.

Environment, for tests: WILLE_HYPRCTL (the hyprctl program), WILLE_DROPDOWN_TERMINAL (the command
that opens the terminal), WILLE_DROPDOWN_WAIT (seconds to wait for the window, default 4),
WILLE_HYPR_SOCKET (Hyprland's event socket), WILLE_DROPDOWN_NOWATCH (do not start the watcher).
"""
from __future__ import annotations

import json
import os
import shlex
import socket
import subprocess
import sys
import time

CLASS = "wille-dropdown"
WORKSPACE = "dropdown"
INSET = 6               # gap to the screen edges and to the Waybar: the bar is a cut plate, not a strip
BAR_HEIGHT = 260        # layout pixels: a few lines, for one or two commands
MAX_SHARE = 0.4         # never more than this share of the screen under the bar
OPACITY = 0.92          # the normal terminal is solid; this one stays a little transparent
TERMINAL = (f"kitty --class {CLASS} -o background_opacity={OPACITY} -o window_padding_width=10"
            " -o tab_bar_style=hidden -o env=WILLE_DROPDOWN=1")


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
    """x, y, width, height in layout pixels: a plate across the screen, a little under the Waybar."""
    scale = float(monitor.get("scale") or 1) or 1.0
    width = int(monitor["width"] / scale)
    height = int(monitor["height"] / scale)
    reserved = monitor.get("reserved") or [0, 0, 0, 0]
    top = int(reserved[1]) if len(reserved) > 1 else 0
    return (int(monitor["x"]) + INSET, int(monitor["y"]) + top + INSET, width - 2 * INSET,
            int(min(BAR_HEIGHT, (height - top) * MAX_SHARE)))


def place(window: dict) -> None:
    monitor = target_monitor()
    if monitor is None:
        return
    x, y, width, height = geometry(monitor)
    selector = f"address:{window['address']}"
    hyprctl("dispatch", "resizewindowpixel", f"exact {width} {height},{selector}")
    hyprctl("dispatch", "movewindowpixel", f"exact {x} {y},{selector}")


def start() -> bool:
    command = os.environ.get("WILLE_DROPDOWN_TERMINAL") or TERMINAL
    try:
        subprocess.Popen(shlex.split(command), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError:
        return False
    return True


def pid_file() -> str:
    return os.path.join(os.environ.get("XDG_RUNTIME_DIR") or "/tmp", "wille-dropdown-watch.pid")


def watcher_running() -> bool:
    try:
        pid = int(open(pid_file(), encoding="utf-8").read().strip())
        os.kill(pid, 0)
    except (OSError, ValueError):
        return False
    return True


def start_watcher() -> None:
    if os.environ.get("WILLE_DROPDOWN_NOWATCH") or watcher_running():
        return
    try:
        subprocess.Popen([sys.executable, os.path.abspath(__file__), "watch"], stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError:
        pass


def event_socket() -> str:
    override = os.environ.get("WILLE_HYPR_SOCKET")
    if override:
        return override
    runtime = os.environ.get("XDG_RUNTIME_DIR") or ""
    signature = os.environ.get("HYPRLAND_INSTANCE_SIGNATURE") or ""
    return os.path.join(runtime, "hypr", signature, ".socket2.sock")


def watch() -> int:
    """Hide the drop-down when another window takes the focus (a click anywhere else).

    It first waits to see the drop-down itself get the focus, so the focus moving around while the
    workspace slides in is not taken for a click elsewhere. It stops after one hide, when the
    window closes, or if the drop-down never got the focus."""
    window = find_window()
    if window is None:
        return 1
    mine = str(window.get("address", "")).removeprefix("0x")
    try:
        with open(pid_file(), "w", encoding="utf-8") as handle:
            handle.write(str(os.getpid()))
    except OSError:
        pass
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        sock.connect(event_socket())
        sock.settimeout(0.5)
        armed = False
        deadline = time.monotonic() + float(os.environ.get("WILLE_DROPDOWN_ARM", "4"))
        buffer = b""
        while True:
            try:
                chunk = sock.recv(4096)
                if not chunk:
                    return 0
                buffer += chunk
            except socket.timeout:
                if not armed and time.monotonic() > deadline:
                    return 0
                continue
            *lines, buffer = buffer.split(b"\n")
            for raw in lines:
                name, _, data = raw.decode(errors="replace").partition(">>")
                if name == "closewindow" and data.removeprefix("0x") == mine:
                    return 0
                if name != "activewindowv2":
                    continue
                if data.removeprefix("0x") == mine:
                    armed = True
                elif armed:
                    if shown_special():
                        hyprctl("dispatch", "togglespecialworkspace", WORKSPACE)
                    return 0
    except OSError:
        return 1
    finally:
        sock.close()
        try:
            os.unlink(pid_file())
        except OSError:
            pass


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
            start_watcher()
        return 0
    showing = not shown_special()
    if showing:
        place(window)               # the screen may have changed since the last time
    hyprctl("dispatch", "togglespecialworkspace", WORKSPACE)
    if showing:
        start_watcher()
    return 0


def status() -> str:
    window = find_window()
    if window is None:
        return "absent"
    return "shown" if shown_special() else "hidden"


def main(argv: list[str]) -> int:
    if len(argv) == 2 and argv[1] == "toggle":
        return toggle()
    if len(argv) == 2 and argv[1] == "watch":
        return watch()
    if len(argv) == 2 and argv[1] == "status":
        print(status())
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
