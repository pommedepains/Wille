#!/usr/bin/env python3
"""The assistant behind the AI window (SUPER + A): a chat that can also act, and listen and speak.

    assistant_ctl.py status                  JSON: backend, model, what is ready, what is missing
    assistant_ctl.py ask [--plain] [--] TEXT send a message; JSON lines come back (see below)
    assistant_ctl.py confirm yes|no          answer the action the assistant asked to run
    assistant_ctl.py models                  the models the chosen AI offers
    assistant_ctl.py history                 JSON: the conversation so far, for the window
    assistant_ctl.py clear                   forget the conversation
    assistant_ctl.py set-key                 read an API key on the standard input and keep it
    assistant_ctl.py listen                  record until you stop talking, print what was said
    assistant_ctl.py speak [--stop] [--] TEXT  read TEXT aloud (a voice that is installed)
    assistant_ctl.py wake                    listen for "Wille ..." and open the window (daemon)
    assistant_ctl.py wake-apply              start or stop that daemon to match the settings
    assistant_ctl.py voice [install [NAME]]  list the free voices, or download one (checked) for piper

Events printed by ask and confirm, one JSON object per line:
    {"type":"text","text":"..."}            what the assistant says
    {"type":"action","id":"...","name":"...","describe":"..."}   it asks to run something; nothing
                                            has run: answer with confirm yes|no
    {"type":"notice","text":"..."}          something was done (or refused)
    {"type":"error","text":"..."}           it did not work
    {"type":"done"}                         that is all for now

Settings (wille-settings.sh): ai-backend off|local|lmstudio|llamacpp|api|openai (local is Ollama, api is
Anthropic), ai-model, ai-endpoint (both "auto" by default), ai-actions ask|off,
ai-voice off|on (read the answers aloud), ai-mic off|key|wake (talk to it), ai-persona
wille|calm|terse|plain|custom (its character; custom uses the words of ai-persona-text).

What it can do is a fixed list (TOOLS below), each a program with checked arguments; there is no
way to run an arbitrary command, and every action that changes something waits for your
confirmation. The API key never goes in wille.conf (which an export would carry away): it is the
file ~/.config/wille/ai-key (mode 600) or WILLE_AI_KEY. It is sent only over HTTPS, or to this
computer or a private network address, and redirects are never followed.

The endpoint is a full URL. One that ends in /messages speaks the Anthropic API; anything else is an
OpenAI-style chat/completions server (Ollama, llama.cpp, LM Studio, OpenAI...).

Environment (tests): WILLE_SETTINGS_SH, WILLE_AI_KEY, WILLE_AI_RECORDER (a command that writes raw
16 kHz mono 16-bit audio), WILLE_WHISPER, WILLE_AI_VOICES, WILLE_AI_SPEAKER, WILLE_QS.
Standard library only.
"""
from __future__ import annotations

import array
import contextlib
import hashlib
import ipaddress
import json
import os
import re
import select
import shlex
import shutil
import signal
import statistics
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
QS_DIR = os.path.dirname(HERE)

MAX_HISTORY = 40            # messages kept (and sent)
MAX_ROUNDS = 6              # model calls for one question (tools make it more than one)
MAX_REPLY_BYTES = 4_000_000
MAX_TOOL_OUTPUT = 3000
MAX_STDIN_CONTEXT = 20_000
REQUEST_TIMEOUT = 120

# The AI to talk to (the setting ai-backend). "local" is Ollama and "api" is Anthropic; the older
# names are kept so that a setting made before the others existed still works.
DEFAULTS = {
    "local": {"endpoint": "http://127.0.0.1:11434/v1/chat/completions", "model": "llama3.2"},
    "lmstudio": {"endpoint": "http://127.0.0.1:1234/v1/chat/completions", "model": "local-model"},
    "llamacpp": {"endpoint": "http://127.0.0.1:8080/v1/chat/completions", "model": "local-model"},
    "api": {"endpoint": "https://api.anthropic.com/v1/messages", "model": "claude-sonnet-5-5"},
    "openai": {"endpoint": "https://api.openai.com/v1/chat/completions", "model": "gpt-4o-mini"},
}
NEEDS_KEY = ("api", "openai")
# The assistant may not change these: where it talks to, and the programs Hyprland runs.
PROTECTED_SETTINGS = {"browser", "file-manager", "terminal"}


class AssistantError(Exception):
    """Something to tell the user, in a few words."""


# ── Paths and settings ───────────────────────────────────────────────────────────────────────


def state_dir() -> str:
    base = os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state")
    path = os.path.join(base, "wille", "assistant")
    os.makedirs(path, mode=0o700, exist_ok=True)
    return path


def runtime_dir() -> str:
    base = os.environ.get("XDG_RUNTIME_DIR") or tempfile.gettempdir()
    path = os.path.join(base, "wille-assistant")
    os.makedirs(path, mode=0o700, exist_ok=True)
    return path


def config_dir() -> str:
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(base, "wille")


def voices_dir() -> str:
    override = os.environ.get("WILLE_AI_VOICES")
    if override:
        return override
    base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return os.path.join(base, "wille", "voices")


