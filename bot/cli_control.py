"""面向普通用户的单进程控制面板和日志事件映射。"""

from __future__ import annotations

import logging
import os
import sys
import threading
import time
from typing import Optional

from bot.loop_runner import RunControl, format_duration, parse_duration


LOGGER = logging.getLogger(__name__)


def prompt_duration(default_hours: float) -> float:
    default_text = f"{default_hours:g}h"
    while True:
        try:
            value = input(
                f"请输入最长运行时长（默认 {default_text}，例如 2h、90m）："
            ).strip()
        except EOFError:
            value = ""
        try:
            return parse_duration(value or default_text)
        except ValueError as exc:
            print(f"输入无效：{exc}")


def wait_for_start() -> None:
    print("输入 start 开始运行（直接按回车也可以），输入 quit 取消。")
    while True:
        try:
            command = input("控制> ").strip().lower()
        except EOFError:
            command = "start"
        if command in {"", "start", "开始"}:
            return
        if command in {"quit", "exit", "结束", "取消"}:
            raise KeyboardInterrupt
        print("请输入 start 或 quit。")


class ProgressLogHandler(logging.Handler):
    """把完整日志中的关键节点映射为简短主面板状态。"""

    def __init__(self, control: RunControl) -> None:
        super().__init__(level=logging.INFO)
        self.control = control

    def emit(self, record: logging.LogRecord) -> None:
        message = record.getMessage()
        progress = self._map(message, record.levelno)
        if progress is not None:
            phase, event = progress
            self.control.update_progress(phase=phase, event=event)

    @staticmethod
    def _map(message: str, level: int) -> Optional[tuple[Optional[str], str]]:
        if "检测到健康系统" in message or message.startswith("健康系统终止"):
            return "健康系统终止", message
        if "点击模板 start_match" in message:
            return "等待匹配", "已点击开始匹配"
        if "点击模板 accept_match" in message:
            return "选英雄", "匹配成功，已确认"
        if "英雄选择页将" in message or "等待系统自动选择英雄" in message:
            return "选英雄", "已进入英雄选择页面"
        if "已点击“英雄”标签下方第一张英雄卡片" in message:
            return "选英雄", "已尝试选择第一张英雄卡片"
        if "检测到亮色确定按钮" in message:
            return "选英雄", "检测到可点击的英雄确定按钮"
        if "亮色确定按钮已点击" in message:
            return "等待进入对局", "英雄已确定，等待进入对局"
        if "确定按钮为灰色" in message:
            return "等待进入对局", "确定按钮暂不可用，等待自动推进"
        if "进入对局等待" in message:
            return "对局中", "英雄已确定，等待比赛结束"
        if "仍在等待比赛结束" in message:
            return "对局中", message
        if "检测到结算流程" in message:
            return "结算中", "识别到结算页"
        if "点击模板 result_" in message:
            return "结算中", "已点击结算继续页面"
        if "点击模板 back_room" in message:
            return "返回房间", "已点击返回房间"
        if "已安全返回房间" in message or "已返回房间或大厅" in message:
            return "已返回房间", "本局完成，已返回房间"
        if "处理已知遮挡页" in message:
            return None, "正在处理弹窗"
        if "点击模板 start_game" in message:
            return "进入大厅", "已点击开始游戏"
        if "从赛前步骤恢复" in message:
            return "赛前准备", "正在进入5v5人机快速模式"
        if level >= logging.ERROR:
            concise = message if len(message) <= 100 else message[:97] + "..."
            return None, concise
        return None


