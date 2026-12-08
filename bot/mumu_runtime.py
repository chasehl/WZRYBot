"""MuMu 12 实例发现、启动、ADB连接和安全关闭。"""

from __future__ import annotations

import json
import logging
import os
import subprocess
import time
from pathlib import Path
from typing import Callable, Optional


LOGGER = logging.getLogger(__name__)


class MuMuRuntimeError(RuntimeError):
    """MuMu安装、启动或ADB连接失败。"""


class MuMuRuntime:
    """通过MuMu官方CLI管理一个实例，不控制游戏业务页面。"""

    def __init__(
        self,
        cli_path: Path,
        vm_index: int = 0,
        *,
        clock: Callable[[], float] = time.monotonic,
        pause: Callable[[float], None] = time.sleep,
    ) -> None:
        if vm_index < 0:
            raise ValueError("MuMu实例编号不能小于0")
        self.cli_path = cli_path
        self.vm_index = vm_index
        self._clock = clock
        self._pause = pause
        self.started_here = False
        self.adb_port: Optional[int] = None

    @classmethod
    def discover(
        cls,
        vm_index: int = 0,
        explicit_path: Optional[str] = None,
    ) -> "MuMuRuntime":
        configured = explicit_path or os.getenv("WZRY_MUMU_CLI")
        candidates = []
        if configured:
            candidates.append(Path(configured))
        candidates.extend(
            (
                Path(r"D:\01_Application\MuMuPlayer\nx_main\mumu-cli.exe"),
                Path(r"C:\Program Files\Netease\MuMuPlayer\nx_main\mumu-cli.exe"),
                Path(r"C:\Program Files\Netease\MuMuPlayer-12.0\nx_main\mumu-cli.exe"),
            )
        )
        for candidate in candidates:
            if candidate.is_file():
                return cls(candidate, vm_index)
        raise MuMuRuntimeError(
            "没有找到MuMu命令行工具。请用 --mumu-cli 指定 "
            "mumu-cli.exe 的完整路径"
        )

    def _run(self, *arguments: str, timeout: float = 30.0) -> str:
        command = [str(self.cli_path), *arguments]
        try:
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise MuMuRuntimeError(f"MuMu命令执行失败: {exc}") from exc
        output = (result.stdout or "").strip()
        if result.returncode != 0:
            detail = output or (result.stderr or "").strip()
            raise MuMuRuntimeError(
                f"MuMu命令返回错误 {result.returncode}: {detail}"
            )
        return output

    def info(self) -> dict[str, object]:
        output = self._run("info", "-v", str(self.vm_index))
        try:
            return json.loads(output)
        except json.JSONDecodeError as exc:
            raise MuMuRuntimeError(f"无法解析MuMu实例信息: {output}") from exc

    def ensure_started(self, timeout: float = 180.0) -> str:
        initial = self.info()
        if not bool(initial.get("is_process_started")):
            LOGGER.info("启动MuMu实例 %d", self.vm_index)
            self._run("control", "-v", str(self.vm_index), "launch", timeout=60.0)
            self.started_here = True
        else:
            LOGGER.info("MuMu实例 %d 已在运行，直接复用", self.vm_index)

        deadline = self._clock() + timeout
        last_info = initial
        while self._clock() < deadline:
            last_info = self.info()
            port = last_info.get("adb_port")
            state = str(last_info.get("player_state") or "")
            if port and state == "start_finished":
                self.adb_port = int(port)
                self._run(
                    "adb",
                    "-v",
                    str(self.vm_index),
                    "-c",
                    "connect",
                )
                LOGGER.info(
                    "MuMu实例 %d 已启动，ADB=127.0.0.1:%d",
                    self.vm_index,
                    self.adb_port,
                )
                return self.device_uri
            self._pause(1.0)
        raise MuMuRuntimeError(
            f"等待MuMu实例启动超时，最后状态: {last_info}"
        )

    @property
    def device_uri(self) -> str:
        if self.adb_port is None:
            raise MuMuRuntimeError("MuMu实例尚未完成ADB连接")
        return (
            "Android://127.0.0.1:5037/"
            f"127.0.0.1:{self.adb_port}"
            "?cap_method=ADBCAP&ori_method=ADBORI"
        )

    def shutdown_if_started_here(self) -> None:
        if not self.started_here:
            return
        LOGGER.info("关闭本次脚本自动启动的MuMu实例 %d", self.vm_index)
        self._run("control", "-v", str(self.vm_index), "shutdown", timeout=60.0)
        self.started_here = False
