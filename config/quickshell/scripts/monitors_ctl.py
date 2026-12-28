#!/usr/bin/env python3
"""Screens: resolution, scale and place of each monitor, from the Control Center.

  monitors_ctl.py list                    JSON: every screen, what it is now and what it can be
  monitors_ctl.py cycle NAME FIELD        mode | scale | position: the next choice, applied now
  monitors_ctl.py keep                    the change is good: stop waiting
  monitors_ctl.py revert                  put the screens back as they were before the change
  monitors_ctl.py watchdog                (started by cycle) put them back if nobody said keep

The choices live in ~/.config/wille/monitors.conf, one "name|mode|position|scale" per line;
hyprland.lua reads it, so they hold after a login. A change is applied by reloading Hyprland and
is taken back by itself after WATCHDOG seconds unless it was kept: a mode a screen can not show
never leaves you with a black screen.

Environment (tests): WILLE_HYPRCTL=program  WILLE_MONITORS_WATCHDOG=seconds (0: none)
                     WILLE_SETTINGS_SH=program (the settings script)
"""

import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

SCALES = ["1", "1.25", "1.5", "1.75", "2"]
FIELDS = ("mode", "scale", "position")
NAME = re.compile(r"[\w\-:.]+\Z")
MODE = re.compile(r"\d+x\d+@\d+(\.\d+)?Hz\Z")
WATCHDOG_SECONDS = 15


def config_dir():
    home = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.environ.get("HOME", ""), ".config")
    return Path(home) / "wille"


def conf_path():
    return config_dir() / "monitors.conf"


def pending_path():
    return config_dir() / "monitors.conf.previous"


def hyprctl(*args):
    program = os.environ.get("WILLE_HYPRCTL", "hyprctl")
    try:
        result = subprocess.run([program, *args], capture_output=True, text=True, timeout=8)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout if result.returncode == 0 else None


def live_monitors():
    out = hyprctl("monitors", "-j")
    try:
        data = json.loads(out) if out else []
    except ValueError:
        return []
    return [m for m in data if isinstance(m, dict) and NAME.match(str(m.get("name", "")))]


def read_conf():
    """name -> {mode, position, scale}, only the well-formed lines."""
    saved = {}
    try:
        lines = conf_path().read_text(encoding="utf-8").splitlines()
    except OSError:
        return saved
    for line in lines:
        parts = line.split("|")
        if len(parts) == 4 and NAME.match(parts[0]) and re.fullmatch(r"[\w.@,]+", parts[1]) \
                and re.fullmatch(r"[\w\-]+", parts[2]) and re.fullmatch(r"[\d.]+", parts[3]):
            saved[parts[0]] = {"mode": parts[1], "position": parts[2], "scale": parts[3]}
    return saved


def write_atomic(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".monitors.")
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(text)
    os.replace(tmp, path)


def write_conf(saved):
    text = "".join(f"{name}|{c['mode']}|{c['position']}|{c['scale']}\n" for name, c in saved.items())
    write_atomic(conf_path(), text)


def mode_text(m):
    return f"{m['width']}x{m['height']}@{float(m['refreshRate']):.2f}Hz"


def mode_label(mode):
    match = re.match(r"(\d+x\d+)@(\d+(?:\.\d+)?)Hz", mode)
    if not match:
        return mode
    return f"{match.group(1)} {round(float(match.group(2)))} HZ"


def mode_choices(m):
    """One mode per resolution, the fastest, the largest resolution first."""
    best = {}
    for text in m.get("availableModes", []) or []:
        match = re.match(r"(\d+)x(\d+)@(\d+(?:\.\d+)?)Hz\Z", str(text))
        if not match:
            continue
        w, h, hz = int(match.group(1)), int(match.group(2)), float(match.group(3))
        if (w, h) not in best or hz > best[(w, h)][0]:
            best[(w, h)] = (hz, f"{w}x{h}@{hz:.2f}Hz")
    ordered = sorted(best, key=lambda wh: -wh[0] * wh[1])
    return [best[wh][1] for wh in ordered]


def logical_size(m):
    scale = float(m.get("scale") or 1) or 1
    return round(m["width"] / scale), round(m["height"] / scale)


def position_choices(m, others):
    """(label, value) pairs: automatic, then beside the first other screen."""
    choices = [("AUTO", "auto")]
    if others:
        o = others[0]
        ow, oh = logical_size(o)
        mw, mh = logical_size(m)
        ox, oy = int(o.get("x", 0)), int(o.get("y", 0))
        choices += [
            (f"RIGHT OF {o['name']}", f"{ox + ow}x{oy}"),
            (f"LEFT OF {o['name']}", f"{ox - mw}x{oy}"),
            (f"ABOVE {o['name']}", f"{ox}x{oy - mh}"),
            (f"BELOW {o['name']}", f"{ox}x{oy + oh}"),
        ]
    return choices


