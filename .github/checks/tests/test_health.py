"""The start-up health check: it looks, records, tells, and never changes anything."""
from __future__ import annotations

import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]


class HealthTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="wille-health-")
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.scripts = self.root / "config/quickshell"
        self.scripts.mkdir(parents=True)
        for name in ("wille-health.sh", "wille-log.sh", "wille-degrade.sh", "polkit-agent.sh"):
            shutil.copy(REPO_ROOT / "config/quickshell" / name, self.scripts / name)
        self.write(self.scripts / "wave-check.sh", "#!/bin/sh\nexit ${FAKE_WAVE_STATUS:-0}\n")
        (self.scripts / "shell.qml").write_text("// shell", encoding="utf-8")
        self.pam = self.root / "pam.d"
        self.pam.mkdir()
        (self.pam / "hyprlock").write_text("auth include system-auth\n", encoding="utf-8")
        self.notes = self.root / "notifications.log"
        self.write(self.bin / "notify-send", f'#!/bin/sh\necho "$*" >> "{self.notes}"\n')
        self.write(self.bin / "id", "#!/bin/sh\necho 1000\n")
        # pgrep answers from the environment: COUNT_<name>, default 1.
        self.write(self.bin / "pgrep", """#!/bin/sh
case "$*" in
  *olkit-\\(kde*) [ "${COUNT_polkit:-1}" -gt 0 ] && exit 0 || exit 1 ;;
esac
for last; do name=$last; done
eval "n=\\${COUNT_$(printf %s "$name" | tr -c 'A-Za-z0-9\\n' _):-1}"
echo "$n"
""")
        self.write(self.bin / "qs", """#!/bin/sh
n=${COUNT_qs:-1}; i=0
while [ "$i" -lt "$n" ]; do echo '  "pid": 100'; i=$((i+1)); done
""")
        self.write(self.bin / "systemctl", """#!/bin/sh
case "$1" in
  is-enabled) echo "${SDDM_STATE:-enabled}" ;;
  get-default) echo "${BOOT_TARGET:-graphical.target}" ;;
esac
""")
        (self.root / "boot_id").write_text("boot-A\n", encoding="utf-8")
        self.write(self.bin / "journalctl", '#!/bin/sh\ncase "$*" in\n  *--list-boots*) cat "${FAKE_BOOTS:-/dev/null}" ;;\n  *"-k -p err"*) cat "${FAKE_KERNEL_ERR:-/dev/null}" ;;\n  *"-b -k"*) cat "${FAKE_KERNEL:-/dev/null}" ;;\n  *"-u sddm"*) cat "${FAKE_SDDM:-/dev/null}" ;;\n  *_UID=*) cat "${FAKE_USER:-/dev/null}" ;;\n  *) echo entry ;;\nesac\n')

    @staticmethod
    def write(path: Path, text: str) -> None:
        path.write_text(text, encoding="utf-8")
        path.chmod(path.stat().st_mode | stat.S_IXUSR)

    def run_health(self, *args: str, **env_extra: str) -> subprocess.CompletedProcess:
        env = {
            "PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.root),
            "XDG_CONFIG_HOME": str(self.root / "config"), "XDG_STATE_HOME": str(self.root / "state"),
            "WILLE_PAM_DIR": str(self.pam), "WILLE_HEALTH_GRACE": "0", "WILLE_BOOT_ID_FILE": str(self.root / "boot_id"),
            "WILLE_JOURNALCTL": str(self.bin / "journalctl"),
            # The checks that read this computer's disk, memory, packages and mirrors are off
            # unless a test turns one on.
            "WILLE_SYS_DIR": str(self.root / "no-sys"), "WILLE_PROC_DIR": str(self.root / "no-proc"),
            "WILLE_DF": str(self.root / "no-df"), "WILLE_PACMAN": str(self.root / "no-pacman"),
            "WILLE_MIRRORLIST": str(self.root / "no-mirrorlist"),
            "WILLE_TIMEDATECTL": str(self.root / "no-timedatectl"), "WILLE_LSPCI": str(self.root / "no-lspci"),
        }
        env.update(env_extra)
        return subprocess.run(["bash", str(self.scripts / "wille-health.sh"), *(args or ("--run",))],
                              env=env, text=True, capture_output=True, check=False)

    @property
    def state(self) -> Path:
        return self.root / "state"

    def run_polkit(self, *args: str, **env_extra: str) -> subprocess.CompletedProcess:
        env = {"PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.root),
               "XDG_STATE_HOME": str(self.state)}
        env.update(env_extra)
        return subprocess.run(["bash", str(self.scripts / "polkit-agent.sh"), *args],
                              env=env, text=True, capture_output=True, check=False)

    def findings(self) -> list[str]:
        f = self.root / "state/wille/health"
        return [l for l in f.read_text(encoding="utf-8").splitlines() if not l.startswith("boot=")]

    def log_lines(self) -> list[str]:
        f = self.root / "state/wille/logbook.log"
        return f.read_text(encoding="utf-8").splitlines() if f.exists() else []

    def test_a_healthy_desktop_is_one_quiet_logbook_line(self) -> None:
        self.assertEqual(self.run_health().returncode, 0)
        self.assertEqual(self.findings(), [])
        self.assertFalse(self.notes.exists())
        self.assertEqual(len(self.log_lines()), 1)
        self.assertIn("checks nominal", self.log_lines()[0])
        self.assertIn("boot=boot-A", (self.root / "state/wille/health").read_text(encoding="utf-8"))

    def commands(self, text: str) -> str:
        path = self.root / "commands.txt"
        path.write_text(text, encoding="utf-8")
        return str(path)

    def test_a_missing_required_program_is_an_alert_and_optional_ones_one_advisory(self) -> None:
        self.write(self.bin / "present", "#!/bin/sh\n")
        listing = self.commands("# program | package | need\npresent | present-pkg | required\n"
                                "gone-one | pkg-one | required\ngone-two | pkg-two | optional\ngone-three | pkg-three | optional\n")
        self.run_health(WILLE_COMMANDS_FILE=listing)
        self.assertEqual(self.findings(), ["alert\tMISSING PROGRAM gone-one",
                                           "advisory\tOPTIONAL PROGRAMS MISSING gone-two (pkg-two),gone-three (pkg-three)"])

    def test_nothing_is_said_when_every_program_is_there_or_there_is_no_list(self) -> None:
        self.write(self.bin / "present", "#!/bin/sh\n")
        self.run_health(WILLE_COMMANDS_FILE=self.commands("present | pkg | required\n"))
        self.assertEqual(self.findings(), [])
        self.run_health(WILLE_COMMANDS_FILE=str(self.root / "no-such-file"))
        self.assertEqual(self.findings(), [])

    def test_the_installer_deploys_the_list_and_the_repository_has_it(self) -> None:
        installer = (REPO_ROOT / "install.sh").read_text(encoding="utf-8")
        self.assertIn('"$CONFIG_HOME/quickshell/commands.txt"', installer)
        self.assertIn("deploy_commands_list\n    deploy_shell_config", installer)

    def log(self, text: str) -> str:
        path = self.root / "shell.log"
        path.write_text(text, encoding="utf-8")
        return str(path)

    def test_a_quickshell_built_for_another_qt_is_an_advisory_with_both_versions(self) -> None:
        text = ("  WARN: Quickshell was built against Qt 6.12.0 but the system has updated to Qt 6.12.1 "
                "without rebuilding the package.\n  INFO: Configuration Loaded\n")
        self.run_health(WILLE_QS_LOG_FILE=self.log(text))
        self.assertEqual(self.findings(), ["advisory\tQUICKSHELL BUILT FOR QT 6.12.0, SYSTEM HAS 6.12.1"])

    def test_errors_in_the_shell_log_are_counted_not_listed(self) -> None:
        text = "  INFO: Configuration Loaded\n  ERROR: bad thing\n  ERROR qml: another\n  WARN: Model size of -6\n"
        self.run_health(WILLE_QS_LOG_FILE=self.log(text))
        self.assertEqual(self.findings(), ["advisory\tSHELL LOG HAS 2 ERRORS (qs log)"])

    def test_a_log_with_only_warnings_and_info_is_quiet(self) -> None:
        text = "  INFO: Configuration Loaded\n  WARN qt.qpa.services: Failed to register with host portal\n"
        self.run_health(WILLE_QS_LOG_FILE=self.log(text))
        self.assertEqual(self.findings(), [])
        self.run_health(WILLE_QS_LOG_FILE=str(self.root / "no-such-log"))
        self.assertEqual(self.findings(), [])

    def test_colour_codes_in_the_log_do_not_hide_the_mismatch(self) -> None:
        text = "\x1b[33m  WARN: Quickshell was built against Qt 6.12.0 but the system has updated to Qt 6.12.1\x1b[0m\n"
        self.run_health(WILLE_QS_LOG_FILE=self.log(text))
        self.assertEqual(len(self.findings()), 1)

    def test_a_missing_bar_is_an_alert_with_a_flash_notification(self) -> None:
        self.run_health(COUNT_waybar="0")
        self.assertEqual(self.findings(), ["alert\tWAYBAR NOT RUNNING"])
        self.assertTrue(self.notes.read_text(encoding="utf-8").startswith("-u critical"))
        self.assertIn("FLASH", self.log_lines()[-1])

    def test_a_missing_shell_and_idle_daemon_are_alerts(self) -> None:
        self.run_health(COUNT_qs="0", COUNT_hypridle="0")
        self.assertEqual(self.findings(), ["alert\tDESKTOP SHELL NOT RUNNING", "alert\tIDLE DAEMON NOT RUNNING"])

    def test_two_copies_are_an_advisory_with_a_priority_notification(self) -> None:
        self.run_health(COUNT_waybar="2", COUNT_qs="2")
        self.assertEqual(self.findings(), ["advisory\tDESKTOP SHELL x2", "advisory\tWAYBAR x2"])
        self.assertTrue(self.notes.read_text(encoding="utf-8").startswith("-u normal"))
        self.assertIn("PRIORITY", self.log_lines()[-1])

    def test_optional_programs_missing_are_only_advisories(self) -> None:
        self.run_health(COUNT_udiskie="0", COUNT_awww_daemon="0", COUNT_polkit="0")
        self.assertEqual(sorted(self.findings()), sorted([
            "advisory\tAUTOMOUNT NOT RUNNING", "advisory\tWALLPAPER DAEMON NOT RUNNING",
            "advisory\tPOLKIT AGENT NOT RUNNING"]))

    def test_the_polkit_pattern_does_not_match_its_own_shell(self) -> None:
        # `pgrep -f NAME` run inside `sh -c "... NAME ..."` finds that very shell, so
        # the agent was never started. The [p] keeps the pattern from matching itself.
        text = (REPO_ROOT / "config/quickshell/polkit-agent.sh").read_text(encoding="utf-8")
        self.assertIn("[p]olkit-(kde|gnome|mate)-authentication-agent-1", text)
        lua = (REPO_ROOT / "config/hypr/hyprland.lua").read_text(encoding="utf-8")
        self.assertIn('quickshell_script("polkit-agent.sh")', lua)
        self.assertNotIn("-f polkit-kde-authentication-agent-1", lua)

    def test_polkit_agent_starts_the_first_installed_program(self) -> None:
        marker = self.root / "started"
        fake = self.root / "fake-agent"
        self.write(fake, f'#!/bin/sh\necho up > "{marker}"\nsleep 1\n')
        result = self.run_polkit("--start", COUNT_polkit="0", WILLE_POLKIT_GRACE="0.3",
                                 WILLE_POLKIT_CANDIDATES=f"/nonexistent:{fake}")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(marker.exists())
        self.assertIn("agent started: fake-agent", "\n".join(self.log_lines()))

    def test_polkit_agent_leaves_a_running_agent_alone(self) -> None:
        marker = self.root / "started"
        fake = self.root / "fake-agent"
        self.write(fake, f'#!/bin/sh\necho up > "{marker}"\n')
        result = self.run_polkit("--start", COUNT_polkit="1", WILLE_POLKIT_CANDIDATES=str(fake))
        self.assertEqual(result.returncode, 0)
        self.assertFalse(marker.exists())

    def test_polkit_agent_says_why_it_could_not_start(self) -> None:
        none = self.run_polkit("--start", COUNT_polkit="0", WILLE_POLKIT_CANDIDATES="/nonexistent")
        self.assertEqual(none.returncode, 0)
        self.assertIn("no polkit agent is installed", "\n".join(self.log_lines()))
        crash = self.root / "crash-agent"
        self.write(crash, "#!/bin/sh\necho boom >&2\nexit 1\n")
        result = self.run_polkit("--start", COUNT_polkit="0", WILLE_POLKIT_GRACE="0.3",
                                 WILLE_POLKIT_CANDIDATES=str(crash))
        self.assertEqual(result.returncode, 1)
        self.assertIn("crash-agent stopped at once", "\n".join(self.log_lines()))
        self.assertIn("boom", (self.state / "wille/polkit-agent.log").read_text(encoding="utf-8"))

    def test_the_way_in_is_checked(self) -> None:
        self.run_health(SDDM_STATE="disabled", BOOT_TARGET="multi-user.target")
        self.assertEqual(self.findings(), ["advisory\tSDDM NOT ENABLED", "advisory\tBOOT TARGET multi-user"])

    def test_broken_lock_files_or_pam_are_alerts(self) -> None:
        (self.pam / "hyprlock").unlink()
        self.run_health(FAKE_WAVE_STATUS="1")
        self.assertEqual(self.findings(), ["alert\tLOCK ASSETS MISSING", "alert\tLOCK PAM SERVICE MISSING"])

    def test_keyboard_mismatch_is_reported(self) -> None:
        state = self.root / "state/wille"
        state.mkdir(parents=True)
        (state / "keyboard-layout").write_text("fr\n", encoding="utf-8")
        self.write(self.bin / "hyprctl", '#!/bin/sh\necho \'{"option":"input:kb_layout","str": "us"}\'\n')
        self.run_health(HYPRLAND_INSTANCE_SIGNATURE="x")
        self.assertEqual(self.findings(), ["advisory\tKEYBOARD us NOT fr"])

    def test_a_degraded_feature_is_an_advisory(self) -> None:
        self.run_script_degrade = subprocess.run(
            ["bash", str(self.scripts / "wille-degrade.sh"), "--set", "shaders", "link failed"],
            env={"PATH": "/usr/bin:/bin", "HOME": str(self.root), "XDG_STATE_HOME": str(self.root / "state")},
            check=True, capture_output=True)
        self.run_health()
        self.assertEqual(self.findings(), ["advisory\tDEGRADED MODE shaders"])

    def test_a_second_check_replaces_the_first(self) -> None:
        self.run_health(COUNT_waybar="0")
        self.run_health()
        self.assertEqual(self.findings(), [])

    def test_status_prints_the_findings(self) -> None:
        self.run_health(COUNT_waybar="0")
        self.assertIn("WAYBAR NOT RUNNING", self.run_health("--status").stdout)

    def test_the_check_never_starts_or_stops_anything(self) -> None:
        text = (REPO_ROOT / "config/quickshell/wille-health.sh").read_text(encoding="utf-8")
        for forbidden in ("pkill", "kill ", "systemctl start", "systemctl restart", "systemctl enable", "exec_cmd"):
            self.assertNotIn(forbidden, text)


    def test_an_unclean_shutdown_is_one_advisory_naming_the_partition(self) -> None:
        kernel = self.root / "kernel.txt"
        kernel.write_text("déc. 18 11:57:52 host kernel: FAT-fs (nvme0n1p1): Volume was not properly unmounted. "
                          "Some data may be corrupt. Please run fsck.\n", encoding="utf-8")
        self.run_health(FAKE_KERNEL=str(kernel), WILLE_DEV_DIR=str(self.fat_disk("nvme0n1p1", dirty=True)))
        self.assertEqual(self.findings(), ["advisory\tUNCLEAN SHUTDOWN nvme0n1p1 NEEDS FSCK"])

    def fat_disk(self, name: str, dirty: bool, fat32: bool = True) -> Path:
        devdir = self.root / "dev"
        devdir.mkdir(exist_ok=True)
        sector = bytearray(512)
        if fat32:
            sector[82:87] = b"FAT32"
            sector[65] = 1 if dirty else 0
        else:
            sector[37] = 1 if dirty else 0
        (devdir / name).write_bytes(bytes(sector))
        return devdir

    def unclean_kernel(self) -> str:
        kernel = self.root / "kernel.txt"
        kernel.write_text("host kernel: FAT-fs (nvme0n1p1): Volume was not properly unmounted. "
                          "Some data may be corrupt. Please run fsck.\n", encoding="utf-8")
        return str(kernel)

    def test_a_repaired_partition_is_no_longer_reported(self) -> None:
        devdir = self.fat_disk("nvme0n1p1", dirty=False)
        self.run_health(FAKE_KERNEL=self.unclean_kernel(), WILLE_DEV_DIR=str(devdir))
        self.assertEqual(self.findings(), [])

    def test_a_dirty_partition_is_reported_plainly(self) -> None:
        for fat32 in (True, False):
            devdir = self.fat_disk("nvme0n1p1", dirty=True, fat32=fat32)
            self.run_health(FAKE_KERNEL=self.unclean_kernel(), WILLE_DEV_DIR=str(devdir))
            self.assertEqual(self.findings(), ["advisory\tUNCLEAN SHUTDOWN nvme0n1p1 NEEDS FSCK"])

    def test_an_unreadable_partition_says_the_line_comes_from_the_boot_log(self) -> None:
        self.run_health(FAKE_KERNEL=self.unclean_kernel(), WILLE_DEV_DIR=str(self.root / "nothing"))
        self.assertEqual(self.findings(), ["advisory\tUNCLEAN SHUTDOWN nvme0n1p1 NEEDS FSCK (LOGGED AT BOOT, MAYBE DONE SINCE)"])

    def test_boot_in_fstab_but_not_mounted_is_one_advisory(self) -> None:
        fstab = self.root / "fstab"
        fstab.write_text("UUID=BF16-1736  /boot  vfat  rw,fmask=0077  0 2\n/dev/vg/root / btrfs rw 0 0\n", encoding="utf-8")
        mounts = self.root / "mounts"
        mounts.write_text("/dev/mapper/vg-root / btrfs rw 0 0\n", encoding="utf-8")
        self.run_health(WILLE_FSTAB=str(fstab), WILLE_MOUNTS_FILE=str(mounts))
        self.assertEqual(self.findings(), ["advisory\tBOOT IN FSTAB BUT NOT MOUNTED"])
        mounts.write_text("/dev/mapper/vg-root / btrfs rw 0 0\n/dev/nvme0n1p1 /boot vfat rw 0 0\n", encoding="utf-8")
        self.run_health(WILLE_FSTAB=str(fstab), WILLE_MOUNTS_FILE=str(mounts))
        self.assertEqual(self.findings(), [])

    def test_nvidia_without_modeset_is_one_advisory(self) -> None:
        sys_dir = self.root / "sys"
        (sys_dir / "module/nvidia").mkdir(parents=True)
        self.run_health(WILLE_SYS_DIR=str(sys_dir))
        self.assertEqual(self.findings(), ["advisory\tNVIDIA MODESET OFF"])      # nvidia_drm is not even loaded
        (sys_dir / "module/nvidia_drm/parameters").mkdir(parents=True)
        (sys_dir / "module/nvidia_drm/parameters/modeset").write_text("N\n", encoding="utf-8")
        self.run_health(WILLE_SYS_DIR=str(sys_dir))
        self.assertEqual(self.findings(), ["advisory\tNVIDIA MODESET OFF"])
        (sys_dir / "module/nvidia_drm/parameters/modeset").write_text("Y\n", encoding="utf-8")
        self.run_health(WILLE_SYS_DIR=str(sys_dir))
        self.assertEqual(self.findings(), [])

    def test_a_computer_without_the_nvidia_driver_is_not_asked_about_it(self) -> None:
        sys_dir = self.root / "sys"
        (sys_dir / "module/amdgpu").mkdir(parents=True)
        self.run_health(WILLE_SYS_DIR=str(sys_dir))
        self.assertEqual(self.findings(), [])

    def fake_df(self, used_pct: int, free_gb: int) -> str:
        self.write(self.bin / "df", f"#!/bin/sh\necho 'Filesystem 1024-blocks Used Available Capacity Mounted on'\n"
                                    f"echo '/dev/mapper/vg-root 500000000 1 {free_gb * 1048576} {used_pct}% /'\n")
        return str(self.bin / "df")

    def test_a_nearly_full_disk_is_one_advisory_with_the_numbers(self) -> None:
        self.run_health(WILLE_DF=self.fake_df(95, 12))
        self.assertEqual(self.findings(), ["advisory\tDISK ALMOST FULL: 95% USED, 12 GB FREE"])
        self.run_health(WILLE_DF=self.fake_df(60, 3))                        # little room left, whatever the percentage
        self.assertEqual(self.findings(), ["advisory\tDISK ALMOST FULL: 60% USED, 3 GB FREE"])
        self.run_health(WILLE_DF=self.fake_df(60, 200))
        self.assertEqual(self.findings(), [])

    def test_an_unreadable_df_says_nothing(self) -> None:
        self.write(self.bin / "df", "#!/bin/sh\necho nonsense\n")
        self.run_health(WILLE_DF=str(self.bin / "df"))
        self.assertEqual(self.findings(), [])

    def meminfo(self, total_gb: int, swap_gb: int, swap_free_gb: int) -> str:
        proc = self.root / "proc"
        proc.mkdir(exist_ok=True)
        (proc / "meminfo").write_text(
            f"MemTotal: {total_gb * 1048576} kB\nMemFree: 1 kB\nSwapTotal: {swap_gb * 1048576} kB\nSwapFree: {swap_free_gb * 1048576} kB\n",
            encoding="utf-8")
        return str(proc)

    def test_swap_is_asked_for_only_when_memory_is_short_or_swap_is_nearly_full(self) -> None:
        self.run_health(WILLE_PROC_DIR=self.meminfo(4, 0, 0))
        self.assertEqual(self.findings(), ["advisory\tNO SWAP WITH 4 GB OF MEMORY"])
        self.run_health(WILLE_PROC_DIR=self.meminfo(32, 0, 0))               # plenty of memory: no swap is a choice
        self.assertEqual(self.findings(), [])
        self.run_health(WILLE_PROC_DIR=self.meminfo(16, 10, 0))
        self.assertEqual(self.findings(), ["advisory\tSWAP ALMOST FULL: 100% USED"])
        self.run_health(WILLE_PROC_DIR=self.meminfo(16, 10, 8))
        self.assertEqual(self.findings(), [])

    def fake_pacman(self, orphans: int) -> str:
        names = "\\n".join(f"orphan{i}" for i in range(orphans))
        self.write(self.bin / "pacman", f"#!/bin/sh\n[ \"$1\" = -Qdtq ] && printf '{names}\\n'\nexit 0\n")
        return str(self.bin / "pacman")

    def test_many_orphan_packages_are_one_advisory_with_the_count(self) -> None:
        self.run_health(WILLE_PACMAN=self.fake_pacman(20))
        self.assertEqual(self.findings(), ["advisory\t20 ORPHAN PACKAGES"])
        self.run_health(WILLE_PACMAN=self.fake_pacman(3))
        self.assertEqual(self.findings(), [])
        self.run_health(WILLE_PACMAN=self.fake_pacman(0))
        self.assertEqual(self.findings(), [])

    def test_an_old_mirror_list_is_one_advisory(self) -> None:
        import os
        import time
        mirrors = self.root / "mirrorlist"
        mirrors.write_text("Server = https://example.invalid/$repo/os/$arch\n", encoding="utf-8")
        old = time.time() - 400 * 86400
        os.utime(mirrors, (old, old))
        self.run_health(WILLE_MIRRORLIST=str(mirrors))
        self.assertEqual(self.findings(), ["advisory\tMIRROR LIST 400 DAYS OLD"])
        os.utime(mirrors, None)
        self.run_health(WILLE_MIRRORLIST=str(mirrors))
        self.assertEqual(self.findings(), [])

    def test_a_clock_that_the_network_does_not_set_is_one_advisory(self) -> None:
        self.write(self.bin / "timedatectl", "#!/bin/sh\necho no\n")
        self.run_health(WILLE_TIMEDATECTL=str(self.bin / "timedatectl"))
        self.assertEqual(self.findings(), ["advisory\tCLOCK NOT SET BY THE NETWORK"])
        self.write(self.bin / "timedatectl", "#!/bin/sh\necho yes\n")
        self.run_health(WILLE_TIMEDATECTL=str(self.bin / "timedatectl"))
        self.assertEqual(self.findings(), [])
        self.write(self.bin / "timedatectl", "#!/bin/sh\nexit 1\n")            # no systemd here: say nothing
        self.run_health(WILLE_TIMEDATECTL=str(self.bin / "timedatectl"))
        self.assertEqual(self.findings(), [])

    def cpu(self, vendor: str, flags: str = "fpu vme") -> str:
        proc = self.root / "cpu-proc"
        proc.mkdir(exist_ok=True)
        (proc / "cpuinfo").write_text(f"processor : 0\nvendor_id : {vendor}\nflags : {flags}\n", encoding="utf-8")
        return str(proc)

    def fake_pacman_q(self, installed: str) -> str:
        self.write(self.bin / "pacman", f'#!/bin/sh\n[ "$1" = -Q ] && [ "$2" = {installed} ] && exit 0\nexit 1\n')
        return str(self.bin / "pacman")

    def test_a_processor_without_its_microcode_package_is_one_advisory(self) -> None:
        self.run_health(WILLE_PROC_DIR=self.cpu("GenuineIntel"), WILLE_PACMAN=self.fake_pacman_q("amd-ucode"))
        self.assertEqual(self.findings(), ["advisory\tNO CPU MICROCODE (intel-ucode)"])
        self.run_health(WILLE_PROC_DIR=self.cpu("AuthenticAMD"), WILLE_PACMAN=self.fake_pacman_q("amd-ucode"))
        self.assertEqual(self.findings(), [])
        self.run_health(WILLE_PROC_DIR=self.cpu("AuthenticAMD", "fpu hypervisor"), WILLE_PACMAN=self.fake_pacman_q("nothing"))
        self.assertEqual(self.findings(), [])                              # a virtual machine: the host does it

    def test_an_nvidia_card_without_the_nvidia_module_is_one_advisory(self) -> None:
        self.write(self.bin / "lspci", "#!/bin/sh\necho '01:00.0 VGA compatible controller [0300]: NVIDIA Corporation [10de:2560] (rev a1)'\n")
        sys_dir = self.root / "sys"
        (sys_dir / "module/nouveau").mkdir(parents=True)
        self.run_health(WILLE_LSPCI=str(self.bin / "lspci"), WILLE_SYS_DIR=str(sys_dir))
        self.assertEqual(self.findings(), ["advisory\tNVIDIA CARD WITHOUT ITS DRIVER"])
        (sys_dir / "module/nvidia").mkdir()
        (sys_dir / "module/nvidia_drm/parameters").mkdir(parents=True)
        (sys_dir / "module/nvidia_drm/parameters/modeset").write_text("Y\n", encoding="utf-8")
        self.run_health(WILLE_LSPCI=str(self.bin / "lspci"), WILLE_SYS_DIR=str(sys_dir))
        self.assertEqual(self.findings(), [])

    def test_a_noauto_boot_is_left_alone(self) -> None:
        fstab = self.root / "fstab"
        fstab.write_text("UUID=BF16-1736  /boot  vfat  noauto,rw  0 2\n", encoding="utf-8")
        mounts = self.root / "mounts"
        mounts.write_text("/dev/mapper/vg-root / btrfs rw 0 0\n", encoding="utf-8")
        self.run_health(WILLE_FSTAB=str(fstab), WILLE_MOUNTS_FILE=str(mounts))
        self.assertEqual(self.findings(), [])

    def test_a_clean_boot_says_nothing_about_shutdowns(self) -> None:
        kernel = self.root / "kernel.txt"
        kernel.write_text("host kernel: nvme0n1: p1 p2 p3\n", encoding="utf-8")
        self.run_health(FAKE_KERNEL=str(kernel))
        self.assertEqual(self.findings(), [])

    def boots(self, minutes_ago: list[int]) -> str:
        import time
        lines = []
        for i, m in enumerate(minutes_ago):
            when = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() - m * 60))
            lines.append(f"{-i:>3} {i:032x} Fri {when} CET Fri {when} CET")
        path = self.root / "boots.txt"
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return str(path)

    def test_many_boots_in_a_short_time_is_an_advisory(self) -> None:
        self.run_health(FAKE_BOOTS=self.boots([1, 5, 12, 20, 33]))
        self.assertEqual(self.findings(), ["advisory\t5 BOOTS IN THE LAST 60 MIN (wille report)"])

    def test_a_few_or_old_boots_are_not_a_loop(self) -> None:
        self.run_health(FAKE_BOOTS=self.boots([1, 5, 600, 700, 800, 900]))
        self.assertEqual(self.findings(), [])


    def test_safe_mode_is_an_advisory_and_a_missing_shell_is_not_an_alert(self) -> None:
        flag = self.state / "wille"
        flag.mkdir(parents=True)
        (flag / "safe-mode").write_text("auto 3 sessions in 15 minutes\n", encoding="utf-8")
        self.run_health(COUNT_qs="0")
        self.assertEqual(self.findings(),
                         ["advisory\tSAFE MODE ON (3 sessions in 15 minutes): SUPER + R OR wille safe off"])

    def sddm_dirs(self, installed: dict[str, str], kept: dict[str, str], selected: bool = True) -> dict[str, str]:
        ref, themes, conf = self.root / "ref", self.root / "themes", self.root / "conf.d"
        (themes / "wille").mkdir(parents=True)
        conf.mkdir()
        ref.mkdir()
        for name, text in kept.items():
            (ref / name).write_text(text, encoding="utf-8")
        for name, text in installed.items():
            (themes / "wille" / name).write_text(text, encoding="utf-8")
        if selected:
            (conf / "10-wille.conf").write_text("[Theme]\nCurrent=wille\n", encoding="utf-8")
        return {"WILLE_SDDM_REF_DIR": str(ref), "WILLE_SDDM_THEMES_DIR": str(themes), "WILLE_SDDM_CONF_DIR": str(conf)}

    def test_an_outdated_login_theme_is_one_advisory(self) -> None:
        self.run_health(**self.sddm_dirs({"Main.qml": "old"}, {"Main.qml": "new"}))
        self.assertEqual(self.findings(), ["advisory\tSDDM THEME OUTDATED (wille sddm)"])

    def test_a_current_login_theme_says_nothing(self) -> None:
        self.run_health(**self.sddm_dirs({"Main.qml": "same"}, {"Main.qml": "same"}))
        self.assertEqual(self.findings(), [])

    def test_a_login_theme_that_is_not_selected_is_named(self) -> None:
        self.run_health(**self.sddm_dirs({"Main.qml": "same"}, {"Main.qml": "same"}, selected=False))
        self.assertEqual(self.findings(), ["advisory\tSDDM THEME NOT SELECTED (wille sddm)"])

    def test_a_missing_login_theme_is_named_and_no_copy_means_no_check(self) -> None:
        ref = self.root / "ref"
        ref.mkdir()
        (ref / "Main.qml").write_text("x", encoding="utf-8")
        env = {"WILLE_SDDM_REF_DIR": str(ref), "WILLE_SDDM_THEMES_DIR": str(self.root / "none")}
        self.run_health(**env)
        self.assertEqual(self.findings(), ["advisory\tSDDM THEME MISSING (wille sddm)"])
        self.run_health(WILLE_SDDM_REF_DIR=str(self.root / "no-copy"))
        self.assertEqual(self.findings(), [])


if __name__ == "__main__":
    unittest.main()
