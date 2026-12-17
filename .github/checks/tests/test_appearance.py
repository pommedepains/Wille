"""The color scheme setting: dark mode that applications can detect."""
from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
SETTINGS = REPO_ROOT / "config/quickshell/wille-settings.sh"
APPEARANCE = REPO_ROOT / "config/quickshell/scripts/wille-appearance.sh"


class AppearanceTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="wille-appearance-")
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.calls = self.root / "calls"
        self.theme = self.root / "theme"
        self.theme.write_text("'Adwaita'\n")
        fake = self.bin / "gsettings"
        fake.write_text(
            "#!/bin/sh\n"
            f'echo "$@" >> {self.calls}\n'
            f'[ "$1" = get ] && cat {self.theme}\n'
            f'[ "$1" = set ] && [ "$3" = gtk-theme ] && echo "\'$4\'" > {self.theme}\n'
            "exit 0\n")
        fake.chmod(0o755)
        self.gtk = self.root / "gtk"
        self.env = {"PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.root),
                    "WILLE_SETTINGS_FILE": str(self.root / "wille.conf"),
                    "WILLE_GTK_DIR": str(self.gtk), "XDG_CONFIG_HOME": str(self.root / "config"),
                    "WILLE_STATE_DIR": str(self.root / "state"), "WILLE_NO_RELOAD": "1"}
        # A Waybar folder as the installer leaves it.
        self.bar = self.gtk / "waybar"
        self.bar.mkdir(parents=True)
        for name in ("palette", "palette-dark", "palette-light"):
            (self.bar / f"{name}.css").write_text((REPO_ROOT / "config/waybar" / f"{name}.css").read_text())
        self.kitty = self.gtk / "kitty"
        self.kitty.mkdir()
        for name in ("wille-colors", "wille-colors-dark", "wille-colors-light"):
            (self.kitty / f"{name}.conf").write_text((REPO_ROOT / "config/kitty" / f"{name}.conf").read_text())

    def run_script(self, *args: object) -> subprocess.CompletedProcess[str]:
        return subprocess.run([str(a) for a in args], env=self.env, capture_output=True,
                              text=True, timeout=30)

    def log(self) -> str:
        return self.calls.read_text() if self.calls.exists() else ""

    def state(self) -> str:
        path = self.root / "state" / "appearance"
        return path.read_text().strip() if path.exists() else ""

    def test_light_makes_the_interface_white_for_the_shell_and_waybar(self) -> None:
        done = self.run_script(SETTINGS, "--set", "color-scheme", "light")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.state(), "light")
        self.assertEqual((self.bar / "palette.css").read_text(), (self.bar / "palette-light.css").read_text())

    def test_dark_and_system_keep_the_interface_dark_and_switching_back_restores_it(self) -> None:
        self.run_script(SETTINGS, "--set", "color-scheme", "light")
        for choice in ("dark", "system"):
            self.run_script(SETTINGS, "--set", "color-scheme", "light")
            self.run_script(SETTINGS, "--set", "color-scheme", choice)
            self.assertEqual(self.state(), "dark", choice)
            self.assertEqual((self.bar / "palette.css").read_text(), (self.bar / "palette-dark.css").read_text())

    def test_without_a_deployed_light_palette_only_the_state_is_written(self) -> None:
        (self.bar / "palette-light.css").unlink()
        before = (self.bar / "palette.css").read_text()
        self.run_script(SETTINGS, "--set", "color-scheme", "light")
        self.assertEqual(self.state(), "light")
        self.assertEqual((self.bar / "palette.css").read_text(), before)

    def test_kitty_gets_the_same_colours(self) -> None:
        self.run_script(SETTINGS, "--set", "color-scheme", "light")
        light = (self.kitty / "wille-colors.conf").read_text()
        self.assertEqual(light, (self.kitty / "wille-colors-light.conf").read_text())
        self.assertIn("background            #f2f2f2", light)
        self.run_script(SETTINGS, "--set", "color-scheme", "dark")
        self.assertEqual((self.kitty / "wille-colors.conf").read_text(), (self.kitty / "wille-colors-dark.conf").read_text())

    def test_the_programs_are_told_once_and_only_when_something_changed(self) -> None:
        signals = self.root / "signals"
        (self.bin / "pkill").write_text(f'#!/bin/sh\necho "pkill $@" >> {signals}\n')
        (self.bin / "hyprctl").write_text(f'#!/bin/sh\necho "hyprctl $@" >> {signals}\n')
        for name in ("pkill", "hyprctl"):
            (self.bin / name).chmod(0o755)
        env = {k: v for k, v in self.env.items() if k != "WILLE_NO_RELOAD"}
        env["WILLE_NO_WATCH"] = "1"
        run = lambda: subprocess.run([str(APPEARANCE), "--apply"], env=env, capture_output=True, text=True, timeout=30)
        subprocess.run([str(SETTINGS), "--set", "color-scheme", "light"], env={**env, "WILLE_NO_RELOAD": "1"}, capture_output=True, timeout=30)
        signals.unlink(missing_ok=True)
        (self.bar / "palette.css").write_text((self.bar / "palette-dark.css").read_text())
        (self.kitty / "wille-colors.conf").write_text((self.kitty / "wille-colors-dark.conf").read_text())
        (self.root / "state" / "appearance").write_text("dark\n")
        run()
        first = signals.read_text()
        self.assertIn("pkill -SIGUSR2 -x waybar", first)
        self.assertIn("pkill -SIGUSR1 -x kitty", first)
        self.assertIn("hyprctl reload", first)
        signals.unlink()
        run()                                  # nothing changed: nobody is disturbed
        self.assertFalse(signals.exists())

    def test_hyprland_borders_follow_the_state_file(self) -> None:
        lua = (REPO_ROOT / "config/hypr/hyprland.lua").read_text()
        self.assertIn('wille/appearance", "r"', lua)
        self.assertIn('light_interface and "rgba(0a7d9aff)" or "rgba(1ec8f0ff)"', lua)

    def test_theme_follows_the_state_file_and_the_lock_stays_dark(self) -> None:
        theme = (REPO_ROOT / "config/quickshell/theme/Theme.qml").read_text()
        self.assertIn('wille/appearance"', theme)
        self.assertIn("watchChanges: true", theme)
        self.assertIn('Quickshell.env("WILLE_THEME_DARK_ONLY") !== "1"', theme)
        self.assertIn("WILLE_THEME_DARK_ONLY=1", (REPO_ROOT / "config/quickshell/lock.sh").read_text())
        self.assertIn('@import "palette.css";', (REPO_ROOT / "config/waybar/style.css").read_text())

    def test_the_default_leaves_the_system_alone(self) -> None:
        self.assertEqual(self.run_script(APPEARANCE, "--print").stdout.strip(), "system")
        self.assertEqual(self.run_script(SETTINGS, "--get", "color-scheme").stdout.strip(), "system")

    def test_dark_tells_the_portal_gtk3_and_gtk4(self) -> None:
        done = self.run_script(SETTINGS, "--set", "color-scheme", "dark")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("set org.gnome.desktop.interface color-scheme prefer-dark", self.log())
        self.assertIn("gtk-theme Adwaita-dark", self.log())
        for version in ("gtk-3.0", "gtk-4.0"):
            ini = (self.gtk / version / "settings.ini").read_text()
            self.assertIn("[Settings]", ini)
            self.assertIn("gtk-application-prefer-dark-theme=1", ini)

    def test_light_and_back_to_system(self) -> None:
        self.run_script(SETTINGS, "--set", "color-scheme", "dark")
        self.run_script(SETTINGS, "--set", "color-scheme", "light")
        self.assertIn("color-scheme prefer-light", self.log())
        self.assertIn("gtk-theme Adwaita\n", self.log())
        self.assertIn("gtk-application-prefer-dark-theme=0", (self.gtk / "gtk-3.0/settings.ini").read_text())
        self.run_script(SETTINGS, "--set", "color-scheme", "system")
        self.assertIn("color-scheme default", self.log())
        self.assertNotIn("prefer-dark-theme", (self.gtk / "gtk-3.0/settings.ini").read_text())

    def test_a_theme_you_chose_yourself_is_not_replaced(self) -> None:
        self.theme.write_text("'Nordic'\n")
        self.run_script(SETTINGS, "--set", "color-scheme", "dark")
        self.assertNotIn("set org.gnome.desktop.interface gtk-theme", self.log())
        self.assertIn("color-scheme prefer-dark", self.log())

    def test_other_lines_of_settings_ini_survive(self) -> None:
        ini = self.gtk / "gtk-3.0/settings.ini"
        ini.parent.mkdir(parents=True)
        ini.write_text("[Settings]\ngtk-font-name=Sans 11\ngtk-application-prefer-dark-theme=0\n")
        self.run_script(SETTINGS, "--set", "color-scheme", "dark")
        text = ini.read_text()
        self.assertIn("gtk-font-name=Sans 11", text)
        self.assertEqual(text.count("prefer-dark-theme"), 1)
        self.assertIn("prefer-dark-theme=1", text)

    def test_it_works_without_gsettings_and_refuses_unknown_values(self) -> None:
        (self.bin / "gsettings").unlink()
        self.env["PATH"] = "/usr/bin:/bin"
        self.assertEqual(self.run_script(SETTINGS, "--set", "color-scheme", "dark").returncode, 0)
        self.assertTrue((self.gtk / "gtk-4.0/settings.ini").exists())
        self.assertEqual(self.run_script(SETTINGS, "--set", "color-scheme", "purple").returncode, 2)
        self.assertEqual(self.run_script(APPEARANCE, "--frobnicate").returncode, 2)

    def test_it_is_applied_at_login_and_the_packages_are_listed(self) -> None:
        self.assertIn("wille-appearance.sh", (REPO_ROOT / "config/hypr/hyprland.lua").read_text())
        packages = (REPO_ROOT / "packages/pacman.txt").read_text().split()
        self.assertIn("xdg-desktop-portal-gtk", packages)
        self.assertIn("gnome-themes-extra", packages)


if __name__ == "__main__":
    unittest.main()
