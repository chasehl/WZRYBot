"""项目配置与图片模板清单。"""

from __future__ import annotations

import os
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Dict, Iterable, Optional, Tuple


PROJECT_ROOT = Path(__file__).resolve().parent


@dataclass(frozen=True)
class TemplateSpec:
    """单个 Airtest 图片模板的匹配参数。"""

    name: str
    filename: str
    threshold: float = 0.82
    required: bool = True
    record_pos: Optional[Tuple[float, float]] = None
    resolution: Optional[Tuple[int, int]] = None
    rgb: bool = False
    scales: Optional[Tuple[float, ...]] = None
    search_region: Optional[Tuple[float, float, float, float]] = None
    # 命中锚点后，把点击位置移动屏幕宽/高的对应比例。
    click_offset: Optional[Tuple[float, float]] = None
    # 按钮先用灰度形状定位，再用区域内金色像素比例判断是否可点击。
    min_gold_fraction: Optional[float] = None


@dataclass(frozen=True)
class BotConfig:
    """运行时配置；可通过环境变量覆盖设备和应用信息。"""

    project_root: Path
    images_dir: Path
    logs_dir: Path
    reports_dir: Path
    device_uri: str
    package_name: str
    runtime_profile: str = "mumu"
    poll_interval: float = 1.0
    game_poll_interval: float = 5.0
    parallel_match_workers: int = 4
    single_find_timeout: float = 0.5
    detect_timeout: float = 45.0
    launch_timeout: float = 180.0
    action_timeout: float = 60.0
    match_timeout: float = 180.0
    hero_auto_select_timeout: float = 180.0
    game_timeout: float = 30.0 * 60.0
    result_timeout: float = 180.0
    default_loop_hours: float = 6.0
    max_consecutive_failures: int = 3
    max_recovery_attempts: int = 3
    max_overlay_actions: int = 30


TEMPLATES: Tuple[TemplateSpec, ...] = (
    # 健康系统属于终止状态，必须先于所有普通“确定/关闭”弹窗识别。
    TemplateSpec(
        "health_system_reminder",
        "health_system_reminder.png",
        threshold=0.80,
        required=True,
        scales=(0.90, 1.00, 1.10, 1.14, 1.18, 1.25),
        search_region=(0.25, 0.15, 0.80, 0.45),
    ),
    TemplateSpec(
        "health_system_forced",
        "health_system_forced.png",
        0.84,
        False,
    ),
    TemplateSpec("start_game", "start_game.png", 0.86, True, (0.0, 0.13), (2800, 1272)),
    TemplateSpec("resource_download_cancel", "resource_download_cancel.png", 0.88, True, (-0.083, 0.092), (2800, 1272)),
    TemplateSpec("popup_close", "popup_close.png", 0.90, True, (0.346, -0.165), (2800, 1272)),
    TemplateSpec("popup_close_event", "popup_close_event.png", 0.88, True, (0.383, -0.183), (2800, 1272)),
    # 已知 X 模板失败后的受限兜底：多尺度匹配，只搜索屏幕右上区域。
    TemplateSpec(
        "popup_close_generic",
        "popup_close.png",
        0.78,
        True,
        scales=(0.60, 0.75, 0.90, 1.00, 1.15, 1.30, 1.50),
        search_region=(0.55, 0.02, 0.97, 0.35),
    ),
    TemplateSpec("lobby_screen_continue", "lobby_screen_continue.png", 0.86, True, (0.0, 0.198), (2800, 1272)),
    TemplateSpec("lobby_click_continue", "lobby_click_continue.png", 0.86, True, (0.0, 0.171), (2800, 1272)),
    TemplateSpec("guide_next", "guide_next.png", 0.92, True, (0.320, -0.008), (2800, 1272)),
    TemplateSpec("acknowledge", "acknowledge.png", 0.88, False, resolution=(2800, 1272)),
    TemplateSpec("new_account_gift_page", "new_account_gift_page.png", 0.90, True, (0.290, -0.177), (2800, 1272)),
    TemplateSpec("new_account_back", "new_account_back.png", 0.90, True, (-0.417, -0.201), (2800, 1272)),
    TemplateSpec("battle", "battle.png", 0.86, True, (-0.083, 0.119), (2800, 1272)),
    TemplateSpec("mode_5v5", "mode_5v5.png", 0.80, True, (-0.155, 0.0), (2800, 1272)),
    TemplateSpec("ai_mode", "ai_mode.png", 0.84, True, (0.139, 0.147), (2800, 1272)),
    TemplateSpec("quick_mode", "quick_mode.png", 0.84, True, (-0.281, 0.026), (2800, 1272)),
    TemplateSpec("quick_mode_alt", "quick_mode_alt.png", 0.84, False, (-0.281, 0.026), (2800, 1272)),
    TemplateSpec("bronze_difficulty", "bronze_difficulty.png", 0.84, True, (-0.021, -0.119), (2800, 1272)),
    TemplateSpec("start_practice", "start_practice.png", 0.86, True, (0.263, 0.131), (2800, 1272)),
    TemplateSpec("start_match", "start_match.png", 0.86, True, (0.137, 0.188), (2800, 1272)),
    TemplateSpec("accept_match", "accept_match.png", 0.86, True, (-0.001, 0.129), (2800, 1272)),
    # 先按按钮形状定位，再判断金色像素比例；Airtest 自带 rgb=True 对
    # 同一亮色按钮的色调变化过于敏感，实机会把亮色误判成灰色。
    TemplateSpec(
        "hero_confirm",
        "hero_confirm.png",
        0.78,
        True,
        (0.392, 0.192),
        (2800, 1272),
        min_gold_fraction=0.45,
    ),
    TemplateSpec("hero_confirm_any", "hero_confirm.png", 0.78, True, (0.392, 0.192), (2800, 1272)),
    # “英雄”标签内容固定；命中后向正下方移动约 14% 屏幕高度，
    # 点击第一张英雄卡片，避免依赖会变化的英雄头像。
    TemplateSpec(
        "hero_first",
        "hero_tab.png",
        0.88,
        False,
        resolution=(2800, 1272),
        click_offset=(0.0, 0.14),
    ),
    TemplateSpec(
        "hero_selection_anchor",
        "hero_tab.png",
        0.88,
        False,
        resolution=(2800, 1272),
    ),
    # 胜利页手臂会随英雄变化，“胜利”标题本身保持稳定，且整页任意处可继续。
    TemplateSpec("result_victory_title", "result_victory_title.png", 0.90, True, (-0.016, -0.131), (2800, 1272)),
    TemplateSpec("result_continue_1", "result_continue_1.png", 0.84, True, (0.01, 0.194), (2800, 1272)),
    # 同一“胜利”页面的角色背景会变化，保留实机遇到的第二种文字区域模板。
    TemplateSpec("result_continue_victory", "result_continue_victory.png", 0.88, True, (0.0, 0.196), (2800, 1272)),
    # MVP 英雄背景每局会变化。本局实测文字模板置信度约 0.82～0.85。
    TemplateSpec("result_continue_2", "result_continue_2.png", 0.80, True, (-0.003, 0.164), (2800, 1272)),
    TemplateSpec("result_continue_3", "result_continue_3.png", 0.82, True, (0.001, 0.163), (2800, 1272)),
    TemplateSpec("back_room", "back_room.png", 0.88, True, (0.061, 0.183), (2800, 1272)),
)


