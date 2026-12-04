import json
from functools import cache
from pathlib import Path

import aiofiles
from PIL import Image

from gsuid_core.help.draw_new_plugin_help import get_new_help
from gsuid_core.help.model import PluginHelp, PluginSV
from gsuid_core.sv import get_plugin_available_prefix

from ..version import CS2UID_version

HELP_DATA = Path(__file__).parent / "help.json"
ICON_PATH = Path(__file__).parent / "icon_path"
TEXT_PATH = Path(__file__).parent / "texture2d"
ICON = TEXT_PATH / "icon.png"

# 与 gsuid_core.help.draw_new_plugin_help 的缺省高亮一致(6 = 不染色)
_DEFAULT_HIGHLIGHT = 6


@cache
def _load_image(path: Path) -> Image.Image:
    """读图并转成 RGBA, 避免 PIL 一直持有文件句柄。"""
    with Image.open(path) as raw:
        return raw.convert("RGBA")


def _parse_help(raw: bytes) -> dict[str, PluginHelp]:
    """集中校验 help.json, 结构不对就直接报错。"""
    parsed = json.loads(raw)
    if not isinstance(parsed, dict):
        raise ValueError("help.json 顶层必须是对象")

    result: dict[str, PluginHelp] = {}
    for name, section in parsed.items():
        if not isinstance(section, dict):
            raise ValueError(f"help.json 段落 {name} 必须是对象")
        data = section.get("data", [])
        if not isinstance(data, list):
            raise ValueError(f"help.json 段落 {name} 的 data 必须是数组")

        entries: list[PluginSV] = []
        for entry in data:
            if not isinstance(entry, dict):
                raise ValueError(f"help.json 段落 {name} 的条目必须是对象")
            highlight = entry.get("highlight", _DEFAULT_HIGHLIGHT)
            entries.append(
                {
                    "name": str(entry.get("name", "")),
                    "desc": str(entry.get("desc", "")),
                    "eg": str(entry.get("eg", "")),
                    "highlight": (
                        highlight
                        if isinstance(highlight, int)
                        else _DEFAULT_HIGHLIGHT
                    ),
                    "need_ck": bool(entry.get("need_ck", False)),
                    "need_sk": bool(entry.get("need_sk", False)),
                    "need_admin": bool(entry.get("need_admin", False)),
                }
            )
        result[name] = {
            "desc": str(section.get("desc", "")),
            "data": entries,
        }
    return result


async def get_help_data() -> dict[str, PluginHelp]:
    async with aiofiles.open(HELP_DATA, "rb") as file:
        raw = await file.read()
    return _parse_help(raw)


async def get_help() -> bytes | str:
    return await get_new_help(
        plugin_name="CS2UID",
        plugin_info={f"v{CS2UID_version}": ""},
        plugin_icon=_load_image(ICON),
        plugin_help=await get_help_data(),
        plugin_prefix=get_plugin_available_prefix("CS2UID"),
        help_mode="dark",
        banner_bg=_load_image(TEXT_PATH / "banner_bg.jpg"),
        banner_sub_text="所有CS玩家集体向瓦投降!",
        help_bg=_load_image(TEXT_PATH / "bg.jpg"),
        cag_bg=_load_image(TEXT_PATH / "cag_bg.png"),
        item_bg=_load_image(TEXT_PATH / "item.png"),
        icon_path=ICON_PATH,
        footer=_load_image(TEXT_PATH / "footer.png"),
        enable_cache=True,
    )
