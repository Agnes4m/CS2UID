"""主页卡片共用的绘图部件: 顶部横幅 / 分数曲线 / 雷达图"""

import math
from collections.abc import Sequence

from PIL import Image, ImageDraw

from ..utils.csgo_font import csgo_font_18, csgo_font_20, csgo_font_42
from .csgo_path import TEXTURE

PANEL_FILL = (6, 20, 32, 150)
GRID_COLOR = (255, 255, 255, 40)
AXIS_COLOR = (190, 215, 235, 160)
TICK_COLOR = (205, 225, 240, 255)
CURVE_COLOR = (255, 198, 60, 255)
STROKE_COLOR = (10, 20, 28, 255)
RADAR_TEMPLATE = (200, 200, 200, 140)
RADAR_FILL = (64, 196, 255, 90)
RADAR_LINE = (64, 196, 255, 255)


def _open_rgba(path):
    with Image.open(path) as img:
        img.load()
        return img.convert("RGBA")


def draw_banner(img: Image.Image, title: str, top: int) -> None:
    """复用 banner 贴图绘制分区标题"""
    banner = _open_rgba(TEXTURE / "base" / "banner.png")
    ImageDraw.Draw(banner).text(
        (50, 10), title, (255, 255, 255, 255), csgo_font_42
    )
    img.paste(banner, (0, top), banner)


def draw_panel(
    img: Image.Image, panel: tuple[int, int, int, int], radius: int = 16
) -> None:
    """在整图上盖一块半透明深色面板, 避免浅色背景吃掉文字"""
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(overlay).rounded_rectangle(
        panel, radius=radius, fill=PANEL_FILL
    )
    img.alpha_composite(overlay)


def nice_step(span: float, target: int = 5) -> int:
    """把跨度切成 target 段左右的整数刻度"""
    if span <= 0:
        return 10
    raw = span / target
    magnitude = 10 ** math.floor(math.log10(raw))
    for mult in (1, 2, 2.5, 5, 10):
        candidate = magnitude * mult
        if candidate >= raw:
            return max(1, int(candidate))
    return max(1, int(magnitude * 10))


def draw_score_chart(
    img: Image.Image,
    panel: tuple[int, int, int, int],
    plot: tuple[int, int, int, int],
    scores: Sequence[float],
    dates: Sequence[str],
    label_every: int = 3,
    max_date_labels: int = 6,
) -> None:
    """绘制分数曲线, 坐标轴按数据量纲自适应"""
    if len(scores) < 2:
        return

    draw_panel(img, panel)

    # 接口按时间倒序返回, 反转成从左到右由旧到新
    ordered = list(reversed(scores))
    ordered_dates = list(reversed(dates[: len(scores)]))

    draw = ImageDraw.Draw(img)
    left, top, right, bottom = plot
    lo = float(min(ordered))
    hi = float(max(ordered))
    step = float(nice_step(hi - lo if hi > lo else 10.0))
    y_lo = math.floor(lo / step) * step
    y_hi = math.ceil(hi / step) * step
    if y_hi <= y_lo:
        y_hi = y_lo + step
    total = y_hi - y_lo

    tick = y_lo
    while tick <= y_hi + step / 2:
        y = bottom - (tick - y_lo) / total * (bottom - top)
        draw.line([(left, y), (right, y)], fill=GRID_COLOR, width=1)
        draw.text(
            (left - 12, y),
            f"{int(tick)}",
            TICK_COLOR,
            csgo_font_18,
            "rm",
        )
        tick += step

    draw.line([(left, top), (left, bottom)], fill=AXIS_COLOR, width=1)
    draw.line([(left, bottom), (right, bottom)], fill=AXIS_COLOR, width=1)

    count = len(ordered)
    span = right - left
    points: list[tuple[float, float]] = []
    for index, score in enumerate(ordered):
        x = left + span * index / (count - 1)
        y = bottom - (score - y_lo) / total * (bottom - top)
        points.append((x, y))

    draw.line(points, fill=CURVE_COLOR, width=3, joint="curve")

    label_indexes = {
        count - 1,
        ordered.index(max(ordered)),
        ordered.index(min(ordered)),
    }
    label_indexes.update(range(0, count, max(1, label_every)))

    for index, point in enumerate(points):
        radius = 5 if index in label_indexes else 3
        draw.ellipse(
            [
                point[0] - radius,
                point[1] - radius,
                point[0] + radius,
                point[1] + radius,
            ],
            fill=CURVE_COLOR,
            outline=(20, 30, 40, 255),
        )
        if index not in label_indexes:
            continue
        # 首点紧贴 Y 轴, 标签改画在点的右侧避免压住刻度
        if index == 0:
            label_pos = (point[0] + 10, point[1])
            anchor = "lm"
        else:
            label_pos = (point[0], point[1] - 16)
            anchor = "mb"
        draw.text(
            label_pos,
            f"{ordered[index]:.0f}",
            (255, 255, 255, 255),
            csgo_font_18,
            anchor,
            stroke_width=2,
            stroke_fill=STROKE_COLOR,
        )

    if not ordered_dates:
        return
    stride = max(1, count // max_date_labels)
    for index in range(0, count, stride):
        raw_date = ordered_dates[index]
        short = raw_date[5:10] if len(raw_date) >= 10 else raw_date
        x = left + span * index / (count - 1)
        draw.text((x, bottom + 10), short, TICK_COLOR, csgo_font_18, "mt")


def draw_radar(
    img: Image.Image,
    panel: tuple[int, int, int, int],
    values: list[tuple[str, float]],
    scale: float = 10.0,
) -> None:
    """绘制五维能力雷达图"""
    if not values:
        return

    draw_panel(img, panel)

    left, top, right, bottom = panel
    center = ((left + right) / 2, (top + bottom) / 2)
    # 留出标签与描边的空间, 否则边缘文字会被面板裁掉
    radius = min(right - left, bottom - top) / 2 - 62

    draw = ImageDraw.Draw(img)
    num = len(values)
    angle = 2 * math.pi / num

    def point_at(index: int, ratio: float) -> tuple[float, float]:
        theta = index * angle - math.pi / 2
        return (
            center[0] + radius * ratio * math.cos(theta),
            center[1] + radius * ratio * math.sin(theta),
        )

    template = [point_at(i, 1.0) for i in range(num)]
    draw.polygon(template, fill=RADAR_TEMPLATE, outline=AXIS_COLOR)
    for outer in template:
        draw.line([center, outer], fill=AXIS_COLOR, width=1)

    ratios = [min(max(value / scale, 0.0), 1.0) for _, value in values]
    radar = [point_at(i, ratio) for i, ratio in enumerate(ratios)]
    draw.polygon(radar, fill=RADAR_FILL, outline=RADAR_LINE)
    draw.line(radar + [radar[0]], fill=RADAR_LINE, width=2)

    for i, (label, value) in enumerate(values):
        theta = i * angle - math.pi / 2
        x = center[0] + (radius + 34) * math.cos(theta)
        y = center[1] + (radius + 34) * math.sin(theta)
        draw.text(
            (x, y),
            f"{value:.2f}\n{label}",
            (255, 255, 255, 255),
            csgo_font_20,
            "mm",
            stroke_width=2,
            stroke_fill=STROKE_COLOR,
            align="center",
        )
