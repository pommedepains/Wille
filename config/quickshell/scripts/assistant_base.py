#!/usr/bin/env python3
"""Shared by the parts of the assistant: constants, paths, settings, the key and the endpoint check.

The assistant is split in four: assistant_ctl.py (the command line and the conversation),
assistant_tools.py (what it can do), assistant_voice.py (speaking, listening, the wake word,
free voices) and this file. Standard library only.
"""

from __future__ import annotations

import contextlib
import ipaddress
import json
import os
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
QS_DIR = os.path.dirname(HERE)
SELF = os.path.join(HERE, "assistant_ctl.py")      # what a started program runs again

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
        "enabled": setting("ai-enabled", "off") == "on",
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


def tool_available(name: str) -> bool:
    return shutil.which(name) is not None
