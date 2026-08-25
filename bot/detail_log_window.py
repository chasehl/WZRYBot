"""只负责实时显示当前日志文件的独立 PowerShell 窗口。"""

from __future__ import annotations

import logging
import os
import subprocess
import time
from pathlib import Path
from typing import Optional


LOGGER = logging.getLogger(__name__)


class DetailLogWindow:
    """详细窗口不运行 Airtest，也不接收控制命令。"""

    def __init__(self, process: Optional[subprocess.Popen[bytes]]) -> None:
        self.process = process

    @classmethod
    def open(cls, log_file: Path) -> "DetailLogWindow":
        if not log_file.is_file():
            LOGGER.error("本次日志文件未能创建，无法打开详细日志窗口: %s", log_file)
            return cls(None)
        if os.name != "nt":
            LOGGER.warning("当前系统不是 Windows，详细日志保留在: %s", log_file)
            return cls(None)

        escaped_path = str(log_file.resolve()).replace("'", "''")
        script = (
            "$Host.UI.RawUI.WindowTitle = 'WZRYBot 详细日志'; "
            "[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new(); "
            f"Get-Content -LiteralPath '{escaped_path}' -Encoding UTF8 -Wait"
        )
        try:
            process = subprocess.Popen(
                [
                    "powershell.exe",
                    "-NoLogo",
                    "-NoProfile",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-Command",
                    script,
                ],
                creationflags=subprocess.CREATE_NEW_CONSOLE,
            )
        except OSError:
            LOGGER.exception("无法打开详细日志窗口，日志文件仍保存在: %s", log_file)
            return cls(None)
        LOGGER.info("详细日志窗口已打开: %s", log_file)
        return cls(process)

    def close_after(self, delay_seconds: float = 10.0) -> None:
        """正常结束时留出查看时间；窗口被手动关闭也不会影响主进程。"""

        if self.process is None or self.process.poll() is not None:
            return
        LOGGER.info("正常结束，详细日志窗口将在 %.0f 秒后自动关闭", delay_seconds)
        time.sleep(max(0.0, delay_seconds))
        if self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=3.0)
            except subprocess.TimeoutExpired:
                LOGGER.warning("详细日志窗口未能按时关闭，可手动关闭")
