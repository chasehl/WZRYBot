from __future__ import annotations

import unittest
from dataclasses import dataclass
from typing import Iterable, Optional, Sequence

from bot.airtest_gateway import Match
from bot.state_machine import SingleMatchRunner


@dataclass
class FakeConfig:
    launch_timeout: float = 10.0
    action_timeout: float = 10.0
    match_timeout: float = 10.0
    hero_auto_select_timeout: float = 10.0
    game_timeout: float = 10.0
    result_timeout: float = 10.0
    poll_interval: float = 0.01
    game_poll_interval: float = 0.01
    max_overlay_actions: int = 30
    max_recovery_attempts: int = 3


class FakeGateway:
    def __init__(self, waits: Sequence[str]) -> None:
        self.config = FakeConfig()
        self.waits = list(waits)
        self.clicked: list[str] = []
        self.wait_candidates: list[tuple[str, ...]] = []
        self.result_available = False
        self.result_template = "result_continue_1"

    def wait_for_any(
        self,
        template_names: Iterable[str],
        timeout: float,
        poll_interval: Optional[float] = None,
    ) -> Match:
        del timeout, poll_interval
        candidates = tuple(template_names)
        self.wait_candidates.append(candidates)
        if not self.waits:
            raise AssertionError("测试等待队列已耗尽")
        name = self.waits.pop(0)
        self.test_case.assertIn(name, candidates)
        return Match(name, (100, 200))

    def click_match(self, match: Match) -> None:
        self.clicked.append(match.template_name)
        if match.template_name == "hero_confirm":
            self.result_available = True

    def has_template(self, template_name: str) -> bool:
        del template_name
        return True

    def available_templates(self, template_names: Iterable[str]) -> tuple[str, ...]:
        return tuple(template_names)

    def wait_until_gone(
        self,
        template_name: str,
        timeout: float,
        poll_interval: Optional[float] = None,
    ) -> None:
        del template_name, timeout, poll_interval

    def is_app_foreground(self) -> bool:
        return True

    def find_first(self, template_names: Iterable[str]) -> Optional[Match]:
        candidates = tuple(template_names)
        if self.result_available and self.result_template in candidates:
            self.result_available = False
            return Match(self.result_template, (100, 200))
        if self.waits and self.waits[0] in candidates:
            name = self.waits.pop(0)
            return Match(name, (100, 200))
        return None

    def find(self, template_name: str) -> Optional[tuple[int, int]]:
        del template_name
        return None

    def pause(self, seconds: float) -> None:
        del seconds

    def save_diagnostic_screenshot(self, reason: str) -> str:
        return f"{reason}.png"


