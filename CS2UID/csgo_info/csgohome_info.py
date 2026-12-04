import asyncio
import math
from pathlib import Path

from PIL import Image, ImageDraw

from gsuid_core.logger import logger
from gsuid_core.pool import to_thread
from gsuid_core.utils.image.convert import convert_img, text2pic
from gsuid_core.utils.image.image_tools import draw_pic_with_ring, easy_paste

from ..utils.api.models import UserFall, UserHomedetailData
from ..utils.csgo_api import pf_api
from ..utils.csgo_font import csgo_font_20, csgo_font_30, csgo_font_42
from ..utils.error_reply import get_error, not_msg
from .csgo_path import TEXTURE
from .utils import batch_download_images, mask_steam_id

_PLACEHOLDER_SIZE = (200, 600)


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
    """取已下载好的图片, 缺失时返回黑色占位图"""
    if url in images:
        return images[url]
    return Image.new("RGBA", _PLACEHOLDER_SIZE, (0, 0, 0, 255))


async def draw_csgohome_info_img(
    detail: UserHomedetailData, fall: UserFall
) -> bytes | str:
    if not detail:
        return "数据已过期，请重新查询"

    # 提取用户信息
    avatar = detail["avatar"]

    # 收集所有需要下载的图片 URL
    url_list: list[tuple[str, str]] = [(avatar, "avatar")]

    # 地图图片
    for usr_map in detail["hotMaps"][:4]:
        url_list.append((usr_map["mapImage"], "map"))
        url_list.append((usr_map["mapLogo"], "map"))

    # 武器图片
    for usr_weapon in detail["hotWeapons"][:8]:
        url_list.append((usr_weapon["weaponImage"], "weapon"))

    # 批量下载所有图片
    downloaded_images = await batch_download_images(url_list)

    head = _pick_image(downloaded_images, detail["avatar"])
    round_head = await to_thread(draw_pic_with_ring)(head, 100)

    img = await to_thread(_render_csgohome_info_img)(
        detail, downloaded_images, round_head
    )
    return await convert_img(img)


