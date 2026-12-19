"""A Repeater whose model is computed from a size must never be negative.

A panel that is still sliding in (or not laid out yet) can have a negative width or height, and
Quickshell logs "Model size of -6 is less than 0" for every one of them.
"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
COMPUTED = re.compile(r"^\s*model:\s*(?P<expr>.*(?:Math\.(?:ceil|floor|round)|\bwidth\b|\bheight\b|\brows\b).*)$")


class ComputedModelTests(unittest.TestCase):
    def test_sized_models_are_clamped_at_zero(self) -> None:
        unclamped = []
        for path in sorted((REPO_ROOT / "config/quickshell").rglob("*.qml")):
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                match = COMPUTED.match(line)
                if match and not match.group("expr").strip().startswith("Math.max(0,"):
                    unclamped.append(f"{path.relative_to(REPO_ROOT)}:{number}: {line.strip()}")
        self.assertEqual(unclamped, [])


class NoGridBackgroundTests(unittest.TestCase):
    """No panel draws a grid of thin lines behind its content."""

    GRID = re.compile(r"Repeater\s*\{[^{}]*model:[^{}]*(?:width|height)[^{}]*Rectangle\s*\{[^{}]*?\b(?:width|height):\s*1\s*[;\n}]", re.S)

    def test_no_repeater_draws_hairlines_across_a_panel(self) -> None:
        found = []
        for path in sorted((REPO_ROOT / "config/quickshell").rglob("*.qml")):
            text = path.read_text(encoding="utf-8")
            if self.GRID.search(text):
                found.append(str(path.relative_to(REPO_ROOT)))
        self.assertEqual(found, [])

    def test_the_old_grids_are_gone(self) -> None:
        text = "".join(p.read_text(encoding="utf-8") for p in (REPO_ROOT / "config/quickshell").rglob("*.qml"))
        for word in ("contentGridBackground", "gridStep", "Decorative inner grid", "Fine grid"):
            self.assertNotIn(word, text)


class ClosuresOnDestroyedObjectsTests(unittest.TestCase):
    """Cards, glyphs and note editors are created and destroyed all the time. A closure handed to
    Qt.callLater can run after its object is gone, and Qt logs "Attempted to evaluate an
    expression in an invalid context". A Timer that belongs to the object cannot."""

    FILES = ("widgets/Notifications.qml", "components/PlayerGlyph.qml", "widgets/QuickNotes.qml")

    def test_no_closure_is_deferred_from_a_short_lived_object(self) -> None:
        found = []
        for name in self.FILES:
            for number, line in enumerate((REPO_ROOT / "config/quickshell" / name).read_text(encoding="utf-8").splitlines(), 1):
                if re.search(r"Qt\.callLater\(\s*(\(\)\s*=>|function)", line):
                    found.append(f"{name}:{number}: {line.strip()}")
        self.assertEqual(found, [])


if __name__ == "__main__":
    unittest.main()


class QuickShareRemovedTests(unittest.TestCase):
    """KDE Connect replaced Quick Share in the Control Center."""

    CC = REPO_ROOT / "config/quickshell/widgets/ControlCenter.qml"
    VIEW = REPO_ROOT / "config/quickshell/components/controlcenter/ControlCenterView.qml"

    def test_no_quick_share_code_is_left(self) -> None:
        for path in (self.CC, self.VIEW):
            text = path.read_text(encoding="utf-8").lower()
            self.assertNotIn("qshare", text, path.name)
            self.assertNotIn("quickshare", text, path.name)
        for gone in ("scripts/qshare.py", "components/controlcenter/QuickshareDialog.qml",
                     "components/controlcenter/QuickshareOverlay.qml", "docs/quickshare.md"):
            self.assertFalse((REPO_ROOT / gone).exists(), gone)

    def test_left_slot_holds_the_phone_link_and_the_drives(self) -> None:
        text = self.CC.read_text(encoding="utf-8")
        self.assertRegex(text, r'left:\s*\[\s*\{key:"phone",\s*label:"Phone"\},\s*\{key:"drives",\s*label:"Drives"\}\s*\]')
        self.assertNotIn("left.send", text)
        self.assertNotIn("left.receive", text)
        self.assertIn('title:"Phone Link"', self.VIEW.read_text(encoding="utf-8"))
