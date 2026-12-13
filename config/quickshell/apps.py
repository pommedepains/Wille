#!/usr/bin/env python3
"""The application index behind the SUPER menu.

    apps.py --list            JSON array of the applications, best-used first, with their
                              pin position, hidden flag and last start time
    apps.py --launch ID       start the application whose desktop id is ID
    apps.py --exec ID         print the command --launch would run (JSON), run nothing
    apps.py --pin ID          pin an application (it goes last among the pinned)
    apps.py --unpin ID        unpin it
    apps.py --move ID up|down move a pinned application one place
    apps.py --hide ID         hide an application from the menu (it stays listed under HIDDEN)
    apps.py --unhide ID       show it again

It reads .desktop files the way the Desktop Entry specification says: every data
directory (user, system, Flatpak, Snap), the first file for an id wins, Hidden and
NoDisplay entries stay hidden, OnlyShowIn / NotShowIn and TryExec are honoured, names
come in the user's language. Exec lines are split and their field codes (%f, %U, %i ...)
resolved properly, Terminal=true applications start in a terminal, and Path= is used.

What it remembers, in $XDG_STATE_HOME/wille/app-usage.json, is how often and how
recently each application was started, so the menu can put yours first. The parsed index
is cached in $XDG_CACHE_HOME/wille/apps-index.json and rebuilt when a .desktop file is
added, removed or changed. Standard library only.

Environment (for tests): WILLE_APPS_DRY_RUN=1 makes --launch print instead of start.
"""
from __future__ import annotations

import json
import os
import sys
import time
import unicodedata
from pathlib import Path

INDEX_VERSION = 3
HALF_LIFE_DAYS = 14.0
FLATPAK_AND_SNAP = (
    "~/.local/share/flatpak/exports/share",
    "/var/lib/flatpak/exports/share",
    "/var/lib/snapd/desktop",
)
TERMINALS = ("kitty", "foot", "alacritty", "wezterm", "xterm")
SCRIPT_DIR = Path(__file__).resolve().parent


# ── Paths ────────────────────────────────────────────────────────────────────
def env_dir(name: str, fallback: str) -> Path:
    value = os.environ.get(name, "")
    return Path(value) if value else Path.home() / fallback


def state_file() -> Path:
    return env_dir("XDG_STATE_HOME", ".local/state") / "wille" / "app-usage.json"


def menu_file() -> Path:
    return env_dir("XDG_STATE_HOME", ".local/state") / "wille" / "app-menu.json"


def cache_file() -> Path:
    return env_dir("XDG_CACHE_HOME", ".cache") / "wille" / "apps-index.json"


def data_dirs() -> list[Path]:
    """User directory first, then the system ones, then Flatpak and Snap; no repeats."""
    candidates = [str(env_dir("XDG_DATA_HOME", ".local/share"))]
    system = os.environ.get("XDG_DATA_DIRS", "") or "/usr/local/share:/usr/share"
    candidates += [p for p in system.split(":") if p]
    candidates += [os.path.expanduser(p) for p in FLATPAK_AND_SNAP]
    seen: set[str] = set()
    result: list[Path] = []
    for raw in candidates:
        path = Path(raw) / "applications"
        key = str(path)
        if key not in seen and path.is_dir():
            seen.add(key)
            result.append(path)
    return result


# ── Reading one .desktop file ────────────────────────────────────────────────
def unescape(value: str) -> str:
    out: list[str] = []
    chars = iter(value)
    for c in chars:
        if c != "\\":
            out.append(c)
            continue
        nxt = next(chars, "")
        out.append({"s": " ", "n": "\n", "t": "\t", "r": "\r", "\\": "\\"}.get(nxt, "\\" + nxt))
    return "".join(out)


def split_list(value: str) -> list[str]:
    """A ';' separated list in which '\\;' is a literal semicolon."""
    items: list[str] = []
    current: list[str] = []
    chars = iter(value)
    for c in chars:
        if c == "\\":
            nxt = next(chars, "")
            current.append(";" if nxt == ";" else "\\" + nxt)
        elif c == ";":
            items.append(unescape("".join(current)))
            current = []
        else:
            current.append(c)
    tail = unescape("".join(current))
    if tail:
        items.append(tail)
    return [item for item in items if item]


def read_entry(path: Path) -> dict[str, str] | None:
    """The keys of the [Desktop Entry] group, first occurrence winning; None if unreadable."""
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    entry: dict[str, str] = {}
    in_entry = False
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("["):
            if in_entry:
                break  # the actions that follow are not the application itself
            in_entry = line == "[Desktop Entry]"
            continue
        if in_entry and "=" in line:
            key, _, value = line.partition("=")
            entry.setdefault(key.strip(), value.strip())
    return entry or None


