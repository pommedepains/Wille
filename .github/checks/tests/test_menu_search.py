"""Settings menu: families on the left, search. The rules are in services/SettingsList.js (tested in
the QML services suite); here, that they agree with the real settings list and are wired in."""
from __future__ import annotations

import re
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
SHELL = REPO_ROOT / "config/quickshell"
MENU = (SHELL / "widgets/SettingsMenu.qml").read_text()
LIST_JS = (SHELL / "services/SettingsList.js").read_text()


def schema_rows() -> list[list[str]]:
    # A throw-away home: the script creates its settings file there.
    with tempfile.TemporaryDirectory(prefix="wille-menu-") as home:
        out = subprocess.run([str(SHELL / "wille-settings.sh"), "--list"], capture_output=True, text=True,
                             timeout=30, env={"PATH": "/usr/bin:/bin", "HOME": home})
    return [line.split("\t") for line in out.stdout.splitlines() if line.count("\t") >= 6]


class SettingsListAgreesWithTheSchema(unittest.TestCase):
    def test_rows_that_depend_on_another_exist_in_the_schema(self) -> None:
        keys = {r[0] for r in schema_rows()}
        self.assertTrue(keys, "wille-settings.sh --list printed nothing")
        pairs = re.findall(r'key: "([\w-]+)", on: "([\w-]+)", value: "([\w-]+)"', LIST_JS)
        self.assertGreaterEqual(len(pairs), 2)
        values = {r[0]: r[5] for r in schema_rows()}
        for key, on, value in pairs:
            self.assertIn(key, keys)
            self.assertIn(on, keys)
            self.assertIn(f"{value}:", values[on], f"{on} can never be {value}")

    def test_each_family_has_a_short_name_and_a_few_rows(self) -> None:
        families: dict[str, int] = {}
        for row in schema_rows():
            families[row[1]] = families.get(row[1], 0) + 1
        self.assertGreaterEqual(len(families), 4)
        self.assertLessEqual(len(families), 9, "the left column should fit without scrolling")
        for name, rows in families.items():
            self.assertRegex(name, r"^[A-Z]{3,12}$")
            self.assertGreaterEqual(rows, 1, name)

    def test_the_schema_keeps_a_family_together(self) -> None:
        seen: list[str] = []
        for row in schema_rows():
            if not seen or seen[-1] != row[1]:
                self.assertNotIn(row[1], seen, f"family {row[1]} is split in two (the file template would repeat it)")
                seen.append(row[1])

    def test_tools_are_never_named_like_a_setting_group(self) -> None:
        self.assertNotIn("TOOLS", {r[1] for r in schema_rows()})


class MenuWiring(unittest.TestCase):
    def test_the_menu_uses_the_list_module(self) -> None:
        self.assertIn('import "../services/SettingsList.js" as SettingsList', MENU)
        self.assertIn("SettingsList.families(settingRows, tools, filter)", MENU)
        self.assertIn("SettingsList.entries(settingRows, tools, family, filter)", MENU)
        self.assertNotIn("collapsed", MENU)

    def test_slash_and_ctrl_f_open_the_search(self) -> None:
        self.assertIn("Qt.Key_Slash", MENU)
        self.assertIn("Qt.Key_F && (e.modifiers & Qt.ControlModifier)", MENU)

    def test_escape_clears_the_search_before_it_closes_the_menu(self) -> None:
        clear = MENU.index('k === Qt.Key_Escape && root.filter !== ""')
        back = MENU.index('k === Qt.Key_Escape && root.pane === "rows"')
        close = MENU.index("k === Qt.Key_Escape) { root.hide()")
        self.assertLess(clear, back)
        self.assertLess(back, close)

    def test_the_left_column_lists_the_families_and_tab_switches_columns(self) -> None:
        self.assertIn("model: root.families", MENU)
        self.assertIn("Qt.Key_Tab", MENU)
        self.assertIn("function switchPane()", MENU)

    def test_closing_clears_the_search(self) -> None:
        hide = MENU[MENU.index("    function hide() {"):]
        hide = hide[: hide.index("\n    }\n")]
        self.assertIn('setFilter("")', hide)
        self.assertIn("searching = false", hide)

    def test_search_is_not_started_over_a_text_box_or_a_key_capture(self) -> None:
        start = MENU[MENU.index("    function startSearch()"):]
        start = start[: start.index("\n    }\n")]
        self.assertIn("editing || capturing", start)

    def test_the_footer_tells_how_to_search(self) -> None:
        self.assertIn("/ SEARCH", MENU)

    def test_tests_exist_for_the_list_module(self) -> None:
        suite = (REPO_ROOT / ".github/checks/qmltests/services/tst_SettingsList.qml").read_text()
        self.assertGreaterEqual(len(re.findall(r"function test_", suite)), 10)


if __name__ == "__main__":
    unittest.main()
