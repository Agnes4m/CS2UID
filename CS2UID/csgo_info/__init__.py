import asyncio
import json
import re
from datetime import datetime, timedelta, timezone
from typing import TypeGuard

from gsuid_core.bot import Bot
from gsuid_core.data_store import get_res_path
from gsuid_core.logger import logger
from gsuid_core.models import Event
from gsuid_core.pool import to_thread
from gsuid_core.sv import SV

from ..utils.api.models import (
    EventListItemDTO,
    EventListResponse,
    EventMatchDetailResponse,
    EventMatchDTO,
    EventMatchListResponse,
    EventTeamDTO,
    UserMatchRequest,
)
from ..utils.cache import load_json_cached
from ..utils.csgo_api import pf_api
from ..utils.error_reply import UID_HINT, get_error, try_send
from ..utils.platform import resolve_uid_and_platform
from ..utils.remind import add_reminder, remove_reminder
from .csgo_5e import get_csgo_5einfo_img
from .csgo_event import (
    get_csgo_event_img,
    get_csgo_eventlist_img,
    get_csgo_match_analysis_img,
)
from .csgo_goods import get_csgo_goods_5e_img, get_csgo_goods_img
from .csgo_info import get_csgo_info_img
from .csgo_match import get_csgo_match_img
from .csgo_matchdetail import get_csgo_match_detail_img
from .csgo_search import get_search_players, get_search_players5e
from .csgohome_info import get_csgohome_info_img

csgo_user_info = SV("CS2用户信息查询")


@csgo_user_info.on_command(("查询"), block=True)
async def send_csgo_info_msg(bot: Bot, ev: Event):
    logger.debug(f"[CS2] 查询 uid={ev.user_id}")
    uid, platform, s = await resolve_uid_and_platform(
        bot,
        ev,
        ev.user_id,
        ev.text.strip(),
    )

    if uid is None or platform is None:
        return await try_send(bot, UID_HINT)

    season = s or ""
    logger.debug(f"[CS2] 当前平台是：{platform}")

    if platform == "gf":
        await try_send(bot, await get_csgohome_info_img(uid))
    elif platform == "pf":
        await try_send(bot, await get_csgo_info_img(uid, season))
    else:
        logger.debug(f"[CS2][5E] 正在查询 uid: {uid}")
        await try_send(bot, await get_csgo_5einfo_img(uid, season))


@csgo_user_info.on_command(("库存", "仓库", "饰品"), block=True)
async def send_csgo_goods_msg(bot: Bot, ev: Event):
    uid, platform, _s = await resolve_uid_and_platform(
        bot, ev, ev.user_id, ev.text.strip()
    )
    if uid is None or platform is None:
        return await try_send(bot, UID_HINT)

    if platform == "5e":
        await try_send(bot, await get_csgo_goods_5e_img(uid))
    else:
        await try_send(bot, await get_csgo_goods_img(uid))


@csgo_user_info.on_command(("好友码"), block=True)
async def send_csgo_friend_msg(bot: Bot, ev: Event):
    uid, platform, _s = await resolve_uid_and_platform(
        bot, ev, ev.user_id, ev.text.strip()
    )
    if uid is None or platform is None:
        return await try_send(bot, UID_HINT)

    if platform == "5e":
        await try_send(bot, f"5E平台暂不支持好友码查询 (domain: {uid})")
    else:
        await try_send(bot, await get_csgohome_info_img(uid, True))


