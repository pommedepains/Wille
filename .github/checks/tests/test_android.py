"""The Android launcher (android/): its logic runs here, its screens are type-checked against stubs,
and its palette and thresholds are held equal to the desktop's. The real APK is built by the
GitHub workflow .github/workflows/android.yml, against the real SDK."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
ANDROID = REPO / "android"
JAVA_SRC = ANDROID / "app/src/main/java/app/wille/launcher"
LOGIC = sorted((JAVA_SRC / "logic").glob("*.java"))
RES = ANDROID / "app/src/main/res"
SHELL = REPO / "config/quickshell"

sys.path.insert(0, str(REPO / ".github/checks"))
import android_stubs  # noqa: E402

HAVE_JAVA = shutil.which("javac") is not None and shutil.which("java") is not None
HAVE_NODE = shutil.which("node") is not None


def run(command: list[str], **kwargs) -> subprocess.CompletedProcess:
    return subprocess.run(command, capture_output=True, text=True, timeout=240, **kwargs)


@unittest.skipUnless(HAVE_JAVA, "needs a JDK")
class LogicRunsHere(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory(prefix="wille-android-")
        cls.out = Path(cls._tmp.name) / "classes"
        cls.out.mkdir()
        sources = [str(p) for p in LOGIC] + [str(p) for p in sorted((ANDROID / "tests").glob("*.java"))]
        cls.compiled = run(["javac", "-Xlint:all", "-d", str(cls.out), *sources])

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()

    def test_the_logic_and_its_tests_compile(self) -> None:
        self.assertEqual(self.compiled.returncode, 0, self.compiled.stderr)
        self.assertNotIn("warning:", self.compiled.stderr)

    def test_the_logic_checks_pass(self) -> None:
        done = run(["java", "-cp", str(self.out), "LogicTests"])
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertRegex(done.stdout, r"\d+ checks, 0 failed")

    def test_logic_uses_no_android_class(self) -> None:
        for path in LOGIC:
            self.assertNotIn("import android.", path.read_text(), f"{path.name} must stay testable without Android")

    @unittest.skipUnless(HAVE_NODE, "needs node")
    def test_the_date_time_group_is_the_one_of_the_desktop(self) -> None:
        instants = [1790876112000, 1799118240000, 1774141800000, 1792195200000, 1711846800000, 1730000000000,
                    1743292800000, 1743296400000, 1761465600000, 1761469200000, 1767225540000]
        js = (SHELL / "widgets/lockscreen/Dtg.js").read_text().replace(".pragma library", "")
        script = ("const D = new Function(%s + '; return {format, weekday, date, pad};')();"
                  "for (const ms of %s) { const d = new Date(ms);"
                  "console.log(D.format(d) + ' ' + D.pad(d.getHours()) + ':' + D.pad(d.getMinutes()) + ' ' + D.weekday(d) + ' ' + D.date(d)); }"
                  % (json.dumps(js), json.dumps(instants)))
        for zone in ("UTC", "Europe/Paris", "America/New_York", "Asia/Kolkata", "Asia/Kathmandu",
                     "America/St_Johns", "Pacific/Auckland", "Asia/Tokyo", "Pacific/Honolulu"):
            expected = run(["node", "-e", script], env={"TZ": zone, "PATH": "/usr/bin:/bin:/usr/local/bin"}).stdout
            java = run(["java", f"-Duser.timezone={zone}", "-cp", str(self.out), "DtgCli", *map(str, instants)])
            self.assertEqual(java.returncode, 0, java.stderr)
            self.assertEqual(java.stdout, expected, f"the group differs in {zone}")


@unittest.skipUnless(HAVE_JAVA, "needs a JDK")
class ScreensTypeCheck(unittest.TestCase):
    def test_the_launcher_compiles_against_the_android_stubs(self) -> None:
        with tempfile.TemporaryDirectory(prefix="wille-stubs-") as tmp:
            root = Path(tmp)
            stubs = android_stubs.generate(root / "stubs")
            (root / "stub-classes").mkdir()
            first = run(["javac", "-proc:none", "-nowarn", "-d", str(root / "stub-classes"), *map(str, stubs)])
            self.assertEqual(first.returncode, 0, "the stubs themselves do not compile:\n" + first.stderr)
            (root / "app").mkdir()
            sources = [str(p) for p in sorted(JAVA_SRC.rglob("*.java"))]
            done = run(["javac", "-proc:none", "-Xlint:all", "-cp", str(root / "stub-classes"), "-d", str(root / "app"), *sources])
            self.assertEqual(done.returncode, 0, done.stderr)

    def test_every_android_class_used_has_a_stub(self) -> None:
        imported = set()
        for path in JAVA_SRC.rglob("*.java"):
            imported.update(re.findall(r"^import (android\.[\w.]+);", path.read_text(), re.M))
        self.assertEqual(sorted(imported - set(android_stubs.STUBS)), [])


class ProjectFiles(unittest.TestCase):
    def test_the_manifest_makes_it_a_home_app(self) -> None:
        text = (ANDROID / "app/src/main/AndroidManifest.xml").read_text()
        root = ET.fromstring(text)
        ns = "{http://schemas.android.com/apk/res/android}"
        activity = root.find("application/activity")
        self.assertIsNotNone(activity)
        self.assertEqual(activity.get(ns + "name"), ".HomeActivity")
        self.assertEqual(activity.get(ns + "exported"), "true")
        self.assertEqual(activity.get(ns + "launchMode"), "singleTask")
        categories = {c.get(ns + "name") for c in activity.iter("category")}
        self.assertIn("android.intent.category.HOME", categories)
        self.assertIn("android.intent.category.DEFAULT", categories)
        # Android 11 hides the other applications unless the manifest asks to see the launchable ones.
        self.assertIn("android.intent.category.LAUNCHER", {c.get(ns + "name") for c in root.find("queries").iter("category")})

    def test_it_asks_for_nothing_it_does_not_use(self) -> None:
        permissions = re.findall(r'uses-permission android:name="([\w.]+)"', (ANDROID / "app/src/main/AndroidManifest.xml").read_text())
        self.assertEqual(permissions, ["android.permission.REQUEST_DELETE_PACKAGES"])   # no network, no storage, no notifications

    def test_the_resources_the_manifest_and_theme_name_exist(self) -> None:
        defined: set[str] = set()
        for path in RES.rglob("*.xml"):
            tree = ET.parse(path)                     # also proves each file is well formed
            kind = path.parent.name.split("-")[0]
            if kind in ("drawable", "mipmap"):
                defined.add(f"@{kind}/{path.stem}")
            for element in tree.getroot():
                if element.tag in ("string", "color", "style") and element.get("name"):
                    defined.add(f"@{element.tag}/{element.get('name')}")
        wanted: set[str] = set()
        for path in [ANDROID / "app/src/main/AndroidManifest.xml", *RES.rglob("*.xml")]:
            wanted.update(re.findall(r'"(@(?:string|color|style|drawable|mipmap)/\w+)"', path.read_text()))
            wanted.update(re.findall(r">(@(?:string|color|style|drawable|mipmap)/\w+)<", path.read_text()))
        self.assertEqual(sorted(wanted - defined), [])

    def test_the_build_files_agree(self) -> None:
        build = (ANDROID / "app/build.gradle").read_text()
        self.assertIn("minSdk 30", build)
        self.assertRegex(build, r"compileSdk 3[5-9]")
        wrapper = (ANDROID / "gradle/wrapper/gradle-wrapper.properties").read_text()
        gradle = tuple(int(n) for n in re.search(r"gradle-(\d+)\.(\d+)", wrapper).groups())
        self.assertGreaterEqual(gradle, (8, 9), "the Android Gradle plugin 8.7 needs Gradle 8.9 or later")
        self.assertIn("com.android.application' version '8.7", (ANDROID / "build.gradle").read_text())
        self.assertTrue((ANDROID / "gradle/wrapper/gradle-wrapper.jar").exists())
        self.assertTrue((ANDROID / "gradlew").stat().st_mode & 0o111, "gradlew must be executable")

    def test_the_workflow_builds_and_keeps_the_apk(self) -> None:
        text = (REPO / ".github/workflows/android.yml").read_text()
        self.assertIn(":app:assembleDebug", text)
        # The executable bit of gradlew does not survive every zip or upload; the workflow must not rely on it.
        self.assertLess(text.index("chmod +x gradlew"), text.index("./gradlew --no-daemon"))
        self.assertIn("upload-artifact", text)
        self.assertIn("LogicTests", text)
        self.assertNotIn("secrets.", text)


class SameLookAsTheDesktop(unittest.TestCase):
    def test_the_palette_is_the_desktops(self) -> None:
        style = (JAVA_SRC / "Style.java").read_text().lower()
        desktop = (SHELL / "widgets/PowerMenu.qml").read_text().lower() + (SHELL / "theme/Theme.qml").read_text().lower()
        for name, hex_color in {"paper": "000000", "ink": "e8e8e8", "muted": "969ca2", "line": "262627", "cyan": "1ec8f0", "orange": "ff8a1f"}.items():
            self.assertIn(f"0xff{hex_color}", style, f"{name} is missing from Style.java")
            self.assertIn(f'"#{hex_color}"', desktop, f"{name} is not a desktop colour any more")
        # Nothing outside black, white, cyan and the alert orange (the greys come with them).
        colours = set(re.findall(r"0xff([0-9a-f]{6})", style))
        self.assertLessEqual(colours, {"000000", "e8e8e8", "969ca2", "262627", "1ec8f0", "ff8a1f", "0a0a0a", "080d14"})

    def test_the_battery_is_read_with_the_waybar_thresholds(self) -> None:
        bar = (REPO / "config/waybar/config.jsonc").read_text()
        warning = int(re.search(r'"warning":\s*(\d+)', bar).group(1))
        critical = int(re.search(r'"critical":\s*(\d+)', bar).group(1))
        java = (JAVA_SRC / "logic/Precedence.java").read_text()
        self.assertIn(f"WARNING = {warning};", java)
        self.assertIn(f"CRITICAL = {critical};", java)

    def test_the_curtain_uses_the_desktop_curve_and_stencil(self) -> None:
        style = (JAVA_SRC / "Style.java").read_text()
        self.assertIn("PathInterpolator(0.76f, 0f, 0.24f, 1f)", style)   # Theme.curveCover
        curtain = (JAVA_SRC / "CurtainView.java").read_text()
        desktop = (SHELL / "components/CurtainSurface.qml").read_text()
        for word in ("BACKUP", "NERV-C3", "SYSTEM-03"):
            self.assertIn(word, curtain)
            self.assertIn(word, desktop)

    def test_the_text_of_the_screens_is_english_capitals(self) -> None:
        for path in JAVA_SRC.glob("*.java"):
            for text in re.findall(r'(?:setText|setHint|Item|show)\(\s*"([^"]+)"', path.read_text()):
                self.assertRegex(text, r"^[A-Z0-9 /\[\]\-.,:%+]+$", f"{path.name}: {text!r}")
                self.assertTrue(text.isascii(), f"{path.name}: {text!r}")


if __name__ == "__main__":
    unittest.main()
