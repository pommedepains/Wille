"""The text in the middle of the Waybar can be changed from the settings."""
from __future__ import annotations

import json
import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
SETTINGS = REPO_ROOT / "config/quickshell/wille-settings.sh"
TITLE = REPO_ROOT / "config/quickshell/scripts/wille-title.sh"


class BarTitleTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="wille-title-")
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.signals = self.root / "signals"
        pkill = self.bin / "pkill"
        pkill.write_text(f'#!/bin/sh\necho "$@" >> {self.signals}\n')
        pkill.chmod(pkill.stat().st_mode | stat.S_IXUSR)

    def env(self) -> dict[str, str]:
        return {"PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.root), "USER": "pdpe",
                "XDG_CONFIG_HOME": str(self.root / "config"), "XDG_STATE_HOME": str(self.root / "state"),
                "WILLE_LOG_FILE": str(self.root / "log")}

    def call(self, script: Path, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([str(script), *args], env=self.env(), text=True, capture_output=True, check=False)

    def text(self) -> str:
        done = self.call(TITLE)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)["text"]          # always valid JSON, one line

    def set(self, key: str, value: str) -> None:
        self.assertEqual(self.call(SETTINGS, "--set", key, value).returncode, 0)

    def test_the_default_is_wille(self) -> None:
        self.assertEqual(self.text(), "WILLE")

    def test_the_user_name_and_the_host_name_can_be_shown(self) -> None:
        self.set("bar-title", "user")
        self.assertEqual(self.text(), "PDPE")
        self.set("bar-title", "host")
        self.assertEqual(self.text(), Path("/proc/sys/kernel/hostname").read_text().strip().upper()[:24])

    def test_none_leaves_the_module_empty_so_waybar_hides_it(self) -> None:
        self.set("bar-title", "none")
        self.assertEqual(self.text(), "")

    def test_custom_text_is_escaped_for_markup_and_json(self) -> None:
        self.set("bar-title", "custom")
        words = 'A&B <"x"> \\ ends here!!!'
        self.assertEqual(len(words), 24)
        self.set("bar-text", words)
        done = self.call(TITLE)
        self.assertEqual(done.stdout.count("\n"), 1)
        shown = json.loads(done.stdout)["text"]
        self.assertEqual(shown, 'A&amp;B &lt;"x"&gt; \\ ends here!!!')
        self.assertNotIn("<", shown.replace("&lt;", ""))

    def test_more_than_24_characters_is_refused_and_a_hand_edited_one_is_ignored(self) -> None:
        self.set("bar-title", "custom")
        refused = subprocess.run([str(SETTINGS), "--set", "bar-text", "x" * 25], env=self.env(),
                                 capture_output=True, text=True, timeout=20)
        self.assertEqual(refused.returncode, 2)
        conf = self.root / "config/wille/wille.conf"
        conf.write_text(conf.read_text() + "bar-text = " + "y" * 40 + "\n")
        self.assertEqual(self.text(), "WILLE")

    def test_custom_without_words_falls_back_to_the_default_words(self) -> None:
        self.set("bar-title", "custom")
        self.assertEqual(self.text(), "WILLE")

    def test_an_unknown_choice_counts_as_the_default(self) -> None:
        conf = self.root / "config/wille/wille.conf"
        conf.parent.mkdir(parents=True)
        conf.write_text("bar-title = banana\n")
        self.assertEqual(self.text(), "WILLE")

    def test_changing_the_title_makes_waybar_redraw_it(self) -> None:
        self.set("bar-title", "user")
        self.assertIn("-RTMIN+9 -x waybar", self.signals.read_text())
        self.signals.unlink()
        self.set("sounds", "off")
        self.assertFalse(self.signals.exists())

    def test_waybar_is_wired_to_the_script_and_the_signal(self) -> None:
        text = (REPO_ROOT / "config/waybar/config.jsonc").read_text(encoding="utf-8")
        start = text.index('"custom/wille": {')
        block = text[start:text.index("\n  }", start)]
        for needle in ("wille-title.sh", '"return-type": "json"', '"signal": 9', "{}</span>"):
            self.assertIn(needle, block)
        self.assertTrue(os.access(TITLE, os.X_OK))


if __name__ == "__main__":
    unittest.main()