@csgo_user_info.on_command(("对局记录", "对局信息", "对局查询"), block=True)
async def send_csgo_match_msg(bot: Bot, ev: Event):
    uid, platform, _s = await resolve_uid_and_platform(
        bot, ev, ev.user_id, ev.text.strip()
    )
    if uid is None or platform is None:
        return await try_send(bot, UID_HINT)

    if platform == "5e":
        return await try_send(
            bot, "5E平台暂不支持对局记录，请使用完美平台查询"
        )

    tag = 1 if "官匹" in ev.text else 3
    type_i = determine_match_type(ev.text)

    resp = await bot.receive_resp(
        await get_csgo_match_img(ev.user_id, uid, tag, type_i)
    )
    if resp is None:
        return

    index = resp.text
    if not index.isdigit():
        return

    detail_path = get_res_path("CS2UID") / "match" / ev.user_id / "match.json"
    cached = await to_thread(load_json_cached)(
        detail_path, platform="pf", uid=ev.user_id, method="match_list"
    )
    if cached is None:
        return await try_send(
            bot, "没有对局缓存，请使用指令 cs对局记录 生成数据"
        )
    if not _is_user_match_request(cached):
        logger.error("[CS2] 对局缓存结构异常")
        return await try_send(
            bot, "对局缓存异常，请使用指令 cs对局记录 重新生成数据"
        )

    match_list = cached["data"]["matchList"]
    idx = int(index) - 1
    if idx < 0 or idx >= len(match_list):
        return await try_send(bot, "比赛记录不完整或不存在。")

    match_id = match_list[idx]["matchId"]
    match_detail_out = await get_csgo_match_detail_img(match_id)
    await try_send(bot, match_detail_out)


def _is_user_match_request(cached: object) -> TypeGuard[UserMatchRequest]:
    """校验对局缓存结构"""
    if not isinstance(cached, dict):
        return False
    if "data" not in cached:
        return False
    data = cached["data"]
    if not isinstance(data, dict):
        return False
    if "matchList" not in data:
        return False
    match_list = data["matchList"]
    if not isinstance(match_list, list):
        return False
    return all(isinstance(item, dict) for item in match_list)


def determine_match_type(text: str) -> int:
    from ..utils.csgo_config import get_match_types

    match_types = get_match_types()
    for key, value in match_types.items():
        if key in text:
            return value
    return -1


@csgo_user_info.on_command(("对局详情"), block=True)
async def send_csgo_match_detail_msg(bot: Bot, ev: Event):
    index = ev.text
    if not index.isdigit() or not index:
        resp = await bot.receive_resp("请输入对局序号查询详情")
        if resp is None or not resp.text.isdigit():
            await try_send(bot, "序号错误")
            return
        index = resp.text
    idx = int(index) - 1
    detail_path = get_res_path("CS2UID") / "match" / ev.user_id / "match.json"
    cached = await to_thread(load_json_cached)(
        detail_path, platform="pf", uid=ev.user_id, method="match_list"
    )
    if cached is None:
        return await try_send(
            bot, "没有对局缓存，请使用指令 cs对局记录 生成数据"
        )
    if not _is_user_match_request(cached):
        logger.error("[CS2] 对局缓存结构异常")
        return await try_send(
            bot, "对局缓存异常，请使用指令 cs对局记录 重新生成数据"
        )

    match_list = cached["data"]["matchList"]
    if idx < 0 or idx >= len(match_list):
        return await try_send(bot, "比赛记录不完整或不存在。")

    match_id = match_list[idx]["matchId"]
    match_detail_out = await get_csgo_match_detail_img(match_id)
    await try_send(bot, match_detail_out)


@csgo_user_info.on_command(("搜索"), block=True)
async def send_csgo_search(bot: Bot, ev: Event):
    name = ev.text.strip()

    if "5e" in name.lower():
        name = name.replace("5e", "").strip()
        logger.debug(f"[cs][5e] 正在搜索 {name}")
        response = await get_search_players5e(name)
    else:
        logger.debug(f"[cs][完美] 正在搜索 {name}")
        response = await get_search_players(name)

    await try_send(bot, response)


tz_cn = timezone(timedelta(hours=8))
sv_event_match = SV("CS2赛事")

_DAY_KEYS = {
    "今天": 0,
    "今日": 0,
    "昨天": -1,
    "昨日": -1,
    "前天": -2,
    "前日": -2,
    "明天": 1,
    "明日": 1,
    "后天": 2,
    "后日": 2,
}
_RE_DATE = re.compile(r"(\d{1,2})[月/-](\d{1,2})(?:日)?$")

_TEAM_ALIAS_PATH = get_res_path("CS2UID") / "team_alias.json"

