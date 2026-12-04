from __future__ import annotations

from functools import cache
from typing import TYPE_CHECKING

from gsuid_core.utils.fonts.fonts import core_font

if TYPE_CHECKING:
    from PIL import ImageFont

    csgo_font_12: ImageFont.FreeTypeFont
    csgo_font_14: ImageFont.FreeTypeFont
    csgo_font_15: ImageFont.FreeTypeFont
    csgo_font_18: ImageFont.FreeTypeFont
    csgo_font_20: ImageFont.FreeTypeFont
    csgo_font_22: ImageFont.FreeTypeFont
    csgo_font_23: ImageFont.FreeTypeFont
    csgo_font_24: ImageFont.FreeTypeFont
    csgo_font_25: ImageFont.FreeTypeFont
    csgo_font_26: ImageFont.FreeTypeFont
    csgo_font_28: ImageFont.FreeTypeFont
    csgo_font_30: ImageFont.FreeTypeFont
    csgo_font_32: ImageFont.FreeTypeFont
    csgo_font_34: ImageFont.FreeTypeFont
    csgo_font_36: ImageFont.FreeTypeFont
    csgo_font_38: ImageFont.FreeTypeFont
    csgo_font_40: ImageFont.FreeTypeFont
    csgo_font_42: ImageFont.FreeTypeFont
    csgo_font_44: ImageFont.FreeTypeFont
    csgo_font_50: ImageFont.FreeTypeFont

_FONT_SIZES = (
    12,
    14,
    15,
    18,
    20,
    22,
    23,
    24,
    25,
    26,
    28,
    30,
    32,
    34,
    36,
    38,
    40,
    42,
    44,
    50,
)


@cache
def _font(size: int) -> ImageFont.FreeTypeFont:
    return core_font(size)


def __getattr__(name: str) -> ImageFont.FreeTypeFont:
    """按需加载字体, 避免导入期一次性读 20 个字体文件。"""
    if name.startswith("csgo_font_"):
        size = int(name.removeprefix("csgo_font_"))
        if size in _FONT_SIZES:
            return _font(size)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