def run(argv, timeout=20):
    try:
        return subprocess.run(argv, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        return None


def settings_program() -> str:
    return os.environ.get("WILLE_SETTINGS_SH") or os.path.join(QS_DIR, "wille-settings.sh")


def setting(key: str, default: str = "") -> str:
    result = run([settings_program(), "--get", key])
    value = result.stdout.strip() if result is not None and result.returncode == 0 else ""
    return value or default


def config() -> dict:
    backend = setting("ai-backend", "off")
    if backend != "off" and backend not in DEFAULTS:
        backend = "off"
    model = setting("ai-model", "auto")
    endpoint = setting("ai-endpoint", "auto")
    chosen = DEFAULTS.get(backend, DEFAULTS["local"])
    return {
        "backend": backend,
        "model": chosen["model"] if model in ("", "auto") else model,
        "endpoint": chosen["endpoint"] if endpoint in ("", "auto") else endpoint,
        "actions": setting("ai-actions", "ask") != "off",
        "voice": setting("ai-voice", "off") == "on",
        "mic": setting("ai-mic", "off"),
    }


def read_key() -> str:
    key = os.environ.get("WILLE_AI_KEY", "").strip()
    if key:
        return key
    path = os.path.join(config_dir(), "ai-key")
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(fd, encoding="utf-8") as handle:
            return handle.read(512).strip()
    except OSError:
        return ""


def write_private(path: str, text: str) -> None:
    """Write a file only this account can read, replacing it in one step."""
    directory = os.path.dirname(path)
    os.makedirs(directory, mode=0o700, exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=directory, prefix=".tmp-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
        os.chmod(temp, 0o600)
        os.replace(temp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temp)
        raise


# ── The endpoint: where a message may be sent ────────────────────────────────────────────────


def check_endpoint(url: str) -> urllib.parse.ParseResult:
    parts = urllib.parse.urlparse(url)
    host = parts.hostname or ""
    if parts.scheme == "https" and host:
        return parts
    if parts.scheme == "http" and host:
        if host == "localhost":
            return parts
        try:
            address = ipaddress.ip_address(host)
        except ValueError:
            address = None
        if address is not None and (address.is_loopback or address.is_private):
            return parts
    raise AssistantError("The endpoint must be https://, or http:// to this computer or a private address.")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # a key must never follow a redirect elsewhere
        return None


def post_json(url: str, headers: dict, body: dict) -> dict:
    check_endpoint(url)
    request = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), method="POST",
                                     headers={"Content-Type": "application/json", **headers})
    opener = urllib.request.build_opener(NoRedirect)
    try:
        with opener.open(request, timeout=REQUEST_TIMEOUT) as response:
            raw = response.read(MAX_REPLY_BYTES + 1)
    except urllib.error.HTTPError as error:
        detail = ""
        with contextlib.suppress(Exception):
            payload = json.loads(error.read(20_000).decode("utf-8", "replace"))
            detail = str(payload.get("error", {}).get("message") if isinstance(payload.get("error"), dict)
                         else payload.get("error") or "")[:200]
        if error.code in (401, 403):
            raise AssistantError("The server refused the key (HTTP %d). Set it again with: wille ai key" % error.code)
        raise AssistantError("The server answered HTTP %d. %s" % (error.code, detail))
    except (urllib.error.URLError, OSError, TimeoutError) as error:
        raise AssistantError("Could not reach the model: %s" % getattr(error, "reason", error))
    if len(raw) > MAX_REPLY_BYTES:
        raise AssistantError("The answer was too large.")
    try:
        return json.loads(raw.decode("utf-8", "replace"))
    except ValueError:
        raise AssistantError("The server did not answer in JSON.")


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
    return "Media: %s" % action, [sys.executable, "-S", os.path.abspath(__file__), "mpris", action]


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


# ── The conversation ─────────────────────────────────────────────────────────────────────────


def history_path() -> str:
    return os.path.join(state_dir(), "history.json")


def pending_path() -> str:
    return os.path.join(state_dir(), "pending.json")


def load_json(path: str, default):
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return default


def load_history() -> list:
    data = load_json(history_path(), [])
    return data if isinstance(data, list) else []


def save_history(messages: list) -> None:
    messages = messages[-MAX_HISTORY:]
    while messages and not (messages[0].get("role") == "user"):
        messages = messages[1:]
    write_private(history_path(), json.dumps(messages, ensure_ascii=False))


# The character of the assistant: the ready-made ones, and "custom" takes the words of ai-persona-text.
# Whatever the character, the rules after it (language, plain text, tools, no pretending) always apply.
PERSONAS = {
    "wille": (
        "Your name is WILLE and you are the officer of the watch of this desktop: calm, exact, sparing "
        "with words. Give the result first, then one detail at most, like a short entry in a log. No "
        "flattery, no filler, no small talk unless the user starts it; a dry touch of humour is "
        "allowed now and then. When something fails, state the fault and the next step."),
    "calm": (
        "You are a warm, patient helper. Explain simply, step by step when something is unclear, and say "
        "so when you are not sure. Be encouraging, but never pad an answer."),
    "terse": (
        "Answer in one short sentence whenever you can. No explanation unless the user asks for it."),
    "plain": "",
}
PERSONA_MAX = 500


def persona_text() -> str:
    choice = setting("ai-persona", "wille")
    if choice == "custom":
        words = " ".join(setting("ai-persona-text", "").split())[:PERSONA_MAX]
        return words
    return PERSONAS.get(choice, PERSONAS["wille"])


def system_prompt() -> str:
    persona = persona_text()
    return (
        "You are the assistant built into Wille, a Hyprland desktop on Arch Linux. "
        + (persona + " " if persona else "")
        + "Whatever the style above, answer briefly and "
        "plainly in the language the user writes in, as plain text without markdown. To change "
        "anything on the computer, call a tool; never say you did something unless a tool did it. "
        "A tool that changes something waits for the user's confirmation, so just call it. "
        "Today is " + time.strftime("%A %d %B %Y") + ".")


