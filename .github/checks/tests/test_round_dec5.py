"""Prompt precedence, doctor, preflight, session report, clipboard pins, drop-down plate."""
from __future__ import annotations

import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_round_dec4 import terminal_session  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[3]
QS = REPO_ROOT / "config/quickshell"
SCRIPTS = QS / "scripts"
DOCTOR = QS / "wille-doctor.sh"
PREFLIGHT = SCRIPTS / "preflight.py"
SESSION = SCRIPTS / "wille-session.sh"


def stub(directory: Path, name: str, body: str = "") -> Path:
    path = directory / name
    path.write_text(f"#!/bin/sh\necho \"{name} $*\" >> \"{directory}/calls.log\"\n{body}\n")
    path.chmod(0o755)
    return path


class PromptPrecedenceTests(unittest.TestCase):
    def test_a_failed_command_is_a_flash_badge_with_the_code(self) -> None:
        shown = terminal_session(100, [b"false\n", b"true\n"])
        self.assertIn(" FLASH 1 ", shown)
        self.assertNotIn("exit 1", shown)

    def test_a_long_command_turns_the_status_cyan_and_a_short_one_does_not(self) -> None:
        raw = terminal_session(100, [b"sleep 1.2\n", b"true\n"], keep_escapes=True,
                               extra_env={"WILLE_PRIORITY_SECONDS": "1"})
        self.assertRegex(raw, r"38;2;30;200;240m\s+\d{6}[A-Z][A-Z]{3}\d{2} // 1\.[2-3]s")
        quiet = terminal_session(100, [b"true\n"], keep_escapes=True)
        self.assertNotRegex(quiet, r"38;2;30;200;240m\s+\d{6}[A-Z][A-Z]{3}\d{2}")
        self.assertRegex(quiet, r"38;2;146;144;141m\s+\d{6}[A-Z][A-Z]{3}\d{2}")

    def test_a_clean_prompt_has_no_flash(self) -> None:
        self.assertNotIn("FLASH", terminal_session(100, [b"true\n"]))


class DoctorTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.health = self.root / "health"
        self.log = self.root / "logbook"
        (self.root / "commands.txt").write_text("grim | grim | required\nwf-recorder | wf-recorder | optional\n")
        for name in ("sudo", "udiskie", "pacman", "systemctl"):
            stub(self.bin, name, 'exit 0' if name != "sudo" else '"$@"')
        self.env = dict(os.environ, PATH=f"{self.bin}:{os.environ['PATH']}", WILLE_DOCTOR_NO_RUN="1",
                        WILLE_HEALTH_FILE=str(self.health), WILLE_COMMANDS_FILE=str(self.root / "commands.txt"),
                        WILLE_LOG_FILE=str(self.log), XDG_STATE_HOME=str(self.root / "state"))

    def doctor(self, *args: str, stdin: str = "") -> subprocess.CompletedProcess:
        return subprocess.run(["bash", str(DOCTOR), *args], env=self.env, input=stdin, text=True,
                              capture_output=True, timeout=30)

    def calls(self) -> str:
        path = self.bin / "calls.log"
        return path.read_text() if path.exists() else ""

    def test_nothing_to_repair_says_so(self) -> None:
        self.health.write_text("boot=x\n")
        self.assertIn("nothing to repair", self.doctor().stdout)

    def test_without_fix_it_lists_and_changes_nothing(self) -> None:
        self.health.write_text("boot=x\nadvisory\tAUTOMOUNT NOT RUNNING\nadvisory\tUNCLEAN SHUTDOWN nvme0n1p1 NEEDS FSCK\n")
        done = self.doctor()
        self.assertIn("[FIX]    ADVISORY AUTOMOUNT NOT RUNNING", done.stdout)
        self.assertIn("[MANUAL] ADVISORY UNCLEAN SHUTDOWN", done.stdout)
        self.assertEqual(self.calls(), "")

    def test_fix_asks_each_time_and_a_no_applies_nothing(self) -> None:
        self.health.write_text("boot=x\nadvisory\tAUTOMOUNT NOT RUNNING\n")
        done = self.doctor("--fix", stdin="n\n")
        self.assertIn("1 declined", done.stdout)
        self.assertNotIn("udiskie", self.calls())

    def test_fix_yes_applies_the_safe_repairs_and_logs_them(self) -> None:
        self.health.write_text(
            "boot=x\nalert\tMISSING PROGRAM grim\n"
            "advisory\tOPTIONAL PROGRAMS MISSING wf-recorder (wf-recorder)\n"
            "advisory\tSDDM NOT ENABLED\nadvisory\tBOOT TARGET multi-user\n")
        done = self.doctor("--fix", "--yes")
        calls = self.calls()
        self.assertIn("pacman -S --needed --noconfirm -- grim", calls)
        self.assertIn("pacman -S --needed --noconfirm -- wf-recorder", calls)
        self.assertIn("systemctl enable sddm.service", calls)
        self.assertIn("systemctl set-default graphical.target", calls)
        self.assertIn("4 repaired", done.stdout)
        self.assertEqual(self.log.read_text().count("DOCTOR"), 4)

    def test_a_missing_program_without_a_known_package_is_manual(self) -> None:
        self.health.write_text("boot=x\nalert\tMISSING PROGRAM unknowntool\n")
        self.assertIn("[MANUAL]", self.doctor("--fix", "--yes").stdout)

    def test_a_failed_repair_is_said_and_logged(self) -> None:
        stub(self.bin, "sudo", "exit 1")
        self.health.write_text("boot=x\nadvisory\tSDDM NOT ENABLED\n")
        done = self.doctor("--fix", "--yes")
        self.assertIn("did not work", done.stdout)
        self.assertIn("FIX FAILED", self.log.read_text())

    def test_keyboard_repair_restores_the_stored_layout_only_when_it_is_us_or_fr(self) -> None:
        self.health.write_text("boot=x\nadvisory\tKEYBOARD us NOT fr\nadvisory\tKEYBOARD us NOT de\n")
        done = self.doctor()
        self.assertIn("set the keyboard back to fr", done.stdout)
        self.assertEqual(done.stdout.count("[MANUAL]"), 1)

    def test_system_findings_are_by_hand_except_the_cache_and_the_mirrors_when_their_tool_is_there(self) -> None:
        self.health.write_text(
            "boot=x\nadvisory\tNVIDIA MODESET OFF\nadvisory\tNO SWAP WITH 4 GB OF MEMORY\n"
            "advisory\t20 ORPHAN PACKAGES\nadvisory\tDISK ALMOST FULL: 95% USED, 4 GB FREE\n"
            "advisory\tMIRROR LIST 400 DAYS OLD\n")
        if shutil.which("paccache") or shutil.which("reflector"):
            self.skipTest("this computer has paccache or reflector, so the by-hand case cannot be shown")
        env = dict(self.env, PATH=f"{self.bin}:/usr/bin:/bin")
        by_hand = subprocess.run(["bash", str(DOCTOR), "--fix", "--yes"], env=env, text=True, capture_output=True, timeout=30)
        self.assertEqual(by_hand.stdout.count("[MANUAL]"), 5 - by_hand.stdout.count("[FIX]"))
        self.assertNotIn("paccache", self.calls())
        self.assertNotIn("reflector", self.calls())
        stub(self.bin, "paccache", 'exit 0')
        stub(self.bin, "reflector", 'exit 0')
        done = subprocess.run(["bash", str(DOCTOR), "--fix", "--yes"], env=env, text=True, capture_output=True, timeout=30)
        self.assertIn("2 repaired", done.stdout)
        self.assertIn("3 by hand", done.stdout)
        self.assertIn("paccache -r", self.calls())
        self.assertIn("reflector --latest 20 --protocol https --sort rate --save /etc/pacman.d/mirrorlist", self.calls())
        self.assertNotIn("pacman -Rns", self.calls())          # orphans are never removed for you

    def test_clock_and_microcode_are_repaired_with_their_own_command_and_the_nvidia_driver_is_not(self) -> None:
        self.health.write_text(
            "boot=x\nadvisory\tCLOCK NOT SET BY THE NETWORK\nadvisory\tNO CPU MICROCODE (amd-ucode)\n"
            "advisory\tNVIDIA CARD WITHOUT ITS DRIVER\n")
        stub(self.bin, "timedatectl", 'exit 0')
        env = dict(self.env, PATH=f"{self.bin}:/usr/bin:/bin")
        done = subprocess.run(["bash", str(DOCTOR), "--fix", "--yes"], env=env, text=True, capture_output=True, timeout=30)
        self.assertIn("2 repaired", done.stdout)
        self.assertIn("1 by hand", done.stdout)
        self.assertIn("timedatectl set-ntp true", self.calls())
        self.assertIn("pacman -S --needed --noconfirm amd-ucode", self.calls())
        self.assertNotIn("nvidia-open", self.calls())

    def test_it_is_a_wille_command_with_completion(self) -> None:
        text = (QS / "wille.sh").read_text()
        self.assertIn('doctor)   shift; "$here/wille-doctor.sh" "$@" ;;', text)
        self.assertIn("health doctor preflight", (REPO_ROOT / "config/bash/.bashrc").read_text())


class PreflightTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.copy = Path(self._tmp.name) / "config"
        shutil.copytree(REPO_ROOT / "config", self.copy,
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))

    def preflight(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(PREFLIGHT), "--root", str(self.copy), *args],
                              capture_output=True, text=True, timeout=180)

    def test_the_repository_configuration_passes(self) -> None:
        done = self.preflight()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("PREFLIGHT PASSED", done.stdout)
        self.assertRegex(done.stdout, r"\[ OK \] lua\s+dry run: \d+ binds")

    def test_a_runtime_error_in_the_lua_is_found_by_the_dry_run(self) -> None:
        lua = self.copy / "hypr/hyprland.lua"
        lua.write_text(lua.read_text() + "\nlocal broken = nil\nbroken.field()\n")
        done = self.preflight("--only", "lua")
        self.assertEqual(done.returncode, 1)
        self.assertRegex(done.stdout, r"\[ KO \] lua\s+dry run: .*broken")

    def test_a_syntax_error_in_a_script_is_found(self) -> None:
        (self.copy / "quickshell/wille-broken.sh").write_text("if then fi (\n")
        done = self.preflight("--only", "shell")
        self.assertEqual(done.returncode, 1)
        self.assertIn("wille-broken.sh", done.stdout)

    def test_a_script_a_bind_calls_but_that_is_missing_is_found(self) -> None:
        (self.copy / "quickshell/scripts/dropdown_ctl.py").unlink()
        done = self.preflight("--only", "lua,commands")
        self.assertEqual(done.returncode, 1)
        self.assertIn("dropdown_ctl.py", done.stdout)

    def test_a_qml_import_that_does_not_exist_is_found(self) -> None:
        qml = self.copy / "quickshell/widgets/Clipboard.qml"
        qml.write_text('import "nowhere"\n' + qml.read_text())
        done = self.preflight("--only", "qml")
        self.assertEqual(done.returncode, 1)
        self.assertIn('import "nowhere"', done.stdout)

    def test_a_qmldir_entry_without_its_file_is_found(self) -> None:
        qmldir = self.copy / "quickshell/components/qmldir"
        qmldir.write_text(qmldir.read_text() + "Ghost 1.0 Ghost.qml\n")
        done = self.preflight("--only", "qml")
        self.assertEqual(done.returncode, 1)
        self.assertIn("Ghost.qml is listed but missing", done.stdout)

    def test_a_key_bound_twice_is_a_warning_not_a_failure(self) -> None:
        lua = self.copy / "hypr/hyprland.lua"
        lua.write_text(lua.read_text().replace('require("user")',
                       'hl.bind("SUPER + ALT + F12", exec("true"))\nhl.bind("alt + super + f12", exec("true"))\nrequire("user")'))
        done = self.preflight("--only", "lua,binds")
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertRegex(done.stdout, r"\[WARN\] binds\s+bound twice")

    def test_it_is_run_on_the_new_version_before_an_upgrade_installs_it(self) -> None:
        text = (QS / "wille.sh").read_text()
        self.assertLess(text.index("preflight.py\" --root \"$clone/Wille/config\""), text.index("./install.sh )"))
        self.assertIn("it was not installed", text)


class SessionReportTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.env = dict(os.environ, WILLE_SESSION_FILE=str(self.root / "session"),
                        WILLE_HEALTH_FILE=str(self.root / "health"), WILLE_UPDATES_CACHE=str(self.root / "updates"),
                        WILLE_LOG_FILE=str(self.root / "log"))

    def run_script(self, *args: str, now: int) -> None:
        subprocess.run([str(SESSION), *args], env=dict(self.env, WILLE_SESSION_NOW=str(now)), check=True, timeout=20)

    def log(self) -> str:
        path = self.root / "log"
        return path.read_text() if path.exists() else ""

    def test_the_end_reports_the_duration_updates_and_health(self) -> None:
        (self.root / "health").write_text("boot=x\nadvisory\tA\nadvisory\tB\n")
        (self.root / "updates").write_text('{"packages": 12, "names": []}')
        self.run_script("--start", now=1000)
        self.run_script("--end", "logout", now=1000 + 3 * 3600 + 125)
        line = self.log()
        self.assertIn("ROUTINE", line)
        self.assertIn("ended after 3h02m, 12 update(s) waiting, health: 0 alert(s), 2 advisory(ies) (logout)", line)
        self.assertFalse((self.root / "session").exists())

    def test_an_alert_makes_it_priority(self) -> None:
        (self.root / "health").write_text("boot=x\nalert\tWAYBAR NOT RUNNING\n")
        self.run_script("--start", now=0)
        self.run_script("--end", "reboot", now=90)
        self.assertIn("PRIORITY", self.log())
        self.assertIn("ended after 1m", self.log())

    def test_a_start_after_a_session_that_never_ended_is_logged(self) -> None:
        self.run_script("--start", now=0)
        self.run_script("--start", now=600)
        self.assertIn("never reported an end", self.log())
        self.assertIn("PRIORITY", self.log())

    def test_an_end_without_a_start_writes_nothing(self) -> None:
        self.run_script("--end", "logout", now=100)
        self.assertEqual(self.log(), "")

    def test_the_start_and_the_power_menu_call_it(self) -> None:
        lua = (REPO_ROOT / "config/hypr/hyprland.lua").read_text()
        self.assertIn('scripts/wille-session.sh") .. " --start"', lua)
        menu = (QS / "widgets/PowerMenu.qml").read_text()
        self.assertIn('[sessionReport, "--end", item.key]', menu)
        for key in ("poweroff", "reboot", "logout"):
            self.assertIn(f'item.key === "{key}"', menu)


class ClipboardPinTests(unittest.TestCase):
    def test_pinned_copies_are_listed_first(self) -> None:
        sys.path.insert(0, str(SCRIPTS))
        try:
            import importlib.util
            spec = importlib.util.spec_from_file_location("clipboard_store", SCRIPTS / "clipboard-store.py")
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
        finally:
            sys.path.pop(0)
        db = sqlite3.connect(":memory:")
        db.row_factory = sqlite3.Row
        db.execute("""CREATE TABLE clips (id TEXT PRIMARY KEY, mime TEXT, kind TEXT, title TEXT, body TEXT,
            search TEXT, preview TEXT, data BLOB, size INTEGER, copied REAL, pinned INTEGER DEFAULT 0,
            deleted REAL DEFAULT 0)""")
        for ident, copied, pinned in (("old-pinned", 1, 1), ("newest", 3, 0), ("middle", 2, 0)):
            db.execute("INSERT INTO clips VALUES (?,?,?,?,?,?,?,?,?,?,?,0)",
                       (ident, "text/plain", "text", ident, ident, ident, "", b"", 1, copied, pinned))
        view: dict = {}
        order = [entry["clipId"] for entry in module.snapshot(db, view)["entries"]]
        self.assertEqual(order, ["old-pinned", "newest", "middle"])

    def test_ctrl_p_pins_in_the_drawer_and_the_docs_say_so(self) -> None:
        qml = (QS / "widgets/Clipboard.qml").read_text()
        self.assertIn("Qt.Key_P && (event.modifiers & Qt.ControlModifier)", qml)
        self.assertIn('root.store.send("pin")', qml)
        self.assertIn("`Ctrl + P`", (REPO_ROOT / "docs/controls.md").read_text())


class DropdownPlateTests(unittest.TestCase):
    def test_the_drop_down_has_the_cut_corners_of_every_window(self) -> None:
        lua = (REPO_ROOT / "config/hypr/hyprland.lua").read_text()
        rule = lua[lua.index('name = "wille-dropdown"'):]
        rule = rule[:rule.index("})")]
        self.assertNotIn("rounding", rule)       # the global wille-bevel rule applies
        self.assertIn('name = "wille-bevel"', lua)


if __name__ == "__main__":
    unittest.main()
