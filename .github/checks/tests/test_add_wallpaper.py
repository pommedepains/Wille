"""Adding wallpapers from files: strict about what is a picture, never overwrites."""
from __future__ import annotations

import shutil
import stat
import subprocess
import tempfile
import unittest
import zlib
import struct
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]


def tiny_png(shade: int = 0) -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)
    raw = b"\x00" + bytes([shade, shade, shade])
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


class AddWallpaperTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="wille-addwall-")
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.scripts = self.root / "config/quickshell"
        self.scripts.mkdir(parents=True)
        for name in ("add-wallpaper.sh", "wille-log.sh"):
            shutil.copy(REPO_ROOT / "config/quickshell" / name, self.scripts / name)
        self.dest = self.root / "Pictures/wallpapers"
        self.src = self.root / "src"
        self.src.mkdir()
        self.bin = self.root / "bin"
        self.bin.mkdir()

    def make(self, name: str, data: bytes) -> Path:
        path = self.src / name
        path.write_bytes(data)
        return path

    def run_script(self, *args: str, path: str | None = None) -> subprocess.CompletedProcess:
        env = {"PATH": path or f"{self.bin}:/usr/bin:/bin", "HOME": str(self.root),
               "WILLE_WALLPAPER_DIR": str(self.dest), "XDG_STATE_HOME": str(self.root / "state")}
        return subprocess.run(["bash", str(self.scripts / "add-wallpaper.sh"), *args],
                              env=env, text=True, capture_output=True, check=False)

    def test_a_picture_is_copied_and_named(self) -> None:
        png = self.make("dawn.png", tiny_png())
        result = self.run_script(str(png))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.split(), ["dawn.png"])
        self.assertEqual((self.dest / "dawn.png").read_bytes(), png.read_bytes())
        self.assertEqual((self.dest / "dawn.png").stat().st_mode & 0o777, 0o644)
        self.assertEqual(list(self.dest.glob(".add-wallpaper.*")), [])

    def test_the_addition_is_written_to_the_logbook(self) -> None:
        self.run_script(str(self.make("dawn.png", tiny_png())))
        log = (self.root / "state/wille/logbook.log").read_text(encoding="utf-8")
        self.assertIn("WALLPAPER added dawn.png", log)

    def test_names_are_cleaned_and_extensions_lowered(self) -> None:
        result = self.run_script(str(self.make("..My Pic;$(x).PNG", tiny_png())))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "My Pic___x_.png")

    def test_other_files_are_refused_with_a_reason(self) -> None:
        text = self.make("fake.png", b"not a picture at all")
        gif = self.make("anim.gif", b"GIF89a")
        empty = self.make("empty.png", b"")
        result = self.run_script(str(text), str(gif), str(empty), str(self.src / "missing.png"))
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "")
        for reason in ("not a JPEG, PNG or WebP", "not a file", "the content is not"):
            self.assertIn(reason, result.stderr)
        self.assertFalse(self.dest.exists() and any(self.dest.iterdir()))

    def test_good_files_are_added_even_when_others_fail(self) -> None:
        result = self.run_script(str(self.make("a.gif", b"GIF89a")), str(self.make("b.png", tiny_png())))
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.split(), ["b.png"])

    def test_a_different_picture_with_the_same_name_is_never_overwritten(self) -> None:
        first = self.make("sea.png", tiny_png(10))
        self.run_script(str(first))
        other = self.root / "other"
        other.mkdir()
        (other / "sea.png").write_bytes(tiny_png(200))
        result = self.run_script(str(other / "sea.png"))
        self.assertEqual(result.stdout.strip(), "sea-1.png")
        self.assertEqual((self.dest / "sea.png").read_bytes(), tiny_png(10))
        self.assertEqual((self.dest / "sea-1.png").read_bytes(), tiny_png(200))

    def test_the_same_picture_again_is_not_duplicated(self) -> None:
        png = self.make("sea.png", tiny_png())
        self.run_script(str(png))
        result = self.run_script(str(png))
        self.assertEqual(result.stdout.strip(), "sea.png")
        self.assertEqual([p.name for p in self.dest.iterdir()], ["sea.png"])

    def test_file_urls_are_decoded(self) -> None:
        png = self.make("blue sky.png", tiny_png())
        result = self.run_script("file://" + str(png).replace(" ", "%20"))
        self.assertEqual(result.stdout.strip(), "blue sky.png")

    def test_choose_uses_the_available_chooser(self) -> None:
        png = self.make("pick.png", tiny_png())
        kdialog = self.bin / "kdialog"
        kdialog.write_text(f"#!/bin/sh\necho '{png}'\n", encoding="utf-8")
        kdialog.chmod(kdialog.stat().st_mode | stat.S_IXUSR)
        result = self.run_script("--choose")
        self.assertEqual(result.stdout.split(), ["pick.png"])

    def test_choose_without_any_chooser_says_so(self) -> None:
        result = self.run_script("--choose", path="/usr/bin:/bin")
        if shutil.which("yazi") or shutil.which("kdialog") or shutil.which("zenity"):
            self.skipTest("a chooser is installed here")
        self.assertIn("no file chooser found", result.stderr)

    def test_no_arguments_print_usage(self) -> None:
        self.assertEqual(self.run_script().returncode, 2)


if __name__ == "__main__":
    unittest.main()
