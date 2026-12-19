#!/usr/bin/env python3
"""What is waiting to be updated: system packages and Wille itself.

  updates_ctl.py check [--force]     JSON: {"packages": N, "names": [...], "wille": STATE, "checked": EPOCH}

STATE for Wille is "current", "newer" (a newer version exists), "offline" (the repository could
not be reached) or "unknown" (installed from an archive, no commit recorded). Nothing is installed.
The answer is kept for half an hour, so opening the Control Center never waits on the network;
--force asks again.

Packages come from `checkupdates` (pacman-contrib: it syncs a private copy of the databases, so
it needs no password and leaves the system alone); without it, from `pacman -Qu`, which only knows
what the last `pacman -Sy` saw.
Environment (tests): WILLE_CHECKUPDATES, WILLE_PACMAN, WILLE_UPDATE_SH, WILLE_UPDATES_CACHE, WILLE_UPDATES_TTL
"""

import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
LINE = re.compile(r"^([A-Za-z0-9@._+-]+) \S+ -> \S+")


def state_dir():
    return os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"), "wille")


def run(program, *args, timeout=60):
    try:
        return subprocess.run([program, *args], capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return None


def names_from(output):
    return [m.group(1) for m in (LINE.match(l) for l in output.splitlines()) if m]


def packages():
    result = run(os.environ.get("WILLE_CHECKUPDATES", "checkupdates"), timeout=90)
    if result is not None and result.returncode in (0, 2):
        return names_from(result.stdout)
    result = run(os.environ.get("WILLE_PACMAN", "pacman"), "-Qu")
    if result is not None and result.returncode in (0, 1):
        return names_from(result.stdout)
    return None


def wille_state():
    script = os.environ.get("WILLE_UPDATE_SH") or os.path.join(HERE, "..", "wille-update.sh")
    result = run(script, "--check", timeout=40)
    if result is None:
        return "unknown"
    return {0: "current", 10: "newer", 3: "offline", 4: "unknown"}.get(result.returncode, "unknown")


def check(force):
    cache = os.environ.get("WILLE_UPDATES_CACHE") or os.path.join(state_dir(), "updates-info.json")
    ttl = int(os.environ.get("WILLE_UPDATES_TTL", "1800"))
    if not force:
        try:
            with open(cache, encoding="utf-8") as handle:
                saved = json.load(handle)
            if time.time() - saved.get("checked", 0) < ttl:
                return saved
        except (OSError, ValueError):
            pass
    found = packages()
    answer = {
        "packages": -1 if found is None else len(found),
        "names": [] if found is None else found[:6],
        "wille": wille_state(),
        "checked": int(time.time()),
    }
    try:
        os.makedirs(os.path.dirname(cache), exist_ok=True)
        with open(cache, "w", encoding="utf-8") as handle:
            json.dump(answer, handle)
    except OSError:
        pass
    return answer


def main(argv):
    if len(argv) >= 2 and argv[1] == "check":
        print(json.dumps(check("--force" in argv[2:])))
        return 0
    print("usage: updates_ctl.py check [--force]", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