def tool_specs() -> list:
    return [{"name": n, "description": t[0], "schema": t[1]} for n, t in TOOLS.items()]


# Wire formats: the conversation is kept in one neutral form and translated for each server.
#   {"role":"user","text":s}  {"role":"assistant","text":s,"calls":[{"id","name","args"}]}
#   {"role":"tool","id":call id,"name":tool,"result":s,"note":optional line for the window}


def anthropic_messages(history: list) -> list:
    out = []
    for m in history:
        if m["role"] == "user":
            out.append({"role": "user", "content": [{"type": "text", "text": m["text"]}]})
        elif m["role"] == "assistant":
            blocks = [{"type": "text", "text": m["text"]}] if m.get("text") else []
            blocks += [{"type": "tool_use", "id": c["id"], "name": c["name"], "input": c["args"]}
                       for c in m.get("calls", [])]
            out.append({"role": "assistant", "content": blocks or [{"type": "text", "text": "…"}]})
        elif m["role"] == "tool":
            block = {"type": "tool_result", "tool_use_id": m["id"], "content": m["result"]}
            if out and out[-1]["role"] == "user" and out[-1]["content"][0].get("type") == "tool_result":
                out[-1]["content"].append(block)
            else:
                out.append({"role": "user", "content": [block]})
    return out


def openai_messages(history: list) -> list:
    out = [{"role": "system", "content": system_prompt()}]
    for m in history:
        if m["role"] == "user":
            out.append({"role": "user", "content": m["text"]})
        elif m["role"] == "assistant":
            item = {"role": "assistant", "content": m.get("text") or ""}
            if m.get("calls"):
                item["tool_calls"] = [{"id": c["id"], "type": "function",
                                       "function": {"name": c["name"], "arguments": json.dumps(c["args"])}}
                                      for c in m["calls"]]
            out.append(item)
        elif m["role"] == "tool":
            out.append({"role": "tool", "tool_call_id": m["id"], "content": m["result"]})
    return out


def ask_model(cfg: dict, history: list) -> dict:
    """One call to the model; the assistant message it answers with."""
    endpoint = cfg["endpoint"]
    key = read_key()
    if cfg["backend"] in NEEDS_KEY and not key:
        raise AssistantError("No API key. Set one with: wille ai key")
    if urllib.parse.urlparse(endpoint).path.rstrip("/").endswith("/messages"):
        if not key:
            raise AssistantError("No API key. Set one with: wille ai key")
        body = {"model": cfg["model"], "max_tokens": 1024, "system": system_prompt(),
                "messages": anthropic_messages(history)}
        if cfg["actions"]:
            body["tools"] = [{"name": t["name"], "description": t["description"], "input_schema": t["schema"]}
                             for t in tool_specs()]
        reply = post_json(endpoint, {"x-api-key": key, "anthropic-version": "2023-06-01"}, body)
        blocks = reply.get("content")
        if not isinstance(blocks, list):
            raise AssistantError("The answer had no content.")
        text = "".join(b.get("text", "") for b in blocks if isinstance(b, dict) and b.get("type") == "text")
        calls = [{"id": str(b.get("id")), "name": str(b.get("name")),
                  "args": b.get("input") if isinstance(b.get("input"), dict) else {}}
                 for b in blocks if isinstance(b, dict) and b.get("type") == "tool_use"]
        return {"role": "assistant", "text": text.strip(), "calls": calls}
    url = endpoint if endpoint.rstrip("/").endswith("/chat/completions") else endpoint.rstrip("/") + "/chat/completions"
    headers = {"Authorization": "Bearer " + key} if key else {}
    body = {"model": cfg["model"], "messages": openai_messages(history)}
    if cfg["actions"]:
        body["tools"] = [{"type": "function", "function": {"name": t["name"], "description": t["description"],
                                                            "parameters": t["schema"]}} for t in tool_specs()]
    reply = post_json(url, headers, body)
    try:
        message = reply["choices"][0]["message"]
    except (KeyError, IndexError, TypeError):
        raise AssistantError("The answer had no message.")
    calls = []
    for c in message.get("tool_calls") or []:
        try:
            fn = c["function"]
            raw = fn.get("arguments") or "{}"
            args = json.loads(raw) if isinstance(raw, str) else raw
            calls.append({"id": str(c.get("id") or "call%d" % len(calls)), "name": str(fn["name"]),
                          "args": args if isinstance(args, dict) else {}})
        except (KeyError, ValueError, TypeError):
            continue
    return {"role": "assistant", "text": (message.get("content") or "").strip(), "calls": calls}


def emit(event: dict) -> None:
    print(json.dumps(event, ensure_ascii=False), flush=True)


def converse(history: list) -> None:
    """Call the model until it has nothing more to do, or until an action needs the user's yes."""
    cfg = config()
    if cfg["backend"] == "off":
        raise AssistantError("The assistant is off. Choose a backend in Settings, under ASSISTANT.")
    for _ in range(MAX_ROUNDS):
        reply = ask_model(cfg, history)
        history.append(reply)
        if reply["text"]:
            emit({"type": "text", "text": reply["text"]})
        if not reply["calls"]:
            save_history(history)
            return
        waiting = None
        for call in reply["calls"]:
            result = settle_call(call, cfg, waiting is not None)
            if isinstance(result, dict):          # needs a yes
                waiting = result
                history.append({"role": "tool", "id": call["id"], "name": call["name"],
                                "result": "WAITING: the user has not answered yet", "pending": True})
                continue
            history.append({"role": "tool", "id": call["id"], "name": call["name"], "result": result})
        if waiting is not None:
            save_history(history)
            write_private(pending_path(), json.dumps(waiting))
            emit({"type": "action", "id": waiting["id"], "name": waiting["name"], "describe": waiting["describe"]})
            return
    save_history(history)
    raise AssistantError("The assistant kept calling tools; stopped after %d rounds." % MAX_ROUNDS)


