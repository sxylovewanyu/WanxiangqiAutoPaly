"""归一化坐标、屏幕坐标及裁剪范围转换。配置使用 xywh，识别结果的 bbox 使用归一化 xyxy。"""
from __future__ import annotations

from typing import Any, TYPE_CHECKING

if TYPE_CHECKING:
    from PIL import Image


Box = tuple[float, float, float, float]
Point = tuple[float, float]


class LocatedPoint(tuple):
    """保留 (x, y) 解包方式。bbox 为 None 表示未测得完整范围。"""
    def __new__(cls, point, bbox):
        obj=super().__new__(cls,point)
        obj.bbox=xyxy(bbox)
        return obj

    def __getnewargs__(self):
        return tuple(self), self.bbox

    @classmethod
    def from_pixels(cls, size, bounds, *, x_offset=0.0):
        """用实际匹配到的像素边界生成兼容 (x, y) 解包的目标。"""
        w, h = size
        l, t, r, b = bounds
        return cls(((l + r + 2*x_offset) / (2*w), (t + b) / (2*h)),
                   (l/w, t/h, r/w, b/h))


def xyxy(box) -> Box | None:
    try:
        l,t,r,b = map(float,box)
    except (TypeError,ValueError):
        return None
    return (l,t,r,b) if (0 <= l < r <= 1 and 0 <= t < b <= 1) else None


def from_xywh(box) -> Box | None:
    try:
        l,t,w,h = map(float,box)
    except (TypeError,ValueError):
        return None
    return xyxy((l,t,l+w,t+h))


def scale_regions_for_image(
    regions: dict[str, Any],
    image_size: tuple[int, int],
    reference_size: tuple[int, int],
) -> dict[str, Any]:
    image_width, image_height = image_size
    reference_width, reference_height = reference_size
    if min(image_width, image_height, reference_width, reference_height) <= 0:
        raise ValueError("截图尺寸和坐标基准尺寸必须大于零。")

    scale = min(image_width / reference_width, image_height / reference_height)
    offset_x = (image_width - reference_width * scale) / 2
    offset_y = (image_height - reference_height * scale) / 2

    def transform(value: Any) -> Any:
        if isinstance(value, dict):
            scaled = {key: transform(child) for key, child in value.items()}
            if "xywh" in value:
                x, y, width, height = value["xywh"]
                left = offset_x + x * reference_width * scale
                top = offset_y + y * reference_height * scale
                right = offset_x + (x + width) * reference_width * scale
                bottom = offset_y + (y + height) * reference_height * scale
                scaled["xywh"] = [
                    left / image_width,
                    top / image_height,
                    (right - left) / image_width,
                    (bottom - top) / image_height,
                ]
            return scaled
        if isinstance(value, list):
            return [transform(child) for child in value]
        return value

    return transform(regions)


def crop_box(
    image: Image.Image, region: dict[str, Any]
) -> tuple[int, int, int, int]:
    x, y, width, height = region["xywh"]
    image_width, image_height = image.size
    left = max(0, min(image_width - 1, round(x * image_width)))
    top = max(0, min(image_height - 1, round(y * image_height)))
    right = max(left + 1, min(image_width, round((x + width) * image_width)))
    bottom = max(top + 1, min(image_height, round((y + height) * image_height)))
    return left, top, right, bottom


def normalized_point(
    rect: tuple[float, float, float, float], x: float, y: float
) -> tuple[float, float]:
    left, top, width, height = rect
    return left + x * width, top + y * height


def region_center(region: dict[str, Any]) -> tuple[float, float]:
    x, y, width, height = region["xywh"]
    return LocatedPoint((x + width / 2, y + height / 2), from_xywh(region["xywh"]))


def viewport_rect(
    viewport: str, size: tuple[int, int], scale: float
) -> tuple[float, float, float, float]:
    """``--viewport`` fractions as a rect in screen points (offline runs)."""
    try:
        x, y, width, height = (float(value) for value in viewport.split(","))
    except ValueError as exc:
        raise ValueError("--viewport 格式应为 x,y,width,height 四个比例。") from exc
    return (
        x * size[0] / scale,
        y * size[1] / scale,
        width * size[0] / scale,
        height * size[1] / scale,
    )


def parse_point(text: str) -> tuple[float, float]:
    try:
        x, y = (float(value.strip()) for value in text.split(","))
    except ValueError as exc:
        raise ValueError("坐标格式应为 x,y（游戏画面内的比例）。") from exc
    if not (0 <= x <= 1 and 0 <= y <= 1):
        raise ValueError("坐标应为游戏画面内的比例，例如 0.5,0.62。")
    return x, y


def parse_cell(text: str) -> tuple[int, int]:
    """``--cell 行,列`` → one-based row and column numbers."""
    try:
        row, column = (int(value.strip()) for value in text.split(","))
    except ValueError as exc:
        raise ValueError("席位格式应为 行,列，例如 2,5。") from exc
    return row, column
