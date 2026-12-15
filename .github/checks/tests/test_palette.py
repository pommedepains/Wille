"""One palette: seven greys, one accent, one alert, defined once (Theme.qml) and held everywhere."""
from __future__ import annotations

import importlib.util
import re
import subprocess
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
SHELL = REPO_ROOT / "config/quickshell"
THEME = SHELL / "theme/Theme.qml"

spec = importlib.util.spec_from_file_location("normalize_palette", REPO_ROOT / "tools/normalize_palette.py")
normalize = importlib.util.module_from_spec(spec)
spec.loader.exec_module(normalize)


def qml_files() -> list[Path]:
    return sorted(p for p in SHELL.rglob("*.qml") if p != THEME)


class PaletteTests(unittest.TestCase):
    def test_theme_and_the_normalizer_hold_the_same_values(self) -> None:
        text = THEME.read_text(encoding="utf-8")
        for name, value in normalize.PALETTE.items():
            light = normalize.LIGHT[name]
            self.assertRegex(text, rf'readonly property color {name}:\s+light \? "{light}" : "{value}"', name)

    def test_the_style_guide_lists_every_colour_in_both_versions(self) -> None:
        guide = (REPO_ROOT / "docs/style.md").read_text(encoding="utf-8")
        for palette in (normalize.PALETTE, normalize.LIGHT):
            for name, value in palette.items():
                self.assertIn(value, guide, f"docs/style.md does not list {name} {value}")

    def test_the_light_palette_keeps_its_text_readable(self) -> None:
        def luminance(hex_value: str) -> float:
            channels = [int(hex_value[i:i + 2], 16) / 255 for i in (1, 3, 5)]
            linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
            return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]

        def contrast(a: str, b: str) -> float:
            high, low = sorted((luminance(a), luminance(b)), reverse=True)
            return (high + 0.05) / (low + 0.05)

        for palette, ground in ((normalize.PALETTE, "bg"), (normalize.LIGHT, "bg")):
            for text, needed in (("fg", 7), ("muted", 4.5), ("a1", 4.0), ("alert", 3.5)):
                self.assertGreaterEqual(contrast(palette[text], palette[ground]), needed,
                                        f"{text} on {ground} in {'light' if palette is normalize.LIGHT else 'dark'}")
        # Light ink on a dark accent, as on the dark side: the accent fill must carry bg-coloured text.
        self.assertGreaterEqual(contrast(normalize.LIGHT["bg"], normalize.LIGHT["a1"]), 4.0)

    def test_waybar_markup_carries_no_colour_of_its_own(self) -> None:
        # Pango markup cannot read the palette, so a colour written there stays dark on a light bar.
        markup = (REPO_ROOT / "config/waybar/config.jsonc").read_text(encoding="utf-8")
        self.assertNotRegex(markup, r"#[0-9a-fA-F]{6}")
        self.assertNotIn("foreground=", markup)

    def test_the_kitty_palettes_use_only_palette_colours(self) -> None:
        for version, palette in (("dark", normalize.PALETTE), ("light", normalize.LIGHT)):
            text = (REPO_ROOT / f"config/kitty/wille-colors-{version}.conf").read_text(encoding="utf-8")
            used = set(re.findall(r"#[0-9a-f]{6}", text))
            self.assertTrue(used, version)
            self.assertLessEqual(used, set(palette.values()), version)
        installer = (REPO_ROOT / "install.sh").read_text(encoding="utf-8")
        for name in ("wille-colors-dark.conf", "wille-colors-light.conf"):
            self.assertIn(name, installer)
        self.assertIn("include wille-colors.conf", (REPO_ROOT / "config/kitty/kitty.conf").read_text(encoding="utf-8"))

    def test_the_waybar_light_palette_matches(self) -> None:
        css = (REPO_ROOT / "config/waybar/palette-light.css").read_text(encoding="utf-8")
        names = {"wille_bg": "bg", "wille_accent": "a1", "wille_text": "fg", "wille_muted": "muted",
                 "wille_surface": "surface", "wille_line": "line", "wille_dim": "dim", "wille_alert": "alert"}
        for css_name, name in names.items():
            self.assertIn(f"@define-color {css_name} {normalize.LIGHT[name]};", css)
        dark = (REPO_ROOT / "config/waybar/palette.css").read_text(encoding="utf-8")
        for css_name, name in names.items():
            self.assertIn(f"@define-color {css_name} {normalize.PALETTE[name]};", dark)

    def test_nothing_in_the_repository_is_off_the_palette(self) -> None:
        done = subprocess.run([str(REPO_ROOT / "tools/normalize_palette.py"), "--check"],
                              capture_output=True, text=True, cwd=REPO_ROOT)
        self.assertEqual(done.returncode, 0, "off the palette (run tools/normalize_palette.py):\n" + done.stdout)

    def test_qml_takes_its_colours_from_the_theme(self) -> None:
        literal = re.compile(r'"#[0-9a-fA-F]{6,8}"')
        for path in qml_files():
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if line.strip().startswith("//"):
                    continue
                self.assertIsNone(literal.search(line), f"{path.relative_to(REPO_ROOT)}:{number} writes a colour; use Theme.<name>")

    def test_every_file_that_uses_the_theme_imports_it_and_only_known_names(self) -> None:
        names = set(re.findall(r"readonly property \w+ (\w+):", THEME.read_text(encoding="utf-8")))
        names |= set(re.findall(r"function (\w+)\(", THEME.read_text(encoding="utf-8")))
        for path in qml_files():
            text = path.read_text(encoding="utf-8")
            used = set(re.findall(r"\bTheme\.(\w+)", text))
            if not used:
                continue
            relative = path.relative_to(REPO_ROOT)
            self.assertLessEqual(used, names, f"{relative} uses Theme names that do not exist: {sorted(used - names)}")
            imports = re.findall(r'^import "([^"]*theme)"\s*$', text, re.M)
            self.assertTrue(imports, f"{relative} uses Theme without importing it")
            self.assertTrue(any((path.parent / i / "Theme.qml").exists() for i in imports), f"{relative}: the theme import does not reach Theme.qml")


if __name__ == "__main__":
    unittest.main()
