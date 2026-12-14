"""The angular cursor theme, the editable shortcuts and the shared motion values."""
from __future__ import annotations

import os
import re
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
THEME_DIR = REPO_ROOT / "assets/cursors/Wille-Angular"
SETTINGS = REPO_ROOT / "config/quickshell/wille-settings.sh"
CURSOR = REPO_ROOT / "config/quickshell/scripts/wille-cursor.sh"
LUA = REPO_ROOT / "config/hypr/hyprland.lua"
INSTALL = REPO_ROOT / "install.sh"
SHELL = REPO_ROOT / "config/quickshell"


def read_xcursor(path: Path) -> list[tuple[int, int, int, int, int]]:
    """(size, width, height, xhot, yhot) of every image in an Xcursor file."""
    data = path.read_bytes()
    magic, header, _version, count = struct.unpack("<4sIII", data[:16])
    assert magic == b"Xcur" and header == 16
    images = []
    for i in range(count):
        kind, size, offset = struct.unpack("<III", data[16 + 12 * i:28 + 12 * i])
        assert kind == 0xFFFD0002
        _h, _k, _s, _v, width, height, xhot, yhot, _delay = struct.unpack("<9I", data[offset:offset + 36])
        assert len(data) >= offset + 36 + 4 * width * height
        images.append((size, width, height, xhot, yhot))
    return images


class CursorThemeTests(unittest.TestCase):
    def test_every_shape_is_a_valid_xcursor_with_four_sizes(self) -> None:
        shapes = sorted((THEME_DIR / "cursors").iterdir())
        self.assertGreaterEqual(len(shapes), 15)
        for shape in shapes:
            images = read_xcursor(shape)
            self.assertEqual([i[0] for i in images], [24, 32, 48, 64], shape.name)
            for size, width, height, xhot, yhot in images:
                self.assertEqual((width, height), (size, size))
                self.assertTrue(0 <= xhot < size and 0 <= yhot < size, f"{shape.name} hotspot")

    def test_aliases_point_at_real_shapes_and_cover_the_usual_names(self) -> None:
        names = {p.name for p in (THEME_DIR / "cursors").iterdir()}
        aliases = dict(line.split() for line in (THEME_DIR / "aliases").read_text().splitlines() if line)
        for name, target in aliases.items():
            self.assertIn(target, names, f"{name} -> {target}")
            self.assertNotIn(name, names)
        for needed in ("default", "pointer", "hand2", "xterm", "watch", "fleur", "sb_h_double_arrow",
                       "top_left_corner", "bottom_right_corner", "crossed_circle", "question_arrow"):
            self.assertIn(needed, set(aliases) | names)
        self.assertIn("left_ptr", names)

    def test_the_pictures_use_only_the_palette(self) -> None:
        source = (REPO_ROOT / "tools/make-cursors.py").read_text()
        for colour in ("(10, 10, 10, 255)", "(232, 232, 232, 255)", "(30, 200, 240, 255)"):
            self.assertIn(colour, source)
        self.assertNotIn("ellipse", source)       # nothing round
        self.assertNotIn("arc(", source)

    def test_the_installer_copies_the_shapes_and_links_the_aliases(self) -> None:
        text = INSTALL.read_text()
        self.assertIn("install_cursor_theme\n", text)
        start = text.index("install_cursor_theme() {")
        end = text.index("\n}\n", start) + 3
        function = text[start:end]
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp) / "data"
            script = (f'ok() {{ :; }}; warn() {{ echo "warn: $*" >&2; }}\n'
                      f'CLONE_DIR={REPO_ROOT}\nexport XDG_DATA_HOME={data}\n{function}\ninstall_cursor_theme\n')
            done = subprocess.run(["bash", "-c", script], capture_output=True, text=True, timeout=60)
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertEqual(done.stderr, "")
            installed = data / "icons/Wille-Angular/cursors"
            self.assertTrue((installed / "left_ptr").is_file())
            link = installed / "default"
            self.assertTrue(link.is_symlink())
            self.assertEqual(os.readlink(link), "left_ptr")
            self.assertTrue((data / "icons/Wille-Angular/index.theme").is_file())


class CursorSettingTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="wille-cursor-")
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.calls = self.root / "calls"
        for name in ("hyprctl", "gsettings"):
            fake = self.bin / name
            fake.write_text(f'#!/bin/sh\necho "{name} $@" >> {self.calls}\n')
            fake.chmod(0o755)
        self.env = {"PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.root),
                    "WILLE_SETTINGS_FILE": str(self.root / "wille.conf"),
                    "XDG_CONFIG_HOME": str(self.root / "config")}

    def run_script(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run([str(args[0]), *args[1:]], env=self.env, capture_output=True,
                              text=True, timeout=30)

    def test_default_is_the_angular_theme_at_24(self) -> None:
        self.assertEqual(self.run_script(CURSOR, "--print").stdout.strip(), "Wille-Angular 24")

    def test_choosing_a_size_applies_it_at_once(self) -> None:
        done = self.run_script(SETTINGS, "--set", "cursor-size", "32")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("hyprctl setcursor Wille-Angular 32", self.calls.read_text())
        self.assertIn("cursor-theme Wille-Angular", self.calls.read_text())

    def test_system_keeps_the_users_own_cursor(self) -> None:
        self.run_script(SETTINGS, "--set", "cursor", "system")
        self.assertEqual(self.run_script(CURSOR, "--print").stdout.strip(), "24")
        self.assertFalse(self.calls.exists())
        self.assertEqual(self.run_script(CURSOR, "--apply").returncode, 0)

    def make_theme(self, name: str) -> None:
        (self.root / "icons" / name / "cursors").mkdir(parents=True)

    def custom_env(self) -> None:
        self.env["WILLE_CURSOR_DIRS"] = str(self.root / "icons")

    def test_a_custom_theme_is_used_when_it_is_installed(self) -> None:
        self.make_theme("Some Theme-2")
        self.custom_env()
        self.run_script(SETTINGS, "--set", "cursor", "custom")
        self.run_script(SETTINGS, "--set", "cursor-name", "Some Theme-2")
        self.assertEqual(self.run_script(CURSOR, "--print").stdout.strip(), "Some Theme-2 24")
        self.run_script(CURSOR, "--apply")
        self.assertIn("hyprctl setcursor Some Theme-2 24", self.calls.read_text())

    def test_a_missing_or_odd_custom_name_falls_back_to_the_angular_theme(self) -> None:
        self.custom_env()
        self.run_script(SETTINGS, "--set", "cursor", "custom")
        self.run_script(SETTINGS, "--set", "cursor-name", "Nowhere")
        self.assertEqual(self.run_script(CURSOR, "--print").stdout.strip(), "Wille-Angular 24")
        conf = self.root / "wille.conf"
        conf.write_text(conf.read_text() + "cursor-name = ../../etc\n")
        self.assertEqual(self.run_script(CURSOR, "--print").stdout.strip(), "Wille-Angular 24")

    def test_the_list_shows_the_installed_themes(self) -> None:
        self.make_theme("Beta")
        self.make_theme("Alpha")
        (self.root / "icons" / "NotACursorTheme").mkdir()
        self.custom_env()
        self.assertEqual(self.run_script(CURSOR, "--list").stdout.split(), ["Alpha", "Beta"])

    def test_the_name_row_is_a_text_row_in_the_menu(self) -> None:
        rows = self.run_script(SETTINGS, "--list").stdout.splitlines()
        values = {r.split("\t")[0]: r.split("\t")[5] for r in rows}
        self.assertEqual(values["cursor-name"], "@text:48")
        self.assertIn("custom:CUSTOM", values["cursor"])
        # Shown only when the cursor is CUSTOM (the rule lives in services/SettingsList.js).
        self.assertIn('key: "cursor-name", on: "cursor", value: "custom"',
                      (SHELL / "services/SettingsList.js").read_text())

    def test_other_values_are_refused(self) -> None:
        self.assertEqual(self.run_script(SETTINGS, "--set", "cursor-size", "17").returncode, 2)
        self.assertEqual(self.run_script(SETTINGS, "--set", "cursor", "round").returncode, 2)


class ShortcutTests(unittest.TestCase):
    BINDS = ("browser", "files", "terminal", "dropdown", "settings", "lock", "notes", "clipboard",
             "minimize", "restore", "taskbar")

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="wille-binds-")
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.calls = self.root / "calls"
        fake = self.bin / "hyprctl"
        fake.write_text(f'#!/bin/sh\necho "hyprctl $@" >> {self.calls}\n')
        fake.chmod(0o755)
        self.env = {"PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.root),
                    "WILLE_SETTINGS_FILE": str(self.root / "wille.conf")}

    def settings(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run([str(SETTINGS), *args], env=self.env, capture_output=True,
                              text=True, timeout=30)

    def test_lua_reads_every_shortcut_from_the_settings_file(self) -> None:
        lua = LUA.read_text()
        for name in self.BINDS:
            self.assertRegex(lua, rf'hl\.bind\(shortcut\("{name}", "[^"]+"\),')
            rows = self.settings("--get", f"bind-{name}")
            self.assertEqual(rows.returncode, 0)
            self.assertTrue(rows.stdout.strip(), name)
            # The default in the Lua file is the default in the menu.
            default = re.search(rf'shortcut\("{name}", "([^"]+)"\)', lua).group(1)
            self.assertEqual(rows.stdout.strip(), default, name)

    def test_a_new_shortcut_is_saved_and_hyprland_reloads(self) -> None:
        done = self.settings("--set", "bind-lock", "SUPER + SHIFT + L")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.settings("--get", "bind-lock").stdout.strip(), "SUPER + SHIFT + L")
        self.assertIn("hyprctl reload", self.calls.read_text())

    def test_nothing_but_plain_keys_is_accepted(self) -> None:
        for bad in ("SUPER;reboot", "SUPER + $(id)", "", "SUPER +", "+ H", "a  b"):
            self.assertEqual(self.settings("--set", "bind-lock", bad).returncode, 2, repr(bad))
        self.assertFalse(self.calls.exists())

    def test_the_menu_has_a_text_box_for_typed_rows(self) -> None:
        menu = (SHELL / "widgets/SettingsMenu.qml").read_text()
        for needle in ("TextInput", "commitEdit", "stopEdit", "@text", "@bind", "editing"):
            self.assertIn(needle, menu)
        rows = self.settings("--list").stdout.splitlines()
        values = {r.split("\t")[0]: r.split("\t")[5] for r in rows}
        self.assertEqual(values["bar-text"], "@text:24")
        self.assertEqual(values["bind-lock"], "@bind")


