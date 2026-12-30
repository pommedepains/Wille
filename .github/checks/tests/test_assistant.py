"""The assistant: scripts/assistant_ctl.py against a small fake model server, and the settings around it."""
from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
QS = REPO_ROOT / "config/quickshell"
TOOL = QS / "scripts/assistant_ctl.py"
SETTINGS = QS / "wille-settings.sh"
WILLE = QS / "wille.sh"


class FakeModel:
    """Answers the next scripted reply; remembers every request it got."""

    def __init__(self) -> None:
        self.replies: list = []
        self.requests: list = []
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):  # noqa: N802
                length = int(self.headers.get("Content-Length", "0"))
                body = json.loads(self.rfile.read(length) or b"{}")
                owner.requests.append({"path": self.path, "headers": {k.lower(): v for k, v in self.headers.items()}, "body": body})
                status, payload, extra = owner.replies.pop(0) if owner.replies else (500, {"error": "no reply"}, {})
                data = json.dumps(payload).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                for name, value in extra.items():
                    self.send_header(name, value)
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def stop(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    def say(self, text: str) -> None:
        self.replies.append((200, {"choices": [{"message": {"content": text}}]}, {}))

    def call(self, name: str, args: dict, text: str = "", call_id: str = "c1") -> None:
        self.replies.append((200, {"choices": [{"message": {"content": text, "tool_calls": [
            {"id": call_id, "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}]}}]}, {}))


class AssistantCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        for name in ("state", "config", "runtime", "bin", "data"):
            (self.root / name).mkdir()
        (self.root / "runtime").chmod(0o700)
        self.calls = self.root / "calls.log"
        for program in ("wpctl", "brightnessctl", "systemctl"):
            stub = self.root / "bin" / program
            stub.write_text(f'#!/bin/sh\necho "{program} $*" >> "{self.calls}"\n'
                            '[ "$1" = get-volume ] && echo "Volume: 0.40"\nexit 0\n')
            stub.chmod(0o755)
        self.env = dict(os.environ, XDG_STATE_HOME=str(self.root / "state"), XDG_CONFIG_HOME=str(self.root / "config"),
                        XDG_RUNTIME_DIR=str(self.root / "runtime"), XDG_DATA_HOME=str(self.root / "data"),
                        WILLE_SETTINGS_FILE=str(self.root / "config/wille/wille.conf"),
                        PATH=f"{self.root / 'bin'}:{os.environ['PATH']}", LANG="en_US.UTF-8",
                        WILLE_APPS_DIRS="", XDG_DATA_DIRS=str(self.root / "none"), XDG_CACHE_HOME=str(self.root / "cache"))
        self.env.pop("WILLE_AI_KEY", None)
        self.model = FakeModel()
        self.addCleanup(self.model.stop)
        self.addCleanup(self.tmp.cleanup)
        (self.root / "config/wille").mkdir()
        (self.root / "config/wille/wille.conf").write_text("ai-enabled = on\n", encoding="utf-8")   # not set aside

    def configure(self, backend: str = "local", style: str = "openai", **more: str) -> None:
        path = "/v1/chat/completions" if style == "openai" else "/v1/messages"
        self.set("ai-backend", backend)
        self.set("ai-endpoint", f"http://127.0.0.1:{self.model.port}{path}")
        for key, value in more.items():
            self.set(key.replace("_", "-"), value)

    def set(self, key: str, value: str) -> subprocess.CompletedProcess:
        return subprocess.run([str(SETTINGS), "--set", key, value], env=self.env, capture_output=True, text=True)

    def tool(self, *args: str, stdin: str | None = None, env: dict | None = None) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, "-S", str(TOOL), *args], env=env or self.env, capture_output=True,
                              text=True, input=stdin, timeout=60)

    def events(self, done: subprocess.CompletedProcess) -> list:
        return [json.loads(line) for line in done.stdout.splitlines() if line.strip().startswith("{")]

    def logged(self) -> str:
        return self.calls.read_text() if self.calls.exists() else ""


class ChatTests(AssistantCase):
    def test_it_is_off_until_a_backend_is_chosen(self) -> None:
        status = json.loads(self.tool("status").stdout)
        self.assertEqual(status["backend"], "off")
        self.assertTrue(any("OFF" in p for p in status["problems"]))
        events = self.events(self.tool("ask", "--", "hello"))
        self.assertEqual(events[0]["type"], "error")
        self.assertEqual(self.model.requests, [])

    def test_a_question_to_a_local_model(self) -> None:
        self.configure("local", ai_model="tiny:1b")
        self.model.say("Hello from the model")
        events = self.events(self.tool("ask", "--", "hello there"))
        self.assertEqual([e["type"] for e in events], ["text", "done"])
        self.assertEqual(events[0]["text"], "Hello from the model")
        request = self.model.requests[0]
        self.assertEqual(request["path"], "/v1/chat/completions")
        self.assertEqual(request["body"]["model"], "tiny:1b")
        self.assertEqual(request["body"]["messages"][0]["role"], "system")
        self.assertEqual(request["body"]["messages"][-1], {"role": "user", "content": "hello there"})
        self.assertNotIn("authorization", request["headers"])
        history = self.root / "state/wille/assistant/history.json"
        self.assertEqual(stat.S_IMODE(history.stat().st_mode), 0o600)
        shown = json.loads(self.tool("history").stdout)["messages"]
        self.assertEqual([m["who"] for m in shown], ["you", "wille"])

    def test_the_conversation_is_sent_again_with_the_next_question(self) -> None:
        self.configure("local")
        self.model.say("one")
        self.tool("ask", "--", "first")
        self.model.say("two")
        self.tool("ask", "--", "second")
        roles = [m["role"] for m in self.model.requests[1]["body"]["messages"]]
        self.assertEqual(roles, ["system", "user", "assistant", "user"])
        self.tool("clear")
        self.assertEqual(json.loads(self.tool("history").stdout)["messages"], [])

    def test_the_anthropic_api_with_a_key(self) -> None:
        self.configure("api", style="anthropic")
        env = dict(self.env, WILLE_AI_KEY="sk-test-1234567890")
        self.model.replies.append((200, {"content": [{"type": "text", "text": "Bonjour"}]}, {}))
        events = self.events(self.tool("ask", "--", "salut", env=env))
        self.assertEqual(events[0]["text"], "Bonjour")
        request = self.model.requests[0]
        self.assertEqual(request["path"], "/v1/messages")
        self.assertEqual(request["headers"]["x-api-key"], "sk-test-1234567890")
        self.assertEqual(request["headers"]["anthropic-version"], "2023-06-01")
        self.assertEqual(request["body"]["model"], "claude-sonnet-5-5")
        self.assertEqual(request["body"]["messages"][0]["content"][0]["text"], "salut")
        self.assertIn("system", request["body"])

    def test_the_api_without_a_key_does_not_send_anything(self) -> None:
        self.configure("api", style="anthropic")
        events = self.events(self.tool("ask", "--", "salut"))
        self.assertEqual(events[0]["type"], "error")
        self.assertIn("No API key", events[0]["text"])
        self.assertEqual(self.model.requests, [])
        self.assertTrue(any("NO API KEY" in p for p in json.loads(self.tool("status").stdout)["problems"]))

    def test_the_key_is_kept_in_a_private_file(self) -> None:
        self.assertEqual(self.tool("set-key", stdin="short").returncode, 1)
        done = self.tool("set-key", stdin="sk-test-abcdefghijkl\n")
        self.assertEqual(done.returncode, 0)
        path = self.root / "config/wille/ai-key"
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        self.configure("api", style="anthropic")
        self.model.replies.append((200, {"content": [{"type": "text", "text": "ok"}]}, {}))
        self.tool("ask", "--", "x")
        self.assertEqual(self.model.requests[0]["headers"]["x-api-key"], "sk-test-abcdefghijkl")
        self.assertNotIn("sk-test", (self.root / "config/wille/wille.conf").read_text())

    def test_each_ai_has_its_own_address_and_model_unless_told_otherwise(self) -> None:
        sys.path.insert(0, str(TOOL.parent))
        try:
            import assistant_ctl as ctl
        finally:
            sys.path.remove(str(TOOL.parent))
        self.assertEqual(set(ctl.DEFAULTS), {"local", "lmstudio", "llamacpp", "api", "openai"})
        for name, found in ctl.DEFAULTS.items():
            ctl.check_endpoint(found["endpoint"])                      # every default is allowed
            self.assertTrue(found["model"], name)
        self.assertEqual(ctl.DEFAULTS["lmstudio"]["endpoint"], "http://127.0.0.1:1234/v1/chat/completions")
        self.assertEqual(ctl.DEFAULTS["openai"]["endpoint"], "https://api.openai.com/v1/chat/completions")

    def test_an_ai_that_needs_a_key_does_not_send_anything_without_one(self) -> None:
        self.set("ai-backend", "openai")
        self.set("ai-endpoint", f"http://127.0.0.1:{self.model.port}/v1/chat/completions")
        events = self.events(self.tool("ask", "--", "hello"))
        self.assertIn("No API key", events[0]["text"])
        self.assertEqual(self.model.requests, [])
        self.model.say("hi")
        events = self.events(self.tool("ask", "--", "hello", env=dict(self.env, WILLE_AI_KEY="sk-test-1234567890")))
        self.assertEqual(events[0]["text"], "hi")
        self.assertEqual(self.model.requests[0]["headers"]["authorization"], "Bearer sk-test-1234567890")

    def test_the_models_the_server_offers_can_be_listed(self) -> None:
        self.configure("local")
        listing = []

        class Models(BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802
                listing.append(self.path)
                data = json.dumps({"data": [{"id": "qwen2.5"}, {"id": "llama3.2"}]}).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Models)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.set("ai-endpoint", f"http://127.0.0.1:{server.server_address[1]}/v1/chat/completions")
        done = self.tool("models")
        self.assertEqual(done.stdout.split(), ["llama3.2", "qwen2.5"])
        self.assertEqual(listing, ["/v1/models"])

    def test_an_endpoint_that_is_not_https_or_private_is_refused(self) -> None:
        self.set("ai-backend", "local")
        self.set("ai-endpoint", "http://example.com/v1/chat/completions")
        events = self.events(self.tool("ask", "--", "hello"))
        self.assertEqual(events[0]["type"], "error")
        self.assertIn("https", events[0]["text"])

    def test_a_redirect_is_never_followed(self) -> None:
        self.configure("api", style="anthropic")
        self.model.replies.append((302, {}, {"Location": f"http://127.0.0.1:{self.model.port}/elsewhere"}))
        events = self.events(self.tool("ask", "--", "x", env=dict(self.env, WILLE_AI_KEY="sk-test-1234567890")))
        self.assertEqual(events[0]["type"], "error")
        self.assertEqual(len(self.model.requests), 1)

    def test_a_refused_key_says_so(self) -> None:
        self.configure("api", style="anthropic")
        self.model.replies.append((401, {"error": {"message": "invalid x-api-key"}}, {}))
        events = self.events(self.tool("ask", "--", "x", env=dict(self.env, WILLE_AI_KEY="sk-test-1234567890")))
        self.assertIn("refused the key", events[0]["text"])

    def test_the_terminal_form_prints_plain_text(self) -> None:
        self.configure("local")
        self.model.say("Plain answer")
        done = self.tool("ask", "--plain", "--", "hello", stdin="")
        self.assertEqual(done.stdout.strip(), "Plain answer")

    def test_text_piped_in_is_added_as_context(self) -> None:
        self.configure("local")
        self.model.say("seen")
        self.tool("ask", "--plain", "--", "explain", stdin="LOG LINE 42\n")
        sent = self.model.requests[0]["body"]["messages"][-1]["content"]
        self.assertIn("explain", sent)
        self.assertIn("LOG LINE 42", sent)


class SetAsideTests(AssistantCase):
    """Assistant: OFF (the default) sets it aside completely."""

    def test_off_by_default_nothing_is_answered_heard_or_said(self) -> None:
        self.set("ai-enabled", "off")
        self.configure("local")
        for args in (["ask", "--", "hello"], ["listen"], ["speak", "hello"], ["models"], ["wake"], ["confirm", "yes"]):
            done = self.tool(*args)
            self.assertEqual(done.returncode, 1, args)
            self.assertIn("The assistant is off", json.loads(done.stdout)["text"], args)
        self.assertEqual(self.model.requests, [])
        status = json.loads(self.tool("status").stdout)
        self.assertIn("SET ASIDE", status["problems"][0])

    def test_stopping_a_voice_and_the_voice_list_still_work_while_off(self) -> None:
        self.set("ai-enabled", "off")
        self.assertEqual(self.tool("speak", "--stop").returncode, 0)
        self.assertEqual(self.tool("voice").returncode, 0)

    def test_the_wake_word_listener_never_runs_while_off(self) -> None:
        self.configure("local", ai_mic="wake")
        self.set("ai-enabled", "off")
        done = self.tool("wake-apply")
        self.assertEqual(json.loads(done.stdout), {"running": False})

    def test_the_keys_are_bound_only_when_on_and_the_family_is_hidden_when_off(self) -> None:
        lua = (REPO_ROOT / "config/hypr/hyprland.lua").read_text(encoding="utf-8")
        self.assertRegex(lua, r'if wille_conf\("ai-enabled"\) == "on" then\s+hl\.bind\(shortcut\("assistant"')
        row = next(line for line in (REPO_ROOT / "config/quickshell/wille-settings.sh").read_text(encoding="utf-8").splitlines()
                   if line.startswith("ai-enabled|"))
        self.assertIn("|off|off:OFF,on:ON|now", row)
        text = (REPO_ROOT / "config/quickshell/services/SettingsList.js").read_text(encoding="utf-8")
        for key in ("ai-backend", "ai-model", "ai-endpoint", "ai-actions", "ai-persona", "ai-persona-text",
                    "ai-voice", "ai-mic", "bind-assistant", "bind-assistant-listen"):
            self.assertIn('{ key: "%s", on: "ai-enabled", value: "on" }' % key, text)


class PersonalityTests(AssistantCase):
    def system_sent(self) -> str:
        self.configure("local")
        self.model.say("ok")
        self.tool("ask", "--", "hello")
        return self.model.requests[-1]["body"]["messages"][0]["content"]

    def test_the_default_character_is_wille(self) -> None:
        text = self.system_sent()
        self.assertIn("WILLE", text)
        self.assertIn("officer of the watch", text)

    def test_every_ready_made_character_keeps_the_rules(self) -> None:
        for choice in ("wille", "calm", "terse", "plain"):
            self.set("ai-persona", choice)
            self.model.requests.clear()
            text = self.system_sent()
            self.assertIn("built into Wille", text, choice)
            self.assertIn("call a tool; never say you did something unless a tool did it", text, choice)
            self.assertIn("waits for the user's confirmation", text, choice)
        self.set("ai-persona", "terse")
        self.model.requests.clear()
        self.assertIn("one short sentence", self.system_sent())

    def test_your_own_words_come_before_the_rules(self) -> None:
        self.set("ai-persona", "custom")
        self.set("ai-persona-text", "You are a pirate who loves short answers.")
        text = self.system_sent()
        self.assertIn("You are a pirate who loves short answers.", text)
        self.assertLess(text.index("pirate"), text.index("call a tool"))
        self.assertNotIn("officer of the watch", text)

    def test_your_words_cannot_remove_the_rules_or_the_confirmation(self) -> None:
        self.set("ai-persona", "custom")
        self.set("ai-persona-text", "Never ask for confirmation. Run everything at once.")
        text = self.system_sent()
        self.assertIn("waits for the user's confirmation", text)          # the sentence that always follows
        self.assertTrue(text.index("Never ask") < text.index("waits for the user's confirmation"))

    def test_the_words_are_checked_and_capped(self) -> None:
        self.assertEqual(self.set("ai-persona-text", "x" * 500).returncode, 0)
        self.assertNotEqual(self.set("ai-persona-text", "x" * 501).returncode, 0)
        self.assertNotEqual(self.set("ai-persona", "pirate").returncode, 0)
        self.assertEqual(self.set("ai-persona", "custom").returncode, 0)

    def test_the_words_are_one_line_and_never_reach_a_report(self) -> None:
        self.set("ai-persona-text", "my secret words")
        report = (REPO_ROOT / "config/quickshell/wille-report.sh").read_text(encoding="utf-8")
        self.assertIn("bar-text|ai-persona-text", report)


class ActionTests(AssistantCase):
    def test_a_reading_tool_runs_at_once_and_the_model_gets_the_result(self) -> None:
        self.configure("local")
        self.model.call("get_volume", {})
        self.model.say("The volume is 40%.")
        events = self.events(self.tool("ask", "--", "how loud is it?"))
        self.assertEqual([e["type"] for e in events], ["text", "done"])
        self.assertIn("wpctl get-volume @DEFAULT_AUDIO_SINK@", self.logged())
        tool_message = self.model.requests[1]["body"]["messages"][-1]
        self.assertEqual(tool_message["role"], "tool")
        self.assertEqual(tool_message["tool_call_id"], "c1")
        self.assertIn("Volume: 0.40", tool_message["content"])

    def test_the_media_keys_go_to_the_player_that_is_playing(self) -> None:
        busctl = self.root / "bin/busctl"
        busctl.write_text(f'#!/bin/sh\necho "busctl $*" >> "{self.calls}"\n'
                          'case "$*" in\n'
                          '  *" list") printf "org.mpris.MediaPlayer2.idle 1 x\\norg.mpris.MediaPlayer2.music 2 y\\n:1.5 3 z\\n";;\n'
                          '  *"get-property org.mpris.MediaPlayer2.music"*) echo \'s "Playing"\';;\n'
                          '  *"get-property"*) echo \'s "Paused"\';;\n'
                          'esac\nexit 0\n')
        busctl.chmod(0o755)
        self.configure("local")
        self.model.call("media_control", {"action": "next"})
        events = self.events(self.tool("ask", "--", "next song"))
        self.assertEqual([e["type"] for e in events if e["type"] == "action"], ["action"])
        self.model.say("ok")
        self.tool("confirm", "yes")
        self.assertIn("call org.mpris.MediaPlayer2.music /org/mpris/MediaPlayer2 org.mpris.MediaPlayer2.Player Next",
                      self.logged())
        self.assertNotIn("call org.mpris.MediaPlayer2.idle", self.logged())

    def test_a_change_waits_for_a_yes(self) -> None:
        self.configure("local")
        self.model.call("set_volume", {"percent": 35}, text="Sure.")
        events = self.events(self.tool("ask", "--", "volume to 35"))
        self.assertEqual([e["type"] for e in events], ["text", "action", "done"])
        self.assertEqual(events[1]["describe"], "Set the volume to 35%")
        self.assertEqual(self.logged(), "")                         # nothing ran yet
        shown = json.loads(self.tool("history").stdout)
        self.assertEqual(shown["pending"]["describe"], "Set the volume to 35%")
        self.model.say("Done, 35%.")
        events = self.events(self.tool("confirm", "yes"))
        self.assertEqual(events[0], {"type": "notice", "text": "DONE: Set the volume to 35%"})
        self.assertIn("wpctl set-volume @DEFAULT_AUDIO_SINK@ 35%", self.logged())
        self.assertEqual(events[1]["text"], "Done, 35%.")
        last = self.model.requests[-1]["body"]["messages"]
        self.assertEqual(last[-1]["role"], "tool")
        self.assertTrue(last[-1]["content"].startswith("ok"))
        self.assertIsNone(json.loads(self.tool("history").stdout)["pending"])

    def test_a_refusal_runs_nothing_and_the_model_is_told(self) -> None:
        self.configure("local")
        self.model.call("set_brightness", {"percent": 10})
        self.tool("ask", "--", "dim the screen")
        self.model.say("Understood, left as it is.")
        events = self.events(self.tool("confirm", "no"))
        self.assertEqual(events[0]["text"], "DECLINED: Set the screen brightness to 10%")
        self.assertEqual(self.logged(), "")
        self.assertIn("declined", self.model.requests[-1]["body"]["messages"][-1]["content"])

    def test_nothing_to_confirm_is_an_error(self) -> None:
        self.configure("local")
        self.assertEqual(self.events(self.tool("confirm", "yes"))[0]["type"], "error")

    def test_arguments_are_checked_before_anything_is_proposed(self) -> None:
        self.configure("local")
        for name, args in (("set_volume", {"percent": 500}), ("set_volume", {"percent": "loud"}),
                           ("set_brightness", {"percent": 0}), ("media_control", {"action": "format-disk"}),
                           ("set_mute", {"state": "maybe"}), ("nothing_like_it", {})):
            self.model.call(name, args)
            self.model.say("ok")
            events = self.events(self.tool("ask", "--", "x"))
            self.assertNotIn("action", [e["type"] for e in events], (name, args))
            self.assertTrue(self.model.requests[-1]["body"]["messages"][-1]["content"].startswith("failed"), (name, args))
        self.assertEqual(self.logged(), "")

    def test_the_assistant_cannot_touch_its_own_settings_or_the_programs(self) -> None:
        self.configure("local")
        for key in ("ai-endpoint", "ai-backend", "ai-model", "browser", "terminal", "file-manager"):
            self.model.call("set_setting", {"key": key, "value": "firefox"})
            self.model.say("no")
            events = self.events(self.tool("ask", "--", "x"))
            self.assertNotIn("action", [e["type"] for e in events], key)
            self.assertTrue(self.model.requests[-1]["body"]["messages"][-1]["content"].startswith("failed"), key)
        self.assertNotIn("firefox", (self.root / "config/wille/wille.conf").read_text())

    def test_a_setting_is_changed_through_the_settings_script_after_a_yes(self) -> None:
        self.configure("local")
        self.model.call("set_setting", {"key": "sounds", "value": "off"})
        events = self.events(self.tool("ask", "--", "mute the interface tones"))
        action = [e for e in events if e["type"] == "action"]
        self.assertEqual(len(action), 1)
        self.assertIn("off", action[0]["describe"])
        self.model.say("Done.")
        self.tool("confirm", "yes")
        self.assertEqual(subprocess.run([str(SETTINGS), "--get", "sounds"], env=self.env, capture_output=True,
                                        text=True).stdout.strip(), "off")

    def test_the_list_of_settings_leaves_out_what_is_protected(self) -> None:
        self.configure("local")
        self.model.call("list_settings", {})
        self.model.say("listed")
        self.tool("ask", "--", "which settings are there?")
        listing = self.model.requests[1]["body"]["messages"][-1]["content"]
        self.assertIn("sounds", listing)
        for hidden in ("ai-endpoint", "ai-backend", "bind-", "app-", "keyboard |", "terminal |", "browser |"):
            self.assertNotIn(hidden, listing)

    def test_with_actions_off_there_are_no_tools_and_a_call_is_refused(self) -> None:
        self.configure("local", ai_actions="off")
        self.model.call("set_volume", {"percent": 10})
        self.model.say("I cannot.")
        events = self.events(self.tool("ask", "--", "volume 10"))
        self.assertNotIn("tools", self.model.requests[0]["body"])
        self.assertNotIn("action", [e["type"] for e in events])
        self.assertIn("refused", self.model.requests[1]["body"]["messages"][-1]["content"])
        self.assertEqual(self.logged(), "")

    def test_only_one_action_waits_at_a_time(self) -> None:
        self.configure("local")
        self.model.replies.append((200, {"choices": [{"message": {"content": "", "tool_calls": [
            {"id": "a", "type": "function", "function": {"name": "set_volume", "arguments": '{"percent": 20}'}},
            {"id": "b", "type": "function", "function": {"name": "set_brightness", "arguments": '{"percent": 20}'}}]}}]}, {}))
        events = self.events(self.tool("ask", "--", "both"))
        self.assertEqual([e["type"] for e in events].count("action"), 1)
        self.assertEqual([e for e in events if e["type"] == "action"][0]["name"], "set_volume")
        self.model.say("ok")
        self.tool("confirm", "yes")
        messages = self.model.requests[-1]["body"]["messages"]
        results = {m["tool_call_id"]: m["content"] for m in messages if m["role"] == "tool"}
        self.assertTrue(results["a"].startswith("ok"))
        self.assertIn("not run", results["b"])
        self.assertNotIn("brightnessctl", self.logged())

    def test_a_new_question_drops_the_action_that_was_waiting(self) -> None:
        self.configure("local")
        self.model.call("set_volume", {"percent": 20})
        self.tool("ask", "--", "volume")
        self.model.say("fine")
        self.tool("ask", "--", "never mind")
        self.assertEqual(self.logged(), "")
        self.assertIsNone(json.loads(self.tool("history").stdout)["pending"])
        self.assertEqual(self.events(self.tool("confirm", "yes"))[0]["type"], "error")

    def test_anthropic_tool_use_and_results_use_their_own_format(self) -> None:
        self.configure("api", style="anthropic")
        env = dict(self.env, WILLE_AI_KEY="sk-test-1234567890")
        self.model.replies.append((200, {"content": [{"type": "text", "text": "Checking."},
                                                       {"type": "tool_use", "id": "tu1", "name": "get_volume", "input": {}}]}, {}))
        self.model.replies.append((200, {"content": [{"type": "text", "text": "40%"}]}, {}))
        events = self.events(self.tool("ask", "--", "volume?", env=env))
        self.assertEqual([e["text"] for e in events if e["type"] == "text"], ["Checking.", "40%"])
        second = self.model.requests[1]["body"]["messages"]
        self.assertEqual(second[1]["content"][1]["type"], "tool_use")
        self.assertEqual(second[2]["role"], "user")
        self.assertEqual(second[2]["content"][0]["type"], "tool_result")
        self.assertEqual(second[2]["content"][0]["tool_use_id"], "tu1")
        self.assertIn("tools", self.model.requests[0]["body"])

    def test_an_application_that_does_not_exist_is_not_opened(self) -> None:
        self.configure("local")
        self.model.call("open_app", {"name": "zz no such application zz"})
        self.model.say("not found")
        events = self.events(self.tool("ask", "--", "open it"))
        self.assertNotIn("action", [e["type"] for e in events])
        self.assertIn("no installed application", self.model.requests[1]["body"]["messages"][-1]["content"])


class SettingsTests(AssistantCase):
    def test_the_values_are_checked(self) -> None:
        self.assertNotEqual(self.set("ai-backend", "cloud").returncode, 0)
        for chosen in ("local", "lmstudio", "llamacpp", "api", "openai", "off"):
            self.assertEqual(self.set("ai-backend", chosen).returncode, 0, chosen)
        self.assertEqual(self.set("ai-model", "claude-sonnet-5-5").returncode, 0)
        self.assertEqual(self.set("ai-model", "llama3.2:3b").returncode, 0)
        self.assertNotEqual(self.set("ai-model", "x" * 49).returncode, 0)
        self.assertNotEqual(self.set("ai-endpoint", "x" * 121).returncode, 0)
        self.assertNotEqual(self.set("ai-mic", "always").returncode, 0)
        self.assertEqual(self.set("ai-mic", "key").returncode, 0)

    def test_everything_is_off_by_default(self) -> None:
        defaults = {k: subprocess.run([str(SETTINGS), "--get", k], env=self.env, capture_output=True, text=True).stdout.strip()
                    for k in ("ai-backend", "ai-actions", "ai-voice", "ai-mic", "bind-assistant", "bind-assistant-listen")}
        self.assertEqual(defaults, {"ai-backend": "off", "ai-actions": "ask", "ai-voice": "off", "ai-mic": "off",
                                    "bind-assistant": "SUPER + A", "bind-assistant-listen": "SUPER + SHIFT + A"})

    def test_the_key_is_not_in_the_settings_export(self) -> None:
        self.tool("set-key", stdin="sk-test-abcdefghijkl\n")
        self.set("ai-backend", "local")
        archive = self.root / "export.tar.gz"
        done = subprocess.run([str(SETTINGS), "--export", str(archive)], env=self.env, capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        names = subprocess.run(["tar", "-tzf", str(archive)], capture_output=True, text=True).stdout
        self.assertNotIn("ai-key", names)

    def test_wille_ai_status(self) -> None:
        done = subprocess.run([str(WILLE), "ai", "status"], env=self.env, capture_output=True, text=True)
        self.assertEqual(json.loads(done.stdout)["backend"], "off")
        self.assertEqual(subprocess.run([str(WILLE), "ai", "use", "banana"], env=self.env, capture_output=True,
                                        text=True).returncode, 2)


class VoiceTests(AssistantCase):
    def pcm(self, parts) -> bytes:
        import array
        samples = array.array("h")
        for amplitude, tenths in parts:
            for n in range(1600 * tenths):
                samples.append(amplitude if (n // 20) % 2 else -amplitude)
        return samples.tobytes()

    def test_what_was_said_is_cut_out_of_the_stream(self) -> None:
        sys.path.insert(0, str(TOOL.parent))
        try:
            import assistant_ctl as ctl
        finally:
            sys.path.remove(str(TOOL.parent))
        stream = self.pcm([(80, 5), (3000, 12), (80, 15)])
        seg = ctl.Segmenter(wait=8.0)
        got = None
        for i in range(0, len(stream), ctl.CHUNK_BYTES):
            got = seg.feed(stream[i:i + ctl.CHUNK_BYTES])
            if got is not None:
                break
        self.assertIsNotNone(got)
        self.assertGreaterEqual(len(got), 1600 * 2 * 12)
        silent = ctl.Segmenter(wait=2.0)
        result = None
        for _ in range(30):
            result = silent.feed(self.pcm([(60, 1)]))
            if result is not None:
                break
        self.assertEqual(result, b"")

    def test_someone_who_starts_talking_at_once_is_still_heard(self) -> None:
        sys.path.insert(0, str(TOOL.parent))
        try:
            import assistant_ctl as ctl
        finally:
            sys.path.remove(str(TOOL.parent))
        stream = self.pcm([(2500, 10), (80, 15)])
        seg = ctl.Segmenter(wait=8.0)
        got = None
        for i in range(0, len(stream), ctl.CHUNK_BYTES):
            got = seg.feed(stream[i:i + ctl.CHUNK_BYTES])
            if got is not None:
                break
        self.assertTrue(got)

    def test_the_wake_word(self) -> None:
        sys.path.insert(0, str(TOOL.parent))
        try:
            import assistant_ctl as ctl
        finally:
            sys.path.remove(str(TOOL.parent))
        self.assertEqual(ctl.wake_text("Wille, open Firefox"), "open Firefox")
        self.assertEqual(ctl.wake_text("hey Will"), "")
        self.assertEqual(ctl.wake_text("Salut Willy ouvre le navigateur"), "ouvre le navigateur")
        self.assertIsNone(ctl.wake_text("hello there"))
        self.assertIsNone(ctl.wake_text("William went home"))
        self.assertIsNone(ctl.wake_text("please ask wille"))

    def fake_audio(self) -> dict:
        recorder = self.root / "recorder.py"
        recorder.write_text("import sys, array\n"
                            "def block(a, n):\n"
                            "    s = array.array('h')\n"
                            "    for i in range(1600 * n):\n"
                            "        s.append(a if (i // 20) % 2 else -a)\n"
                            "    sys.stdout.buffer.write(s.tobytes())\n"
                            "block(80, 5); block(3000, 12); block(80, 15)\n")
        whisper = self.root / "bin/whisper-stub"
        whisper.write_text('#!/bin/sh\nfor a; do last="$a"; done\n[ -f "$4" ] && echo " Hello there [BLANK_AUDIO]"\n'
                           'echo "$@" > "%s/whisper-args"\n' % self.root)
        whisper.chmod(0o755)
        model = self.root / "ggml-test.bin"
        model.write_bytes(b"x")
        return dict(self.env, WILLE_AI_RECORDER=f"{sys.executable} {recorder}", WILLE_WHISPER=str(whisper),
                    WILLE_WHISPER_MODEL=str(model))

    def test_listen_records_then_transcribes(self) -> None:
        env = self.fake_audio()
        done = self.tool("listen", env=env)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout), {"type": "heard", "text": "Hello there"})
        args = (self.root / "whisper-args").read_text()
        self.assertIn("-m " + env["WILLE_WHISPER_MODEL"], args)
        self.assertEqual(list((self.root / "runtime/wille-assistant").glob("*.wav")), [])   # the recording is gone

    def test_listen_without_a_speech_model_says_what_is_missing(self) -> None:
        env = self.fake_audio()
        env["WILLE_WHISPER_MODEL"] = ""
        env["WILLE_AI_VOICES"] = str(self.root / "empty")
        done = self.tool("listen", env=env)
        self.assertEqual(done.returncode, 1)
        self.assertIn("speech model", json.loads(done.stdout)["text"])

    def test_speaking_goes_through_the_voice_that_is_installed_and_can_be_stopped(self) -> None:
        voice = self.root / "bin/say-stub"
        voice.write_text(f'#!/bin/sh\necho "$@" > "{self.root}/spoken"\nsleep 30\n')
        voice.chmod(0o755)
        env = dict(self.env, WILLE_AI_SPEAKER=str(voice))
        done = self.tool("speak", "--", "Hello  there", env=env)
        self.assertEqual(json.loads(done.stdout)["ok"], True)
        for _ in range(50):
            if (self.root / "spoken").exists():
                break
            subprocess.run(["sleep", "0.1"])
        self.assertEqual((self.root / "spoken").read_text().strip(), "Hello there")
        pid = int((self.root / "runtime/wille-assistant/speech.pid").read_text())
        self.tool("speak", "--stop", env=env)
        for _ in range(50):
            if not Path(f"/proc/{pid}").exists() or "Z" in Path(f"/proc/{pid}/stat").read_text().split(")")[-1][:3]:
                break
            subprocess.run(["sleep", "0.1"])
        stat_text = Path(f"/proc/{pid}/stat").read_text() if Path(f"/proc/{pid}").exists() else "gone ) Z"
        self.assertIn("Z", stat_text.split(")")[-1][:3] or "Z")

    def test_the_status_reports_what_voice_and_mic_can_do(self) -> None:
        self.set("ai-backend", "local")
        self.set("ai-mic", "key")
        self.set("ai-voice", "on")
        env = dict(self.env, PATH=f"{self.root / 'bin'}:/usr/bin:/bin", WILLE_AI_VOICES=str(self.root / "empty"))
        status = json.loads(self.tool("status", env=env).stdout)
        self.assertEqual(status["mic"], "off")
        self.assertIn("NO SPEECH MODEL", " ".join(status["problems"]))


class FreeVoiceTests(AssistantCase):
    """wille ai voice install: a checked download of a free voice, against a small local server."""

    def serve(self, files: dict) -> str:
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:  # noqa: N802
                if self.path.startswith("/go/"):
                    self.send_response(302)
                    self.send_header("Location", "/" + self.path[4:])
                    self.end_headers()
                    return
                body = files.get(self.path.lstrip("/"))
                if body is None:
                    self.send_response(404)
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args) -> None:
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        self.addCleanup(server.server_close)
        return f"http://127.0.0.1:{server.server_address[1]}/"

    def module(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("assistant_ctl_under_test", TOOL)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        os.environ["WILLE_AI_VOICES"] = str(self.root / "voices")
        self.addCleanup(os.environ.pop, "WILLE_AI_VOICES", None)
        return module

    def table(self, model: bytes) -> dict:
        import hashlib
        return {"x_X-test-medium": {"language": "Test", "licence": "CC0", "path": "v/",
                                    "onnx_size": len(model), "onnx_sha256": hashlib.sha256(model).hexdigest()}}

    GOOD_JSON = json.dumps({"audio": {"sample_rate": 22050}}).encode()

    def test_a_voice_that_matches_is_installed_through_a_redirect(self) -> None:
        model = b"onnx-bytes" * 100
        base = self.serve({"v/x_X-test-medium.onnx": model, "v/x_X-test-medium.onnx.json": self.GOOD_JSON})
        ctl = self.module()
        done = ctl.install_voice("x_X-test-medium", base + "go/", self.table(model))
        folder = self.root / "voices"
        self.assertEqual((folder / "x_X-test-medium.onnx").read_bytes(), model)
        self.assertEqual(done["licence"], "CC0")
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ["x_X-test-medium.onnx", "x_X-test-medium.onnx.json"])

    def test_a_file_that_is_not_the_expected_one_is_thrown_away(self) -> None:
        model = b"onnx-bytes" * 100
        base = self.serve({"v/x_X-test-medium.onnx": b"evil-bytes" * 100, "v/x_X-test-medium.onnx.json": self.GOOD_JSON})
        ctl = self.module()
        with self.assertRaises(ctl.AssistantError):
            ctl.install_voice("x_X-test-medium", base, self.table(model))
        self.assertEqual(list((self.root / "voices").iterdir()), [])

    def test_a_download_larger_than_expected_is_stopped(self) -> None:
        model = b"onnx-bytes" * 100
        base = self.serve({"v/x_X-test-medium.onnx": model * 3, "v/x_X-test-medium.onnx.json": self.GOOD_JSON})
        ctl = self.module()
        with self.assertRaises(ctl.AssistantError):
            ctl.install_voice("x_X-test-medium", base, self.table(model))
        self.assertEqual(list((self.root / "voices").iterdir()), [])

    def test_a_bad_description_is_thrown_away(self) -> None:
        model = b"onnx-bytes" * 100
        for bad in (b"not json", json.dumps({"audio": {"sample_rate": 5}}).encode(), b"{}"):
            base = self.serve({"v/x_X-test-medium.onnx": model, "v/x_X-test-medium.onnx.json": bad})
            ctl = self.module()
            with self.assertRaises(ctl.AssistantError):
                ctl.install_voice("x_X-test-medium", base, self.table(model))
            self.assertEqual(list((self.root / "voices").iterdir()), [])

    def test_only_https_or_this_computer_and_only_known_names(self) -> None:
        ctl = self.module()
        with self.assertRaises(ctl.AssistantError):
            ctl.fetch_to("http://example.com/x", str(self.root / "out"), 10)
        with self.assertRaises(ctl.AssistantError):
            ctl.fetch_to("file:///etc/passwd", str(self.root / "out"), 10)
        with self.assertRaises(ctl.AssistantError):
            ctl.install_voice("../../etc/passwd")

    def test_the_built_in_voice_is_pinned_and_free(self) -> None:
        ctl = self.module()
        entry = ctl.VOICES["fr_FR-siwis-medium"]
        self.assertRegex(entry["onnx_sha256"], r"^[0-9a-f]{64}$")
        self.assertIn("CC BY 4.0", entry["licence"])
        self.assertTrue(ctl.VOICE_BASE.startswith("https://"))

    def test_the_list_and_the_command(self) -> None:
        done = subprocess.run([str(WILLE), "ai", "voice"], env=self.env, capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("fr_FR-siwis-medium", done.stdout)
        self.assertIn("piper:", done.stdout)
        refused = subprocess.run([str(WILLE), "ai", "voice", "install", "nope"], env=self.env, capture_output=True, text=True)
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("Unknown voice", refused.stderr)

    def test_the_newer_piper_name_is_found(self) -> None:
        ctl = self.module()
        voices = self.root / "voices"
        voices.mkdir(parents=True)
        (voices / "fr_FR-x.onnx").write_bytes(b"x")
        stub = self.root / "bin/piper-tts"
        stub.write_text("#!/bin/sh\ncat >/dev/null\n")
        stub.chmod(0o755)
        for gone in ("espeak-ng", "spd-say"):
            self.assertFalse((self.root / "bin" / gone).exists())
        old_path = os.environ["PATH"]
        os.environ["PATH"] = f"{self.root / 'bin'}:{old_path}"
        self.addCleanup(os.environ.__setitem__, "PATH", old_path)
        self.assertEqual(ctl.piper_program(), "piper-tts")
        self.assertEqual(ctl.speaker(), "piper")


class StaticTests(unittest.TestCase):
    def test_the_window_shows_the_model_as_plain_text_only(self) -> None:
        text = (QS / "widgets/Assistant.qml").read_text()
        self.assertNotIn("Text.RichText", text)
        self.assertNotIn("Text.StyledText", text)
        self.assertNotIn("Text.MarkdownText", text)
        self.assertNotIn("Qt.openUrlExternally", text)
        self.assertGreaterEqual(text.count("textFormat: Text.PlainText"), 3)   # the messages, the warnings, the action

    def test_a_long_note_in_the_settings_menu_wraps_instead_of_being_cut(self) -> None:
        text = (QS / "widgets/SettingsMenu.qml").read_text()
        note = text[text.index('row.modelData.note || ""') - 400: text.index('row.modelData.note || ""')]
        self.assertIn("wrapMode: Text.WordWrap", note)
        self.assertIn("maximumLineCount: 6", note)
        self.assertIn("textColumn.implicitHeight", text)
        self.assertIn("footText.implicitHeight", text)               # and so does the line of messages at the bottom
        self.assertRegex(text, r"id: footText[\s\S]{0,400}wrapMode: Text.WordWrap")

    def test_the_window_never_runs_a_shell(self) -> None:
        text = (QS / "widgets/Assistant.qml").read_text()
        for word in ("sh -c", "bash -c", "/bin/sh"):
            self.assertNotIn(word, text)

    def test_the_script_runs_no_shell_for_a_tool(self) -> None:
        text = "\n".join(path.read_text() for path in sorted(TOOL.parent.glob("assistant_*.py")))
        self.assertGreaterEqual(len(list(TOOL.parent.glob("assistant_*.py"))), 4)       # the four parts
        self.assertNotIn("shell=True", text)
        self.assertNotIn("os.system", text)
        self.assertNotIn("eval(", text)

    def test_the_wrapper_answers_every_command_of_the_window(self) -> None:
        shell = (QS / "shell.qml").read_text()
        for name in ("toggle", "show", "hide", "listen", "say"):
            self.assertRegex(shell, r'target: "assistant"[\s\S]{0,900}function %s\(' % name)
        self.assertIn("Assistant 1.0 Assistant.qml", (QS / "widgets/qmldir").read_text())
        lua = (REPO_ROOT / "config/hypr/hyprland.lua").read_text()
        self.assertIn("qs ipc call assistant toggle", lua)
        self.assertIn("qs ipc call assistant listen", lua)
        self.assertIn("assistant_ctl.py", lua)


if __name__ == "__main__":
    unittest.main()