_DEFAULT_TEAM_ALIAS: dict[str, list[str]] = {
    "faze": ["飞猪", "银河战舰"],
    "falcons": ["猎鹰"],
    "spirit": ["绿龙", "雪碧"],
    "vitality": ["小蜜蜂"],
    "g2": ["法国队"],
    "mouz": ["老鼠", "mousesports"],
    "furia": ["黑豹", "狂怒"],
    "navi": ["天生赢家", "natus vincere"],
    "astralis": ["a队", "丹麦王朝"],
    "liquid": ["液体"],
    "cloud9": ["c9", "云九"],
    "heroic": ["英勇"],
    "ence": ["冰刀"],
    "mibr": ["巴西队"],
    "tyloo": ["天禄"],
    "the mongolz": ["蒙古队"],
    "lynn vision": ["天马", "马总"],
    "3dmax": ["三维"],
    "imperial": ["帝国"],
    "pain": ["痛苦"],
    "big": ["big俱乐部"],
    "9z": ["9z队"],
    "sinners": ["罪人"],
    "b8": ["b8队"],
    "nemesis": ["复仇"],
    "alliance": [" Alliance"],
    "monte": ["蒙特"],
    "sinisters": ["邪恶"],
}

_team_alias_cache: dict[str, list[str]] = {}


