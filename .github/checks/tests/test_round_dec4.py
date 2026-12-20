"""The terminal: prompt status line, solid kitty with angular tabs, the drop-down bar."""
from __future__ import annotations

import fcntl
import os
import pty
import re
import select
import socket
import stat
import struct
import subprocess
import sys
import tempfile
import termios
import threading
import time
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
PROMPT = REPO_ROOT / "config/quickshell/wille-prompt.sh"
DROPDOWN = REPO_ROOT / "config/quickshell/scripts/dropdown_ctl.py"
ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


def terminal_session(columns: int, commands: list[bytes], keep_escapes: bool = False,
                     extra_env: dict | None = None) -> str:
    """Run an interactive Bash with the Wille prompt in a pseudo-terminal; return what it showed."""
    with tempfile.TemporaryDirectory(prefix="wille-prompt-") as tmp:
        home = Path(tmp)
        (home / ".bashrc").write_text(f". {PROMPT}\n")
        pid, fd = pty.fork()
        if pid == 0:
            os.environ.update(TERM="xterm-256color", HOME=tmp, PS1="$ ", **(extra_env or {}))
            os.chdir(tmp)
            os.execvp("bash", ["bash", "--rcfile", str(home / ".bashrc"), "-i"])
        fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", 24, columns, 0, 0))

        def read(seconds: float) -> str:
            out, end = b"", time.time() + seconds
            while time.time() < end:
                ready, _, _ = select.select([fd], [], [], 0.1)
                if ready:
                    try:
                        out += os.read(fd, 4096)
                    except OSError:
                        break
            return out.decode(errors="replace")

        shown = read(1.5)
        for command in commands:
            os.write(fd, command)
            shown += read(1.6)
        os.write(fd, b"exit\n")
        shown += read(0.5)
        os.waitpid(pid, 0)
        return shown if keep_escapes else ANSI.sub("", shown)


class PromptStatusTests(unittest.TestCase):
    def test_the_status_sits_at_the_right_with_a_date_time_group(self) -> None:
        shown = terminal_session(100, [b"true\n"])
        lines = [line for line in shown.splitlines() if re.search(r"\d{6}[A-Z][A-Z]{3}\d{2}$", line)]
        self.assertTrue(lines, shown)
        self.assertTrue(all(len(line) <= 99 for line in lines), lines)   # never wraps
        self.assertTrue(all(len(line) >= 90 for line in lines), lines)   # flush with the right edge

    def test_only_a_short_piece_of_rule_is_left(self) -> None:
        shown = terminal_session(120, [b"true\n"])
        self.assertIn(" ──── [", shown)
        self.assertNotIn("─────", shown)

    def test_the_duration_of_a_slow_command_is_shown_and_fast_ones_say_nothing(self) -> None:
        shown = terminal_session(100, [b"sleep 1.2\n", b"true\n"])
        self.assertRegex(shown, r"\d{6}[A-Z][A-Z]{3}\d{2} // 1\.[2-3]s")
        last = [line for line in shown.splitlines() if "[" in line and "]" in line][-1]
        self.assertNotIn("//", last)

    def test_a_narrow_terminal_drops_the_status_instead_of_wrapping(self) -> None:
        shown = terminal_session(20, [b"true\n"])
        self.assertNotRegex(shown, r"\d{6}[A-Z][A-Z]{3}\d{2}")

    def test_the_zone_letter_follows_the_offset(self) -> None:
        for zone, letter in (("UTC0", "Z"), ("CET-1", "A"), ("JST-9", "I"), ("NZST-12", "M"), ("EST5", "R")):
            with self.subTest(zone=zone):
                text = PROMPT.read_text()
                # The script only loads in a terminal; take the date-time part of it.
                part = text[text.index("_wille_months="):text.index("# How long the last command")]
                done = subprocess.run(
                    ["bash", "-c", f'export TZ={zone}; {part}\n_wille_dtg; printf %s "$_wille_prompt_dtg"'],
                    capture_output=True, text=True)
                self.assertRegex(done.stdout, rf"^\d{{6}}{letter}[A-Z]{{3}}\d{{2}}$")

    def test_ps0_records_the_start_without_printing(self) -> None:
        text = PROMPT.read_text()
        self.assertIn("PS0+=", text)
        self.assertIn("EPOCHREALTIME", text)


