"""标准日志配置：每次运行独立文件，循环模式只在主窗口显示错误。"""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path


def configure_logging(logs_dir: Path, control_mode: bool = False) -> Path:
    logs_dir.mkdir(parents=True, exist_ok=True)
    # Windows 上旧日志可能仍被 AirtestIDE 或上一次进程占用；每次运行使用
    # 独立文件，既避免文件锁，也便于按一次运行完整排查。
    run_id = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    log_file = logs_dir / f"wzrybot_{run_id}.log"
    console = logging.StreamHandler()
    # 循环模式由控制面板独占主终端。普通识图、点击和状态日志只写入
    # 详细日志文件；真正的启动错误仍在主终端可见。
    console.setLevel(logging.ERROR if control_mode else logging.INFO)
    handlers: list[logging.Handler] = [console]
    file_error: OSError | None = None
    try:
        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        file_handler.setLevel(logging.INFO)
        handlers.append(file_handler)
    except OSError as exc:
        # 素材预检仍可继续；真实运行前应修复目录权限以保留文件日志。
        file_error = exc
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        handlers=handlers,
        force=True,
    )
    if file_error is not None:
        logging.getLogger(__name__).warning(
            "无法创建日志文件，将只输出到控制台: %s", file_error
        )
    return log_file


def mute_console_logging() -> None:
    """控制面板启动后停止直接向主终端打印日志。"""

    for handler in logging.getLogger().handlers:
        if isinstance(handler, logging.StreamHandler) and not isinstance(
            handler, logging.FileHandler
        ):
            handler.setLevel(logging.CRITICAL + 1)
