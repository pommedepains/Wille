"""Minimizing windows: dock.py talks to Hyprland through hyprctl. Here hyprctl is a small
fake that keeps a list of windows, so the moves, the order and the fallbacks can be checked."""
from __future__ import annotations

import json
import stat
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
DOCK = REPO_ROOT / "config/quickshell/dock.py"

FAKE_HYPRCTL = textwrap.dedent('''\
    #!/usr/bin/env python3
    """A fake hyprctl. STATE is a JSON file: windows, active address, workspace, and which
    dispatcher syntax this "Hyprland" understands (lua, legacy or none)."""
    import json, os, re, sys
    path = os.environ["FAKE_STATE"]
    state = json.load(open(path))
    args = sys.argv[1:]
    with open(path + ".calls", "a") as log:
        log.write(json.dumps(args) + "\\n")
    def save():
        json.dump(state, open(path, "w"))
    def win(address):
        return next((w for w in state["windows"] if w["address"] == address), None)
    if args[:1] == ["-j"]:
        what = args[1]
        if what == "clients":
            print(json.dumps(state["windows"]))
        elif what == "activewindow":
            w = win(state.get("active", ""))
            print(json.dumps(w or {}))
        elif what == "activeworkspace":
            print(json.dumps({"id": state.get("workspace", 1)}))
        sys.exit(0)
    if args[:1] == ["dispatch"]:
        cmd = args[1]
        mode = state.get("syntax", "lua")
        m = re.match(r'hl\\.dsp\\.window\\.move\\(\\{ workspace = "([^"]+)", follow = (true|false), window = "address:([^"]+)" \\}\\)', cmd)
        if m and mode == "lua":
            ws, follow, addr = m.groups()
            w = win(addr)
            if w:
                w["workspace"] = {"id": -99 if ws.startswith("special:") else int(ws), "name": ws}
                if ws.startswith("special:") and state.get("active") == addr:
                    state["active"] = ""
            save(); print("ok"); sys.exit(0)
        m = re.match(r'hl\\.dsp\\.focus\\(\\{ window = "address:([^"]+)" \\}\\)', cmd)
        if m and mode == "lua":
            state["active"] = m.group(1); save(); print("ok"); sys.exit(0)
        m = re.match(r'hl\\.dsp\\.window\\.close\\(\\{ window = "address:([^"]+)" \\}\\)', cmd)
        if m and mode == "lua":
            state["windows"] = [w for w in state["windows"] if w["address"] != m.group(1)]
            save(); print("ok"); sys.exit(0)
        m = re.match(r"movetoworkspacesilent (\\S+),address:(\\S+)", cmd)
        if m and mode == "legacy":
            w = win(m.group(2))
            if w: w["workspace"] = {"id": -99, "name": m.group(1)}
            save(); print("ok"); sys.exit(0)
        m = re.match(r"movetoworkspace (\\d+),address:(\\S+)", cmd)
        if m and mode == "legacy":
            w = win(m.group(2))
            if w: w["workspace"] = {"id": int(m.group(1)), "name": m.group(1)}
            save(); print("ok"); sys.exit(0)
        m = re.match(r"focuswindow address:(\\S+)", cmd)
        if m and mode == "legacy":
            state["active"] = m.group(1); save(); print("ok"); sys.exit(0)
        m = re.match(r"closewindow address:(\\S+)", cmd)
        if m and mode == "legacy":
            state["windows"] = [w for w in state["windows"] if w["address"] != m.group(1)]
            save(); print("ok"); sys.exit(0)
        print("Invalid dispatcher"); sys.exit(0)
    sys.exit(1)
''')


def window(address: str, cls: str, title: str, workspace: int = 1, name: str | None = None) -> dict:
    return {"address": address, "class": cls, "title": title, "pid": 1, "mapped": True,
            "workspace": {"id": workspace, "name": name or str(workspace)}}


class DockTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="wille-dock-")
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        fake = self.bin / "hyprctl"
        fake.write_text(FAKE_HYPRCTL)
        fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
        qs = self.bin / "qs"
        qs.write_text('#!/bin/sh\necho "$@" >> "$QS_LOG"\n')
        qs.chmod(0o755)
        self.state_file = self.root / "hypr.json"
        self.qs_log = self.root / "qs.log"
        self.write_state(windows=[window("0xa1", "kitty", "~"), window("0xb2", "org.mozilla.firefox", "Home"),
                                  window("0xc3", "code", "main.py")], active="0xb2")

    def write_state(self, **state) -> None:
        state.setdefault("syntax", "lua")
        self.state_file.write_text(json.dumps(state))

    def state(self) -> dict:
        return json.loads(self.state_file.read_text())

    def run_dock(self, *args: str, **extra: str) -> subprocess.CompletedProcess:
        env = {"PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.root),
               "XDG_STATE_HOME": str(self.root / "state"), "FAKE_STATE": str(self.state_file),
               "QS_LOG": str(self.qs_log), "WILLE_LOG_FILE": str(self.root / "log")}
        env.update(extra)
        return subprocess.run([sys.executable, str(DOCK), *args], env=env, text=True,
                              capture_output=True, check=False)

    def listed(self) -> list[dict]:
        out = self.run_dock("list")
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def workspace_of(self, address: str) -> str:
        return next(w for w in self.state()["windows"] if w["address"] == address)["workspace"]["name"]

    # ── minimize ──
    def test_the_active_window_is_put_away_and_listed(self) -> None:
        self.assertEqual(self.run_dock("minimize").returncode, 0)
        self.assertEqual(self.workspace_of("0xb2"), "special:minimized")
        self.assertEqual(self.workspace_of("0xa1"), "1")
        items = self.listed()
        self.assertEqual([i["address"] for i in items], ["0xb2"])
        self.assertEqual(items[0]["app"], "Firefox")
        self.assertEqual(items[0]["title"], "Home")

    def test_the_shell_is_told_to_show_the_taskbar(self) -> None:
        self.run_dock("minimize")
        self.assertIn("ipc call dock peek", self.qs_log.read_text())

    def test_a_named_window_can_be_minimized(self) -> None:
        self.assertEqual(self.run_dock("minimize", "0xc3").returncode, 0)
        self.assertEqual(self.workspace_of("0xc3"), "special:minimized")

    def test_no_active_window_is_an_error_and_moves_nothing(self) -> None:
        self.write_state(windows=self.state()["windows"], active="")
        out = self.run_dock("minimize")
        self.assertEqual(out.returncode, 1)
        self.assertEqual(self.listed(), [])

    def test_a_bad_address_never_reaches_hyprland(self) -> None:
        for bad in ('0x1" }) os.exit() --', "../etc", "0xzz"):
            self.assertNotEqual(self.run_dock("minimize", bad).returncode, 0)
            self.assertNotEqual(self.run_dock("restore", bad).returncode, 0)
            self.assertNotEqual(self.run_dock("close", bad).returncode, 0)
        calls = (self.root / "hypr.json.calls").read_text() if (self.root / "hypr.json.calls").exists() else ""
        self.assertNotIn("os.exit", calls)

    def test_minimizing_twice_does_nothing_more(self) -> None:
        self.run_dock("minimize")
        self.assertEqual(self.run_dock("minimize", "0xb2").returncode, 0)
        self.assertEqual(len(self.listed()), 1)

    def test_the_older_dispatcher_is_used_when_lua_is_refused(self) -> None:
        self.write_state(windows=self.state()["windows"], active="0xb2", syntax="legacy")
        self.assertEqual(self.run_dock("minimize").returncode, 0)
        self.assertEqual(self.workspace_of("0xb2"), "special:minimized")
        self.run_dock("restore", "0xb2")
        self.assertEqual(self.workspace_of("0xb2"), "1")
        self.assertEqual(self.state()["active"], "0xb2")

    def test_a_failed_move_is_reported_and_logged(self) -> None:
        self.write_state(windows=self.state()["windows"], active="0xb2", syntax="none")
        out = self.run_dock("minimize")
        self.assertEqual(out.returncode, 1)
        self.assertIn("did not move", out.stderr)
        self.assertEqual(self.listed(), [])

    # ── order, restore ──
    def test_windows_are_listed_in_the_order_they_were_put_away(self) -> None:
        self.run_dock("minimize", "0xc3")
        self.run_dock("minimize", "0xa1")
        self.run_dock("minimize", "0xb2")
        self.assertEqual([i["address"] for i in self.listed()], ["0xc3", "0xa1", "0xb2"])

    def test_restore_brings_it_back_to_the_current_workspace_and_focuses_it(self) -> None:
        self.run_dock("minimize")
        self.write_state(windows=self.state()["windows"], active="0xa1", workspace=3)
        self.assertEqual(self.run_dock("restore", "0xb2").returncode, 0)
        self.assertEqual(self.workspace_of("0xb2"), "3")
        self.assertEqual(self.state()["active"], "0xb2")
        self.assertEqual(self.listed(), [])
        self.assertIn("ipc call dock refresh", self.qs_log.read_text())

    def test_restore_last_takes_the_most_recent(self) -> None:
        self.run_dock("minimize", "0xa1")
        self.run_dock("minimize", "0xc3")
        self.assertEqual(self.run_dock("restore-last").returncode, 0)
        self.assertEqual([i["address"] for i in self.listed()], ["0xa1"])
        self.assertEqual(self.state()["active"], "0xc3")

    def test_restore_last_with_nothing_put_away_is_quietly_refused(self) -> None:
        self.assertEqual(self.run_dock("restore-last").returncode, 1)

    def test_restore_all(self) -> None:
        for a in ("0xa1", "0xb2", "0xc3"):
            self.run_dock("minimize", a)
        self.assertEqual(self.run_dock("restore-all").returncode, 0)
        self.assertEqual(self.listed(), [])
        self.assertEqual({self.workspace_of(a) for a in ("0xa1", "0xb2", "0xc3")}, {"1"})

    def test_a_window_that_closed_by_itself_leaves_the_list(self) -> None:
        self.run_dock("minimize", "0xa1")
        self.run_dock("minimize", "0xb2")
        state = self.state()
        state["windows"] = [w for w in state["windows"] if w["address"] != "0xa1"]
        self.write_state(**state)
        self.assertEqual([i["address"] for i in self.listed()], ["0xb2"])
        self.assertEqual(self.run_dock("restore", "0xa1").returncode, 1)

    def test_a_window_moved_there_by_other_means_is_still_listed(self) -> None:
        state = self.state()
        state["windows"][0]["workspace"] = {"id": -99, "name": "special:minimized"}
        self.write_state(**state)
        self.assertEqual([i["address"] for i in self.listed()], ["0xa1"])

    def test_a_corrupt_order_file_is_ignored(self) -> None:
        self.run_dock("minimize", "0xa1")
        order = self.root / "state/wille/dock-order.json"
        order.write_text("[[ nope")
        self.assertEqual([i["address"] for i in self.listed()], ["0xa1"])

    def test_other_special_workspaces_are_not_the_dock(self) -> None:
        state = self.state()
        state["windows"][0]["workspace"] = {"id": -98, "name": "special:magic"}
        self.write_state(**state)
        self.assertEqual(self.listed(), [])

    # ── close, usage ──
    def test_a_minimized_window_can_be_closed_but_a_visible_one_is_left_alone(self) -> None:
        self.run_dock("minimize", "0xc3")
        self.assertEqual(self.run_dock("close", "0xa1").returncode, 1)
        self.assertEqual(self.run_dock("close", "0xc3").returncode, 0)
        self.assertEqual([w["address"] for w in self.state()["windows"]], ["0xa1", "0xb2"])
        self.assertEqual(self.listed(), [])

    def test_class_names_become_app_names(self) -> None:
        sys.path.insert(0, str(DOCK.parent))
        try:
            import importlib
            dock = importlib.import_module("dock")
        finally:
            sys.path.remove(str(DOCK.parent))
        self.assertEqual(dock.app_name("org.mozilla.firefox"), "Firefox")
        self.assertEqual(dock.app_name("kitty"), "Kitty")
        self.assertEqual(dock.app_name(""), "Window")

    def test_bad_usage_exits_with_two(self) -> None:
        self.assertEqual(self.run_dock("frobnicate").returncode, 2)
        self.assertEqual(self.run_dock("restore").returncode, 2)

    def test_without_hyprland_listing_is_empty_not_an_error(self) -> None:
        (self.bin / "hyprctl").unlink()
        self.assertEqual(json.loads(self.run_dock("list", PATH="/usr/bin:/bin").stdout), [])


if __name__ == "__main__":
    unittest.main()