def locale_keys() -> list[str]:
    """Name[...] suffixes to try, most specific first: fr_FR@euro, fr_FR, fr@euro, fr."""
    raw = ""
    for var in ("LC_ALL", "LC_MESSAGES", "LANG"):
        raw = os.environ.get(var, "")
        if raw and raw not in ("C", "POSIX"):
            break
    else:
        return []
    raw = raw.split(".")[0] if "." in raw else raw
    modifier = ""
    if "@" in raw:
        raw, _, modifier = raw.partition("@")
    lang, _, country = raw.partition("_")
    keys = []
    if country and modifier:
        keys.append(f"{lang}_{country}@{modifier}")
    if country:
        keys.append(f"{lang}_{country}")
    if modifier:
        keys.append(f"{lang}@{modifier}")
    keys.append(lang)
    return [k for k in keys if k]


def localized(entry: dict[str, str], key: str, locales: list[str]) -> str:
    for suffix in locales:
        value = entry.get(f"{key}[{suffix}]")
        if value:
            return unescape(value)
    return unescape(entry.get(key, ""))


def localized_list(entry: dict[str, str], key: str, locales: list[str]) -> list[str]:
    for suffix in locales:
        value = entry.get(f"{key}[{suffix}]")
        if value:
            return split_list(value)
    return split_list(entry.get(key, ""))


def fold(text: str) -> str:
    """Lower case, accents removed: what the menu's search compares."""
    decomposed = unicodedata.normalize("NFD", text.lower())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


# ── Category, the nine headings of the menu ──────────────────────────────────
def menu_category(categories: list[str]) -> str:
    have = set(categories)
    groups = (
        ("games", {"Game", "Emulator"}),
        ("dev", {"Development", "IDE", "TextEditor", "Debugger"}),
        ("net", {"WebBrowser", "Email", "Chat", "Network", "FileTransfer", "InstantMessaging"}),
        ("media", {"AudioVideo", "Audio", "Video", "Player", "Music", "Midi", "Mixer", "Recorder"}),
        ("office", {"Office", "Spreadsheet", "WordProcessor", "Presentation"}),
        ("graphics", {"Graphics", "Photography", "2DGraphics", "RasterGraphics", "VectorGraphics"}),
        ("sys", {"System", "Utility", "Monitor", "Settings", "TerminalEmulator", "FileManager"}),
    )
    for name, members in groups:
        if have & members:
            return name
    return "other"


# ── The index ────────────────────────────────────────────────────────────────
def desktop_id(base: Path, path: Path) -> str:
    return "-".join(path.relative_to(base).with_suffix("").parts)


def current_desktops() -> set[str]:
    return {d for d in os.environ.get("XDG_CURRENT_DESKTOP", "Hyprland").split(":") if d}


def which(name: str) -> bool:
    if os.path.isabs(name):
        return os.access(name, os.X_OK)
    import shutil
    return shutil.which(name) is not None


def signature(dirs: list[Path]) -> str:
    parts = [str(INDEX_VERSION), ",".join(locale_keys()), ",".join(sorted(current_desktops()))]
    for base in dirs:
        parts.append(str(base))
        for path in sorted(base.rglob("*.desktop")):
            try:
                st = path.stat()
            except OSError:
                continue
            parts.append(f"{path}:{st.st_mtime_ns}:{st.st_size}")
    return "\n".join(parts)


def build_index(dirs: list[Path]) -> list[dict]:
    locales = locale_keys()
    desktops = current_desktops()
    claimed: set[str] = set()
    apps: list[dict] = []
    for base in dirs:
        for path in sorted(base.rglob("*.desktop")):
            ident = desktop_id(base, path)
            if ident in claimed:
                continue  # an earlier directory already provides, or hides, this id
            claimed.add(ident)
            entry = read_entry(path)
            if not entry or entry.get("Type", "Application") != "Application":
                continue
            if entry.get("Hidden") == "true" or entry.get("NoDisplay") == "true":
                continue
            only = set(split_list(entry.get("OnlyShowIn", "")))
            if only and not (only & desktops):
                continue
            if set(split_list(entry.get("NotShowIn", ""))) & desktops:
                continue
            name = localized(entry, "Name", locales)
            command = entry.get("Exec", "")
            if not name or not command:
                continue
            tryexec = entry.get("TryExec", "")
            if tryexec and not which(tryexec):
                continue
            generic = localized(entry, "GenericName", locales)
            comment = localized(entry, "Comment", locales)
            keywords = localized_list(entry, "Keywords", locales)
            categories = split_list(entry.get("Categories", ""))
            apps.append({
                "id": ident,
                "name": name,
                "generic": generic,
                "comment": comment,
                "cat": menu_category(categories),
                "terminal": entry.get("Terminal") == "true",
                "nameF": fold(name),
                "genericF": fold(generic),
                "keywordsF": fold(" ".join(keywords)),
                "commentF": fold(comment),
                "idF": fold(ident),
            })
    apps.sort(key=lambda a: (a["nameF"], a["id"]))
    return apps


