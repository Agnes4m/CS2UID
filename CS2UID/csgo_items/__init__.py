import asyncio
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

from ..csgo_download.utils import build_download_targets, check_use
from .message import find_map_key, map_dict
from .utils import black_match, config_item_path, res_img_path

root_path = res_img_path / "res"

# 下载互斥: 连点两次指令会并发下载同一批资源
_download_lock = asyncio.Lock()


class CSGOItem(NamedTuple):
    map_name: str
    team: str
    """t/ct"""
    from_position: str
    to_position: str
    item_type: str
    """烟/火/闪"""


class ResourceState(NamedTuple):
    """资源目录与道具索引的当前状态。"""

    res_missing: bool
    """res 目录不存在 = 还没下载过资源"""
    item_index: dict[str, dict[str, list[str]]]
    """道具索引, 空表示当前没有可用条目"""


class DownloadState(NamedTuple):
    """下载结果的落地统计。"""

    files: int
    """已落盘的资源文件数"""
    filled_sections: int
    """有文件的资源段数"""
    total_sections: int
    """资源段总数"""


def _build_item_index() -> dict[str, dict[str, list[str]]]:
    """扫描资源目录, 生成 地图 -> 点位 -> 道具前缀 的索引。"""
    index: dict[str, dict[str, list[str]]] = {}
    # 不建 res 目录: 目录不存在 = 还没下载过, 要和"下载了但没有条目"区分开
    if not root_path.is_dir():
        return index
    for first_dir in root_path.iterdir():
        if not first_dir.is_dir():
            continue

        map_index: dict[str, list[str]] = {}
        for second_dir in first_dir.iterdir():
            if not second_dir.is_dir():
                continue
            index_set: set[str] = set()

            for file in second_dir.glob("*"):
                if file.is_file():
                    index_set.add(
                        file.name.split("_")[0]
                        if "_" in file.name
                        else file.name
                    )
            if not index_set:
                continue
            map_index[second_dir.name] = sorted(index_set)
        if map_index:
            index[first_dir.name] = map_index
    return index


def _write_item_index(index: dict[str, dict[str, list[str]]]) -> None:
    with config_item_path.open("w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False, indent=4)


def _parse_index(raw: object) -> dict[str, dict[str, list[str]]]:
    """校验索引结构, 只接受 地图 -> 点位 -> 道具列表。"""
    if not isinstance(raw, dict):
        return {}
    index: dict[str, dict[str, list[str]]] = {}
    for map_name, sections in raw.items():
        if not isinstance(map_name, str) or not isinstance(sections, dict):
            continue
        map_index: dict[str, list[str]] = {}
        for section, items in sections.items():
            if not isinstance(section, str) or not isinstance(items, list):
                continue
            names = [item for item in items if isinstance(item, str)]
            if names:
                map_index[section] = names
        if map_index:
            index[map_name] = map_index
    return index


def _read_item_index() -> dict[str, dict[str, list[str]]]:
    """读取索引文件, 缺失或损坏时按空索引处理。"""
    if not config_item_path.exists():
        return {}
    try:
        with config_item_path.open("r", encoding="utf-8") as f:
            raw: object = json.load(f)
    except json.JSONDecodeError:
        logger.warning("[CS2][道具] 道具索引文件损坏, 已按空索引处理")
        return {}
    return _parse_index(raw)


def _resource_state() -> ResourceState:
    """读取资源目录与索引状态 (同步 IO, 需放线程池)。"""
    return ResourceState(
        res_missing=not root_path.is_dir(),
        item_index=_read_item_index(),
    )


async def _rebuild_index() -> dict[str, dict[str, list[str]]]:
    """重建道具索引并落盘, 返回新索引。"""
    index = await to_thread(_build_item_index)()
    await to_thread(_write_item_index)(index)
    return index


@on_core_start
async def build_directory_index() -> None:
    """初始化道具索引"""
    await _rebuild_index()
    logger.success("已生成道具索引")


csgo_download = SV("cs资源下载")


def _download_state() -> DownloadState:
    """统计下载落地情况, 框架的 download_all_file 不回传成功与否。"""
    targets = build_download_targets()
    files = 0
    filled = 0
    for path in targets.values():
        if not path.is_dir():
            continue
        count = sum(1 for child in path.iterdir() if child.is_file())
        if count:
            filled += 1
            files += count
    return DownloadState(
        files=files,
        filled_sections=filled,
        total_sections=len(targets),
    )


@csgo_download.on_command(("资源下载", "下载全部资源"), block=True)
async def csgo_download_all(bot: Bot, ev: Event) -> None:
    """下载教学资源, 成功后重建索引让新下载的道具立刻可查。"""
    if _download_lock.locked():
        await bot.send("资源正在下载中，请稍候")
        return

    async with _download_lock:
        await bot.send("正在开始下载~可能需要较久的时间!")
        await check_use()
        state = await to_thread(_download_state)()
        if state.files == 0:
            logger.warning("[CS2][资源] 下载校验失败, 本地没有任何资源文件")
            await bot.send("下载失败，请检查网络后重新执行【cs下载全部资源】")
            return
        # 必须重建索引, 否则新下载的道具要等 core 重启才能查
        await build_directory_index()
        if state.filled_sections < state.total_sections:
            logger.warning(
                f"[CS2][资源] 资源下载不完整: "
                f"{state.filled_sections}/{state.total_sections} 个资源段有文件"
            )
            await bot.send(
                "下载完成，但部分资源缺失，可再执行一次【cs下载全部资源】补全"
            )
            return
        await bot.send("cs全部资源下载完成!")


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
    state = await to_thread(_resource_state)()
    if state.res_missing:
        await bot.send("还没有下载过教学资源，请先执行【cs下载全部资源】")
        return
    index = state.item_index
    if not index:
        # 索引空但资源可能已落盘: 多半是下载后没重建, 这里补一次
        index = await to_thread(_build_item_index)()
        if index:
            await to_thread(_write_item_index)(index)
    if not index:
        await bot.send(
            "教学资源是空的（可能下载没成功），请先执行【cs下载全部资源】重新下载"
        )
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

    data = index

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
