import math
from pathlib import Path

from PIL import Image, ImageDraw

from gsuid_core.logger import logger
from gsuid_core.pool import to_thread
from gsuid_core.utils.image.convert import convert_img
from gsuid_core.utils.image.image_tools import draw_pic_with_ring, easy_paste

from ..utils.api.models_5e import (
    Elo5,
    MapsData5,
    SeasonList5,
    UserHomeDetail5,
    UserSeason5,
    WeaponsData5,
)
from ..utils.csgo_api import api_5e
from ..utils.csgo_font import csgo_font_20, csgo_font_30, csgo_font_42
from ..utils.error_reply import get_error
from .csgo_path import TEXTURE
from .utils import batch_download_images, resize_image_to_percentage

_PLACEHOLDER_SIZE = (200, 600)

_POWER_LABELS: tuple[tuple[str, str], ...] = (
    ("awp_ratio", "枪法"),
    ("end_ratio", "致胜"),
    ("headshot_ratio", "突破"),
    ("kill_ratio", "狙杀"),
    ("mvp_ratio", "道具"),
    ("per_assist", "助攻"),
)


def _open_rgba(path: Path) -> Image.Image:
    """打开贴图并转 RGBA(同步重活, 必须经 to_thread 调用)"""
    with Image.open(path) as img:
        img.load()
        return img.convert("RGBA")


def _pick_image(images: dict[str, Image.Image], url: str) -> Image.Image:
    """取已下载好的图片, 缺失时返回黑色占位图"""
    if url in images:
        return images[url]
    return Image.new("RGBA", _PLACEHOLDER_SIZE, (0, 0, 0, 255))


def _to_float(raw: str) -> float:
    """解析第三方返回的数值字符串, 非法值按 0 处理"""
    text = raw.strip()
    if not text:
        return 0.0
    if text.lstrip("-").replace(".", "", 1).isdigit():
        return float(text)
    logger.debug(f"[CS2][5E] 数值解析失败: {raw}")
    return 0.0


def _parse_season_pair(now_season_v1: str) -> tuple[str, str] | None:
    """解析 "2025 S1" 形式的当前赛季, 格式异常返回 None"""
    parts = now_season_v1.split()
    if len(parts) != 2:
        return None
    year = parts[0].strip()
    season = parts[1].strip().upper().lstrip("S")
    if not year or not season:
        return None
    return year, season


def _power_values(season: SeasonList5) -> dict[str, float]:
    """取六项能力值, 第三方数据缺字段时按 0 处理"""
    raw_power = season.get("power")
    if not isinstance(raw_power, dict):
        return {}
    power_map: dict[str, object] = dict(raw_power)
    values: dict[str, float] = {}
    for key, label in _POWER_LABELS:
        raw = power_map.get(key)
        values[label] = float(raw) if isinstance(raw, (int, float)) else 0.0
    return values


async def get_csgo_5einfo_img(uid: str, season: str = "") -> str | bytes:
    detail = await api_5e.get_user_detail(uid)
    if isinstance(detail, int):
        return get_error(detail)

    current = _parse_season_pair(detail["season_data"]["now_season_v1"])
    if current is None:
        return "赛季信息异常，请稍后再试"
    cur_year, cur_season = current

    raw_season = season.strip()
    if raw_season:
        query_season = raw_season.upper().lstrip("S")
        if not query_season.isdigit():
            return "赛季格式错误, 请使用【cs查询5e <uid> 2025s1】格式"
    else:
        query_season = cur_season

    logger.debug(f"[CS2][5E] 查询 uid={uid} 赛季={cur_year} S{query_season}")
    info = await api_5e.get_user_homeall(uid, cur_year, query_season)
    if isinstance(info, int):
        return get_error(info)
    return await draw_csgo_5einfo_img(detail, info)


