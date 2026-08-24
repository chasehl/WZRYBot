"""项目入口：素材预检、页面诊断和可控的单局流程。"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path
from typing import Sequence

from bot.airtest_gateway import AirtestGateway, RuntimeDependencyError, TemplateRegistry
from bot.logging_config import configure_logging
from bot.state_detector import StateDetector
from bot.state_machine import SingleMatchRunner
from config import TEMPLATES, load_config


LOGGER = logging.getLogger(__name__)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="WZRYBot 页面诊断与单局运行入口")
    parser.add_argument(
        "--validate-only",
        action="store_true",
        help="只检查图片素材，不连接手机",
    )
    parser.add_argument(
        "--launch",
        action="store_true",
        help="连接后先启动王者荣耀",
    )
    parser.add_argument(
        "--run-once",
        action="store_true",
        help="启动游戏并执行一局，完成后返回房间并退出",
    )
    parser.add_argument(
        "--detect-timeout",
        type=float,
        default=None,
        help="等待识别已知页面的秒数",
    )
    return parser


def format_missing(paths: Sequence[Path]) -> str:
    return "\n".join(f"  - {path}" for path in paths)


def run(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    config = load_config()
    configure_logging(config.logs_dir)
    registry = TemplateRegistry(config.images_dir, TEMPLATES)

    missing = registry.missing_required()
    if missing:
        LOGGER.error("缺少 %d 个图片模板:\n%s", len(missing), format_missing(missing))
        LOGGER.error("请先按 images/README.md 在同一台目标手机上采集模板")
        return 2
    if args.validate_only:
        LOGGER.info("图片素材检查通过，共 %d 个模板", len(TEMPLATES))
        return 0

    gateway = AirtestGateway(config, registry)
    try:
        gateway.connect()
        gateway.ensure_app_installed()
        fresh_launch = False
        if (args.launch or args.run_once) and not gateway.is_app_foreground():
            gateway.start_app()
            fresh_launch = True

        if args.run_once:
            SingleMatchRunner(gateway).run(fresh_launch=fresh_launch)
            return 0

        timeout = args.detect_timeout or config.detect_timeout
        detection = StateDetector(gateway).wait_until_recognized(timeout)
        LOGGER.info(
            "当前页面=%s，命中模板=%s，坐标=%s",
            detection.state.value,
            detection.template_name,
            detection.position,
        )
        return 0
    except (RuntimeDependencyError, OSError, RuntimeError) as exc:
        LOGGER.error("启动检查失败: %s", exc)
        return 1
    except KeyboardInterrupt:
        LOGGER.warning("用户已停止程序")
        return 130


if __name__ == "__main__":
    sys.exit(run())