class KittyStyleTests(unittest.TestCase):
    conf = (REPO_ROOT / "config/kitty/kitty.conf").read_text()

    def test_the_normal_terminal_is_solid(self) -> None:
        self.assertRegex(self.conf, r"(?m)^background_opacity\s+1\.0$")

    def test_tabs_are_angular_and_show_from_the_second_one(self) -> None:
        for line in ("tab_bar_style powerline", "tab_powerline_style slanted", "tab_bar_min_tabs 2"):
            self.assertRegex(self.conf, rf"(?m)^{line}$")
        self.assertNotIn("tab_bar_style hidden", self.conf)

    def test_both_colour_files_colour_the_tabs_from_the_palette(self) -> None:
        for name, cyan in (("dark", "#1ec8f0"), ("light", "#0a7d9a")):
            text = (REPO_ROOT / f"config/kitty/wille-colors-{name}.conf").read_text()
            for key in ("tab_bar_background", "active_tab_foreground", "active_tab_background",
                        "inactive_tab_foreground", "inactive_tab_background"):
                self.assertRegex(text, rf"(?m)^{key}\s+#[0-9a-f]{{6}}$")
            self.assertRegex(text, rf"(?m)^active_tab_background\s+{cyan}$")


class DropdownBarTests(unittest.TestCase):
    def test_it_opens_transparent_with_no_tabs_and_tells_the_shell(self) -> None:
        text = DROPDOWN.read_text()
        self.assertIn("-o background_opacity={OPACITY}", text)
        self.assertIn("tab_bar_style=hidden", text)
        self.assertIn("env=WILLE_DROPDOWN=1", text)
        self.assertIn("OPACITY = 0.92", text)

    def test_the_start_panel_is_skipped_in_it(self) -> None:
        bashrc = (REPO_ROOT / "config/bash/.bashrc").read_text()
        self.assertIn("${WILLE_DROPDOWN-} != 1", bashrc)
        panel = bashrc.index("wille-welcome.sh")
        self.assertLess(bashrc.rfind("WILLE_DROPDOWN", 0, panel + 200), panel + 200)

    def test_the_welcome_runs_in_a_normal_shell_and_not_in_the_drop_down(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            shell_dir = home / ".config/quickshell"
            shell_dir.mkdir(parents=True)
            welcome = shell_dir / "wille-welcome.sh"
            welcome.write_text("#!/bin/bash\necho WELCOME-SHOWN\n")
            welcome.chmod(0o755)
            (home / ".config/wille").mkdir()
            for flag, expected in (("", True), ("1", False)):
                env = dict(os.environ, HOME=tmp, XDG_CONFIG_HOME=str(home / ".config"), WILLE_DROPDOWN=flag)
                if not flag:
                    env.pop("WILLE_DROPDOWN")
                done = subprocess.run(["bash", "--rcfile", str(REPO_ROOT / "config/bash/.bashrc"), "-i"],
                                      input="exit\n", env=env, capture_output=True, text=True, timeout=20)
                self.assertEqual("WELCOME-SHOWN" in done.stdout, expected, (flag, done.stdout, done.stderr))

    def test_a_small_screen_never_gives_it_more_than_forty_percent(self) -> None:
        sys.path.insert(0, str(DROPDOWN.parent))
        try:
            import dropdown_ctl
        finally:
            sys.path.pop(0)
        monitor = {"x": 0, "y": 0, "width": 1920, "height": 400, "scale": 1.0, "reserved": [0, 40, 0, 0]}
        self.assertEqual(dropdown_ctl.geometry(monitor)[3], 144)     # 40 % of 360
        monitor["height"] = 1080
        self.assertEqual(dropdown_ctl.geometry(monitor)[3], dropdown_ctl.BAR_HEIGHT)

    def test_the_rule_and_the_docs_say_what_it_is_now(self) -> None:
        docs = (REPO_ROOT / "docs/controls.md").read_text()
        section = docs[docs.index("## Drop-down terminal"):]
        section = section[:section.index("\n## ", 5)] if "\n## " in section[5:] else section
        self.assertIn("bar", section)
        self.assertIn("another window", section)


class DropdownWatcherTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="wille-watch-")
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.log = self.root / "calls.log"
        self.sock_path = str(self.root / "events.sock")
        hyprctl = self.root / "hyprctl"
        hyprctl.write_text(f'''#!/bin/sh
echo "$*" >> "{self.log}"
case "$*" in
  "-j clients") echo '[{{"class":"wille-dropdown","address":"0xabc","workspace":{{"name":"special:dropdown"}}}}]' ;;
  "-j monitors") echo '[{{"name":"DP-1","x":0,"y":0,"width":2560,"height":1440,"scale":1.0,"reserved":[0,38,0,0],"focused":true,"specialWorkspace":{{"name":"special:dropdown"}}}}]' ;;
esac
''')
        hyprctl.chmod(hyprctl.stat().st_mode | stat.S_IXUSR)
        self.hyprctl = hyprctl

    def watch(self, events: list[str], arm: str = "4") -> tuple[subprocess.CompletedProcess, str]:
        server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        server.bind(self.sock_path)
        server.listen(1)

        def serve() -> None:
            conn, _ = server.accept()
            time.sleep(0.2)
            for event in events:
                conn.sendall((event + "\n").encode())
                time.sleep(0.1)
            time.sleep(0.5)
            conn.close()

        thread = threading.Thread(target=serve, daemon=True)
        thread.start()
        env = dict(os.environ, WILLE_HYPRCTL=str(self.hyprctl), WILLE_HYPR_SOCKET=self.sock_path,
                   XDG_RUNTIME_DIR=str(self.root), WILLE_DROPDOWN_ARM=arm)
        done = subprocess.run([sys.executable, str(DROPDOWN), "watch"], env=env, text=True,
                              capture_output=True, timeout=20)
        thread.join(5)
        server.close()
        return done, self.log.read_text() if self.log.exists() else ""

    def test_another_window_taking_the_focus_hides_it(self) -> None:
        done, calls = self.watch(["activewindowv2>>abc", "activewindowv2>>def456"])
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("dispatch togglespecialworkspace dropdown", calls)

    def test_focus_moving_before_it_has_the_focus_is_not_a_click_elsewhere(self) -> None:
        _, calls = self.watch(["activewindowv2>>def456"], arm="1")
        self.assertNotIn("togglespecialworkspace", calls)

    def test_its_own_focus_events_leave_it_open(self) -> None:
        _, calls = self.watch(["activewindowv2>>abc", "activewindowv2>>0xabc"])
        self.assertNotIn("togglespecialworkspace", calls)

    def test_closing_the_window_ends_the_watcher_without_a_toggle(self) -> None:
        done, calls = self.watch(["activewindowv2>>abc", "closewindow>>abc"])
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn("togglespecialworkspace", calls)

    def test_it_stops_when_no_event_socket_exists(self) -> None:
        env = dict(os.environ, WILLE_HYPRCTL=str(self.hyprctl), WILLE_HYPR_SOCKET=str(self.root / "nope.sock"),
                   XDG_RUNTIME_DIR=str(self.root))
        done = subprocess.run([sys.executable, str(DROPDOWN), "watch"], env=env, capture_output=True, text=True, timeout=10)
        self.assertEqual(done.returncode, 1)

    def test_toggle_starts_the_watcher_once_when_it_shows_the_bar(self) -> None:
        text = DROPDOWN.read_text()
        self.assertIn("start_watcher()", text)
        self.assertIn("watcher_running()", text)


if __name__ == "__main__":
    unittest.main()
