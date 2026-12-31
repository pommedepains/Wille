"""The settings file: only allowed values are stored, the menu's list comes from the script,
and chosen values reach the shell and the lock as environment."""
from __future__ import annotations

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]


class SettingsTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="wille-settings-")
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.scripts = self.root / "config/quickshell"
        (self.scripts / "scripts").mkdir(parents=True)
        for name in ("wille-settings.sh", "wille-log.sh", "wille-keyboard.sh"):
            shutil.copy(REPO_ROOT / "config/quickshell" / name, self.scripts / name)
        shutil.copy(REPO_ROOT / "config/quickshell/scripts/wille-sound.sh", self.scripts / "scripts/wille-sound.sh")
        self.state = self.root / "state"
        self.file = self.root / "config/wille/wille.conf"
        self.legacy = self.state / "wille/settings"
        self.log = self.root / "log"

    def active(self) -> list[str]:
        """The lines of the settings file that are not comments or blank."""
        if not self.file.exists():
            return []
        return [l for l in self.file.read_text().splitlines() if l.strip() and not l.lstrip().startswith("#")]

    def run_script(self, *args: str, script: str = "wille-settings.sh", **env_extra: str):
        env = {"PATH": "/usr/bin:/bin", "HOME": str(self.root),
               "XDG_CONFIG_HOME": str(self.root / "config"), "XDG_STATE_HOME": str(self.state),
               "WILLE_LOG_FILE": str(self.log), "WILLE_KEYBOARD_SKIP_SYSTEM": "1"}
        env.update(env_extra)
        return subprocess.run(["bash", str(self.scripts / script), *args], env=env,
                              text=True, capture_output=True, check=False)

    def test_defaults_without_a_file(self) -> None:
        self.assertEqual(self.run_script("--get", "sounds").stdout.strip(), "on")
        self.assertEqual(self.run_script("--get", "motion").stdout.strip(), "full")
        self.assertEqual(self.run_script("--get", "lock-attempts").stdout.strip(), "5")
        self.assertEqual(self.run_script("--get", "lock-seconds").stdout.strip(), "30")

    def test_auto_export_keeps_the_last_five_archives_with_everything_that_is_yours(self) -> None:
        self.assertEqual(self.run_script("--set", "motion", "reduced").returncode, 0)
        (self.root / "config/wille").mkdir(parents=True, exist_ok=True)
        (self.root / "config/wille/monitors.conf").write_text("DP-1|1920x1080@144.00Hz|0x0|1\n")
        paths = [self.run_script("--auto-export").stdout.strip() for _ in range(7)]
        self.assertEqual(len(set(paths)), 7)
        folder = self.root / "config/wille/backups"
        kept = sorted(p.name for p in folder.glob("upgrade-*.tar.gz"))
        self.assertEqual(len(kept), 5)
        import tarfile
        with tarfile.open(paths[-1]) as archive:
            names = archive.getnames()
            self.assertIn("wille.conf", names)
            self.assertIn("monitors.conf", names)
            self.assertIn("motion = reduced", archive.extractfile("wille.conf").read().decode())
        self.assertEqual(oct((Path(paths[-1]).stat().st_mode) & 0o777), "0o600")
        self.assertEqual(self.run_script("--backups").stdout.count("upgrade-"), 0)     # the list of .conf backups is unchanged

    def test_taskbar_settings_default_validate_and_tell_the_shell(self) -> None:
        self.assertEqual(self.run_script("--get", "dock-edge").stdout.strip(), "bottom")
        self.assertEqual(self.run_script("--get", "dock-mode").stdout.strip(), "auto")
        fake = self.root / "bin"
        fake.mkdir()
        qs = fake / "qs"
        calls = self.root / "qs.calls"
        qs.write_text(f'#!/bin/sh\necho "$@" >> {calls}\n')
        qs.chmod(0o755)
        path = f"{fake}:/usr/bin:/bin"
        self.assertEqual(self.run_script("--set", "dock-edge", "left", PATH=path).returncode, 0)
        self.assertEqual(self.run_script("--get", "dock-edge").stdout.strip(), "left")
        self.assertIn("ipc call dock reload", calls.read_text())
        # A value that is not on the list is refused, and the shell is not disturbed.
        calls.unlink()
        refused = self.run_script("--set", "dock-edge", "middle", PATH=path)
        self.assertEqual(refused.returncode, 2)
        self.assertFalse(calls.exists())
        # Other settings do not poke the taskbar; a reset does.
        self.run_script("--set", "sounds", "off", PATH=path)
        self.assertFalse(calls.exists())
        self.run_script("--reset", "dock-edge", PATH=path)
        self.assertIn("ipc call dock reload", calls.read_text())
        self.assertEqual(self.run_script("--get", "dock-edge").stdout.strip(), "bottom")
        # Without qs (the shell is not installed or not running) setting still works.
        self.assertEqual(self.run_script("--set", "dock-mode", "always").returncode, 0)

    def test_a_value_is_stored_read_back_and_logged(self) -> None:
        self.assertEqual(self.run_script("--set", "motion", "reduced").returncode, 0)
        self.assertEqual(self.run_script("--get", "motion").stdout.strip(), "reduced")
        self.assertEqual(self.active(), ["motion = reduced"])
        self.assertIn("motion = reduced", self.log.read_text())

    def test_other_keys_are_kept_when_one_changes(self) -> None:
        self.run_script("--set", "sounds", "off")
        self.run_script("--set", "motion", "reduced")
        self.run_script("--set", "sounds", "on")
        self.assertEqual(sorted(self.active()), ["motion = reduced", "sounds = on"])

    def test_a_value_off_the_list_is_refused_and_nothing_is_written(self) -> None:
        result = self.run_script("--set", "lock-attempts", "7")
        self.assertEqual(result.returncode, 2)
        self.assertIn("not one of", result.stderr)
        self.assertEqual(self.active(), [])
        self.assertEqual(self.run_script("--set", "nope", "1").returncode, 2)
        self.assertEqual(self.run_script("--set", "motion", "reduced; rm -rf ~").returncode, 2)

    def test_a_hand_edited_bad_value_counts_as_unset(self) -> None:
        self.file.parent.mkdir(parents=True)
        self.file.write_text("motion=sideways\nlock-seconds=45\nsounds = off\n")
        self.assertEqual(self.run_script("--get", "motion").stdout.strip(), "full")
        self.assertEqual(self.run_script("--get", "lock-seconds").stdout.strip(), "30")
        self.assertEqual(self.run_script("--get", "sounds").stdout.strip(), "off")
        self.assertEqual(self.run_script("--env").stdout, "")

    def test_the_list_describes_every_setting_for_the_menu(self) -> None:
        self.run_script("--set", "lock-seconds", "60")
        rows = [line.split("\t") for line in self.run_script("--list").stdout.splitlines()]
        self.assertEqual([r[0] for r in rows], ["color-scheme", "color-depth", "screens", "screens-main", "screens-hdr", "screens-vrr", "screens-best", "screens-scale", "night-mode", "dnd-night", "night-from", "night-until", "motion", "cursor", "cursor-name", "cursor-size", "bar-title", "bar-text", "dock-edge", "dock-mode", "terminal-suggest", "shot-dir", "safe-mode", "upgrade-backup", "upgrade-snapshot", "panels", "app-browser", "app-files", "app-terminal", "app-editor", "app-image", "app-video", "app-music", "app-pdf", "keyboard", "bind-browser", "bind-files", "bind-terminal", "bind-dropdown", "bind-settings", "bind-shortcuts", "bind-record", "bind-record-screen", "bind-lock", "bind-notes", "bind-clipboard", "bind-minimize", "bind-restore", "bind-taskbar", "bind-assistant", "bind-assistant-listen", "sounds", "bt-reconnect", "idle-lock", "lock-attempts", "lock-seconds", "ai-enabled", "ai-backend", "ai-model", "ai-endpoint", "ai-actions", "ai-persona", "ai-persona-text", "ai-voice", "ai-mic"])
        for row in rows:
            self.assertEqual(len(row), 7, row)
        by_key = {r[0]: r for r in rows}
        self.assertEqual(by_key["lock-seconds"][4], "60")
        self.assertEqual(by_key["lock-attempts"][5], "3,5,10,0:NEVER")
        self.assertEqual(by_key["motion"][6], "restart")
        self.assertEqual(by_key["keyboard"][4], "us")       # nothing stored: the default

    def test_the_keyboard_goes_through_wille_keyboard(self) -> None:
        # Without Hyprland running the layout is stored and nothing else happens.
        self.assertEqual(self.run_script("--set", "keyboard", "fr").returncode, 0)
        self.assertEqual((self.state / "wille/keyboard-layout").read_text().strip(), "fr")
        self.assertEqual(self.run_script("--get", "keyboard").stdout.strip(), "fr")
        self.assertEqual(self.active(), [])
        self.assertEqual(self.run_script("--set", "keyboard", "de").returncode, 2)

    def test_only_chosen_settings_become_environment(self) -> None:
        self.assertEqual(self.run_script("--env").stdout, "")
        self.run_script("--set", "motion", "reduced")
        self.run_script("--set", "lock-attempts", "0")
        self.run_script("--set", "lock-seconds", "120")
        self.run_script("--set", "sounds", "off")           # read by the sound script, not the environment
        self.assertEqual(self.run_script("--env").stdout.splitlines(),
                         ["WILLE_REDUCED_MOTION=1", "WILLE_LOCKOUT_ATTEMPTS=0", "WILLE_LOCKOUT_SECONDS=120"])

    def test_exec_runs_the_command_with_that_environment(self) -> None:
        self.run_script("--set", "lock-seconds", "15")
        result = self.run_script("--exec", "sh", "-c", 'printf "%s|%s" "$WILLE_LOCKOUT_SECONDS" "${WILLE_LOCKOUT_ATTEMPTS-unset}"')
        self.assertEqual(result.stdout, "15|unset")
        self.assertEqual(self.run_script("--exec").returncode, 2)

    def test_reset_one_or_all(self) -> None:
        self.run_script("--set", "motion", "reduced")
        self.run_script("--set", "sounds", "off")
        self.assertEqual(self.run_script("--reset", "motion").returncode, 0)
        self.assertEqual(self.active(), ["sounds = off"])
        self.assertEqual(self.run_script("--reset").returncode, 0)
        self.assertEqual(self.active(), [])

    # ── the file that survives updates ──
    def test_the_file_lives_in_the_config_folder_and_starts_as_a_commented_template(self) -> None:
        path = self.run_script("--path").stdout.strip()
        self.assertEqual(path, str(self.root / "config/wille/wille.conf"))
        self.assertEqual(self.run_script("--init").returncode, 0)
        text = self.file.read_text()
        self.assertEqual(self.active(), [])                     # nothing is switched on
        for needle in ("never replace it", "# sounds = on", "# motion = full", "# dock-edge = bottom",
                       "# browser = vivaldi", "# file-manager = dolphin", "one of: on = ON, off = OFF"):
            self.assertIn(needle, text)
        self.assertNotIn("# keyboard =", text)                  # the layout has its own file
        self.assertEqual(oct(self.file.stat().st_mode & 0o777), "0o600")

    def test_init_never_replaces_an_existing_file(self) -> None:
        self.file.parent.mkdir(parents=True)
        self.file.write_text("# mine\nsounds = off\nsomething-new = 1\n")
        self.run_script("--init")
        self.run_script("--get", "sounds")
        self.assertEqual(self.file.read_text(), "# mine\nsounds = off\nsomething-new = 1\n")

    def test_choices_from_the_old_state_file_are_brought_over_once(self) -> None:
        self.legacy.parent.mkdir(parents=True)
        self.legacy.write_text("sounds=off\nlock-seconds=60\nmotion=sideways\nbogus=1\nkeyboard=fr\ndock-edge=left\n")
        # The very first read already sees them.
        self.assertEqual(self.run_script("--get", "sounds").stdout.strip(), "off")
        self.assertEqual(self.run_script("--get", "dock-edge").stdout.strip(), "left")
        self.assertEqual(self.active(), ["sounds = off", "lock-seconds = 60", "dock-edge = left"])
        self.assertFalse(self.legacy.exists())
        self.assertTrue(self.legacy.with_name("settings.migrated").exists())
        # A file already in place is not touched by a second old file.
        self.legacy.write_text("sounds=on\n")
        self.assertEqual(self.run_script("--get", "sounds").stdout.strip(), "off")

    def test_hand_edits_comments_and_unknown_keys_survive_a_change_from_the_menu(self) -> None:
        self.file.parent.mkdir(parents=True)
        self.file.write_text("# my notes\n\nfuture-key = 7\nsounds   =   off\n# last words\n")
        self.assertEqual(self.run_script("--get", "sounds").stdout.strip(), "off")
        self.run_script("--set", "sounds", "on")
        self.run_script("--set", "motion", "reduced")
        lines = self.file.read_text().splitlines()
        self.assertEqual(lines[:3], ["# my notes", "", "future-key = 7"])
        self.assertIn("sounds = on", lines)
        self.assertIn("# last words", lines)
        self.assertEqual(lines[-1], "motion = reduced")
        self.assertEqual(sum(1 for l in lines if l.startswith("sounds")), 1)

    def test_the_last_line_wins_and_a_bad_value_counts_as_unset(self) -> None:
        self.file.parent.mkdir(parents=True)
        self.file.write_text("lock-seconds = 15\nlock-seconds = 120\n# lock-seconds = 60\nmotion = sideways\n")
        self.assertEqual(self.run_script("--get", "lock-seconds").stdout.strip(), "120")
        self.assertEqual(self.run_script("--get", "motion").stdout.strip(), "full")

    def test_programs_are_settings_too_but_not_menu_rows(self) -> None:
        self.assertEqual(self.run_script("--get", "browser").stdout.strip(), "vivaldi")
        self.assertEqual(self.run_script("--set", "browser", "firefox --private-window").returncode, 0)
        self.assertEqual(self.run_script("--get", "browser").stdout.strip(), "firefox --private-window")
        self.assertIn("browser = firefox --private-window", self.active())
        self.assertEqual(self.run_script("--set", "file-manager", "").returncode, 2)
        keys = [row.split("\t")[0] for row in self.run_script("--list").stdout.splitlines()]
        self.assertNotIn("browser", keys)
        self.assertEqual(self.run_script("--reset", "browser").returncode, 0)
        self.assertEqual(self.run_script("--get", "browser").stdout.strip(), "vivaldi")

    def test_reset_all_keeps_comments_and_keys_it_does_not_know(self) -> None:
        self.file.parent.mkdir(parents=True)
        self.file.write_text("# keep me\nfuture-key = 7\nsounds = off\nbrowser = firefox\n")
        self.assertEqual(self.run_script("--reset").returncode, 0)
        self.assertEqual(self.file.read_text(), "# keep me\nfuture-key = 7\n")

    def test_the_installer_creates_the_file_but_never_manages_its_folder(self) -> None:
        install = (REPO_ROOT / "install.sh").read_text(encoding="utf-8")
        managed = [l for l in install.splitlines() if l.startswith("readonly MANAGED_DIRS=")][0]
        self.assertNotIn("wille", managed.replace("quickshell", ""))
        self.assertIn('"$CONFIG_HOME/quickshell/wille-settings.sh" --init', install)
        self.assertIn("Kept your settings file", install)

    def test_turning_sounds_off_silences_the_tone(self) -> None:
        bin_dir = self.root / "bin"
        bin_dir.mkdir()
        played = self.root / "played"
        player = bin_dir / "pw-play"
        player.write_text(f'#!/bin/sh\necho "$1" >> "{played}"\n')
        player.chmod(0o755)
        sounds = self.scripts / "sounds"
        sounds.mkdir(parents=True)
        (sounds / "flash.wav").write_bytes(b"RIFF")
        env = {"PATH": f"{bin_dir}:/usr/bin:/bin"}
        play = lambda: self.run_script("flash", script="scripts/wille-sound.sh", **env)
        play()
        self.run_script("--set", "sounds", "off")
        play()
        import time
        time.sleep(0.3)
        self.assertEqual(played.read_text().count("flash.wav"), 1)