class RestyleToolTests(unittest.TestCase):
    """tools/restyle-cursors.py on a made-up round cursor (needs OpenCV, else skipped)."""

    def test_a_round_cursor_comes_out_angular_in_the_palette(self) -> None:
        try:
            import importlib.util
            if importlib.util.find_spec("cv2") is None:
                raise ImportError("cv2")
            from PIL import Image, ImageDraw
        except ImportError:
            self.skipTest("OpenCV or Pillow is not installed")
        spec = importlib.util.spec_from_file_location("restyle", REPO_ROOT / "tools/restyle-cursors.py")
        tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(tool)
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "src/cursors"
            src.mkdir(parents=True)
            img = Image.new("RGBA", (128, 128), (0, 0, 0, 0))
            d = ImageDraw.Draw(img)
            d.ellipse((14, 14, 114, 114), fill=(215, 205, 185, 255))      # beige disc
            d.ellipse((40, 40, 88, 88), fill=(30, 30, 30, 255))           # dark centre
            tool.write_xcursor(str(src / "round"), [(128, 64, 64, 50, img)])
            (src / "alias").symlink_to("round")
            out = Path(tmp) / "out"
            import sys
            old = sys.argv
            sys.argv = ["restyle", str(Path(tmp) / "src"), str(out)]
            try:
                tool.main()
            finally:
                sys.argv = old
            frames = tool.read_xcursor(out / "cursors/round")
            self.assertEqual(sorted({f["size"] for f in frames}), [24, 32, 48, 64, 96])
            self.assertEqual((out / "aliases").read_text().strip(), "alias round")
            colours = {tuple(px) for px in frames[-1]["img"].reshape(-1, 4) if px[3] == 255}
            self.assertTrue({(10, 10, 10, 255), (232, 232, 232, 255)} <= colours)
            # Straight sides: the traced disc has few corners, not a smooth circle.
            shape = tool.build(tool.read_xcursor(src / "round")[0])
            sides = len(shape["body"][0][0])
            self.assertTrue(5 <= sides <= 16, sides)


class MotionTokenTests(unittest.TestCase):
    def test_the_theme_defines_the_shared_motion(self) -> None:
        theme = (SHELL / "theme/Theme.qml").read_text()
        for token in ("durFast", "durMed", "durReveal", "durCover", "curveCover"):
            self.assertIn(token, theme)

    def test_no_panel_repeats_the_curtain_curve(self) -> None:
        for path in SHELL.rglob("*.qml"):
            if path.name == "Theme.qml":
                continue
            self.assertNotIn("0.76, 0, 0.24, 1, 1, 1", path.read_text(), path.name)

    def test_a_file_that_uses_the_theme_imports_it(self) -> None:
        for path in SHELL.rglob("*.qml"):
            text = path.read_text()
            if "Theme." in text and path.name != "Theme.qml":
                self.assertRegex(text, r'import "[./]*/?theme"', str(path.relative_to(SHELL)))


if __name__ == "__main__":
    unittest.main()
