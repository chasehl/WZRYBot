"""全局已知遮挡页处理器：循环清理弹窗，但不盲点未知页面。"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Iterable, Optional, Tuple

from bot.airtest_gateway import AirtestGateway, ImageWaitTimeout, Match


LOGGER = logging.getLogger(__name__)


class OverlayRecoveryError(RuntimeError):
    """已知遮挡页数量异常或对应动作按钮缺失。"""


class HealthSystemDetected(RuntimeError):
    """检测到健康系统提醒或强制下线，禁止继续自动开局。"""


@dataclass(frozen=True)
class OverlayRule:
    """probe 负责确认页面，action 负责点击；两者可为同一模板。"""

    probe: str
    action: str
    wait_probe_gone: bool = True


class OverlayResolver:
    """在所有业务步骤之前按安全优先级处理任意数量的已知弹窗。"""

    GENERIC_CLOSE_PROBE = "popup_close_generic"
    TERMINAL_PROBES: Tuple[str, ...] = (
        "health_system_reminder",
        "health_system_forced",
    )

    RULES: Tuple[OverlayRule, ...] = (
        # 中央模态按钮必须先于背景页面的 X，避免点击被遮挡。
        OverlayRule("resource_download_cancel", "resource_download_cancel"),
        OverlayRule("acknowledge", "acknowledge"),
        # 对局后可能连续出现任务进度和奖励页，点击底部提示文字即可关闭。
        OverlayRule("lobby_screen_continue", "lobby_screen_continue"),
        OverlayRule("lobby_click_continue", "lobby_click_continue"),
        # 多页教学中的箭头点击后仍可能保持相同外观，不能等待它消失。
        OverlayRule("guide_next", "guide_next", wait_probe_gone=False),
        # 返回键本身并不唯一，必须先命中特定的新号赠送英雄页面。
        OverlayRule("new_account_gift_page", "new_account_back"),
        # 赛事内容会更新，只匹配右上角保持不变的关闭图标。
        OverlayRule("popup_close_event", "popup_close_event"),
        OverlayRule("popup_close", "popup_close"),
        OverlayRule(GENERIC_CLOSE_PROBE, GENERIC_CLOSE_PROBE),
    )

    def __init__(self, gateway: AirtestGateway) -> None:
        self.gateway = gateway
        self.config = gateway.config

    def _available_rules(
        self,
        include_generic_close: bool = False,
    ) -> Tuple[OverlayRule, ...]:
        return tuple(
            rule
            for rule in self.RULES
            if (include_generic_close or rule.probe != self.GENERIC_CLOSE_PROBE)
            if self.gateway.has_template(rule.probe)
            and self.gateway.has_template(rule.action)
        )

    def probe_names(self) -> Tuple[str, ...]:
        return tuple(rule.probe for rule in self._available_rules())

    def terminal_probe_names(self) -> Tuple[str, ...]:
        return self.gateway.available_templates(self.TERMINAL_PROBES)

    def raise_if_terminal(self, match: Optional[Match]) -> None:
        if match is None or match.template_name not in self.TERMINAL_PROBES:
            return
        screenshot = self.gateway.save_diagnostic_screenshot(
            f"terminal_{match.template_name}"
        )
        LOGGER.error(
            "检测到健康系统终止页面: %s，现场截图=%s",
            match.template_name,
            screenshot,
        )
        raise HealthSystemDetected(
            f"检测到健康系统页面 {match.template_name}；现场截图: {screenshot}"
        )

    def _rule_for(self, template_name: str) -> OverlayRule:
        for rule in self.RULES:
            if (
                rule.probe == template_name
                and self.gateway.has_template(rule.probe)
                and self.gateway.has_template(rule.action)
            ):
                return rule
        raise KeyError(f"没有对应的遮挡页规则: {template_name}")

    def _handle(self, match: Match) -> None:
        rule = self._rule_for(match.template_name)
        LOGGER.warning("处理已知遮挡页: %s", rule.probe)

        if rule.action == rule.probe:
            action_match = match
        else:
            action_match = self.gateway.wait_for_any(
                (rule.action,),
                timeout=self.config.action_timeout,
            )

        if not rule.wait_probe_gone:
            self.gateway.click_match(action_match)
            return

        # 活动页刚出现时可能仍在动画，第一次点击会被游戏忽略。
        # 每次都重新识别坐标，有限重试直到页面锚点真正消失。
        deadline = time.monotonic() + self.config.action_timeout
        for attempt in range(1, self.config.max_recovery_attempts + 1):
            self.gateway.click_match(action_match)
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            self.gateway.pause(min(self.config.poll_interval, remaining))

            probe_position = self.gateway.find(rule.probe)
            if probe_position is None:
                return

            if attempt >= self.config.max_recovery_attempts:
                break
            LOGGER.warning(
                "遮挡页 %s 第 %d 次点击未关闭，准备重试",
                rule.probe,
                attempt,
            )
            if rule.action == rule.probe:
                action_match = Match(rule.action, probe_position)
            else:
                action_match = self.gateway.wait_for_any(
                    (rule.action,),
                    timeout=max(1.0, deadline - time.monotonic()),
                )

        screenshot = self.gateway.save_diagnostic_screenshot(
            f"{rule.probe}_click_retries_exhausted"
        )
        raise OverlayRecoveryError(
            f"遮挡页 {rule.probe} 连续点击 "
            f"{self.config.max_recovery_attempts} 次仍未关闭；现场截图: {screenshot}"
        )

    def wait_for_target(
        self,
        template_names: Iterable[str],
        timeout: float,
        allow_back_fallback: bool = False,
        handle_overlays: bool = True,
    ) -> Match:
        """等待业务目标，同时循环清理数量不固定的已知遮挡页。"""

        expected = tuple(template_names)
        if not expected:
            raise ValueError("至少需要一个业务目标模板")

        allow_generic_close = allow_back_fallback or bool(
            {"battle", "start_match"}.intersection(expected)
        )
        rules = (
            self._available_rules(include_generic_close=allow_generic_close)
            if handle_overlays
            else ()
        )
        probes = tuple(rule.probe for rule in rules)
        terminal_probes = self.terminal_probe_names()
        fallback_names = (
            self.gateway.available_templates(("new_account_back",))
            if allow_back_fallback
            else ()
        )
        deadline = time.monotonic() + timeout
        action_count = 0

        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                screenshot = self.gateway.save_diagnostic_screenshot(
                    "overlay_wait_timeout"
                )
                raise ImageWaitTimeout(
                    f"等待模板 {expected} 超时（{timeout:.1f}s），现场截图: {screenshot}"
                )

            # 明确遮挡页优先于业务目标；通用返回键只作为最后兜底。
            match = self.gateway.wait_for_any(
                terminal_probes + probes + expected + fallback_names,
                timeout=remaining,
            )
            self.raise_if_terminal(match)
            if match.template_name in expected:
                return match

            if match.template_name in fallback_names:
                action_count += 1
                if action_count > self.config.max_overlay_actions:
                    screenshot = self.gateway.save_diagnostic_screenshot(
                        "too_many_back_pages"
                    )
                    raise OverlayRecoveryError(
                        f"连续返回页面超过 {self.config.max_overlay_actions} 次，"
                        f"现场截图: {screenshot}"
                    )
                LOGGER.warning("登录阶段检测到未知全屏页，执行受限返回")
                self.gateway.click_match(match)
                continue

            action_count += 1
            if action_count > self.config.max_overlay_actions:
                screenshot = self.gateway.save_diagnostic_screenshot(
                    "too_many_overlays"
                )
                raise OverlayRecoveryError(
                    f"连续处理遮挡页超过 {self.config.max_overlay_actions} 次，"
                    f"可能发生识别循环；现场截图: {screenshot}"
                )
            self._handle(match)

    def find_target_once(self, template_names: Iterable[str]) -> Optional[Match]:
        """识别一帧；命中遮挡页时处理一次，命中业务目标时直接返回。"""

        expected = tuple(template_names)
        match = self.gateway.find_first(
            self.terminal_probe_names() + self.probe_names() + expected
        )
        self.raise_if_terminal(match)
        if match is None:
            return None
        if match.template_name in expected:
            return match
        self._handle(match)
        return None
