"""多局循环、运行时长、暂停/结束控制和运行报告。"""

from __future__ import annotations

import json
import logging
import threading
import time
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

from bot.airtest_gateway import AirtestGateway
from bot.overlay_resolver import HealthSystemDetected
from bot.state_machine import SingleMatchRunner


LOGGER = logging.getLogger(__name__)
GoalCheck = Callable[[], Optional[str]]


@dataclass(frozen=True)
class LoopSummary:
    started_at: str
    ended_at: str
    completed_matches: int
    active_seconds: float
    stop_reason: str
    detail: str = ""


@dataclass(frozen=True)
class RunSnapshot:
    """供主控制面板读取的一次原子状态快照。"""

    phase: str
    current_match: int
    completed_matches: int
    active_seconds: float
    remaining_seconds: float
    pause_status: str
    stop_reason: str
    latest_event: str
    finished: bool


class RunControl:
    """线程安全的安全暂停、继续、结束和状态查询。"""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._condition = threading.Condition()
        self._started_at: Optional[float] = None
        self._paused_at: Optional[float] = None
        self._paused_seconds = 0.0
        self._pause_requested = False
        self._stop_requested = False
        self._phase = "准备启动"
        self._current_match = 0
        self._completed_matches = 0
        self._latest_event = "等待开始"
        self._stop_reason = ""
        self._finished = False

    def start_clock(self) -> None:
        with self._condition:
            if self._started_at is None:
                self._started_at = self._clock()

    def request_pause(self) -> None:
        with self._condition:
            if self._stop_requested:
                return
            self._pause_requested = True
            self._latest_event = "已请求暂停，将在本局结束后生效"
            self._condition.notify_all()

    def request_resume(self) -> None:
        with self._condition:
            self._pause_requested = False
            self._latest_event = "已请求继续运行"
            self._condition.notify_all()

    def request_stop(self) -> None:
        with self._condition:
            self._stop_requested = True
            self._pause_requested = False
            self._latest_event = "已请求安全结束，将在本局结束后生效"
            self._condition.notify_all()

    @property
    def stop_requested(self) -> bool:
        with self._condition:
            return self._stop_requested

    @property
    def pause_requested(self) -> bool:
        with self._condition:
            return self._pause_requested

    @property
    def is_paused(self) -> bool:
        with self._condition:
            return self._paused_at is not None

    def set_phase(self, phase: str) -> None:
        with self._condition:
            self._phase = phase

    def update_progress(
        self,
        *,
        phase: Optional[str] = None,
        event: Optional[str] = None,
    ) -> None:
        with self._condition:
            if phase is not None:
                self._phase = phase
            if event is not None:
                self._latest_event = event

    def set_current_match(self, count: int) -> None:
        with self._condition:
            self._current_match = count

    def set_completed_matches(self, count: int) -> None:
        with self._condition:
            self._completed_matches = count

    def mark_finished(self, reason: str, detail: str = "") -> None:
        with self._condition:
            self._finished = True
            self._stop_reason = reason
            self._phase = "已结束"
            self._latest_event = detail or f"循环结束：{reason}"
            self._condition.notify_all()

    def active_seconds(self) -> float:
        with self._condition:
            if self._started_at is None:
                return 0.0
            now = self._clock()
            current_pause = (
                now - self._paused_at if self._paused_at is not None else 0.0
            )
            return max(
                0.0,
                now - self._started_at - self._paused_seconds - current_pause,
            )

    def wait_if_paused(self) -> None:
        """只由循环器在房间安全边界调用。"""

        with self._condition:
            if not self._pause_requested or self._stop_requested:
                return
            self._paused_at = self._clock()
            self._phase = "已暂停（停留在房间）"
            self._latest_event = "已安全暂停，停留在房间"
            LOGGER.warning("循环已安全暂停；输入 resume 继续，输入 stop 结束")
            while self._pause_requested and not self._stop_requested:
                self._condition.wait(timeout=0.5)
            if self._paused_at is not None:
                self._paused_seconds += self._clock() - self._paused_at
                self._paused_at = None
            if not self._stop_requested:
                self._phase = "准备下一局"
                self._latest_event = "循环已继续，准备下一局"
                LOGGER.info("循环已继续")

    def snapshot(self, duration_seconds: float) -> RunSnapshot:
        with self._condition:
            if self._started_at is None:
                active = 0.0
            else:
                now = self._clock()
                current_pause = (
                    now - self._paused_at
                    if self._paused_at is not None
                    else 0.0
                )
                active = max(
                    0.0,
                    now
                    - self._started_at
                    - self._paused_seconds
                    - current_pause,
                )

            if self._finished:
                pause_status = "已结束"
            elif self._paused_at is not None:
                pause_status = "已暂停"
            elif self._stop_requested and not self._finished:
                pause_status = "等待本局结束后停止"
            elif self._pause_requested:
                pause_status = "等待本局结束后暂停"
            else:
                pause_status = "运行中"

            return RunSnapshot(
                phase=self._phase,
                current_match=self._current_match,
                completed_matches=self._completed_matches,
                active_seconds=active,
                remaining_seconds=max(0.0, duration_seconds - active),
                pause_status=pause_status,
                stop_reason=self._stop_reason,
                latest_event=self._latest_event,
                finished=self._finished,
            )

    def status_text(self, duration_seconds: float) -> str:
        snapshot = self.snapshot(duration_seconds)
        return (
            f"状态={snapshot.phase}，已完成={snapshot.completed_matches}局，"
            f"有效运行={format_duration(snapshot.active_seconds)}，"
            f"剩余={format_duration(snapshot.remaining_seconds)}"
        )


