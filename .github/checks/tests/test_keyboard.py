"""First-start keyboard question: AZERTY or QWERTY, asked once and remembered."""
from __future__ import annotations

import os
import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPT = REPO_ROOT / "config/quickshell/wille-keyboard.sh"
HYPRLAND = REPO_ROOT / "config/hypr/hyprland.lua"


class KeyboardScriptTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="wille-keyboard-")
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.scripts = self.root / "config/quickshell"
        (self.scripts / "widgets").mkdir(parents=True)
        shutil.copy(SCRIPT, self.scripts / "wille-keyboard.sh")
        (self.scripts / "widgets/keyboard.qml").write_text("// stand-in", encoding="utf-8")
        self.state = self.root / "state/wille/keyboard-layout"
        self.log = self.root / "calls.log"
        for name in ("qs", "hyprctl", "localectl"):
            self.fake(name)

    def fake(self, name: str) -> None:
        path = self.bin / name
        path.write_text(f'#!/bin/sh\necho "{name} $*" >> "{self.log}"\n', encoding="utf-8")
        path.chmod(path.stat().st_mode | stat.S_IXUSR)

    def run_script(self, *args: str, **env_extra: str) -> subprocess.CompletedProcess:
        env = {
            "PATH": f"{self.bin}:/usr/bin:/bin",
            "HOME": str(self.root),
            "XDG_CONFIG_HOME": str(self.root / "config"),
            "XDG_STATE_HOME": str(self.root / "state"),
            "WILLE_KEYBOARD_SYNC": "1",
        }
        env.update(env_extra)
        return subprocess.run(["bash", str(self.scripts / "wille-keyboard.sh"), *args],
                              env=env, text=True, capture_output=True, check=False)

    def calls(self) -> list[str]:
        return self.log.read_text(encoding="utf-8").splitlines() if self.log.exists() else []

    def test_first_run_asks_when_nothing_is_stored(self) -> None:
        result = self.run_script("--first-run")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(self.calls()), 1)
        self.assertTrue(self.calls()[0].startswith("qs --no-duplicate --path "))
        self.assertTrue(self.calls()[0].endswith("widgets/keyboard.qml"))

    def test_default_mode_is_first_run(self) -> None:
        self.run_script()
        self.assertEqual(len(self.calls()), 1)

    def test_a_stored_answer_is_never_asked_again(self) -> None:
        self.state.parent.mkdir(parents=True)
        self.state.write_text("fr\n", encoding="utf-8")
        self.assertEqual(self.run_script("--first-run").returncode, 0)
        self.assertEqual(self.calls(), [])

    def test_a_corrupt_answer_counts_as_no_answer(self) -> None:
        self.state.parent.mkdir(parents=True)
        self.state.write_text("dvorak\n", encoding="utf-8")
        self.assertEqual(self.run_script("--print").stdout.strip(), "unset")
        self.run_script("--first-run")
        self.assertEqual(len(self.calls()), 1)

    def test_a_layout_in_user_lua_is_respected(self) -> None:
        hypr = self.root / "config/hypr"
        hypr.mkdir(parents=True)
        (hypr / "user.lua").write_text('hl.config({ input = { kb_layout = "be" } })\n', encoding="utf-8")
        self.assertEqual(self.run_script("--first-run").returncode, 0)
        self.assertEqual(self.calls(), [])

    def test_a_commented_layout_in_user_lua_does_not_count(self) -> None:
        hypr = self.root / "config/hypr"
        hypr.mkdir(parents=True)
        (hypr / "user.lua").write_text('-- hl.config({ input = { kb_layout = "us" } })\n', encoding="utf-8")
        self.run_script("--first-run")
        self.assertEqual(len(self.calls()), 1)

    def test_set_stores_reloads_hyprland_and_sets_the_system_layout(self) -> None:
        result = self.run_script("--set", "fr", HYPRLAND_INSTANCE_SIGNATURE="x")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "fr")
        self.assertEqual(self.state.read_text(encoding="utf-8"), "fr\n")
        self.assertEqual(self.calls(), ["hyprctl reload", "localectl set-x11-keymap fr", "localectl set-keymap fr"])
        self.assertEqual(self.run_script("--print").stdout.strip(), "fr")

    def test_set_outside_hyprland_does_not_call_hyprctl(self) -> None:
        self.run_script("--set", "us")
        self.assertNotIn("hyprctl reload", self.calls())
        self.assertEqual(self.state.read_text(encoding="utf-8"), "us\n")

    def test_system_layout_can_be_left_alone(self) -> None:
        self.run_script("--set", "us", WILLE_KEYBOARD_SKIP_SYSTEM="1")
        self.assertEqual(self.calls(), [])

    def test_unknown_layouts_are_refused_and_nothing_is_written(self) -> None:
        for value in ("de", "", "fr; rm -rf /", "../../x"):
            with self.subTest(value=value):
                result = self.run_script("--set", value)
                self.assertEqual(result.returncode, 2)
        self.assertFalse(self.state.exists())
        self.assertEqual(self.calls(), [])

    def test_retest_forgets_the_answer_and_asks_again(self) -> None:
        self.state.parent.mkdir(parents=True)
        self.state.write_text("fr\n", encoding="utf-8")
        self.run_script("--retest")
        self.assertFalse(self.state.exists())
        self.assertEqual(len(self.calls()), 1)

    def test_missing_quickshell_is_not_an_error(self) -> None:
        (self.bin / "qs").unlink()
        # A machine that has Quickshell installed (the CI container does) must not leak it into
        # the test: a PATH of links to every program except qs.
        tools = self.root / "tools"
        tools.mkdir()
        for directory in ("/usr/bin", "/bin"):
            for name in os.listdir(directory) if os.path.isdir(directory) else []:
                if name != "qs" and not (tools / name).is_symlink():
                    (tools / name).symlink_to(os.path.join(directory, name))
        result = self.run_script("--first-run", PATH=f"{self.bin}:{tools}")
        self.assertEqual(result.returncode, 0)

    def vconsole(self, text: str) -> dict[str, str]:
        path = self.root / "vconsole.conf"
        path.write_text(text, encoding="utf-8")
        return {"WILLE_VCONSOLE_CONF": str(path)}

    def test_seed_takes_a_french_or_us_console_keymap_as_the_answer(self) -> None:
        cases = {"KEYMAP=fr\n": "fr", "KEYMAP=fr-latin9\n": "fr", 'KEYMAP="fr"\nFONT=ter-v16n\n': "fr",
                 "KEYMAP=us\n": "us", "KEYMAP=us-acentos\n": "us", "# c\nKEYMAP = US\n": "us"}
        for text, expected in cases.items():
            with self.subTest(text=text):
                shutil.rmtree(self.root / "state", ignore_errors=True)
                self.log.unlink(missing_ok=True)
                result = self.run_script("--seed", **self.vconsole(text))
                self.assertEqual(result.stdout.strip(), expected, result.stderr)
                self.assertEqual(self.state.read_text(encoding="utf-8"), expected + "\n")
                # Only the display-manager layout; the console keymap is not rewritten.
                self.assertEqual(self.calls(), [f"localectl set-x11-keymap {expected}"])
                self.run_script("--first-run", **self.vconsole(text))
                self.assertFalse(any(c.startswith("qs ") for c in self.calls()))

    def test_seed_leaves_unknown_keymaps_to_the_question(self) -> None:
        for text in ("KEYMAP=be-latin1\n", "KEYMAP=de-latin1\n", "FONT=x\n", "", "KEYMAP=\n", "KEYMAP=uk\n"):
            with self.subTest(text=text):
                result = self.run_script("--seed", **self.vconsole(text))
                self.assertEqual(result.returncode, 0)
                self.assertEqual(result.stdout.strip(), "")
                self.assertFalse(self.state.exists())

    def test_seed_without_a_vconsole_file_asks_later(self) -> None:
        result = self.run_script("--seed", WILLE_VCONSOLE_CONF=str(self.root / "missing"))
        self.assertEqual(result.stdout.strip(), "")
        self.assertFalse(self.state.exists())

    def test_seed_never_overrides_an_answer_or_user_lua(self) -> None:
        self.state.parent.mkdir(parents=True)
        self.state.write_text("us\n", encoding="utf-8")
        self.run_script("--seed", **self.vconsole("KEYMAP=fr\n"))
        self.assertEqual(self.state.read_text(encoding="utf-8"), "us\n")
        self.state.unlink()
        hypr = self.root / "config/hypr"
        hypr.mkdir(parents=True)
        (hypr / "user.lua").write_text('hl.config({ input = { kb_layout = "be" } })\n', encoding="utf-8")
        self.run_script("--seed", **self.vconsole("KEYMAP=fr\n"))
        self.assertFalse(self.state.exists())

    def test_seed_can_leave_the_system_alone(self) -> None:
        self.run_script("--seed", WILLE_KEYBOARD_SKIP_SYSTEM="1", **self.vconsole("KEYMAP=fr\n"))
        self.assertEqual(self.state.read_text(encoding="utf-8"), "fr\n")
        self.assertEqual(self.calls(), [])

    def test_set_keeps_a_console_keymap_that_already_means_the_same_layout(self) -> None:
        self.run_script("--set", "fr", **self.vconsole("KEYMAP=fr-latin9\n"))
        self.assertEqual(self.calls(), ["localectl set-x11-keymap fr"])
        self.log.unlink()
        self.run_script("--set", "us", **self.vconsole("KEYMAP=fr-latin9\n"))
        self.assertEqual(self.calls(), ["localectl set-x11-keymap us", "localectl set-keymap us"])

    def test_unknown_options_print_usage(self) -> None:
        result = self.run_script("--bogus")
        self.assertEqual(result.returncode, 2)
        self.assertIn("usage", result.stderr)