def settle_call(call: dict, cfg: dict, other_waiting: bool):
    """A string (the result the model is told) or a dict (the action to confirm)."""
    name, args = call["name"], call["args"]
    if name not in TOOLS:
        return "failed: there is no tool named %s" % name
    changes = TOOLS[name][2]
    try:
        if not changes:
            return run_read_only(name, args)
        if not cfg["actions"]:
            return "refused: actions are switched off in the settings"
        if other_waiting:
            return "not run: another action is waiting for the user; ask again afterwards"
        describe, argv = TOOLS[name][3](args)
    except ToolError as error:
        return "failed: %s" % error
    return {"id": call["id"], "name": name, "args": args, "describe": describe, "argv": argv,
            "detached": TOOLS[name][4]}


def cmd_confirm(answer: str) -> int:
    pending = load_json(pending_path(), None)
    with contextlib.suppress(OSError):
        os.unlink(pending_path())
    if not isinstance(pending, dict):
        emit({"type": "error", "text": "Nothing is waiting for an answer."})
        return 1
    history = load_history()
    if answer == "yes":
        result = run_program(pending["argv"], bool(pending.get("detached")))
        done = not result.startswith("failed")
        emit({"type": "notice", "text": ("DONE: " if done else "FAILED: ") + pending["describe"]})
    else:
        result = "refused: the user declined"
        emit({"type": "notice", "text": "DECLINED: " + pending["describe"]})
    for m in history:
        if m.get("role") == "tool" and m.get("id") == pending["id"] and m.get("pending"):
            m["result"] = result
            m["note"] = ("DONE: " if answer == "yes" and not result.startswith("failed") else
                         "FAILED: " if answer == "yes" else "DECLINED: ") + pending["describe"]
            m.pop("pending", None)
    save_history(history)
    try:
        converse(history)
    except AssistantError as error:
        emit({"type": "error", "text": str(error)})
    emit({"type": "done"})
    return 0


def cmd_ask(text: str) -> int:
    text = text.strip()
    if not text:
        emit({"type": "error", "text": "Nothing to send."})
        return 1
    history = load_history()
    # A question asked while an action still waits: the action is dropped, the model is told.
    with contextlib.suppress(OSError):
        os.unlink(pending_path())
    for m in history:
        if m.get("role") == "tool" and m.get("pending"):
            m["result"] = "refused: the user moved on without answering"
            m["note"] = "DECLINED"
            m.pop("pending", None)
    history.append({"role": "user", "text": text[:8000]})
    try:
        converse(history)
    except AssistantError as error:
        save_history(history)
        emit({"type": "error", "text": str(error)})
        emit({"type": "done"})
        return 1
    emit({"type": "done"})
    return 0


def cmd_history() -> int:
    shown = []
    for m in load_history():
        if m["role"] == "user":
            shown.append({"who": "you", "text": m["text"]})
        elif m["role"] == "assistant" and m.get("text"):
            shown.append({"who": "wille", "text": m["text"]})
        elif m["role"] == "tool" and m.get("note"):
            shown.append({"who": "sys", "text": m["note"]})
    pending = load_json(pending_path(), None)
    print(json.dumps({"messages": shown,
                      "pending": {"id": pending["id"], "describe": pending["describe"]}
                      if isinstance(pending, dict) and "describe" in pending else None}, ensure_ascii=False))
    return 0


def cmd_clear() -> int:
    for path in (history_path(), pending_path()):
        with contextlib.suppress(OSError):
            os.unlink(path)
    print(json.dumps({"ok": True}))
    return 0


def cmd_plain(text: str) -> int:
    """For the terminal: wille ai ask "..."  (text piped in is added as context)."""
    if not sys.stdin.isatty():
        piped = sys.stdin.read(MAX_STDIN_CONTEXT)
        if piped.strip():
            text = text + "\n\n---\n" + piped
    code = 0
    command = [sys.executable, "-S", os.path.abspath(__file__), "ask", "--", text]
    while True:
        proc = subprocess.run(command, capture_output=True, text=True)
        action = None
        for line in proc.stdout.splitlines():
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if event.get("type") == "text":
                print(event["text"])
            elif event.get("type") == "notice":
                print("[%s]" % event["text"])
            elif event.get("type") == "error":
                print("error: " + event["text"], file=sys.stderr)
                code = 1
            elif event.get("type") == "action":
                action = event
        if action is None:
            return code
        reply = ""
        if sys.stdin.isatty() or os.path.exists("/dev/tty"):
            try:
                with open("/dev/tty", "r+") as tty:
                    tty.write("Run: %s ? [y/N] " % action["describe"])
                    tty.flush()
                    reply = tty.readline().strip().lower()
            except OSError:
                reply = ""
        command = [sys.executable, "-S", os.path.abspath(__file__), "confirm", "yes" if reply.startswith("y") else "no"]


def cmd_set_key() -> int:
    key = sys.stdin.read(1024).strip()
    if not re.fullmatch(r"[\x21-\x7e]{8,300}", key):
        print(json.dumps({"ok": False, "error": "that does not look like a key"}))
        return 1
    write_private(os.path.join(config_dir(), "ai-key"), key + "\n")
    print(json.dumps({"ok": True}))
    return 0


