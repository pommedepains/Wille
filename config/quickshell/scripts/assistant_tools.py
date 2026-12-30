#!/usr/bin/env python3
"""What the assistant can do: a fixed list of tools, each a program with checked arguments.
There is no way to run an arbitrary command here.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys

from assistant_base import HERE, MAX_TOOL_OUTPUT, PROTECTED_SETTINGS, QS_DIR, SELF, run, settings_program

# ── What it can do ───────────────────────────────────────────────────────────────────────────


class ToolError(Exception):
    pass


def int_arg(args: dict, name: str, low: int, high: int) -> int:
    value = args.get(name)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != int(value):
        raise ToolError("%s must be a whole number" % name)
    value = int(value)
    if not low <= value <= high:
        raise ToolError("%s must be from %d to %d" % (name, low, high))
    return value


def choice_arg(args: dict, name: str, allowed) -> str:
    value = args.get(name)
    if value not in allowed:
        raise ToolError("%s must be one of: %s" % (name, ", ".join(allowed)))
    return value


def key_arg(args: dict) -> str:
    key = args.get("key")
    if not isinstance(key, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,40}", key):
        raise ToolError("key is not a setting name")
    return key


def listed_settings() -> list:
    result = run([settings_program(), "--list"])
    rows = []
    if result is None or result.returncode != 0:
        return rows
    for line in result.stdout.splitlines():
        f = line.split("\t")
        if len(f) >= 7:
            rows.append({"key": f[0], "group": f[1], "label": f[2], "default": f[4], "values": f[5]})
    return rows


def refused_setting(key: str) -> bool:
    """What the assistant may not change: itself, the programs Hyprland runs, the shortcuts, the
    default applications and the keyboard layout (a mistake there can lock you out of typing)."""
    return key.startswith(("ai-", "bind-", "app-")) or key in PROTECTED_SETTINGS or key == "keyboard"


def usable_settings() -> list:
    return [r for r in listed_settings() if not refused_setting(r["key"])]


def build_list_settings(args):
    return "List the settings", None


def build_get_setting(args):
    key = key_arg(args)
    if refused_setting(key):
        raise ToolError("that setting is not available to the assistant")
    return "Read the setting %s" % key, [settings_program(), "--get", key]


def build_set_setting(args):
    key = key_arg(args)
    value = args.get("value")
    if not isinstance(value, str) or not value or len(value) > 80 or re.search(r"[\x00-\x1f]", value):
        raise ToolError("value must be a short text")
    if refused_setting(key):
        raise ToolError("that setting is not available to the assistant")
    rows = {r["key"]: r for r in usable_settings()}
    if key not in rows:
        raise ToolError("there is no setting named %s (see list_settings)" % key)
    return "Set %s to %s" % (rows[key]["label"] or key, value), [settings_program(), "--set", key, value]


def build_get_volume(args):
    return "Read the volume", ["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"]


def build_set_volume(args):
    percent = int_arg(args, "percent", 0, 100)
    return "Set the volume to %d%%" % percent, ["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", "%d%%" % percent]


def build_set_mute(args):
    state = choice_arg(args, "state", ("on", "off", "toggle"))
    word = {"on": "1", "off": "0", "toggle": "toggle"}[state]
    return "Sound %s" % {"on": "muted", "off": "unmuted", "toggle": "mute toggled"}[state], \
        ["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", word]


def build_set_brightness(args):
    percent = int_arg(args, "percent", 1, 100)
    return "Set the screen brightness to %d%%" % percent, ["brightnessctl", "set", "%d%%" % percent]


def build_media(args):
    action = choice_arg(args, "action", ("play-pause", "play", "pause", "next", "previous"))
    return "Media: %s" % action, [sys.executable, "-S", SELF, "mpris", action]


def build_screenshot(args):
    mode = choice_arg(args, "mode", ("region", "screen"))
    return "Take a screenshot (%s)" % mode, [os.path.join(HERE, "wille-shot.sh"), mode]


def installed_apps() -> list:
    result = run([sys.executable, "-S", os.path.join(QS_DIR, "apps.py"), "--list"], timeout=30)
    if result is None or result.returncode != 0:
        return []
    try:
        listing = json.loads(result.stdout)
    except ValueError:
        return []
    return [a for a in listing if isinstance(a, dict) and a.get("id") and not a.get("hidden")]


def build_open_app(args):
    wanted = args.get("name")
    if not isinstance(wanted, str) or not wanted.strip() or len(wanted) > 80:
        raise ToolError("name must be the name of an application")
    wanted = wanted.strip().casefold()
    apps = installed_apps()
    exact = [a for a in apps if str(a.get("name", "")).casefold() == wanted]
    near = exact or [a for a in apps if wanted in str(a.get("name", "")).casefold()]
    if len(near) != 1:
        if not near:
            raise ToolError("no installed application matches %r" % args["name"])
        raise ToolError("several applications match: " + ", ".join(sorted(str(a["name"]) for a in near)[:8]))
    app = near[0]
    return "Open %s" % app.get("name", app["id"]), \
        [sys.executable, "-S", os.path.join(QS_DIR, "apps.py"), "--launch", str(app["id"])]


def build_lock(args):
    return "Lock the session", [os.path.join(QS_DIR, "lock.sh")]


def build_suspend(args):
    return "Suspend the computer", ["systemctl", "suspend"]


def schema(properties=None, required=None):
    return {"type": "object", "properties": properties or {}, "required": required or []}


# name: (description for the model, JSON schema, changes something, builder, runs detached)
TOOLS = {
    "list_settings": ("List the desktop settings you may change: key, label, allowed values, default.",
                      schema(), False, build_list_settings, False),
    "get_setting": ("Read the current value of one desktop setting.",
                    schema({"key": {"type": "string"}}, ["key"]), False, build_get_setting, False),
    "set_setting": ("Change one desktop setting. Use list_settings first to get the key and an allowed value.",
                    schema({"key": {"type": "string"}, "value": {"type": "string"}}, ["key", "value"]),
                    True, build_set_setting, False),
    "get_volume": ("Read the output volume.", schema(), False, build_get_volume, False),
    "set_volume": ("Set the output volume, 0 to 100 percent.",
                   schema({"percent": {"type": "integer"}}, ["percent"]), True, build_set_volume, False),
    "set_mute": ("Mute, unmute or toggle the output sound.",
                 schema({"state": {"type": "string", "enum": ["on", "off", "toggle"]}}, ["state"]),
                 True, build_set_mute, False),
    "set_brightness": ("Set the screen brightness, 1 to 100 percent.",
                       schema({"percent": {"type": "integer"}}, ["percent"]), True, build_set_brightness, False),
    "media_control": ("Control the music or video player.",
                      schema({"action": {"type": "string",
                                         "enum": ["play-pause", "play", "pause", "next", "previous"]}}, ["action"]),
                      True, build_media, False),
    "screenshot": ("Take a screenshot of a region the user draws, or of the whole screen.",
                   schema({"mode": {"type": "string", "enum": ["region", "screen"]}}, ["mode"]),
                   True, build_screenshot, True),
    "open_app": ("Open an installed application by its name.",
                 schema({"name": {"type": "string"}}, ["name"]), True, build_open_app, True),
    "lock_screen": ("Lock the session.", schema(), True, build_lock, True),
    "suspend": ("Suspend the computer.", schema(), True, build_suspend, True),
}


def clip(text: str, limit: int = MAX_TOOL_OUTPUT) -> str:
    text = (text or "").strip()
    return text if len(text) <= limit else text[:limit] + "\n[cut]"


def run_program(argv: list, detached: bool) -> str:
    if shutil.which(argv[0]) is None and not os.path.exists(argv[0]):
        return "failed: %s is not installed" % os.path.basename(argv[0])
    if detached:
        try:
            subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, start_new_session=True)
        except OSError as error:
            return "failed: %s" % error
        return "started"
    result = run(argv)
    if result is None:
        return "failed: no answer"
    if result.returncode != 0:
        return "failed (%d): %s" % (result.returncode, clip(result.stderr or result.stdout, 300))
    return "ok" + (": " + clip(result.stdout) if result.stdout.strip() else "")


def run_read_only(name: str, args: dict) -> str:
    """A tool that only reads: it runs at once."""
    describe, argv = TOOLS[name][3](args)
    if name == "list_settings":
        return "\n".join("%s | %s | values: %s | default: %s" % (r["key"], r["label"], r["values"], r["default"])
                         for r in usable_settings()) or "no settings found"
    return run_program(argv, False)
