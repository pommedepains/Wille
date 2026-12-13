#!/usr/bin/env python3
"""Minimized windows: put one away, bring one back, list what is put away.

    dock.py minimize [ADDRESS]    put the active window (or ADDRESS) away
    dock.py restore ADDRESS       bring it back to the workspace you are on, and focus it
    dock.py restore-last          bring back the window minimized most recently
    dock.py restore-all           bring every one back
    dock.py close ADDRESS         close a minimized window
    dock.py list                  JSON array of the tiles, in the order shown
    dock.py pin [ADDRESS]         keep the application of a window (default: the active one)
    dock.py pin-app DESKTOP_ID    keep an application by its desktop id
    dock.py unpin KEY             stop keeping it (KEY as in the list: pin:ID)
    dock.py pins                  JSON array of the kept applications
    dock.py activate KEY          restore, focus or start what a tile stands for
    dock.py move KEY STEP         move a tile STEP places along the strip (-1 or 1)

Hyprland has no minimize, so a minimized window is moved to the special workspace
"minimized", which is never shown. The taskbar (widgets/Dock.qml) lists that workspace.
The order of minimizing is kept in $XDG_STATE_HOME/wille/dock-order.json so that
"restore-last" and the taskbar agree. After each change the shell is told to redraw
(qs ipc call dock refresh), when it is running.

Kept (pinned) applications stay in the strip whether or not a window is minimized. They
live in $XDG_CONFIG_HOME/wille/dock-pinned.json, one entry per application, and are
matched to windows by window class. A kept application's tile is "away" while one of its
windows is minimized (a click restores it), "open" while a window is somewhere else (a
click focuses it) and "closed" otherwise (a click starts it). The order of the tiles is
kept in $XDG_STATE_HOME/wille/dock-layout.json.

Each move is asked of Hyprland as a Lua dispatcher first and checked in the window list;
if the window did not move, the older dispatcher name is tried. Standard library only.

Environment (for tests): HYPRCTL=path to use another hyprctl, QS=path to use another qs,
XDG_CONFIG_HOME, XDG_STATE_HOME, XDG_DATA_HOME, XDG_DATA_DIRS.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

WORKSPACE = "special:minimized"
ADDRESS = re.compile(r"^0x[0-9a-fA-F]+$")
SCRIPT_DIR = Path(__file__).resolve().parent


# ── Talking to Hyprland ──────────────────────────────────────────────────────
def hyprctl(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([os.environ.get("HYPRCTL", "hyprctl"), *args], text=True,
                          capture_output=True, check=False, timeout=5)


def hypr_json(*args: str):
    try:
        out = hyprctl("-j", *args)
        return json.loads(out.stdout) if out.returncode == 0 and out.stdout.strip() else None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def clients() -> list[dict]:
    data = hypr_json("clients")
    return [c for c in data if isinstance(c, dict)] if isinstance(data, list) else []


def find_client(address: str) -> dict | None:
    for client in clients():
        if str(client.get("address", "")).lower() == address.lower():
            return client
    return None


def in_dock(client: dict | None) -> bool:
    return bool(client) and str((client.get("workspace") or {}).get("name", "")) == WORKSPACE


def try_dispatch(attempts: list[str], done) -> bool:
    """Run each dispatcher in turn until DONE() says the window is where it should be."""
    for command in attempts:
        try:
            hyprctl("dispatch", command)
        except (OSError, subprocess.SubprocessError):
            continue
        for _ in range(4):
            if done():
                return True
            time.sleep(0.08)
    return done()


# ── The order of minimizing ──────────────────────────────────────────────────
def order_file() -> Path:
    state = os.environ.get("XDG_STATE_HOME") or str(Path.home() / ".local/state")
    return Path(state) / "wille" / "dock-order.json"


def load_order() -> list[str]:
    try:
        data = json.loads(order_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [a for a in data if isinstance(a, str)] if isinstance(data, list) else []


def save_order(order: list[str]) -> None:
    path = order_file()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(order, handle)
        os.replace(tmp, path)
    except OSError:
        pass


def app_name(window_class: str) -> str:
    """'org.mozilla.firefox' -> 'Firefox', 'kitty' -> 'Kitty'."""
    last = window_class.split(".")[-1] if window_class else ""
    return (last[:1].upper() + last[1:]) if last else "Window"


def minimized() -> list[dict]:
    """The windows in the dock, in the order they were put away."""
    present = {str(c["address"]).lower(): c for c in clients() if in_dock(c)}
    order = [a for a in load_order() if a.lower() in present]
    known = {a.lower() for a in order}
    order += [a for a in present if a not in known]       # moved there by other means
    if order != load_order():
        save_order(order)
    result = []
    for address in order:
        c = present[address.lower()]
        cls = str(c.get("class") or c.get("initialClass") or "")
        result.append({"address": c["address"], "class": cls, "app": app_name(cls),
                       "title": str(c.get("title") or ""), "pid": c.get("pid", 0)})
    return result


# ── Kept applications and the order of the tiles ─────────────────────────────
def pins_file() -> Path:
    config = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(config) / "wille" / "dock-pinned.json"


def layout_file() -> Path:
    state = os.environ.get("XDG_STATE_HOME") or str(Path.home() / ".local/state")
    return Path(state) / "wille" / "dock-layout.json"


def write_json(path: Path, data: object) -> bool:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=1)
        os.replace(tmp, path)
        return True
    except OSError:
        return False


def read_json(path: Path) -> object:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def clean_pin(raw: object) -> dict | None:
    """One kept application as the file may hold it, or None if it is not usable."""
    if not isinstance(raw, dict):
        return None
    classes = [str(c).lower() for c in raw.get("classes", []) if isinstance(c, str) and c.strip()]
    ident = raw.get("id") if isinstance(raw.get("id"), str) else ""
    cmd = [str(a) for a in raw.get("cmd", []) if isinstance(a, str)] if isinstance(raw.get("cmd"), list) else []
    if not classes or not (ident or cmd):
        return None
    name = raw.get("name") if isinstance(raw.get("name"), str) and raw["name"].strip() else app_name(classes[0])
    return {"id": ident, "name": name.strip(), "classes": classes, "cmd": cmd}


def pin_key(pin: dict) -> str:
    return "pin:" + (pin["id"] or pin["classes"][0])


def load_pins() -> list[dict]:
    data = read_json(pins_file())
    pins: list[dict] = []
    for raw in data if isinstance(data, list) else []:
        pin = clean_pin(raw)
        if pin and pin_key(pin) not in {pin_key(p) for p in pins}:
            pins.append(pin)
    return pins


def load_layout() -> list[str]:
    data = read_json(layout_file())
    return [k for k in data if isinstance(k, str)] if isinstance(data, list) else []


def save_layout(keys: list[str]) -> None:
    write_json(layout_file(), keys)


def recency(client: dict) -> int:
    """Hyprland's focus history: 0 is the window focused last."""
    value = client.get("focusHistoryID")
    return value if isinstance(value, int) else 1 << 30


