"""The taskbar's kept (pinned) applications and the order of its tiles: dock.py pin, unpin,
activate, move, list. hyprctl is the same fake as in test_dock.py."""
from __future__ import annotations

import json
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_dock import FAKE_HYPRCTL, window  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[3]
DOCK = REPO_ROOT / "config/quickshell/dock.py"


class PinTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="wille-pins-")
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.script("bin/hyprctl", FAKE_HYPRCTL.split("\n", 1)[1], shebang="#!/usr/bin/env python3")
        self.script("bin/qs", 'echo "$@" >> "$QS_LOG"\n')
        self.state_file = self.root / "hypr.json"
        self.qs_log = self.root / "qs.log"
        self.apps = self.root / "data/applications"
        self.apps.mkdir(parents=True)
        self.desktop("org.mozilla.firefox", "Firefox", "firefox", "firefox %u")
        self.desktop("code", "Visual Studio Code", "Code", "code %F")
        self.desktop("kitty", "Kitty", "", "kitty")
        self.write_state(windows=[window("0xa1", "kitty", "~"), window("0xb2", "org.mozilla.firefox", "Home"),
                                  window("0xc3", "Code", "main.py"), window("0xd4", "mpv", "movie")],
                         active="0xb2")

    # ── fixtures ──
    def script(self, name: str, body: str, shebang: str = "#!/bin/sh") -> Path:
        path = self.root / name
        path.write_text(shebang + "\n" + body)
        path.chmod(path.stat().st_mode | stat.S_IXUSR)
        return path

    def desktop(self, ident: str, name: str, wm: str, exec_line: str) -> None:
        text = f"[Desktop Entry]\nType=Application\nName={name}\nExec={exec_line}\n"
        if wm:
            text += f"StartupWMClass={wm}\n"
        (self.apps / f"{ident}.desktop").write_text(text)

    def write_state(self, **state) -> None:
        state.setdefault("syntax", "lua")
        self.state_file.write_text(json.dumps(state))

    def state(self) -> dict:
        return json.loads(self.state_file.read_text())

    def dock(self, *args: str, **extra: str) -> subprocess.CompletedProcess:
        env = {"PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.root),
               "XDG_STATE_HOME": str(self.root / "state"), "XDG_CONFIG_HOME": str(self.root / "config"),
               "XDG_DATA_HOME": str(self.root / "data"), "XDG_DATA_DIRS": str(self.root / "nowhere"),
               "FAKE_STATE": str(self.state_file), "QS_LOG": str(self.qs_log),
               "WILLE_LOG_FILE": str(self.root / "log"), "WILLE_APPS_DRY_RUN": "1"}
        env.update(extra)
        return subprocess.run([sys.executable, str(DOCK), *args], env=env, text=True,
                              capture_output=True, check=False, timeout=60)

    def listed(self) -> list[dict]:
        out = self.dock("list")
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def keys(self) -> list[str]:
        return [t["key"] for t in self.listed()]

    def pins(self) -> list[dict]:
        return json.loads(self.dock("pins").stdout)

    def tile(self, key: str) -> dict:
        return next(t for t in self.listed() if t["key"] == key)

    def minimize(self, *addresses: str) -> None:
        for address in addresses:
            self.assertEqual(self.dock("minimize", address).returncode, 0)

    def told(self) -> str:
        return self.qs_log.read_text() if self.qs_log.exists() else ""

    # ── keeping an application ──
    def test_nothing_is_kept_at_first(self) -> None:
        self.assertEqual(self.listed(), [])
        self.assertEqual(self.pins(), [])

    def test_the_active_window_is_kept_by_its_desktop_entry(self) -> None:
        self.assertEqual(self.dock("pin").returncode, 0)
        pins = self.pins()
        self.assertEqual(len(pins), 1)
        self.assertEqual(pins[0]["id"], "org.mozilla.firefox")
        self.assertEqual(pins[0]["name"], "Firefox")
        self.assertEqual(pins[0]["classes"], ["org.mozilla.firefox", "firefox"])
        self.assertTrue((self.root / "config/wille/dock-pinned.json").is_file())

    def test_a_window_is_matched_to_its_entry_by_startup_class(self) -> None:
        self.assertEqual(self.dock("pin", "0xc3").returncode, 0)
        self.assertEqual(self.pins()[0]["id"], "code")
        self.assertEqual(self.pins()[0]["classes"], ["code"])

    def test_without_an_entry_the_command_line_is_kept(self) -> None:
        sleeper = subprocess.Popen(["sleep", "30"])
        self.addCleanup(sleeper.wait)
        self.addCleanup(sleeper.kill)
        self.write_state(windows=[dict(window("0xd4", "mpv", "movie"), pid=sleeper.pid)], active="0xd4")
        self.assertEqual(self.dock("pin").returncode, 0)
        pin = self.pins()[0]
        self.assertEqual(pin["id"], "")
        self.assertEqual(pin["cmd"], ["sleep", "30"])
        self.assertEqual(pin["classes"], ["mpv"])
        self.assertEqual(pin["name"], "Mpv")

    def test_without_an_entry_or_a_command_nothing_is_kept_and_it_is_said(self) -> None:
        out = self.dock("pin", "0xd4")                       # pid 1: not a process to copy
        self.assertEqual(out.returncode, 1)
        self.assertIn("no application file", out.stderr)
        self.assertEqual(self.pins(), [])

    def test_bad_windows_are_refused(self) -> None:
        self.assertEqual(self.dock("pin", "nonsense").returncode, 1)
        self.assertEqual(self.dock("pin", "0xffff").returncode, 1)
        self.write_state(windows=[window("0xa1", "kitty", "~")], active="")
        self.assertEqual(self.dock("pin").returncode, 1)
        self.assertEqual(self.pins(), [])

    def test_keeping_twice_keeps_once(self) -> None:
        self.dock("pin", "0xa1")
        self.dock("pin", "0xa1")
        self.assertEqual(len(self.pins()), 1)

    def test_an_application_can_be_kept_by_its_desktop_id(self) -> None:
        self.assertEqual(self.dock("pin-app", "kitty").returncode, 0)
        self.assertEqual(self.pins()[0]["id"], "kitty")
        self.assertEqual(self.dock("pin-app", "no-such-app").returncode, 1)
        self.assertEqual(len(self.pins()), 1)

    def test_the_shell_is_told_to_redraw(self) -> None:
        self.dock("pin", "0xa1")
        self.assertIn("ipc call dock refresh", self.told())

    # ── what the strip shows ──
    def test_a_kept_application_shows_whether_it_is_open_away_or_closed(self) -> None:
        self.dock("pin", "0xb2")
        self.assertEqual(self.tile("pin:org.mozilla.firefox")["state"], "open")
        self.assertEqual(self.tile("pin:org.mozilla.firefox")["address"], "0xb2")
        self.minimize("0xb2")
        tile = self.tile("pin:org.mozilla.firefox")
        self.assertEqual((tile["state"], tile["address"], tile["count"]), ("away", "0xb2", 1))
        self.write_state(windows=[window("0xa1", "kitty", "~")], active="0xa1")
        tile = self.tile("pin:org.mozilla.firefox")
        self.assertEqual((tile["state"], tile["address"], tile["count"]), ("closed", "", 0))

    def test_a_kept_application_stays_listed_with_no_window_at_all(self) -> None:
        self.dock("pin", "0xb2")
        self.write_state(windows=[], active="")
        tile = self.listed()[0]
        self.assertEqual((tile["kind"], tile["state"], tile["app"]), ("pinned", "closed", "Firefox"))

    def test_a_minimized_window_of_a_kept_application_is_folded_into_its_tile(self) -> None:
        self.dock("pin", "0xb2")
        self.minimize("0xb2", "0xa1")
        keys = self.keys()
        self.assertEqual(sorted(keys), ["pin:org.mozilla.firefox", "win:0xa1"])
        self.assertNotIn("win:0xb2", keys)

    def test_two_windows_of_one_kept_application_make_one_tile_that_counts_them(self) -> None:
        self.write_state(windows=[window("0xb2", "org.mozilla.firefox", "One"),
                                  window("0xb3", "org.mozilla.firefox", "Two")], active="0xb2")
        self.dock("pin", "0xb2")
        self.minimize("0xb2", "0xb3")
        tile = self.listed()[0]
        self.assertEqual((tile["state"], tile["count"], tile["address"]), ("away", 2, "0xb2"))
        self.assertEqual(len(self.listed()), 1)

    def test_the_open_window_chosen_is_the_one_focused_last(self) -> None:
        self.write_state(windows=[dict(window("0xb2", "org.mozilla.firefox", "Old"), focusHistoryID=5),
                                  dict(window("0xb3", "org.mozilla.firefox", "Recent"), focusHistoryID=1)],
                         active="0xb3")
        self.dock("pin", "0xb2")
        self.assertEqual(self.tile("pin:org.mozilla.firefox")["address"], "0xb3")

    def test_with_no_saved_order_the_kept_applications_come_first(self) -> None:
        path = self.root / "config/wille/dock-pinned.json"
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps([{"id": "org.mozilla.firefox", "name": "Firefox", "classes": ["org.mozilla.firefox"]}]))
        self.minimize("0xc3")
        self.assertEqual(self.keys(), ["pin:org.mozilla.firefox", "win:0xc3"])
        self.assertEqual([t["kind"] for t in self.listed()], ["pinned", "window"])

    def test_a_newly_kept_application_goes_after_the_tiles_already_there(self) -> None:
        self.minimize("0xc3")
        self.dock("pin", "0xb2")
        self.assertEqual(self.keys(), ["win:0xc3", "pin:org.mozilla.firefox"])

    def test_without_hyprland_the_kept_applications_are_still_listed(self) -> None:
        self.dock("pin", "0xb2")
        out = self.dock("list", HYPRCTL="/nonexistent/hyprctl")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual([t["state"] for t in json.loads(out.stdout)], ["closed"])

    def test_a_damaged_file_of_kept_applications_is_ignored(self) -> None:
        path = self.root / "config/wille/dock-pinned.json"
        path.parent.mkdir(parents=True)
        path.write_text("not json {")
        self.assertEqual(self.listed(), [])
        path.write_text(json.dumps([
            {"id": "kitty", "name": "Kitty", "classes": ["kitty"]},
            {"id": "kitty", "name": "Again", "classes": ["kitty"]},     # a repeat
            {"id": "x", "classes": []},                                 # nothing to recognise it by
            {"classes": ["y"]},                                         # nothing to start it with
            "text", 3, None,
            {"id": "ok", "name": 5, "classes": ["Ok", 7, ""]},          # a bad name falls back to the class
        ]))
        self.assertEqual([(p["id"], p["name"]) for p in self.pins()], [("kitty", "Kitty"), ("ok", "Ok")])
        self.assertEqual(self.pins()[1]["classes"], ["ok"])

    # ── no longer keeping it ──
    def test_unkeeping_removes_the_tile(self) -> None:
        self.dock("pin", "0xb2")
        self.assertEqual(self.dock("unpin", "pin:org.mozilla.firefox").returncode, 0)
        self.assertEqual(self.pins(), [])
        self.assertEqual(self.listed(), [])
        self.assertEqual(self.dock("unpin", "pin:org.mozilla.firefox").returncode, 1)

    def test_unkeeping_leaves_a_minimized_window_where_its_tile_was(self) -> None:
        self.minimize("0xa1", "0xc3")
        self.dock("pin", "0xb2")                  # firefox is open: its tile goes last
        self.dock("move", "pin:org.mozilla.firefox", "-2")
        self.minimize("0xb2")
        self.assertEqual(self.keys(), ["pin:org.mozilla.firefox", "win:0xa1", "win:0xc3"])
        self.dock("unpin", "pin:org.mozilla.firefox")
        self.assertEqual(self.keys(), ["win:0xb2", "win:0xa1", "win:0xc3"])

    def test_a_kept_window_that_was_minimized_keeps_its_place_when_it_is_kept(self) -> None:
        self.minimize("0xa1", "0xb2", "0xc3")
        self.assertEqual(self.keys(), ["win:0xa1", "win:0xb2", "win:0xc3"])
        self.dock("pin", "0xb2")
        self.assertEqual(self.keys(), ["win:0xa1", "pin:org.mozilla.firefox", "win:0xc3"])

    # ── the order ──
    def test_tiles_move_one_place_at_a_time_and_stop_at_the_ends(self) -> None:
        self.minimize("0xa1", "0xb2", "0xc3")
        self.assertEqual(self.dock("move", "win:0xc3", "-1").returncode, 0)
        self.assertEqual(self.keys(), ["win:0xa1", "win:0xc3", "win:0xb2"])
        self.dock("move", "win:0xa1", "1")
        self.assertEqual(self.keys(), ["win:0xc3", "win:0xa1", "win:0xb2"])
        self.dock("move", "win:0xc3", "-1")                  # already first
        self.assertEqual(self.keys(), ["win:0xc3", "win:0xa1", "win:0xb2"])
        self.dock("move", "win:0xb2", "5")                   # already last
        self.assertEqual(self.keys(), ["win:0xc3", "win:0xa1", "win:0xb2"])

    def test_the_order_does_not_change_which_window_comes_back_last(self) -> None:
        self.minimize("0xa1", "0xb2", "0xc3")
        self.dock("move", "win:0xc3", "-2")
        self.assertEqual(self.keys()[0], "win:0xc3")
        self.dock("restore-last")
        self.assertEqual(self.state()["active"], "0xc3")      # minimized last, whatever its place

    def test_a_new_tile_goes_at_the_end_and_a_gone_one_leaves_no_gap(self) -> None:
        self.minimize("0xa1", "0xb2")
        self.dock("move", "win:0xb2", "-1")
        self.minimize("0xc3")
        self.assertEqual(self.keys(), ["win:0xb2", "win:0xa1", "win:0xc3"])
        self.dock("restore", "0xb2")
        self.assertEqual(self.keys(), ["win:0xa1", "win:0xc3"])
        self.minimize("0xb2")
        self.assertEqual(self.keys(), ["win:0xa1", "win:0xc3", "win:0xb2"])

    def test_kept_applications_and_windows_can_be_mixed_in_any_order(self) -> None:
        self.dock("pin", "0xb2")
        self.minimize("0xa1", "0xc3")
        self.assertEqual(self.keys(), ["pin:org.mozilla.firefox", "win:0xa1", "win:0xc3"])
        self.dock("move", "pin:org.mozilla.firefox", "2")
        self.assertEqual(self.keys(), ["win:0xa1", "win:0xc3", "pin:org.mozilla.firefox"])

    def test_moving_something_unknown_does_nothing(self) -> None:
        self.assertEqual(self.dock("move", "win:0x99", "1").returncode, 1)
        self.assertFalse((self.root / "state/wille/dock-layout.json").exists())

    def test_a_damaged_layout_file_is_ignored(self) -> None:
        self.minimize("0xa1", "0xb2")
        path = self.root / "state/wille/dock-layout.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('{"not": "a list"}')
        self.assertEqual(self.keys(), ["win:0xa1", "win:0xb2"])
        path.write_text("[1, null, 'x']")
        self.assertEqual(self.keys(), ["win:0xa1", "win:0xb2"])

    def test_bad_move_usage_exits_with_two(self) -> None:
        self.assertEqual(self.dock("move", "win:0xa1").returncode, 2)
        self.assertEqual(self.dock("move", "win:0xa1", "left").returncode, 2)

    # ── what a click does ──
    def test_a_click_on_a_minimized_window_restores_it(self) -> None:
        self.minimize("0xa1")
        self.assertEqual(self.dock("activate", "win:0xa1").returncode, 0)
        self.assertEqual(self.state()["active"], "0xa1")
        self.assertEqual(self.keys(), [])

    def test_a_click_on_a_kept_application_that_is_away_restores_it(self) -> None:
        self.dock("pin", "0xb2")
        self.minimize("0xb2")
        self.assertEqual(self.dock("activate", "pin:org.mozilla.firefox").returncode, 0)
        self.assertEqual(self.state()["active"], "0xb2")
        self.assertEqual(self.tile("pin:org.mozilla.firefox")["state"], "open")

    def test_a_click_on_a_kept_application_that_is_open_focuses_it(self) -> None:
        self.dock("pin", "0xc3")
        self.write_state(windows=self.state()["windows"], active="0xa1")
        self.assertEqual(self.dock("activate", "pin:code").returncode, 0)
        self.assertEqual(self.state()["active"], "0xc3")

    def test_a_click_on_a_kept_application_that_is_closed_starts_it(self) -> None:
        self.dock("pin-app", "kitty")
        self.write_state(windows=[], active="")
        out = self.dock("activate", "pin:kitty")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(json.loads(out.stdout)["argv"], ["kitty"])      # dry run: what would start

    def test_a_kept_command_is_started_when_there_is_no_entry(self) -> None:
        marker = self.root / "started"
        path = self.root / "config/wille/dock-pinned.json"
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps([{"id": "", "name": "Tool", "classes": ["tool"],
                                     "cmd": ["sh", "-c", f'echo up > "{marker}"']}]))
        self.assertEqual(self.dock("activate", "pin:tool").returncode, 0)
        for _ in range(50):
            if marker.exists():
                break
            subprocess.run(["sleep", "0.1"])
        self.assertTrue(marker.exists())

    def test_a_command_that_cannot_start_is_reported_and_logged(self) -> None:
        path = self.root / "config/wille/dock-pinned.json"
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps([{"id": "", "name": "Ghost", "classes": ["ghost"],
                                     "cmd": ["/nonexistent/ghost"]}]))
        out = self.dock("activate", "pin:ghost")
        self.assertEqual(out.returncode, 1)
        book = self.root / "log"
        self.assertIn("could not start Ghost", book.read_text() if book.exists() else "")

    def test_activating_something_that_is_not_there_does_nothing(self) -> None:
        self.assertEqual(self.dock("activate", "pin:nothing").returncode, 1)
        self.assertEqual(self.dock("activate", "win:0x99").returncode, 1)
        self.assertEqual(self.dock("activate", "win:evil; rm -rf ~").returncode, 2)

    def test_keys_never_reach_hyprland_unchecked(self) -> None:
        self.dock("activate", "win:0xa1; reboot")
        calls = (self.root / "hypr.json.calls").read_text() if (self.root / "hypr.json.calls").exists() else ""
        self.assertNotIn("reboot", calls)


