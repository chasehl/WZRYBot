"""对 Airtest API 的薄封装，统一图片识别、点击、等待和诊断截图。"""

from __future__ import annotations

import logging
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Dict, Iterable, Optional, Sequence, Tuple

from config import BotConfig, TemplateSpec


LOGGER = logging.getLogger(__name__)
Position = Tuple[int, int]


class RuntimeDependencyError(RuntimeError):
    """Airtest 未安装或无法导入。"""


class TemplateMissingError(FileNotFoundError):
    """所需图片模板不存在。"""


class ImageWaitTimeout(TimeoutError):
    """在限定时间内没有识别到任何候选模板。"""


@dataclass(frozen=True)
class Match:
    template_name: str
    position: Position


class MultiScaleRegionTemplate:
    """在受限屏幕区域内执行多尺度模板匹配，用于通用关闭按钮兜底。"""

    def __init__(
        self,
        path: Path,
        threshold: float,
        scales: Tuple[float, ...],
        search_region: Tuple[float, float, float, float],
    ) -> None:
        self.path = path
        self.threshold = threshold
        self.scales = scales
        self.search_region = search_region
        self._gray_template = None

    def match_in(self, screen: object) -> Optional[Position]:
        import cv2

        if self._gray_template is None:
            self._gray_template = cv2.imread(str(self.path), cv2.IMREAD_GRAYSCALE)
            if self._gray_template is None:
                raise TemplateMissingError(f"无法读取图片模板: {self.path}")

        if len(screen.shape) == 2:
            gray_screen = screen
        else:
            gray_screen = cv2.cvtColor(screen, cv2.COLOR_BGR2GRAY)

        height, width = gray_screen.shape[:2]
        left, top, right, bottom = self.search_region
        x1, y1 = int(width * left), int(height * top)
        x2, y2 = int(width * right), int(height * bottom)
        region = gray_screen[y1:y2, x1:x2]

        best_score = -1.0
        best_position: Optional[Position] = None
        for scale in self.scales:
            interpolation = cv2.INTER_AREA if scale < 1.0 else cv2.INTER_CUBIC
            candidate = cv2.resize(
                self._gray_template,
                None,
                fx=scale,
                fy=scale,
                interpolation=interpolation,
            )
            candidate_height, candidate_width = candidate.shape[:2]
            if (
                candidate_height > region.shape[0]
                or candidate_width > region.shape[1]
            ):
                continue
            result = cv2.matchTemplate(region, candidate, cv2.TM_CCOEFF_NORMED)
            _, score, _, location = cv2.minMaxLoc(result)
            if score > best_score:
                best_score = float(score)
                best_position = (
                    x1 + int(location[0] + candidate_width / 2),
                    y1 + int(location[1] + candidate_height / 2),
                )

        if best_score < self.threshold:
            return None
        LOGGER.info(
            "多尺度区域模板 %s 命中，置信度=%.3f，坐标=%s",
            self.path.name,
            best_score,
            best_position,
        )
        return best_position


class RelativeOffsetTemplate:
    """识别稳定锚点，并返回相对锚点偏移后的实际点击位置。"""

    def __init__(
        self,
        anchor_template: object,
        click_offset: Tuple[float, float],
    ) -> None:
        self.anchor_template = anchor_template
        self.click_offset = click_offset

    def match_in(self, screen: object) -> Optional[Position]:
        anchor_position = self.anchor_template.match_in(screen)
        if not anchor_position:
            return None

        height, width = screen.shape[:2]
        offset_x, offset_y = self.click_offset
        click_x = int(round(anchor_position[0] + width * offset_x))
        click_y = int(round(anchor_position[1] + height * offset_y))
        # 模板或布局意外变化时也不允许产生屏幕外坐标。
        return (
            min(max(click_x, 0), width - 1),
            min(max(click_y, 0), height - 1),
        )