def tiles() -> list[dict]:
    """What the strip shows, in order: the kept applications and the minimized windows.

    Every tile has a "key" (pin:ID or win:ADDRESS), a "kind" (pinned or window) and an
    "address" ("" for a kept application with no window). A kept application has a "state":
    away, open or closed. Minimized windows of a kept application are folded into its tile."""
    away = minimized()
    everything = clients()
    result: list[dict] = []
    folded: set[str] = set()
    for pin in load_pins():
        wanted = set(pin["classes"])
        mine = [w for w in away if w["class"].lower() in wanted]
        folded.update(w["address"] for w in mine)
        tile = {"kind": "pinned", "key": pin_key(pin), "id": pin["id"], "class": pin["classes"][0],
                "app": pin["name"], "title": "", "pid": 0, "address": "", "state": "closed", "count": 0}
        if mine:
            first = mine[0]
            tile.update(address=first["address"], title=first["title"], pid=first["pid"],
                        state="away", count=len(mine))
        else:
            open_now = [c for c in everything if not in_dock(c)
                        and str(c.get("class") or c.get("initialClass") or "").lower() in wanted]
            open_now.sort(key=recency)
            if open_now:
                tile.update(address=str(open_now[0]["address"]), title=str(open_now[0].get("title") or ""),
                            pid=open_now[0].get("pid", 0), state="open", count=len(open_now))
        result.append(tile)
    for window in away:
        if window["address"] not in folded:
            result.append(dict(window, kind="window", key="win:" + window["address"]))
    layout = load_layout()
    rank = {key: i for i, key in enumerate(layout)}
    result.sort(key=lambda t: rank.get(t["key"], len(rank)))     # stable: new tiles keep their order
    present = {t["key"] for t in result}
    if any(key not in present for key in layout):
        # A tile that is gone takes its place with it: when it comes back it goes last.
        save_layout([key for key in layout if key in present])
    return result


