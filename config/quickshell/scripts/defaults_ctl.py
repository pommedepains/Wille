#!/usr/bin/env python3
"""Default applications: which program opens links, folders, text, pictures, videos, music, PDFs
and which terminal Wille starts. The choices are made among the programs installed.

  defaults_ctl.py show                       one line per role: the current choice
  defaults_ctl.py list ROLE                  JSON: the installed programs that can fill that role
  defaults_ctl.py values ROLE                "id:LABEL,id:LABEL" for the settings menu
  defaults_ctl.py get ROLE                   the current choice (a desktop file name), or nothing
  defaults_ctl.py valid ROLE ID              exit 0 when ID is one of the installed choices
  defaults_ctl.py set ROLE ID                make it the default (xdg-mime; the web browser also
                                             through xdg-settings) and tell Wille's own shortcuts
  defaults_ctl.py terminal-command           the terminal command line Wille uses
  defaults_ctl.py run-in-terminal CMD...     open that terminal and run CMD in it

Roles: browser, files, terminal, editor, image, video, music, pdf.
Wille's shortcuts SUPER + B, E and T follow the choice through the settings browser, file-manager
and terminal in wille.conf. The terminal has no system-wide default to set; only Wille's.
Environment (tests): WILLE_APPS_DIRS (colon list), WILLE_XDG_MIME, WILLE_XDG_SETTINGS, WILLE_SETTINGS_SH
"""

import json
import os
import re
import shlex
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

# probe: the type whose default tells what is chosen now; mimes: the types a choice must handle
ROLES = {
    "browser": {"probe": "x-scheme-handler/https",
                "mimes": ["x-scheme-handler/http", "x-scheme-handler/https", "text/html"], "conf": "browser"},
    "files": {"probe": "inode/directory", "mimes": ["inode/directory"], "conf": "file-manager"},
    "terminal": {"category": "TerminalEmulator", "conf": "terminal", "fallback": "kitty"},
    "editor": {"probe": "text/plain", "mimes": ["text/plain"]},
    "image": {"probe": "image/png", "mimes": ["image/png", "image/jpeg", "image/webp", "image/gif"]},
    "video": {"probe": "video/mp4", "mimes": ["video/mp4", "video/x-matroska", "video/webm"]},
    "music": {"probe": "audio/mpeg", "mimes": ["audio/mpeg", "audio/flac", "audio/ogg"]},
    "pdf": {"probe": "application/pdf", "mimes": ["application/pdf"]},
}

# How each terminal is told to run a program (nothing: the program follows directly).
RUN_FLAG = {"kitty": [], "foot": [], "alacritty": ["-e"], "konsole": ["-e"], "xterm": ["-e"], "ghostty": ["-e"],
            "wezterm": ["start", "--"], "gnome-terminal": ["--"], "xfce4-terminal": ["-x"], "tilix": ["-e"]}


def app_dirs():
    override = os.environ.get("WILLE_APPS_DIRS")
    if override is not None:
        return [d for d in override.split(":") if d]
    data_home = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    data_dirs = os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    return [os.path.join(data_home, "applications")] + [os.path.join(d, "applications") for d in data_dirs.split(":") if d]


def parse(path):
    entry, inside = {}, False
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            for line in handle:
                line = line.strip()
                if line.startswith("["):
                    inside = line == "[Desktop Entry]"
                elif inside and "=" in line and not line.startswith("#"):
                    key, value = line.split("=", 1)
                    entry.setdefault(key.strip(), value.strip())
    except OSError:
        return None
    return entry


def command_of(exec_line):
    """The program and its fixed arguments: no field codes (%U, %f...)."""
    try:
        words = shlex.split(exec_line)
    except ValueError:
        return ""
    return shlex.join([w for w in words if not re.fullmatch(r"%[A-Za-z%]", w)])


def installed():
    """Every visible program: {desktop id: entry}, the first one found winning."""
    found = {}
    for directory in app_dirs():
        try:
            names = sorted(os.listdir(directory))
        except OSError:
            continue
        for name in names:
            if not name.endswith(".desktop") or name in found:
                continue
            entry = parse(os.path.join(directory, name))
            if not entry or entry.get("Type", "Application") != "Application":
                continue
            if entry.get("NoDisplay", "").lower() == "true" or entry.get("Hidden", "").lower() == "true":
                continue
            if not entry.get("Exec"):
                continue
            found[name] = entry
    return found


