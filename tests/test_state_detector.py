from __future__ import annotations

import unittest
from typing import Dict, Optional, Tuple

from bot.state_detector import StateDetector
from bot.states import BotState


Position = Tuple[int, int]


class FakeGateway:
    def __init__(self, matches: Dict[str, Position]) -> None:
        self.matches = matches

    def find(self, template_name: str) -> Optional[Position]:
        return self.matches.get(template_name)


class StateDetectorTests(unittest.TestCase):
    def test_health_system_has_highest_priority(self) -> None:
        gateway = FakeGateway(
            {
                "health_system_reminder": (100, 200),
                "resource_download_cancel": (30, 40),
                "start_game": (10, 20),
            }
        )

        detection = StateDetector(gateway).detect_once()

        self.assertEqual(BotState.HEALTH_SYSTEM, detection.state)
        self.assertEqual("health_system_reminder", detection.template_name)

    def test_popup_has_priority_over_normal_page(self) -> None:
        gateway = FakeGateway(
            {"start_game": (10, 20), "resource_download_cancel": (30, 40)}
        )

        detection = StateDetector(gateway).detect_once()

        self.assertEqual(BotState.POPUP, detection.state)
        self.assertEqual("resource_download_cancel", detection.template_name)
        self.assertEqual((30, 40), detection.position)

    def test_unknown_when_no_template_matches(self) -> None:
        detection = StateDetector(FakeGateway({})).detect_once()

        self.assertEqual(BotState.UNKNOWN, detection.state)
        self.assertIsNone(detection.template_name)
        self.assertIsNone(detection.position)


if __name__ == "__main__":
    unittest.main()
