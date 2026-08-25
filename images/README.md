# 图片模板采集规范

当前目录不提供占位 PNG。假图片会让预检通过却导致运行时误判，因此必须从目标手机的实际游戏画面采集。

已从 `capture.air` 整理出的单局模板：

- `health_system_reminder.png`：健康系统“呵护双眼，请您休息一下”标题；命中后立即停止循环并关闭游戏
- `health_system_forced.png`（可选）：后续遇到实际强制下线页时补充
- `start_game.png`：登录启动页的开始游戏按钮
- `resource_download_cancel.png`：非 Wi-Fi 环境下动态资源下载提示的取消按钮；只允许在登录阶段点击
- `popup_close.png`：登录后公告关闭按钮；只允许在进入大厅前使用
- `guide_next.png`：多页教学弹窗的下一页箭头；允许连续出现
- `acknowledge.png`：各类“我知道啦”确认按钮；允许连续出现
- `new_account_gift_page.png`：新号“开局送英雄”页面锚点
- `new_account_back.png`：仅在命中上述页面锚点后点击的左上返回按钮
- `battle.png`：大厅“对战”入口
- `mode_5v5.png`：5v5 模式入口
- `ai_mode.png`：人机模式入口
- `quick_mode.png`：人机快速模式入口
- `quick_mode_alt.png`：快速模式另一种亮/暗、已选/未选外观
- `bronze_difficulty.png`：难度 1 / 倔强青铜 III
- `start_practice.png`：开始练习
- `start_match.png`：房间中的开始匹配
- `accept_match.png`：匹配成功后的确认
- `hero_confirm.png`：英雄“确定”按钮的形状模板；脚本再检测按钮区域的金色占比，灰色只观察，亮色每次出现都会点击
- `hero_tab.png`（可选）：只框选左上角“英雄”文字及其下方蓝色高亮线，不包含任何英雄头像；脚本以它为锚点，相对点击正下方第一张卡片
- `result_continue_1.png`、`result_continue_2.png`、`result_continue_3.png`：三层结算继续提示
- `back_room.png`：结算后返回房间

采集原则：

1. 固定手机分辨率、显示缩放、游戏画质和界面语言。
2. 在 AirtestIDE 中用“插入截图”框选，范围要包含辨识度高的文字或图形，但不要截入会变化的倒计时、昵称和战绩。
3. 同一按钮在亮/暗、已选/未选状态外观差异较大时，后续阶段增加 `*_alt.png`，不要用过低阈值硬匹配。
4. 每张图采集后，至少在对应页面连续执行 10 次 `exists(Template(...))` 验证稳定性。
5. 当前还没有网络重连、健康系统强制下线和游戏闪退后的页面模板；这些要在稳定性阶段单独采集。

已知弹窗可以任意顺序、任意数量重复出现，状态机都会先处理再继续业务步骤。
未知弹窗不会盲点；超时截图后应为它增加独立的“页面锚点 + 动作按钮”模板和规则。
通用返回模板只在开始游戏后、等待大厅“对战”入口时启用；进入对战流程后禁用。
