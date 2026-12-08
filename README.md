# WZRYBot

基于 Python、Airtest 和 ADB 的 Android 视觉自动化脚本，用于在 MuMu 模拟器
中自动重复完成《王者荣耀》5v5 人机快速模式，刷账号等级经验，辅助完成
师徒任务中的等级与对局要求。脚本不修改游戏客户端、不读取游戏内存、不做
逆向，仅通过模拟器或手机截图、图片模板匹配和 ADB 点击推动页面流程。

当前版本已经支持从启动页进入游戏、处理新号常见弹窗、选择人机快速模式、
开始匹配、确认匹配、尝试选择第一个英雄、等待对局结束、处理多层结算页并
返回房间循环。

> [!WARNING]
> 自动化操作可能违反游戏服务条款并导致账号处罚。请只在你有权控制的设备
> 和测试账号上使用，并自行承担账号风险。本项目不会绕过健康系统，也不会
> 自动切换账号。

## 设备方案与代码关系

项目最初使用 USB 数据线连接 Android 手机，后来增加并实测了 MuMu 模拟器。
当前以 **MuMu 模拟器为默认主方案**，USB 手机作为兼容备选方案保留。

这不是两套业务代码。两种设备共用同一套 Python/Airtest 流程，包括状态机、
弹窗处理、英雄选择、对局等待、结算、循环控制、健康系统检测和日志。运行时
只根据 `--profile` 切换设备连接配置和图片模板目录：

| 项目 | MuMu 模拟器（默认） | USB Android 手机（备选） |
|---|---|---|
| 启动参数 | `--profile mumu`，可省略 | `--profile phone` |
| ADB 连接 | 本机 TCP 端口，如 `127.0.0.1:16384` | USB 调试设备序列号 |
| 设备启动 | 可由 `mumu-cli` 自动启动实例 | 用户手动连接并解锁手机 |
| 图片模板 | `images_mumu/` | `images/` |
| 业务状态机 | 共用 `bot/state_machine.py` | 共用 `bot/state_machine.py` |

之所以保留两套图片目录，是因为模拟器和手机的分辨率、缩放及渲染效果可能
不同；模板不同不代表流程代码不同。已经删除的按键精灵版本才是另一套实现，
当前仓库不再包含或维护它。

## 功能概览

- 纯图片识别，不依赖业务固定坐标
- 采用有界状态机，根据实际页面决定下一步
- 支持5v5人机快速模式的完整单局流程
- 以“英雄”标签为锚点，尝试点击其下方第一张英雄卡片
- 区分英雄确定按钮的亮色和灰色状态
- 处理数量不固定的关闭按钮、返回页、下一页和“我知道啦”弹窗
- 处理多种“点击屏幕继续”“点击继续”和返回房间结算页
- 快速模式已选中时可跳过重复点击
- 局内只检查结算锚点和前台状态，不进行游戏操作
- 默认最长循环6小时，也可在启动时选择时长
- 支持安全暂停、继续、查看状态和结束
- 健康系统页面具有最高优先级，命中后停止循环并关闭游戏
- 每次运行生成独立日志和循环摘要报告
- 连续异常达到上限后自动停止并保留诊断截图
- 为后续“达到18级自动停止”预留扩展接口，目前未启用

## 运行流程

```mermaid
flowchart LR
    A[启动游戏] --> B[清理登录与大厅弹窗]
    B --> C[进入5v5人机快速模式]
    C --> D[开始匹配]
    D --> E[确认匹配]
    E --> F[尝试选择第一个英雄]
    F --> G[确认英雄或等待自动推进]
    G --> H[对局中等待]
    H --> I[逐页处理结算]
    I --> J[返回房间]
    J --> C
    B -.检测到.-> K[健康系统终止]
    C -.检测到.-> K
    I -.检测到.-> K
```

所有等待都有超时边界。脚本不会使用 `sleep(600)` 假设一局固定时长，而是
定期检查页面；出现结算锚点后立即进入结算流程。

## 环境要求

推荐环境：

- Windows 10 或 Windows 11
- Windows 版 MuMu 模拟器；使用备选方案时需 Android 手机和 USB 数据线
- Python 3.11
- Airtest 1.4.3
- ADB（Android Debug Bridge）
- AirtestIDE，可选，仅用于采集和调试图片模板