# ── Telling the shell ────────────────────────────────────────────────────────
def tell_shell(*call: str) -> None:
    try:
        subprocess.run([os.environ.get("QS", "qs"), "ipc", "call", "dock", *call], check=False,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3)
    except (OSError, subprocess.SubprocessError):
        pass


def log_event(level: str, message: str) -> None:
    script = SCRIPT_DIR / "wille-log.sh"
    if script.is_file():
        try:
            subprocess.run([str(script), level, "DOCK", message], check=False,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
        except (OSError, subprocess.SubprocessError):
            pass


# ── Actions ──────────────────────────────────────────────────────────────────
def lua_move(address: str, workspace: str, follow: bool) -> str:
    return ('hl.dsp.window.move({ workspace = "%s", follow = %s, window = "address:%s" })'
            % (workspace, "true" if follow else "false", address))


def minimize(address: str | None) -> int:
    if not address:
        active = hypr_json("activewindow")
        address = str((active or {}).get("address", "")) if isinstance(active, dict) else ""
    if not ADDRESS.match(address or ""):
        print("no active window to minimize", file=sys.stderr)
        return 1
    client = find_client(address)
    if client is None:
        print(f"no window {address}", file=sys.stderr)
        return 1
    if in_dock(client):
        return 0
    moved = try_dispatch(
        [lua_move(address, WORKSPACE, False), f"movetoworkspacesilent {WORKSPACE},address:{address}"],
        lambda: in_dock(find_client(address)))
    if not moved:
        log_event("PRIORITY", f"could not minimize {address} ({client.get('class', '?')})")
        print("Hyprland did not move the window", file=sys.stderr)
        return 1
    order = [a for a in load_order() if a.lower() != address.lower()] + [address]
    save_order(order)
    log_event("ROUTINE", f"minimized {client.get('class', '?')}")
    tell_shell("peek")
    return 0


def current_workspace() -> str:
    active = hypr_json("activeworkspace")
    if isinstance(active, dict) and isinstance(active.get("id"), int) and active["id"] > 0:
        return str(active["id"])
    return "1"


def restore(address: str, quiet: bool = False) -> int:
    if not ADDRESS.match(address or ""):
        print("not a window address", file=sys.stderr)
        return 2
    client = find_client(address)
    if client is None:
        save_order([a for a in load_order() if a.lower() != address.lower()])
        if not quiet:
            tell_shell("refresh")
        return 1
    workspace = current_workspace()
    if in_dock(client):
        moved = try_dispatch(
            [lua_move(address, workspace, True), f"movetoworkspace {workspace},address:{address}"],
            lambda: not in_dock(find_client(address)))
        if not moved:
            log_event("PRIORITY", f"could not restore {address} ({client.get('class', '?')})")
            print("Hyprland did not move the window", file=sys.stderr)
            return 1
    save_order([a for a in load_order() if a.lower() != address.lower()])
    if not quiet:
        def focused() -> bool:
            active = hypr_json("activewindow")
            return isinstance(active, dict) and str(active.get("address", "")).lower() == address.lower()
        try_dispatch([f'hl.dsp.focus({{ window = "address:{address}" }})', f"focuswindow address:{address}"],
                     focused)
        log_event("ROUTINE", f"restored {client.get('class', '?')}")
        tell_shell("refresh")
    return 0


def restore_last() -> int:
    items = minimized()
    if not items:
        return 1
    return restore(items[-1]["address"])


def restore_all() -> int:
    items = minimized()
    status = 0
    for item in items:
        status |= restore(item["address"], quiet=True)
    if items:
        log_event("ROUTINE", f"restored {len(items)} windows")
        tell_shell("refresh")
    return status


def close(address: str) -> int:
    if not ADDRESS.match(address or ""):
        print("not a window address", file=sys.stderr)
        return 2
    client = find_client(address)
    if not in_dock(client):
        return 1
    try_dispatch([f'hl.dsp.window.close({{ window = "address:{address}" }})', f"closewindow address:{address}"],
                 lambda: find_client(address) is None)
    save_order([a for a in load_order() if a.lower() != address.lower()])
    tell_shell("refresh")
    return 0


def desktop_entry_for(window_class: str) -> tuple[str, str, str] | None:
    """(desktop id, name, StartupWMClass) of the application that owns windows of this class."""
    sys.path.insert(0, str(SCRIPT_DIR))
    import apps                      # the SUPER menu's reader of .desktop files; standard library only
    want = window_class.lower()
    locales = apps.locale_keys()
    for base in apps.data_dirs():
        for path in sorted(base.rglob("*.desktop")):
            ident = apps.desktop_id(base, path)
            entry = apps.read_entry(path)
            if not entry or entry.get("Type", "Application") != "Application":
                continue
            wm = entry.get("StartupWMClass", "").lower()
            if want in (wm, ident.lower()) or ident.lower().endswith("." + want):
                return ident, apps.localized(entry, "Name", locales) or app_name(window_class), wm
    return None


def command_of(pid: object) -> list[str]:
    """The command line of a running process: what to run when no .desktop file is found."""
    if not isinstance(pid, int) or pid <= 1:
        return []
    try:
        raw = Path(f"/proc/{pid}/cmdline").read_bytes()
    except OSError:
        return []
    return [part.decode("utf-8", "replace") for part in raw.split(b"\0") if part][:32]


def keys_now() -> list[str]:
    return [t["key"] for t in tiles()]


def add_pin(pin: dict, replaces: str = "") -> int:
    before = keys_now()
    pins = load_pins()
    if pin_key(pin) in {pin_key(p) for p in pins} or any(set(p["classes"]) & set(pin["classes"]) for p in pins):
        return 0
    pins.append(pin)
    if not write_json(pins_file(), pins):
        print("could not save the kept applications", file=sys.stderr)
        log_event("PRIORITY", f"could not save {pins_file()}")
        return 1
    # The new tile takes the place of the window tile it came from.
    after = keys_now()
    new_key = pin_key(pin)
    layout = [new_key if k == replaces else k for k in before if k in after or k == replaces]
    layout += [k for k in after if k not in layout]
    save_layout(layout)
    log_event("ROUTINE", f"kept {pin['name']} in the taskbar")
    tell_shell("refresh")
    return 0


def pin_window(address: str | None) -> int:
    if not address:
        active = hypr_json("activewindow")
        address = str((active or {}).get("address", "")) if isinstance(active, dict) else ""
    if not ADDRESS.match(address or ""):
        print("no window to keep", file=sys.stderr)
        return 1
    client = find_client(address)
    if client is None:
        print(f"no window {address}", file=sys.stderr)
        return 1
    cls = str(client.get("class") or client.get("initialClass") or "")
    if not cls:
        print("this window has no class, so it cannot be recognised later", file=sys.stderr)
        return 1
    found = desktop_entry_for(cls)
    classes = [cls.lower()] + ([found[2]] if found and found[2] and found[2] != cls.lower() else [])
    if found:
        pin = {"id": found[0], "name": found[1], "classes": classes, "cmd": []}
    else:
        cmd = command_of(client.get("pid"))
        if not cmd:
            print(f"no application file and no command found for {cls}", file=sys.stderr)
            log_event("PRIORITY", f"could not keep {cls}: no .desktop file, no command line")
            return 1
        pin = {"id": "", "name": app_name(cls), "classes": classes, "cmd": cmd}
    return add_pin(pin, "win:" + str(client["address"]))


def pin_app(ident: str) -> int:
    sys.path.insert(0, str(SCRIPT_DIR))
    import apps
    found = apps.find_entry(ident)
    if not found:
        print(f"no application named {ident}", file=sys.stderr)
        return 1
    entry, _ = found
    wm = entry.get("StartupWMClass", "").lower()
    classes = [ident.lower()] + ([wm] if wm and wm != ident.lower() else [])
    return add_pin({"id": ident, "name": apps.localized(entry, "Name", apps.locale_keys()) or ident,
                    "classes": classes, "cmd": []})


def unpin(key: str) -> int:
    ident = key[4:] if key.startswith("pin:") else key
    pins = load_pins()
    target = next((p for p in pins if pin_key(p) == "pin:" + ident or p["classes"][0] == ident.lower()), None)
    if target is None:
        return 1
    before = keys_now()
    write_json(pins_file(), [p for p in pins if p is not target])
    after = keys_now()
    # A window of that application that is minimized stays, as a plain tile, where it was.
    gone = pin_key(target)
    wanted = set(target["classes"])
    window_key = next((t["key"] for t in tiles() if t["kind"] == "window" and t["class"].lower() in wanted), "")
    layout = []
    for k in before:
        if k == gone:
            if window_key:
                layout.append(window_key)
        elif k in after:
            layout.append(k)
    layout += [k for k in after if k not in layout]
    save_layout(layout)
    log_event("ROUTINE", f"{target['name']} is no longer kept in the taskbar")
    tell_shell("refresh")
    return 0


def start(pin: dict) -> int:
    if pin["id"]:
        sys.path.insert(0, str(SCRIPT_DIR))
        import apps
        return apps.launch(pin["id"])
    try:
        subprocess.Popen(pin["cmd"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True, close_fds=True)
    except OSError as error:
        log_event("PRIORITY", f"could not start {pin['name']}: {error.strerror or error}")
        print(error, file=sys.stderr)
        return 1
    return 0


def focus(address: str) -> int:
    def focused() -> bool:
        active = hypr_json("activewindow")
        return isinstance(active, dict) and str(active.get("address", "")).lower() == address.lower()
    try_dispatch([f'hl.dsp.focus({{ window = "address:{address}" }})', f"focuswindow address:{address}"], focused)
    return 0 if focused() else 1


def activate(key: str) -> int:
    if key.startswith("win:"):
        return restore(key[4:])
    tile = next((t for t in tiles() if t["key"] == key), None)
    if tile is None:
        return 1
    if tile["state"] == "away":
        return restore(tile["address"])
    if tile["state"] == "open":
        status = focus(tile["address"])
        tell_shell("refresh")
        return status
    pin = next((p for p in load_pins() if pin_key(p) == key), None)
    if pin is None:
        return 1
    log_event("ROUTINE", f"started {pin['name']} from the taskbar")
    status = start(pin)
    tell_shell("refresh")
    return status


def move(key: str, step: int) -> int:
    keys = keys_now()
    if key not in keys:
        return 1
    i = keys.index(key)
    j = max(0, min(len(keys) - 1, i + step))
    if j != i:
        keys.insert(j, keys.pop(i))
    save_layout(keys)
    tell_shell("refresh")
    return 0


def main(argv: list[str]) -> int:
    mode = argv[1] if len(argv) > 1 else "list"
    arg = argv[2] if len(argv) > 2 else ""
    if mode == "list":
        json.dump(tiles(), sys.stdout, ensure_ascii=False, separators=(",", ":"))
        sys.stdout.write("\n")
        return 0
    if mode == "pins":
        json.dump(load_pins(), sys.stdout, ensure_ascii=False, separators=(",", ":"))
        sys.stdout.write("\n")
        return 0
    if mode == "pin":
        return pin_window(arg or None)
    if mode == "pin-app" and arg:
        return pin_app(arg)
    if mode == "unpin" and arg:
        return unpin(arg)
    if mode == "activate" and arg:
        return activate(arg)
    if mode == "move" and arg and len(argv) > 3 and re.fullmatch(r"-?\d{1,3}", argv[3]):
        return move(arg, int(argv[3]))
    if mode == "minimize":
        return minimize(arg or None)
    if mode == "restore" and arg:
        return restore(arg)
    if mode == "restore-last":
        return restore_last()
    if mode == "restore-all":
        return restore_all()
    if mode == "close" and arg:
        return close(arg)
    print("usage: dock.py [list | minimize [ADDRESS] | restore ADDRESS | restore-last | restore-all | close ADDRESS"
          " | pin [ADDRESS] | pin-app ID | unpin KEY | pins | activate KEY | move KEY STEP]", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