def candidates(role):
    spec = ROLES[role]
    out = []
    for name, entry in installed().items():
        types = [t for t in entry.get("MimeType", "").split(";") if t]
        categories = [c for c in entry.get("Categories", "").split(";") if c]
        if "category" in spec:
            fits = spec["category"] in categories
        else:
            fits = spec["probe"] in types
        if fits:
            out.append({"id": name, "name": entry.get("Name", name), "command": command_of(entry["Exec"])})
    return sorted(out, key=lambda c: c["name"].lower())


def run(program, *args):
    try:
        return subprocess.run([program, *args], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None


def settings(*args):
    program = os.environ.get("WILLE_SETTINGS_SH") or os.path.join(HERE, "..", "wille-settings.sh")
    return run(program, *args)


def conf_value(key):
    result = settings("--get", key)
    return result.stdout.strip() if result is not None and result.returncode == 0 else ""


def current(role):
    spec = ROLES[role]
    if "category" in spec:
        wanted = conf_value(spec["conf"]) or spec["fallback"]
        for item in candidates(role):
            if item["command"] == wanted or item["command"].split(" ")[0] == wanted.split(" ")[0]:
                return item["id"]
        return ""
    result = run(os.environ.get("WILLE_XDG_MIME", "xdg-mime"), "query", "default", spec["probe"])
    return result.stdout.strip() if result is not None and result.returncode == 0 else ""


def label(text):
    return re.sub(r"[,|]", " ", text).upper()


def values(role):
    items = candidates(role)
    now = current(role)
    if now and not any(i["id"] == now for i in items):
        entry = installed().get(now)
        if entry:
            items.insert(0, {"id": now, "name": entry.get("Name", now)})
    return ",".join(f"{i['id']}:{label(i['name'])}" for i in items if "," not in i["id"] and ":" not in i["id"])


def set_default(role, ident):
    spec = ROLES[role]
    item = next((c for c in candidates(role) if c["id"] == ident), None)
    if item is None:
        print(f"{ident} is not an installed choice for {role}", file=sys.stderr)
        return 1
    if "mimes" in spec:
        result = run(os.environ.get("WILLE_XDG_MIME", "xdg-mime"), "default", ident, *spec["mimes"])
        if result is None or result.returncode != 0:
            print("xdg-mime could not set it", file=sys.stderr)
            return 1
    if role == "browser":
        run(os.environ.get("WILLE_XDG_SETTINGS", "xdg-settings"), "set", "default-web-browser", ident)
    if "conf" in spec and item["command"]:
        result = settings("--set", spec["conf"], item["command"])
        if result is None or result.returncode != 0:
            print("the shortcut setting could not be saved", file=sys.stderr)
            return 1
    return 0


def terminal_command():
    return conf_value("terminal") or ROLES["terminal"]["fallback"]


def run_in_terminal(argv):
    if not argv:
        return 2
    words = shlex.split(terminal_command())
    flag = RUN_FLAG.get(os.path.basename(words[0]), ["-e"])
    subprocess.Popen(words + flag + argv, start_new_session=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return 0


def main(argv):
    args = argv[1:]
    role = args[1] if len(args) > 1 else ""
    if args[:1] == ["show"]:
        for name in ROLES:
            ident = current(name)
            entry = installed().get(ident, {})
            print(f"{name:<9}{ident or '-':<34}{entry.get('Name', '')}")
        return 0
    if args[:1] == ["terminal-command"]:
        print(terminal_command())
        return 0
    if args[:1] == ["run-in-terminal"]:
        return run_in_terminal(args[1:])
    if role in ROLES:
        if args[0] == "list":
            print(json.dumps({"role": role, "current": current(role), "choices": candidates(role)}))
            return 0
        if args[0] == "values":
            print(values(role))
            return 0
        if args[0] == "get":
            print(current(role))
            return 0
        if args[0] == "valid" and len(args) == 3:
            return 0 if any(c["id"] == args[2] for c in candidates(role)) else 1
        if args[0] == "set" and len(args) == 3:
            return set_default(role, args[2])
    print(__doc__.strip().splitlines()[0], file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