def load_index() -> list[dict]:
    dirs = data_dirs()
    sig = signature(dirs)
    cache = cache_file()
    try:
        cached = json.loads(cache.read_text(encoding="utf-8"))
        if cached.get("signature") == sig and isinstance(cached.get("apps"), list):
            return cached["apps"]
    except (OSError, ValueError, AttributeError):
        pass
    apps = build_index(dirs)
    write_json(cache, {"signature": sig, "apps": apps})
    return apps


def write_json(path: Path, data: object) -> None:
    """Atomic, and never fatal: a cache or a usage count is not worth a failure."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        import tempfile
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, separators=(",", ":"))
        os.replace(tmp, path)
    except OSError:
        pass


# ── Usage ────────────────────────────────────────────────────────────────────
def now() -> float:
    return float(os.environ.get("WILLE_APPS_NOW") or time.time())


def decay(age_seconds: float) -> float:
    return 0.5 ** (max(0.0, age_seconds) / (HALF_LIFE_DAYS * 86400))


def load_usage() -> dict[str, dict[str, float]]:
    try:
        data = json.loads(state_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    usage = {}
    for ident, item in data.items():
        try:
            usage[str(ident)] = {"score": float(item["score"]), "t": float(item["t"])}
        except (KeyError, TypeError, ValueError):
            continue
    return usage


def record_launch(ident: str) -> None:
    usage = load_usage()
    t = now()
    previous = usage.get(ident)
    score = (previous["score"] * decay(t - previous["t"]) if previous else 0.0) + 1.0
    usage[ident] = {"score": round(score, 4), "t": t}
    # Forget what has faded to nothing, so the file stays small.
    usage = {k: v for k, v in usage.items() if v["score"] * decay(t - v["t"]) > 0.02}
    write_json(state_file(), usage)


def frecency(usage: dict[str, dict[str, float]], ident: str) -> float:
    item = usage.get(ident)
    return round(item["score"] * decay(now() - item["t"]), 3) if item else 0.0


# ── Pinned and hidden ────────────────────────────────────────────────────────
def load_menu() -> dict[str, list[str]]:
    """What the user chose by hand: pinned (ordered) and hidden application ids."""
    try:
        data = json.loads(menu_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    menu = {}
    for key in ("pinned", "hidden"):
        seen: list[str] = []
        for ident in data.get(key, []) if isinstance(data.get(key), list) else []:
            if isinstance(ident, str) and ident and ident not in seen:
                seen.append(ident)
        menu[key] = seen
    return menu


def change_menu(action: str, ident: str, direction: str = "") -> bool:
    """Apply one change; False when the arguments mean nothing."""
    menu = load_menu()
    pinned, hidden = menu["pinned"], menu["hidden"]
    if action == "pin":
        if ident not in pinned:
            pinned.append(ident)
        # A pinned application is one you want to see.
        if ident in hidden:
            hidden.remove(ident)
    elif action == "unpin":
        if ident in pinned:
            pinned.remove(ident)
    elif action == "hide":
        if ident not in hidden:
            hidden.append(ident)
        if ident in pinned:
            pinned.remove(ident)
    elif action == "unhide":
        if ident in hidden:
            hidden.remove(ident)
    elif action == "move":
        if direction not in ("up", "down"):
            return False
        if ident in pinned:
            at = pinned.index(ident)
            to = at - 1 if direction == "up" else at + 1
            if 0 <= to < len(pinned):
                pinned[at], pinned[to] = pinned[to], pinned[at]
    else:
        return False
    write_json(menu_file(), menu)
    return True


def annotate(apps: list[dict]) -> list[dict]:
    """The index plus what changes between two openings of the menu."""
    usage = load_usage()
    menu = load_menu()
    pinned = {ident: n for n, ident in enumerate(menu["pinned"])}
    hidden = set(menu["hidden"])
    result = []
    for app in apps:
        ident = app["id"]
        item = usage.get(ident)
        result.append(dict(app, frecency=frecency(usage, ident),
                           last=item["t"] if item else 0.0,
                           pinned=pinned.get(ident, -1), hidden=ident in hidden))
    return result


# ── Starting an application ──────────────────────────────────────────────────
def split_exec(command: str) -> list[str]:
    """Split an Exec value into words: double quotes group, a backslash inside them
    escapes " ` $ and \\ ."""
    words: list[str] = []
    current: list[str] = []
    quoted = False
    started = False
    i = 0
    while i < len(command):
        c = command[i]
        if quoted:
            if c == "\\" and i + 1 < len(command) and command[i + 1] in '"`$\\':
                current.append(command[i + 1])
                i += 1
            elif c == '"':
                quoted = False
            else:
                current.append(c)
        elif c == '"':
            quoted = True
            started = True
        elif c in " \t":
            if started or current:
                words.append("".join(current))
                current = []
                started = False
        else:
            current.append(c)
        i += 1
    if started or current:
        words.append("".join(current))
    return words


