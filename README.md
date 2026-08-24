# WZRYBot

基于 Python、Airtest 和 ADB 的 Android 视觉自动化项目。当前版本可按实机录制模板执行一局，完成后返回房间并退出；尚未开启无人值守循环。

## 当前已完成

- 模板文件预检与独立阈值
- ADB/Airtest 连接和应用安装检查
- 图片识别、一次识图后点击、有界状态等待
- 页面状态模型与异常优先检测
- 标准日志与超时现场截图
- 项目设计和后续状态转移约束
- 实机单局状态机；可优先选择第一个英雄，无法选择时等待系统自动分配
- 灰色英雄“确定”只观察不点击；按钮每次重新变亮都会再次点击
- 同一帧并行识别候选模板，赛前页面默认每 1 秒检查一次
- 登录阶段可取消非 Wi-Fi 环境下的动态资源自动下载提示
- 全流程弹窗清理器：支持任意数量的取消、X、下一页和“我知道啦”
- 支持内容变化的赛事活动页 X，以及可选的“点击屏幕继续”“点击继续”页
- 已知 X 失败时，在安全阶段使用仅限右上区域的多尺度通用 X 兜底
- 新号“开局送英雄”页面识别后安全返回
- 快速模式亮/暗两种外观，并可在难度已出现时跳过重复点击
- 冷启动时优先识别“开始游戏”，不扫描全部流程模板
- 登录清场阶段支持连续返回；识别到大厅“对战”后立即禁用通用返回

## 当前目录

```text
WZRYBot/
├── main.py
├── config.py
├── PROJECT_DESIGN.md
├── capture.air/
├── requirements.txt
├── bot/
│   ├── airtest_gateway.py
│   ├── logging_config.py
│   ├── state_detector.py
│   └── states.py
├── images/
├── logs/
└── reports/
```

## 环境准备

建议使用 Python 3.11 的独立环境。Airtest 1.4.3 固定依赖 `numpy<2.0`，而 Python 3.13 的 NumPy 支持从 2.1 才开始，因此不要使用本机现有的 Python 3.13 安装本项目依赖。

当前电脑已经安装 Miniconda，可直接创建环境，无需再下载安装一套 Python：

```powershell
conda create -n wzrybot python=3.11 -y
conda run -n wzrybot python -m pip install -r requirements.txt
```

也可以使用普通 Python 3.11 虚拟环境：

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
adb devices
```

手机需要开启 USB 调试，并在 `adb devices` 中显示为 `device`，不能是 `unauthorized`。

本项目默认使用 `ADBCAP + ADBORI`。这是为了兼容当前这台 Android 15
手机：Minicap 无法正常安装，JavaCap 返回的画面方向也不正确。

多设备时指定序列号：

```powershell
$env:WZRY_DEVICE_URI = "Android://127.0.0.1:5037/你的设备序列号?cap_method=ADBCAP&ori_method=ADBORI"
```

默认应用包名为 `com.tencent.tmgp.sgame`。如果渠道包不同：

```powershell
$env:WZRY_PACKAGE_NAME = "实际包名"
```

## 第一阶段运行

先按 `images/README.md` 采集模板，然后检查素材：

```powershell
python main.py --validate-only
```

连接设备、启动游戏并识别当前页面：

```powershell
python main.py --launch
```

执行一局并在返回房间后退出：

```powershell
conda run --no-capture-output -n wzrybot python -u main.py --run-once
```

`--no-capture-output` 和 `-u` 用于实时显示日志。进入对局后，程序每隔
60 秒会输出一次“仍在等待比赛结束”。局内每 5 秒只扫描结算锚点，
不点击屏幕；发现结算后按实际出现的继续页面逐页处理，不依赖固定顺序。
胜利首屏使用稳定的“胜利”标题作为锚点，不依赖会变化的英雄手臂背景。

如果提供可选的 `images/hero_tab.png`，脚本进入选英雄页后会识别左上角
固定的“英雄”标签，再相对点击其正下方第一张卡片；卡片里的英雄可以任意
变化。若锚点未命中或选择无效，会自动退回系统分配流程。脚本按按钮
区域的金色占比区分亮/灰状态；灰色只等待，每次重新变亮都会点击。

第一次实机运行请停留在“开始游戏”页面或任何已录制的赛前页面，并在旁边观察。当前缺少网络异常模板和局内锚点，遇到未知页面会超时保存截图后停止，不会盲目点击。

## 风险提示

自动化操作可能违反游戏服务条款并造成账号处罚。请只在你有权控制的设备和测试账号上使用，并自行承担账号风险。
