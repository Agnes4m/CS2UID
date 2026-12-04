import math
from pathlib import Path

from PIL import Image, ImageDraw

from gsuid_core.logger import logger
from gsuid_core.pool import to_thread
from gsuid_core.utils.image.convert import convert_img, text2pic
from gsuid_core.utils.image.image_tools import draw_pic_with_ring, easy_paste

from ..utils.api.models import UserDetailData
from ..utils.csgo_api import pf_api
from ..utils.csgo_font import csgo_font_20, csgo_font_30, csgo_font_42
from ..utils.error_reply import get_error, not_msg
from .csgo_path import TEXTURE
from .utils import assign_rank, batch_download_images, mask_steam_id

_PLACEHOLDER_SIZE = (200, 600)


async def get_csgo_info_img(uid: str, season: str = "") -> str | bytes:
    detail = await pf_api.get_userdetail(uid, season)

    if isinstance(detail, int):
        return get_error(detail)

    if str(detail["statusCode"]) != "0":
        return f"数据过期，错误代码为{detail['statusCode']}"

    logger.debug(f"[CS2][PF] 用户信息 uid={uid} season={season}")

    if len(detail["data"]["scoreList"]) == 0:
        return await text2pic(
            f"⚠️ {not_msg}\nSteamID: {mask_steam_id(uid)}\n"
            "请确认该账号是否在完美平台打过天梯/对战",
        )
    return await draw_csgo_info_img(detail["data"])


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


async def draw_csgo_info_img(detail: UserDetailData) -> bytes | str:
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
    for usr_weapon in detail["hotWeapons2"][:8]:
        url_list.append((usr_weapon["image"], "weapon"))

    # 批量下载所有图片
    downloaded_images = await batch_download_images(url_list)

    rank_score = detail["pvpScore"]
    rank = await assign_rank(rank_score)

    head = _pick_image(downloaded_images, detail["avatar"])
    round_head = await to_thread(draw_pic_with_ring)(head, 100)

    img = await to_thread(_render_csgo_info_img)(
        detail, downloaded_images, rank, rank_score, round_head
    )
    return await convert_img(img)