class CommandListener:
    """后台控制面板；Airtest 始终留在调用者所在的主进程。"""

    def __init__(
        self,
        control: RunControl,
        duration_seconds: float,
    ) -> None:
        self.control = control
        self.duration_seconds = duration_seconds
        self._thread: Optional[threading.Thread] = None
        self._refresh = threading.Event()
        self._input_buffer = ""

    def start(self) -> None:
        target = self._listen_windows if os.name == "nt" else self._listen_fallback
        self._thread = threading.Thread(
            target=target,
            name="wzry-cli-control",
            daemon=True,
        )
        self._thread.start()

    def refresh(self) -> None:
        self._refresh.set()

    def join(self, timeout: float = 1.0) -> None:
        if self._thread is not None:
            self._thread.join(timeout=timeout)

    def _dispatch(self, command: str) -> None:
        command = command.strip().lower()
        if command in {"pause", "p", "暂停"}:
            self.control.request_pause()
            LOGGER.warning("已请求暂停；若正在对局，将在本局结束后暂停")
        elif command in {"resume", "r", "start", "继续", "开始"}:
            self.control.request_resume()
            LOGGER.info("已请求继续")
        elif command in {"stop", "s", "end", "结束", "停止"}:
            self.control.request_stop()
            LOGGER.warning("已请求结束；若正在对局，将在本局结束后退出")
        elif command in {"status", "st", "状态", ""}:
            pass
        elif command in {"help", "h", "?", "帮助"}:
            self.control.update_progress(
                event="pause=暂停，resume=继续，status=刷新，stop=安全结束"
            )
        else:
            self.control.update_progress(event=f"未知命令：{command}")
        self._refresh.set()

    def _listen_windows(self) -> None:
        import msvcrt

        self._set_windows_title()
        last_render = 0.0
        while True:
            while msvcrt.kbhit():
                char = msvcrt.getwch()
                if char in {"\r", "\n"}:
                    command = self._input_buffer
                    self._input_buffer = ""
                    self._dispatch(command)
                elif char == "\b":
                    self._input_buffer = self._input_buffer[:-1]
                    self._refresh.set()
                elif char in {"\x00", "\xe0"}:
                    if msvcrt.kbhit():
                        msvcrt.getwch()
                elif char.isprintable():
                    self._input_buffer += char
                    self._refresh.set()

            now = time.monotonic()
            if self._refresh.is_set() or now - last_render >= 0.5:
                self._refresh.clear()
                self._render()
                last_render = now

            if self.control.snapshot(self.duration_seconds).finished:
                self._render()
                return
            time.sleep(0.05)

    def _listen_fallback(self) -> None:
        self._render(clear=False)
        while not self.control.snapshot(self.duration_seconds).finished:
            try:
                command = input("控制> ")
            except EOFError:
                return
            self._dispatch(command)
            self._render(clear=False)

    def _render(self, clear: bool = True) -> None:
        snapshot = self.control.snapshot(self.duration_seconds)
        if snapshot.current_match > 0 and not snapshot.finished:
            state = f"第 {snapshot.current_match} 局 · {snapshot.phase}"
        else:
            state = snapshot.phase
        stop_reason = snapshot.stop_reason or "—"
        content = (
            "WZRYBot 控制台\n\n"
            f"状态：{state}\n"
            f"完成：{snapshot.completed_matches} 局\n"
            f"运行：{format_duration(snapshot.active_seconds)} / "
            f"{format_duration(self.duration_seconds)}\n"
            f"剩余：{format_duration(snapshot.remaining_seconds)}\n"
            f"暂停：{snapshot.pause_status}\n"
            f"停止原因：{stop_reason}\n"
            f"最近事件：{snapshot.latest_event}\n\n"
            "命令：pause | resume | status | stop\n"
            f"控制> {self._input_buffer}"
        )
        prefix = "\033[2J\033[H" if clear else "\n"
        sys.stdout.write(prefix + content)
        sys.stdout.flush()

    @staticmethod
    def _set_windows_title() -> None:
        try:
            import ctypes

            kernel32 = ctypes.windll.kernel32
            kernel32.SetConsoleTitleW("WZRYBot 控制台")
            stdout_handle = kernel32.GetStdHandle(-11)
            mode = ctypes.c_ulong()
            if kernel32.GetConsoleMode(stdout_handle, ctypes.byref(mode)):
                kernel32.SetConsoleMode(stdout_handle, mode.value | 0x0004)
        except (AttributeError, OSError):
            return


def is_interactive_stdin() -> bool:
    return bool(getattr(sys.stdin, "isatty", lambda: False)())