class SingleMatchRunnerTests(unittest.TestCase):
    def test_hero_selection_prefers_first_hero_then_clicks_bright_confirm(self) -> None:
        gateway = FakeGateway(("hero_first", "hero_confirm"))
        gateway.test_case = self

        SingleMatchRunner(gateway)._handle_hero_selection()

        self.assertEqual(["hero_first", "hero_confirm"], gateway.clicked)
        self.assertEqual([], gateway.waits)

    def test_clicks_confirm_again_when_it_changes_gray_then_bright(self) -> None:
        gateway = FakeGateway(
            (
                "hero_first",
                "hero_confirm",
                "hero_confirm_any",
                "hero_confirm",
            )
        )
        gateway.test_case = self

        SingleMatchRunner(gateway)._handle_hero_selection()

        self.assertEqual(
            ["hero_first", "hero_confirm", "hero_confirm"],
            gateway.clicked,
        )
        self.assertEqual([], gateway.waits)

    def test_unavailable_first_hero_waits_for_later_bright_confirm(self) -> None:
        gateway = FakeGateway(
            ("hero_first", "hero_confirm_any", "hero_confirm")
        )
        gateway.test_case = self

        SingleMatchRunner(gateway)._handle_hero_selection()

        self.assertEqual(["hero_first", "hero_confirm"], gateway.clicked)
        self.assertEqual([], gateway.waits)

    def test_gray_hero_confirm_is_observed_but_never_clicked(self) -> None:
        gateway = FakeGateway(("hero_confirm_any",))
        gateway.test_case = self

        SingleMatchRunner(gateway)._handle_hero_selection()

        self.assertEqual([], gateway.clicked)
        self.assertEqual([], gateway.waits)

    def test_runs_recorded_flow_without_selecting_a_hero(self) -> None:
        gateway = FakeGateway(
            (
                "resource_download_cancel",
                "popup_close",
                "start_game",
                "battle",
                "mode_5v5",
                "ai_mode",
                "quick_mode",
                "bronze_difficulty",
                "start_practice",
                "start_match",
                "accept_match",
                "hero_confirm",
                "result_continue_2",
                "result_continue_3",
                "back_room",
                "start_match",
            )
        )
        gateway.test_case = self

        SingleMatchRunner(gateway).run()

        self.assertEqual(
            [
                "resource_download_cancel",
                "popup_close",
                "start_game",
                "battle",
                "mode_5v5",
                "ai_mode",
                "quick_mode",
                "bronze_difficulty",
                "start_practice",
                "start_match",
                "accept_match",
                "hero_confirm",
                "result_continue_1",
                "result_continue_2",
                "result_continue_3",
                "back_room",
            ],
            gateway.clicked,
        )
        self.assertNotIn("hero", gateway.clicked)
        self.assertEqual([], gateway.waits)

    def test_skips_quick_mode_click_when_difficulty_is_already_visible(self) -> None:
        gateway = FakeGateway(
            (
                "ai_mode",
                "bronze_difficulty",
                "start_practice",
                "start_match",
                "accept_match",
                "hero_confirm",
                "result_continue_2",
                "result_continue_3",
                "back_room",
                "start_match",
            )
        )
        gateway.test_case = self

        SingleMatchRunner(gateway).run()

        self.assertNotIn("quick_mode", gateway.clicked)
        self.assertNotIn("quick_mode_alt", gateway.clicked)
        self.assertEqual("bronze_difficulty", gateway.clicked[1])
        self.assertEqual([], gateway.waits)

    def test_fresh_launch_prioritizes_start_and_disables_back_after_battle(self) -> None:
        gateway = FakeGateway(
            (
                "start_game",
                "battle",
                "mode_5v5",
                "ai_mode",
                "quick_mode",
                "bronze_difficulty",
                "start_practice",
                "start_match",
                "accept_match",
                "hero_confirm",
                "result_continue_2",
                "result_continue_3",
                "back_room",
                "start_match",
            )
        )
        gateway.test_case = self

        SingleMatchRunner(gateway).run(fresh_launch=True)

        self.assertEqual(
            (
                "health_system_reminder",
                "health_system_forced",
                "start_game",
                "battle",
            ),
            gateway.wait_candidates[0],
        )
        mode_wait = next(
            candidates
            for candidates in gateway.wait_candidates
            if "mode_5v5" in candidates
        )
        self.assertNotIn("new_account_back", mode_wait)
        self.assertEqual([], gateway.waits)

    def test_room_resume_never_uses_login_back_fallback(self) -> None:
        gateway = FakeGateway(("start_match",))
        gateway.test_case = self

        room = SingleMatchRunner(gateway)._navigate_to_room(fresh_launch=False)

        self.assertEqual("start_match", room.template_name)
        self.assertNotIn("new_account_back", gateway.wait_candidates[0])
        self.assertEqual([], gateway.clicked)
        self.assertEqual([], gateway.waits)

    def test_resumes_from_alternate_victory_result(self) -> None:
        gateway = FakeGateway(
            (
                "result_continue_2",
                "result_continue_3",
                "back_room",
                "start_match",
            )
        )
        gateway.test_case = self
        gateway.result_available = True
        gateway.result_template = "result_continue_victory"

        SingleMatchRunner(gateway).run()

        self.assertEqual(
            [
                "result_continue_victory",
                "result_continue_2",
                "result_continue_3",
                "back_room",
            ],
            gateway.clicked,
        )
        self.assertEqual([], gateway.waits)

    def test_allows_optional_result_pages_to_be_skipped(self) -> None:
        gateway = FakeGateway(("back_room", "start_match"))
        gateway.test_case = self
        gateway.result_available = True
        gateway.result_template = "result_continue_2"

        SingleMatchRunner(gateway).run()

        self.assertEqual(["result_continue_2", "back_room"], gateway.clicked)
        self.assertEqual([], gateway.waits)

    def test_uses_stable_victory_title_as_first_result_anchor(self) -> None:
        gateway = FakeGateway(("result_continue_2", "back_room", "start_match"))
        gateway.test_case = self
        gateway.result_available = True
        gateway.result_template = "result_victory_title"

        SingleMatchRunner(gateway).run()

        self.assertEqual(
            ["result_victory_title", "result_continue_2", "back_room"],
            gateway.clicked,
        )
        self.assertEqual([], gateway.waits)


if __name__ == "__main__":
    unittest.main()