def _render_csgohome_info_img(
    detail: UserHomedetailData,
    downloaded_images: dict[str, Image.Image],
    round_head: Image.Image,
) -> Image.Image:
    """渲染国服主页大图(纯 PIL 重活, 必须经 to_thread 调用)"""
    name = detail["nickName"]
    uid = mask_steam_id(detail["steamId"])

    # 背景图
    img = _open_rgba(TEXTURE / "base" / "bg.jpg")
    img_bg = _open_rgba(TEXTURE / "bg" / "2.jpg").resize((1000, 2400))
    new_alpha = Image.new("L", img_bg.size, 90)
    img_bg_out = Image.merge("RGBA", img_bg.split()[:3] + (new_alpha,))
    img.paste(img_bg_out, (0, 0), img_bg_out)

    # 处理标题
    titel_img = _open_rgba(TEXTURE / "base" / "title_bg.png")

    # 合成标题图像
    easy_paste(titel_img, round_head, (112, 108), "cc")
    draw_title_info(titel_img, name, uid)

    rank_score = detail["rank"]

    img.paste(titel_img, (0, 55), titel_img)

    # 基础信息表
    main1_img = _open_rgba(TEXTURE / "base" / "banner.png")
    main1_draw = ImageDraw.Draw(main1_img)
    main1_draw.text((50, 10), "基础", (255, 255, 255, 255), csgo_font_42)

    img.paste(main1_img, (0, 350), main1_img)

    # 主信息
    main2_img = _open_rgba(TEXTURE / "base" / "basehome_bg.png")

    main2_draw = ImageDraw.Draw(main2_img)

    main2_draw.text(
        (260, 80),
        f"{detail['hours']:.1f}",
        (255, 255, 255, 255),
        csgo_font_42,
        "mm",
    )
    main2_draw.text(
        (415, 80),
        f"{detail['rating']:.2f}",
        (255, 255, 255, 255),
        csgo_font_42,
        "mm",
    )
    main2_draw.text(
        (570, 80),
        f"{detail['rws']:.2f}",
        (255, 255, 255, 255),
        csgo_font_42,
        "mm",
    )
    main2_draw.text(
        (725, 80),
        f"{detail['adr']:.2f}",
        (255, 255, 255, 255),
        csgo_font_42,
        "mm",
    )
    main2_draw.text(
        (880, 80),
        f"{detail['entryKillRatio'] * 100:.2f}%",
        (255, 255, 255, 255),
        csgo_font_42,
        "mm",
    )
    main2_draw.text(
        (105, 230), str(rank_score), (255, 255, 255, 255), csgo_font_42, "mm"
    )
    main2_draw.text(
        (260, 230),
        str(detail["cnt"]),
        (255, 255, 255, 255),
        csgo_font_42,
        "mm",
    )
    main2_draw.text(
        (415, 230),
        f"{detail['winRate'] * 100:.1f}%",
        (255, 255, 255, 255),
        csgo_font_42,
        "mm",
    )
    main2_draw.text(
        (570, 230),
        f"{detail['kd']:.2f}",
        (255, 255, 255, 255),
        csgo_font_42,
        "mm",
    )
    main2_draw.text(
        (725, 230),
        f"{detail['headShotRatio'] * 100:.1f}%",
        (255, 255, 255, 255),
        csgo_font_42,
        "mm",
    )
    main2_draw.text(
        (880, 230),
        f"{detail['awpKillRatio']}",
        (255, 255, 255, 255),
        csgo_font_42,
        "mm",
    )

    img.paste(main2_img, (0, 410), main2_img)

    # 地图信息表
    main1_img = _open_rgba(TEXTURE / "base" / "banner.png")
    main1_draw = ImageDraw.Draw(main1_img)
    main1_draw.text((50, 10), "地图", (255, 255, 255, 255), csgo_font_42)

    img.paste(main1_img, (0, 780), main1_img)

    # 地图
    for i in range(min(4, len(detail["hotMaps"]))):
        usr_map = detail["hotMaps"][i]

        map_img = _pick_image(downloaded_images, usr_map["mapImage"])
        map_img = map_img.resize((470, 180))
        new_alpha = Image.new("L", map_img.size, 128)
        map_img = Image.merge("RGBA", (map_img.split()[:3] + (new_alpha,)))

        map_logo = _pick_image(downloaded_images, usr_map["mapLogo"])
        map_logo = map_logo.resize((50, 50))
        easy_paste(map_img, map_logo, (40, 60), "cc")
        rank_png = (
            f"{usr_map['rank'] if usr_map['rank'] is not None else '0'}.png"
        )
        rank_img = _open_rgba(TEXTURE / "rank_gp" / rank_png).resize((100, 40))

        easy_paste(map_img, rank_img, (70, 120), "cc")

        map_draw = ImageDraw.Draw(map_img)
        map_draw.text(
            (110, 60),
            usr_map["mapName"],
            (255, 255, 255, 255),
            csgo_font_20,
            "mm",
        )
        map_draw.text(
            (180, 80),
            str(usr_map["totalMatch"]),
            (255, 255, 255, 255),
            csgo_font_30,
            "mm",
        )
        map_draw.text(
            (180, 120), "场次", (255, 255, 255, 255), csgo_font_20, "mm"
        )
        total_match = usr_map["totalMatch"]
        avg_win = usr_map["winCount"] / total_match if total_match else 0.0
        map_draw.text(
            (260, 80),
            f"{avg_win * 100:.1f}%",
            (255, 255, 255, 255),
            csgo_font_30,
            "mm",
        )
        map_draw.text(
            (260, 120), "胜率", (255, 255, 255, 255), csgo_font_20, "mm"
        )
        avg_rat = usr_map["ratingSum"] / total_match if total_match else 0.0
        avg_map_adr = usr_map["totalAdr"] / total_match if total_match else 0.0
        map_draw.text(
            (380, 80),
            f"{avg_rat:.2f} / {avg_map_adr:.0f}",
            (255, 255, 255, 255),
            csgo_font_30,
            "mm",
        )
        map_draw.text((380, 120), "RT/ADR", "white", csgo_font_20, "mm")
        site_x = 20 if i % 2 == 0 else 520
        site_y = 1090 + 200 * (i // 2 - 1)
        img.paste(map_img, (site_x, site_y), map_img)

    # 武器信息表
    main3_img = _open_rgba(TEXTURE / "base" / "banner.png")
    main3_draw = ImageDraw.Draw(main3_img)
    main3_draw.text((50, 10), "武器", (255, 255, 255, 255), csgo_font_42)

    img.paste(main3_img, (0, 1300), main3_img)

    # 武器
    for i in range(min(8, len(detail["hotWeapons"]))):
        usr_weapon = detail["hotWeapons"][i]

        base_img = _open_rgba(TEXTURE / "base" / "weapon_bg.png").resize(
            (500, 110)
        )
        weapon_img = _pick_image(downloaded_images, usr_weapon["weaponImage"])
        weapon_img = weapon_img.resize(
            (int(weapon_img.size[0] * 0.2), int(weapon_img.size[1] * 0.2))
        )
        easy_paste(base_img, weapon_img, (100, 70), "cc")

        weapon_draw = ImageDraw.Draw(base_img)
        weapon_draw.text(
            (77, 17),
            usr_weapon["weaponName"],
            (255, 255, 255, 255),
            csgo_font_20,
            "mm",
        )
        weapon_draw.text(
            (204, 60),
            str(usr_weapon["weaponKill"]),
            (255, 255, 255, 255),
            csgo_font_20,
            "mm",
        )
        weapon_kill = usr_weapon["weaponKill"]
        avg_heat = (
            usr_weapon["weaponHeadShot"] / weapon_kill if weapon_kill else 0.0
        )
        weapon_draw.text(
            (430, 31), f"{avg_heat * 100:.2f}", "white", csgo_font_20, "mm"
        )

        site_x = 0 if i % 2 == 0 else 500
        site_y = 1510 + 120 * (i // 2 - 1)
        img.paste(base_img, (site_x, site_y), base_img)

    # 天梯段位
    main4_img = _open_rgba(TEXTURE / "base" / "banner.png")
    main4_draw = ImageDraw.Draw(main4_img)
    main4_draw.text((50, 10), "分数曲线", (255, 255, 255, 255), csgo_font_42)
    img.paste(main4_img, (0, 1880), main4_img)

    score_list = detail["historyRatings"]
    if len(score_list) > 1:
        score_list = score_list[:10]
        # 获取最大值和最小值
        max_score = max(score_list)
        min_score = min(score_list)

        # 向下取整和向上取整到十的倍数
        y_start = (min_score // 10) * 10  # 向下取整
        y_end = ((max_score // 10) + 1) * 10  # 向上取整

        # 图像设置
        width = 700
        height = 480
        padding = 100
        img_line = Image.new("RGBA", (width, height), (255, 255, 255, 0))
        draw = ImageDraw.Draw(img_line)
        scale = (height - 2 * padding) / (y_end - y_start)

        # 绘制坐标轴
        draw.line(
            [(padding, height - padding), (width - padding, height - padding)],
            fill="black",
        )
        draw.line(
            [(padding, padding), (padding, height - padding)], fill="black"
        )

        # 标注 Y 轴
        for i in range(math.ceil(y_start), math.ceil(y_end) + 1, 10):
            y = height - padding - (i - y_start) * scale
            draw.line([(padding - 5, y), (padding, y)], fill="black")
            draw.text(
                (padding - 50, y - 15), str(i), fill="white", font=csgo_font_20
            )

        # 标注 X 轴
        for i in range(len(score_list)):
            x = padding + i * (width - 2 * padding) / (len(score_list) - 1)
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

        # 绘制折线和数据点
        points: list[tuple[float, float]] = []
        for i, score in enumerate(reversed(score_list)):
            x = padding + i * (width - 2 * padding) / (len(score_list) - 1)
            y = height - padding - (score - y_start) * scale
            points.append((x, y))

            draw.ellipse((x - 6, y - 6, x + 6, y + 6), fill="blue")
            draw.text(
                (x - 15, y - 30), str(score), fill="white", font=csgo_font_20
            )

        # 绘制折线
        draw.line(points, fill="yellow", width=3)
        img.paste(img_line, (0, 1900), img_line)

    img_up = _open_rgba(TEXTURE / "base" / "footer.png")
    img.paste(img_up, (0, 2340), img_up)

    return img


def draw_title_info(titel_img: Image.Image, name: str, uid: str) -> None:
    """在标题图像上绘制用户信息"""
    head_draw = ImageDraw.Draw(titel_img)
    head_draw.text((250, 50), name, (255, 255, 255, 255), csgo_font_42)
    head_draw.text((250, 100), uid, (255, 255, 255, 255), csgo_font_30)
    head_draw.line([(250, 150), (550, 150)], fill="white", width=2)
