"""scripts/wille-shot.sh: a screenshot you can copy, save or open afterwards."""
from __future__ import annotations

import os
import shutil
import sys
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
        self.extra_env: dict[str, str] = {}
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
        # The panel answers; the area overlay is not loaded unless a test says so.
        self.fake("qs", 'echo "qs $@" >> ' + str(self.calls) + '\ncase "$3" in shotselect) exit 1 ;; esac')
        self.fake("hyprctl", 'echo \'[{"name":"DP-1","focused":false},{"name":"eDP-1","focused":true}]\'')
        self.fake("tesseract", 'case "$1" in --list-langs) printf "List of available languages (2):\\neng\\nfra\\n" ;; '
                  '*) echo "tesseract $@" >> ' + str(self.calls) + '; printf "Hello world\\n\\n" ;; esac')

    def fake(self, name: str, body: str) -> None:
        path = self.bin / name
        path.write_text(f"#!/bin/sh\n{body}\n")
        path.chmod(0o755)

    def run_shot(self, *args: str) -> subprocess.CompletedProcess[str]:
        # The Python that runs the tests comes first: it is the one that has Pillow (CI sets it up).
        env = {"PATH": f"{self.bin}:{os.path.dirname(sys.executable)}:/usr/bin:/bin", "HOME": str(self.root),
               "WILLE_SHOT_DIR": str(self.saved), "WILLE_SHOT_TMP": str(self.waiting), **self.extra_env}
        return subprocess.run([str(SHOT), *args], env=env, text=True, capture_output=True, timeout=30)

    def log(self) -> str:
        return self.calls.read_text() if self.calls.exists() else ""

    def waiting_files(self) -> list[Path]:
        return sorted(self.waiting.glob("*.png")) if self.waiting.exists() else []

    def save_with_setting(self, value: str | None) -> subprocess.CompletedProcess[str]:
        """--save with no WILLE_SHOT_DIR, so the setting "shot-dir" decides the folder."""
        conf = self.root / ".config/wille/wille.conf"
        conf.parent.mkdir(parents=True, exist_ok=True)
        conf.write_text("" if value is None else f"shot-dir = {value}\n", encoding="utf-8")
        self.waiting.mkdir(exist_ok=True)
        picture = self.waiting / f"wille-{abs(hash(value))}.png"
        picture.write_bytes(b"PNGDATA")
        env = {"PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.root), "WILLE_SHOT_TMP": str(self.waiting),
               "XDG_CONFIG_HOME": str(self.root / ".config"), "XDG_STATE_HOME": str(self.root / "state")}
        return subprocess.run([str(SHOT), "--save", str(picture)], env=env, text=True, capture_output=True, timeout=30)

    def test_the_screenshot_folder_is_a_setting_inside_the_home_directory(self) -> None:
        done = self.save_with_setting(None)
        self.assertEqual(Path(done.stdout.strip()).parent, self.root / "Screenshots")
        done = self.save_with_setting("~/Pictures/Shots")
        self.assertEqual(Path(done.stdout.strip()).parent, self.root / "Pictures/Shots")
        self.assertEqual(Path(done.stdout.strip()).read_bytes(), b"PNGDATA")
        done = self.save_with_setting(f"{self.root}/Elsewhere")
        self.assertEqual(Path(done.stdout.strip()).parent, self.root / "Elsewhere")

    def test_a_folder_outside_home_or_with_dots_keeps_the_default(self) -> None:
        for value in ("/etc", "/tmp/shots", "~/../outside", f"{self.root}/a/../../b", "relative/folder", "~"):
            done = self.save_with_setting(value)
            self.assertEqual(Path(done.stdout.strip()).parent, self.root / "Screenshots", value)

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
        self.assertNotIn("ipc call shot show", self.log())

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

    # ── the area overlay ──────────────────────────────────────────────

    def overlay_up(self) -> None:
        self.fake("qs", 'echo "qs $@" >> ' + str(self.calls))
        self.fake("grim", 'echo "grim $@" >> ' + str(self.calls) + '; for last; do :; done; printf FROZEN > "$last"')

    def frozen_file(self) -> Path:
        files = sorted(self.waiting.glob("wille-frozen-*.png"))
        self.assertEqual(len(files), 1, files)
        return files[0]

    def test_region_freezes_the_focused_monitor_and_asks_the_overlay(self) -> None:
        self.overlay_up()
        done = self.run_shot("region")
        self.assertEqual(done.returncode, 0, done.stderr)
        frozen = self.frozen_file()
        self.assertIn(f"grim -o eDP-1 {frozen}", self.log())
        self.assertIn(f"qs ipc call shotselect show {frozen} region eDP-1", self.log())
        self.assertNotIn("ipc call shot show", self.log())    # nothing to offer before a choice

    def test_text_mode_starts_the_same_overlay_in_text_mode(self) -> None:
        self.overlay_up()
        self.run_shot("text")
        self.assertIn(f"shotselect show {self.frozen_file()} text eDP-1", self.log())

    def test_without_the_overlay_slurp_draws_the_rectangle_and_no_frozen_file_is_left(self) -> None:
        self.run_shot("region")        # the default fake qs refuses shotselect
        self.assertEqual(list(self.waiting.glob("wille-frozen-*")), [])
        self.assertEqual(len(self.waiting_files()), 1)

    def test_an_unknown_monitor_falls_back_to_slurp(self) -> None:
        self.overlay_up()
        self.fake("hyprctl", "exit 1")
        self.run_shot("region")
        self.assertEqual(list(self.waiting.glob("wille-frozen-*")), [])
        self.assertNotIn("shotselect", self.log())
        self.assertEqual(len(self.waiting_files()), 1)

    def make_frozen(self, name: str = "wille-frozen-test.png") -> Path:
        from PIL import Image
        self.waiting.mkdir(exist_ok=True)
        path = self.waiting / name
        picture = Image.new("RGB", (400, 300), (255, 255, 255))
        for x in range(100, 200):
            for y in range(50, 100):
                picture.putpixel((x, y), (200, 0, 0))
        picture.save(path)
        return path

    def test_area_cuts_the_rectangle_and_offers_the_panel(self) -> None:
        from PIL import Image
        frozen = self.make_frozen()
        done = self.run_shot("--area", str(frozen), "region", "100", "50", "100", "50")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertFalse(frozen.exists())
        piece = self.waiting_files()[0]
        with Image.open(piece) as image:
            self.assertEqual(image.size, (100, 50))
            self.assertEqual(image.getpixel((0, 0)), (200, 0, 0))
        self.assertIn(f"qs ipc call shot show {piece}", self.log())

    def test_area_in_text_mode_copies_the_text_and_keeps_no_picture(self) -> None:
        frozen = self.make_frozen()
        done = self.run_shot("--area", str(frozen), "text", "0", "0", "400", "300")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual((self.root / "clipboard").read_text(), "Hello world")
        self.assertEqual(list(self.waiting.glob("*.png")), [])
        self.assertIn("-l eng+fra --psm 6", self.log())
        self.assertIn("Text copied", self.log())

    def test_only_the_languages_that_are_installed_are_used(self) -> None:
        frozen = self.make_frozen()
        self.extra_env["WILLE_OCR_LANGS"] = "eng+deu+fra"
        self.run_shot("--area", str(frozen), "text", "0", "0", "40", "30")
        self.assertIn("-l eng+fra", self.log())
        self.assertNotIn("deu", self.log())

    def test_text_that_is_not_there_says_so_and_copies_nothing(self) -> None:
        self.fake("tesseract", 'case "$1" in --list-langs) printf "eng\\n" ;; *) printf " \\n\\f" ;; esac')
        frozen = self.make_frozen()
        self.assertEqual(self.run_shot("--area", str(frozen), "text", "0", "0", "40", "30").returncode, 0)
        self.assertIn("No text found", self.log())
        self.assertFalse((self.root / "clipboard").exists())

    def test_text_mode_needs_tesseract(self) -> None:
        # A PATH with the tools the script needs, and no tesseract.
        (self.bin / "tesseract").unlink()
        tools = self.root / "tools"
        tools.mkdir()
        for name in ("bash", "env", "date", "mkdir", "chmod", "dirname", "readlink", "python3",
                     "timeout", "cat", "rm", "mv", "grep", "sed", "tr", "head"):
            found = shutil.which(name, path="/usr/bin:/bin")
            if found:
                (tools / name).symlink_to(found)
        self.extra_env["PATH"] = f"{self.bin}:{tools}"
        self.assertNotEqual(self.run_shot("text").returncode, 0)
        self.assertIn("tesseract is not installed", self.log())
        self.assertEqual(list(self.waiting.glob("*")) if self.waiting.exists() else [], [])

    def test_a_rectangle_outside_the_picture_is_reported_and_cleaned_up(self) -> None:
        frozen = self.make_frozen()
        done = self.run_shot("--area", str(frozen), "region", "900", "900", "10", "10")
        self.assertNotEqual(done.returncode, 0)
        self.assertFalse(frozen.exists())
        self.assertIn("Nothing to capture", self.log())

    def test_area_refuses_bad_numbers_modes_and_foreign_files(self) -> None:
        for args in (("region", "1; rm -rf", "0", "10", "10"), ("region", "-5", "0", "10", "10"),
                     ("region", "0", "0", "10")):
            frozen = self.make_frozen()
            self.assertNotEqual(self.run_shot("--area", str(frozen), *args).returncode, 0, args)
        frozen = self.make_frozen()
        self.assertEqual(self.run_shot("--area", str(frozen), "video", "0", "0", "10", "10").returncode, 2)
        outside = self.root / "wille-frozen-x.png"
        outside.write_text("x")
        self.assertNotEqual(self.run_shot("--area", str(outside), "region", "0", "0", "10", "10").returncode, 0)
        self.assertTrue(outside.exists())

    def test_cancel_drops_the_frozen_file_and_only_that(self) -> None:
        frozen = self.make_frozen()
        self.assertEqual(self.run_shot("--cancel", str(frozen)).returncode, 0)
        self.assertFalse(frozen.exists())
        self.assertEqual(self.run_shot("--cancel", "/etc/passwd").returncode, 1)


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

    def test_the_area_overlay_is_wired_and_draws_both_lines(self) -> None:
        select = (REPO_ROOT / "config/quickshell/widgets/ShotSelect.qml").read_text()
        self.assertIn("ShotSelect {}", (REPO_ROOT / "config/quickshell/shell.qml").read_text())
        self.assertIn("ShotSelect 1.0 ShotSelect.qml", (REPO_ROOT / "config/quickshell/widgets/qmldir").read_text())
        self.assertIn('target: "shotselect"', select)
        # One line along each axis, following the pointer.
        self.assertIn("x: root.mx; y: 0; width: 1; height: parent.height", select)
        self.assertIn("x: 0; y: root.my; width: parent.width; height: 1", select)
        self.assertIn("Qt.CrossCursor", select)
        self.assertIn("Qt.Key_Tab", select)
        self.assertIn("Qt.Key_Escape", select)
        for argument in ('"--area"', '"--cancel"'):
            self.assertIn(argument, select)
        self.assertIn("WlrKeyboardFocus.Exclusive", select)
        self.assertIn("ShotRect.label(", select)
        self.assertNotRegex(select, r"#[0-9a-fA-F]{6}")

    def test_the_text_key_and_the_packages(self) -> None:
        lua = (REPO_ROOT / "config/hypr/hyprland.lua").read_text()
        self.assertIn('hl.bind("CTRL + Print", exec(quickshell_script("scripts/wille-shot.sh") .. " text"))', lua)
        packages = (REPO_ROOT / "packages/pacman.txt").read_text().split()
        for name in ("tesseract", "tesseract-data-eng", "tesseract-data-fra"):
            self.assertIn(name, packages)
        self.assertIn("tesseract | tesseract | optional", (REPO_ROOT / "packages/commands.txt").read_text())


