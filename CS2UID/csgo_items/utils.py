import re
from pathlib import Path

from PIL import Image

from gsuid_core.bot import Bot
from gsuid_core.data_store import get_res_path
from gsuid_core.pool import to_thread
from gsuid_core.utils.image.convert import convert_img

from .message import (
    build_map_pattern,
    custom_sort_key,
    find_map_key,
    find_possible_items,
    map_dict,
    tag_list_1,
    tag_list_2,
    tag_lists,
)

res_img_path = get_res_path("CS2UID")
config_item_path = res_img_path / "item.json"

_NO_POINT_HINT = "暂时还没有该点位道具呢"
_NO_TARGET_HINT = "暂时还没有该目的点位道具呢"
_NO_ITEM_HINT = "暂时还没有该道具的攻略呢"
_NO_POSITION_HINT = "参数不正确,没有位置信息或者缺少（至少有两个位置）"


def _normalize_tag(tag: str) -> str:
    """A/B 点位名大小写统一。"""
    return tag.replace("a", "A").replace("b", "B")


def _black_match_sync(
    map_name: str,
    from_pos: str,
    to_pos: str,
    item_type: str,
) -> str | Image.Image:
    """扫描资源目录并拼接教学图, 全是同步 IO 与 PIL 操作。"""
    img_map_path = res_img_path / "res" / map_name
    if not img_map_path.is_dir():
        return _NO_POINT_HINT

    tag_pos_1 = ""
    for item in img_map_path.iterdir():
        if item.is_dir() and from_pos in item.name:
            tag_pos_1 = item.name
            break
    if not tag_pos_1:
        return _NO_POINT_HINT

    tag_pos_2_list: list[str] = []
    for item in (img_map_path / tag_pos_1).iterdir():
        if to_pos == item.name:
            tag_pos_2_list = [item.name]
            break
        if to_pos in item.name:
            tag_pos_2_list.append(item.name)
    if not tag_pos_2_list:
        return _NO_TARGET_HINT

    # 同目的点位多方式分类
    grouped_tags: dict[str, list[str]] = {}
    for tag in tag_pos_2_list:
        prefix = tag.split("_", 1)[0]
        grouped_tags.setdefault(prefix, []).append(tag)

    grouped_lists: list[list[str]] = list(grouped_tags.values())

    item_list: list[list[str]] = []
    max_number = 0
    for one_group in grouped_lists:
        if item_type == "快烟":
            filtered_group = [one for one in one_group if "快烟" in one]
        else:
            filtered_group = [
                one
                for one in one_group
                if "快烟" not in one and item_type in one
            ]
        if not filtered_group:
            continue
        item_list.append(sorted(filtered_group, key=custom_sort_key))
        max_number = max(max_number, len(filtered_group))

    if not item_list:
        return _NO_ITEM_HINT

    img_out = Image.new("RGB", (672 * len(item_list), 375 * max_number))
    for i, one_list in enumerate(item_list):
        for index, one_path in enumerate(one_list):
            img_path = img_map_path / tag_pos_1 / one_path
            if not img_path.exists():
                continue
            with Image.open(img_path) as raw_img:
                paste_img = raw_img.resize((672, 375))
            img_out.paste(paste_img, (i * 672, index * 375))
    return img_out


async def black_match(tag_list: list[str]) -> str | Image.Image:
    """按 地图 / 点位 / 目的点位 / 道具 四段匹配教学图。"""
    if len(tag_list) != 4:
        return "参数不正确，请输入【cs道具 地图名 点位 目的点位 烟/火/闪】"

    map_alias, from_pos, to_pos, item_type = tag_list
    tag_map = await find_map_key(map_alias)
    # 解码与拼图是 CPU 密集同步操作, 丢线程池避免卡住事件循环
    return await to_thread(_black_match_sync)(
        tag_map,
        _normalize_tag(from_pos),
        _normalize_tag(to_pos),
        item_type,
    )


async def re_match(texts: str, bot: Bot) -> None:
    """按地图别名 + 点位词表模糊匹配教学图。"""
    map_pattern = await build_map_pattern()

    tag_pattern = re.compile(
        rf"({'|'.join(re.escape(tag) for tag in tag_lists)})\b", re.IGNORECASE
    )

    map_match = map_pattern.match(texts)
    if not map_match:
        await bot.send("参数不正确,没有地图信息")
        return

    map_name = None
    for k, v in map_dict.items():
        if any(map_match.group().lower() in alias.lower() for alias in v):
            map_name = k
            break
    if not map_name:
        await bot.send("参数不正确,没有地图信息")
        return

    remaining_text = texts[map_match.end() :].strip()  # noqa: E203
    positions = [
        match.group() for match in tag_pattern.finditer(remaining_text)
    ]
    if len(positions) < 2:
        await bot.send(_NO_POSITION_HINT)
        return

    tag_set_1 = set(tag_list_1)
    tag_set_2 = set(tag_list_2)
    pos1, pos2 = positions[0], positions[1]
    is_match = (pos1 in tag_set_1 and pos2 in tag_set_2) or (
        pos1 in tag_set_2 and pos2 in tag_set_1
    )
    if not is_match:
        await bot.send(_NO_POSITION_HINT)
        return

    pos2_end = None
    for match in tag_pattern.finditer(remaining_text):
        if match.group() == pos2:
            pos2_end = match.end()
            break
    if pos2_end is None:
        await bot.send(_NO_POSITION_HINT)
        return

    remaining_text = remaining_text[pos2_end:].strip()
    items = await find_possible_items(remaining_text)
    for item in items:
        img_path = Path(
            res_img_path,
            "res",
            map_name,
            pos1,
            f"{pos2}{item}.png",
        )
        if img_path.exists():
            await bot.send(await convert_img(img_path))
            return
    await bot.send("参数不正确，没有正确的道具信息（烟火闪雷）")