if __name__ == "__main__":
    unittest.main()


class ColorDepthTests(unittest.TestCase):
    def test_ten_bits_by_default_and_eight_on_request(self) -> None:
        lua = (REPO_ROOT / "config/hypr/hyprland.lua").read_text(encoding="utf-8")
        self.assertIn('local bitdepth = wille_conf("color-depth") == "8" and 8 or 10', lua)
        self.assertRegex(lua, r"hl\.monitor\(\{[^}]*bitdepth = bitdepth,")
        row = next(line for line in (REPO_ROOT / "config/quickshell/wille-settings.sh").read_text(encoding="utf-8").splitlines()
                   if line.startswith("color-depth|"))
        self.assertTrue(row.endswith("|10|8:8-BIT,10:10-BIT|now"), row)

    def test_the_best_screen_mode_is_a_real_predefined_mode_and_the_file_only_counts_when_manual(self) -> None:
        lua = (REPO_ROOT / "config/hypr/hyprland.lua").read_text(encoding="utf-8")
        self.assertFalse('mode = "highres,highrr"' in lua)      # predefined modes cannot be combined
        self.assertIn('local best_mode = wille_conf("screens-best") == "refresh" and "highrr" or "highres"', lua)
        self.assertIn('local manual = wille_conf("screens") == "manual"', lua)
        self.assertRegex(lua, r"if manual then\s+read_monitor_choices\(\)\s+end")
        self.assertRegex(lua, r'hl\.monitor\(\{\s+output\s+= "",\s+mode\s+= best_mode,')   # screens plugged in later
        rows = {line.split("|")[0]: line.split("|") for line in
                (REPO_ROOT / "config/quickshell/wille-settings.sh").read_text(encoding="utf-8").splitlines()
                if line.startswith(("screens|", "screens-best|", "screens-scale|"))}
        self.assertEqual(rows["screens"][4:], ["best", "best:BEST,manual:MANUAL", "now"])
        self.assertEqual(rows["screens-best"][4], "resolution")
        self.assertEqual(rows["screens-scale"][4], "1")