async def draw_csgo_5einfo_img(
    detail: UserHomeDetail5, info: UserSeason5
) -> bytes | str:
    if not detail:
        return "数据已过期，请重新查询"

    season_info = detail["season_data"]
    season_list = season_info["season_list"]
    if not season_list:
        return "暂无赛季数据，请稍后再试"
    season = season_list[0]

    map_info = info["maps_data"]
    weapon_info = info["weapons_data"]
    logger.debug(
        f"[CS2][5E] 地图数据 {len(map_info)} 条, 武器数据 {len(weapon_info)} 条"
    )

    url_list: list[tuple[str, str]] = [
        (detail["user"]["avatar_url"], "avatar"),
        (detail["career_data"]["level_url"], "level"),
        (season["level_url"], "level"),
        (season["level_bg_url"], "level_bg"),
    ]
    for map_detail in map_info[:4]:
        url_list.append((map_detail["url"], "map"))
        url_list.append((map_detail["icon"], "logo"))
    for usr_weapon in weapon_info[:8]:
        url_list.append((usr_weapon["weapons_url"], "weapon5e"))

    images = await batch_download_images(url_list)
    head = _pick_image(images, detail["user"]["avatar_url"])
    round_head = await to_thread(draw_pic_with_ring)(head, 80)
    img = await to_thread(_render_5e_img)(
        detail, info, images, season, round_head
    )
    return await convert_img(img)


