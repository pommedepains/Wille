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
            self.assertRegex(text, rf'readonly property color {name}:\s+"{value}"', name)

    def test_the_style_guide_lists_every_colour(self) -> None:
        guide = (REPO_ROOT / "docs/style.md").read_text(encoding="utf-8")
        for name, value in normalize.PALETTE.items():
            self.assertIn(value, guide, f"docs/style.md does not list {name} {value}")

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