MuMu 主方案通过官方 CLI 和 Airtest 的 ADB 链路连接，不要求手机开启 USB
调试。使用 USB 手机方案时，如果 PowerShell 提示找不到 `adb`，请安装 Google
Android SDK Platform-Tools 并加入系统 `PATH`，确保终端能够执行
`adb devices`。独立安装 Platform-Tools 也有助于排查模拟器连接问题。

### 为什么推荐 Python 3.11

本项目固定使用 `airtest==1.4.3`。该版本依赖 `numpy<2.0`，而 Python 3.13
不能直接使用对应的旧版 NumPy 组合，因此建议创建独立的 Python 3.11 环境，
不要直接使用本机 Python 3.13 安装依赖。

## 安装

克隆或下载仓库后，进入项目目录：

```powershell
cd WZRYBot
```

### 方法一：使用 Conda（推荐）

```powershell
conda create -n wzrybot python=3.11 -y
conda run -n wzrybot python -m pip install -r requirements.txt
```

### 方法二：使用 Python 3.11 虚拟环境

```powershell
py -3.11 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

依赖文件目前只固定 Airtest，Airtest 会安装所需的 Python 依赖：

```text
airtest==1.4.3
```

## MuMu 模拟器版

MuMu 是当前默认运行配置，不需要手机、USB 线或手机 USB 调试。Airtest 仍在
电脑上的 Python 主进程中运行，通过 MuMu 的本机 ADB TCP 端口控制模拟器。
USB 手机版作为兼容配置保留，继续使用独立的 `images/` 素材。

当前已在本机实测：

- MuMu 版本 `5.24.5.3354`，实例编号 `0`
- 自动发现 `D:\01_Application\MuMuPlayer\nx_main\mumu-cli.exe`
- 自动连接 `127.0.0.1:16384`
- 游戏包 `com.tencent.tmgp.sgame`，横屏截图 `1920 × 1092`
- Airtest 截图、旧模板缩放识别和实际点击均已通过

先做一次不点击游戏页面的环境检查：

```powershell
conda run --no-capture-output -n wzrybot python -u main.py --check-device
```

再旁观运行一局：

```powershell
conda run --no-capture-output -n wzrybot python -u main.py --run-once
```

单局确认正常后启用交互式循环：

```powershell
conda run --no-capture-output -n wzrybot python -u main.py --cli
```

默认使用实例 `0`。多开时可添加 `--mumu-index 1`；自动发现失败时添加：

```powershell
--mumu-cli "D:\01_Application\MuMuPlayer\nx_main\mumu-cli.exe"
```

脚本会复用已经运行的实例，且不会在结束时关闭它。如果实例是本次脚本自动
启动的，程序结束时才会自动关闭；添加 `--keep-emulator-open` 可让它继续运行。
模拟器模板单独存放在 `images_mumu/`，后续调整不会影响手机版模板。

## USB 手机兼容方案

只有使用 `--profile phone` 时才需要执行本节操作。它与 MuMu 主方案共用状态机，
但使用 `images/` 中的手机版模板。

不同品牌手机的菜单名称会略有差异，通常按以下步骤操作：

1. 打开手机“设置”中的“关于手机”。
2. 连续点击“版本号”或“系统版本”约7次，直到提示已进入开发者模式。
3. 返回设置，打开“系统与更新”或“更多设置”中的“开发者选项”。
4. 开启“USB 调试”。部分手机还需要开启“USB 调试（安全设置）”。
5. 用数据线连接电脑，USB 用途选择“文件传输”。
6. 手机弹出“是否允许 USB 调试”时选择允许；个人电脑可勾选始终允许。

在 PowerShell 中检查连接：

```powershell
adb devices
```

正常结果类似：

```text
List of devices attached
ABC123456789    device
```

如果显示 `unauthorized`，请解锁手机并接受 USB 调试授权；如果列表为空，
请检查数据线、USB 模式、手机驱动和 ADB 安装。

## AirtestIDE 的用途

AirtestIDE 不是脚本的启动器。正式运行时执行的是 `main.py`，它会导入
Airtest 并按所选配置自动连接手机或 MuMu。

AirtestIDE 主要用于：

- 查看手机或模拟器实时画面
- 录制一次人工流程
- 截取按钮或页面锚点模板
- 调试单张模板的匹配区域和阈值

仓库中的 `capture.air/` 是原始录制参考，生产流程不会自动执行其中的
`capture.py`。真正的状态机代码位于 `bot/`。

## 图片模板

手机版运行依赖 `images/`，模板最初采集于 `2800 × 1272` 的横屏设备；MuMu
模式运行依赖 `images_mumu/`，其中关键模板已按 `1920 × 1092` 模拟器画面重新
采集，其余模板由 Airtest 按记录分辨率缩放。不同分辨率、显示缩放、游戏画质
或界面版本可能导致匹配失败，这时只需更新对应设备目录中的模板。

采集时应遵循以下原则：

1. 固定手机分辨率、显示缩放、游戏画质和界面语言。
2. 截取稳定文字或图形，不要包含昵称、倒计时、战绩等动态内容。
3. 同一按钮存在亮色、灰色、选中和未选中外观时，分别保存模板。
4. 页面内容会变化时，使用稳定的关闭按钮或标题作为锚点。
5. 未知弹窗使用“页面锚点 + 动作按钮”的独立规则，不盲点屏幕。

模板说明参见 [images_mumu/README.md](images_mumu/README.md) 和
[images/README.md](images/README.md)。

检查必需模板是否齐全：

```powershell
conda run -n wzrybot python main.py --validate-only