class LaunchConfigTests(unittest.TestCase):
    """hyprland.lua is the only thing that starts the desktop: one of each part."""

    def setUp(self) -> None:
        self.text = HYPRLAND.read_text(encoding="utf-8")

    def test_the_stored_layout_feeds_kb_layout(self) -> None:
        self.assertIn("kb_layout = saved_keyboard_layout(),", self.text)
        self.assertIn('.. "/wille/keyboard-layout"', self.text)

    def test_the_keyboard_question_runs_before_the_lock(self) -> None:
        question = self.text.index('quickshell_script("wille-keyboard.sh") .. " --first-run; "')
        lock = self.text.index('quickshell_script("lock-on-start.sh")')
        self.assertLess(question, lock)

    def test_background_programs_start_only_when_not_already_running(self) -> None:
        for name in ("hypridle", "udiskie", "waybar", "awww-daemon"):
            with self.subTest(name=name):
                self.assertIn(f'once("{name}",', self.text)
                self.assertNotIn(f'hl.exec_cmd("{name}")', self.text)
        self.assertNotIn('hl.exec_cmd("/usr/bin/waybar")', self.text)
        self.assertIn("pgrep -u", self.text)

    def test_the_desktop_shell_refuses_a_second_instance(self) -> None:
        self.assertIn('" --exec " .. quickshell_command .. " --no-duplicate")', self.text)

    def test_hyprland_starts_once_per_hook(self) -> None:
        self.assertEqual(self.text.count('hl.on("hyprland.start"'), 1)
        self.assertEqual(self.text.count('quickshell_script("wille-keyboard.sh")'), 1)


if __name__ == "__main__":
    unittest.main()
