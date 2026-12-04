import asyncio
from dataclasses import dataclass
from pathlib import Path
from typing import TypedDict, TypeGuard

from PIL import Image, ImageDraw

from gsuid_core.logger import logger
from gsuid_core.pool import to_thread
from gsuid_core.utils.image.convert import convert_img
from gsuid_core.utils.image.image_tools import draw_pic_with_ring, easy_paste

from ..utils.api.models import SteamGet, TagDecoration, UserHomedetailData
from ..utils.api.models_5e import UserHomeDetail5
from ..utils.csgo_api import api_5e, pf_api
from ..utils.csgo_font import csgo_font_20, csgo_font_30, csgo_font_42
from ..utils.error_reply import get_error
from .csgo_path import TEXTURE
from .utils import (
    batch_download_images,
    mask_steam_id,
    resize_image_to_percentage,
)

_PLACEHOLDER_SIZE = (200, 600)

# 库存图每行 3 个、最多画 24 件, 超出部分不下载也不渲染。
_MAX_RENDER_ITEMS = 24

quality_mapping: dict[str, tuple[str, str | None]] = {
    "高级": ("blue", None),
    "奇异": ("hotpink", None),
    "卓越": ("purple", None),
    "非凡": ("hotpink", "☆"),
    "工业级": ("royalblue", ""),
    "军规级": ("MediumBlue", ""),
    "受限": ("mediumorchid", ""),
    "保密": ("fuchsia", ""),
    "隐秘": ("red", ""),
    "违禁": ("yellow", ""),
    "_default": ("black", None),
}

wear_color_mapping: dict[str, str] = {
    "崭新出厂": "DarkGreen",
    "略有磨损": "green",
    "久经沙场": "Olive",
    "破损不堪": "Red",
    "战痕累累": "FireBrick",
    "_default": "black",
}

category_to_key: dict[str, str] = {
    "Type": "类型",
    "Quality": "类别",
    "Rarity": "品质",
    "Weapon": "武器",
    "ItemSet": "收藏品",
    "Exterior": "外观",
}


class FiveEItem(TypedDict, total=False):
    """5E库存条目(接口字段名不固定, 均为可选)"""

    name: str
    marketName: str
    market_name: str
    picUrl: str
    pic_url: str
    image_url: str
    suggestPrice: int | str
    suggest_price: int | str
    price: int | str
    steamPrice: int | str
    steam_price: int | str


class TagInfo(TypedDict):
    """物品标签中绘图需要的字段"""

    quality: str
    wear: str


@dataclass
class FiveEInventory:
    """5E库存主体"""

    total: int
    items: list[FiveEItem]


def _as_item(raw: object) -> TypeGuard[FiveEItem]:
    return isinstance(raw, dict)


def _extract_inventory(raw: object) -> FiveEInventory:
    """从5E库存接口响应中提取库存主体, 结构异常时返回空库存"""
    if not isinstance(raw, dict):
        return FiveEInventory(total=0, items=[])
    payload: object = raw
    if "data" in raw:
        payload = raw["data"]
    if not isinstance(payload, dict):
        return FiveEInventory(total=0, items=[])

    raw_items: object = None
    if "list" in payload:
        raw_items = payload["list"]
    elif "previewItem" in payload:
        raw_items = payload["previewItem"]
    items: list[FiveEItem] = []
    if isinstance(raw_items, list):
        items = [item for item in raw_items if _as_item(item)]

    total = len(items)
    if "total" in payload:
        raw_total = payload["total"]
        if isinstance(raw_total, int):
            total = raw_total
    return FiveEInventory(total=total, items=items)


def _to_price(raw: object) -> float | None:
    """价格字段转 float, 非法值留痕后返回 None"""
    if not isinstance(raw, (int, float, str)):
        logger.warning(f"[CS2][5E] 价格字段类型异常: {raw!r}")
        return None
    try:
        return float(raw)
    except ValueError:
        logger.warning(f"[CS2][5E] 价格字段无法解析: {raw!r}")
        return None


def _item_price(item: FiveEItem) -> float | None:
    """取5E物品价格, 缺失或非法返回 None"""
    candidates: list[int | str] = []
    if "suggestPrice" in item:
        candidates.append(item["suggestPrice"])
    if "suggest_price" in item:
        candidates.append(item["suggest_price"])
    if "price" in item:
        candidates.append(item["price"])
    for raw in candidates:
        if not raw:
            continue
        value = _to_price(raw)
        if value is not None:
            return value
    return None


def _item_steam_price(item: FiveEItem) -> float | None:
    """取5E物品 steam 价格, 缺失或非法返回 None"""
    candidates: list[int | str] = []
    if "steamPrice" in item:
        candidates.append(item["steamPrice"])
    if "steam_price" in item:
        candidates.append(item["steam_price"])
    for raw in candidates:
        if not raw:
            continue
        value = _to_price(raw)
        if value is not None:
            return value
    return None


