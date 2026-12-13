"""The update check compares the installed commit with the repository and changes nothing."""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
GIT_ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@t", "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null"}


class UpdateCheckTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="wille-update-")
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.scripts = self.root / "config/quickshell"
        self.scripts.mkdir(parents=True)
        for name in ("wille-update.sh", "wille-log.sh"):
            shutil.copy(REPO_ROOT / "config/quickshell" / name, self.scripts / name)
        self.work = self.root / "work"
        self.origin = self.root / "origin.git"
        self.git("init", "-q", "--bare", "-b", "main", str(self.origin), cwd=self.root)
        self.git("clone", "-q", str(self.origin), str(self.work), cwd=self.root)
        self.git("checkout", "-q", "-b", "main", cwd=self.work)

    def git(self, *args: str, cwd: Path | None = None) -> str:
        env = {**os.environ, **GIT_ENV}
        return subprocess.run(["git", *args], cwd=cwd or self.work, env=env, text=True,
                              capture_output=True, check=True).stdout.strip()

    def commit(self, name: str, message: str) -> str:
        (self.work / name).write_text(message, encoding="utf-8")
        self.git("add", name)
        self.git("commit", "-qm", message)
        self.git("push", "-q", "origin", "main")
        return self.git("rev-parse", "HEAD")

    def record(self, commit: str, repo: str | None = None, dirty: str = "no") -> None:
        state = self.root / "state/wille"
        state.mkdir(parents=True, exist_ok=True)
        (state / "installed-version").write_text(
            f"commit={commit}\nrepo={repo or self.origin}\nbranch=main\ndirty={dirty}\ndate=2026-10-01T10:00:00+02:00\n",
            encoding="utf-8")

    def run_script(self, *args: str, **env_extra: str) -> subprocess.CompletedProcess:
        env = {"PATH": os.environ["PATH"], "HOME": str(self.root), "XDG_STATE_HOME": str(self.root / "state"),
               "XDG_CACHE_HOME": str(self.root / "cache"), "WILLE_UPDATE_TIMEOUT": "10", **GIT_ENV}
        env.update(env_extra)
        return subprocess.run(["bash", str(self.scripts / "wille-update.sh"), *(args or ("--check",))],
                              env=env, text=True, capture_output=True, check=False)

    def log(self) -> str:
        f = self.root / "state/wille/logbook.log"
        return f.read_text(encoding="utf-8") if f.exists() else ""

    def test_up_to_date(self) -> None:
        head = self.commit("a", "first")
        self.record(head)
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("UP TO DATE", result.stdout)
        self.assertIn("up to date", self.log())

    def test_an_update_lists_what_changed(self) -> None:
        first = self.commit("a", "first")
        self.commit("b", "add the logbook")
        self.commit("c", "fix the lock")
        self.record(first)
        result = self.run_script()
        self.assertEqual(result.returncode, 10, result.stdout + result.stderr)
        self.assertIn("UPDATE AVAILABLE", result.stdout)
        self.assertIn("(2 commits)", result.stdout)
        self.assertIn("add the logbook", result.stdout)
        self.assertIn("fix the lock", result.stdout)
        self.assertIn("PRIORITY", self.log())
        self.assertIn("./install.sh", result.stdout)

    def test_an_installed_commit_newer_than_the_repository_is_reported_as_different(self) -> None:
        first = self.commit("a", "first")
        second = self.commit("b", "second")
        self.git("push", "-q", "-f", "origin", f"{first}:refs/heads/main")
        self.record(second)
        result = self.run_script()
        self.assertEqual(result.returncode, 10, result.stdout + result.stderr)
        self.assertIn("DIFFERENT FROM THE REPOSITORY", result.stdout)

    def test_an_unknown_installed_version_is_reported(self) -> None:
        self.commit("a", "first")
        self.record("unknown")
        result = self.run_script()
        self.assertEqual(result.returncode, 4)
        self.assertIn("INSTALLED VERSION UNKNOWN", result.stdout)

    def test_an_installed_commit_missing_from_the_history_still_names_the_latest(self) -> None:
        self.commit("a", "first")
        self.commit("b", "second")
        self.record("0123456789abcdef0123456789abcdef01234567")
        result = self.run_script()
        self.assertEqual(result.returncode, 10)
        self.assertIn("cannot be listed", result.stdout)
        self.assertIn("second", result.stdout)

    def test_an_unreachable_repository_is_exit_3_and_changes_nothing(self) -> None:
        self.record("0123456789abcdef0123456789abcdef01234567", repo=str(self.root / "nowhere.git"))
        result = self.run_script()
        self.assertEqual(result.returncode, 3)
        self.assertIn("CANNOT REACH", result.stdout)
        self.assertIn("cannot reach", self.log())

    def test_a_local_edit_at_install_time_is_mentioned(self) -> None:
        head = self.commit("a", "first")
        self.record(head, dirty="yes")
        self.assertIn("local changes", self.run_script().stdout)

    def test_version_prints_what_was_recorded(self) -> None:
        head = self.commit("a", "first")
        self.record(head)
        out = self.run_script("--version").stdout
        self.assertIn(head, out)
        self.assertIn("branch main", out)

    def test_version_without_a_record(self) -> None:
        result = self.run_script("--version")
        self.assertEqual(result.returncode, 4)

    def test_the_check_never_installs_or_restarts_anything(self) -> None:
        text = (REPO_ROOT / "config/quickshell/wille-update.sh").read_text(encoding="utf-8")
        for forbidden in ("pacman", "sudo", "systemctl", "install.sh --", "rm -rf", "pkill"):
            self.assertNotIn(forbidden, text)


if __name__ == "__main__":
    unittest.main()
