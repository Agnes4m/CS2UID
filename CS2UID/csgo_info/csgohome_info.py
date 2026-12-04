import asyncio
from pathlib import Path

from PIL import Image, ImageDraw

from gsuid_core.logger import logger
from gsuid_core.pool import to_thread
from gsuid_core.utils.image.convert import convert_img, text2pic
from gsuid_core.utils.image.image_tools import draw_pic_with_ring, easy_paste

from ..utils.api.models import UserFall, UserHomedetailData
from ..utils.csgo_api import pf_api
from ..utils.csgo_font import (
    csgo_font_18,
    csgo_font_20,
    csgo_font_22,
    csgo_font_26,
    csgo_font_28,
    csgo_font_30,
    csgo_font_42,
)
from ..utils.error_reply import get_error, not_msg
from .csgo_path import TEXTURE
from .panels import draw_banner, draw_score_chart
from .utils import (
    batch_download_images,
    fit_text,
    format_ratio,
    mask_steam_id,
    resize_lanczos,
)

_AVATAR_SIZE = (100, 100)
_LEVEL_ICON_SIZE = (72, 72)
_CHART_PANEL = (40, 1968, 960, 2336)
_CHART_PLOT = (96, 2010, 940, 2290)
_MAX_MAPS = 4
_MAX_WEAPONS = 8
_MAX_DATE_LABELS = 6
_SCORE_LABEL_EVERY = 3


async def get_csgohome_info_img(uid: str, friend: bool = False) -> str | bytes:
    data, fall = await asyncio.gather(
        pf_api.get_csgohomedetail(uid),
        pf_api.get_fall(uid),
    )
    if isinstance(data, int):
        return get_error(data)
    if isinstance(fall, int):
        return get_error(fall)

    logger.debug(f"[CS2][PF] 国服主页 uid={uid}")

    if friend:
        return data["data"]["friendCode"]

    if not data["data"]["hotMaps"]:
        return await text2pic(
            f"⚠️ {not_msg}\nSteamID: {mask_steam_id(uid)}\n"
            "请确认该账号是否在国服官匹打过对战",
        )

    return await draw_csgohome_info_img(data["data"], fall["result"])


def _open_rgba(path: Path) -> Image.Image:
    """打开贴图并转 RGBA(同步重活, 必须经 to_thread 调用)"""
    with Image.open(path) as img:
        img.load()
        return img.convert("RGBA")


def _pick_image(images: dict[str, Image.Image], url: str) -> Image.Image:
    """取已下载好的图片, 缺失时返回透明占位图"""
    if url in images:
        return images[url]
    return Image.new("RGBA", _AVATAR_SIZE, (0, 0, 0, 0))


def _clamp_rank(rank: int | None) -> str:
    """rank_gp 只有 0-18 的贴图, 越界一律回落未定级"""
    if rank is None or rank < 0 or rank > 18:
        return "0"
    return str(rank)


async def draw_csgohome_info_img(
    detail: UserHomedetailData, fall: UserFall
) -> bytes | str:
    if not detail:
        return "数据已过期，请重新查询"

    avatar = detail["avatar"]

    url_list: list[tuple[str, str]] = [
        (avatar, "avatar"),
        (fall["levelIcon"], "level"),
    ]

    for usr_map in detail["hotMaps"][:_MAX_MAPS]:
        url_list.append((usr_map["mapImage"], "map"))
        url_list.append((usr_map["mapLogo"], "map"))

    for usr_weapon in detail["hotWeapons"][:_MAX_WEAPONS]:
        url_list.append((usr_weapon["weaponImage"], "weapon"))

    downloaded_images = await batch_download_images(url_list)

    head = _pick_image(downloaded_images, avatar)
    round_head = await to_thread(draw_pic_with_ring)(head, 100)

    img = await to_thread(_render_csgohome_info_img)(
        detail,
        fall,
        downloaded_images,
        round_head,
    )
    return await convert_img(img)


