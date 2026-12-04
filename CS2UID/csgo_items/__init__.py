import json
from typing import NamedTuple

from PIL import Image

from gsuid_core.bot import Bot
from gsuid_core.logger import logger
from gsuid_core.models import Event
from gsuid_core.pool import to_thread
from gsuid_core.server import on_core_start
from gsuid_core.sv import SV
from gsuid_core.utils.image.convert import convert_img, text2pic

from ..csgo_download.utils import check_use
from .message import find_map_key, map_dict
from .utils import black_match, config_item_path, res_img_path

root_path = res_img_path / "res"


class CSGOItem(NamedTuple):
    map_name: str
    team: str
    """t/ct"""
    from_position: str
    to_position: str
    item_type: str
    """烟/火/闪"""


def _build_item_index() -> dict[str, dict[str, list[str]]]:
    """扫描资源目录, 生成 地图 -> 点位 -> 道具前缀 的索引。"""
    index: dict[str, dict[str, list[str]]] = {}
    root_path.mkdir(parents=True, exist_ok=True)
    for first_dir in root_path.iterdir():
        if not first_dir.is_dir():
            continue

        index[first_dir.name] = {}

        for second_dir in first_dir.iterdir():
            if not second_dir.is_dir():
                continue
            if not any(second_dir.glob("*")):
                continue
            index_set: set[str] = set()

            for file in second_dir.glob("*"):
                if file.is_file():
                    index_set.add(
                        file.name.split("_")[0]
                        if "_" in file.name
                        else file.name
                    )
            index[first_dir.name][second_dir.name] = sorted(index_set)
    return index


def _write_item_index(index: dict[str, dict[str, list[str]]]) -> None:
    with config_item_path.open("w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False, indent=4)


def _read_item_index() -> dict[str, dict[str, list[str]]]:
    with config_item_path.open("r", encoding="utf-8") as f:
        data: dict[str, dict[str, list[str]]] = json.load(f)
    return data


@on_core_start
async def build_directory_index() -> None:
    """初始化道具索引"""
    index = await to_thread(_build_item_index)()
    await to_thread(_write_item_index)(index)
    logger.success("已生成道具索引")


csgo_download = SV("cs资源下载")


@csgo_download.on_command(("资源下载", "下载全部资源"), block=True)
async def csgo_download_all(bot: Bot, ev: Event) -> None:
    await bot.send("正在开始下载~可能需要较久的时间!")
    await bot.send(await check_use())


csgo_item = SV("cs道具教学")

_USAGE_HINT = (
    "参数不正确，请输入【cs道具 地图名 点位 目的点位 烟/火/闪】\n"
    "例如：沙2 匪口 b门 烟"
)


@csgo_item.on_command(("道具",), block=True)
async def csgo_item_all(bot: Bot, ev: Event) -> None:
    texts = ev.text.strip()
    # 判断点位格式
    # 通常： 地图 + 点位 + 目的点位 + 烟/火/瞬爆闪
    # 例如
    # 沙2 匪口 b门 烟
    # 沙2 A大 警家 烟
    if not config_item_path.exists():
        await bot.send("没有资源捏，请使用【cs下载全部资源】指令")
        return
    tag_list = texts.split()

    # 查询地图点位

    if not tag_list:
        map_all_list = [aliases[0] for aliases in map_dict.values()]
        msg = (
            f"当前支持的地图有：\n{','.join(map_all_list)}\n"
            "请输入【cs道具 + 地图】查询"
        )
        await bot.send(await text2pic(msg), at_sender=True)
        return

    data = await to_thread(_read_item_index)()

    if len(tag_list) == 1:
        map_name = await find_map_key(tag_list[0])
        if map_name in data:
            points = [
                point_folder.name
                for point_folder in (root_path / map_name).glob("*/")
                if point_folder.is_dir()
            ]
            msg = (
                f"当前地图{map_name}支持的点位有：\n"
                + ",".join(points)
                + "\n请输入【cs道具 + 地图 + 点位】查询"
            )
            await bot.send(await text2pic(msg), at_sender=True)
            return
        await bot.send(f"地图不存在: {map_name},请输入【cs道具】获取全部地图")
        return

    if len(tag_list) == 2:
        map_name = await find_map_key(tag_list[0])
        if (
            map_name not in data
        ):  # 如果没有找到匹配的地图，find_map_key 可能返回原始别名
            await bot.send("没有该地图，请使用指令【cs道具】查询地图")
            return

        map_post = data[map_name]
        maybe_pos: list[str] = []
        for point_case in (str.upper, str.lower):
            point_name = point_case(tag_list[-1])

            # 匹配点位

            for one in map_post:
                if point_name == one:
                    maybe_pos = [point_name]
                    break
                if point_name in one:
                    maybe_pos.append(one)

            if maybe_pos:
                break

        if not maybe_pos:
            await bot.send(
                f"没有该点位，请使用指令【cs道具 {map_name}】查询点位"
            )
            return

        pos_list = map_post[maybe_pos[0]]
        msg = (
            f"当前点位{map_name}{maybe_pos[0]}支持的点位有：\n"
            + ",".join(pos_list)
            + "\n请输入【cs道具 + 地图 + 点位】查询"
        )
        await bot.send(await text2pic(msg))
        return

    # 具体查询
    if len(tag_list) == 3:
        tag_list = [tag_list[0], tag_list[1], tag_list[1], tag_list[2]]

    if len(tag_list) != 4:
        await bot.send(_USAGE_HINT)
        return

    img_out = await black_match(tag_list)
    if isinstance(img_out, Image.Image):
        await bot.send(await convert_img(img_out))
    else:
        await bot.send(img_out)