def expand_codes(word: str, entry: dict[str, str], path: Path, locales: list[str]) -> list[str]:
    """Resolve the field codes of one word. Codes for files and URLs expand to nothing
    because the menu starts applications without any."""
    if word in ("%i",):
        icon = entry.get("Icon", "")
        return ["--icon", icon] if icon else []
    out: list[str] = []
    i = 0
    while i < len(word):
        c = word[i]
        if c != "%" or i + 1 >= len(word):
            out.append(c)
            i += 1
            continue
        code = word[i + 1]
        i += 2
        if code == "%":
            out.append("%")
        elif code == "c":
            out.append(localized(entry, "Name", locales))
        elif code == "k":
            out.append(str(path))
        # f F u U d D n N v m i: nothing to pass
    result = "".join(out)
    return [result] if result or word == "" else []


def find_entry(ident: str) -> tuple[dict[str, str], Path] | None:
    """The file that provides IDENT: the first one found, user directory first."""
    for base in data_dirs():
        for path in sorted(base.rglob("*.desktop")):
            if desktop_id(base, path) == ident:
                entry = read_entry(path)
                return (entry, path) if entry else None
    return None


def terminal_command() -> list[str]:
    preferred = os.environ.get("TERMINAL", "").strip()
    for name in ([preferred] if preferred else []) + list(TERMINALS):
        import shutil
        if name and shutil.which(name):
            return [name, "-e"]
    return []


def build_command(ident: str) -> tuple[list[str], str | None]:
    found = find_entry(ident)
    if not found:
        raise LookupError(f"no application named {ident}")
    entry, path = found
    locales = locale_keys()
    argv: list[str] = []
    for word in split_exec(entry.get("Exec", "")):
        argv.extend(expand_codes(word, entry, path, locales))
    if not argv:
        raise ValueError(f"{ident} has an empty Exec line")
    if entry.get("Terminal") == "true":
        term = terminal_command()
        if not term:
            raise RuntimeError(f"{ident} needs a terminal and none is installed")
        argv = term + argv
    cwd = entry.get("Path") or None
    if cwd and not os.path.isdir(cwd):
        cwd = None
    return argv, cwd


def log_event(level: str, message: str) -> None:
    import subprocess
    script = SCRIPT_DIR / "wille-log.sh"
    if script.is_file():
        try:
            subprocess.run([str(script), level, "APPS", message], check=False,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
        except (OSError, subprocess.SubprocessError):
            pass


def launch(ident: str) -> int:
    import subprocess
    try:
        argv, cwd = build_command(ident)
    except (LookupError, ValueError, RuntimeError) as error:
        log_event("PRIORITY", str(error))
        print(error, file=sys.stderr)
        return 1
    if os.environ.get("WILLE_APPS_DRY_RUN") == "1":
        print(json.dumps({"argv": argv, "cwd": cwd}))
        record_launch(ident)
        return 0
    try:
        child = subprocess.Popen(argv, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, start_new_session=True, close_fds=True)
    except OSError as error:
        log_event("PRIORITY", f"{ident}: could not start {argv[0]}: {error.strerror or error}")
        print(error, file=sys.stderr)
        return 1
    record_launch(ident)
    try:
        code = child.wait(timeout=1.5)
    except subprocess.TimeoutExpired:
        return 0  # still running: it started
    if code != 0:
        log_event("PRIORITY", f"{ident}: {argv[0]} stopped at once with code {code}")
        return 1
    return 0


# ── Command line ─────────────────────────────────────────────────────────────
def main(argv: list[str]) -> int:
    mode = argv[1] if len(argv) > 1 else "--list"
    if mode == "--list":
        json.dump(annotate(load_index()), sys.stdout, ensure_ascii=False, separators=(",", ":"))
        sys.stdout.write("\n")
        return 0
    if mode == "--launch" and len(argv) == 3:
        return launch(argv[2])
    if mode == "--exec" and len(argv) == 3:
        try:
            command, cwd = build_command(argv[2])
        except (LookupError, ValueError, RuntimeError) as error:
            print(error, file=sys.stderr)
            return 1
        print(json.dumps({"argv": command, "cwd": cwd}))
        return 0
    if mode in ("--pin", "--unpin", "--hide", "--unhide") and len(argv) == 3:
        return 0 if change_menu(mode[2:], argv[2]) else 2
    if mode == "--move" and len(argv) == 4:
        return 0 if change_menu("move", argv[2], argv[3]) else 2
    print("usage: apps.py [--list | --launch ID | --exec ID | --pin ID | --unpin ID | "
          "--move ID up|down | --hide ID | --unhide ID]", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