@unittest.skipUnless(shutil.which("lua5.4") or shutil.which("lua"), "no Lua interpreter")
class MonitorBlockTests(unittest.TestCase):
    """The MONITORS block of hyprland.lua, run on its own with a stand-in for Hyprland."""

    def run_block(self, conf: dict, monitors_conf: str = "") -> list:
        text = (REPO_ROOT / "config/hypr/hyprland.lua").read_text(encoding="utf-8")
        block = text[text.index("-- See https://wiki.hypr.land/Configuring/Basics/Monitors/"):text.index('hl.env("PATH"')]
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            (home / "wille").mkdir()
            (home / "wille/monitors.conf").write_text(monitors_conf, encoding="utf-8")
            table = ", ".join('["%s"] = "%s"' % (k, v) for k, v in conf.items())
            program = (
                f'config_home = "{home}"\n'
                f"local conf = {{ {table} }}\n"
                "function wille_conf(key) return conf[key] end\n"
                "calls = {}\n"
                "hl = { monitor = function(t) calls[#calls + 1] = string.format('%s|%s|%s|%s|%s', t.output, t.mode, "
                "t.position, tostring(t.scale), tostring(t.bitdepth)) end, "
                "workspace_rule = function(t) calls[#calls + 1] = 'ws' .. t.workspace .. '=' .. t.monitor end, "
                "config = function(t) calls[#calls + 1] = 'config:' .. tostring(t.render and t.render.cm_auto_hdr) .. ':' .. tostring(t.misc and t.misc.vrr) end }\n"
                + block + "\nio.write(table.concat(calls, '\\n'))")
            lua = shutil.which("lua5.4") or shutil.which("lua")
            done = subprocess.run([lua, "-e", program], capture_output=True, text=True, timeout=10)
            self.assertEqual(done.returncode, 0, done.stderr)
            return done.stdout.split("\n")

    def test_the_displayport_screen_is_the_main_one_by_default(self) -> None:
        self.assertEqual(self.run_block({}), [
            "DP-1|highres|0x0|1|10", "HDMI-A-1|highres|auto|1|10", "|highres|auto|1|10",
            "config:0:nil", "ws1=DP-1", "ws2=HDMI-A-1"])         # config:0 is auto HDR off

    def test_hdmi_can_be_made_the_main_one(self) -> None:
        lines = self.run_block({"screens-main": "hdmi"})
        self.assertEqual(lines[0], "HDMI-A-1|highres|0x0|1|10")
        self.assertEqual(lines[1], "DP-1|highres|auto|1|10")
        self.assertEqual(lines[-2:], ["ws1=HDMI-A-1", "ws2=DP-1"])

    def test_best_means_scale_and_depth_follow_the_settings(self) -> None:
        lines = self.run_block({"screens-best": "refresh", "screens-scale": "auto", "color-depth": "8"})
        self.assertEqual(lines[0], "DP-1|highrr|0x0|auto|8")
        self.assertEqual(self.run_block({"screens-scale": "$(id)"})[0], "DP-1|highres|0x0|1|10")   # not a scale: 1

    def test_hdr_and_adaptive_sync_follow_the_settings(self) -> None:
        self.assertNotIn("config:0:nil", self.run_block({"screens-hdr": "auto"}))
        self.assertIn("config:nil:1", self.run_block({"screens-hdr": "auto", "screens-vrr": "always"}))
        self.assertIn("config:nil:2", self.run_block({"screens-hdr": "auto", "screens-vrr": "fullscreen"}))
        self.assertNotIn("config:nil:nil", self.run_block({"screens-hdr": "auto", "screens-vrr": "$(id)"}))

    def test_the_file_of_choices_only_counts_when_manual(self) -> None:
        saved = "DP-1|1920x1080@144.00Hz|0x0|1.25\nDP-2|2560x1440@60.00Hz|1920x0|1\n"
        self.assertEqual(self.run_block({}, saved)[0], "DP-1|highres|0x0|1|10")
        manual = self.run_block({"screens": "manual"}, saved)
        self.assertEqual(manual[0], "DP-1|1920x1080@144.00Hz|0x0|1.25|10")
        self.assertIn("DP-2|2560x1440@60.00Hz|1920x0|1|10", manual)


