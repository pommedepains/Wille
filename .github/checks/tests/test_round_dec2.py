"""The wille command, the volume of each application, the network diagnostic, the minimize button."""
from __future__ import annotations

import json
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
QS = REPO_ROOT / "config/quickshell"


def run(args: list, env: dict, stdin: str | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([str(a) for a in args], env=env, text=True, capture_output=True, timeout=60, input=stdin)


def script(path: Path, text: str) -> Path:
    path.write_text(text)
    path.chmod(0o755)
    return path


class WilleCommandTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.calls = self.root / "calls"
        for name in ("sudo", "pacman", "git"):
            script(self.bin / name, f'#!/bin/sh\necho "{name} $@" >> {self.calls}\nexit 0\n')
        script(self.bin / "findmnt", "#!/bin/sh\necho ext4\n")
        self.env = {"WILLE_FINDMNT": str(self.bin / "findmnt"), "PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.root),
                    "XDG_CONFIG_HOME": str(self.root / "c"), "XDG_STATE_HOME": str(self.root / "s"),
                    "WILLE_LOG_FILE": str(self.root / "log"), "WILLE_HEALTH_GRACE": "0",
                    "WILLE_REPO_URL": "https://example.invalid/Wille.git", "WILLE_CLONE_DIR": str(self.root / "clone")}

    def wille(self, *args: str, stdin: str | None = None) -> subprocess.CompletedProcess:
        return run([QS / "wille.sh", *args], self.env, stdin)

    def test_help_lists_every_command_and_the_completion_matches(self) -> None:
        names = self.wille("commands").stdout.split()
        text = self.wille("help").stdout
        for name in names:
            if name != "help":
                self.assertIn(f"wille {name}", text, name)
        bashrc = (REPO_ROOT / "config/bash/.bashrc").read_text()
        listed = re.search(r'complete -W "([^"]+)" wille', bashrc).group(1).split()
        self.assertEqual(listed, names)

    def test_an_unknown_command_is_refused(self) -> None:
        result = self.wille("frobnicate")
        self.assertEqual(result.returncode, 2)
        self.assertIn("unknown command", result.stderr)

    def test_upgrade_updates_the_whole_system_never_the_lists_alone(self) -> None:
        self.env["WILLE_UPDATE_TIMEOUT"] = "1"
        result = self.wille("upgrade", stdin="n\n")
        text = (self.calls).read_text()
        self.assertIn("sudo pacman -Syu", text)
        self.assertNotIn("-Sy ", text.replace("-Syu", ""))
        self.assertIn("Health", result.stdout)

    def test_a_failed_system_update_stops_everything_else(self) -> None:
        script(self.bin / "sudo", "#!/bin/sh\nexit 1\n")
        result = self.wille("upgrade", stdin="y\n")
        self.assertEqual(result.returncode, 1)
        self.assertNotIn("== Health ==", result.stdout)
        self.assertNotIn("git clone", self.calls.read_text() if self.calls.exists() else "")

    def test_upgrade_takes_no_other_argument(self) -> None:
        self.assertEqual(self.wille("upgrade", "--now").returncode, 2)

    def test_shortcuts_are_printed_by_group(self) -> None:
        out = self.wille("shortcuts").stdout
        self.assertIn("APPLICATIONS", out)
        self.assertIn("Terminal", out)

    def test_the_installer_links_the_command(self) -> None:
        self.assertIn("wille:wille.sh", (REPO_ROOT / "install.sh").read_text())


class AudioTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        data = [
            {"index": 7, "mute": False, "properties": {"application.name": "Fire<fox>"},
             "volume": {"front-left": {"value": 65536, "value_percent": "100%"}, "front-right": {"value_percent": "90%"}}},
            {"index": 9, "mute": True, "properties": {"media.name": "Song"},
             "volume": {"mono": {"value_percent": "60%"}}},
        ]
        (self.root / "inputs.json").write_text(json.dumps(data))
        self.log = self.root / "pactl.log"
        script(self.root / "pactl",
               f'#!/bin/sh\nif [ "$1" = "--format=json" ]; then cat {self.root / "inputs.json"}; exit 0; fi\n'
               f'echo "$@" >> {self.log}\n')
        self.env = {"PATH": "/usr/bin:/bin", "WILLE_PACTL": str(self.root / "pactl")}

    def ctl(self, *args: str) -> subprocess.CompletedProcess:
        return run([QS / "scripts/audio_ctl.py", *args], self.env)

    def test_apps_lists_what_plays_with_clean_names(self) -> None:
        apps = json.loads(self.ctl("apps").stdout)["apps"]
        self.assertEqual([a["index"] for a in apps], [7, 9])
        self.assertEqual(apps[0]["name"], "Firefox")
        self.assertEqual(apps[0]["volume"], 100)
        self.assertTrue(apps[1]["muted"])

    def test_a_step_goes_down_one_notch_and_wraps(self) -> None:
        self.ctl("step", "7")
        self.assertIn("set-sink-input-volume 7 75%", self.log.read_text())
        self.log.unlink()
        self.ctl("step", "9")                      # muted counts as zero: back to 100
        self.assertIn("set-sink-input-volume 9 100%", self.log.read_text())
        self.assertIn("set-sink-input-mute 9 0", self.log.read_text())

    def test_only_sink_inputs_are_touched_and_bad_arguments_refused(self) -> None:
        self.assertNotEqual(self.ctl("step", "x; reboot").returncode, 0)
        self.assertNotEqual(self.ctl("set", "7", "-5").returncode, 0)
        self.assertEqual(json.loads(self.ctl("step", "99").stdout)["ok"], False)
        self.ctl("set", "7", "900")
        self.assertIn("7 150%", self.log.read_text())
        self.assertNotIn("set-sink-volume", self.log.read_text())


class NetworkDiagnosticTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.bin = Path(self._tmp.name)
        self.env = {"PATH": "/usr/bin:/bin", "WILLE_NETDIAG_BIN": str(self.bin)}
        self.fake(route=True, wifi=80, router="2.5/0", internet="12.0/0", dns=True)

    def fake(self, route: bool, wifi: int | None, router: str, internet: str, dns: bool) -> None:
        script(self.bin / "ip", "#!/bin/sh\n" + ('echo \'[{"gateway":"192.168.1.1"}]\'\n' if route else "echo '[]'\n"))
        script(self.bin / "nmcli", "#!/bin/sh\n" + (f"echo 'yes:Home:{wifi}'\n" if wifi is not None else "exit 0\n"))
        def ping(spec: str) -> str:
            ms, lost = spec.split("/")
            if ms == "none":
                return "echo '3 packets transmitted, 0 received, 100% packet loss'; exit 1"
            return (f"echo '3 packets transmitted, {3 - int(lost)} received, {int(lost) * 33}% packet loss'; "
                    f"echo 'rtt min/avg/max/mdev = 1/{ms}/3/0.1 ms'")
        script(self.bin / "ping", "#!/bin/sh\nif [ \"$7\" = 1.1.1.1 ] || [ \"$9\" = 1.1.1.1 ] || echo \"$@\" | grep -q 1.1.1.1; then\n"
               + ping(internet) + "\nelse\n" + ping(router) + "\nfi\n")
        script(self.bin / "getent", "#!/bin/sh\n" + ("echo '1.2.3.4 archlinux.org'\n" if dns else "exit 2\n"))

    def diagnose(self) -> dict:
        out = run([QS / "scripts/netdiag.py", "run"], self.env).stdout
        return json.loads(out)

    def test_everything_fine(self) -> None:
        data = self.diagnose()
        self.assertEqual(data["verdict"], "ALL GOOD")
        self.assertEqual(data["gateway"], "192.168.1.1")
        self.assertEqual(data["router"]["ms"], 2.5)
        self.assertEqual(data["internet"]["ms"], 12.0)

    def test_the_verdict_names_the_first_thing_that_is_wrong(self) -> None:
        self.fake(route=False, wifi=None, router="2/0", internet="2/0", dns=True)
        self.assertTrue(self.diagnose()["verdict"].startswith("NO ROUTE"))
        self.fake(route=True, wifi=20, router="2/0", internet="2/0", dns=True)
        self.assertTrue(self.diagnose()["verdict"].startswith("WEAK WI-FI"))
        self.fake(route=True, wifi=80, router="none/3", internet="2/0", dns=True)
        self.assertTrue(self.diagnose()["verdict"].startswith("ROUTER SILENT"))
        self.fake(route=True, wifi=80, router="2/0", internet="none/3", dns=True)
        self.assertTrue(self.diagnose()["verdict"].startswith("NO INTERNET"))
        self.fake(route=True, wifi=80, router="2/0", internet="10/0", dns=False)
        self.assertTrue(self.diagnose()["verdict"].startswith("NAMES FAIL"))
        self.fake(route=True, wifi=80, router="2/0", internet="400/0", dns=True)
        self.assertTrue(self.diagnose()["verdict"].startswith("SLOW INTERNET"))

    def test_the_speed_test_reports_a_failure_as_an_answer(self) -> None:
        sample = self.bin / "payload"
        sample.write_bytes(b"x" * 100000)
        env = dict(self.env, WILLE_SPEED_URL=sample.as_uri())
        data = json.loads(run([QS / "scripts/netdiag.py", "speed"], env).stdout)
        self.assertTrue(data["ok"])
        self.assertEqual(data["bytes"], 100000)
        env["WILLE_SPEED_URL"] = (self.bin / "missing").as_uri()
        self.assertFalse(json.loads(run([QS / "scripts/netdiag.py", "speed"], env).stdout)["ok"])

    def test_the_control_center_has_both_sub_menus(self) -> None:
        cc = (QS / "widgets/ControlCenter.qml").read_text()
        self.assertIn('{key:"diagnose",  label:"Diagnose"}', cc)
        self.assertIn("netdiag.py", cc)
        self.assertIn("audio_ctl.py", cc)
        self.assertIn('actionKey.indexOf("app:") === 0', cc)


class MinimizeButtonTests(unittest.TestCase):
    def test_the_dock_listens_for_the_minimize_event(self) -> None:
        dock = (QS / "widgets/Dock.qml").read_text()
        self.assertIn("DockEvents.minimizeRequest(event.name, event.data)", dock)
        self.assertIn('request.minimize ? "minimize" : "restore"', dock)
        self.assertIn("function minimizeRequest", (QS / "services/DockEvents.js").read_text())


class PasswordWindowTests(unittest.TestCase):
    def test_panels_step_aside_for_a_polkit_window(self) -> None:
        shell = (QS / "shell.qml").read_text()
        self.assertIn("AuthPrompt.opening(event.name, event.data)", shell)
        for panel in ("controlCenter", "powerMenu", "quickNotes", "settingsMenu", "shortcutsSheet", "clipboardDrawer"):
            self.assertRegex(shell.split("AuthPrompt.opening")[1].split("focusPrompt.restart")[0], panel)
        self.assertIn('"focuswindow address:"', shell)


if __name__ == "__main__":
    unittest.main()


class RescueBindTests(unittest.TestCase):
    """A bind that still works when the shell holds the keyboard or the screen is locked."""

    def test_rescue_bind_is_locked_and_restarts_only_the_shell(self):
        lua = (REPO_ROOT / "config/hypr/hyprland.lua").read_text()
        line = next(l for l in lua.splitlines() if "CTRL + ALT + SHIFT + R" in l)
        self.assertIn("locked = true", line)
        self.assertIn("restart.sh", line)
        self.assertNotIn("lock", line.split("restart.sh")[0].replace("locked", ""))

    def test_rescue_bind_is_documented(self):
        self.assertIn("CTRL + ALT + SHIFT + R", (REPO_ROOT / "docs/controls.md").read_text())


class BootChecksDocsTests(unittest.TestCase):
    def test_sheet_explains_a_locked_super_key(self):
        qml = (REPO_ROOT / "config/quickshell/widgets/Shortcuts.qml").read_text()
        self.assertIn("FN + WIN LOCK", qml)
        self.assertIn("CTRL+ALT+SHIFT+R", qml)

    def test_boot_checks_are_documented(self):
        docs = (REPO_ROOT / "docs/controls.md").read_text()
        for phrase in ("UNCLEAN SHUTDOWN", "BOOTS IN THE LAST", "PREVIOUS BOOT"):
            self.assertIn(phrase, docs)
