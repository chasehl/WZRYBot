from __future__ import annotations

import threading
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from bot.loop_runner import (
    LoopRunner,
    LoopSummary,
    RunControl,
    parse_duration,
    save_summary,
)
from bot.overlay_resolver import HealthSystemDetected


class FakeClock:
    def __init__(self) -> None:
        self.value = 0.0

    def __call__(self) -> float:
        return self.value

    def advance(self, seconds: float) -> None:
        self.value += seconds


class FakeGateway:
    def __init__(self) -> None:
        self.config = SimpleNamespace(max_consecutive_failures=3)
        self.saved: list[str] = []

    def save_diagnostic_screenshot(self, reason: str) -> str:
        self.saved.append(reason)
        return f"{reason}.png"

    def is_app_foreground(self) -> bool:
        return True

    def start_app(self) -> None:
        raise AssertionError("测试不应重启应用")


class LoopRunnerTests(unittest.TestCase):
    def test_pause_time_is_not_counted_as_active_runtime(self) -> None:
        clock = FakeClock()
        control = RunControl(clock=clock)
        control.start_clock()
        clock.advance(10.0)
        control.request_pause()

        worker = threading.Thread(target=control.wait_if_paused)
        worker.start()
        for _ in range(100):
            if control.is_paused:
                break
            time.sleep(0.001)
        self.assertTrue(control.is_paused)

        clock.advance(120.0)
        self.assertEqual(10.0, control.active_seconds())
        control.request_resume()
        worker.join(timeout=1.0)
        self.assertFalse(worker.is_alive())
        clock.advance(5.0)
        self.assertEqual(15.0, control.active_seconds())

    def test_snapshot_exposes_dashboard_fields_atomically(self) -> None:
        clock = FakeClock()
        control = RunControl(clock=clock)
        control.start_clock()
        control.set_current_match(3)
        control.set_completed_matches(2)
        control.update_progress(
            phase="对局中",
            event="英雄已确定，等待比赛结束",
        )
        clock.advance(120.0)

        snapshot = control.snapshot(3600.0)

        self.assertEqual("对局中", snapshot.phase)
        self.assertEqual(3, snapshot.current_match)
        self.assertEqual(2, snapshot.completed_matches)
        self.assertEqual(120.0, snapshot.active_seconds)
        self.assertEqual(3480.0, snapshot.remaining_seconds)
        self.assertEqual("运行中", snapshot.pause_status)
        self.assertEqual("英雄已确定，等待比赛结束", snapshot.latest_event)

    def test_finished_snapshot_contains_stop_reason(self) -> None:
        control = RunControl(clock=FakeClock())
        control.start_clock()
        control.mark_finished("健康系统终止", "检测到健康系统提醒")

        snapshot = control.snapshot(100.0)

        self.assertTrue(snapshot.finished)
        self.assertEqual("已结束", snapshot.phase)
        self.assertEqual("已结束", snapshot.pause_status)
        self.assertEqual("健康系统终止", snapshot.stop_reason)
        self.assertEqual("检测到健康系统提醒", snapshot.latest_event)

    def test_duration_finishes_current_match_then_stops(self) -> None:
        clock = FakeClock()
        control = RunControl(clock=clock)
        gateway = FakeGateway()

        class FakeSingleMatchRunner:
            def __init__(self, unused_gateway: object) -> None:
                del unused_gateway

            def run(self, fresh_launch: bool = False) -> None:
                del fresh_launch
                clock.advance(10.0)

        with patch(
            "bot.loop_runner.SingleMatchRunner",
            FakeSingleMatchRunner,
        ):
            summary = LoopRunner(
                gateway,  # type: ignore[arg-type]
                control,
                duration_seconds=15.0,
            ).run(fresh_launch=True)

        self.assertEqual(2, summary.completed_matches)
        self.assertEqual("达到运行时长", summary.stop_reason)
        self.assertEqual(20.0, summary.active_seconds)

    def test_max_matches_stops_at_safe_room_boundary(self) -> None:
        clock = FakeClock()
        control = RunControl(clock=clock)
        gateway = FakeGateway()

        class FakeSingleMatchRunner:
            def __init__(self, unused_gateway: object) -> None:
                del unused_gateway

            def run(self, fresh_launch: bool = False) -> None:
                del fresh_launch
                clock.advance(5.0)

        with patch(
            "bot.loop_runner.SingleMatchRunner",
            FakeSingleMatchRunner,
        ):
            summary = LoopRunner(
                gateway,  # type: ignore[arg-type]
                control,
                duration_seconds=100.0,
                max_matches=2,
            ).run()

        self.assertEqual(2, summary.completed_matches)
        self.assertEqual("达到最大局数", summary.stop_reason)

    def test_health_system_is_terminal_and_never_retried(self) -> None:
        clock = FakeClock()
        control = RunControl(clock=clock)
        gateway = FakeGateway()

        class FakeSingleMatchRunner:
            def __init__(self, unused_gateway: object) -> None:
                del unused_gateway

            def run(self, fresh_launch: bool = False) -> None:
                del fresh_launch
                raise HealthSystemDetected("健康系统提醒")

        with patch(
            "bot.loop_runner.SingleMatchRunner",
            FakeSingleMatchRunner,
        ):
            summary = LoopRunner(
                gateway,  # type: ignore[arg-type]
                control,
                duration_seconds=100.0,
            ).run()

        self.assertEqual(0, summary.completed_matches)
        self.assertEqual("健康系统终止", summary.stop_reason)

    def test_parse_duration_supports_hours_minutes_and_seconds(self) -> None:
        self.assertEqual(21600.0, parse_duration("6"))
        self.assertEqual(5400.0, parse_duration("90m"))
        self.assertEqual(30.0, parse_duration("30s"))

    def test_summary_report_is_written(self) -> None:
        summary = LoopSummary(
            started_at="2026-08-25T10:00:00",
            ended_at="2026-08-25T11:00:00",
            completed_matches=3,
            active_seconds=3600.0,
            stop_reason="用户结束",
        )
        with TemporaryDirectory() as temp_dir:
            path = save_summary(summary, Path(temp_dir))
            content = path.read_text(encoding="utf-8")

        self.assertIn('"completed_matches": 3', content)
        self.assertIn("用户结束", content)


if __name__ == "__main__":
    unittest.main()