def _load_team_aliases() -> dict[str, list[str]]:
    """读取战队别名词库, 同步文件 IO 需经 to_thread 调用"""
    if not _TEAM_ALIAS_PATH.exists():
        _TEAM_ALIAS_PATH.write_text(
            json.dumps(_DEFAULT_TEAM_ALIAS, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return dict(_DEFAULT_TEAM_ALIAS)
    try:
        data = json.loads(_TEAM_ALIAS_PATH.read_text(encoding="utf-8"))
        return {k: [str(i) for i in v] for k, v in data.items()}
    except (json.JSONDecodeError, KeyError, TypeError) as e:
        logger.error(f"[CS2] 战队别名文件解析失败，使用默认词库: {e}")
        return dict(_DEFAULT_TEAM_ALIAS)


async def _get_team_alias() -> dict[str, list[str]]:
    """懒加载战队别名, 首次读盘放在线程池"""
    if not _team_alias_cache:
        _team_alias_cache.update(await to_thread(_load_team_aliases)())
    return _team_alias_cache


def _match_team(
    query: str, team_name: str, aliases: dict[str, list[str]]
) -> bool:
    q = query.lower().strip()
    tn = team_name.lower().strip()
    if q in tn:
        return True
    for eng_name, cn_list in aliases.items():
        if (
            tn in eng_name or eng_name in tn or q in eng_name or eng_name in q
        ) and (
            any(q in cn.lower() for cn in cn_list)
            or any(cn.lower() in q for cn in cn_list)
        ):
            return True
    return False


def _clean_text(text: str) -> str:
    text = re.sub(r"@\S+\s*", "", text)
    return text.strip()


def _dto_team_name(team: EventTeamDTO | None) -> str:
    """取战队名, 数据缺失时返回空串"""
    if team is None:
        return ""
    return team["name"]


def _dto_team1(dto: EventMatchDTO) -> str:
    """取对局主队名, 缺失时留痕并返回空串"""
    if "team1DTO" not in dto:
        logger.error("[CS2] 对局缺少主队信息")
        return ""
    return _dto_team_name(dto["team1DTO"])


def _dto_team2(dto: EventMatchDTO) -> str:
    """取对局客队名, 缺失时留痕并返回空串"""
    if "team2DTO" not in dto:
        logger.error("[CS2] 对局缺少客队信息")
        return ""
    return _dto_team_name(dto["team2DTO"])


def _match_dto_list(
    resp: EventMatchListResponse,
) -> list[EventMatchDTO] | None:
    """取赛程对局列表, 接口结构异常时返回 None"""
    if "result" not in resp:
        return None
    result = resp["result"]
    if "matchResponse" not in result:
        return None
    match_response = result["matchResponse"]
    if "dtoList" not in match_response:
        return None
    return match_response["dtoList"]


def _event_dto_list(resp: EventListResponse) -> list[EventListItemDTO] | None:
    """取赛事列表, 接口结构异常时返回 None"""
    if "result" not in resp:
        return None
    result = resp["result"]
    if "eventResponse" not in result:
        return None
    event_response = result["eventResponse"]
    if "dtoList" not in event_response:
        return None
    return event_response["dtoList"]


def _match_detail(resp: EventMatchDetailResponse) -> EventMatchDTO | None:
    """取对局详情, 接口结构异常时返回 None"""
    if "result" not in resp:
        return None
    result = resp["result"]
    if "match" not in result:
        return None
    return result["match"]


@sv_event_match.on_command(("赛程",), block=True)
async def send_event_schedule_msg(bot: Bot, ev: Event):
    text = _clean_text(ev.text)
    if text.isdigit():
        match_id = int(text)
        # 三个接口互不依赖, 并发拿能省掉两个往返。
        detail, analysis, share = await asyncio.gather(
            pf_api.get_event_match_detail(match_id),
            pf_api.get_player_analysis(match_id),
            pf_api.get_match_share(match_id),
        )
        if isinstance(detail, int):
            return await try_send(bot, get_error(detail))
        if isinstance(analysis, int):
            return await try_send(bot, get_error(analysis))
        share_data = None if isinstance(share, int) else share
        img = await get_csgo_match_analysis_img(detail, analysis, share_data)
        return await try_send(bot, img)

    team_part = text
    date_str = None
    for key, offset in _DAY_KEYS.items():
        if key in text:
            team_part = text.replace(key, "").strip()
            dt = datetime.now(tz_cn) + timedelta(days=offset)
            date_str = dt.strftime("%Y-%m-%d 00:00:00")
            break
    if date_str is None:
        m = _RE_DATE.search(text)
        if m:
            month, day = int(m.group(1)), int(m.group(2))
            year = datetime.now(tz_cn).year
            try:
                dt = datetime(year, month, day, tzinfo=tz_cn)
            except ValueError:
                logger.error(f"[CS2] 非法日期: {month}月{day}日")
                return await try_send(
                    bot, f"日期无效：{year}年{month}月{day}日不存在"
                )
            team_part = _RE_DATE.sub("", text).strip()
            date_str = dt.strftime("%Y-%m-%d 00:00:00")

    if date_str and not team_part:
        resp = await pf_api.get_event_match_list(date_str)
        if isinstance(resp, int):
            return await try_send(bot, get_error(resp))
        dto_list = _match_dto_list(resp)
        if dto_list is None:
            logger.error("[CS2] 赛程接口返回结构异常")
            return await try_send(bot, "接口返回异常，请稍后再试")
        if not dto_list:
            return await try_send(bot, f"{date_str[:10]} 暂无赛事对局")
        img = await get_csgo_event_img(dto_list, date_str[:10])
        return await try_send(bot, img)

    team_lower = team_part.lower()
    now = datetime.now(tz_cn)
    day_list: list[str] = []
    if date_str:
        day_list.append(date_str)
    else:
        for i in range(5):
            day_list.append(
                (now - timedelta(days=i)).strftime("%Y-%m-%d 00:00:00")
            )

    aliases = await _get_team_alias()
    all_matches: list[EventMatchDTO] = []
    seen_ids: set[int] = set()
    # 近 5 日的赛程互相独立, 并发查能省掉 4 个往返。
    day_resps = await asyncio.gather(
        *[pf_api.get_event_match_list(day) for day in day_list]
    )
    for resp in day_resps:
        if isinstance(resp, int):
            continue
        dto_list = _match_dto_list(resp)
        if dto_list is None:
            logger.error("[CS2] 赛程接口返回结构异常")
            continue
        for m in dto_list:
            mid = m["matchId"]
            if mid in seen_ids:
                continue
            t1 = _dto_team1(m)
            t2 = _dto_team2(m)
            if _match_team(team_lower, t1, aliases) or _match_team(
                team_lower, t2, aliases
            ):
                seen_ids.add(mid)
                all_matches.append(m)

    if not all_matches:
        return await try_send(bot, f"未找到 {team_part} 的相关比赛")

    date_display = (
        date_str[:10]
        if date_str
        else f"{day_list[-1][5:10]} ~ {day_list[0][5:10]}"
    )
    img = await get_csgo_event_img(
        all_matches,
        date_display,
        title=f"CS2 {team_part} 比赛 ({'近5日' if not date_str else date_str[:10]})",
    )
    await try_send(bot, img)


sv_match_remind = SV("CS2比赛提醒")


@sv_match_remind.on_command(("订阅赛程",), block=True)
async def subscribe_match(bot: Bot, ev: Event):
    text = _clean_text(ev.text)
    if not text.isdigit():
        return await try_send(bot, "请提供比赛ID，如：cs订阅赛程 12345")
    match_id = int(text)
    resp = await pf_api.get_event_match_detail(match_id)
    if isinstance(resp, int):
        return await try_send(bot, f"未找到比赛 {match_id}")
    match_data = _match_detail(resp)
    if match_data is None:
        logger.error("[CS2] 对局详情接口返回结构异常")
        return await try_send(bot, "接口返回异常，请稍后再试")
    if not match_data["startTime"]:
        return await try_send(bot, "该比赛无开始时间，无法设置提醒")
    t1 = _dto_team1(match_data)
    t2 = _dto_team2(match_data)
    start_time = match_data["startTime"]
    now_ms = int(datetime.now(tz_cn).timestamp() * 1000)
    if match_data["status"] == 3 or start_time < now_ms:
        return await try_send(bot, f"{t1} vs {t2} 比赛已结束或已开始")
    msg = await add_reminder(ev, match_id, t1, t2, start_time)
    await try_send(bot, msg)


@sv_match_remind.on_command(("取消订阅赛程",), block=True)
async def unsubscribe_match(bot: Bot, ev: Event):
    text = _clean_text(ev.text)
    if not text.isdigit():
        return await try_send(bot, "请提供比赛ID，如：cs取消订阅赛程 12345")
    msg = await remove_reminder(ev, int(text))
    await try_send(bot, msg)


sv_event_calendar = SV("CS2赛事日历")


_EVENT_SUB_KEYS: dict[str, int] = {
    "major": 4,
    "s": 99,
    "s级": 99,
    "热门": 5,
    "hot": 5,
    "blast": 1,
    "esl": 2,
    "iem": 3,
    "pgl": 6,
    "pwe": 7,
    "sl": 8,
    "fissure": 9,
    "其他": 10,
    "全部": 0,
}


@sv_event_calendar.on_command(("赛事", "比赛"), block=True)
async def send_event_calendar_msg(bot: Bot, ev: Event):
    from ..utils.csgo_config import majs_config

    text = _clean_text(ev.text)
    text_lower = text.lower()

    if text_lower in _EVENT_SUB_KEYS or not text:
        sub_type = _EVENT_SUB_KEYS[text_lower] if text else 5
        label = text if text else "热门"
        page_size = int(majs_config.get_config("EventPageSize").data)
        resp = await pf_api.get_event_list(
            event_sub_type=0 if sub_type == 99 else sub_type,
            page_size=50 if sub_type == 99 else page_size,
        )
        if isinstance(resp, int):
            return await try_send(bot, get_error(resp))
        dto_list = _event_dto_list(resp)
        if dto_list is None:
            logger.error("[CS2] 赛事列表接口返回结构异常")
            return await try_send(bot, "接口返回异常，请稍后再试")
        if sub_type == 99:
            # 列表接口不再下发 level, 用 important 标记 S 级赛事
            dto_list = [evt for evt in dto_list if evt["important"]]
            label = "S级"
        if not dto_list:
            return await try_send(bot, f"暂无{label}赛事")
        img = await get_csgo_eventlist_img(dto_list, label)
        return await try_send(bot, img)

    now = datetime.now(tz_cn)
    all_matches: list[EventMatchDTO] = []
    seen_ids: set[int] = set()
    for i in range(5):
        day = (now - timedelta(days=i)).strftime("%Y-%m-%d 00:00:00")
        resp = await pf_api.get_event_match_list(day)
        if isinstance(resp, int):
            continue
        dto_list = _match_dto_list(resp)
        if dto_list is None:
            logger.error("[CS2] 赛程接口返回结构异常")
            continue
        for m in dto_list:
            mid = m["matchId"]
            if mid in seen_ids:
                continue
            t1 = _dto_team1(m).lower()
            t2 = _dto_team2(m).lower()
            if text_lower in t1 or text_lower in t2:
                seen_ids.add(mid)
                all_matches.append(m)

    if not all_matches:
        return await try_send(bot, f"近期未找到 {text} 的比赛")

    day_range = f"{(now - timedelta(days=4)).strftime('%m-%d')} ~ {now.strftime('%m-%d')}"
    img = await get_csgo_event_img(
        all_matches, day_range, title=f"CS2 {text} 比赛 (近5日)"
    )
    await try_send(bot, img)
