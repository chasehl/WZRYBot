"""项目入口：交互式控制台、循环运行、单局测试和页面诊断。"""

from __future__ import annotations

import argparse
import logging
import os
import signal
import sys
from dataclasses import replace
from pathlib import Path
from typing import Sequence

from bot.airtest_gateway import AirtestGateway, RuntimeDependencyError, TemplateRegistry
from bot.cli_control import (
    CommandListener,
    ProgressLogHandler,
    is_interactive_stdin,
    prompt_duration,
    wait_for_start,
)
from bot.detail_log_window import DetailLogWindow
from bot.logging_config import configure_logging, mute_console_logging
from bot.loop_runner import LoopRunner, RunControl, parse_duration, save_summary
from bot.mumu_runtime import MuMuRuntime
from bot.state_detector import StateDetector
from bot.state_machine import SingleMatchRunner
from config import load_config, templates_for_profile


LOGGER = logging.getLogger(__name__)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="WZRYBot 交互控制与自动循环入口")
    parser.add_argument(
        "--profile",
        choices=("phone", "mumu"),
        default=os.getenv("WZRY_PROFILE", "mumu"),
        help="运行设备：mumu=MuMu模拟器（默认），phone=USB手机",
    )
    parser.add_argument(
        "--mumu-index",
        type=int,
        default=0,
        help="MuMu多开实例编号，默认0",
    )
    parser.add_argument(
        "--mumu-cli",
        default=None,
        help="可选：mumu-cli.exe 的完整路径",
    )
    parser.add_argument(
        "--keep-emulator-open",
        action="store_true",
        help="程序结束时保留本次自动启动的MuMu实例",
    )
    parser.add_argument(
        "--check-device",
        action="store_true",
        help="检查设备、ADB和游戏安装状态后退出，不执行页面操作",
    )
    parser.add_argument(
        "--validate-only",
        action="store_true",
        help="只检查当前设备配置的图片素材，不连接设备",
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
        "--loop",
        action="store_true",
        help="循环执行对局；默认最长运行6小时",
    )
    parser.add_argument(
        "--cli",
        action="store_true",
        help="启动交互式控制台，可选择时长并暂停/继续/结束",
    )
    parser.add_argument(
        "--duration",
        default=None,
        help="循环有效运行时长，例如 6h、90m；无单位时按小时",
    )
    parser.add_argument(
        "--max-matches",
        type=int,
        default=None,
        help="可选安全上限：最多完成多少局",
    )
    parser.add_argument(
        "--detect",
        action="store_true",
        help="只识别当前页面，不执行对局",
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
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.mumu_index < 0:
        parser.error("--mumu-index 不能小于0")
    config = load_config(args.profile, args.mumu_index)

    explicit_action = any(
        (
            args.validate_only,
            args.check_device,
            args.launch,
            args.run_once,
            args.loop,
            args.cli,
            args.detect,
        )
    )
    interactive = args.cli or (not explicit_action and is_interactive_stdin())
    loop_mode = args.loop or interactive
    log_file = configure_logging(config.logs_dir, control_mode=loop_mode)
    template_specs = templates_for_profile(config.runtime_profile)
    registry = TemplateRegistry(config.images_dir, template_specs)

    missing = registry.missing_required()
    if missing:
        LOGGER.error("缺少 %d 个图片模板:\n%s", len(missing), format_missing(missing))
        LOGGER.error("请先按 %s 中的说明补齐模板", config.images_dir / "README.md")
        return 2
    if args.validate_only:
        LOGGER.info("图片素材检查通过，共 %d 个模板", len(template_specs))
        return 0

    duration_seconds = 0.0
    if loop_mode:
        if args.max_matches is not None and args.max_matches <= 0:
            LOGGER.error("--max-matches 必须大于0")
            return 2
        try:
            if interactive and args.duration is None:
                duration_seconds = prompt_duration(config.default_loop_hours)
            else:
                duration_seconds = parse_duration(
                    args.duration or f"{config.default_loop_hours:g}h"
                )
        except ValueError as exc:
            LOGGER.error("运行时长无效: %s", exc)
            return 2
        if interactive:
            try:
                wait_for_start()
            except KeyboardInterrupt:
                LOGGER.info("已取消启动")
                return 0

    gateway: AirtestGateway | None = None
    mumu_runtime: MuMuRuntime | None = None
    should_stop_app = False
    control: RunControl | None = None
    progress_handler: ProgressLogHandler | None = None
    detail_window: DetailLogWindow | None = None
    command_listener: CommandListener | None = None
    close_detail_normally = False

    if loop_mode:
        control = RunControl()
        progress_handler = ProgressLogHandler(control)
        logging.getLogger().addHandler(progress_handler)
        detail_window = DetailLogWindow.open(log_file)
        if config.runtime_profile == "mumu":
            control.update_progress(phase="启动模拟器", event="正在连接MuMu模拟器")
        else:
            control.update_progress(phase="连接设备", event="正在连接手机")
        if is_interactive_stdin():
            mute_console_logging()
            command_listener = CommandListener(control, duration_seconds)
            command_listener.start()

    try:
        if config.runtime_profile == "mumu":
            mumu_runtime = MuMuRuntime.discover(
                vm_index=args.mumu_index,
                explicit_path=args.mumu_cli,
            )
            device_uri = mumu_runtime.ensure_started()
            # 显式设备地址仍具有最高优先级，便于排查特殊ADB环境。
            if "WZRY_DEVICE_URI" not in os.environ:
                config = replace(config, device_uri=device_uri)
            LOGGER.info(
                "MuMu运行配置就绪：实例=%d，设备=%s",
                args.mumu_index,
                config.device_uri,
            )

        gateway = AirtestGateway(config, registry)
        gateway.connect()
        gateway.ensure_app_installed()
        if control is not None:
            device_name = "MuMu模拟器" if config.runtime_profile == "mumu" else "手机"
            control.update_progress(phase="启动游戏", event=f"{device_name}连接成功")

        if args.check_device:
            display = gateway.display_info()
            LOGGER.info(
                "设备检查通过：配置=%s，游戏包=%s，前台=%s，显示=%s",
                config.runtime_profile,
                config.package_name,
                gateway.top_activity() or "无",
                display,
            )
            return 0

        fresh_launch = False
        if (args.launch or args.run_once or loop_mode) and not gateway.is_app_foreground():
            gateway.start_app()
            fresh_launch = True

        if args.run_once:
            SingleMatchRunner(gateway).run(fresh_launch=fresh_launch)
            return 0

        if loop_mode:
            should_stop_app = True
            assert control is not None

            interrupt_count = 0
            previous_sigint = signal.getsignal(signal.SIGINT)

            def handle_sigint(signum: int, frame: object) -> None:
                del signum, frame
                nonlocal interrupt_count
                interrupt_count += 1
                if interrupt_count == 1:
                    control.request_stop()
                    LOGGER.warning(
                        "已请求安全结束；当前局完成后退出。再次 Ctrl+C 将立即中断"
                    )
                    return
                raise KeyboardInterrupt

            signal.signal(signal.SIGINT, handle_sigint)
            try:
                summary = LoopRunner(
                    gateway,
                    control,
                    duration_seconds,
                    max_matches=args.max_matches,
                    goal_check=None,  # 预留等级18等后续目标检测
                ).run(fresh_launch=fresh_launch)
            finally:
                signal.signal(signal.SIGINT, previous_sigint)

            report = save_summary(summary, config.reports_dir)
            LOGGER.info(
                "循环结束：原因=%s，完成=%d局，有效运行=%.0f秒，报告=%s",
                summary.stop_reason,
                summary.completed_matches,
                summary.active_seconds,
                report,
            )
            close_detail_normally = summary.stop_reason in {
                "达到运行时长",
                "达到最大局数",
                "用户结束",
                "达到目标条件",
            }
            return 1 if summary.stop_reason == "连续异常" else 0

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
        if control is not None and not control.snapshot(duration_seconds).finished:
            control.mark_finished("异常停止", str(exc))
        return 1
    except KeyboardInterrupt:
        LOGGER.warning("用户已立即停止程序")
        if control is not None and not control.snapshot(duration_seconds).finished:
            control.mark_finished("用户立即停止")
        close_detail_normally = loop_mode
        return 130
    finally:
        if should_stop_app and gateway is not None:
            try:
                gateway.stop_app()
                LOGGER.info("游戏已关闭")
            except Exception:
                close_detail_normally = False
                LOGGER.exception("关闭游戏失败")
        if command_listener is not None:
            command_listener.join(timeout=1.0)
        if detail_window is not None:
            if close_detail_normally:
                detail_window.close_after(10.0)
            else:
                stop_reason = (
                    control.snapshot(duration_seconds).stop_reason
                    if control is not None
                    else ""
                )
                if stop_reason == "健康系统终止":
                    LOGGER.warning("健康系统终止，详细日志窗口保持打开")
                else:
                    LOGGER.warning("异常结束，详细日志窗口保持打开以便排查")
        if progress_handler is not None:
            logging.getLogger().removeHandler(progress_handler)
        if mumu_runtime is not None and not args.keep_emulator_open:
            try:
                mumu_runtime.shutdown_if_started_here()
            except Exception:
                LOGGER.exception("关闭MuMu模拟器失败")


if __name__ == "__main__":
    sys.exit(run())