def _render_csgohome_info_img(
    detail: UserHomedetailData,
    fall: UserFall,
    downloaded_images: dict[str, Image.Image],
    round_head: Image.Image,
) -> Image.Image:
    """渲染国服主页大图(纯 PIL 重活, 必须经 to_thread 调用)"""
    name = detail["nickName"]
    uid = mask_steam_id(detail["steamId"])

    img = _open_rgba(TEXTURE / "base" / "bg.jpg")
    img_bg = resize_lanczos(_open_rgba(TEXTURE / "bg" / "2.jpg"), (1000, 2400))
    new_alpha = Image.new("L", img_bg.size, 90)
    img_bg_out = Image.merge("RGBA", img_bg.split()[:3] + (new_alpha,))
    img.paste(img_bg_out, (0, 0), img_bg_out)

    titel_img = _open_rgba(TEXTURE / "base" / "title_bg.png")
    easy_paste(titel_img, round_head, (112, 108), "cc")
    draw_title_info(titel_img, name, uid)
    _draw_level_badge(
        titel_img,
        fall,
        downloaded_images.get(fall["levelIcon"]),
    )
    img.paste(titel_img, (0, 55), titel_img)

    _draw_base_panel(img, detail)
    _draw_map_panel(img, detail, downloaded_images)
    _draw_weapon_panel(img, detail, downloaded_images)
    _draw_score_panel(img, detail)

    img_up = _open_rgba(TEXTURE / "base" / "footer.png")
    img.paste(img_up, (0, 2350), img_up)

    return img


def _draw_base_panel(img: Image.Image, detail: UserHomedetailData) -> None:
    draw_banner(img, "基础", 350)

    panel = _open_rgba(TEXTURE / "base" / "basehome_bg.png")
    draw = ImageDraw.Draw(panel)

    row1: list[tuple[int, str]] = [
        (260, f"{detail['hours']:.1f}"),
        (415, f"{detail['rating']:.2f}"),
        (570, f"{detail['rws']:.2f}"),
        (725, f"{detail['adr']:.2f}"),
        (880, format_ratio(detail["entryKillRatio"])),
    ]
    row2: list[tuple[int, str]] = [
        (105, str(detail["rank"])),
        (260, str(detail["cnt"])),
        (415, format_ratio(detail["winRate"])),
        (570, f"{detail['kd']:.2f}"),
        (725, format_ratio(detail["headShotRatio"])),
        (880, format_ratio(detail["awpKillRatio"])),
    ]

    for x, text in row1:
        draw.text((x, 80), text, (255, 255, 255, 255), csgo_font_42, "mm")
    for x, text in row2:
        draw.text((x, 230), text, (255, 255, 255, 255), csgo_font_42, "mm")

    img.paste(panel, (0, 410), panel)


