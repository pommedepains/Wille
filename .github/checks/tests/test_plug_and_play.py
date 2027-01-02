"""The installer asks one question (or none), finds what the computer needs and sets up the basics."""
from __future__ import annotations

import os
import subprocess
import tempfile
import textwrap
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
INSTALLER = REPO_ROOT / "install.sh"


class PlugAndPlayTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory(prefix="wille-pnp-")
        self.root = Path(self.tempdir.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.calls = self.root / "calls.log"
        self.env = os.environ.copy()
        self.env.update({"HOME": str(self.root / "home"), "XDG_CONFIG_HOME": str(self.root / "config"),
                         "PATH": f"{self.bin}:/usr/bin:/bin", "INSTALLER_UNDER_TEST": str(INSTALLER),
                         "WILLE_SYS_DIR": str(self.root / "no-sys"),
                         "WILLE_BROWSER_NAMES": "vivaldi-stable not-a-browser"})
        (self.root / "home").mkdir()
        self.stub("sudo", 'exec "$@"')
        # the helpers a fresh machine may lack or have: nothing that asks the real system
        for name in ("systemd-detect-virt", "lspci", "xdg-mime", "xdg-settings", "pacman"):
            self.stub(name, "exit 1")

    def tearDown(self) -> None:
        self.tempdir.cleanup()

    def stub(self, name: str, body: str) -> None:
        path = self.bin / name
        path.write_text("#!/bin/sh\n" + textwrap.dedent(body) + "\n", encoding="utf-8")
        path.chmod(0o755)

    def run_installer(self, body: str, stdin: str = "", **extra: str) -> subprocess.CompletedProcess[str]:
        env = dict(self.env, **extra)
        script = ('source "$INSTALLER_UNDER_TEST"\n'
                  f'mkdir -p "$CLONE_DIR/packages" && cp "{REPO_ROOT}/packages/apps.txt" "$CLONE_DIR/packages/"\n'
                  + textwrap.dedent(body) + '\nrm -rf "$CLONE_DIR"\n')
        return subprocess.run(["/usr/bin/bash", "-c", script], env=env, cwd=self.root, text=True,
                              capture_output=True, input=stdin, timeout=60)

    def logged(self) -> str:
        return self.calls.read_text(encoding="utf-8") if self.calls.exists() else ""

    # ── the questions ──
    def test_yes_answers_every_question_with_its_default_without_reading_anything(self) -> None:
        done = self.run_installer('ASSUME_YES=true\nask_yn "A?" y && echo A=yes\nask_yn "B?" n || echo B=no', stdin="")
        self.assertIn("A=yes", done.stdout)
        self.assertIn("B=no", done.stdout)

    def test_the_first_question_takes_the_recommended_choices_for_all_the_others(self) -> None:
        done = self.run_installer("collect_choices\necho \"apps=$INSTALL_APPS gpu=$INSTALL_GPU sddm=$INSTALL_SDDM_THEME defaults=$TAKE_DEFAULTS vm=$VM_GL_TWEAKS\"", stdin="y\n")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("apps=true gpu=true sddm=true defaults=true vm=false", done.stdout)
        self.assertNotIn("recommended choices (you can", done.stdout)      # the one question went to the terminal, not to the log

    def test_answering_no_to_the_first_question_asks_item_by_item(self) -> None:
        done = self.run_installer("collect_choices\necho \"apps=$INSTALL_APPS defaults=$TAKE_DEFAULTS\"",
                                  stdin="n\n" + "y\n" * 4 + "n\n" + "y\n" * 20)
        self.assertIn("defaults=false", done.stdout)
        self.assertIn("apps=false", done.stdout)       # the fourth answer was the applications

    def test_a_virtual_machine_is_detected_and_not_asked_about(self) -> None:
        self.stub("systemd-detect-virt", 'case "$*" in *--vm*) exit 0;; *) echo oracle;; esac')
        done = self.run_installer("collect_choices\necho vm=$VM_GL_TWEAKS", stdin="y\n")
        self.assertIn("vm=true", done.stdout)
        self.assertIn("virtual machine", done.stdout)
        self.assertNotIn("VirtualBox or limited GPU?", done.stdout)

    # ── everyday applications ──
    def test_the_applications_come_with_a_browser_only_when_there_is_none(self) -> None:
        self.stub("pacman", f'echo "pacman $*" >> "{self.calls}"')
        done = self.run_installer("INSTALL_APPS=true\ninstall_apps")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("firefox loupe papers file-roller gvfs", self.logged())
        self.calls.unlink()
        self.stub("vivaldi-stable", "exit 0")
        done = self.run_installer("INSTALL_APPS=true\ninstall_apps")
        self.assertIn("already there", done.stdout)
        self.assertIn("loupe papers file-roller gvfs", self.logged())
        self.assertNotIn("firefox", self.logged())

    def test_a_default_browser_also_counts_and_declining_installs_nothing(self) -> None:
        self.stub("xdg-settings", 'echo some-browser.desktop')
        self.stub("pacman", f'echo "pacman $*" >> "{self.calls}"')
        self.run_installer("INSTALL_APPS=true\ninstall_apps")
        self.assertNotIn("firefox", self.logged())
        self.calls.unlink(missing_ok=True)
        self.run_installer("INSTALL_APPS=false\ninstall_apps")
        self.assertEqual(self.logged(), "")

    def test_a_failing_application_costs_only_a_warning(self) -> None:
        self.stub("pacman", "exit 1")
        done = self.run_installer("INSTALL_APPS=true\ninstall_apps\necho still-here")
        self.assertIn("still-here", done.stdout)
        self.assertIn("works without them", done.stdout + done.stderr)

    def test_files_open_with_installed_applications_and_choices_already_made_are_kept(self) -> None:
        apps = self.root / "apps"
        apps.mkdir()
        for name in ("org.gnome.Loupe.desktop", "org.gnome.Papers.desktop", "firefox.desktop"):
            (apps / name).write_text("[Desktop Entry]\n", encoding="utf-8")
        self.stub("xdg-mime", f'''
            if [ "$1" = query ]; then [ "$3" = application/pdf ] && echo my-own.desktop; exit 0; fi
            echo "mime $*" >> "{self.calls}"''')
        self.stub("xdg-settings", f'''
            if [ "$1" = get ]; then exit 0; fi
            echo "settings $*" >> "{self.calls}"''')
        done = self.run_installer("INSTALL_APPS=true\nseed_default_apps", WILLE_APPS_DIR=str(apps))
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        log = self.logged()
        self.assertIn("mime default org.gnome.Loupe.desktop image/png", log)
        self.assertNotIn("application/pdf", log)                    # the user's own choice
        self.assertNotIn("Nautilus", log)                           # not installed
        self.assertIn("settings set default-web-browser firefox.desktop", log)

    # ── graphics ──
    def lspci(self, *ids: str) -> None:
        lines = "\\n".join(f"00:02.0 VGA compatible controller [0300]: Somebody [{i}] (rev 01)" for i in ids)
        self.stub("lspci", f'printf "{lines}\\n"')

    def test_the_makers_of_the_graphics_chips_are_read_from_lspci(self) -> None:
        self.lspci("8086:9a49", "10de:2560")
        done = self.run_installer("gpu_vendors")
        self.assertEqual(done.stdout.split(), ["intel", "nvidia"])

    def test_amd_and_intel_get_the_mesa_parts_that_exist_and_nothing_else(self) -> None:
        self.lspci("1002:73bf")
        self.stub("pacman", f'''
            if [ "$1" = -Si ]; then case "$2" in mesa|vulkan-radeon|mesa-vdpau) exit 0;; *) exit 1;; esac; fi
            echo "pacman $*" >> "{self.calls}"''')
        done = self.run_installer("INSTALL_GPU=true\nVM_GL_TWEAKS=false\ninstall_gpu_drivers")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("pacman -S --needed --noconfirm mesa vulkan-radeon mesa-vdpau", self.logged())
        self.assertNotIn("libva-mesa-driver", self.logged())

    def test_nothing_is_installed_in_a_virtual_machine_or_when_declined(self) -> None:
        self.lspci("1002:73bf")
        self.stub("pacman", f'echo "pacman $*" >> "{self.calls}"')
        self.run_installer("INSTALL_GPU=true\nVM_GL_TWEAKS=true\ninstall_gpu_drivers")
        self.run_installer("INSTALL_GPU=false\nVM_GL_TWEAKS=false\ninstall_gpu_drivers")
        self.assertEqual(self.logged(), "")

    def nvidia_run(self, *, defaults: bool, stdin: str = "", pkgbase: str = "linux") -> subprocess.CompletedProcess[str]:
        self.lspci("10de:2560")
        modules = self.root / "modules"
        (modules / "6.1.0-test").mkdir(parents=True, exist_ok=True)
        (modules / "6.1.0-test/pkgbase").write_text(pkgbase + "\n", encoding="utf-8")
        self.stub("uname", "echo 6.1.0-test")
        self.stub("pacman", f'''
            case "$1" in -Si) exit 0;; -Qq) exit 1;; esac
            echo "pacman $*" >> "{self.calls}"''')
        # the installer reads the kernel package name from /usr/lib/modules: point it at the test copy
        script = f"""
            INSTALL_GPU=true; VM_GL_TWEAKS=false; TAKE_DEFAULTS={'true' if defaults else 'false'}
            cat() {{ if [ "$1" = /usr/lib/modules/6.1.0-test/pkgbase ]; then command cat "{modules}/6.1.0-test/pkgbase"; else command cat "$@"; fi; }}
            install_gpu_drivers
            echo reboot=$NEEDS_REBOOT"""
        return self.run_installer(script, stdin=stdin, WILLE_MODPROBE_DIR=str(self.root / "modprobe"))

    def test_the_nvidia_driver_is_never_installed_by_the_recommended_choices(self) -> None:
        done = self.nvidia_run(defaults=True)
        self.assertEqual(self.logged(), "")
        self.assertIn("Not installed by default", done.stdout + done.stderr)

    def test_the_nvidia_driver_is_installed_when_asked_and_modeset_is_written(self) -> None:
        (self.root / "modprobe").mkdir()
        done = self.nvidia_run(defaults=False, stdin="y\n")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("nvidia-open nvidia-utils libva-nvidia-driver", self.logged())
        self.assertIn("nvidia_drm modeset=1", (self.root / "modprobe/wille-nvidia.conf").read_text(encoding="utf-8"))
        self.assertIn("reboot=true", done.stdout)

    def test_another_kernel_gets_the_dkms_driver_and_its_headers(self) -> None:
        (self.root / "modprobe").mkdir()
        self.nvidia_run(defaults=False, stdin="y\n", pkgbase="linux-zen")
        self.assertIn("nvidia-open-dkms linux-zen-headers nvidia-utils libva-nvidia-driver", self.logged())

    def test_the_driver_already_there_is_left_alone(self) -> None:
        (self.root / "no-sys/module/nvidia").mkdir(parents=True)
        self.lspci("10de:2560")
        self.stub("pacman", f'echo "pacman $*" >> "{self.calls}"')
        done = self.run_installer("INSTALL_GPU=true\nVM_GL_TWEAKS=false\ninstall_gpu_drivers", stdin="y\n")
        self.assertIn("already installed", done.stdout)
        self.assertEqual(self.logged(), "")


if __name__ == "__main__":
    unittest.main()
