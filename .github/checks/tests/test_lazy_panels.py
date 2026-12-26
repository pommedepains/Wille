"""Panels built on first use: what shell.qml wraps, what it keeps loaded, and that every call the
wrapper makes reaches a function the panel really has."""
from __future__ import annotations

import re
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
SHELL = REPO_ROOT / "config/quickshell"
SHELL_QML = (SHELL / "shell.qml").read_text()
SETTINGS = SHELL / "wille-settings.sh"

LAZY = {"controlCenter": "ControlCenter", "powerMenu": "PowerMenu", "quickNotes": "QuickNotes", "assistant": "Assistant"}
ALWAYS = ["Notifications", "SettingsMenu", "Dock", "Clipboard"]


def panel_source(name: str) -> str:
    return (SHELL / "widgets" / f"{name}.qml").read_text()


def code_of(text: str) -> str:
    """The QML without its // comments, so that an example in a comment is not taken for code."""
    return "\n".join(line for line in text.splitlines() if not line.strip().startswith("//"))


class WhatIsLazy(unittest.TestCase):
    def test_the_big_panels_are_built_on_first_use(self) -> None:
        for ident, component in LAZY.items():
            block = re.search(rf"LazyPanel \{{\s*id: {ident}\b.*?panel: Component \{{ {component} \{{\}} \}}", SHELL_QML, re.S)
            self.assertIsNotNone(block, f"{component} is not wrapped in a LazyPanel called {ident}")

    def test_what_must_run_from_the_start_is_not_lazy(self) -> None:
        for component in ALWAYS:
            self.assertRegex(SHELL_QML, re.compile(rf"^    {component} \{{", re.M), f"{component} must be loaded at start")
            self.assertNotRegex(SHELL_QML, rf"panel: Component \{{ {component} \{{\}} \}}")

    def test_the_clipboard_stays_loaded_because_it_records_what_you_copy(self) -> None:
        self.assertIn("worker.running = true", panel_source("Clipboard"))      # the recorder starts with the panel
        self.assertRegex(SHELL_QML, r"Clipboard \{ id: clipboardDrawer \}")

    def test_the_settings_menu_stays_loaded_to_be_the_way_back(self) -> None:
        self.assertRegex(SHELL_QML, re.compile(r"^    SettingsMenu \{ id: settingsMenu \}", re.M))

    def test_a_lazy_panel_does_nothing_while_closed(self) -> None:
        # Nothing may run at start inside the panels that wait: only what an opening starts.
        # The only thing built with the panel is the one-shot that makes the runtime directory.
        one_shot = re.compile(r'Process \{\s*id: runtimeInitProc\s*command: \["install"[^\]]*\]\s*running: true\s*\}')
        for component in LAZY.values():
            code = one_shot.sub("", code_of(panel_source(component)))
            self.assertNotRegex(code, r"running:\s*true", f"{component} starts something on its own")

    def test_the_mode_comes_from_the_environment_with_a_safe_default(self) -> None:
        self.assertIn('Quickshell.env("WILLE_PANELS")', SHELL_QML)
        self.assertRegex(SHELL_QML, r'mode === "eager" \|\| mode === "demand" \? mode : "background"')
        self.assertEqual(len(re.findall(r"mode: root\.panelMode", SHELL_QML)), len(LAZY))


