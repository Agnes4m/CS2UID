from gsuid_core.logger import logger

from ..utils.csgo_api import api_5e, pf_api
from ..utils.error_reply import get_error, not_player
from .utils import mask_steam_id


async def get_search_players(name: str) -> str | bytes:
    detail = await pf_api.search_player(name)

    if isinstance(detail, int):
        return get_error(detail)

    players_msg = detail["result"]
    logger.debug(f"[CS2][PF] 搜索 {name}: {len(players_msg)} 条结果")

    if not players_msg:
        return not_player

    out_msg: list[str] = []

    for one_player in players_msg:
        info_msg = (
            f"玩家: {one_player['pvpNickName'].strip()} "
            f"({one_player['appNickName']})\n"
            f"【ID: {mask_steam_id(one_player['steamId'])}】\n"
        )
        out_msg.append(info_msg)

    out_msg.append("请输入【cs绑定uid xxx】来绑定信息")
    return "".join(out_msg)


async def get_search_players5e(name: str) -> str | bytes:
    detail = await api_5e.search_player(name)

    if isinstance(detail, int):
        return get_error(detail)

    logger.debug(f"[CS2][5E] 搜索 {name}: {len(detail)} 条结果")

    if not detail:
        return not_player

    out_msg = [
        f"{index}. {one_player['username']}\nuid: {one_player['domain']}\n"
        for index, one_player in enumerate(detail, start=1)
    ]
    out_msg.append("请输入【cs绑定uid 5e xxx】来绑定信息")
    return "".join(out_msg)
