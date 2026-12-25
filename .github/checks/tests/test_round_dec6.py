"""Security audit of December 26: what a settings archive, a package list or a shared /tmp can do."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
QS = REPO_ROOT / "config/quickshell"
LUA = REPO_ROOT / "config/hypr/hyprland.lua"
DOCTOR = QS / "wille-doctor.sh"


class ProgramCommandTests(unittest.TestCase):
    def setUp(self) -> None:
        text = LUA.read_text(encoding="utf-8")
        match = re.search(r"local function safe_command\(value, default\).*?\nend\n", text, re.S)
        self.assertIsNotNone(match)
        self.function = match.group(0)

    def test_browser_file_manager_and_terminal_all_go_through_the_same_check(self) -> None:
        text = LUA.read_text(encoding="utf-8")
        self.assertIn('safe_command(wille_conf("browser"), "vivaldi")', text)
        self.assertIn('safe_command(wille_conf("file-manager"), "dolphin")', text)
        self.assertIn("safe_command(chosen_terminal, nil)", text)

    @unittest.skipUnless(shutil.which("lua5.4") or shutil.which("lua"), "no Lua interpreter")
    def test_only_plain_words_pass(self) -> None:
        lua = shutil.which("lua5.4") or shutil.which("lua")
        cases = {
            "firefox": "firefox",
            "firefox --private-window": "firefox --private-window",
            "flatpak run --branch=stable org.mozilla.firefox @@u": "flatpak run --branch=stable org.mozilla.firefox @@u",
            "firefox; touch /tmp/x": "DEFAULT",
            "x | y": "DEFAULT",
            "$(id)": "DEFAULT",
            "`id`": "DEFAULT",
            "a && b": "DEFAULT",
            "a > b": "DEFAULT",
            "a 'b'": "DEFAULT",
        }
        for value, expected in cases.items():
            program = self.function + f'\nio.write(safe_command([==[{value}]==], "DEFAULT"))'
            done = subprocess.run([lua, "-e", program], capture_output=True, text=True, timeout=10)
            self.assertEqual(done.stdout, expected, value)


class DoctorPackageTests(unittest.TestCase):
    def test_a_package_name_that_looks_like_an_option_is_never_passed_to_pacman(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bin_dir = root / "bin"
            bin_dir.mkdir()
            log = root / "calls.log"
            for name in ("sudo", "pacman"):
                path = bin_dir / name
                path.write_text(f'#!/bin/sh\necho "{name} $*" >> "{log}"\n' + ('"$@"\n' if name == "sudo" else ""))
                path.chmod(0o755)
            (root / "commands.txt").write_text("grim | --overwrite=* | required\nwf-recorder | wf-recorder | optional\n")
            (root / "health").write_text(
                "boot=x\nalert\tMISSING PROGRAM grim\n"
                "advisory\tOPTIONAL PROGRAMS MISSING one (--noconfirm), two (wf-recorder)\n")
            env = dict(os.environ, PATH=f"{bin_dir}:{os.environ['PATH']}", WILLE_DOCTOR_NO_RUN="1",
                       WILLE_HEALTH_FILE=str(root / "health"), WILLE_COMMANDS_FILE=str(root / "commands.txt"),
                       WILLE_LOG_FILE=str(root / "log"), XDG_STATE_HOME=str(root / "state"))
            done = subprocess.run(["bash", str(DOCTOR), "--fix", "--yes"], env=env, capture_output=True,
                                  text=True, timeout=30)
            calls = log.read_text() if log.exists() else ""
            self.assertNotIn("--overwrite", calls, done.stdout)
            self.assertNotIn("(--noconfirm)", calls)
            self.assertNotIn(" --noconfirm --noconfirm", calls)
            self.assertIn("pacman -S --needed --noconfirm -- wf-recorder", calls)


class InstallerTests(unittest.TestCase):
    def test_the_work_folder_has_an_unguessable_name_and_is_created_private(self) -> None:
        text = (REPO_ROOT / "install.sh").read_text(encoding="utf-8")
        self.assertRegex(text, r'readonly CLONE_DIR="\$\{TMPDIR:-/tmp\}/Wille-install-\$\$-\$\{RANDOM\}')
        self.assertEqual(text.count('mkdir -m 700 -- "$CLONE_DIR"'), 2)

    def test_the_gradle_download_is_pinned_by_checksum(self) -> None:
        props = (REPO_ROOT / "android/gradle/wrapper/gradle-wrapper.properties").read_text()
        self.assertRegex(props, r"(?m)^distributionSha256Sum=[0-9a-f]{64}$")


if __name__ == "__main__":
    unittest.main()