class TheCallsReachThePanels(unittest.TestCase):
    def test_every_function_the_wrapper_calls_exists_in_the_panel(self) -> None:
        for ident, component in LAZY.items():
            text = panel_source(component)
            called = set(re.findall(rf'{ident}\.call\("(\w+)"\)', SHELL_QML))
            self.assertTrue(called, f"nothing calls {ident}")
            for name in called:
                self.assertRegex(text, rf"function {name}\(\)", f"{component} has no {name}()")

    def test_each_ipc_target_is_answered_once_and_by_an_always_loaded_object(self) -> None:
        targets: dict[str, list[str]] = {}
        for path in SHELL.rglob("*.qml"):
            for target in re.findall(r'IpcHandler \{\s*target: "(\w+)"', code_of(path.read_text())):
                targets.setdefault(target, []).append(path.name)
        for target in ("ctrl", "power"):
            self.assertEqual(targets.get(target), ["shell.qml"], f"{target} must be answered by shell.qml only")
        for target, files in targets.items():
            self.assertEqual(len(files), 1, f"{target} is answered in {files}")

    def test_hide_does_not_build_a_panel_just_to_close_it(self) -> None:
        self.assertIn('if (controlCenter.built) controlCenter.call("hide")', SHELL_QML)
        self.assertIn('if (powerMenu.built) powerMenu.call("hide")', SHELL_QML)
        self.assertIn('if (quickNotes.built) quickNotes.call("hide")', SHELL_QML)

    def test_the_control_center_can_sit_inside_a_loader(self) -> None:
        # ShellRoot is for the root of a shell only; a panel built by a loader is a Scope.
        self.assertEqual(len(re.findall(r"^ShellRoot \{", SHELL_QML, re.M)), 1)
        self.assertRegex(panel_source("ControlCenter"), re.compile(r"^Scope \{", re.M))
        entry_points = {"shell.qml", "lockscreen.qml", "WallpaperPicker.qml", "keyboard.qml"}
        for path in (SHELL / "widgets").glob("*.qml"):
            if path.name not in entry_points:
                self.assertNotRegex(path.read_text(), re.compile(r"^ShellRoot \{", re.M), f"{path.name} has its own ShellRoot")

    def test_the_wrapper_is_registered_and_never_reads_item_while_loading(self) -> None:
        self.assertIn("LazyPanel 1.0 LazyPanel.qml", (SHELL / "components/qmldir").read_text())
        wrapper = (SHELL / "components/LazyPanel.qml").read_text()
        self.assertIn("readonly property bool built: loader.active", wrapper)
        self.assertIn("loader.active = true", wrapper)
        self.assertIn("loader.loading = true", wrapper)


class TheSetting(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="wille-panels-")
        self.addCleanup(self._tmp.cleanup)
        self.home = Path(self._tmp.name)

    def settings(self, *args: str) -> subprocess.CompletedProcess:
        env = {"PATH": "/usr/bin:/bin", "HOME": str(self.home), "XDG_CONFIG_HOME": str(self.home / "config"),
               "XDG_STATE_HOME": str(self.home / "state"), "WILLE_LOG_FILE": str(self.home / "log")}
        return subprocess.run([str(SETTINGS), *args], env=env, capture_output=True, text=True, timeout=30)

    def test_it_is_in_the_display_group_and_defaults_to_background(self) -> None:
        row = next(r.split("|") for r in SETTINGS.read_text().splitlines() if r.startswith("panels|"))
        self.assertEqual(row[1], "DESKTOP")
        self.assertEqual(row[4], "background")
        self.assertEqual(row[5], "background:BACKGROUND,demand:ON DEMAND,eager:AT START")
        self.assertEqual(row[6], "restart")
        self.assertEqual(self.settings("--get", "panels").stdout.strip(), "background")

    def test_only_a_chosen_mode_becomes_environment(self) -> None:
        self.assertEqual(self.settings("--env").stdout, "")
        self.assertEqual(self.settings("--set", "panels", "demand").returncode, 0)
        self.assertIn("WILLE_PANELS=demand", self.settings("--env").stdout.splitlines())
        self.settings("--set", "panels", "eager")
        self.assertIn("WILLE_PANELS=eager", self.settings("--env").stdout.splitlines())
        self.settings("--set", "panels", "background")
        self.assertNotIn("WILLE_PANELS", self.settings("--env").stdout)

    def test_other_values_are_refused(self) -> None:
        self.assertEqual(self.settings("--set", "panels", "never").returncode, 2)
        self.assertEqual(self.settings("--get", "panels").stdout.strip(), "background")

    def test_the_menu_row_is_in_the_group_with_the_others(self) -> None:
        names = [r.split("|")[1] for r in SETTINGS.read_text().splitlines()
                 if re.match(r"^[a-z-]+\|[A-Z]+\|", r)]
        seen: list[str] = []
        for group in names:
            if not seen or seen[-1] != group:
                self.assertNotIn(group, seen, f"{group} is split in two")
                seen.append(group)


if __name__ == "__main__":
    unittest.main()