def _render_5e_img(
    detail: UserHomeDetail5,
    info: UserSeason5,
    images: dict[str, Image.Image],
    season: SeasonList5,
    round_head: Image.Image,
) -> Image.Image:
    """绘制 5E 数据图(同步重活, 必须经 to_thread 调用)"""
    user_info = detail["user"]
    total_info = detail["career_data"]
    season_info = detail["season_data"]
    map_info = info["maps_data"]
    weapon_info = info["weapons_data"]
    name = user_info["username"]
    uid = f"id: {user_info['domain']}"

    # 背景图
    img = _open_rgba(TEXTURE / "base" / "bg.jpg")
    img_bg = _open_rgba(Path(TEXTURE / "bg" / "5.jpg")).resize((1000, 2400))
    new_alpha = Image.new("L", img_bg.size, 90)
    img_bg_out = Image.merge("RGBA", (img_bg.split()[:3] + (new_alpha,)))
    img.paste(img_bg_out, (0, 0), img_bg_out)

    # 标题
    titel_img = _open_rgba(TEXTURE / "base" / "title_bg.png")
    easy_paste(titel_img, round_head, (112, 108), "cc")
    head_draw = ImageDraw.Draw(titel_img)
    head_draw.text((250, 50), name, (255, 255, 255, 255), csgo_font_42)
    head_draw.text((250, 100), uid, (255, 255, 255, 255), csgo_font_30)
    head_draw.line([(250, 150), (550, 150)], fill="white", width=2)
    img.paste(titel_img, (0, 55), titel_img)

    # 最高信息表
    main1_img = _open_rgba(TEXTURE / "base" / "banner.png")
    main1_draw = ImageDraw.Draw(main1_img)
    main1_draw.text((50, 10), "历史最高", (255, 255, 255, 255), csgo_font_42)
    img.paste(main1_img, (0, 330), main1_img)

    main11_img = _open_rgba(TEXTURE / "base" / "base5e_bg.png")
    main11_draw = ImageDraw.Draw(main11_img)
    for x, value in (
        (260, total_info["match_time_total"]),
        (415, total_info["rating"]),
        (570, total_info["match_total"]),
        (725, total_info["per_win_match"]),
        (880, total_info["elo"]),
    ):
        main11_draw.text(
            (x, 80), f"{value}", (255, 255, 255, 255), csgo_font_42, "mm"
        )
    level_img = resize_image_to_percentage(
        _pick_image(images, total_info["level_url"]), 60
    )
    main11_img.paste(level_img, (50, 30), level_img)
    img.paste(main11_img, (0, 400), main11_img)

    # 赛季信息
    main2_img = _open_rgba(TEXTURE / "base" / "banner.png")
    main2_draw = ImageDraw.Draw(main2_img)
    main2_draw.text(
        (50, 10), season_info["now_season"], (255, 255, 255, 255), csgo_font_42
    )
    img.paste(main2_img, (0, 600), main2_img)

    # 赛季主信息
    main22_img = _open_rgba(TEXTURE / "base" / "base_5ebg.png")
    main22_draw = ImageDraw.Draw(main22_img)

    # 等级和优先分数
    level_img = resize_image_to_percentage(
        _pick_image(images, season["level_url"]), 60
    )
    main22_img.paste(level_img, (50, 25), level_img)
    level_bg = resize_image_to_percentage(
        _pick_image(images, season["level_bg_url"]), 60
    )
    level_draw = ImageDraw.Draw(level_bg)
    level_draw.text(
        (68, 25), season["elo"], (255, 255, 255, 255), csgo_font_30, "mm"
    )
    main22_img.paste(level_bg, (50, 125), level_bg)

    match_data = info["match_data"]
    match_detail = info["match_detail"]
    all_match = match_data["win"] + match_data["loses"]
    top_values = (
        (260, match_data["rank"]),
        (415, match_data["pre_win_match"]),
        (570, all_match),
        (725, match_detail["kd"]),
        (880, match_detail["per_headshot"]),
    )
    for x, value in top_values:
        main22_draw.text(
            (x, 80), f"{value}", (255, 255, 255, 255), csgo_font_42, "mm"
        )

    mid_values = (
        (105, match_data["rating"]),
        (260, match_data["rws"]),
        (415, match_detail["adr"]),
        (570, match_detail["kpr"]),
        (725, match_detail["impact"]),
        (880, match_detail["sur"]),
    )
    for x, value in mid_values:
        main22_draw.text(
            (x, 230), str(value), (255, 255, 255, 255), csgo_font_42, "mm"
        )

    bottom_values = (
        (105, match_detail["kast"]),
        (260, match_detail["avg_kill"]),
        (415, match_detail["avg_death"]),
        (570, match_detail["avg_assist"]),
        (725, match_detail["kill_5"]),
        (880, match_detail["kill_4"]),
    )
    for x, value in bottom_values:
        main22_draw.text(
            (x, 380), str(value), (255, 255, 255, 255), csgo_font_42, "mm"
        )

    img.paste(main22_img, (0, 670), main22_img)

    # 地图信息表
    main1_img = _open_rgba(TEXTURE / "base" / "banner.png")
    main1_draw = ImageDraw.Draw(main1_img)
    main1_draw.text((50, 10), "地图", (255, 255, 255, 255), csgo_font_42)
    img.paste(main1_img, (0, 1170), main1_img)
    _paste_maps(img, map_info, images)

    # 武器信息表
    main3_img = _open_rgba(TEXTURE / "base" / "banner.png")
    main3_draw = ImageDraw.Draw(main3_img)
    main3_draw.text((50, 10), "武器", (255, 255, 255, 255), csgo_font_42)
    img.paste(main3_img, (0, 1670), main3_img)
    _paste_weapons(img, weapon_info, images)

    # 分数曲线
    _paste_score_curve(img, info["chart_info"]["elo"])

    # 五数据图
    _paste_power_radar(img, _power_values(season))

    # 底
    img_up = _open_rgba(TEXTURE / "base" / "footer5e.png")
    img.paste(img_up, (0, 2340), img_up)
    return img


