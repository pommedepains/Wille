"""The style rules of docs/style.md, held by tests: one header, one motion, aligned numbers,
bevelled blocks, a quiet accent."""
from __future__ import annotations

import re
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
SHELL = REPO_ROOT / "config/quickshell"
WIDGETS = SHELL / "widgets"


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


class HeaderTests(unittest.TestCase):
    PANELS = {
        "SettingsMenu.qml": 'title: "SETTINGS"',
        "PowerMenu.qml": 'title: "POWER"',
        "Clipboard.qml": 'title: "CLIPBOARD"',
        "QuickNotes.qml": 'title: "QUICK NOTES"',
        "Menu.qml": 'title: "APPLICATIONS"',
    }

    def test_every_panel_uses_the_one_header(self) -> None:
        for name, title in self.PANELS.items():
            text = read(WIDGETS / name)
            self.assertIn("PanelHeader {", text, name)
            self.assertIn(title, text, name)
            self.assertIn("precedence:", text, name)

    def test_the_header_knows_the_three_precedences_and_their_colours(self) -> None:
        theme = read(SHELL / "theme/Theme.qml")
        self.assertIn('level === "FLASH" ? alert : level === "PRIORITY" ? a1 : muted', theme)
        header = read(SHELL / "components/PanelHeader.qml")
        self.assertIn("Theme.precedenceColor(precedence)", header)
        self.assertIn('property string precedence: "ROUTINE"', header)

    def test_power_is_flash_and_settings_turn_to_priority_while_a_change_is_on_trial(self) -> None:
        self.assertIn('precedence: "FLASH"', read(WIDGETS / "PowerMenu.qml"))
        self.assertIn('precedence: root.trial ? "PRIORITY" : "ROUTINE"', read(WIDGETS / "SettingsMenu.qml"))

    def test_no_panel_draws_its_own_big_title_any_more(self) -> None:
        for name in self.PANELS:
            text = read(WIDGETS / name)
            self.assertNotRegex(text, r'text: "(SETTINGS|POWER|CLIPBOARD|QUICK NOTES)"\s*\n\s*font\.family', name)


class MotionTests(unittest.TestCase):
    def test_durations_come_from_the_theme(self) -> None:
        literal = re.compile(r"duration:\s*(?:[a-zA-Z.]*[rR]educed[a-zA-Z]*\s*\?\s*0\s*:\s*)?(\d+)\b")
        allowed = {"0", "1"}
        for path in sorted(SHELL.rglob("*.qml")):
            if path.name in {"PlayerGlyph.qml", "lockscreen.qml", "WallpaperPicker.qml", "Notifications.qml"}:
                continue          # long ambient loops and the shake of a notification, not panel motion
            text = read(path)
            for number, line in enumerate(text.splitlines(), 1):
                for match in literal.finditer(line):
                    if match.group(1) in allowed or "from:" in line and "to:" in line and "1400" in line:
                        continue
                    if path.name == "Menu.qml" and ("1400" in line or "700" in line):
                        continue  # the loading pulse and the scan line
                    if path.name == "ShotPanel.qml" and "900" in line:
                        continue  # the countdown bar, one second a tick
                    self.fail(f"{path.relative_to(REPO_ROOT)}:{number} has a literal duration; use Theme.dur*")

    def test_the_theme_has_the_whole_vocabulary(self) -> None:
        theme = read(SHELL / "theme/Theme.qml")
        for name in ("durFast", "durMed", "durReveal", "durCover", "durSlide", "durStagger", "curveCover"):
            self.assertRegex(theme, rf"readonly property \w+ {name}:")

    def test_rows_open_one_after_the_other(self) -> None:
        for name in ("PowerMenu.qml", "SettingsMenu.qml"):
            text = read(WIDGETS / name)
            self.assertIn("Theme.durStagger", text, name)
            self.assertIn("PauseAnimation", text, name)


class NumbersTests(unittest.TestCase):
    def test_waybar_numbers_are_padded_to_a_fixed_width(self) -> None:
        config = read(REPO_ROOT / "config/waybar/config.jsonc")
        for field in ("{volume:>3}", "{capacity:>3}"):
            self.assertIn(field, config)
        # CPU and memory come from wille-top.sh, which pads them the same way.
        top = read(REPO_ROOT / "config/quickshell/scripts/wille-top.sh")
        self.assertIn("%3d", top)

    def test_every_counter_is_in_the_mono_font(self) -> None:
        for name, needle in (("Menu.qml", "root.counts[modelData] || 0"), ("Player.qml", 'String(root.trackCount).padStart(2, "0")')):
            text = read(WIDGETS / name)
            at = text.index(needle)
            self.assertIn("Theme.mono", text[at - 400:at + 400], name)

    def test_the_bar_font_is_a_mono_font(self) -> None:
        self.assertRegex(read(REPO_ROOT / "config/waybar/style.css"), r'font-family:\s*"IBM Plex Mono"')


class BevelTests(unittest.TestCase):
    def test_waybar_blocks_are_bevelled_with_a_fallback_that_stays_square(self) -> None:
        css = read(REPO_ROOT / "config/waybar/style.css")
        for selector in ("#custom-cpu", "#custom-memory", "#network", "#pulseaudio", "#battery", "#clock", "#custom-alert"):
            self.assertIn(selector + ",", css.split("/* Bevelled blocks: four corner")[1].split("{")[0].replace(" ", "") + ",", selector)
        for angle in ("135deg", "225deg", "315deg", "45deg"):
            self.assertIn(f"linear-gradient({angle}, @wille_bg 4px, transparent 4px)", css)
        self.assertIn("background-color: @wille_surface", css)       # the fill is under the cut corners

    def test_the_bar_has_no_cyan_decoration(self) -> None:
        css = read(REPO_ROOT / "config/waybar/style.css")
        config = read(REPO_ROOT / "config/waybar/config.jsonc")
        self.assertNotIn("stat_line", css)
        self.assertNotIn("#1ec8f0", config)
        self.assertNotIn("border-bottom: 1px solid alpha(@wille_accent", css)


class AccentTests(unittest.TestCase):
    CARDS = {"PowerMenu.qml", "ShotPanel.qml", "SettingsMenu.qml", "QuickNotes.qml", "DockBar.qml"}

    def test_a_card_border_is_a_grey_rule_not_the_accent(self) -> None:
        for name in self.CARDS:
            text = read(WIDGETS / name)
            self.assertNotRegex(text, r"color: (?:root\.paper|Theme\.bg|Theme\.black)\s*\n\s*border\.color: (?:root\.accent|Theme\.a1)", name)

    def test_the_lock_screen_and_the_login_have_ruler_marks_and_the_machine_name(self) -> None:
        frame = read(WIDGETS / "lockscreen/LockFrame.qml")
        self.assertIn("Ruler marks", frame)
        self.assertIn('command: ["hostname"]', frame)
        sddm = read(REPO_ROOT / "config/sddm/wille/Main.qml")
        self.assertIn("Ruler marks", sddm)
        self.assertIn("sddm.hostName", sddm)

    def test_a_tried_setting_goes_back_and_is_announced(self) -> None:
        menu = read(WIDGETS / "SettingsMenu.qml")
        for needle in ("Revert.begin(", "Revert.eligible(", "function revertTrial", "function keepTrial", "Y  KEEP", "Z  REVERT"):
            self.assertIn(needle, menu)
        self.assertIn("if (trial) keepTrial()", menu)          # closing the menu keeps it


if __name__ == "__main__":
    unittest.main()