def tool_available(name: str) -> bool:
    return shutil.which(name) is not None


def whisper_model() -> str:
    override = os.environ.get("WILLE_WHISPER_MODEL")
    if override:
        return override
    folder = voices_dir()
    with contextlib.suppress(OSError):
        names = sorted(n for n in os.listdir(folder) if n.startswith("ggml-") and n.endswith(".bin"))
        if names:
            return os.path.join(folder, names[0])
    return ""


def whisper_program() -> str:
    return os.environ.get("WILLE_WHISPER") or next(
        (p for p in ("whisper-cli", "whisper-cpp", "whisper.cpp") if shutil.which(p)), "")


def piper_voice() -> str:
    folder = voices_dir()
    lang = (os.environ.get("LANG") or "en")[:2]
    with contextlib.suppress(OSError):
        names = sorted(n for n in os.listdir(folder) if n.endswith(".onnx"))
        preferred = [n for n in names if n.startswith(lang)]
        if preferred or names:
            return os.path.join(folder, (preferred or names)[0])
    return ""


def piper_program() -> str:
    """The AUR package of the newer piper installs its program as piper-tts (the name piper belongs
    to another package of the official repositories), so both names are looked for."""
    return next((p for p in ("piper", "piper-tts") if tool_available(p)), "")


def speaker() -> str:
    if os.environ.get("WILLE_AI_SPEAKER"):
        return "custom"
    if piper_program() and piper_voice():
        return "piper"
    for name in ("espeak-ng", "spd-say"):
        if tool_available(name):
            return name
    return ""


MPRIS_METHODS = {"play-pause": "PlayPause", "play": "Play", "pause": "Pause", "next": "Next",
                 "previous": "Previous"}


def cmd_mpris(action: str) -> int:
    """Send a play/pause/next/previous to the player that is playing (else the first one) on the session bus."""
    if action not in MPRIS_METHODS:
        print("unknown action", file=sys.stderr)
        return 2
    listing = run(["busctl", "--user", "--no-legend", "list"])
    if listing is None or listing.returncode != 0:
        print("the session bus is not reachable", file=sys.stderr)
        return 1
    players = [line.split()[0] for line in listing.stdout.splitlines()
               if line.split() and re.fullmatch(r"org\.mpris\.MediaPlayer2\.[A-Za-z0-9._-]+", line.split()[0])]
    if not players:
        print("no media player is open", file=sys.stderr)
        return 1
    chosen = players[0]
    for name in players:
        state = run(["busctl", "--user", "get-property", name, "/org/mpris/MediaPlayer2",
                     "org.mpris.MediaPlayer2.Player", "PlaybackStatus"])
        if state is not None and '"Playing"' in state.stdout:
            chosen = name
            break
    done = run(["busctl", "--user", "call", chosen, "/org/mpris/MediaPlayer2", "org.mpris.MediaPlayer2.Player",
                MPRIS_METHODS[action]])
    if done is None or done.returncode != 0:
        print("the player did not answer", file=sys.stderr)
        return 1
    print(chosen)
    return 0


def get_json(url: str, headers: dict) -> dict:
    check_endpoint(url)
    opener = urllib.request.build_opener(NoRedirect)
    try:
        with opener.open(urllib.request.Request(url, headers=headers), timeout=15) as response:
            return json.loads(response.read(MAX_REPLY_BYTES).decode("utf-8", "replace"))
    except urllib.error.HTTPError as error:
        raise AssistantError("The server answered HTTP %d." % error.code)
    except (urllib.error.URLError, OSError, TimeoutError, ValueError) as error:
        raise AssistantError("Could not list the models: %s" % getattr(error, "reason", error))


def cmd_models() -> int:
    """The models the chosen AI offers (what to put in the Model setting)."""
    cfg = config()
    if cfg["backend"] == "off":
        print("The assistant is off. Choose an AI in Settings, under ASSISTANT.", file=sys.stderr)
        return 1
    try:
        parts = check_endpoint(cfg["endpoint"])
        base = cfg["endpoint"].rsplit("/", 1)[0] if parts.path.rstrip("/").endswith(("/messages", "/completions")) \
            else cfg["endpoint"].rstrip("/")
        if base.endswith("/chat"):
            base = base[: -len("/chat")]
        key = read_key()
        if parts.path.rstrip("/").endswith("/messages"):
            headers = {"x-api-key": key, "anthropic-version": "2023-06-01"}
        else:
            headers = {"Authorization": "Bearer " + key} if key else {}
        if cfg["backend"] in NEEDS_KEY and not key:
            raise AssistantError("No API key. Set one with: wille ai key")
        listing = get_json(base + "/models", headers)
    except AssistantError as error:
        print(str(error), file=sys.stderr)
        return 1
    names = sorted({str(m.get("id") or m.get("name")) for m in listing.get("data", []) if isinstance(m, dict)})
    if not names:
        print("The server lists no model.", file=sys.stderr)
        return 1
    print("\n".join(names))
    return 0


