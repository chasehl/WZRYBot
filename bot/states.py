"""状态定义与识别优先级。"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Optional, Tuple


class BotState(str, Enum):
    START_SCREEN = "启动页"
    LOBBY = "大厅"
    MODE_SELECTION = "模式选择"
    ROOM = "匹配房间"
    MATCH_CONFIRMATION = "匹配确认"
    HERO_SELECTION = "英雄选择"
    IN_GAME = "游戏中"
    RESULT = "结算页"
    HEALTH_SYSTEM = "健康系统"
    POPUP = "普通弹窗"
    ERROR = "异常页"
    UNKNOWN = "未知页面"


@dataclass(frozen=True)
class StateProbe:
    """用一个页面特征模板判断当前状态。"""

    state: BotState
    template_name: str


# 越需要抢占正常流程的状态越靠前。异常页必须先于所有普通页面判断。
STATE_PROBES: Tuple[StateProbe, ...] = (
    StateProbe(BotState.HEALTH_SYSTEM, "health_system_reminder"),
    StateProbe(BotState.POPUP, "resource_download_cancel"),
    StateProbe(BotState.POPUP, "lobby_screen_continue"),
    StateProbe(BotState.POPUP, "lobby_click_continue"),
    StateProbe(BotState.POPUP, "popup_close_event"),
    StateProbe(BotState.POPUP, "popup_close"),
    StateProbe(BotState.RESULT, "back_room"),
    StateProbe(BotState.RESULT, "result_victory_title"),
    StateProbe(BotState.RESULT, "result_continue_3"),
    StateProbe(BotState.RESULT, "result_continue_2"),
    StateProbe(BotState.RESULT, "result_continue_victory"),
    StateProbe(BotState.RESULT, "result_continue_1"),
    StateProbe(BotState.HERO_SELECTION, "hero_confirm"),
    StateProbe(BotState.HERO_SELECTION, "hero_confirm_any"),
    StateProbe(BotState.MATCH_CONFIRMATION, "accept_match"),
    StateProbe(BotState.ROOM, "start_match"),
    StateProbe(BotState.MODE_SELECTION, "start_practice"),
    StateProbe(BotState.MODE_SELECTION, "bronze_difficulty"),
    StateProbe(BotState.MODE_SELECTION, "quick_mode"),
    StateProbe(BotState.MODE_SELECTION, "ai_mode"),
    StateProbe(BotState.MODE_SELECTION, "mode_5v5"),
    StateProbe(BotState.LOBBY, "battle"),
    StateProbe(BotState.START_SCREEN, "start_game"),
)


@dataclass(frozen=True)
class Detection:
    state: BotState
    template_name: Optional[str]
    position: Optional[Tuple[int, int]]