def _draw_map_panel(
    img: Image.Image,
    detail: UserHomedetailData,
    downloaded_images: dict[str, Image.Image],
) -> None:
    draw_banner(img, "地图", 780)

    for i in range(min(_MAX_MAPS, len(detail["hotMaps"]))):
        usr_map = detail["hotMaps"][i]

        map_img = resize_lanczos(
            _pick_image(downloaded_images, usr_map["mapImage"]), (470, 180)
        )
        new_alpha = Image.new("L", map_img.size, 128)
        map_img = Image.merge("RGBA", (map_img.split()[:3] + (new_alpha,)))

        map_logo = resize_lanczos(
            _pick_image(downloaded_images, usr_map["mapLogo"]), (50, 50)
        )
        easy_paste(map_img, map_logo, (40, 60), "cc")
        rank_img = resize_lanczos(
            _open_rgba(
                TEXTURE / "rank_gp" / f"{_clamp_rank(usr_map['rank'])}.png"
            ),
            (100, 40),
        )
        easy_paste(map_img, rank_img, (70, 120), "cc")

        map_draw = ImageDraw.Draw(map_img)
        total_match = usr_map["totalMatch"]
        avg_win = usr_map["winCount"] / total_match if total_match else 0.0
        avg_rat = usr_map["ratingSum"] / total_match if total_match else 0.0
        avg_map_adr = usr_map["totalAdr"] / total_match if total_match else 0.0

        map_draw.text(
            (72, 60),
            fit_text(usr_map["mapName"], csgo_font_20, 115),
            (255, 255, 255, 255),
            csgo_font_20,
            "lm",
        )
        columns: list[tuple[int, str, str]] = [
            (168, str(total_match), "场次"),
            (252, format_ratio(avg_win), "胜率"),
            (340, f"{avg_rat:.2f}", "RT"),
            (425, f"{avg_map_adr:.0f}", "ADR"),
        ]
        for x, value, label in columns:
            map_draw.text(
                (x, 80), value, (255, 255, 255, 255), csgo_font_26, "mm"
            )
            map_draw.text(
                (x, 120), label, (255, 255, 255, 255), csgo_font_18, "mm"
            )

        site_x = 20 if i % 2 == 0 else 520
        site_y = 890 + 200 * (i // 2)
        img.paste(map_img, (site_x, site_y), map_img)


def _draw_weapon_panel(
    img: Image.Image,
    detail: UserHomedetailData,
    downloaded_images: dict[str, Image.Image],
) -> None:
    draw_banner(img, "武器", 1300)

    for i in range(min(_MAX_WEAPONS, len(detail["hotWeapons"]))):
        usr_weapon = detail["hotWeapons"][i]

        card = resize_lanczos(
            _open_rgba(TEXTURE / "base" / "weapon_bg.png"), (500, 110)
        )
        # 贴图烘焙的「首发命中 / 击杀时间」接口无对应字段, 用同卡干净纹理
        # 盖掉整排灰标签, 改画真实指标, 免得半排旧标签和新文字混在一起
        clean_strip = card.crop((0, 44, 500, 70))
        card.paste(clean_strip, (0, 70))
        card_draw = ImageDraw.Draw(card)

        weapon_img = _pick_image(downloaded_images, usr_weapon["weaponImage"])
        weapon_img = resize_lanczos(
            weapon_img,
            (
                max(1, int(weapon_img.size[0] * 0.2)),
                max(1, int(weapon_img.size[1] * 0.2)),
            ),
        )
        easy_paste(card, weapon_img, (100, 54), "cc")

        weapon_kill = usr_weapon["weaponKill"]
        head_shot = usr_weapon["weaponHeadShot"]
        avg_heat = head_shot / weapon_kill if weapon_kill else 0.0

        card_draw.text(
            (77, 16),
            fit_text(usr_weapon["weaponName"], csgo_font_18, 108),
            (255, 255, 255, 255),
            csgo_font_18,
            "mm",
        )
        card_draw.text(
            (470, 31),
            format_ratio(avg_heat),
            (255, 255, 255, 255),
            csgo_font_20,
            "rm",
        )

        columns: list[tuple[int, str, str]] = [
            (204, str(weapon_kill), "击杀数"),
            (283, str(usr_weapon["totalMatch"]), "场次"),
            (373, str(head_shot), "爆头数"),
        ]
        for x, value, label in columns:
            card_draw.text(
                (x, 58), value, (255, 255, 255, 255), csgo_font_22, "mm"
            )
            card_draw.text(
                (x, 83), label, (200, 200, 200, 255), csgo_font_18, "mm"
            )

        site_x = 0 if i % 2 == 0 else 500
        site_y = 1390 + 120 * (i // 2)
        img.paste(card, (site_x, site_y), card)


def _draw_score_panel(img: Image.Image, detail: UserHomedetailData) -> None:
    draw_banner(img, "分数曲线", 1880)
    draw_score_chart(
        img,
        _CHART_PANEL,
        _CHART_PLOT,
        detail["historyComprehensiveScores"],
        detail["historyDates"],
        label_every=_SCORE_LABEL_EVERY,
        max_date_labels=_MAX_DATE_LABELS,
    )


def _draw_level_badge(
    titel_img: Image.Image,
    fall: UserFall,
    level_icon: Image.Image | None,
) -> None:
    draw = ImageDraw.Draw(titel_img)
    draw.rounded_rectangle(
        (596, 22, 978, 214), radius=18, fill=(6, 20, 32, 150)
    )
    draw.text(
        (626, 40),
        fall["levelTitle"],
        (240, 248, 255, 255),
        csgo_font_28,
    )
    draw.text(
        (626, 78),
        f"Lv.{fall['curLevel']}",
        (150, 205, 235, 255),
        csgo_font_20,
    )
    draw.text(
        (760, 78),
        fall["statusDesc"],
        (160, 190, 210, 255),
        csgo_font_18,
    )

    bar_left, bar_top, bar_right = 626, 118, 866
    draw.rounded_rectangle(
        (bar_left, bar_top, bar_right, bar_top + 14),
        radius=7,
        fill=(255, 255, 255, 45),
    )
    progress = min(max(fall["levelUpProgress"], 0), 100)
    filled = bar_left + int((bar_right - bar_left) * progress / 100)
    if filled > bar_left:
        draw.rounded_rectangle(
            (bar_left, bar_top, filled, bar_top + 14),
            radius=7,
            fill=(64, 196, 255, 255),
        )
    draw.text(
        (bar_left, bar_top + 20),
        f"升级进度 {progress}%",
        (205, 225, 240, 255),
        csgo_font_18,
    )

    if level_icon is not None:
        icon = resize_lanczos(level_icon, _LEVEL_ICON_SIZE)
        easy_paste(titel_img, icon, (930, 118), "cc")


def draw_title_info(titel_img: Image.Image, name: str, uid: str) -> None:
    """在标题图像上绘制用户信息"""
    head_draw = ImageDraw.Draw(titel_img)
    head_draw.text(
        (250, 50),
        fit_text(name, csgo_font_42, 320),
        (255, 255, 255, 255),
        csgo_font_42,
    )
    head_draw.text((250, 100), uid, (255, 255, 255, 255), csgo_font_30)
    head_draw.line([(250, 150), (550, 150)], fill="white", width=2)