class GoldColorGateTemplate:
    """用形状定位按钮，再用 HSV 金色占比区分亮色与灰色状态。"""

    def __init__(
        self,
        shape_template: object,
        path: Path,
        resolution: Optional[Tuple[int, int]],
        min_gold_fraction: float,
        template_size: Optional[Tuple[int, int]] = None,
    ) -> None:
        self.shape_template = shape_template
        self.path = path
        self.resolution = resolution
        self.min_gold_fraction = min_gold_fraction
        self._template_size = template_size

    def _size_for(self, screen_width: int, screen_height: int) -> Tuple[int, int]:
        if self._template_size is None:
            import cv2

            template = cv2.imread(str(self.path))
            if template is None:
                raise TemplateMissingError(f"无法读取图片模板: {self.path}")
            self._template_size = (template.shape[1], template.shape[0])

        template_width, template_height = self._template_size
        if self.resolution is None:
            return template_width, template_height
        reference_width, reference_height = self.resolution
        return (
            max(1, int(round(template_width * screen_width / reference_width))),
            max(1, int(round(template_height * screen_height / reference_height))),
        )

    def match_in(self, screen: object) -> Optional[Position]:
        import cv2
        import numpy as np

        position = self.shape_template.match_in(screen)
        if not position:
            return None

        screen_height, screen_width = screen.shape[:2]
        region_width, region_height = self._size_for(screen_width, screen_height)
        left = max(0, int(position[0] - region_width / 2))
        top = max(0, int(position[1] - region_height / 2))
        right = min(screen_width, left + region_width)
        bottom = min(screen_height, top + region_height)
        region = screen[top:bottom, left:right]
        if region.size == 0:
            return None

        hsv = cv2.cvtColor(region, cv2.COLOR_BGR2HSV)
        hue, saturation, value = cv2.split(hsv)
        gold_pixels = (
            (hue >= 8)
            & (hue <= 35)
            & (saturation >= 45)
            & (value >= 90)
        )
        gold_fraction = float(np.mean(gold_pixels))
        if gold_fraction < self.min_gold_fraction:
            return None
        LOGGER.debug("亮色确定按钮金色占比=%.3f", gold_fraction)
        return int(position[0]), int(position[1])


class TemplateRegistry:
    """按逻辑名称管理图片文件和 Airtest Template 对象。"""

    def __init__(
        self,
        images_dir: Path,
        specs: Iterable[TemplateSpec],
    ) -> None:
        self._images_dir = images_dir
        self._specs: Dict[str, TemplateSpec] = {spec.name: spec for spec in specs}
        self._cache: Dict[str, object] = {}

    def path_for(self, name: str) -> Path:
        try:
            spec = self._specs[name]
        except KeyError as exc:
            raise KeyError(f"未注册的模板名称: {name}") from exc
        return self._images_dir / spec.filename

    def spec_for(self, name: str) -> TemplateSpec:
        try:
            return self._specs[name]
        except KeyError as exc:
            raise KeyError(f"未注册的模板名称: {name}") from exc

    def has_file(self, name: str) -> bool:
        return self.path_for(name).is_file()

    def missing_required(self) -> Sequence[Path]:
        return tuple(
            self._images_dir / spec.filename
            for spec in self._specs.values()
            if spec.required and not (self._images_dir / spec.filename).is_file()
        )

    def get(self, name: str) -> object:
        """延迟创建 Template，便于仅校验素材时不依赖 Airtest。"""

        if name in self._cache:
            return self._cache[name]

        path = self.path_for(name)
        if not path.is_file():
            raise TemplateMissingError(f"图片模板不存在: {path}")

        spec = self._specs[name]
        if spec.scales is not None and spec.search_region is not None:
            template = MultiScaleRegionTemplate(
                path,
                spec.threshold,
                spec.scales,
                spec.search_region,
            )
            self._cache[name] = template
            return template

        try:
            from airtest.core.cv import Template
        except ImportError as exc:
            raise RuntimeDependencyError(
                "未安装 Airtest，请先执行: python -m pip install -r requirements.txt"
            ) from exc

        options = {"threshold": spec.threshold, "rgb": spec.rgb}
        if spec.record_pos is not None:
            options["record_pos"] = spec.record_pos
        if spec.resolution is not None:
            options["resolution"] = spec.resolution
        template = Template(str(path), **options)
        if spec.min_gold_fraction is not None:
            template = GoldColorGateTemplate(
                template,
                path,
                spec.resolution,
                spec.min_gold_fraction,
            )
        if spec.click_offset is not None:
            template = RelativeOffsetTemplate(template, spec.click_offset)
        self._cache[name] = template
        return template