def describe(m, others, saved):
    mine = saved.get(m["name"], {})
    here = f"{int(m.get('x', 0))}x{int(m.get('y', 0))}"
    positions = position_choices(m, others)
    label = next((l for l, v in positions if v == here), here.replace("x", ","))
    if mine.get("position") == "auto" and len(positions) > 0:
        label = "AUTO"
    return {
        "name": m["name"],
        "description": str(m.get("description", "")),
        "mode": mode_text(m), "modeLabel": mode_label(mode_text(m)),
        "scale": str(float(m.get("scale") or 1)).rstrip("0").rstrip("."),
        "positionLabel": label,
        "modes": len(mode_choices(m)),
    }


def cmd_list():
    monitors = live_monitors()
    saved = read_conf()
    out = []
    for m in monitors:
        others = [o for o in monitors if o["name"] != m["name"]]
        out.append(describe(m, others, saved))
    print(json.dumps({"monitors": out, "pending": pending_path().exists()}))


def choose_next(options, current):
    if not options:
        return None
    try:
        return options[(options.index(current) + 1) % len(options)]
    except ValueError:
        return options[0]


def choose_manual_layout():
    """A choice made here only counts when the setting Screen layout is MANUAL (BEST ignores the
    file), so making one switches it. The settings script reloads Hyprland itself."""
    program = os.environ.get("WILLE_SETTINGS_SH") or str(Path(__file__).resolve().parent.parent / "wille-settings.sh")
    try:
        current = subprocess.run([program, "--get", "screens"], capture_output=True, text=True, timeout=8).stdout.strip()
        if current != "manual":
            subprocess.run([program, "--set", "screens", "manual"], capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.TimeoutExpired):
        pass


def cmd_cycle(name, field):
    if field not in FIELDS or not NAME.match(name):
        print("usage: monitors_ctl.py cycle NAME mode|scale|position", file=sys.stderr)
        return 2
    monitors = live_monitors()
    target = next((m for m in monitors if m["name"] == name), None)
    if target is None:
        print(f"no screen named {name}", file=sys.stderr)
        return 1
    others = [o for o in monitors if o["name"] != name]
    saved = read_conf()
    # Every screen is written down as it is now, so a reload changes only this choice.
    for m in monitors:
        saved.setdefault(m["name"], {
            "mode": mode_text(m),
            "position": f"{int(m.get('x', 0))}x{int(m.get('y', 0))}",
            "scale": str(float(m.get("scale") or 1)).rstrip("0").rstrip("."),
        })
    mine = saved[name]
    if field == "mode":
        mine["mode"] = choose_next(mode_choices(target), mine["mode"]) or mine["mode"]
    elif field == "scale":
        mine["scale"] = choose_next(SCALES, mine["scale"]) or mine["scale"]
    else:
        values = [v for _, v in position_choices(target, others)]
        mine["position"] = choose_next(values, mine["position"]) or mine["position"]
    if not pending_path().exists():
        # What to go back to: the file as it was, or nothing (an empty marker).
        try:
            before = conf_path().read_text(encoding="utf-8")
        except OSError:
            before = ""
        write_atomic(pending_path(), before)
    os.utime(pending_path())        # each change restarts the wait
    write_conf(saved)
    choose_manual_layout()
    hyprctl("reload")
    seconds = int(os.environ.get("WILLE_MONITORS_WATCHDOG", WATCHDOG_SECONDS))
    if seconds > 0:
        subprocess.Popen([sys.executable, os.path.abspath(__file__), "watchdog"],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)
    print(f"{name} {field} {mine[field]}")
    return 0


def cmd_keep():
    try:
        pending_path().unlink()
    except OSError:
        pass
    return 0


def cmd_revert():
    try:
        before = pending_path().read_text(encoding="utf-8")
    except OSError:
        return 0
    if before.strip():
        write_atomic(conf_path(), before)
    else:
        try:
            conf_path().unlink()
        except OSError:
            pass
    pending_path().unlink()
    hyprctl("reload")
    return 0


def cmd_watchdog():
    seconds = int(os.environ.get("WILLE_MONITORS_WATCHDOG", WATCHDOG_SECONDS))
    while pending_path().exists():
        try:
            left = seconds - (time.time() - pending_path().stat().st_mtime)
        except OSError:
            break
        if left <= 0.2:
            cmd_revert()
            break
        time.sleep(left)
    return 0


def main(argv):
    command = argv[1] if len(argv) > 1 else ""
    if command == "list":
        cmd_list()
        return 0
    if command == "cycle" and len(argv) == 4:
        return cmd_cycle(argv[2], argv[3])
    if command == "keep":
        return cmd_keep()
    if command == "revert":
        return cmd_revert()
    if command == "watchdog":
        return cmd_watchdog()
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
