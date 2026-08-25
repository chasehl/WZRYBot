from __future__ import annotations

import unittest
from dataclasses import dataclass
from typing import Iterable, Optional, Sequence

from bot.airtest_gateway import Match
from bot.overlay_resolver import HealthSystemDetected, OverlayResolver


@dataclass
class FakeConfig:
    action_timeout: float = 10.0
    max_overlay_actions: int = 30
    max_recovery_attempts: int = 3
    poll_interval: float = 0.01


class FakeGateway:
    def __init__(
        self,
        waits: Sequence[str],
        find_positions: Sequence[Optional[tuple[int, int]]] = (),
    ) -> None:
        self.config = FakeConfig()
        self.waits = list(waits)
        self.find_positions = list(find_positions)
        self.clicked: list[str] = []
        self.waited_gone: list[str] = []
        self.wait_candidates: list[tuple[str, ...]] = []

    def has_template(self, template_name: str) -> bool:
        del template_name
        return True

    def wait_for_any(
        self,
        template_names: Iterable[str],
        timeout: float,
        poll_interval: Optional[float] = None,
    ) -> Match:
        del timeout, poll_interval
        candidates = tuple(template_names)
        self.wait_candidates.append(candidates)
        name = self.waits.pop(0)
        self.test_case.assertIn(name, candidates)
        return Match(name, (100, 200))

    def find_first(self, template_names: Iterable[str]) -> Optional[Match]:
        del template_names
        return None

    def find(self, template_name: str) -> Optional[tuple[int, int]]:
        del template_name
        if self.find_positions:
            return self.find_positions.pop(0)
        return None

    def click_match(self, match: Match) -> None:
        self.clicked.append(match.template_name)

    def wait_until_gone(
        self,
        template_name: str,
        timeout: float,
        poll_interval: Optional[float] = None,
    ) -> None:
        del timeout, poll_interval
        self.waited_gone.append(template_name)

    def save_diagnostic_screenshot(self, reason: str) -> str:
        return f"{reason}.png"

    def available_templates(self, template_names: Iterable[str]) -> tuple[str, ...]:
        return tuple(template_names)

    def pause(self, seconds: float) -> None:
        del seconds


class OverlayResolverTests(unittest.TestCase):
    def test_health_system_preempts_overlays_and_business_target(self) -> None:
        gateway = FakeGateway(("health_system_reminder",))
        gateway.test_case = self
        resolver = OverlayResolver(gateway)  # type: ignore[arg-type]

        with self.assertRaises(HealthSystemDetected):
            resolver.wait_for_target(("battle",), timeout=10.0)

        self.assertEqual([], gateway.clicked)
        self.assertEqual(
            "health_system_reminder",
            gateway.wait_candidates[0][0],
        )

    def test_handles_unbounded_order_until_business_target_appears(self) -> None:
        gateway = FakeGateway(
            (
                "resource_download_cancel",
                "guide_next",
                "guide_next",
                "acknowledge",
                "new_account_gift_page",
                "new_account_back",
                "popup_close_event",
                "popup_close",
                "lobby_screen_continue",
                "lobby_click_continue",
                "battle",
            )
        )
        gateway.test_case = self
        resolver = OverlayResolver(gateway)  # type: ignore[arg-type]

        match = resolver.wait_for_target(("battle",), timeout=10.0)

        self.assertEqual("battle", match.template_name)
        self.assertEqual(
            [
                "resource_download_cancel",
                "guide_next",
                "guide_next",
                "acknowledge",
                "new_account_back",
                "popup_close_event",
                "popup_close",
                "lobby_screen_continue",
                "lobby_click_continue",
            ],
            gateway.clicked,
        )
        self.assertEqual(
            [],
            gateway.waited_gone,
        )
        self.assertEqual([], gateway.waits)

    def test_unknown_login_pages_return_immediately_before_battle(self) -> None:
        gateway = FakeGateway(("new_account_back", "battle"))
        gateway.test_case = self
        resolver = OverlayResolver(gateway)  # type: ignore[arg-type]

        match = resolver.wait_for_target(
            ("battle",),
            timeout=10.0,
            allow_back_fallback=True,
        )

        self.assertEqual("battle", match.template_name)
        self.assertEqual(["new_account_back"], gateway.clicked)

    def test_retries_close_when_first_click_is_ignored(self) -> None:
        gateway = FakeGateway(
            ("popup_close", "battle"),
            find_positions=((2368, 173), None),
        )
        gateway.test_case = self
        resolver = OverlayResolver(gateway)  # type: ignore[arg-type]

        match = resolver.wait_for_target(("battle",), timeout=10.0)

        self.assertEqual("battle", match.template_name)
        self.assertEqual(["popup_close", "popup_close"], gateway.clicked)
        self.assertEqual([], gateway.find_positions)

    def test_generic_close_is_enabled_only_in_safe_lobby_stage(self) -> None:
        gateway = FakeGateway(("popup_close_generic", "battle"))
        gateway.test_case = self
        resolver = OverlayResolver(gateway)  # type: ignore[arg-type]

        match = resolver.wait_for_target(
            ("battle",),
            timeout=10.0,
            allow_back_fallback=True,
        )

        self.assertEqual("battle", match.template_name)
        self.assertEqual(["popup_close_generic"], gateway.clicked)

        mode_gateway = FakeGateway(("mode_5v5",))
        mode_gateway.test_case = self
        mode_resolver = OverlayResolver(mode_gateway)  # type: ignore[arg-type]
        mode_resolver.wait_for_target(("mode_5v5",), timeout=10.0)

        self.assertNotIn(
            "popup_close_generic",
            mode_gateway.wait_candidates[0],
        )


if __name__ == "__main__":
    unittest.main()
