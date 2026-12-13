"""scripts/wille-shot.sh: a screenshot you can copy, save or open afterwards."""
from __future__ import annotations

import subprocess
import tempfile
import time
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
SHOT = REPO_ROOT / "config/quickshell/scripts/wille-shot.sh"
PANEL = REPO_ROOT / "config/quickshell/widgets/ShotPanel.qml"


class ShotTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="wille-shot-")
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.calls = self.root / "calls"
        self.saved = self.root / "Screenshots"
        self.waiting = self.root / "wait"
        self.fake("slurp", 'echo "10,20 300x200"')
        self.fake("grim", 'for last; do :; done; printf PNGDATA > "$last"')
        self.fake("wl-copy", f'cat > {self.root}/clipboard')
        self.fake("xdg-open", 'echo "xdg-open $@" >> ' + str(self.calls))
        self.fake("notify-send", 'echo "notify $@" >> ' + str(self.calls))
        self.fake("qs", 'echo "qs $@" >> ' + str(self.calls))

    def fake(self, name: str, body: str) -> None:
        path = self.bin / name
        path.write_text(f"#!/bin/sh\n{body}\n")
        path.chmod(0o755)

    def run_shot(self, *args: str) -> subprocess.CompletedProcess[str]:
        env = {"PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.root),
               "WILLE_SHOT_DIR": str(self.saved), "WILLE_SHOT_TMP": str(self.waiting)}
        return subprocess.run([str(SHOT), *args], env=env, text=True, capture_output=True, timeout=30)

    def log(self) -> str:
        return self.calls.read_text() if self.calls.exists() else ""

    def waiting_files(self) -> list[Path]:
        return sorted(self.waiting.glob("*.png")) if self.waiting.exists() else []

    def test_a_shot_waits_for_the_panel_and_is_not_saved_yet(self) -> None:
        done = self.run_shot("region")
        self.assertEqual(done.returncode, 0, done.stderr)
        files = self.waiting_files()
        self.assertEqual(len(files), 1)
        self.assertIn(f"qs ipc call shot show {files[0]}", self.log())
        self.assertFalse(self.saved.exists())

    def test_without_the_shell_the_shot_is_saved_at_once(self) -> None:
        self.fake("qs", "exit 1")
        self.run_shot("screen")
        self.assertEqual(self.waiting_files(), [])
        saved = list(self.saved.glob("*.png"))
        self.assertEqual(len(saved), 1)
        self.assertEqual(saved[0].read_text(), "PNGDATA")
        self.assertIn("Screenshot saved", self.log())

    def test_escape_while_drawing_the_region_takes_nothing(self) -> None:
        self.fake("slurp", "exit 1")
        self.assertEqual(self.run_shot("region").returncode, 0)
        self.assertEqual(self.waiting_files(), [])
        self.assertNotIn("qs ", self.log())

    def test_copy_fills_the_clipboard_and_drops_the_file(self) -> None:
        self.run_shot("region")
        file = self.waiting_files()[0]
        self.assertEqual(self.run_shot("--copy", str(file)).returncode, 0)
        self.assertEqual((self.root / "clipboard").read_text(), "PNGDATA")
        self.assertFalse(file.exists())
        self.assertFalse(self.saved.exists())

    def test_save_moves_it_under_a_free_name(self) -> None:
        for _ in range(2):
            self.run_shot("region")
        first, second = self.waiting_files()
        # Same second, same name: the second must not overwrite the first.
        one = self.run_shot("--save", str(first)).stdout.strip()
        two = self.run_shot("--save", str(second)).stdout.strip()
        self.assertNotEqual(one, two)
        self.assertEqual(len(list(self.saved.glob("*.png"))), 2)
        self.assertEqual(self.waiting_files(), [])

    def test_open_saves_then_opens_the_saved_file(self) -> None:
        self.run_shot("region")
        file = self.waiting_files()[0]
        out = self.run_shot("--open", str(file)).stdout.strip()
        self.assertTrue(Path(out).is_file())
        for _ in range(20):
            if "xdg-open" in self.log():
                break
            time.sleep(0.1)
        self.assertIn(f"xdg-open {out}", self.log())

    def test_discard_deletes_it(self) -> None:
        self.run_shot("region")
        file = self.waiting_files()[0]
        self.assertEqual(self.run_shot("--discard", str(file)).returncode, 0)
        self.assertFalse(file.exists())

    def test_it_only_touches_its_own_files(self) -> None:
        mine_but_elsewhere = self.root / "wille-x.png"
        mine_but_elsewhere.write_text("x")
        self.waiting.mkdir(exist_ok=True)
        other = self.waiting / "notes.txt"
        other.write_text("x")
        for action in ("--copy", "--save", "--open", "--discard"):
            for path in (mine_but_elsewhere, other, self.waiting / ".." / "wille-x.png", Path("/etc/passwd")):
                self.assertNotEqual(self.run_shot(action, str(path)).returncode, 0, f"{action} {path}")
        self.assertTrue(mine_but_elsewhere.exists() and other.exists())

    def test_missing_programs_and_bad_usage_are_reported(self) -> None:
        (self.bin / "grim").unlink()
        self.assertNotEqual(self.run_shot("region").returncode, 0)
        self.assertIn("grim is not installed", self.log())
        self.assertEqual(self.run_shot("--frobnicate").returncode, 2)


class WiringTests(unittest.TestCase):
    def test_keys_start_it_and_the_shell_has_the_panel(self) -> None:
        lua = (REPO_ROOT / "config/hypr/hyprland.lua").read_text()
        self.assertIn('wille-shot.sh") .. " region"', lua)
        self.assertIn('wille-shot.sh") .. " screen"', lua)
        self.assertNotIn("hyprshot -m", lua)
        self.assertIn("ShotPanel {}", (REPO_ROOT / "config/quickshell/shell.qml").read_text())
        self.assertIn("ShotPanel 1.0 ShotPanel.qml", (REPO_ROOT / "config/quickshell/widgets/qmldir").read_text())

    def test_the_panel_offers_the_four_choices_and_never_takes_the_keyboard(self) -> None:
        panel = PANEL.read_text()
        for action in ('"--copy"', '"--save"', '"--open"', '"--discard"'):
            self.assertIn(f"root.choose({action})", panel)
        self.assertIn("WlrKeyboardFocus.None", panel)
        # Ignoring the panel saves the picture; it must never be dropped by the timer.
        self.assertIn('root.choose("--save")', panel)

    def test_programs_it_needs_are_listed(self) -> None:
        packages = (REPO_ROOT / "packages/pacman.txt").read_text().split()
        for name in ("grim", "slurp", "wl-clipboard", "libnotify"):
            self.assertIn(name, packages)


if __name__ == "__main__":
    unittest.main()
