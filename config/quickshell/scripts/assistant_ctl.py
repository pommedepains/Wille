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

What it can do is a fixed list (TOOLS in assistant_tools.py), each a program with checked arguments; there is no
way to run an arbitrary command, and every action that changes something waits for your
confirmation. The API key never goes in wille.conf (which an export would carry away): it is the
file ~/.config/wille/ai-key (mode 600) or WILLE_AI_KEY. It is sent only over HTTPS, or to this
computer or a private network address, and redirects are never followed.

The endpoint is a full URL. One that ends in /messages speaks the Anthropic API; anything else is an
OpenAI-style chat/completions server (Ollama, llama.cpp, LM Studio, OpenAI...).

Environment (tests): WILLE_SETTINGS_SH, WILLE_AI_KEY, WILLE_AI_RECORDER (a command that writes raw
16 kHz mono 16-bit audio), WILLE_WHISPER, WILLE_AI_VOICES, WILLE_AI_SPEAKER, WILLE_QS.
Standard library only. The code is in four files next to this one: assistant_base.py (paths, settings, the
endpoint check), assistant_tools.py (what it can do), assistant_voice.py (speaking, listening, wake word,
free voices) and this one (the conversation and the command line).
"""
from __future__ import annotations

import contextlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # the other parts live next to this file
from assistant_base import (
    DEFAULTS, MAX_HISTORY, MAX_REPLY_BYTES, MAX_ROUNDS, MAX_STDIN_CONTEXT, NEEDS_KEY, SELF, AssistantError,
    NoRedirect, check_endpoint, config, config_dir, post_json, read_key, run, setting, state_dir, write_private,
)
from assistant_tools import TOOLS, ToolError, run_program, run_read_only
from assistant_voice import (
    CHUNK_BYTES, VOICE_BASE, VOICES, Segmenter, cmd_listen, cmd_voice, cmd_wake, cmd_wake_apply, fetch_to,
    install_voice, piper_program, speak, speaker, stop_speaking, wake_text, whisper_model, whisper_program,
)

# The tests (and anyone importing this file) reach the other parts through it.
__all__ = ["CHUNK_BYTES", "DEFAULTS", "VOICES", "VOICE_BASE", "AssistantError", "Segmenter", "check_endpoint",
           "fetch_to", "install_voice", "piper_program", "speaker", "wake_text"]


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
    command = [sys.executable, "-S", SELF, "ask", "--", text]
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
        command = [sys.executable, "-S", SELF, "confirm", "yes" if reply.startswith("y") else "no"]


def cmd_set_key() -> int:
    key = sys.stdin.read(1024).strip()
    if not re.fullmatch(r"[\x21-\x7e]{8,300}", key):
        print(json.dumps({"ok": False, "error": "that does not look like a key"}))
        return 1
    write_private(os.path.join(config_dir(), "ai-key"), key + "\n")
    print(json.dumps({"ok": True}))
    return 0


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
    if not cfg["enabled"]:
        problems.append("SET ASIDE: TURN IT ON IN SETTINGS > ASSISTANT")
    elif cfg["backend"] == "off":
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
    if command in ("ask", "confirm", "listen", "speak", "models", "wake") and not config()["enabled"] \
            and not (command == "speak" and argv[2:3] == ["--stop"]):
        # Set aside: Settings > ASSISTANT > Assistant is OFF. Nothing is answered, heard or said.
        print(json.dumps({"type": "error", "text": "The assistant is off. Turn it on in Settings > ASSISTANT."}))
        return 1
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
