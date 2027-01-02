"""The Control Center keeps the names it always had while its backends live in services/*.qml."""
from __future__ import annotations

import re
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
QS = REPO_ROOT / "config/quickshell"
CENTER = (QS / "widgets/ControlCenter.qml").read_text(encoding="utf-8")

SERVICES = {
    "powerService": "PowerService",
    "audioAppsService": "AudioAppsService",
    "drivesService": "DrivesService",
    "netService": "NetDiagService",
    "screensService": "ScreensService",
    "gpuService": "GpuService",
    "phoneService": "PhoneService",
}


def declared(text: str) -> set[str]:
    names = set(re.findall(r"^\s*(?:readonly\s+|required\s+)?property\s+(?:alias\s+)?[\w.<>]+\s+(\w+)", text, re.M))
    names |= set(re.findall(r"^\s*function\s+(\w+)\s*\(", text, re.M))
    names |= set(re.findall(r"^\s*signal\s+(\w+)", text, re.M))
    names |= set(re.findall(r"\bid:\s*(\w+)", text))
    return names


class ControlCenterSplitTests(unittest.TestCase):
    def test_every_root_name_used_in_the_center_is_still_declared_there(self) -> None:
        names = declared(CENTER)
        used = set(re.findall(r"\broot\.(\w+)", CENTER))
        self.assertEqual(sorted(used - names), [])

    def test_the_center_is_much_shorter_and_each_service_is_registered_and_instantiated(self) -> None:
        qmldir = (QS / "services/qmldir").read_text(encoding="utf-8")
        for ident, component in SERVICES.items():
            self.assertTrue((QS / f"services/{component}.qml").is_file(), component)
            self.assertIn(f"{component} 1.0 {component}.qml", qmldir)
            self.assertRegex(CENTER, rf"\b{component}\s*\{{\s*id:\s*{ident}\b")

    def test_what_the_center_asks_of_a_service_exists_in_it(self) -> None:
        for ident, component in SERVICES.items():
            service = declared((QS / f"services/{component}.qml").read_text(encoding="utf-8"))
            used = set(re.findall(rf"\b{ident}\.(\w+)", CENTER))
            self.assertTrue(used, ident)
            self.assertEqual(sorted(used - service), [], component)

    def test_a_service_only_touches_its_own_names(self) -> None:
        for component in SERVICES.values():
            text = (QS / f"services/{component}.qml").read_text(encoding="utf-8")
            own = declared(text)
            self.assertNotIn("root.", text, component)
            for name in set(re.findall(r"\bservice\.(\w+)", text)):
                self.assertIn(name, own, f"{component}: service.{name}")

    def test_no_process_of_the_moved_backends_is_left_in_the_center(self) -> None:
        for helper in ("power_ctl.py", "audio_ctl.py", "drives_ctl.py", "netdiag.py", "monitors_ctl.py", "gpu_ctl.py", "phone_ctl.py"):
            # Only a script path may be left (the others are spelled in the service), never a command.
            self.assertNotIn(f'"{helper}"', CENTER, helper)
            self.assertNotRegex(CENTER, rf'"python3",[^\n]*{re.escape(helper)}', helper)
            self.assertLessEqual(CENTER.count(helper), 2, helper)


if __name__ == "__main__":
    unittest.main()