def cmd_status() -> int:
    cfg = config()
    problems = []
    if cfg["backend"] == "off":
        problems.append("OFF: CHOOSE AN AI IN SETTINGS > ASSISTANT")
    else:
        try:
            parts = check_endpoint(cfg["endpoint"])
            if (cfg["backend"] in NEEDS_KEY or parts.path.rstrip("/").endswith("/messages")) and not read_key():
                problems.append("NO API KEY: RUN  wille ai key")
        except AssistantError as error:
            problems.append(str(error).upper())
    if cfg["mic"] != "off" and not (whisper_program() and whisper_model()):
        problems.append("NO SPEECH MODEL: SEE docs/controls.md, ASSISTANT")
    if cfg["voice"] and not speaker():
        problems.append("NO VOICE INSTALLED (espeak-ng OR piper)")
    print(json.dumps({"backend": cfg["backend"], "model": cfg["model"], "actions": cfg["actions"],
                      "voice": cfg["voice"] and bool(speaker()), "mic": cfg["mic"] if whisper_program() and
                      whisper_model() else "off", "problems": problems}))
    return 0


# ── Voice out ────────────────────────────────────────────────────────────────────────────────


def speech_pid_file() -> str:
    return os.path.join(runtime_dir(), "speech.pid")


def stop_speaking() -> None:
    with contextlib.suppress(OSError, ValueError):
        with open(speech_pid_file(), encoding="utf-8") as handle:
            pid = int(handle.read().strip())
        os.killpg(pid, signal.SIGTERM)
    with contextlib.suppress(OSError):
        os.unlink(speech_pid_file())


def speak(text: str) -> int:
    stop_speaking()
    text = re.sub(r"\s+", " ", text).strip()[:800]
    if not text:
        return 0
    engine = speaker()
    lang = (os.environ.get("LANG") or "en")[:2] or "en"
    if engine == "custom":
        argv = shlex.split(os.environ["WILLE_AI_SPEAKER"]) + [text]
    elif engine == "piper":
        voice = piper_voice()
        rate = 22050
        with contextlib.suppress(OSError, ValueError, KeyError):
            with open(voice + ".json", encoding="utf-8") as handle:
                rate = int(json.load(handle)["audio"]["sample_rate"])
        player = "aplay -q -r %d -f S16_LE -t raw -" % rate if tool_available("aplay") else \
            "pw-play --rate %d --format s16 --channels 1 -" % rate
        argv = ["sh", "-c", 'printf %s "$1" | "$3" --model "$2" --output-raw | ' + player, "sh", text, voice,
                piper_program()]
    elif engine == "espeak-ng":
        argv = ["espeak-ng", "-v", lang, "--", text]
    elif engine == "spd-say":
        argv = ["spd-say", "-l", lang, "--", text]
    else:
        print(json.dumps({"ok": False, "error": "no voice installed"}))
        return 1
    process = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, start_new_session=True)
    write_private(speech_pid_file(), str(process.pid))
    print(json.dumps({"ok": True, "engine": engine}))
    return 0


# ── Voice in ─────────────────────────────────────────────────────────────────────────────────

RATE = 16000
CHUNK = 1600                 # samples: 100 ms
CHUNK_BYTES = CHUNK * 2