class WiringTests(unittest.TestCase):
    DOCK_QML = (REPO_ROOT / "config/quickshell/widgets/Dock.qml").read_text()
    BAR_QML = (REPO_ROOT / "config/quickshell/widgets/DockBar.qml").read_text()

    def test_the_dock_parses_the_list_with_the_tested_module(self) -> None:
        self.assertIn('import "../services/DockList.js" as DockList', self.DOCK_QML)
        self.assertIn("DockList.parse(text)", self.DOCK_QML)

    def test_every_menu_action_reaches_dock_py(self) -> None:
        for word in ('"activate"', '"move"', '"pin"', '"unpin"'):
            self.assertIn(f'dockScript, {word}', self.DOCK_QML)
        for signal in ("onActivateRequested", "onMoveRequested", "onPinRequested", "onUnpinRequested"):
            self.assertIn(signal, self.DOCK_QML)

    def test_the_list_follows_hyprland_events_and_polls_only_as_a_fallback(self) -> None:
        self.assertIn("import Quickshell.Hyprland", self.DOCK_QML)
        self.assertIn("function onRawEvent(event)", self.DOCK_QML)
        self.assertIn("DockEvents.changesTiles(event.name)", self.DOCK_QML)
        self.assertIn("running: root.active && root.expanded && !root.eventsSeen", self.DOCK_QML)
        self.assertIn("onExpandedChanged: if (expanded) refresh()", self.DOCK_QML)

    def test_events_are_ignored_while_there_is_nothing_on_the_strip(self) -> None:
        self.assertIn("if (root.active && DockEvents.changesTiles(event.name)) changed.restart()", self.DOCK_QML)

    def test_a_burst_of_events_is_one_read(self) -> None:
        self.assertIn("Timer { id: changed; interval: 250; onTriggered: root.refresh() }", self.DOCK_QML)

    def test_a_paused_player_has_no_timer_ticking(self) -> None:
        shell = (REPO_ROOT / "config/quickshell/shell.qml").read_text()
        self.assertIn("root.externalPlayer !== null && root.externalPlayer.isPlaying === true", shell)

    def test_the_bar_has_the_signals_the_dock_listens_to(self) -> None:
        for signal in ("activateRequested", "moveRequested", "pinRequested", "unpinRequested"):
            self.assertIn(f"signal {signal}(", self.BAR_QML)


