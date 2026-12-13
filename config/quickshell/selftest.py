#!/usr/bin/env python3
"""Wille self check: does this desktop really work, on this computer.

    python3 ~/.config/quickshell/selftest.py [--deep] [--only NAME,NAME] [--list]

Runs one test per area and prints a report you can copy as it is:

    [ OK ] name     what was found
    [WARN] name     works, but look at it
    [ KO ] name     does not work
    [SKIP] name     could not be tested here, and why

Areas: tools, session, shell, speed, bar, cursor, settings, shortcuts, dock, bluetooth,
idle, load, logbook. "speed" opens and closes the settings menu, the Control Center and
the power menu once each and times it: more than one second is a failure (with Panel loading
set to ON DEMAND the first call also builds the panel, so it shows the real cost of that choice). "--deep" also minimizes the active window and restores it,
to prove the taskbar round trip; it moves one of your windows for a moment.

The report is also written to $XDG_STATE_HOME/wille/selftest.txt. Exit status 1 when any
test fails. Nothing is changed, apart from what --deep and "speed" show and hide.
Standard library only.

Environment (tests): HYPRCTL=program, QS=program, WILLE_SELFTEST_SLOW_MS=number.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
HYPRCTL = os.environ.get("HYPRCTL", "hyprctl")
QS = os.environ.get("QS", "qs")
SLOW_MS = int(os.environ.get("WILLE_SELFTEST_SLOW_MS", "1000"))
RESULTS: list[tuple[str, str, str]] = []

MODS = {"SHIFT": 1, "CTRL": 4, "CONTROL": 4, "ALT": 8, "SUPER": 64, "MOD4": 64, "META": 64}


def say(status: str, name: str, detail: str = "") -> None:
    RESULTS.append((status, name, detail))


def run(command: list[str], timeout: float = 10, stdin: str | None = None) -> subprocess.CompletedProcess[str] | None:
    try:
        return subprocess.run(command, input=stdin, stdin=None if stdin is not None else subprocess.DEVNULL,
                              capture_output=True, text=True, timeout=timeout, check=False)
    except (OSError, subprocess.SubprocessError):
        return None


def state_dir() -> Path:
    base = os.environ.get("XDG_STATE_HOME") or str(Path.home() / ".local/state")
    return Path(base) / "wille"


def pid_of(name: str) -> int | None:
    done = run(["pgrep", "-u", str(os.getuid()), "-x", name], 5)
    if done and done.returncode == 0 and done.stdout.split():
        return int(done.stdout.split()[0])
    return None


def settings(*args: str) -> subprocess.CompletedProcess[str] | None:
    return run([str(HERE / "wille-settings.sh"), *args], 15)


def setting_rows() -> dict[str, list[str]]:
    done = settings("--list")
    rows: dict[str, list[str]] = {}
    for line in (done.stdout if done else "").splitlines():
        fields = line.split("\t")
        if len(fields) >= 7:
            rows[fields[0]] = fields
    return rows


# ── Tests ────────────────────────────────────────────────────────────────

def check_tools() -> None:
    needed = ["python3", HYPRCTL, QS, "waybar"]
    optional = ["hypridle", "busctl", "bluetoothctl", "pactl", "nmcli", "kitty"]
    missing = [n for n in needed if shutil.which(n) is None]
    absent = [n for n in optional if shutil.which(n) is None]
    if missing:
        say("KO", "tools", "missing: " + ", ".join(missing))
    elif absent:
        say("WARN", "tools", "optional programs missing: " + ", ".join(absent))
    else:
        say("OK", "tools", "all programs found")


def check_session() -> None:
    if not os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"):
        say("SKIP", "session", "not run from inside Hyprland (no HYPRLAND_INSTANCE_SIGNATURE)")
        return
    done = run([HYPRCTL, "version", "-j"])
    try:
        info = json.loads(done.stdout) if done else {}
    except ValueError:
        info = {}
    tag = info.get("tag") or info.get("version")
    if tag:
        say("OK", "session", f"Hyprland {tag}")
    else:
        say("KO", "session", "hyprctl does not answer")


def check_shell() -> None:
    pid = pid_of("quickshell")
    if pid is None:
        say("KO", "shell", "Quickshell is not running")
        return
    done = run([QS, "ipc", "show"])
    text = done.stdout if done and done.returncode == 0 else ""
    wanted = ["settings", "ctrl", "power", "dock"]
    absent = [t for t in wanted if f"target {t}" not in text]
    if not text:
        say("KO", "shell", "Quickshell runs (pid %d) but does not answer on IPC" % pid)
    elif absent:
        say("KO", "shell", "IPC targets missing: " + ", ".join(absent))
    else:
        say("OK", "shell", f"Quickshell pid {pid}, IPC answers")


def timed(command: list[str]) -> float | None:
    start = time.monotonic()
    done = run(command, 15)
    if done is None or done.returncode != 0:
        return None
    return (time.monotonic() - start) * 1000


def check_speed() -> None:
    if pid_of("quickshell") is None:
        say("SKIP", "speed", "Quickshell is not running")
        return
    slow, report = [], []
    for target in ("settings", "ctrl", "power"):
        opened = timed([QS, "ipc", "call", target, "show"])
        time.sleep(0.5)
        run([QS, "ipc", "call", target, "hide"])
        time.sleep(0.4)
        if opened is None:
            say("KO", "speed", f"{target}: the call failed")
            return
        report.append(f"{target} {opened:.0f} ms")
        if opened > SLOW_MS:
            slow.append(target)
    if slow:
        say("KO", "speed", f"over {SLOW_MS} ms: {', '.join(slow)} ({'; '.join(report)})")
    else:
        say("OK", "speed", "first open: " + "; ".join(report))


def check_bar() -> None:
    script = HERE / "scripts/wille-title.sh"
    done = run([str(script)])
    try:
        text = json.loads(done.stdout)["text"] if done else None
    except (ValueError, KeyError):
        text = None
    if text is None:
        say("KO", "bar", "wille-title.sh does not print the JSON Waybar needs")
        return
    if pid_of("waybar") is None:
        say("KO", "bar", "Waybar is not running")
        return
    say("OK", "bar", f"Waybar runs, title is \"{text}\"")


def check_cursor() -> None:
    done = run([str(HERE / "scripts/wille-cursor.sh"), "--print"])
    words = done.stdout.split() if done else []
    if not words:
        say("KO", "cursor", "wille-cursor.sh gives nothing")
        return
    if len(words) == 1:
        say("OK", "cursor", f"system cursor kept (size {words[0]})")
        return
    theme = " ".join(words[:-1])
    listing = run([str(HERE / "scripts/wille-cursor.sh"), "--list"])
    if theme not in (listing.stdout.split("\n") if listing else []):
        say("KO", "cursor", f"theme \"{theme}\" is not installed (run install.sh, or choose another)")
        return
    pid = pid_of("Hyprland")
    seen = ""
    if pid:
        try:
            env = Path(f"/proc/{pid}/environ").read_bytes().split(b"\0")
            seen = next((e.decode().split("=", 1)[1] for e in env if e.startswith(b"XCURSOR_THEME=")), "")
        except OSError:
            seen = ""
    if pid and seen and seen != theme:
        say("WARN", "cursor", f"settings say \"{theme}\", Hyprland started with \"{seen}\": log out and in")
    else:
        say("OK", "cursor", f"theme \"{theme}\", size {words[-1]}")


def check_settings() -> None:
    rows = setting_rows()
    path = settings("--path")
    where = path.stdout.strip() if path else "?"
    if len(rows) < 20:
        say("KO", "settings", f"the menu list has {len(rows)} rows, expected 20 or more")
    elif not Path(where).exists():
        say("WARN", "settings", f"{where} does not exist yet (created at the first change)")
    else:
        say("OK", "settings", f"{len(rows)} settings, file {where}")


def combo(value: str) -> tuple[int, str] | None:
    parts = [p.strip() for p in value.split("+")]
    if not parts or not parts[-1]:
        return None
    mask = 0
    for word in parts[:-1]:
        if word.upper() not in MODS:
            return None
        mask |= MODS[word.upper()]
    return mask, parts[-1].lower()


def check_shortcuts() -> None:
    rows = {k: v for k, v in setting_rows().items() if k.startswith("bind-")}
    if not rows:
        say("KO", "shortcuts", "no shortcut settings found")
        return
    configured = {k: v[4] for k, v in rows.items()}
    seen: dict[str, list[str]] = {}
    for name, value in configured.items():
        seen.setdefault(value.upper().replace(" ", ""), []).append(name)
    twice = [", ".join(names) for names in seen.values() if len(names) > 1]
    if twice:
        say("WARN", "shortcuts", "the same keys for two actions: " + " | ".join(twice))
    if not os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"):
        say("SKIP", "shortcuts", "cannot compare with Hyprland outside a session")
        return
    submap = run([HYPRCTL, "submap"])
    if submap and submap.stdout.strip() == "capture":
        say("KO", "shortcuts", "all shortcuts are off (the capture submap is stuck): run scripts/wille-capture.sh --stop")
        return
    done = run([HYPRCTL, "-j", "binds"])
    try:
        binds = json.loads(done.stdout) if done else []
    except ValueError:
        binds = []
    have = {(b.get("modmask"), str(b.get("key", "")).lower()) for b in binds if isinstance(b, dict)}
    absent = []
    for name, value in sorted(configured.items()):
        parsed = combo(value)
        if parsed is None or parsed not in have:
            absent.append(f"{name} ({value})")
    if absent:
        say("KO", "shortcuts", "not bound in Hyprland: " + ", ".join(absent) + " (reload: hyprctl reload)")
    elif not twice:
        say("OK", "shortcuts", f"{len(configured)} shortcuts are bound as configured")


def window_addresses() -> set[str]:
    done = run([HYPRCTL, "-j", "clients"])
    try:
        return {c["address"] for c in json.loads(done.stdout)} if done else set()
    except (ValueError, KeyError, TypeError):
        return set()


def minimized_addresses(text: str) -> set[str]:
    """Addresses of the windows the taskbar holds minimized (a kept application that is open
    or closed has a tile too, but no minimized window)."""
    try:
        tiles = json.loads(text)
    except ValueError:
        return set()
    return {str(t.get("address")) for t in tiles if isinstance(t, dict) and t.get("address")
            and (t.get("kind") != "pinned" or t.get("state") == "away")}


def check_dock(deep: bool) -> None:
    done = run([sys.executable, "-S", str(HERE / "dock.py"), "list"])
    try:
        listed = json.loads(done.stdout) if done else None
    except ValueError:
        listed = None
    if not isinstance(listed, list):
        say("KO", "dock", "dock.py list does not give a list")
        return
    if not deep:
        kept = [t for t in listed if isinstance(t, dict) and t.get("kind") == "pinned"]
        say("OK", "dock", f"{len(minimized_addresses(done.stdout))} minimized window(s), "
                          f"{len(kept)} kept application(s); --deep tests a full round trip")
        return
    active = run([HYPRCTL, "-j", "activewindow"])
    try:
        address = json.loads(active.stdout).get("address") if active else None
    except ValueError:
        address = None
    if not address:
        say("SKIP", "dock", "no active window to minimize")
        return
    run([sys.executable, "-S", str(HERE / "dock.py"), "minimize", address])
    time.sleep(0.6)
    after = run([sys.executable, "-S", str(HERE / "dock.py"), "list"])
    away = address in minimized_addresses(after.stdout if after else "")
    run([sys.executable, "-S", str(HERE / "dock.py"), "restore", address])
    time.sleep(0.6)
    still = run([sys.executable, "-S", str(HERE / "dock.py"), "list"])
    back = address in window_addresses() and address not in minimized_addresses(still.stdout if still else "")
    if away and back:
        say("OK", "dock", "minimize and restore both worked")
    else:
        say("KO", "dock", f"minimize {'worked' if away else 'failed'}, restore {'worked' if back else 'failed'}")


def check_bluetooth() -> None:
    done = run([sys.executable, "-S", str(HERE / "bluetooth.py"), "list"], 20)
    lines = done.stdout.splitlines() if done else []
    if not lines:
        say("KO", "bluetooth", "bluetooth.py gives nothing")
        return
    problems = [ln for ln in lines if ln.startswith("#error:")]
    devices = [ln for ln in lines[1:] if re.match(r"^([0-9A-F]{2}:){5}[0-9A-F]{2}\|", ln)]
    state = "on" if lines[0] == "yes" else "off"
    fields = [ln.split("|") for ln in devices]
    linked = [f for f in fields if len(f) >= 4 and f[-4 if len(f) >= 6 else -3] == "yes"]
    levels = [f[-1] + "%" for f in linked if len(f) >= 6 and f[-1].isdigit()]
    detail = f"adapter {state}, {len(devices)} device(s), {len(linked)} linked"
    if levels:
        detail += f" (battery {', '.join(levels)})"
    if problems:
        say("WARN", "bluetooth", f"{detail}; {problems[0][7:].strip()}")
    else:
        say("OK", "bluetooth", detail)


def check_idle() -> None:
    done = run([str(HERE / "wille-idle.sh"), "--print"])
    if done is None or done.returncode != 0:
        say("WARN", "idle", "hypridle configuration not found")
        return
    timeouts = re.findall(r"timeout\s*=\s*(\d+)", done.stdout)
    running = pid_of("hypridle") is not None
    detail = ("lock after %s s" % timeouts[0]) if timeouts else "lock after idle is off (never)"
    if running:
        say("OK", "idle", f"hypridle runs, {detail}")
    else:
        say("KO", "idle", f"hypridle is not running ({detail})")


def cpu_ticks(pid: int) -> int | None:
    try:
        fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
        return int(fields[11]) + int(fields[12])
    except (OSError, IndexError, ValueError):
        return None


def rss_mb(pid: int) -> float | None:
    try:
        for line in Path(f"/proc/{pid}/status").read_text().splitlines():
            if line.startswith("VmRSS:"):
                return int(line.split()[1]) / 1024
    except (OSError, ValueError):
        pass
    return None


def check_load() -> None:
    pids = {n: pid_of(n) for n in ("quickshell", "waybar")}
    pids = {n: p for n, p in pids.items() if p}
    if not pids:
        say("SKIP", "load", "Quickshell and Waybar are not running")
        return
    before = {n: cpu_ticks(p) for n, p in pids.items()}
    time.sleep(3)
    hertz = os.sysconf("SC_CLK_TCK")
    parts, level = [], "OK"
    for name, pid in pids.items():
        after = cpu_ticks(pid)
        if after is None or before[name] is None:
            continue
        cpu = (after - before[name]) / hertz / 3 * 100
        mem = rss_mb(pid) or 0
        parts.append(f"{name} {cpu:.1f}% CPU, {mem:.0f} MB")
        if cpu > 10 or mem > 800:
            level = "KO"
        elif (cpu > 3 or mem > 500) and level == "OK":
            level = "WARN"
    say(level, "load", "idle, 3 s: " + "; ".join(parts))


def check_logbook() -> None:
    path = state_dir() / "logbook.log"
    try:
        lines = path.read_text(errors="replace").splitlines()
    except OSError:
        say("OK", "logbook", "no logbook yet")
        return
    notable = [ln for ln in lines[-200:] if " PRIORITY " in ln or " FLASH " in ln]
    if notable:
        say("WARN", "logbook", f"{len(notable)} PRIORITY/FLASH line(s) lately; last: {notable[-1].strip()}")
    else:
        say("OK", "logbook", "nothing above ROUTINE lately")


TESTS = {
    "tools": check_tools, "session": check_session, "shell": check_shell, "speed": check_speed,
    "bar": check_bar, "cursor": check_cursor, "settings": check_settings,
    "shortcuts": check_shortcuts, "dock": None, "bluetooth": check_bluetooth, "idle": check_idle,
    "load": check_load, "logbook": check_logbook,
}


def dtg() -> str:
    now = time.localtime()
    names = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
    return time.strftime("%d%H%M", now) + "L" + names[now.tm_mon - 1] + time.strftime("%y", now)


def main(argv: list[str]) -> int:
    deep = "--deep" in argv
    if "--list" in argv:
        print("\n".join(TESTS))
        return 0
    only = None
    if "--only" in argv:
        at = argv.index("--only")
        only = set((argv[at + 1] if at + 1 < len(argv) else "").split(","))
        unknown = only - set(TESTS)
        if unknown:
            print("unknown test: " + ", ".join(sorted(unknown)), file=sys.stderr)
            return 2
    for name, function in TESTS.items():
        if only is not None and name not in only:
            continue
        try:
            if name == "dock":
                check_dock(deep)
            else:
                function()
        except Exception as error:      # a broken test is a finding, not a crash
            say("KO", name, f"the test itself failed: {error}")
    host = Path("/proc/sys/kernel/hostname").read_text().strip() if Path("/proc/sys/kernel/hostname").exists() else "?"
    lines = [f"WILLE SELF CHECK  {dtg()}  {host}"]
    for status, name, detail in RESULTS:
        lines.append(f"[{status:^4}] {name:<10} {detail}")
    counts = {s: sum(1 for r in RESULTS if r[0] == s) for s in ("OK", "WARN", "KO", "SKIP")}
    lines.append(f"{counts['OK']} ok, {counts['WARN']} warning, {counts['KO']} failed, {counts['SKIP']} skipped")
    report = "\n".join(lines)
    print(report)
    try:
        target = state_dir() / "selftest.txt"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(report + "\n")
    except OSError:
        pass
    return 1 if counts["KO"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
