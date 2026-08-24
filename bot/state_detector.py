"""页面状态检测器。"""

from __future__ import annotations

import logging
import time

from bot.airtest_gateway import AirtestGateway, ImageWaitTimeout
from bot.states import BotState, Detection, STATE_PROBES


LOGGER = logging.getLogger(__name__)


class StateDetector:
    def __init__(self, gateway: AirtestGateway) -> None:
        self.gateway = gateway

    def detect_once(self) -> Detection:
        """按抢占优先级扫描当前页面一次。"""

        for probe in STATE_PROBES:
            position = self.gateway.find(probe.template_name)
            if position is not None:
                return Detection(probe.state, probe.template_name, position)
        return Detection(BotState.UNKNOWN, None, None)

    def wait_until_recognized(self, timeout: float) -> Detection:
        """等待任一已知页面出现，并返回其状态。"""

        names = tuple(probe.template_name for probe in STATE_PROBES)
        match = self.gateway.wait_for_any(names, timeout=timeout)
        for probe in STATE_PROBES:
            if probe.template_name == match.template_name:
                detection = Detection(probe.state, match.template_name, match.position)
                LOGGER.info("识别到状态: %s (%s)", detection.state.value, match.template_name)
                return detection
        raise AssertionError("匹配结果未出现在状态探针中")

    def wait_for_state(self, expected: BotState, timeout: float) -> Detection:
        """等待指定状态，同时让异常页可以立即抢占。"""

        expected_names = tuple(
            probe.template_name for probe in STATE_PROBES if probe.state == expected
        )
        if not expected_names:
            raise ValueError(f"状态 {expected.value} 暂无可识别模板")

        deadline = time.monotonic() + timeout
        while True:
            detection = self.detect_once()
            if detection.state in (expected, BotState.POPUP, BotState.ERROR):
                return detection

            remaining = deadline - time.monotonic()
            if remaining <= 0:
                screenshot = self.gateway.save_diagnostic_screenshot(
                    f"state_{expected.name.lower()}_timeout"
                )
                raise ImageWaitTimeout(
                    f"等待状态 {expected.value} 超时（{timeout:.1f}s），现场截图: {screenshot}"
                )
            self.gateway.pause(min(self.gateway.config.poll_interval, remaining))