class FullscreenHdrTests(unittest.TestCase):
    def test_auto_hdr_is_off_unless_asked_for(self) -> None:
        lua = (REPO_ROOT / "config/hypr/hyprland.lua").read_text(encoding="utf-8")
        self.assertRegex(lua, r'if wille_conf\("screens-hdr"\) ~= "auto" then\s+hl\.config\(\{ render = \{ cm_auto_hdr = 0 \} \}\)\s+end')
        row = next(line for line in (REPO_ROOT / "config/quickshell/wille-settings.sh").read_text(encoding="utf-8").splitlines()
                   if line.startswith("screens-hdr|"))
        self.assertIn("|off|off:OFF,auto:AUTOMATIC|now", row)


class AdaptiveSyncTests(unittest.TestCase):
    def test_off_by_default_and_the_two_modes_map_to_hyprland_values(self) -> None:
        lua = (REPO_ROOT / "config/hypr/hyprland.lua").read_text(encoding="utf-8")
        self.assertIn("local vrr_modes = { always = 1, fullscreen = 2 }", lua)
        self.assertRegex(lua, r"if vrr_mode then\s+hl\.config\(\{ misc = \{ vrr = vrr_mode \} \}\)\s+end")
        row = next(line for line in (REPO_ROOT / "config/quickshell/wille-settings.sh").read_text(encoding="utf-8").splitlines()
                   if line.startswith("screens-vrr|"))
        self.assertIn("|off|off:OFF,fullscreen:FULLSCREEN,always:ALWAYS|now", row)
