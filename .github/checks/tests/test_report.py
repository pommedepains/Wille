"""wille-report.sh: one file to send when something does not work, with nothing personal in it."""
from __future__ import annotations

import os
import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPTS = REPO_ROOT / "config/quickshell"


class ReportTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="wille-report-")
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.home = self.root / "home" / "alice"
        self.home.mkdir(parents=True)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.scripts = self.root / "scripts"
        self.scripts.mkdir()
        for name in ("wille-report.sh", "wille-health.sh", "wille-log.sh"):
            shutil.copy(SCRIPTS / name, self.scripts / name)
        for name, text in (("hostname", "echo garde-voir"), ("uname", "echo Linux 6.18"),
                           ("hyprctl", "echo Hyprland 0.55.2"), ("qs", 'case "$1" in --version) echo quickshell 0.3.2 ;; esac')):
            path = self.bin / name
            path.write_text(f"#!/bin/sh\n{text}\n", encoding="utf-8")
            path.chmod(path.stat().st_mode | stat.S_IXUSR)
        self.settings = self.root / "wille.conf"
        self.settings.write_text("color-scheme = light\nbar-text = my private words\n", encoding="utf-8")
        self.qslog = self.root / "qs.log"
        self.qslog.write_text(f"  INFO: Launching config: \"{self.home}/.config/quickshell/shell.qml\"\n"
                              "  ERROR: something broke for alice on garde-voir\n", encoding="utf-8")
        self.env = {"PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.home), "USER": "alice",
                    "XDG_STATE_HOME": str(self.root / "state"), "WILLE_SETTINGS_FILE": str(self.settings),
                    "WILLE_QS_LOG_FILE": str(self.qslog), "WILLE_REPORT_DIR": str(self.root / "out"),
                    "WILLE_HEALTH_FILE": str(self.root / "health")}
        stub = self.bin / "journalctl"
        stub.write_text('#!/bin/sh\ncase "$*" in\n  *--list-boots*) cat "${FAKE_BOOTS:-/dev/null}" ;;\n  *"-k -p err"*) cat "${FAKE_KERNEL_ERR:-/dev/null}" ;;\n  *"-b -k"*) cat "${FAKE_KERNEL:-/dev/null}" ;;\n  *"-u sddm"*) cat "${FAKE_SDDM:-/dev/null}" ;;\n  *_UID=*) cat "${FAKE_USER:-/dev/null}" ;;\n  *) echo entry ;;\nesac\n', encoding="utf-8")
        stub.chmod(stub.stat().st_mode | stat.S_IXUSR)
        self.env["WILLE_JOURNALCTL"] = str(stub)
        self.env["WILLE_COREDUMPCTL"] = str(self.bin / "no-coredumpctl")
        (self.root / "health").write_text("boot=x\nadvisory\tSOMETHING OFF\n", encoding="utf-8")

    def run_report(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(["bash", str(self.scripts / "wille-report.sh"), *args], env=self.env,
                              text=True, capture_output=True, timeout=30)

    def test_the_report_has_every_section_and_the_facts(self) -> None:
        out = self.run_report("--stdout").stdout
        for heading in ("== VERSIONS ==", "== HEALTH (last check) ==", "== SETTINGS", "== QUICKSHELL LOG", "== LOGBOOK"):
            self.assertIn(heading, out)
        self.assertIn("kernel: Linux 6.18", out)
        self.assertIn("hyprland: Hyprland 0.55.2", out)
        self.assertIn("advisory\tSOMETHING OFF", out)
        self.assertIn("color-scheme = light", out)
        self.assertIn("ERROR: something broke", out)

    def test_nothing_personal_is_left(self) -> None:
        out = self.run_report("--stdout").stdout
        self.assertNotIn("alice", out)
        self.assertNotIn("garde-voir", out)
        self.assertNotIn(str(self.home), out)
        self.assertIn("~/.config/quickshell/shell.qml", out)
        self.assertIn("something broke for USER on HOST", out)
        self.assertNotIn("my private words", out)

    def test_a_file_is_written_in_the_chosen_folder_for_its_owner_only(self) -> None:
        done = self.run_report()
        self.assertEqual(done.returncode, 0, done.stderr)
        path = Path(done.stdout.strip())
        self.assertEqual(path.parent, self.root / "out")
        self.assertRegex(path.name, r"^wille-report-\d{8}-\d{6}\.txt$")
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        self.assertIn("WILLE REPORT", path.read_text())

    def test_missing_tools_are_said_not_fatal(self) -> None:
        (self.bin / "waybar").unlink(missing_ok=True)
        out = self.run_report("--stdout")
        self.assertEqual(out.returncode, 0)
        self.assertRegex(out.stdout, r"(?m)^waybar: ")       # the version, or "not installed"

    def test_unknown_arguments_are_refused(self) -> None:
        self.assertEqual(self.run_report("--nope").returncode, 2)

    def test_the_report_changes_nothing(self) -> None:
        before = sorted(p.name for p in self.home.rglob("*"))
        self.run_report("--stdout")
        self.assertEqual(sorted(p.name for p in self.home.rglob("*")), before)
        self.assertTrue(os.access(SCRIPTS / "wille-report.sh", os.X_OK))


if __name__ == "__main__":
    unittest.main()

    def test_the_previous_boot_says_whether_the_desktop_ever_started(self) -> None:
        self.assertIn("== PREVIOUS BOOT ==", self.run_report("--stdout").stdout)
        self.assertIn("desktop session: NEVER STARTED", self.run_report("--stdout").stdout)
        user = self.root / "user.txt"
        user.write_text("Dec 18 hyprland started\n", encoding="utf-8")
        self.env["FAKE_USER"] = str(user)
        self.assertIn("desktop session: started", self.run_report("--stdout").stdout)

    def test_the_previous_boot_lists_login_manager_and_kernel_complaints(self) -> None:
        sddm = self.root / "sddm.txt"
        sddm.write_text("sddm-greeter: Process crashed\n", encoding="utf-8")
        kernel = self.root / "kernel-err.txt"
        kernel.write_text("kernel: xhci_hcd: HC died\n", encoding="utf-8")
        self.env.update({"FAKE_SDDM": str(sddm), "FAKE_KERNEL_ERR": str(kernel)})
        out = self.run_report("--stdout").stdout
        self.assertIn("sddm-greeter: Process crashed", out)
        self.assertIn("xhci_hcd: HC died", out)

    def test_a_missing_journal_is_said_not_fatal(self) -> None:
        self.env["WILLE_JOURNALCTL"] = str(self.root / "absent")
        result = self.run_report("--stdout")
        self.assertEqual(result.returncode, 0)
        self.assertIn("journalctl not installed", result.stdout)