def _item_pic(item: FiveEItem) -> str:
    """取5E物品图片地址"""
    if "picUrl" in item:
        return item["picUrl"]
    if "pic_url" in item:
        return item["pic_url"]
    if "image_url" in item:
        return item["image_url"]
    return ""


def _item_name(item: FiveEItem) -> str:
    """取5E物品名称"""
    if "name" in item:
        return item["name"]
    if "marketName" in item:
        return item["marketName"]
    if "market_name" in item:
        return item["market_name"]
    return "?"


def _open_rgba(path: Path) -> Image.Image:
    """打开贴图并转 RGBA(同步重活, 必须经 to_thread 调用)"""
    with Image.open(path) as img:
        img.load()
        return img.convert("RGBA")


def _canvas(canvas_h: int, bg_name: str, alpha: int) -> Image.Image:
    """绘制库存图背景"""
    img = _open_rgba(TEXTURE / "base" / "bg.jpg").resize((1000, canvas_h))
    img_bg = _open_rgba(TEXTURE / "bg" / bg_name).resize((1000, canvas_h))
    new_alpha = Image.new("L", img_bg.size, alpha)
    img_bg_out = Image.merge("RGBA", img_bg.split()[:3] + (new_alpha,))
    img.paste(img_bg_out, (0, 0), img_bg_out)
    return img


def process_tags(tags: list[TagDecoration]) -> TagInfo:
    """处理物品标签, 只取品质与外观"""
    info: TagInfo = {"quality": "_default", "wear": ""}
    for item in tags:
        category = item["category"]
        if category not in category_to_key:
            continue
        key = category_to_key[category]
        if key == "品质":
            info["quality"] = item["name"]
        elif key == "外观":
            info["wear"] = item["name"]
    return info


async def get_csgo_goods_img(uid: str) -> str | bytes:
    detail, base = await asyncio.gather(
        pf_api.get_steamgoods(uid),
        pf_api.get_csgohomedetail(uid),
    )

    if isinstance(detail, int):
        return get_error(detail)
    if isinstance(base, int):
        return get_error(base)
    if not detail["result"]:
        return "该用户设置了steam隐私，无法查看"

    logger.debug(
        f"[CS2][PF] 库存 uid={uid} 共 {detail['result']['totalCount']} 件"
    )
    return await draw_csgo_goods_img(detail["result"], base["data"])


async def draw_csgo_goods_img(
    detail: SteamGet, base: UserHomedetailData
) -> bytes | str:
    """绘制PF库存图片。"""
    if not detail:
        return "库存为空或已设置隐私"
    if not detail["previewItem"]:
        return "库存为空或已设置隐私"

    items = detail["previewItem"]
    avatar = base["avatar"]

    url_list: list[tuple[str, str]] = [(avatar, "avatar")]
    for one_get in items[:_MAX_RENDER_ITEMS]:
        pic = one_get["picUrl"]
        if pic:
            url_list.append((pic, "good"))
    downloaded = await batch_download_images(url_list) if url_list else {}

    if avatar in downloaded:
        head = downloaded[avatar]
    else:
        head = Image.new("RGBA", _PLACEHOLDER_SIZE, (0, 0, 0, 255))
    round_head = await to_thread(draw_pic_with_ring)(head, 100)

    img = await to_thread(_render_goods_img)(
        detail, base, downloaded, round_head
    )
    return await convert_img(img)


