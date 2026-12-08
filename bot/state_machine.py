"""基于实机录制模板的一局状态机。"""

from __future__ import annotations

import logging
import time
from typing import Iterable, Tuple

from bot.airtest_gateway import AirtestGateway, ImageWaitTimeout, Match
from bot.overlay_resolver import OverlayResolver


LOGGER = logging.getLogger(__name__)


class BotFlowError(RuntimeError):
    """单局流程无法安全继续。"""


class AppLeftForegroundError(BotFlowError):
    """等待对局时游戏离开前台，可能已经闪退。"""


class SingleMatchRunner:
    """从任一已录制的赛前页面开始，完成一局后返回房间。"""

    NAVIGATION: Tuple[str, ...] = (
        "start_game",
        "battle",
        "mode_5v5",
        "ai_mode",
        "quick_mode",
        "bronze_difficulty",
        "start_practice",
        "start_match",
    )
    # 结算页数量和顺序会变化，因此这里是可点击候选集合，不是固定顺序。
    RESULT_SEQUENCE: Tuple[str, ...] = (
        "result_victory_title",
        "result_continue_1",
        "result_continue_victory",
        "result_continue_2",
        "result_continue_3",
        "back_room",
    )
    ROOM_TARGETS: Tuple[str, ...] = ("start_match", "battle")

    def __init__(self, gateway: AirtestGateway) -> None:
        self.gateway = gateway
        self.config = gateway.config
        self.overlays = OverlayResolver(gateway)

    def run(self, fresh_launch: bool = False) -> None:
        LOGGER.info("开始执行单局流程")

        # 上一次运行可能在结算页超时退出。应用仍在前台时，允许重新运行
        # 后从任意一个已知结算步骤继续，不强制用户手动返回大厅。
        if not fresh_launch:
            resumed_result = self.overlays.find_target_once(self.RESULT_SEQUENCE)
            if resumed_result is not None:
                LOGGER.info("从现有结算页面恢复: %s", resumed_result.template_name)
                self._finish_results(resumed_result)
                LOGGER.info("结算恢复完成，已返回房间或大厅")
                return

        room = self._navigate_to_room(fresh_launch=fresh_launch)

        self.gateway.click_match(room)
        accept = self._wait_with_popup(("accept_match",), self.config.match_timeout)
        self.gateway.click_match(accept)

        self._handle_hero_selection()

        first_result = self._wait_for_result()
        self._finish_results(first_result)
        LOGGER.info("单局流程完成，已返回房间或大厅")

    def _navigate_to_room(self, fresh_launch: bool = False) -> Match:
        if fresh_launch:
            # 刚启动应用时只探测启动页和可能直接恢复的大厅，避免每一帧
            # 扫描全部流程模板，使“开始游戏”出现后能尽快点击。
            LOGGER.info("快速等待启动页")
            current = self.overlays.wait_for_target(
                ("start_game", "battle"),
                timeout=self.config.launch_timeout,
                handle_overlays=False,
            )
        else:
            initial_candidates = self.NAVIGATION + self.gateway.available_templates(
                ("quick_mode_alt",)
            )
            # 非首次启动通常表示上一局已经安全返回房间。房间 UI 在结算
            # 动画结束后还会短暂刷新，此时不能把左上角的通用返回图标当作
            # “新号引导页”处理，否则会依次误入战队、个人主页等页面。
            # 连续返回只允许在首次启动且点击“开始游戏”后的登录清理阶段。
            current = self._wait_with_popup(
                initial_candidates,
                self.config.launch_timeout,
                allow_back_fallback=False,
            )
        index = (
            self.NAVIGATION.index("quick_mode")
            if current.template_name == "quick_mode_alt"
            else self.NAVIGATION.index(current.template_name)
        )
        LOGGER.info("从赛前步骤恢复: %s", current.template_name)

        while current.template_name != "start_match":
            self.gateway.click_match(current)
            index += 1
            expected = self.NAVIGATION[index]
            candidates = (expected,)
            if expected == "quick_mode":
                # 快速模式已选中时，难度按钮可能已经直接出现；也允许提供
                # 第二种亮/暗外观模板 quick_mode_alt.png。
                candidates = self.gateway.available_templates(
                    ("quick_mode", "quick_mode_alt")
                ) + ("bronze_difficulty",)

            current = self._wait_with_popup(
                candidates,
                self.config.action_timeout,
                allow_back_fallback=expected == "battle",
            )
            if expected == "quick_mode" and current.template_name == "bronze_difficulty":
                LOGGER.info("快速模式已经选中，直接进入难度选择")
                index = self.NAVIGATION.index("bronze_difficulty")
        return current

    def _wait_with_popup(
        self,
        names: Iterable[str],
        timeout: float,
        allow_back_fallback: bool = False,
    ) -> Match:
        """等待目标页面；其间循环处理任意数量的已知遮挡页。"""

        return self.overlays.wait_for_target(
            names,
            timeout,
            allow_back_fallback=allow_back_fallback,
        )

    def _handle_hero_selection(self) -> None:
        """优先选择录制的第一个英雄；否则安全等待系统自动推进。"""

        optional_hero = self.gateway.available_templates(("hero_first",))
        if optional_hero:
            LOGGER.info("已启用“英雄”标签锚点策略，等待英雄选择页")
        else:
            LOGGER.info("未提供 hero_tab.png，等待系统自动选择英雄")

        overall_deadline = time.monotonic() + self.config.hero_auto_select_timeout
        confirm_deadline = None
        observed_confirm = False
        hero_candidates = optional_hero
        selection_anchor = self.gateway.available_templates(
            ("hero_selection_anchor",)
        )
        last_confirm_state = None
        last_bright_click_at = None
        missing_selection_frames = 0
        bright_retry_interval = 2.0
        hero_clicked = False
        hero_anchor_miss_logged = False

        while True:
            expected = (
                hero_candidates
                + ("hero_confirm", "hero_confirm_any")
                + selection_anchor
            )
            match = self.overlays.find_target_once(expected)
            now = time.monotonic()

            if match is not None and match.template_name == "hero_first":
                self.gateway.click_match(match)
                hero_clicked = True
                LOGGER.info("已点击“英雄”标签下方第一张英雄卡片")
                # 只尝试一次；若英雄不可用，则继续等待系统自动选择。
                hero_candidates = ()
                self.gateway.pause(min(0.8, max(0.0, overall_deadline - now)))
                continue

            if (
                optional_hero
                and not hero_clicked
                and not hero_anchor_miss_logged
                and match is not None
                and match.template_name in {"hero_confirm", "hero_confirm_any"}
            ):
                LOGGER.warning(
                    "已进入英雄确认阶段，但未命中“英雄”标签，"
                    "本局等待系统自动选择"
                )
                hero_anchor_miss_logged = True

            if match is not None and match.template_name == "hero_confirm":
                if not observed_confirm:
                    LOGGER.info("已进入英雄确认阶段，最长等待 %.0f 秒", self.config.action_timeout)
                    observed_confirm = True
                    confirm_deadline = now + self.config.action_timeout
                missing_selection_frames = 0
                if last_confirm_state != "bright":
                    LOGGER.info("检测到亮色确定按钮")
                if (
                    last_bright_click_at is None
                    or now - last_bright_click_at >= bright_retry_interval
                ):
                    self.gateway.click_match(match)
                    last_bright_click_at = now
                    LOGGER.info("亮色确定按钮已点击")
                last_confirm_state = "bright"
            elif match is not None and match.template_name == "hero_confirm_any":
                if not observed_confirm:
                    LOGGER.info("已进入英雄确认阶段，最长等待 %.0f 秒", self.config.action_timeout)
                    observed_confirm = True
                    confirm_deadline = now + self.config.action_timeout
                missing_selection_frames = 0
                if last_confirm_state != "gray":
                    LOGGER.info("确定按钮为灰色，等待队友或倒计时推进")
                # 观察到灰色后，下次重新变亮会立即再次点击。
                last_confirm_state = "gray"
                last_bright_click_at = None
            elif (
                match is not None
                and match.template_name == "hero_selection_anchor"
            ):
                # 确定按钮可能在动画中短暂消失；英雄标签仍在说明还没进局。
                missing_selection_frames = 0
            elif observed_confirm:
                missing_selection_frames += 1
                if missing_selection_frames >= 2:
                    LOGGER.info("选英雄页面连续消失，进入对局等待")
                    return

            active_deadline = confirm_deadline or overall_deadline
            remaining = active_deadline - time.monotonic()
            if remaining <= 0:
                screenshot = self.gateway.save_diagnostic_screenshot(
                    "hero_selection_timeout"
                )
                raise ImageWaitTimeout(
                    f"英雄确认阶段超时，现场截图: {screenshot}"
                )
            self.gateway.pause(min(self.config.poll_interval, remaining))

    def _wait_for_result(self) -> Match:
        """整局只监听结算页和游戏前台状态，不依赖固定局长。"""

        LOGGER.info("已进入对局等待阶段，最长等待 %.0f 秒", self.config.game_timeout)
        deadline = time.monotonic() + self.config.game_timeout
        started_at = time.monotonic()
        next_progress_log = started_at + 60.0
        next_foreground_check = started_at
        while True:
            now = time.monotonic()
            if now >= next_foreground_check:
                if not self.gateway.is_app_foreground():
                    screenshot = self.gateway.save_diagnostic_screenshot(
                        "app_left_foreground"
                    )
                    raise AppLeftForegroundError(
                        f"游戏已离开前台，可能发生闪退；现场截图: {screenshot}"
                    )
                next_foreground_check = now + 30.0

            # 局内不会出现大厅弹窗，只扫描结算锚点，避免每轮匹配全部模板。
            match = self.gateway.find_first(
                self.overlays.terminal_probe_names() + self.RESULT_SEQUENCE
            )
            self.overlays.raise_if_terminal(match)
            if match is not None:
                LOGGER.info("检测到结算流程: %s", match.template_name)
                return match

            now = time.monotonic()
            remaining = deadline - now
            if remaining <= 0:
                screenshot = self.gateway.save_diagnostic_screenshot("game_timeout")
                raise ImageWaitTimeout(
                    f"等待比赛结束超时（{self.config.game_timeout:.1f}s），现场截图: {screenshot}"
                )
            if now >= next_progress_log:
                LOGGER.info(
                    "仍在等待比赛结束，已等待 %.0f 秒",
                    now - started_at,
                )
                next_progress_log = now + 60.0
            self.gateway.pause(min(self.config.game_poll_interval, remaining))

    def _finish_results(self, current: Match) -> None:
        if current.template_name not in self.RESULT_SEQUENCE:
            raise BotFlowError(f"未知结算模板: {current.template_name}")
        deadline = time.monotonic() + self.config.result_timeout

        while True:
            self.gateway.click_match(current)
            if current.template_name == "back_room":
                self._wait_with_popup(
                    self.ROOM_TARGETS,
                    max(1.0, deadline - time.monotonic()),
                )
                return

            remaining = deadline - time.monotonic()
            if remaining <= 0:
                screenshot = self.gateway.save_diagnostic_screenshot("result_timeout")
                raise ImageWaitTimeout(f"结算流程超时，现场截图: {screenshot}")
            # 给页面切换动画一个短暂机会；后续仍由图片状态决定。
            self.gateway.pause(min(0.8, remaining))
            current = self._wait_with_popup(
                self.RESULT_SEQUENCE + self.ROOM_TARGETS,
                max(1.0, deadline - time.monotonic()),
            )
            if current.template_name in self.ROOM_TARGETS:
                return