class SelfCheckTests(unittest.TestCase):
    def test_an_open_kept_application_is_not_counted_as_minimized(self) -> None:
        code = ("import sys, json; sys.path.insert(0, sys.argv[1]); import selftest; "
                "print(sorted(selftest.minimized_addresses(sys.argv[2])))")
        tiles = json.dumps([
            {"kind": "window", "address": "0xa", "key": "win:0xa"},
            {"kind": "pinned", "address": "0xb", "state": "open", "key": "pin:b"},
            {"kind": "pinned", "address": "0xc", "state": "away", "key": "pin:c"},
            {"kind": "pinned", "address": "", "state": "closed", "key": "pin:d"},
            "junk", None,
        ])
        out = subprocess.run([sys.executable, "-c", code, str(DOCK.parent), tiles], capture_output=True,
                             text=True, timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(out.stdout.strip(), "['0xa', '0xc']")

    def test_garbage_is_no_minimized_window(self) -> None:
        code = ("import sys; sys.path.insert(0, sys.argv[1]); import selftest; "
                "print(selftest.minimized_addresses('not json'))")
        out = subprocess.run([sys.executable, "-c", code, str(DOCK.parent)], capture_output=True, text=True, timeout=30)
        self.assertEqual(out.stdout.strip(), "set()")


if __name__ == "__main__":
    unittest.main()
