from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np

from bot.airtest_gateway import (
    AirtestGateway,
    GoldColorGateTemplate,
    RelativeOffsetTemplate,
)


class FakeDevice:
    def __init__(self) -> None:
        self.snapshot_calls = 0
        self.screen = object()

    def snapshot(self) -> object:
        self.snapshot_calls += 1
        return self.screen


class FakeTemplate:
    def __init__(self, position: tuple[int, int] | None) -> None:
        self.position = position
        self.screens: list[object] = []

    def match_in(self, screen: object) -> tuple[int, int] | None:
        self.screens.append(screen)
        return self.position


class FakeRegistry:
    def __init__(self, templates: dict[str, FakeTemplate]) -> None:
        self.templates = templates

    def get(self, name: str) -> FakeTemplate:
        return self.templates[name]


class AirtestGatewayTests(unittest.TestCase):
    def test_gold_gate_distinguishes_bright_and_gray_button(self) -> None:
        gold_screen = np.full((100, 100, 3), (50, 150, 200), dtype=np.uint8)
        gray_screen = np.full((100, 100, 3), (120, 120, 120), dtype=np.uint8)
        template = GoldColorGateTemplate(
            FakeTemplate((50, 50)),
            Path("unused.png"),
            (100, 100),
            min_gold_fraction=0.45,
            template_size=(20, 10),
        )

        self.assertEqual((50, 50), template.match_in(gold_screen))
        self.assertIsNone(template.match_in(gray_screen))

    def test_relative_template_clicks_below_stable_anchor(self) -> None:
        anchor = FakeTemplate((100, 200))
        screen = SimpleNamespace(shape=(1000, 2000, 3))
        template = RelativeOffsetTemplate(anchor, (0.0, 0.14))

        position = template.match_in(screen)

        self.assertEqual((100, 340), position)
        self.assertIs(screen, anchor.screens[0])

    def test_candidates_share_one_screenshot_and_keep_priority(self) -> None:
        resource = FakeTemplate(None)
        popup = FakeTemplate((2369, 173))
        registry = FakeRegistry({"resource": resource, "popup": popup})
        gateway = AirtestGateway(SimpleNamespace(), registry)  # type: ignore[arg-type]
        device = FakeDevice()
        gateway._api = object()
        gateway._device = device

        match = gateway.find_first(("resource", "popup"))

        self.assertIsNotNone(match)
        self.assertEqual("popup", match.template_name)
        self.assertEqual(1, device.snapshot_calls)
        self.assertIs(resource.screens[0], popup.screens[0])

    def test_diagnostic_screenshot_does_not_mask_adb_failure(self) -> None:
        with TemporaryDirectory() as temp_dir:
            config = SimpleNamespace(
                logs_dir=Path(temp_dir),
                parallel_match_workers=1,
            )
            gateway = AirtestGateway(config, FakeRegistry({}))  # type: ignore[arg-type]
            gateway._api = SimpleNamespace(
                snapshot=Mock(side_effect=RuntimeError("ADB device not found"))
            )
            gateway._device = object()

            with self.assertLogs("bot.airtest_gateway", level="ERROR"):
                result = gateway.save_diagnostic_screenshot("adb_lost")

        self.assertIsNone(result)


if __name__ == "__main__":
    unittest.main()
