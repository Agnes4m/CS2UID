"""csgo_info/utils.py 工具函数单元测试。"""

import pytest
from PIL import Image

from CS2UID.csgo_info.panels import nice_step
from CS2UID.csgo_info.utils import (
    assign_rank,
    fit_text,
    format_ratio,
    rank_to_color,
    resize_lanczos,
    score_to_color,
)
from CS2UID.utils.csgo_font import csgo_font_20
from CS2UID.utils.platform import _parse_s_value as parse_s_value


def test_parse_s_value():
    assert parse_s_value("S5") == "5"
    assert parse_s_value("s5") == "5"
    assert parse_s_value("S10") == "10"
    assert parse_s_value("S+3") == "+3"
    assert parse_s_value("S-2") == "-2"
    assert parse_s_value("Sabc") == ""
    assert parse_s_value("") == ""
    assert parse_s_value("S5abc") == "5"
    assert parse_s_value("123") == ""


@pytest.mark.asyncio
async def test_assign_rank_unranked():
    assert await assign_rank(0, is_rank=False) == ("未定级", 0)


@pytest.mark.asyncio
async def test_assign_rank_d():
    name, progress = await assign_rank(500)
    assert name == "D"
    assert 0 <= progress <= 1


@pytest.mark.asyncio
async def test_assign_rank_c():
    name, _ = await assign_rank(1100)
    assert name == "C"


@pytest.mark.asyncio
async def test_assign_rank_c_plus():
    name, _ = await assign_rank(1250)
    assert name == "C+"


@pytest.mark.asyncio
async def test_assign_rank_b_minus():
    name, _ = await assign_rank(1500)
    assert name == "B-"


@pytest.mark.asyncio
async def test_assign_rank_b():
    name, _ = await assign_rank(1700)
    assert name == "B"


@pytest.mark.asyncio
async def test_assign_rank_a_minus():
    name, _ = await assign_rank(2000)
    assert name == "A-"


@pytest.mark.asyncio
async def test_assign_rank_a():
    name, _ = await assign_rank(2150)
    assert name == "A"


@pytest.mark.asyncio
async def test_assign_rank_a_plus():
    name, _ = await assign_rank(2300)
    assert name == "A+"


@pytest.mark.asyncio
async def test_assign_rank_s():
    name, _ = await assign_rank(2500)
    assert name == "S"


@pytest.mark.asyncio
async def test_assign_rank_boundary():
    name, _ = await assign_rank(1000)
    assert name == "D"


@pytest.mark.asyncio
async def test_rank_to_color():
    assert await rank_to_color("A") == "green"
    assert await rank_to_color("a") == "green"
    assert await rank_to_color("B") == "blue"
    assert await rank_to_color("C") == "red"
    assert await rank_to_color("D") == "black"


@pytest.mark.asyncio
async def test_score_to_color():
    assert await score_to_color(2.0, 2.0, 1.0) == "green"
    assert await score_to_color(1.0, 2.0, 1.0) == "blue"
    assert await score_to_color(0.0, 2.0, 1.0) == "red"
    assert await score_to_color(0.5, 2.0, 1.0) == "black"


def test_format_ratio():
    assert format_ratio(0.435) == "43.5%"
    assert format_ratio(0.01) == "1.0%"
    assert format_ratio(0) == "0.0%"


def test_fit_text_keeps_short_text():
    assert fit_text("AK47", csgo_font_20, 200) == "AK47"


def test_fit_text_truncates_long_text():
    fitted = fit_text("非常非常非常长的地图名称示例", csgo_font_20, 60)
    assert fitted.endswith("…")
    assert csgo_font_20.getlength(fitted) <= 60


def test_nice_step_picks_readable_unit():
    assert nice_step(10) == 2
    assert nice_step(1400) == 500
    assert nice_step(0) == 10


def test_resize_lanczos_downscales_icon():
    """图标缩小走 LANCZOS, 保证尺寸正确且不是全黑"""
    src = Image.new("RGBA", (200, 80), (255, 0, 0, 255))
    out = resize_lanczos(src, (100, 40))
    assert out.size == (100, 40)
    assert out.getpixel((50, 20)) == (255, 0, 0, 255)