def _paste_maps(
    img: Image.Image,
    map_info: list[MapsData5],
    images: dict[str, Image.Image],
) -> None:
    """绘制地图数据块"""
    for i in range(min(4, len(map_info))):
        map_detail = map_info[i]
        map_img = _pick_image(images, map_detail["url"]).resize((470, 180))
        new_alpha = Image.new("L", map_img.size, 128)
        map_img = Image.merge("RGBA", (map_img.split()[:3] + (new_alpha,)))

        map_logo = _pick_image(images, map_detail["icon"]).resize((50, 50))
        easy_paste(map_img, map_logo, (40, 100), "cc")
        map_draw = ImageDraw.Draw(map_img)
        map_draw.text(
            (110, 100),
            map_detail["map_name"],
            (255, 255, 255, 255),
            csgo_font_20,
            "mm",
        )
        map_draw.text(
            (180, 80),
            str(map_detail["match_total"]),
            (255, 255, 255, 255),
            csgo_font_30,
            "mm",
        )
        map_draw.text((180, 120), "场次", "white", csgo_font_20, "mm")
        map_draw.text(
            (260, 80),
            f"{map_detail['per_win'] * 100:.1f}%",
            (255, 255, 255, 255),
            csgo_font_30,
            "mm",
        )
        map_draw.text(
            (260, 120), "胜率", (255, 255, 255, 255), csgo_font_20, "mm"
        )
        map_draw.text(
            (380, 80),
            f"{map_detail['rating']} / {map_detail['rws']}",
            (255, 255, 255, 255),
            csgo_font_30,
            "mm",
        )
        map_draw.text(
            (380, 120), "RT/RWS", (255, 255, 255, 255), csgo_font_20, "mm"
        )
        site_x = 20 if i % 2 == 0 else 520
        site_y = 1470 + 200 * (i // 2 - 1)
        img.paste(map_img, (site_x, site_y), map_img)


def _paste_weapons(
    img: Image.Image,
    weapon_info: list[WeaponsData5],
    images: dict[str, Image.Image],
) -> None:
    """绘制武器数据块"""
    for i in range(min(8, len(weapon_info))):
        usr_weapon = weapon_info[i]
        base_img = _open_rgba(TEXTURE / "base" / "weapon_5ebg.png").resize(
            (500, 110)
        )
        weapon_img = _pick_image(images, usr_weapon["weapons_url"])
        weapon_img = weapon_img.resize(
            (int(weapon_img.size[0] * 0.5), int(weapon_img.size[1] * 0.5))
        )
        easy_paste(base_img, weapon_img, (100, 70), "cc")

        weapon_draw = ImageDraw.Draw(base_img)
        weapon_draw.text(
            (77, 17),
            usr_weapon["weapon_name"],
            (255, 255, 255, 255),
            csgo_font_20,
            "mm",
        )
        weapon_draw.text(
            (204, 60),
            str(usr_weapon["kill"]),
            (255, 255, 255, 255),
            csgo_font_20,
            "mm",
        )
        weapon_draw.text(
            (375, 60),
            f"{usr_weapon['ave_per_kill']}",
            (255, 255, 255, 255),
            csgo_font_20,
            "mm",
        )
        per_kill = usr_weapon["per_kill"]
        weapon_draw.text(
            (285, 60),
            f"{per_kill}" if per_kill is not None else "N/A",
            (255, 255, 255, 255),
            csgo_font_20,
            "mm",
        )
        per_headshot = usr_weapon["per_headshot"]
        weapon_draw.text(
            (430, 31),
            f"{per_headshot}" if per_headshot is not None else "0%",
            (255, 255, 255, 255),
            csgo_font_20,
            "mm",
        )

        site_x = 0 if i % 2 == 0 else 500
        site_y = 1880 + 120 * (i // 2 - 1)
        img.paste(base_img, (site_x, site_y), base_img)


def _paste_score_curve(img: Image.Image, score_list: list[Elo5]) -> None:
    """绘制 elo 分数曲线"""
    if len(score_list) < 2:
        return

    data = score_list[:10]
    values = [_to_float(score["data"]) for score in data]
    max_score = max(values)
    min_score = min(values)

    y_start = (min_score // 10) * 10
    y_end = ((max_score // 10) + 1) * 10

    total_steps = 10
    step_size = (y_end - y_start) / total_steps

    width = 700
    height = 480
    padding = 100
    img_line = Image.new("RGBA", (width, height), (255, 255, 255, 0))
    draw = ImageDraw.Draw(img_line)
    scale = (height - 2 * padding) / (y_end - y_start)

    draw.line(
        [(padding, height - padding), (width - padding, height - padding)],
        fill="black",
    )
    draw.line([(padding, padding), (padding, height - padding)], fill="black")

    # 只绘制 10 个可读线
    for i in range(total_steps + 1):
        y_value = y_start + i * step_size
        y = height - padding - (y_value - y_start) * scale
        draw.line([(padding - 5, y), (padding, y)], fill="black")
        draw.text(
            (padding - 50, y - 15),
            str(int(y_value)),
            fill="white",
            font=csgo_font_20,
        )

    for i in range(len(data)):
        x = padding + i * (width - 2 * padding) / (len(data) - 1)
        draw.line(
            [(x, height - padding), (x, height - padding + 5)],
            fill="black",
        )
        draw.text(
            (x - 10, height - padding + 10),
            str(i),
            fill="white",
            font=csgo_font_20,
        )

    points: list[tuple[float, float]] = []
    for i, value in enumerate(reversed(values)):
        x = padding + i * (width - 2 * padding) / (len(data) - 1)
        y = height - padding - (math.ceil(value) - y_start) * scale
        points.append((x, y))

        draw.ellipse((x - 6, y - 6, x + 6, y + 6), fill="blue")
        draw.text(
            (x - 15, y - 30),
            f"{value:.0f}",
            fill="white",
            font=csgo_font_20,
        )

    draw.line(points, fill="yellow", width=3)
    img.paste(img_line, (0, 1920), img_line)


def _paste_power_radar(img: Image.Image, values: dict[str, float]) -> None:
    """绘制六维能力雷达图"""
    if not values:
        return

    total_value = sum(values.values())
    if total_value <= 0:
        logger.debug("[CS2][5E] 能力值全为 0, 跳过雷达图")
        return

    normalized_data = {
        label: value / total_value for label, value in values.items()
    }
    width = 400
    height = 400
    center = (width // 2, height // 2)
    max_radius = 100

    five_img = Image.new("RGBA", (width, height), (255, 255, 255, 0))
    draw = ImageDraw.Draw(five_img)

    num_vars = len(normalized_data)
    angle = 2 * math.pi / num_vars
    points: list[tuple[float, float]] = []

    for i, value in enumerate(normalized_data.values()):
        radius = max_radius * value
        x = center[0] + radius * math.cos(i * angle - math.pi / 2)
        y = center[1] + radius * math.sin(i * angle - math.pi / 2)
        points.append((x, y))
        draw.line([center, (x, y)], fill="black", width=2)

    template_points: list[tuple[float, float]] = []
    for i in range(num_vars):
        x = center[0] + max_radius * math.cos(i * angle - math.pi / 2)
        y = center[1] + max_radius * math.sin(i * angle - math.pi / 2)
        template_points.append((x, y))

    draw.polygon(template_points, fill=(200, 200, 200, 255), outline="black")
    draw.polygon(points, fill=(135, 206, 250, 128), outline="blue")
    draw.line(points + [points[0]], fill="blue", width=2)

    for i, (label, value) in enumerate(normalized_data.items()):
        x = center[0] + (max_radius + 30) * math.cos(i * angle - math.pi / 2)
        y = center[1] + (max_radius + 30) * math.sin(i * angle - math.pi / 2)

        text = f"{value:.2f}\n{label}"
        text_size = draw.textbbox((0, 0), text, font=csgo_font_20)
        text_width = text_size[2] - text_size[0]
        text_height = text_size[3] - text_size[1]

        draw.text(
            (x - text_width / 2, y - text_height / 2),
            text,
            fill="white",
            font=csgo_font_20,
        )
    img.paste(five_img, (600, 1980), five_img)