# 检查兼容的USB手机版模板
conda run -n wzrybot python main.py --profile phone --validate-only
```

预检只能确认文件存在，不能证明模板适合当前手机。首次运行仍建议旁观验证。

## 使用方法

### 1. 识别当前页面

手机已经打开游戏时：

```powershell
conda run --no-capture-output -n wzrybot python -u main.py --detect
```

需要先启动游戏再识别时：

```powershell
conda run --no-capture-output -n wzrybot python -u main.py --launch --detect
```

### 2. 单局测试

建议先执行单局流程，旁观确认所有点击和结算都正常：

```powershell
conda run --no-capture-output -n wzrybot python -u main.py --run-once
```

脚本完成一局并返回房间后退出。单局模式会在当前终端显示完整日志，不会打开
第二个详细日志窗口。

### 3. 交互式循环（推荐）

```powershell
conda run --no-capture-output -n wzrybot python -u main.py --cli
```

启动后输入最长运行时长，例如：

```text
6h
90m
3600s
```

直接按回车使用默认值6小时。确认后输入 `start` 或直接按回车开始。

### 4. 直接指定循环时长

```powershell
# 默认6小时
conda run --no-capture-output -n wzrybot python -u main.py --loop

# 运行2小时
conda run --no-capture-output -n wzrybot python -u main.py --loop --duration 2h

# 运行90分钟，最多完成3局
conda run --no-capture-output -n wzrybot python -u main.py --loop --duration 90m --max-matches 3
```

首次测试多局循环时，推荐增加 `--max-matches 2`。

## 双窗口控制台

循环模式采用一个 Python 主进程和两个显示窗口，不拆分 Airtest 状态机：

- **WZRYBot 控制台**：显示摘要并接收命令，Airtest 仍在这个 Python 主进程中运行。
- **WZRYBot 详细日志**：自动打开的 PowerShell 窗口，只通过
  `Get-Content -Wait` 实时读取本次日志，不执行识图，也不参与命令控制。

主控制窗口示例：

```text
WZRYBot 控制台

状态：第 3 局 · 对局中
完成：2 局
运行：00:24:18 / 06:00:00
剩余：05:35:42
暂停：运行中
停止原因：—
最近事件：英雄已确定，等待比赛结束