def _render_goods_img(
    detail: SteamGet,
    base: UserHomedetailData,
    downloaded: dict[str, Image.Image],
    round_head: Image.Image,
) -> Image.Image:
    """绘制PF库存主体(同步重活, 必须经 to_thread 调用)"""
    items = detail["previewItem"]
    total_count = detail["totalCount"]
    total_price = detail["totalPrice"]
    name = base["nickName"]
    uid = mask_steam_id(base["steamId"])
    max_items = min(len(items), _MAX_RENDER_ITEMS)
    rows = (max_items + 2) // 3
    grid_y = 560
    footer_h = 60
    canvas_h = max(grid_y + rows * 200 + 20 + footer_h, 900)

    img = _canvas(canvas_h, "3.jpg", 128)

    titel_img = _open_rgba(TEXTURE / "base" / "title_bg.png")
    easy_paste(titel_img, round_head, (112, 108), "cc")
    head_draw = ImageDraw.Draw(titel_img)
    head_draw.text((250, 50), name, (255, 255, 255, 255), csgo_font_42)
    head_draw.text(
        (250, 100), f"ID: {uid}", (255, 255, 255, 255), csgo_font_30
    )
    head_draw.line([(250, 150), (550, 150)], fill="white", width=2)
    img.paste(titel_img, (0, 55), titel_img)

    banner = _open_rgba(TEXTURE / "base" / "banner.png")
    banner_draw = ImageDraw.Draw(banner)
    banner_draw.text((50, 10), "库存", (255, 255, 255, 255), csgo_font_42)
    img.paste(banner, (0, 340), banner)

    box_w, box_h = 300, 90
    box_y = 420
    gap = (1000 - box_w * 3) // 4
    total_steam_val = sum(it["steamPrice"] for it in items) / 100
    for i, (label, value) in enumerate(
        [
            ("库存数量", str(total_count)),
            ("完美价值", f"¥{total_price / 100:.1f}"),
            ("Steam价值", f"¥{total_steam_val:.1f}"),
        ]
    ):
        bx = gap + i * (box_w + gap)
        box = Image.new("RGBA", (box_w, box_h), (255, 255, 255, 20))
        box_draw = ImageDraw.Draw(box)
        box_draw.text(
            (box_w // 2, 28), label, (180, 180, 180, 255), csgo_font_20, "mm"
        )
        box_draw.text(
            (box_w // 2, 60), value, (255, 255, 255, 255), csgo_font_42, "mm"
        )
        img.paste(box, (bx, box_y), box)

    for idx in range(max_items):
        one_get = items[idx]
        x = 15 + (idx % 3) * 325
        y = grid_y + (idx // 3) * 200

        box = _open_rgba(TEXTURE / "base" / "weapon_bg.png").resize((310, 180))
        box_draw = ImageDraw.Draw(box)

        pic_url = one_get["picUrl"]
        if pic_url and pic_url in downloaded:
            good_img = resize_image_to_percentage(downloaded[pic_url], 15)
            good_img = good_img.resize((70, 52))
            box.paste(good_img, (20, 30), good_img)

        tag_data = process_tags(one_get["decorationTags"])
        quality = tag_data["quality"]
        if quality not in quality_mapping:
            quality = "_default"
        qua_color, _star = quality_mapping[quality]
        color_bar = Image.new("RGBA", (4, 16), qua_color)
        box.paste(color_bar, (16, 36))

        name_out = one_get["name"].split("|")
        if len(name_out) == 1:
            box_draw.text(
                (110, 40), name_out[0], (255, 255, 255, 255), csgo_font_20
            )
        else:
            box_draw.text(
                (110, 30),
                name_out[0].replace("（StatTrak™）", ""),
                (255, 255, 255, 255),
                csgo_font_20,
            )
            box_draw.text(
                (110, 55),
                name_out[-1].strip(),
                (200, 150, 255, 255),
                csgo_font_20,
            )

        wear = tag_data["wear"]
        if wear:
            wear_color = (
                wear_color_mapping[wear]
                if wear in wear_color_mapping
                else wear_color_mapping["_default"]
            )
            box_draw.text((110, 85), wear, wear_color, csgo_font_20)

        box_draw.text(
            (110, 115),
            f"¥{one_get['suggestPrice'] / 100:.2f}",
            (255, 255, 255, 255),
            csgo_font_20,
        )
        sp = one_get["steamPrice"]
        if sp:
            box_draw.text(
                (200, 115),
                f"{one_get['suggestPrice'] / sp * 100:.1f}%",
                (180, 180, 180, 255),
                csgo_font_20,
            )

        img.paste(box, (x, y), box)

    footer_y = canvas_h - footer_h
    img_up = _open_rgba(TEXTURE / "base" / "footer.png")
    img.paste(img_up, (0, footer_y), img_up)
    return img


async def get_csgo_goods_5e_img(domain: str) -> str | bytes:
    """获取5E平台库存信息并绘制图片。"""
    detail, inventory = await asyncio.gather(
        api_5e.get_user_detail(domain),
        api_5e.get_inventory(domain, limit=30),
    )
    if isinstance(detail, int):
        return get_error(detail)
    if isinstance(inventory, int):
        return get_error(inventory)

    inv_data = _extract_inventory(inventory)
    items = inv_data.items
    total = inv_data.total

    if not items:
        return f"5E库存为空 (用户: {detail['user']['username'] or domain})"

    logger.debug(f"[CS2][5E] 库存 domain={domain} 共 {total} 件")
    return await draw_csgo_goods_5e_img(detail, items, total)


async def draw_csgo_goods_5e_img(
    detail: UserHomeDetail5, items: list[FiveEItem], total: int
) -> bytes | str:
    """绘制5E库存图片。"""
    user_info = detail["user"]
    username = user_info["username"]
    domain_val = user_info["domain"]
    avatar = user_info["avatar_url"]

    url_list: list[tuple[str, str]] = []
    if avatar:
        url_list.append((avatar, "avatar"))
    for item in items[:_MAX_RENDER_ITEMS]:
        pic = _item_pic(item)
        if pic:
            url_list.append((pic, "good"))
    downloaded = await batch_download_images(url_list) if url_list else {}

    if avatar and avatar in downloaded:
        head_img = downloaded[avatar]
    else:
        head_img = Image.new("RGBA", (200, 200), (60, 60, 60, 255))
    round_head = await to_thread(draw_pic_with_ring)(head_img, 80)

    img = await to_thread(_render_goods_5e_img)(
        items, total, downloaded, username, domain_val, round_head
    )
    return await convert_img(img)


def _render_goods_5e_img(
    items: list[FiveEItem],
    total: int,
    downloaded: dict[str, Image.Image],
    username: str,
    domain_val: str,
    round_head: Image.Image,
) -> Image.Image:
    """绘制5E库存主体(同步重活, 必须经 to_thread 调用)"""
    max_items = min(len(items), _MAX_RENDER_ITEMS)
    rows = (max_items + 2) // 3
    grid_y = 560
    footer_h = 60
    canvas_h = max(grid_y + rows * 200 + 20 + footer_h, 900)

    img = _canvas(canvas_h, "5.jpg", 90)

    titel_img = _open_rgba(TEXTURE / "base" / "title_bg.png")
    easy_paste(titel_img, round_head, (112, 108), "cc")
    head_draw = ImageDraw.Draw(titel_img)
    head_draw.text((250, 50), username, (255, 255, 255, 255), csgo_font_42)
    head_draw.text(
        (250, 100), f"id: {domain_val}", (255, 255, 255, 255), csgo_font_30
    )
    head_draw.line([(250, 150), (550, 150)], fill="white", width=2)
    img.paste(titel_img, (0, 55), titel_img)

    banner = _open_rgba(TEXTURE / "base" / "banner.png")
    banner_draw = ImageDraw.Draw(banner)
    banner_draw.text((50, 10), "库存", (255, 255, 255, 255), csgo_font_42)
    img.paste(banner, (0, 340), banner)

    total_5e_price = 0.0
    total_steam_price = 0.0
    for it in items:
        price = _item_price(it)
        if price is not None:
            total_5e_price += price
        steam_price = _item_steam_price(it)
        if steam_price is not None:
            total_steam_price += steam_price

    box_w, box_h = 300, 90
    box_y = 420
    gap = (1000 - box_w * 3) // 4
    for i, (label, value) in enumerate(
        [
            ("库存数量", str(total)),
            ("5E 总价", f"¥{total_5e_price:.1f}" if total_5e_price else "--"),
            (
                "Steam总价",
                f"¥{total_steam_price:.1f}" if total_steam_price else "--",
            ),
        ]
    ):
        bx = gap + i * (box_w + gap)
        box = Image.new("RGBA", (box_w, box_h), (255, 255, 255, 20))
        box_draw = ImageDraw.Draw(box)
        box_draw.text(
            (box_w // 2, 28), label, (180, 180, 180, 255), csgo_font_20, "mm"
        )
        box_draw.text(
            (box_w // 2, 60), value, (255, 255, 255, 255), csgo_font_42, "mm"
        )
        img.paste(box, (bx, box_y), box)

    for idx in range(max_items):
        item = items[idx]
        x = 15 + (idx % 3) * 325
        y = grid_y + (idx // 3) * 200

        box = _open_rgba(TEXTURE / "base" / "weapon_5ebg.png").resize(
            (310, 180)
        )
        box_draw = ImageDraw.Draw(box)

        pic_url = _item_pic(item)
        if pic_url and pic_url in downloaded:
            good_img = resize_image_to_percentage(downloaded[pic_url], 15)
            good_img = good_img.resize((70, 52))
            box.paste(good_img, (20, 30), good_img)

        name = _item_name(item)
        if "|" in name:
            parts = name.split("|")
            box_draw.text(
                (110, 30), parts[0].strip(), (255, 255, 255, 255), csgo_font_20
            )
            box_draw.text(
                (110, 55),
                parts[-1].strip(),
                (200, 150, 255, 255),
                csgo_font_20,
            )
        else:
            box_draw.text((110, 40), name, (255, 255, 255, 255), csgo_font_20)

        price = _item_price(item)
        if price is None:
            box_draw.text((110, 115), "-", (200, 200, 200, 255), csgo_font_20)
        else:
            box_draw.text(
                (110, 115),
                f"¥{price:.2f}",
                (255, 255, 255, 255),
                csgo_font_20,
            )

        steam_price = _item_steam_price(item)
        if steam_price:
            box_draw.text(
                (200, 115),
                f"¥{steam_price:.2f}",
                (180, 180, 180, 255),
                csgo_font_20,
            )

        img.paste(box, (x, y), box)

    footer_y = canvas_h - footer_h
    img_up = _open_rgba(TEXTURE / "base" / "footer5e.png")
    img.paste(img_up, (0, footer_y), img_up)
    return img
