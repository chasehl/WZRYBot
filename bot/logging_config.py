"""标准日志配置。"""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path


def configure_logging(logs_dir: Path) -> Path:
    logs_dir.mkdir(parents=True, exist_ok=True)
    # Windows 上旧日志可能仍被 AirtestIDE 或上一次进程占用；每次运行使用
    # 独立文件，既避免文件锁，也便于按一次运行完整排查。
    run_id = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    log_file = logs_dir / f"wzrybot_{run_id}.log"
    handlers: list[logging.Handler] = [logging.StreamHandler()]
    try:
        handlers.append(logging.FileHandler(log_file, encoding="utf-8"))
    except OSError as exc:
        # 素材预检仍可继续；真实运行前应修复目录权限以保留文件日志。
        logging.getLogger(__name__).warning("无法创建日志文件，将只输出到控制台: %s", exc)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        handlers=handlers,
        force=True,
    )
    return log_file
