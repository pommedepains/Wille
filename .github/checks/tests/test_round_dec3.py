"""Updates, drives, default applications, screen recording, quiet nights, home snapshots."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
QS = REPO_ROOT / "config/quickshell"
SCRIPTS = QS / "scripts"


def script(path: Path, text: str) -> Path:
    path.write_text(text)
    path.chmod(0o755)
    return path


def run(args: list, env: dict, stdin: str | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([str(a) for a in args], env=env, text=True, capture_output=True, timeout=60, input=stdin)


class Sandbox(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.env = {"PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.root), "XDG_CONFIG_HOME": str(self.root / "c"),
                    "XDG_STATE_HOME": str(self.root / "s"), "XDG_RUNTIME_DIR": str(self.root / "run")}
        (self.root / "run").mkdir()


class UpdatesTests(Sandbox):
    def check(self, *args: str, **extra: str) -> dict:
        env = dict(self.env, WILLE_UPDATES_CACHE=str(self.root / "cache.json"), **extra)
        result = run(["python3", SCRIPTS / "updates_ctl.py", "check", *args], env)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def tools(self, packages: str, wille_code: int) -> dict:
        updates = script(self.bin / "checkupdates", f"#!/bin/sh\ncat <<'EOF'\n{packages}\nEOF\n[ -n \"{packages}\" ] && exit 0 || exit 2\n")
        wille = script(self.bin / "wille-update", f"#!/bin/sh\necho x >> {self.root / 'wille-calls'}\nexit {wille_code}\n")
        return {"WILLE_CHECKUPDATES": str(updates), "WILLE_UPDATE_SH": str(wille)}

    def test_waiting_packages_and_a_newer_wille(self) -> None:
        got = self.check(**self.tools("linux 6.1-1 -> 6.2-1\nqt6-base 6.12.0-1 -> 6.12.1-1", 10))
        self.assertEqual((got["packages"], got["names"], got["wille"]), (2, ["linux", "qt6-base"], "newer"))

    def test_nothing_waiting_is_zero_and_current(self) -> None:
        got = self.check(**self.tools("", 0))
        self.assertEqual((got["packages"], got["wille"]), (0, "current"))

    def test_the_answer_is_kept_until_forced(self) -> None:
        tools = self.tools("a 1 -> 2", 0)
        self.check(**tools)
        self.check(**tools)
        self.assertEqual(len((self.root / "wille-calls").read_text().split()), 1)
        self.check("--force", **tools)
        self.assertEqual(len((self.root / "wille-calls").read_text().split()), 2)

    def test_offline_and_unknown_are_named(self) -> None:
        self.assertEqual(self.check(**self.tools("", 3))["wille"], "offline")

    def test_without_checkupdates_pacman_is_the_fallback(self) -> None:
        pacman = script(self.bin / "pacman", "#!/bin/sh\necho 'vim 9.0-1 -> 9.1-1'\n")
        wille = script(self.bin / "wille-update", "#!/bin/sh\nexit 4\n")
        got = self.check(WILLE_CHECKUPDATES=str(self.root / "absent"), WILLE_PACMAN=str(pacman), WILLE_UPDATE_SH=str(wille))
        self.assertEqual((got["packages"], got["wille"]), (1, "unknown"))


LSBLK = {"blockdevices": [
    {"name": "nvme0n1", "type": "disk", "rm": False, "hotplug": False, "size": "1T", "fstype": None, "children": [
        {"name": "nvme0n1p2", "type": "part", "rm": False, "hotplug": False, "size": "900G", "fstype": "btrfs", "mountpoints": ["/"]}]},
    {"name": "sdb", "type": "disk", "rm": True, "hotplug": True, "size": "14G", "fstype": None, "children": [
        {"name": "sdb1", "type": "part", "rm": True, "hotplug": True, "label": "STICK", "size": "14G", "fstype": "vfat",
         "mountpoints": ["/run/media/pdpe/STICK"]},
        {"name": "sdb2", "type": "part", "rm": True, "hotplug": True, "label": "DATA", "size": "1G", "fstype": "ext4",
         "mountpoints": [None]}]},
]}


class DrivesTests(Sandbox):
    def setUp(self) -> None:
        super().setUp()
        self.calls = self.root / "udisks"
        lsblk = script(self.bin / "lsblk", f"#!/bin/sh\ncat <<'EOF'\n{json.dumps(LSBLK)}\nEOF\n")
        udisks = script(self.bin / "udisksctl", f'#!/bin/sh\necho "$@" >> {self.calls}\n[ -n "${{FAIL_UNMOUNT:-}}" ] && [ "$1" = unmount ] && {{ echo busy; exit 1; }}\nexit 0\n')
        self.env.update({"WILLE_LSBLK": str(lsblk), "WILLE_UDISKSCTL": str(udisks)})

    def ctl(self, *args: str, **extra: str) -> subprocess.CompletedProcess:
        return run(["python3", SCRIPTS / "drives_ctl.py", *args], dict(self.env, **extra))

    def test_only_removable_partitions_are_listed(self) -> None:
        drives = json.loads(self.ctl("list").stdout)["drives"]
        self.assertEqual([d["name"] for d in drives], ["sdb1", "sdb2"])
        self.assertEqual((drives[0]["mounted"], drives[0]["mount"], drives[0]["label"]), (True, "/run/media/pdpe/STICK", "STICK"))
        self.assertFalse(drives[1]["mounted"])

    def test_eject_unmounts_the_mounted_partitions_then_powers_the_drive_off(self) -> None:
        self.assertEqual(self.ctl("eject", "sdb1").returncode, 0)
        lines = self.calls.read_text().splitlines()
        self.assertEqual(lines, ["unmount -b /dev/sdb1", "power-off -b /dev/sdb"])

    def test_a_busy_drive_is_not_powered_off(self) -> None:
        result = self.ctl("eject", "sdb1", FAIL_UNMOUNT="1")
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("power-off", self.calls.read_text())

    def test_mount_uses_the_partition(self) -> None:
        self.assertEqual(self.ctl("mount", "sdb2").returncode, 0)
        self.assertEqual(self.calls.read_text().strip(), "mount -b /dev/sdb2")

    def test_the_system_disk_and_odd_names_are_refused(self) -> None:
        for name in ("nvme0n1p2", "../dev/sda", "sdb1; reboot", ""):
            self.assertEqual(self.ctl("eject", name).returncode, 1, name)
        self.assertFalse(self.calls.exists())


def entry(directory: Path, name: str, title: str, exec_line: str, mimes: str = "", categories: str = "", extra: str = "") -> None:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / name).write_text(
        f"[Desktop Entry]\nType=Application\nName={title}\nExec={exec_line}\nMimeType={mimes}\nCategories={categories}\n{extra}\n")


class DefaultsTests(Sandbox):
    def setUp(self) -> None:
        super().setUp()
        self.apps = self.root / "apps"
        entry(self.apps, "vivaldi.desktop", "Vivaldi", "vivaldi-stable %U", "text/html;x-scheme-handler/https;x-scheme-handler/http;")
        entry(self.apps, "firefox.desktop", "Firefox", "firefox %u", "text/html;x-scheme-handler/https;x-scheme-handler/http;")
        entry(self.apps, "hidden.desktop", "Hidden", "hidden", "x-scheme-handler/https;", extra="NoDisplay=true")
        entry(self.apps, "kitty.desktop", "kitty", "kitty", categories="System;TerminalEmulator;")
        entry(self.apps, "foot.desktop", "foot", "foot", categories="System;TerminalEmulator;")
        entry(self.apps, "dolphin.desktop", "Dolphin", "dolphin %u", "inode/directory;")
        self.calls = self.root / "calls"
        xdg = script(self.bin / "xdg-mime", f'#!/bin/sh\necho "xdg-mime $@" >> {self.calls}\n[ "$1" = query ] && echo vivaldi.desktop\nexit 0\n')
        xdgs = script(self.bin / "xdg-settings", f'#!/bin/sh\necho "xdg-settings $@" >> {self.calls}\n')
        self.conf = self.root / "c/wille"
        self.conf.mkdir(parents=True)
        self.env.update({"WILLE_APPS_DIRS": str(self.apps), "WILLE_XDG_MIME": str(xdg), "WILLE_XDG_SETTINGS": str(xdgs),
                         "WILLE_SETTINGS_SH": str(QS / "wille-settings.sh")})

    def ctl(self, *args: str) -> subprocess.CompletedProcess:
        return run(["python3", SCRIPTS / "defaults_ctl.py", *args], self.env)

    def test_the_choices_are_the_installed_programs_that_fit(self) -> None:
        got = json.loads(self.ctl("list", "browser").stdout)
        self.assertEqual([c["id"] for c in got["choices"]], ["firefox.desktop", "vivaldi.desktop"])
        self.assertEqual(got["current"], "vivaldi.desktop")
        self.assertEqual(self.ctl("values", "terminal").stdout.strip(), "foot.desktop:FOOT,kitty.desktop:KITTY")

    def test_field_codes_are_dropped_from_the_command(self) -> None:
        commands = {c["id"]: c["command"] for c in json.loads(self.ctl("list", "browser").stdout)["choices"]}
        self.assertEqual(commands["vivaldi.desktop"], "vivaldi-stable")

    def test_setting_the_browser_sets_the_types_and_the_shortcut(self) -> None:
        self.assertEqual(self.ctl("set", "browser", "firefox.desktop").returncode, 0)
        calls = self.calls.read_text()
        self.assertIn("xdg-mime default firefox.desktop x-scheme-handler/http x-scheme-handler/https text/html", calls)
        self.assertIn("xdg-settings set default-web-browser firefox.desktop", calls)
        self.assertIn("browser = firefox", (self.conf / "wille.conf").read_text())

    def test_the_terminal_is_wille_only_and_follows_the_choice(self) -> None:
        self.assertEqual(self.ctl("get", "terminal").stdout.strip(), "kitty.desktop")
        self.assertEqual(self.ctl("set", "terminal", "foot.desktop").returncode, 0)
        self.assertFalse(self.calls.exists())
        self.assertEqual(self.ctl("terminal-command").stdout.strip(), "foot")

    def test_a_program_that_is_not_installed_or_does_not_fit_is_refused(self) -> None:
        for ident in ("hidden.desktop", "dolphin.desktop", "nothing.desktop"):
            self.assertEqual(self.ctl("set", "browser", ident).returncode, 1, ident)
        self.assertFalse(self.calls.exists() and "default" in self.calls.read_text())

    def test_the_settings_menu_lists_and_changes_them(self) -> None:
        env = dict(self.env, HOME=str(self.root))
        rows = run([QS / "wille-settings.sh", "--list"], env).stdout.splitlines()
        row = next(r.split("\t") for r in rows if r.startswith("app-browser\t"))
        self.assertEqual(row[1], "APPS")
        self.assertEqual(row[4], "vivaldi.desktop")
        self.assertIn("firefox.desktop:FIREFOX", row[5])
        self.assertEqual(run([QS / "wille-settings.sh", "--set", "app-browser", "firefox.desktop"], env).returncode, 0)
        self.assertNotEqual(run([QS / "wille-settings.sh", "--set", "app-browser", "dolphin.desktop"], env).returncode, 0)
        self.assertNotIn("app-", (self.conf / "wille.conf").read_text())

    def test_wille_defaults_shows_and_sets(self) -> None:
        env = dict(self.env, HOME=str(self.root))
        shown = run([QS / "wille.sh", "defaults"], env).stdout
        self.assertIn("browser", shown)
        self.assertIn("vivaldi.desktop", shown)
        self.assertEqual(run([QS / "wille.sh", "defaults", "browser", "firefox.desktop"], env).returncode, 0)

    def test_the_terminal_shortcut_follows_the_setting(self) -> None:
        lua = (REPO_ROOT / "config/hypr/hyprland.lua").read_text()
        self.assertIn('wille_conf("terminal")', lua)

    def test_run_in_terminal_uses_the_terminal_and_its_flag(self) -> None:
        out = self.root / "ran"
        script(self.bin / "alacritty", f'#!/bin/sh\nprintf "%s\\n" "$*" > {out}\n')
        self.env["WILLE_SETTINGS_SH"] = str(script(self.root / "s.sh", "#!/bin/sh\necho alacritty\n"))
        self.assertEqual(self.ctl("run-in-terminal", "echo", "hi").returncode, 0)
        for _ in range(40):
            if out.exists() and out.read_text().strip():
                break
            time.sleep(0.1)
        self.assertEqual(out.read_text().strip(), "-e echo hi")


class RecordingTests(Sandbox):
    def setUp(self) -> None:
        super().setUp()
        self.calls = self.root / "rec-calls"
        # A recorder that runs until it is interrupted, then writes its file like wf-recorder does.
        recorder = script(self.bin / "fakerec", f'''#!/bin/bash
echo "$@" >> {self.calls}
file=""
while [ $# -gt 0 ]; do [ "$1" = -f ] && file=$2; shift; done
trap 'echo video > "$file"; exit 0' INT
while true; do sleep 0.1; done
''')
        script(self.bin / "slurp", "#!/bin/sh\necho '10,20 300x200'\n")
        script(self.bin / "notify-send", f'#!/bin/sh\necho "$@" >> {self.root / "notes"}\n')
        self.rec_dir, self.state = self.root / "videos", self.root / "state"
        self.env.update({"WILLE_RECORDER": str(recorder), "WILLE_REC_DIR": str(self.rec_dir), "WILLE_REC_STATE": str(self.state)})

    def shot(self, *args: str) -> subprocess.CompletedProcess:
        return run([SCRIPTS / "wille-shot.sh", *args], self.env)

    def test_record_starts_and_the_same_command_stops(self) -> None:
        # comm of a script run through a #! line is its own name, which is what rec_pid compares.
        self.assertEqual(self.shot("record", "region").returncode, 0)
        self.assertIn("-g 10,20 300x200", self.calls.read_text())
        status = json.loads(self.shot("rec-status").stdout)
        self.assertEqual(status["class"], "rec")
        self.assertRegex(status["text"], r"^REC 00:0\d$")
        self.assertEqual(self.shot("record").returncode, 0)
        files = list(self.rec_dir.glob("rec-*.mp4"))
        self.assertEqual(len(files), 1)
        self.assertEqual(files[0].read_text().strip(), "video")
        self.assertFalse(self.state.exists())
        self.assertIn("Recording saved", (self.root / "notes").read_text())

    def test_idle_status_is_empty_text_so_the_bar_hides_it(self) -> None:
        status = json.loads(self.shot("rec-status").stdout)
        self.assertEqual(status["text"], "")

    def test_screen_and_audio_options(self) -> None:
        self.shot("record", "screen", "audio")
        try:
            args = self.calls.read_text()
            self.assertIn("-a", args.split())
            self.assertNotIn("-g", args.split())
        finally:
            self.shot("record")

    def test_a_missing_recorder_says_so_and_leaves_nothing(self) -> None:
        env = dict(self.env, WILLE_RECORDER=str(self.root / "absent"))
        self.assertEqual(run([SCRIPTS / "wille-shot.sh", "record", "screen"], env).returncode, 1)
        self.assertIn("not installed", (self.root / "notes").read_text())
        self.assertFalse(self.state.exists())

    def test_escape_in_the_selection_records_nothing(self) -> None:
        script(self.bin / "slurp", "#!/bin/sh\nexit 1\n")
        self.assertEqual(self.shot("record", "region").returncode, 0)
        self.assertFalse(self.calls.exists())

    def test_binds_bar_and_packages_know_about_recording(self) -> None:
        lua = (REPO_ROOT / "config/hypr/hyprland.lua").read_text()
        self.assertIn('shortcut("record", "ALT + Print")', lua)
        self.assertIn('shortcut("record-screen", "ALT + SHIFT + Print")', lua)
        bar = (REPO_ROOT / "config/waybar/config.jsonc").read_text()
        self.assertIn("custom/rec", bar)
        self.assertIn("rec-status", bar)
        self.assertIn("#custom-rec", (REPO_ROOT / "config/waybar/style.css").read_text())
        packages = (REPO_ROOT / "packages/pacman.txt").read_text().split()
        self.assertIn("wf-recorder", packages)


class QuietNightTests(Sandbox):
    def night(self, hour: int, setting: str) -> str:
        conf = self.root / "c/wille"
        conf.mkdir(parents=True, exist_ok=True)
        (conf / "wille.conf").write_text(f"dnd-night = {setting}\nnight-from = 18\nnight-until = 7\n")
        env = dict(self.env, WILLE_NOW_HOUR=str(hour))
        return run([SCRIPTS / "wille-night.sh", "--quiet"], env).stdout.strip()

    def test_quiet_only_at_night_and_only_when_the_setting_is_on(self) -> None:
        self.assertEqual(self.night(23, "on"), "on")
        self.assertEqual(self.night(12, "on"), "off")
        self.assertEqual(self.night(23, "off"), "off")

    def test_the_daemon_holds_all_but_urgent_notifications_at_night(self) -> None:
        qml = (QS / "widgets/Notifications.qml").read_text()
        self.assertIn('root.nightQuiet && urgencyLabel !== "critical"', qml)
        self.assertIn("wille-night.sh", qml)
        cc = (QS / "widgets/ControlCenter.qml").read_text()
        self.assertIn("toggle-night-quiet", cc)


class HomeSnapshotTests(Sandbox):
    def setUp(self) -> None:
        super().setUp()
        self.calls = self.root / "calls"
        script(self.bin / "sudo", f'#!/bin/sh\necho "sudo $@" >> {self.calls}\n')
        script(self.bin / "btrfs", "#!/bin/sh\nexit 0\n")
        script(self.bin / "findmnt", '#!/bin/sh\nfor a in "$@"; do last=$a; done\ncase "$last" in /home) echo "${HOME_FS-btrfs}";; *) echo btrfs;; esac\n')
        self.homes = self.root / "homesnaps"
        self.homes.mkdir()
        self.env.update({"WILLE_FINDMNT": str(self.bin / "findmnt"), "WILLE_BTRFS": str(self.bin / "btrfs"),
                         "WILLE_HOME_SNAPSHOT_DIR": str(self.homes), "WILLE_SNAPSHOT_DIR": str(self.root / "syssnaps")})

    def wille(self, *args: str, **extra: str) -> subprocess.CompletedProcess:
        return run([QS / "wille.sh", *args], dict(self.env, **extra))

    def test_home_snapshot_snapshots_home_into_its_own_folder(self) -> None:
        result = self.wille("snapshot", "--home")
        self.assertEqual(result.returncode, 0, result.stderr)
        lines = self.calls.read_text().splitlines()
        snap = next(l for l in lines if "subvolume snapshot -r /home " in l)
        self.assertIn(str(self.homes / "home-"), snap)

    def test_home_inside_the_root_is_not_snapshotted_alone(self) -> None:
        result = self.wille("snapshot", "--home", HOME_FS="")
        self.assertIn("not a btrfs subvolume of its own", result.stdout)
        self.assertFalse(self.calls.exists())

    def test_home_snapshots_are_pruned_apart_from_the_system_ones(self) -> None:
        for day in range(1, 7):
            (self.homes / f"home-2026120{day}-100000").mkdir()
        self.wille("snapshot", "--home", WILLE_SNAPSHOT_KEEP="5")
        deletes = [l for l in self.calls.read_text().splitlines() if "subvolume delete" in l]
        self.assertEqual(len(deletes), 1)
        self.assertIn("home-20261201-100000", deletes[0])

    def test_snapshots_lists_both_kinds(self) -> None:
        (self.homes / "home-20261218-100000").mkdir()
        out = self.wille("snapshots").stdout
        self.assertIn("Home snapshots", out)
        self.assertIn("home-20261218-100000", out)


class ControlCenterSubsTests(unittest.TestCase):
    def test_drives_and_updates_are_wired(self) -> None:
        cc = (QS / "widgets/ControlCenter.qml").read_text()
        for needle in ('{key:"drives",    label:"Drives"}', 'key === "left.drives"', "drivesAct(actionKey)", "drives_ctl.py"):
            self.assertIn(needle, cc, needle)

    def test_updates_live_in_the_settings_menu_not_the_control_center(self) -> None:
        cc = (QS / "widgets/ControlCenter.qml").read_text()
        for gone in ("bottom.updates", "updatesAct", "updates_ctl.py"):
            self.assertNotIn(gone, cc, gone)
        menu = (QS / "widgets/SettingsMenu.qml").read_text()
        for needle in ('key: "update"', 'key: "upgrade"', "UPDATE EVERYTHING", "updates_ctl.py", "updatesNote",
                       'pending[0] === "kitty"', "run-in-terminal", "wille.sh"):
            self.assertIn(needle, menu, needle)

    def test_the_new_scripts_are_installed_and_executable_where_needed(self) -> None:
        for name in ("drives_ctl.py", "updates_ctl.py", "defaults_ctl.py"):
            self.assertTrue((SCRIPTS / name).is_file(), name)
            self.assertTrue(os.access(SCRIPTS / name, os.X_OK), name)
        self.assertTrue(shutil.which("python3"))


if __name__ == "__main__":
    unittest.main()
