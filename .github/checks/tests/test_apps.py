"""The SUPER menu's application index: .desktop files read the way the specification
says, Exec lines turned into real commands, and launch counts that put your apps first."""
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
APPS = REPO_ROOT / "config/quickshell/apps.py"
DAY = 86400.0


class AppsTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="wille-apps-")
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.user = self.root / "user"
        self.system = self.root / "system"
        self.second = self.root / "second"
        self.bin = self.root / "bin"
        for d in (self.user, self.system, self.second, self.bin):
            (d / "applications" if d != self.bin else d).mkdir(parents=True)
        self.state = self.root / "state"
        self.cache = self.root / "cache"
        self.log = self.root / "log"

    # ── helpers ──
    def desktop(self, base: Path, name: str, body: str) -> Path:
        path = base / "applications" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("[Desktop Entry]\nType=Application\n" + textwrap.dedent(body).strip() + "\n",
                        encoding="utf-8")
        return path

    def tool(self, name: str) -> Path:
        path = self.bin / name
        path.write_text("#!/bin/sh\nexit 0\n")
        path.chmod(path.stat().st_mode | stat.S_IXUSR)
        return path

    def env(self, **extra: str) -> dict[str, str]:
        env = {
            "PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.root),
            "XDG_DATA_HOME": str(self.user), "XDG_DATA_DIRS": f"{self.system}:{self.second}",
            "XDG_STATE_HOME": str(self.state), "XDG_CACHE_HOME": str(self.cache),
            "XDG_CURRENT_DESKTOP": "Hyprland", "LANG": "C", "WILLE_APPS_DRY_RUN": "1",
            "WILLE_LOG_FILE": str(self.log),
        }
        env.update(extra)
        return env

    def run_apps(self, *args: str, **extra: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(APPS), *args], env=self.env(**extra),
                              text=True, capture_output=True, check=False)

    def listing(self, **extra: str) -> dict[str, dict]:
        result = self.run_apps("--list", **extra)
        self.assertEqual(result.returncode, 0, result.stderr)
        return {app["id"]: app for app in json.loads(result.stdout)}

    def command(self, ident: str, **extra: str) -> dict:
        result = self.run_apps("--exec", ident, **extra)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    # ── what is listed ──
    def test_lists_an_application_with_its_fields(self) -> None:
        self.desktop(self.system, "fox.desktop", """
            Name=Fox Browser
            GenericName=Web Browser
            Comment=Browse the web
            Keywords=internet;www;
            Categories=Network;WebBrowser;
            Exec=fox %u
        """)
        app = self.listing()["fox"]
        self.assertEqual(app["name"], "Fox Browser")
        self.assertEqual(app["generic"], "Web Browser")
        self.assertEqual(app["cat"], "net")
        self.assertEqual(app["nameF"], "fox browser")
        self.assertEqual(app["keywordsF"], "internet www")
        self.assertEqual(app["frecency"], 0)

    def test_the_first_directory_wins_and_a_hidden_copy_hides_the_rest(self) -> None:
        self.desktop(self.system, "a.desktop", "Name=System A\nExec=a")
        self.desktop(self.user, "a.desktop", "Name=User A\nExec=a")
        self.desktop(self.system, "b.desktop", "Name=System B\nExec=b")
        self.desktop(self.user, "b.desktop", "Name=User B\nExec=b\nHidden=true")
        apps = self.listing()
        self.assertEqual(apps["a"]["name"], "User A")
        self.assertNotIn("b", apps)

    def test_entries_that_should_not_show_are_left_out(self) -> None:
        self.desktop(self.system, "nodisplay.desktop", "Name=N\nExec=n\nNoDisplay=true")
        self.desktop(self.system, "hidden.desktop", "Name=H\nExec=h\nHidden=true")
        self.desktop(self.system, "onlykde.desktop", "Name=K\nExec=k\nOnlyShowIn=KDE;")
        self.desktop(self.system, "notinhypr.desktop", "Name=X\nExec=x\nNotShowIn=Hyprland;")
        self.desktop(self.system, "onlyhypr.desktop", "Name=Y\nExec=y\nOnlyShowIn=Hyprland;")
        self.desktop(self.system, "tryexec.desktop", "Name=T\nExec=t\nTryExec=no-such-program-here")
        self.desktop(self.system, "noexec.desktop", "Name=E")
        (self.system / "applications/link.desktop").write_text("[Desktop Entry]\nType=Link\nName=L\nExec=l\n")
        self.desktop(self.system, "good.desktop", "Name=Good\nExec=good")
        self.assertEqual(sorted(self.listing()), ["good", "onlyhypr"])

    def test_tryexec_found_on_the_path_keeps_the_entry(self) -> None:
        self.tool("present")
        self.desktop(self.system, "p.desktop", "Name=P\nExec=present\nTryExec=present")
        self.assertIn("p", self.listing())

    def test_ids_come_from_subdirectories_and_other_data_dirs_are_read(self) -> None:
        self.desktop(self.system, "kde/dolphin.desktop", "Name=Dolphin\nExec=dolphin")
        self.desktop(self.second, "extra.desktop", "Name=Extra\nExec=extra")
        self.assertEqual(sorted(self.listing()), ["extra", "kde-dolphin"])

    def test_flatpak_exports_are_included(self) -> None:
        flat = self.root / ".local/share/flatpak/exports/share"
        self.desktop(flat, "org.example.App.desktop", "Name=Flat App\nExec=flatpak run org.example.App")
        self.assertIn("org.example.App", self.listing())

    def test_names_follow_the_language_and_accents_are_folded(self) -> None:
        self.desktop(self.system, "ed.desktop", """
            Name=Text Editor
            Name[fr]=Éditeur de texte
            GenericName[fr_FR]=Édition
        """ + "\nExec=ed")
        french = self.listing(LANG="fr_FR.UTF-8")["ed"]
        self.assertEqual(french["name"], "Éditeur de texte")
        self.assertEqual(french["nameF"], "editeur de texte")
        self.assertEqual(french["genericF"], "edition")
        self.assertEqual(self.listing(LANG="C")["ed"]["name"], "Text Editor")

    def test_category_precedence(self) -> None:
        for ident, cats, expected in (
            ("g", "Game;Utility;", "games"), ("d", "Utility;TextEditor;", "dev"),
            ("m", "AudioVideo;Player;", "media"), ("o", "Office;", "office"),
            ("s", "System;", "sys"), ("z", "Weird;", "other"), ("n", "", "other"),
        ):
            self.desktop(self.system, f"{ident}.desktop", f"Name={ident}\nExec={ident}\nCategories={cats}")
        apps = self.listing()
        for ident, expected in (("g", "games"), ("d", "dev"), ("m", "media"), ("o", "office"),
                                ("s", "sys"), ("z", "other"), ("n", "other")):
            self.assertEqual(apps[ident]["cat"], expected, ident)

    # ── the cache ──
    def test_the_cache_is_rebuilt_when_a_file_changes_or_appears(self) -> None:
        path = self.desktop(self.system, "one.desktop", "Name=One\nExec=one")
        self.assertEqual(list(self.listing()), ["one"])
        self.assertTrue((self.cache / "wille/apps-index.json").is_file())
        self.desktop(self.system, "two.desktop", "Name=Two\nExec=two")
        self.assertEqual(sorted(self.listing()), ["one", "two"])
        path.write_text("[Desktop Entry]\nType=Application\nName=Uno renamed\nExec=one\n")
        self.assertEqual(self.listing()["one"]["name"], "Uno renamed")
        path.unlink()
        self.assertEqual(list(self.listing()), ["two"])

    def test_the_cache_is_rebuilt_when_the_language_changes(self) -> None:
        self.desktop(self.system, "a.desktop", "Name=Hello\nName[fr]=Bonjour\nExec=a")
        self.assertEqual(self.listing(LANG="C")["a"]["name"], "Hello")
        self.assertEqual(self.listing(LANG="fr_FR.UTF-8")["a"]["name"], "Bonjour")

    def test_a_corrupt_cache_is_ignored(self) -> None:
        self.desktop(self.system, "a.desktop", "Name=A\nExec=a")
        self.listing()
        (self.cache / "wille/apps-index.json").write_text("{ not json")
        self.assertEqual(list(self.listing()), ["a"])

    # ── Exec lines ──
    def test_field_codes_are_resolved(self) -> None:
        self.desktop(self.system, "x.desktop", """
            Name=Prog
            Icon=prog-icon
            Exec=prog %F %u --name=%c --open=%k 100%% %i
        """)
        argv = self.command("x")["argv"]
        self.assertEqual(argv[0], "prog")
        self.assertNotIn("%F", argv)
        self.assertNotIn("%u", argv)
        self.assertIn("--name=Prog", argv)
        self.assertIn("100%", argv)
        self.assertEqual(argv[-2:], ["--icon", "prog-icon"])
        self.assertTrue(any(a.startswith("--open=") and a.endswith("x.desktop") for a in argv))

    def test_quotes_and_escapes_in_exec(self) -> None:
        self.desktop(self.system, "q.desktop", r'''
            Name=Q
            Exec=env "A B=1" "/opt/My App/run" --msg="say \"hi\"" plain
        ''')
        self.assertEqual(self.command("q")["argv"],
                         ["env", "A B=1", "/opt/My App/run", '--msg=say "hi"', "plain"])

    def test_terminal_applications_run_in_a_terminal(self) -> None:
        self.tool("kitty")
        self.desktop(self.system, "htop.desktop", "Name=htop\nExec=htop\nTerminal=true")
        self.assertEqual(self.command("htop", TERMINAL="")["argv"], ["kitty", "-e", "htop"])

    def test_the_terminal_variable_comes_first(self) -> None:
        self.tool("kitty")
        self.tool("mine")
        self.desktop(self.system, "htop.desktop", "Name=htop\nExec=htop\nTerminal=true")
        self.assertEqual(self.command("htop", TERMINAL="mine")["argv"], ["mine", "-e", "htop"])

    def test_a_terminal_application_without_a_terminal_is_refused(self) -> None:
        self.desktop(self.system, "htop.desktop", "Name=htop\nExec=htop\nTerminal=true")
        result = self.run_apps("--launch", "htop", PATH=str(self.bin), TERMINAL="")
        self.assertEqual(result.returncode, 1)
        self.assertIn("needs a terminal", result.stderr)

    def test_path_is_used_when_the_directory_exists(self) -> None:
        work = self.root / "work"
        work.mkdir()
        self.desktop(self.system, "w.desktop", f"Name=W\nExec=w\nPath={work}")
        self.desktop(self.system, "gone.desktop", f"Name=G\nExec=g\nPath={self.root}/missing")
        self.assertEqual(self.command("w")["cwd"], str(work))
        self.assertIsNone(self.command("gone")["cwd"])

    def test_an_unknown_id_fails(self) -> None:
        result = self.run_apps("--launch", "nothing-like-it")
        self.assertEqual(result.returncode, 1)
        self.assertIn("no application named", result.stderr)

    # ── launching for real ──
    def test_a_launch_that_stops_at_once_is_logged_as_priority(self) -> None:
        # apps.py looks for wille-log.sh next to itself, so copy it beside a copy of apps.py.
        copy = self.root / "shell"
        copy.mkdir()
        (copy / "apps.py").write_text(APPS.read_text())
        (copy / "wille-log.sh").write_text((REPO_ROOT / "config/quickshell/wille-log.sh").read_text())
        (copy / "wille-log.sh").chmod(0o755)
        failing = self.bin / "failing"
        failing.write_text("#!/bin/sh\nexit 3\n")
        failing.chmod(0o755)
        self.desktop(self.system, "f.desktop", "Name=F\nExec=failing")
        env = self.env(WILLE_APPS_DRY_RUN="")
        result = subprocess.run([sys.executable, str(copy / "apps.py"), "--launch", "f"], env=env,
                                text=True, capture_output=True, check=False)
        self.assertEqual(result.returncode, 1)
        self.assertIn("PRIORITY", self.log.read_text())
        self.assertIn("APPS", self.log.read_text())
        self.assertIn("code 3", self.log.read_text())

    def test_a_missing_program_is_logged(self) -> None:
        copy = self.root / "shell"
        copy.mkdir()
        (copy / "apps.py").write_text(APPS.read_text())
        (copy / "wille-log.sh").write_text((REPO_ROOT / "config/quickshell/wille-log.sh").read_text())
        (copy / "wille-log.sh").chmod(0o755)
        self.desktop(self.system, "m.desktop", "Name=M\nExec=definitely-not-installed")
        result = subprocess.run([sys.executable, str(copy / "apps.py"), "--launch", "m"],
                                env=self.env(WILLE_APPS_DRY_RUN=""), text=True, capture_output=True, check=False)
        self.assertEqual(result.returncode, 1)
        self.assertIn("definitely-not-installed", self.log.read_text())

    def test_a_running_program_is_a_success(self) -> None:
        sleeper = self.bin / "sleeper"
        sleeper.write_text("#!/bin/sh\nsleep 5\n")
        sleeper.chmod(0o755)
        self.desktop(self.system, "s.desktop", "Name=S\nExec=sleeper")
        result = self.run_apps("--launch", "s", WILLE_APPS_DRY_RUN="")
        self.assertEqual(result.returncode, 0, result.stderr)

    # ── launch counts ──
    def test_launching_raises_the_frecency_and_it_fades(self) -> None:
        self.desktop(self.system, "a.desktop", "Name=A\nExec=a")
        self.desktop(self.system, "b.desktop", "Name=B\nExec=b")
        start = 1_700_000_000.0
        self.run_apps("--launch", "a", WILLE_APPS_NOW=str(start))
        self.run_apps("--launch", "a", WILLE_APPS_NOW=str(start))
        self.run_apps("--launch", "b", WILLE_APPS_NOW=str(start))
        now = self.listing(WILLE_APPS_NOW=str(start))
        self.assertAlmostEqual(now["a"]["frecency"], 2.0, places=2)
        self.assertAlmostEqual(now["b"]["frecency"], 1.0, places=2)
        later = self.listing(WILLE_APPS_NOW=str(start + 14 * DAY))
        self.assertAlmostEqual(later["a"]["frecency"], 1.0, places=2)   # one half-life
        gone = self.listing(WILLE_APPS_NOW=str(start + 365 * DAY))
        self.assertLess(gone["a"]["frecency"], 0.001)

    def test_old_counts_are_dropped_on_the_next_launch(self) -> None:
        self.desktop(self.system, "a.desktop", "Name=A\nExec=a")
        self.desktop(self.system, "b.desktop", "Name=B\nExec=b")
        start = 1_700_000_000.0
        self.run_apps("--launch", "a", WILLE_APPS_NOW=str(start))
        self.run_apps("--launch", "b", WILLE_APPS_NOW=str(start + 400 * DAY))
        stored = json.loads((self.state / "wille/app-usage.json").read_text())
        self.assertEqual(list(stored), ["b"])

    def test_a_corrupt_usage_file_does_not_break_the_list_or_a_launch(self) -> None:
        self.desktop(self.system, "a.desktop", "Name=A\nExec=a")
        usage = self.state / "wille/app-usage.json"
        usage.parent.mkdir(parents=True)
        usage.write_text("][ nope")
        self.assertEqual(self.listing()["a"]["frecency"], 0)
        self.assertEqual(self.run_apps("--launch", "a").returncode, 0)
        self.assertEqual(self.listing()["a"]["frecency"], 1)
        usage.write_text(json.dumps({"a": {"score": "many"}, "b": 3, "c": {"score": 2, "t": 5}}))
        self.assertEqual(self.listing()["a"]["frecency"], 0)

    def test_usage_survives_in_listing_order_independent_of_names(self) -> None:
        self.desktop(self.system, "aaa.desktop", "Name=Aaa\nExec=a")
        self.desktop(self.system, "zzz.desktop", "Name=Zzz\nExec=z")
        self.run_apps("--launch", "zzz")
        apps = self.listing()
        self.assertGreater(apps["zzz"]["frecency"], apps["aaa"]["frecency"])
        # --list itself stays alphabetical; the menu does the ranking.
        listed = json.loads(self.run_apps("--list").stdout)
        self.assertEqual([a["id"] for a in listed], ["aaa", "zzz"])

    def test_usage_is_not_recorded_for_an_unknown_application(self) -> None:
        self.run_apps("--launch", "ghost")
        self.assertFalse((self.state / "wille/app-usage.json").exists())

    # ── pinned, hidden, recent ──
    def test_a_fresh_list_has_nothing_pinned_hidden_or_recent(self) -> None:
        self.desktop(self.system, "a.desktop", "Name=A\nExec=a")
        app = self.listing()["a"]
        self.assertEqual((app["pinned"], app["hidden"], app["last"]), (-1, False, 0))

    def test_pinning_keeps_the_order_and_move_swaps_neighbours(self) -> None:
        for name in "abc":
            self.desktop(self.system, f"{name}.desktop", f"Name={name}\nExec={name}")
        for name in "cab":
            self.assertEqual(self.run_apps("--pin", name).returncode, 0)
        self.run_apps("--pin", "c")                       # twice is still once
        pins = {k: v["pinned"] for k, v in self.listing().items()}
        self.assertEqual(pins, {"c": 0, "a": 1, "b": 2})
        self.run_apps("--move", "b", "up")
        self.run_apps("--move", "c", "up")                # already first: nothing happens
        pins = {k: v["pinned"] for k, v in self.listing().items()}
        self.assertEqual(pins, {"c": 0, "b": 1, "a": 2})
        self.run_apps("--move", "c", "down")
        self.assertEqual(self.listing()["c"]["pinned"], 1)
        self.run_apps("--unpin", "b")
        pins = {k: v["pinned"] for k, v in self.listing().items()}
        self.assertEqual(pins, {"c": 0, "a": 1, "b": -1})

    def test_hiding_unpins_and_pinning_shows_again(self) -> None:
        self.desktop(self.system, "a.desktop", "Name=A\nExec=a")
        self.run_apps("--pin", "a")
        self.run_apps("--hide", "a")
        app = self.listing()["a"]
        self.assertEqual((app["hidden"], app["pinned"]), (True, -1))
        self.run_apps("--pin", "a")
        app = self.listing()["a"]
        self.assertEqual((app["hidden"], app["pinned"]), (False, 0))
        self.run_apps("--hide", "a")
        self.run_apps("--unhide", "a")
        self.assertFalse(self.listing()["a"]["hidden"])

    def test_the_last_start_is_listed_and_survives_the_fade(self) -> None:
        self.desktop(self.system, "a.desktop", "Name=A\nExec=a")
        start = 1_700_000_000.0
        self.run_apps("--launch", "a", WILLE_APPS_NOW=str(start))
        self.assertEqual(self.listing(WILLE_APPS_NOW=str(start + 30 * DAY))["a"]["last"], start)

    def test_a_corrupt_menu_file_and_bad_arguments(self) -> None:
        self.desktop(self.system, "a.desktop", "Name=A\nExec=a")
        menu = self.state / "wille/app-menu.json"
        menu.parent.mkdir(parents=True)
        menu.write_text("{ nope")
        self.assertEqual(self.listing()["a"]["pinned"], -1)
        menu.write_text(json.dumps({"pinned": ["a", "a", 3, ""], "hidden": "a"}))
        app = self.listing()["a"]
        self.assertEqual((app["pinned"], app["hidden"]), (0, False))
        self.assertEqual(self.run_apps("--move", "a", "sideways").returncode, 2)
        self.assertEqual(self.run_apps("--pin").returncode, 2)

    # ── command line ──
    def test_bad_usage_exits_with_two(self) -> None:
        self.assertEqual(self.run_apps("--frobnicate").returncode, 2)
        self.assertEqual(self.run_apps("--launch").returncode, 2)

    def test_an_empty_system_lists_nothing(self) -> None:
        result = self.run_apps("--list")
        self.assertEqual(json.loads(result.stdout), [])

    def test_unreadable_files_are_skipped(self) -> None:
        bad = self.system / "applications/bad.desktop"
        bad.write_bytes(b"\xff\xfe\x00 not a desktop file")
        self.desktop(self.system, "ok.desktop", "Name=Ok\nExec=ok")
        self.assertEqual(list(self.listing()), ["ok"])


if __name__ == "__main__":
    unittest.main()
