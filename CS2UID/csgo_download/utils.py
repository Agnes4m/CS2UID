import json
from pathlib import Path

from gsuid_core.data_store import get_res_path
from gsuid_core.utils.download_resource.download_core import download_all_file

MAIN_PATH = get_res_path() / "CS2UID"
RESOURCE_PATH = MAIN_PATH / "res"
_ITEM_FILE = Path(__file__).parent / "item.json"


def _load_item_dict() -> dict[str, dict[str, list[str]]]:
    """读取资源清单, 运行时再读文件, 避免导入期同步 IO 阻塞事件循环。"""
    with _ITEM_FILE.open("r", encoding="utf-8") as fp:
        raw: dict[str, dict[str, list[str]]] = json.load(fp)
    return {k: v for k, v in raw.items() if v}


def build_download_targets() -> dict[str, Path]:
    """返回 资源目录名 -> 本地路径 的下载映射。"""
    item_dict = _load_item_dict()
    return {
        f"res/{map_name}/{section}": RESOURCE_PATH / f"{map_name}/{section}"
        for map_name, sections in item_dict.items()
        for section, points in sections.items()
        if points  # 如果 points 非空（即它包含至少一个元素）
    }


async def check_use() -> str:
    await download_all_file("CS2UID", build_download_targets())
    return "cs全部资源下载完成!"