def _render_csgo_info_img(
    detail: UserDetailData,
    downloaded_images: dict[str, Image.Image],
    rank: tuple[str, float],
    rank_score: int,
    round_head: Image.Image,
) -> Image.Image:
    """渲染个人信息大图(纯 PIL 重活, 必须经 to_thread 调用)"""
    name = detail["name"]
    uid = mask_steam_id(detail["steamId"])

    # 背景图
    img = _open_rgba(TEXTURE / "base" / "bg.jpg")
    img_bg = _open_rgba(TEXTURE / "bg" / "1.jpg").resize((1000, 2400))
    img_bg_out = create_background(img_bg)
    img.paste(img_bg_out, (0, 0), img_bg_out)

    # 标题
    titel_img = _open_rgba(TEXTURE / "base" / "title_bg.png")
    place_avatar_in_title(titel_img, round_head, name, uid)

    # 颜色小标识
    add_summary_and_stars(titel_img, detail)

    img.paste(titel_img, (0, 55), titel_img)

    # 基础信息表
    main1_img = _open_rgba(TEXTURE / "base" / "banner.png")
    main1_draw = ImageDraw.Draw(main1_img)
    main1_draw.text((50, 10), "基础", (255, 255, 255, 255), csgo_font_42)

    img.paste(main1_img, (0, 350), main1_img)

    # 主信息
    main2_img = _open_rgba(TEXTURE / "base" / "base_bg.png")
    if detail["stars"] < 10:
        rank_img = _open_rgba(TEXTURE / "base" / "rank_logo.png").resize(
            (120, 120)
        )
        rank_draw = ImageDraw.Draw(rank_img)
        rank_draw.text(
            (58, 58), rank[0], (255, 255, 255, 255), csgo_font_30, "mm"
        )
    else:
        if detail["stars"] >= 50:
            pj_img = "3.png"
        elif detail["stars"] >= 25:
            pj_img = "2.png"
        else:
            pj_img = "1.png"

        rank_img = _open_rgba(TEXTURE / "rank" / pj_img).resize((100, 120))

    easy_paste(main2_img, rank_img, (100, 100), "cc")
    if detail["stars"] > 0:
        star_num = ImageDraw.Draw(main2_img)
        star_num.text(
            (102, 180),
            f"⭐ x {detail['stars']}",
            (255, 255, 255, 255),
            csgo_font_30,
            "mm",
        )

    main2_draw = ImageDraw.Draw(main2_img)

    main2_draw.text(
        (260, 80),
        f"{detail['avgWe']:.1f}",
        (255, 255, 255, 255),
        csgo_font_42,
        "mm",
    )
    main2_draw.text(
        (415, 80),
        f"{detail['pwRating']:.2f}",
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
        f"{detail['mvpCount']}",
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
        new_alpha = Image.new("L", map_img.size, 90)
        map_img = Image.merge("RGBA", (map_img.split()[:3] + (new_alpha,)))

        map_logo = _pick_image(downloaded_images, usr_map["mapLogo"])
        map_logo = map_logo.resize((50, 50))
        easy_paste(map_img, map_logo, (40, 100), "cc")
        map_draw = ImageDraw.Draw(map_img)
        map_draw.text(
            (110, 100),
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
        map_draw.text((180, 120), "场次", "white", csgo_font_20, "mm")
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
        adr = usr_map["totalAdr"] / total_match if total_match else 0.0
        map_draw.text(
            (380, 80),
            f"{avg_rat:.2f} / {adr:.0f}",
            (255, 255, 255, 255),
            csgo_font_30,
            "mm",
        )
        map_draw.text(
            (380, 120), "RT/ADR", (255, 255, 255, 255), csgo_font_20, "mm"
        )
        site_x = 20 if i % 2 == 0 else 520
        site_y = 1090 + 200 * (i // 2 - 1)
        img.paste(map_img, (site_x, site_y), map_img)

    # 武器信息表
    main3_img = _open_rgba(TEXTURE / "base" / "banner.png")
    main3_draw = ImageDraw.Draw(main3_img)
    main3_draw.text((50, 10), "武器", (255, 255, 255, 255), csgo_font_42)

    img.paste(main3_img, (0, 1300), main3_img)

    # 武器
    for i in range(min(8, len(detail["hotWeapons2"]))):
        usr_weapon = detail["hotWeapons2"][i]

        base_img = _open_rgba(TEXTURE / "base" / "weapon_bg.png").resize(
            (500, 110)
        )
        weapon_img = _pick_image(downloaded_images, usr_weapon["image"])
        weapon_img = weapon_img.resize(
            (int(weapon_img.size[0] * 0.2), int(weapon_img.size[1] * 0.2))
        )
        easy_paste(base_img, weapon_img, (100, 70), "cc")

        weapon_draw = ImageDraw.Draw(base_img)
        weapon_draw.text(
            (77, 17),
            usr_weapon["nameZh"],
            (255, 255, 255, 255),
            csgo_font_20,
            "mm",
        )
        weapon_draw.text(
            (204, 60),
            str(usr_weapon["killNum"]),
            (255, 255, 255, 255),
            csgo_font_20,
            "mm",
        )
        weapon_draw.text(
            (375, 60),
            f"{usr_weapon['avgTimeToKill']}ms",
            (255, 255, 255, 255),
            csgo_font_20,
            "mm",
        )
        first_shot = usr_weapon["firstShotAccuracy"]
        weapon_draw.text(
            (285, 60),
            f"{first_shot * 100:.2f}%" if first_shot is not None else "N/A",
            (255, 255, 255, 255),
            csgo_font_20,
            "mm",
        )
        spray = usr_weapon["sprayAccuracy"]
        weapon_draw.text(
            (285, 60),
            f"{spray * 100:.2f}%" if spray is not None else "N/A",
            (255, 255, 255, 255),
            csgo_font_20,
            "mm",
        )
        headshot_rate = usr_weapon["headshotRate"]
        weapon_draw.text(
            (430, 31),
            f"{headshot_rate * 100:.2f}" if headshot_rate is not None else "0",
            (255, 255, 255, 255),
            csgo_font_20,
            "mm",
        )

        site_x = 0 if i % 2 == 0 else 500
        site_y = 1510 + 120 * (i // 2 - 1)
        img.paste(base_img, (site_x, site_y), base_img)

    # 天梯段位
    main4_img = _open_rgba(TEXTURE / "base" / "banner.png")
    main4_draw = ImageDraw.Draw(main4_img)
    main4_draw.text((50, 10), "分数曲线", (255, 255, 255, 255), csgo_font_42)
    img.paste(main4_img, (0, 1880), main4_img)

    score_list = detail["historyScores"]
    if len(score_list) > 1:
        score_list = score_list[:10]
        max_score = max(score_list)
        min_score = min(score_list)

        y_start = (min_score // 10) * 10
        y_end = ((max_score // 10) + 1) * 10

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
        draw.line(
            [(padding, padding), (padding, height - padding)], fill="black"
        )

        for i in range(y_start, y_end + 1, 10):
            y = height - padding - (i - y_start) * scale
            draw.line([(padding - 5, y), (padding, y)], fill="black")
            draw.text(
                (padding - 50, y - 15), str(i), fill="white", font=csgo_font_20
            )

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

        curve_points: list[tuple[float, float]] = []
        for i, score in enumerate(reversed(score_list)):
            x = padding + i * (width - 2 * padding) / (len(score_list) - 1)
            y = height - padding - (score - y_start) * scale
            curve_points.append((x, y))

            draw.ellipse((x - 6, y - 6, x + 6, y + 6), fill="blue")
            draw.text(
                (x - 15, y - 30), str(score), fill="white", font=csgo_font_20
            )

        draw.line(curve_points, fill="yellow", width=3)
        img.paste(img_line, (0, 1900), img_line)

    # 五数据图
    filtered_data = {
        "枪法": detail["shot"],
        "致胜": detail["victory"],
        "突破": detail["breach"],
        "狙杀": detail["snipe"],
        "道具": detail["prop"],
    }
    width = 400
    height = 400
    padding = 50
    center = (width // 2, height // 2)
    radius = 100  # 半径

    five_img = Image.new("RGBA", (width, height), (255, 255, 255, 0))
    draw = ImageDraw.Draw(five_img)

    num_vars = len(filtered_data)
    angle = 2 * math.pi / num_vars
    radar_points: list[tuple[float, float]] = []

    for i, (_label, value) in enumerate(filtered_data.items()):
        x = center[0] + radius * (value / 10) * math.cos(
            i * angle - math.pi / 2
        )
        y = center[1] + radius * (value / 10) * math.sin(
            i * angle - math.pi / 2
        )
        radar_points.append((x, y))

        draw.line([center, (x, y)], fill="black", width=2)

    template_points: list[tuple[float, float]] = []
    for i in range(num_vars):
        x = center[0] + radius * math.cos(i * angle - math.pi / 2)
        y = center[1] + radius * math.sin(i * angle - math.pi / 2)
        template_points.append((x, y))

    draw.polygon(template_points, fill=(200, 200, 200, 255), outline="black")

    draw.polygon(radar_points, fill=(135, 206, 250, 128), outline="blue")

    draw.line(radar_points + [radar_points[0]], fill="blue", width=2)

    for i, (_label, value) in enumerate(filtered_data.items()):
        x = center[0] + (radius + 30) * math.cos(i * angle - math.pi / 2)
        y = center[1] + (radius + 30) * math.sin(i * angle - math.pi / 2)

        text = f"{value:.2f}\n{_label}"

        text_size = draw.textbbox((0, 0), text, font=csgo_font_20)
        text_width = text_size[2] - text_size[0]
        text_height = text_size[3] - text_size[1]

        text_x = x - text_width / 2
        text_y = y - text_height / 2

        draw.text((text_x, text_y), text, fill="white", font=csgo_font_20)
    img.paste(five_img, (600, 1950), five_img)

    # 底
    img_up = _open_rgba(TEXTURE / "base" / "footer.png")
    img.paste(img_up, (0, 2340), img_up)

    return img


def create_background(img_bg: Image.Image) -> Image.Image:
    """创建带有透明度的新背景图像"""
    new_alpha = Image.new("L", img_bg.size, 128)
    return Image.merge("RGBA", img_bg.split()[:3] + (new_alpha,))


def place_avatar_in_title(
    titel_img: Image.Image, round_head: Image.Image, name: str, uid: str
) -> None:
    """在标题图像中放置头像和文本信息"""
    easy_paste(titel_img, round_head, (112, 108), "cc")
    head_draw = ImageDraw.Draw(titel_img)
    head_draw.text((250, 50), name, (255, 255, 255, 255), csgo_font_42)
    head_draw.text((250, 100), uid, (255, 255, 255, 255), csgo_font_30)
    head_draw.line([(250, 150), (550, 150)], fill="white", width=2)


def add_summary_and_stars(
    titel_img: Image.Image, detail: UserDetailData
) -> None:
    """在标题图像中添加评价和星级"""
    pj_img = _open_rgba(TEXTURE / "base" / "blue.png")
    pj_text = detail["summary"]
    pj_draw = ImageDraw.Draw(pj_img)
    pj_draw.text(
        (118, 24), f"评价：{pj_text}", (255, 255, 255, 255), csgo_font_30, "mm"
    )
    titel_img.paste(pj_img, (235, 170), pj_img)

    if detail["stars"] > 0:
        st_img = _open_rgba(TEXTURE / "base" / "red.png")
        st_text = detail["stars"]
        st_draw = ImageDraw.Draw(st_img)
        st_draw.text(
            (118, 24),
            f"⭐: {st_text}个",
            (255, 255, 255, 255),
            csgo_font_30,
            "mm",
        )
        titel_img.paste(st_img, (480, 170), st_img)