MUMU_NATIVE_TEMPLATE_NAMES = frozenset(
    {
        "ai_mode",
        "bronze_difficulty",
        "hero_first",
        "hero_selection_anchor",
        "result_victory_title",
        "result_continue_1",
    }
)


def templates_for_profile(profile: str) -> Tuple[TemplateSpec, ...]:
    """为目标设备返回模板参数；MuMu原生截图使用1920x1092参考尺寸。"""

    if profile == "phone":
        return TEMPLATES
    if profile != "mumu":
        raise ValueError(f"未知设备配置: {profile}")
    return tuple(
        replace(spec, resolution=(1920, 1092), record_pos=None)
        if spec.name in MUMU_NATIVE_TEMPLATE_NAMES
        else spec
        for spec in TEMPLATES
    )


def load_config(profile: str = "mumu", mumu_index: int = 0) -> BotConfig:
    """从默认值和环境变量构造配置。"""

    if profile not in {"phone", "mumu"}:
        raise ValueError(f"未知设备配置: {profile}")
    if mumu_index < 0:
        raise ValueError("MuMu实例编号不能小于0")

    if profile == "mumu":
        images_dir = PROJECT_ROOT / "images_mumu"
        logs_dir = PROJECT_ROOT / "logs" / "mumu"
        reports_dir = PROJECT_ROOT / "reports" / "mumu"
        # MuMu 12 第一个实例的默认端口。main.py 启动模拟器后会从
        # mumu-cli 的实时信息中读取实际端口并覆盖此值。
        default_device_uri = (
            "Android://127.0.0.1:5037/"
            f"127.0.0.1:{16384 + mumu_index * 32}"
            "?cap_method=ADBCAP&ori_method=ADBORI"
        )
    else:
        images_dir = PROJECT_ROOT / "images"
        logs_dir = PROJECT_ROOT / "logs"
        reports_dir = PROJECT_ROOT / "reports"
        default_device_uri = "Android:///?cap_method=ADBCAP&ori_method=ADBORI"

    return BotConfig(
        project_root=PROJECT_ROOT,
        images_dir=images_dir,
        logs_dir=logs_dir,
        reports_dir=reports_dir,
        # Android 15 上 pip 版 Minicap 可能无法安装，而 JavaCap 在部分机型上
        # 会返回旋转 90° 的画面。ADBCAP 较慢，但方向正确且兼容性最好。
        device_uri=os.getenv(
            "WZRY_DEVICE_URI",
            default_device_uri,
        ),
        package_name=os.getenv("WZRY_PACKAGE_NAME", "com.tencent.tmgp.sgame"),
        runtime_profile=profile,
        poll_interval=float(os.getenv("WZRY_POLL_INTERVAL", "1")),
        game_poll_interval=float(os.getenv("WZRY_GAME_POLL_INTERVAL", "5")),
        parallel_match_workers=int(os.getenv("WZRY_MATCH_WORKERS", "4")),
        single_find_timeout=float(os.getenv("WZRY_FIND_TIMEOUT", "0.5")),
        default_loop_hours=float(os.getenv("WZRY_LOOP_HOURS", "6")),
        max_consecutive_failures=int(os.getenv("WZRY_MAX_FAILURES", "3")),
    )


def template_map(specs: Iterable[TemplateSpec] = TEMPLATES) -> Dict[str, TemplateSpec]:
    """把模板清单转为按逻辑名称索引的字典。"""

    items = tuple(specs)
    result = {spec.name: spec for spec in items}
    if len(result) != len(items):
        raise ValueError("模板逻辑名称必须唯一")
    return result