class CropTests(unittest.TestCase):
    CROP = REPO_ROOT / "config/quickshell/scripts/shot_crop.py"

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="wille-crop-")
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)

    def crop(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(["python3", str(self.CROP), *args], text=True, capture_output=True, timeout=30)

    def picture(self, color: tuple[int, int, int]) -> Path:
        from PIL import Image
        path = self.root / "in.png"
        Image.new("RGB", (200, 100), color).save(path)
        return path

    def test_the_rectangle_is_clipped_to_the_picture(self) -> None:
        from PIL import Image
        out = self.root / "out.png"
        self.assertEqual(self.crop(str(self.picture((10, 20, 30))), str(out), "150", "60", "500", "500").returncode, 0)
        with Image.open(out) as image:
            self.assertEqual(image.size, (50, 40))

    def test_nothing_to_cut_and_bad_arguments(self) -> None:
        source = str(self.picture((0, 0, 0)))
        self.assertEqual(self.crop(source, str(self.root / "o.png"), "300", "0", "10", "10").returncode, 1)
        self.assertEqual(self.crop(source, str(self.root / "o.png"), "a", "0", "10", "10").returncode, 2)
        self.assertEqual(self.crop(source).returncode, 2)

    def test_text_for_reading_is_twice_as_large_and_dark_on_light(self) -> None:
        from PIL import Image
        out = self.root / "out.png"
        # Light text on a dark ground: the cut is turned round and doubled.
        from PIL import ImageDraw
        path = self.root / "dark.png"
        dark = Image.new("RGB", (60, 30), (10, 10, 10))
        ImageDraw.Draw(dark).rectangle((10, 10, 20, 20), fill=(240, 240, 240))
        dark.save(path)
        self.assertEqual(self.crop(str(path), str(out), "0", "0", "60", "30", "--ocr").returncode, 0)
        with Image.open(out) as image:
            self.assertEqual(image.size, (120, 60))
            self.assertGreater(image.convert("L").getpixel((2, 2)), 200)


if __name__ == "__main__":
    unittest.main()
