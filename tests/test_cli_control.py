from __future__ import annotations

import logging
import io
import unittest
from unittest.mock import patch

from bot.cli_control import CommandListener, ProgressLogHandler
from bot.loop_runner import RunControl


class ProgressLogHandlerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.control = RunControl()
        self.handler = ProgressLogHandler(self.control)

    def emit(self, message: str, level: int = logging.INFO) -> None:
        record = logging.LogRecord(
            name="test",
            level=level,
            pathname=__file__,
            lineno=1,
            msg=message,
            args=(),
            exc_info=None,
        )
        self.handler.emit(record)

    def test_match_and_game_logs_update_main_dashboard(self) -> None:
        self.emit("点击模板 start_match，坐标=(1, 2)")
        snapshot = self.control.snapshot(3600.0)
        self.assertEqual("等待匹配", snapshot.phase)
        self.assertEqual("已点击开始匹配", snapshot.latest_event)

        self.emit("已进入对局等待阶段，最长等待 1800 秒")
        snapshot = self.control.snapshot(3600.0)
        self.assertEqual("对局中", snapshot.phase)
        self.assertEqual("英雄已确定，等待比赛结束", snapshot.latest_event)

    def test_result_log_updates_main_dashboard(self) -> None:
        self.emit("检测到结算流程: result_victory_title")
        snapshot = self.control.snapshot(3600.0)
        self.assertEqual("结算中", snapshot.phase)
        self.assertEqual("识别到结算页", snapshot.latest_event)

    def test_health_log_has_terminal_priority(self) -> None:
        self.emit("检测到健康系统终止页面: health_system_reminder", logging.ERROR)
        snapshot = self.control.snapshot(3600.0)
        self.assertEqual("健康系统终止", snapshot.phase)
        self.assertIn("健康系统", snapshot.latest_event)


class CommandListenerTests(unittest.TestCase):
    def test_main_panel_contains_only_summary_fields_and_commands(self) -> None:
        control = RunControl()
        control.set_current_match(3)
        control.set_completed_matches(2)
        control.update_progress(
            phase="对局中",
            event="英雄已确定，等待比赛结束",
        )
        listener = CommandListener(control, duration_seconds=21600.0)
        output = io.StringIO()

        with patch("bot.cli_control.sys.stdout", output):
            listener._render(clear=False)

        panel = output.getvalue()
        self.assertIn("状态：第 3 局 · 对局中", panel)
        self.assertIn("完成：2 局", panel)
        self.assertIn("运行：00:00:00 / 06:00:00", panel)
        self.assertIn("命令：pause | resume | status | stop", panel)
        self.assertNotIn("点击模板", panel)

    def test_pause_resume_and_stop_commands_update_control(self) -> None:
        control = RunControl()
        listener = CommandListener(control, duration_seconds=3600.0)

        listener._dispatch("pause")
        self.assertTrue(control.pause_requested)
        listener._dispatch("resume")
        self.assertFalse(control.pause_requested)
        listener._dispatch("stop")
        self.assertTrue(control.stop_requested)


if __name__ == "__main__":
    unittest.main()