class LoopRunner:
    """在安全房间边界重复执行已经跑通的单局状态机。"""

    def __init__(
        self,
        gateway: AirtestGateway,
        control: RunControl,
        duration_seconds: float,
        max_matches: Optional[int] = None,
        goal_check: Optional[GoalCheck] = None,
    ) -> None:
        if duration_seconds <= 0:
            raise ValueError("运行时长必须大于0")
        if max_matches is not None and max_matches <= 0:
            raise ValueError("最大局数必须大于0")
        self.gateway = gateway
        self.config = gateway.config
        self.control = control
        self.duration_seconds = duration_seconds
        self.max_matches = max_matches
        # 后续等级18检测只需在这里注入回调，不影响循环主体。
        self.goal_check = goal_check

    def run(self, fresh_launch: bool = False) -> LoopSummary:
        started_at = datetime.now()
        completed_matches = 0
        consecutive_failures = 0
        stop_reason = "未知"
        detail = ""
        self.control.start_clock()

        while True:
            if self.control.stop_requested:
                stop_reason = "用户结束"
                break
            if self.control.active_seconds() >= self.duration_seconds:
                stop_reason = "达到运行时长"
                break
            if (
                self.max_matches is not None
                and completed_matches >= self.max_matches
            ):
                stop_reason = "达到最大局数"
                break

            self.control.wait_if_paused()
            if self.control.stop_requested:
                stop_reason = "用户结束"
                break
            if self.control.active_seconds() >= self.duration_seconds:
                stop_reason = "达到运行时长"
                break

            match_number = completed_matches + 1
            self.control.set_current_match(match_number)
            self.control.update_progress(
                phase="赛前准备",
                event=f"开始第 {match_number} 局",
            )
            LOGGER.info(
                "循环开始第 %d 局；有效运行=%s",
                match_number,
                format_duration(self.control.active_seconds()),
            )
            try:
                SingleMatchRunner(self.gateway).run(fresh_launch=fresh_launch)
                fresh_launch = False
                completed_matches += 1
                consecutive_failures = 0
                self.control.set_completed_matches(completed_matches)
                self.control.update_progress(
                    phase="已返回房间",
                    event=f"第 {completed_matches} 局完成，已返回房间",
                )
                LOGGER.info("循环第 %d 局完成，已安全返回房间", completed_matches)

                if self.goal_check is not None:
                    goal_reason = self.goal_check()
                    if goal_reason:
                        stop_reason = "达到目标条件"
                        detail = goal_reason
                        break
            except HealthSystemDetected as exc:
                stop_reason = "健康系统终止"
                detail = str(exc)
                self.control.update_progress(
                    phase="健康系统终止",
                    event=str(exc),
                )
                break
            except KeyboardInterrupt:
                raise
            except Exception as exc:  # 状态机错误统一有限恢复
                consecutive_failures += 1
                detail = str(exc)
                screenshot = self.gateway.save_diagnostic_screenshot(
                    f"loop_failure_{consecutive_failures}"
                )
                LOGGER.exception(
                    "单局流程失败（连续 %d/%d），现场截图=%s",
                    consecutive_failures,
                    self.config.max_consecutive_failures,
                    screenshot,
                )
                if consecutive_failures >= self.config.max_consecutive_failures:
                    stop_reason = "连续异常"
                    break
                if not self.gateway.is_app_foreground():
                    LOGGER.warning("游戏不在前台，准备重新启动后恢复")
                    self.gateway.start_app()
                    fresh_launch = True

        self.control.mark_finished(stop_reason, detail)
        return LoopSummary(
            started_at=started_at.isoformat(timespec="seconds"),
            ended_at=datetime.now().isoformat(timespec="seconds"),
            completed_matches=completed_matches,
            active_seconds=round(self.control.active_seconds(), 3),
            stop_reason=stop_reason,
            detail=detail,
        )


def parse_duration(value: str) -> float:
    """支持 6、6h、90m、3600s；无单位时按小时。"""

    text = value.strip().lower()
    if not text:
        raise ValueError("运行时长不能为空")
    multiplier = 3600.0
    if text.endswith("h"):
        text = text[:-1]
    elif text.endswith("m"):
        text = text[:-1]
        multiplier = 60.0
    elif text.endswith("s"):
        text = text[:-1]
        multiplier = 1.0
    seconds = float(text) * multiplier
    if seconds <= 0:
        raise ValueError("运行时长必须大于0")
    return seconds


def format_duration(seconds: float) -> str:
    total = max(0, int(seconds))
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def save_summary(summary: LoopSummary, reports_dir: Path) -> Path:
    reports_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = reports_dir / f"loop_summary_{stamp}.json"
    path.write_text(
        json.dumps(asdict(summary), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return path