class AirtestGateway:
    """只暴露状态机所需的 Airtest 能力。"""

    def __init__(self, config: BotConfig, registry: TemplateRegistry) -> None:
        self.config = config
        self.registry = registry
        self._api = None
        self._device = None
        self._match_pool = ThreadPoolExecutor(
            max_workers=max(1, int(getattr(config, "parallel_match_workers", 4)))
        )

    def connect(self) -> None:
        """初始化 Airtest 日志并连接 ADB 设备。"""

        try:
            from airtest.core import api
            from airtest.core.settings import Settings as ST
        except ImportError as exc:
            raise RuntimeDependencyError(
                "未安装 Airtest，请先执行: python -m pip install -r requirements.txt"
            ) from exc

        self.config.logs_dir.mkdir(parents=True, exist_ok=True)
        self.config.reports_dir.mkdir(parents=True, exist_ok=True)
        # exists() 自带的默认等待是 3 秒；状态机外层已经负责有界轮询，
        # 因此每张图只识别一次即可，避免一个页面依次扫描多张图时卡很久。
        ST.FIND_TIMEOUT_TMP = self.config.single_find_timeout
        # 所有模板都由同一台 2800x1272 手机录制。只用固定尺寸模板匹配，
        # 避免每次未命中后继续执行耗时的多尺度、SIFT 和 BRISK 搜索。
        ST.CVSTRATEGY = ["tpl"]
        # 标准日志已经记录状态；关闭 Airtest 对每次识别/点击的重复截图。
        # 超时时仍由 save_diagnostic_screenshot() 明确保存现场。
        ST.SAVE_IMAGE = False

        try:
            api.auto_setup(
                str(self.config.project_root / "main.py"),
                devices=[self.config.device_uri],
                logdir=str(self.config.logs_dir),
                project_root=str(self.config.project_root),
            )
        except IndexError as exc:
            raise RuntimeError(
                "没有检测到 ADB 设备。手机模式请检查USB调试；"
                "MuMu模式请确认模拟器实例能够正常启动"
            ) from exc
        # Airtest 默认会为每一次模板匹配输出 DEBUG 明细。业务日志已经记录
        # 命中和点击结果，关闭底层刷屏可显著减少长局日志体积。
        logging.getLogger("airtest").setLevel(logging.WARNING)
        self._api = api
        self._device = api.device()
        LOGGER.info(
            "ADB 设备连接成功: %s（截图=%s，方向=%s）",
            getattr(self._device, "uuid", "unknown"),
            getattr(self._device, "_cap_method", "unknown"),
            getattr(self._device, "ori_method", "unknown"),
        )

    def _require_connection(self) -> None:
        if self._api is None or self._device is None:
            raise RuntimeError("Airtest 尚未连接设备")

    def ensure_app_installed(self) -> None:
        self._require_connection()
        self._device.check_app(self.config.package_name)

    def display_info(self) -> dict[str, object]:
        """返回Airtest读取到的屏幕信息，用于非破坏性的连接检查。"""

        self._require_connection()
        return dict(self._device.get_display_info())

    def has_template(self, template_name: str) -> bool:
        """可选模板存在时才加入运行时识别候选。"""

        return self.registry.has_file(template_name)

    def available_templates(self, template_names: Iterable[str]) -> Tuple[str, ...]:
        return tuple(name for name in template_names if self.has_template(name))

    def top_activity(self) -> str:
        self._require_connection()
        try:
            return str(self._device.get_top_activity_name() or "")
        except Exception:
            LOGGER.exception("读取前台应用失败")
            return ""

    def is_app_foreground(self) -> bool:
        return self.config.package_name in self.top_activity()

    def start_app(self) -> None:
        self._require_connection()
        LOGGER.info("启动应用: %s", self.config.package_name)
        self._api.start_app(self.config.package_name)

    def stop_app(self) -> None:
        self._require_connection()
        LOGGER.warning("停止应用: %s", self.config.package_name)
        self._api.stop_app(self.config.package_name)

    def find(self, template_name: str) -> Optional[Position]:
        """识别一次；命中时返回坐标，否则返回 None。"""

        self._require_connection()
        screen = self._device.snapshot()
        if screen is None:
            LOGGER.warning("设备截图为空，手机可能尚未解锁或模拟器尚未就绪")
            return None
        position = self.registry.get(template_name).match_in(screen)
        if not position:
            return None
        return int(position[0]), int(position[1])

    def click_match(self, match: Match) -> None:
        """点击已经识别出的结果，不进行第二次模板搜索。"""

        self._require_connection()
        self._api.touch(match.position)
        LOGGER.info("点击模板 %s，坐标=%s", match.template_name, match.position)

    def find_first(self, template_names: Iterable[str]) -> Optional[Match]:
        """在同一张截图上并行识别候选，并按传入顺序保留安全优先级。"""

        self._require_connection()
        names = tuple(template_names)
        screen = self._device.snapshot()
        if screen is None:
            LOGGER.warning("设备截图为空，手机可能尚未解锁或模拟器尚未就绪")
            return None

        if len(names) == 1:
            positions = (self.registry.get(names[0]).match_in(screen),)
        else:
            futures = tuple(
                self._match_pool.submit(self.registry.get(name).match_in, screen)
                for name in names
            )
            positions = tuple(future.result() for future in futures)

        for name, position in zip(names, positions):
            if position:
                return Match(name, (int(position[0]), int(position[1])))
        return None

    def click_template(self, template_name: str) -> bool:
        """只识别一次并点击返回的坐标，避免 touch(Template) 二次识图。"""

        position = self.find(template_name)
        if position is None:
            return False
        self._api.touch(position)
        LOGGER.info("点击模板 %s，坐标=%s", template_name, position)
        return True

    def wait_for_any(
        self,
        template_names: Iterable[str],
        timeout: float,
        poll_interval: Optional[float] = None,
    ) -> Match:
        """轮询页面状态；等待有界，绝不使用整局固定休眠。"""

        names = tuple(template_names)
        if not names:
            raise ValueError("至少需要一个候选模板")

        interval = poll_interval or self.config.poll_interval
        deadline = time.monotonic() + timeout
        while True:
            match = self.find_first(names)
            if match is not None:
                return match

            remaining = deadline - time.monotonic()
            if remaining <= 0:
                screenshot = self.save_diagnostic_screenshot("wait_timeout")
                raise ImageWaitTimeout(
                    f"等待模板 {names} 超时（{timeout:.1f}s），现场截图: {screenshot}"
                )

            # 这里只是识图轮询间隔；继续条件始终由页面状态决定。
            self.pause(min(interval, remaining))

    def pause(self, seconds: float) -> None:
        """状态轮询的短暂降载间隔，不表示业务状态已经变化。"""

        self._require_connection()
        self._api.sleep(seconds)

    def wait_until_gone(
        self,
        template_name: str,
        timeout: float,
        poll_interval: Optional[float] = None,
    ) -> None:
        """等待当前按钮消失，确认点击确实推动了页面。"""

        interval = poll_interval or self.config.poll_interval
        deadline = time.monotonic() + timeout
        while self.find(template_name) is not None:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                screenshot = self.save_diagnostic_screenshot(f"{template_name}_still_visible")
                raise ImageWaitTimeout(
                    f"点击后模板 {template_name} 仍未消失，现场截图: {screenshot}"
                )
            self.pause(min(interval, remaining))

    def save_diagnostic_screenshot(self, reason: str) -> Optional[Path]:
        """尽力保存现场；ADB失联时不能用二次异常覆盖原始错误。"""

        self._require_connection()
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        target = self.config.logs_dir / f"{timestamp}_{reason}.png"
        try:
            self._api.snapshot(filename=str(target), msg=reason, quality=90)
        except Exception:
            LOGGER.exception("保存诊断截图失败，原因=%s", reason)
            return None
        return target