命令：pause | resume | status | stop
控制>
```

可用命令：

| 命令 | 简写 | 作用 |
|---|---|---|
| `pause` | `p` | 请求安全暂停；正在对局时会在本局完成并返回房间后暂停 |
| `resume` | `r` | 从房间继续下一局 |
| `status` | `st` | 立即刷新当前状态 |
| `stop` | `s` | 请求安全结束；正在对局时会完成当前局后退出 |

暂停时间不计入有效运行时长。第一次按 `Ctrl+C` 等同安全结束；再次按
`Ctrl+C` 会立即中断。

详细日志窗口的关闭规则：

- 达到运行时长、达到最大局数或安全执行 `stop`：保留10秒后自动关闭。
- 健康系统、连续异常或启动失败：保持打开，方便查看原因。
- 手动关闭详细窗口不会影响主脚本。

## 命令行参数

| 参数 | 说明 |
|---|---|
| `--profile mumu/phone` | 选择MuMu模拟器或USB手机版，默认 `mumu` |
| `--mumu-index 0` | 选择MuMu多开实例编号 |
| `--mumu-cli 路径` | 手动指定 `mumu-cli.exe` |
| `--keep-emulator-open` | 结束后保留本次由脚本启动的MuMu实例 |
| `--check-device` | 只检查ADB、游戏安装和显示信息，不操作页面 |
| `--validate-only` | 只检查当前配置的必需图片模板，不连接设备 |
| `--launch` | 连接后先启动游戏 |
| `--detect` | 只识别当前页面 |
| `--detect-timeout 秒数` | 设置页面识别等待时间 |
| `--run-once` | 执行一局并返回房间后退出 |
| `--cli` | 交互式选择时长并启用控制台 |
| `--loop` | 直接进入循环模式 |
| `--duration 2h` | 设置有效运行时长，支持 `h`、`m`、`s` |
| `--max-matches 3` | 设置最多完成局数 |

查看程序内置帮助：

```powershell
python main.py --help
```

## 多设备和渠道包配置

USB 手机配置的默认设备 URI：

```text
Android:///?cap_method=ADBCAP&ori_method=ADBORI
```

MuMu 配置会自动从官方 CLI 获取当前实例的本机 ADB 端口。`ADBCAP + ADBORI`
用于兼容当前测试的 Android 15 手机。多台手机同时连接时，
先运行 `adb devices` 获取序列号，再在当前 PowerShell 会话中设置：

```powershell
$env:WZRY_DEVICE_URI = "Android://127.0.0.1:5037/你的设备序列号?cap_method=ADBCAP&ori_method=ADBORI"
```

默认应用包名为 `com.tencent.tmgp.sgame`。渠道包不同时设置：

```powershell
$env:WZRY_PACKAGE_NAME = "实际包名"
```

其他可选环境变量：

| 环境变量 | 默认值 | 说明 |
|---|---:|---|
| `WZRY_LOOP_HOURS` | `6` | 默认循环小时数 |
| `WZRY_POLL_INTERVAL` | `1` | 普通页面轮询间隔，单位秒 |
| `WZRY_GAME_POLL_INTERVAL` | `5` | 局内结算检查间隔，单位秒 |
| `WZRY_MATCH_WORKERS` | `4` | 同一帧候选模板并行匹配数 |
| `WZRY_FIND_TIMEOUT` | `0.5` | 单模板匹配超时，单位秒 |
| `WZRY_MAX_FAILURES` | `3` | 连续单局异常停止阈值 |

环境变量只影响当前 PowerShell 会话，关闭窗口后需要重新设置。

## 健康系统处理

健康系统模板的识别优先级高于普通“确定”、关闭按钮和业务按钮。命中后脚本会：

1. 保存现场截图。
2. 停止开始新对局。
3. 结束循环并记录停止原因。
4. 关闭游戏。
5. 保留详细日志窗口供人工查看。

脚本不会点击帮助、前往营地等按钮绕过限制，也不会自动换区或换账号。
不同区服共享健康系统时长的问题应由用户手动处理。

## 日志和报告

每次运行都会尝试创建独立日志：

```text
logs/wzrybot_YYYYMMDD_HHMMSS_microseconds.log
```

超时或异常时，现场截图也保存在 `logs/`。循环结束后生成摘要：

```text
reports/loop_summary_YYYYMMDD_HHMMSS.json
```

日志、截图和报告默认被 `.gitignore` 排除，不会误上传到 GitHub。

当终端最后只显示：

```text
ERROR conda.cli.main_run:execute(...): conda run ... failed
```

这通常只是 Conda 的最后一行汇总。真正原因位于它之前的日志，或本次
`logs/wzrybot_*.log` 和保留下来的详细日志窗口中。

## 常见问题

### `adb devices` 显示 `unauthorized`

解锁手机，撤销后重新授权 USB 调试。仍无弹窗时可关闭再打开 USB 调试，
然后重新插拔数据线。

### 脚本启动游戏后不点击按钮

常见原因是模板与当前分辨率、画质、界面版本或按钮状态不同。先执行
`--detect`，再查看详细日志中的匹配结果；使用 AirtestIDE 从当前手机重新
采集对应模板，不要通过大幅降低阈值强行匹配。

### “开始游戏”识别很慢

确认 `start_game.png` 只包含稳定按钮区域，并检查手机截图方向是否正确。
本项目默认使用 `ADBCAP + ADBORI`，兼容性更高但截图速度可能慢于 Minicap。

### 英雄卡片可以变化，怎样选择第一个英雄

`hero_tab.png` 只识别左上角固定的“英雄”标签。命中后脚本根据模板锚点
向下偏移，点击第一张英雄卡片，因此不依赖具体英雄头像。卡片不可用时会
等待系统自动选择。

### 英雄确定按钮是灰色

脚本先按形状找到按钮，再判断区域内金色像素比例。灰色按钮只观察不点击；
按钮重新变亮时会再次点击。页面被队友操作或倒计时自动推进后，脚本继续
进入局内等待。

### 结算页没有继续

结算页背景会随英雄和奖励变化，模板应尽量只截取稳定文字或标题。检查
`result_victory_title.png`、`result_continue_*.png` 和 `back_room.png` 是否
适配当前界面，并查看超时现场截图。

### 出现新的弹窗或新的 X

完全未知的页面不能保证只凭“像 X”就安全关闭，因为相同图形可能属于业务
页面。建议从现场截图采集稳定页面锚点和目标按钮，在 `config.py` 中登记模板，
再在 `OverlayResolver` 中增加受限规则。

### 详细日志 PowerShell 窗口没有打开

确认正在使用 Windows PowerShell/终端运行 `--cli` 或 `--loop`，并检查
`logs/` 是否可写。`--run-once` 本来就只在当前终端显示日志。

## 项目结构

```text
WZRYBot/
├── main.py                    # 程序入口和命令行参数
├── config.py                  # 设备、超时和模板配置
├── requirements.txt
├── README.md
├── PROJECT_DESIGN.md          # 状态机和恢复策略设计
├── bot/
│   ├── airtest_gateway.py     # ADB/Airtest、截图、匹配和点击封装
│   ├── cli_control.py         # 主控制面板和日志事件映射
│   ├── detail_log_window.py   # 详细 PowerShell 日志窗口
│   ├── logging_config.py      # 独立文件日志和终端日志分流
│   ├── loop_runner.py         # 多局循环、时长、暂停和报告
│   ├── mumu_runtime.py        # MuMu实例启动、ADB连接和安全关闭
│   ├── overlay_resolver.py    # 弹窗与健康系统优先处理
│   ├── state_detector.py      # 当前页面识别
│   ├── state_machine.py       # 单局状态机
│   └── states.py              # 状态定义
├── capture.air/               # AirtestIDE 原始录制参考
├── images_mumu/               # MuMu默认配置使用的图片模板
├── images/                    # USB手机版兼容模板
├── logs/                      # 运行日志和异常截图，内容不提交
├── reports/                   # 循环摘要，内容不提交
└── tests/                     # 单元测试
```

更详细的设计说明参见 [PROJECT_DESIGN.md](PROJECT_DESIGN.md)。

## 测试

不连接任何手机或模拟器即可运行单元测试：

```powershell
conda run -n wzrybot python -m unittest discover -s tests -v
```

当前测试覆盖模板并行识别、亮/灰按钮判断、相对锚点点击、弹窗优先级、
健康系统终止、英雄选择、结算恢复、循环时长、安全暂停、双窗口日志和主控制
面板等关键行为。

仓库同时提供 `.github/workflows/tests.yml`。推送或提交 Pull Request 时，
GitHub Actions 会在 Windows + Python 3.11 环境运行测试，并分别预检 MuMu 与
USB 手机版模板。

## 当前边界和后续计划

当前未实现：

- 读取账号等级并在18级自动停止
- 自动登录或自动切换账号/区服
- 绕过健康系统或强制下线
- 局内英雄操作
- 对所有未来未知弹窗进行无条件通用点击
- 网络断线页面的完整自动恢复

建议后续按实际现场截图逐项扩展网络重连、强制下线页面和更稳定的局内锚点。
目标等级检测可通过 `LoopRunner` 已预留的 `goal_check` 回调接入。

## 声明

本项目与腾讯、天美工作室群、王者荣耀及 Airtest 官方无隶属或授权关系。