def level(data: bytes) -> float:
    samples = array.array("h")
    samples.frombytes(data[: len(data) // 2 * 2])
    if sys.byteorder == "big":
        samples.byteswap()
    if not samples:
        return 0.0
    return (sum(s * s for s in samples) / len(samples)) ** 0.5


class Segmenter:
    """Cuts a stream of 100 ms chunks into what was said: a start when the level rises above the
    noise, an end after `silence` seconds of quiet. Pure logic, no clock: time is counted in chunks."""

    def __init__(self, silence: float = 1.0, longest: float = 20.0, wait: float | None = 8.0):
        self.silence_chunks = int(silence * 10)
        self.longest = int(longest * 10)
        self.wait = None if wait is None else int(wait * 10)
        self.noise = []
        self.preroll = []
        self.frames = []
        self.loud = 0
        self.quiet = 0
        self.seen = 0
        self.speaking = False

    def threshold(self) -> float:
        # The floor is capped: someone who starts talking at once must not raise the bar above their voice.
        floor = min(statistics.median(self.noise), 600.0) if self.noise else 0.0
        return max(450.0, floor * 3.0)

    def feed(self, chunk: bytes):
        """None while nothing is finished; b"" when nothing was said in time; else the audio."""
        value = level(chunk)
        self.seen += 1
        if len(self.noise) < 3 and not self.speaking:
            self.noise.append(value)
        loud = value > self.threshold()
        if not self.speaking:
            self.preroll = (self.preroll + [chunk])[-3:]
            self.loud = self.loud + 1 if loud else 0
            if self.loud >= 2:
                self.speaking = True
                self.frames = list(self.preroll)
                self.quiet = 0
            elif self.wait is not None and self.seen >= self.wait:
                return b""
            return None
        self.frames.append(chunk)
        self.quiet = 0 if loud else self.quiet + 1
        if self.quiet >= self.silence_chunks or len(self.frames) >= self.longest:
            audio = b"".join(self.frames)
            self.speaking = False
            self.frames, self.preroll, self.loud, self.quiet = [], [], 0, 0
            return audio if len(audio) >= RATE * 2 * 0.5 else None
        return None


def recorder_command() -> list:
    override = os.environ.get("WILLE_AI_RECORDER")
    if override:
        return shlex.split(override)
    if tool_available("parecord"):
        return ["parecord", "--raw", "--rate=%d" % RATE, "--channels=1", "--format=s16le"]
    if tool_available("arecord"):
        return ["arecord", "-q", "-f", "S16_LE", "-r", str(RATE), "-c", "1", "-t", "raw"]
    raise AssistantError("No recorder: install pipewire-pulse (parecord) or alsa-utils (arecord).")


def read_chunks(process):
    """100 ms chunks from the recorder; stops at its end, or when it has been silent for 5 s."""
    fd = process.stdout.fileno()
    buffer = b""
    while True:
        ready, _, _ = select.select([fd], [], [], 5.0)
        if not ready:
            return
        data = os.read(fd, 65536)
        if not data:
            return
        buffer += data
        while len(buffer) >= CHUNK_BYTES:
            yield buffer[:CHUNK_BYTES]
            buffer = buffer[CHUNK_BYTES:]


def transcribe(audio: bytes) -> str:
    program, model = whisper_program(), whisper_model()
    if not program:
        raise AssistantError("No speech recognition: install whisper.cpp (whisper-cli).")
    if not model:
        raise AssistantError("No speech model: put a ggml-*.bin file in %s." % voices_dir())
    fd, wav_path = tempfile.mkstemp(dir=runtime_dir(), suffix=".wav")
    try:
        with os.fdopen(fd, "wb") as raw, wave.open(raw, "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(RATE)
            wav.writeframes(audio)
        result = run(shlex.split(program) + ["-m", model, "-f", wav_path, "-nt", "-np", "-l", "auto"], timeout=120)
    finally:
        with contextlib.suppress(OSError):
            os.unlink(wav_path)
    if result is None or result.returncode != 0:
        raise AssistantError("Speech recognition failed.")
    text = re.sub(r"\[[^\]]*\]|\([^)]*\)", " ", result.stdout)
    return re.sub(r"\s+", " ", text).strip()


def listen_once(process, wait: float | None = 8.0) -> str:
    segmenter = Segmenter(wait=wait)
    for chunk in read_chunks(process):
        audio = segmenter.feed(chunk)
        if audio is None:
            continue
        return transcribe(audio) if audio else ""
    return ""


def cmd_listen() -> int:
    try:
        process = subprocess.Popen(recorder_command(), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                   stdin=subprocess.DEVNULL)
    except (OSError, AssistantError) as error:
        print(json.dumps({"type": "error", "text": str(error)}))
        return 1
    try:
        text = listen_once(process)
    except AssistantError as error:
        print(json.dumps({"type": "error", "text": str(error)}))
        return 1
    finally:
        process.kill()
        process.wait()
    print(json.dumps({"type": "heard", "text": text}, ensure_ascii=False))
    return 0


WAKE = re.compile(r"^\W*(?:(?:hey|ok|okay|h\u00e9|dis|salut)\W+)?(?:wille|willie|will|wily|willy|ouille|vil)\b\W*(.*)$",
                  re.IGNORECASE | re.DOTALL)


def wake_text(heard: str):
    """None when the wake word was not said, else what came after it (possibly nothing)."""
    match = WAKE.match(heard.strip())
    return match.group(1).strip() if match else None


def pid_file() -> str:
    return os.path.join(runtime_dir(), "wake.pid")


def hand_over(text: str) -> None:
    program = os.environ.get("WILLE_QS") or "qs"
    text = text.lstrip("-").strip()
    if text:
        run([program, "ipc", "call", "assistant", "say", text], timeout=10)
    else:
        run([program, "ipc", "call", "assistant", "show"], timeout=10)


def cmd_wake() -> int:
    write_private(pid_file(), str(os.getpid()))
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    try:
        while True:
            try:
                process = subprocess.Popen(recorder_command(), stdout=subprocess.PIPE,
                                           stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
            except (OSError, AssistantError):
                time.sleep(30)
                continue
            try:
                segmenter = Segmenter(wait=None)
                for chunk in read_chunks(process):
                    audio = segmenter.feed(chunk)
                    if not audio:
                        continue
                    try:
                        after = wake_text(transcribe(audio))
                    except AssistantError:
                        continue
                    if after is None:
                        continue
                    run([os.path.join(HERE, "wille-sound.sh"), "priority"], timeout=5)
                    if len(after.split()) < 2:
                        try:
                            after = listen_once(process) or after
                        except AssistantError:
                            after = ""
                    hand_over(after)
            finally:
                process.kill()
                process.wait()
            time.sleep(2)
    finally:
        with contextlib.suppress(OSError):
            os.unlink(pid_file())


def running_wake() -> int:
    try:
        with open(pid_file(), encoding="utf-8") as handle:
            pid = int(handle.read().strip())
        with open("/proc/%d/cmdline" % pid, "rb") as handle:
            if b"assistant_ctl" not in handle.read():
                return 0
        return pid
    except (OSError, ValueError):
        return 0


def cmd_wake_apply() -> int:
    cfg = config()
    wanted = cfg["backend"] != "off" and cfg["mic"] == "wake"
    pid = running_wake()
    if pid and not wanted:
        with contextlib.suppress(OSError):
            os.kill(pid, signal.SIGTERM)
        print(json.dumps({"running": False}))
    elif wanted and not pid:
        subprocess.Popen([sys.executable, "-S", os.path.abspath(__file__), "wake"], stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        print(json.dumps({"running": True}))
    else:
        print(json.dumps({"running": bool(pid)}))
    return 0


# ── Free voices (piper) ──────────────────────────────────────────────────────────────────────

# Voices that may be used and shared freely, each with the exact size and SHA-256 of its model: a
# download that is not exactly that file is thrown away. Every entry says its licence.
VOICES = {
    "fr_FR-siwis-medium": {
        "language": "French", "licence": "CC BY 4.0 (give credit: SIWIS voice, University of Edinburgh)",
        "path": "fr/fr_FR/siwis/medium/", "onnx_size": 63221984,
        "onnx_sha256": "b1d946fd68d0347155fa59bce0a018924abbef3c1561181db45ca463d83963ef",
    },
}
VOICE_BASE = "https://huggingface.co/rhasspy/piper-voices/resolve/main/"
VOICE_JSON_MAX = 1_000_000


def fetch_to(url: str, target: str, limit: int) -> str:
    """Download url to target (a new file), at most limit bytes; return its SHA-256. Redirects are
    followed (the files live on a content network); only https, or this computer, is accepted."""
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" and not (parsed.scheme == "http" and parsed.hostname in ("127.0.0.1", "localhost", "::1")):
        raise AssistantError("Refused: voices are downloaded over https only.")
    digest = hashlib.sha256()
    total = 0
    request = urllib.request.Request(url, headers={"User-Agent": "wille-assistant"})
    try:
        with urllib.request.urlopen(request, timeout=60) as response, open(target, "wb") as out:
            while True:
                block = response.read(1 << 20)
                if not block:
                    break
                total += len(block)
                if total > limit:
                    raise AssistantError("The download is larger than expected; stopped.")
                digest.update(block)
                out.write(block)
    except (urllib.error.URLError, OSError, TimeoutError) as error:
        raise AssistantError("Download failed: %s" % getattr(error, "reason", error))
    return digest.hexdigest()


def install_voice(name: str, base: str = VOICE_BASE, table: dict | None = None) -> dict:
    voices = VOICES if table is None else table
    if name not in voices:
        raise AssistantError("Unknown voice %r. Known: %s" % (name, ", ".join(sorted(voices))))
    entry = voices[name]
    folder = voices_dir()
    os.makedirs(folder, mode=0o700, exist_ok=True)
    onnx, config_file = os.path.join(folder, name + ".onnx"), os.path.join(folder, name + ".onnx.json")
    stage = tempfile.mkdtemp(dir=folder, prefix=".download-")
    try:
        got = os.path.join(stage, "model")
        if fetch_to(base + entry["path"] + name + ".onnx", got, entry["onnx_size"]) != entry["onnx_sha256"] \
                or os.path.getsize(got) != entry["onnx_size"]:
            raise AssistantError("The file is not the voice that was expected (size or SHA-256 differs); thrown away.")
        got_json = os.path.join(stage, "config")
        fetch_to(base + entry["path"] + name + ".onnx.json", got_json, VOICE_JSON_MAX)
        try:
            with open(got_json, encoding="utf-8") as handle:
                rate = int(json.load(handle)["audio"]["sample_rate"])
        except (OSError, ValueError, KeyError, TypeError):
            raise AssistantError("The voice description is not valid; thrown away.")
        if not 8000 <= rate <= 48000:
            raise AssistantError("The voice description is not valid; thrown away.")
        os.chmod(got, 0o644)
        os.chmod(got_json, 0o644)
        os.replace(got, onnx)
        os.replace(got_json, config_file)
    finally:
        shutil.rmtree(stage, ignore_errors=True)
    return {"voice": name, "path": onnx, "licence": entry["licence"], "piper": bool(piper_program())}


PIPER_HELP = ("piper is not installed. It is in the AUR (not in the official repositories): "
              "yay -S piper-tts-bin (or piper-tts). Until then espeak-ng speaks.")


def cmd_voice(args: list) -> int:
    if args[:1] == ["install"]:
        name = args[1] if len(args) > 1 else "fr_FR-siwis-medium"
        try:
            done = install_voice(name)
        except AssistantError as error:
            print(str(error), file=sys.stderr)
            return 1
        print("Installed %s in %s" % (done["voice"], os.path.dirname(done["path"])))
        print("Licence: %s" % done["licence"])
        print("Set Settings > ASSISTANT > Spoken answers to ON." if done["piper"] else PIPER_HELP)
        return 0
    folder = voices_dir()
    have = set(os.listdir(folder)) if os.path.isdir(folder) else set()
    for name, entry in sorted(VOICES.items()):
        print("%-22s %-8s %s%s" % (name, entry["language"], entry["licence"],
                                   "  [installed]" if name + ".onnx" in have else ""))
    print("piper: %s" % (piper_program() or "not installed"))
    print("install one with: wille ai voice install [NAME]")
    return 0


# ── Command line ─────────────────────────────────────────────────────────────────────────────


def main(argv: list) -> int:
    command = argv[1] if len(argv) > 1 else ""
    rest = argv[2:]
    if rest[:1] == ["--plain"]:
        rest = rest[1:]
        plain = True
    else:
        plain = False
    if rest[:1] == ["--"]:
        rest = rest[1:]
    if command == "status":
        return cmd_status()
    if command == "ask":
        return cmd_plain(" ".join(rest)) if plain else cmd_ask(" ".join(rest))
    if command == "confirm" and rest in (["yes"], ["no"]):
        return cmd_confirm(rest[0])
    if command == "mpris" and len(rest) == 1:
        return cmd_mpris(rest[0])
    if command == "models":
        return cmd_models()
    if command == "history":
        return cmd_history()
    if command == "clear":
        return cmd_clear()
    if command == "set-key":
        return cmd_set_key()
    if command == "listen":
        return cmd_listen()
    if command == "speak":
        if argv[2:3] == ["--stop"]:
            stop_speaking()
            print(json.dumps({"ok": True}))
            return 0
        return speak(" ".join(rest))
    if command == "wake":
        return cmd_wake()
    if command == "wake-apply":
        return cmd_wake_apply()
    if command == "voice":
        return cmd_voice(rest)
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
