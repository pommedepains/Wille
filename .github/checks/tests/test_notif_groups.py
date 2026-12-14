"""Notifications grouped by application: the wiring between the pure module and the two views."""
from __future__ import annotations

import re
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
QS = REPO_ROOT / "config/quickshell"


class NotifGroupsWiringTests(unittest.TestCase):
    def setUp(self) -> None:
        self.daemon = (QS / "widgets/Notifications.qml").read_text()
        self.center = (QS / "widgets/ControlCenter.qml").read_text()
        self.view = (QS / "components/controlcenter/ControlCenterView.qml").read_text()

    def test_both_views_use_the_same_module(self) -> None:
        for source in (self.daemon, self.center):
            self.assertIn('import "../services/NotifGroups.js" as NotifGroups', source)
        self.assertTrue((QS / "services/NotifGroups.js").read_text().startswith(".pragma library"))

    def test_the_history_is_built_from_blocks(self) -> None:
        self.assertIn("NotifGroups.rows(notifications, openGroups)", self.center)
        for key in ('"group:"', '"more:"'):
            self.assertIn(key, self.center)

    def test_clearing_a_block_never_runs_the_actions_of_its_messages(self) -> None:
        body = re.search(r"function dismissApp\(key: string\): void \{(.*?)\n        \}\n", self.daemon, re.S)
        self.assertIsNotNone(body)
        self.assertIn("dismiss()", body.group(1))
        self.assertNotIn("invoke", body.group(1))
        self.assertIn('"dismissApp"', self.center)

    def test_the_list_follows_the_fold_state(self) -> None:
        self.assertIn("onOpenGroupsChanged", self.view)

    def test_popups_fold_a_burst_and_count_what_is_hidden(self) -> None:
        self.assertIn("NotifGroups.collapse(apps, 2)", self.daemon)
        self.assertIn("visible: !folded", self.daemon)
        self.assertIn('" MORE"', self.daemon)
        # A folded card takes no room, and no gap either.
        self.assertIn("c && c.isNotifItem === true && c.height > 0", self.daemon)


class LockScreenInfoTests(unittest.TestCase):
    def setUp(self) -> None:
        self.lock = (QS / "widgets/lockscreen.qml").read_text()

    def test_the_lock_counts_messages_through_the_daemon_and_shows_no_content(self) -> None:
        daemon = (QS / "widgets/Notifications.qml").read_text()
        self.assertIn("function getReceived(): int", daemon)
        self.assertIn("root.received++", daemon)
        self.assertIn('"getReceived"', self.lock)
        # Only the number reaches the lock: it never asks for the history.
        self.assertNotIn("getHistory", self.lock)

    def test_both_faces_of_the_lock_show_the_status(self) -> None:
        for face in ("StandbyView", "PromptView"):
            source = (QS / f"widgets/lockscreen/{face}.qml").read_text()
            self.assertIn("LockStatus {", source, face)
        self.assertEqual(self.lock.count("held: root.heldText"), 2)
        self.assertEqual(self.lock.count("track: root.trackText"), 2)

    def test_media_keys_act_without_waking_the_prompt(self) -> None:
        for key in ("Media Play", "Media Pause", "Media Next", "Media Previous"):
            self.assertIn(f'sequence: "{key}"', self.lock)
        # They sit inside the lock surface, where shortcuts can fire.
        self.assertGreater(self.lock.index('sequence: "Media Play"'), self.lock.index("WlSessionLockSurface"))

    def test_no_fingerprint_code_touches_the_pam_conversation(self) -> None:
        self.assertNotIn("fprint", self.lock.lower())


if __name__ == "__main__":
    unittest.main()
