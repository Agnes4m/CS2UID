import json as js
import time
from copy import deepcopy
from typing import Any, Literal, TypeAlias, TypeGuard
from uuid import uuid4

import httpx

from gsuid_core.logger import logger

from ..cache import cs2_cache
from .api import (
    CsgoFall,
    EventCardDetailAPI,
    EventListAPI,
    EventMatchDetailAPI,
    EventMatchListAPI,
    EventPlayerAnalysisAPI,
    EventVrsInvitesAPI,
    HomeDetailAPI,
    HomePageAPI,
    HomeSeason,
    InventoryAPI,
    MatchAdvanceAPI,
    MatchDetailAPI,
    MatchShareAPI,
    MatchTitelAPI,
    MyV2API,
    PlayerAdvancedAPI,
    SearchAPI,
    UserDetailAPI,
    UserHomeApi,
    UserHomematchApi,
    UserInfoAPI,
    UserSearchApi,
    UserSeasonScoreAPI,
    UserSteamPreview,
)
from .models import (
    EventCardDetailResponse,
    EventListResponse,
    EventMatchDetailResponse,
    EventMatchListResponse,
    EventPlayerAnalysisResponse,
    EventVrsInvitesResponse,
    MatchAdvance,
    MatchShareResponse,
    MatchTitel,
    MatchTotal,
    SteamGetRequest,
    UserDetailRequest,
    UserFallRequest,
    UserHomedetailRequest,
    UserInfo,
    UserMatchRequest,
    UserSearchRequest,
    UserSeasonScore,
)
from .models_5e import SearchRequest5, UserHomeDetail5, UserSeason5
from .perf import get_coalescer, get_pool, token_manager
from .perf.pool import QueryValue
from .safe_log import safe_log_payload, safe_log_response

# 网络错误码
NETWORK_ERROR = -999
TOKEN_MISSING = -1

METHOD = Literal["GET", "POST"]

JsonValue: TypeAlias = str | int | float | bool | list[str]
"""JSON 请求体允许的取值类型。"""


def _is_success_response(data: object) -> bool:
    """仅当响应体表明业务成功时才缓存,避免缓存 4013 等错误响应。"""
    if not isinstance(data, dict):
        return False
    code = data.get("statusCode")
    return code is None or code == 0


def _check_api_error(data: object) -> int | None:
    """如果响应体中 statusCode != 0,返回 int 错误码;否则返回 None。"""
    if not isinstance(data, dict):
        return None
    code = data.get("statusCode")
    if isinstance(code, int) and code != 0:
        return code
    return None


def _error_code(value: object) -> int:
    """把响应体里的错误字段收敛成 int 错误码。"""
    return value if isinstance(value, int) else NETWORK_ERROR


def _parse_json(resp: httpx.Response) -> dict[str, object]:
    """解析响应 JSON,失败时返回 NETWORK_ERROR 包装。"""
    try:
        payload: object = js.loads(resp.text)
    except ValueError:
        logger.warning(
            f"[CS2] 响应非 JSON: {safe_log_response(resp.text, 200)}"
        )
        return {"result": {"error_code": NETWORK_ERROR}}
    if isinstance(payload, dict):
        return {str(key): value for key, value in payload.items()}
    logger.warning(
        f"[CS2] 响应 JSON 非对象: {safe_log_response(resp.text, 200)}"
    )
    return {"result": {"error_code": NETWORK_ERROR}}


def _format_error(payload: object, label: str) -> int:
    """响应结构与预期不符时记录日志并返回网络错误码。"""
    logger.warning(
        f"[CS2] {label}响应结构异常: {safe_log_payload(payload, 200)}"
    )
    return NETWORK_ERROR


def _is_user_season_score(value: object) -> TypeGuard[UserSeasonScore]:
    """校验完美平台赛季分响应结构。"""
    if not isinstance(value, dict):
        return False
    return isinstance(value.get("code"), int) and isinstance(
        value.get("data"), list
    )


def _is_user_info(value: object) -> TypeGuard[UserInfo]:
    """校验完美平台用户信息响应结构。"""
    if not isinstance(value, dict):
        return False
    return isinstance(value.get("code"), int) and isinstance(
        value.get("data"), dict
    )


def _is_user_detail_request(value: object) -> TypeGuard[UserDetailRequest]:
    """校验完美平台用户详情响应结构。"""
    if not isinstance(value, dict):
        return False
    return "statusCode" in value and isinstance(value.get("data"), dict)


def _is_steam_get_request(value: object) -> TypeGuard[SteamGetRequest]:
    """校验 Steam 库存响应结构。"""
    if not isinstance(value, dict):
        return False
    return isinstance(value.get("code"), int) and isinstance(
        value.get("result"), dict
    )


def _is_user_match_request(value: object) -> TypeGuard[UserMatchRequest]:
    """校验完美平台对战信息响应结构。"""
    if not isinstance(value, dict):
        return False
    return "statusCode" in value and isinstance(value.get("data"), dict)


def _is_user_homedetail_request(
    value: object,
) -> TypeGuard[UserHomedetailRequest]:
    """校验国服个人信息响应结构。"""
    if not isinstance(value, dict):
        return False
    return "statusCode" in value and isinstance(value.get("data"), dict)


def _is_user_fall_request(value: object) -> TypeGuard[UserFallRequest]:
    """校验掉落箱子响应结构。"""
    if not isinstance(value, dict):
        return False
    return isinstance(value.get("code"), int) and isinstance(
        value.get("result"), dict
    )


def _is_user_search_request(value: object) -> TypeGuard[UserSearchRequest]:
    """校验完美平台玩家搜索响应结构。"""
    if not isinstance(value, dict):
        return False
    return isinstance(value.get("code"), int) and isinstance(
        value.get("result"), list
    )


def _is_match_titel(value: object) -> TypeGuard[MatchTitel]:
    """校验对局 MVP 响应结构。"""
    if not isinstance(value, dict):
        return False
    return isinstance(value.get("steamid"), str) and isinstance(
        value.get("nickName"), str
    )


def _is_match_total(value: object) -> TypeGuard[MatchTotal]:
    """校验对局详情响应结构。"""
    if not isinstance(value, dict):
        return False
    return isinstance(value.get("base"), dict) and isinstance(
        value.get("players"), list
    )


def _is_match_advance(value: object) -> TypeGuard[MatchAdvance]:
    """校验对局其他数据响应结构。"""
    if not isinstance(value, dict):
        return False
    return isinstance(value.get("steamId"), str)


def _is_event_match_list_response(
    value: object,
) -> TypeGuard[EventMatchListResponse]:
    """校验赛事对局列表响应结构。"""
    if not isinstance(value, dict):
        return False
    return isinstance(value.get("code"), int) and isinstance(
        value.get("result"), dict
    )


def _is_event_card_detail_response(
    value: object,
) -> TypeGuard[EventCardDetailResponse]:
    """校验赛事日历响应结构。"""
    if not isinstance(value, dict):
        return False
    return isinstance(value.get("code"), int) and isinstance(
        value.get("result"), list
    )


def _is_event_vrs_invites_response(
    value: object,
) -> TypeGuard[EventVrsInvitesResponse]:
    """校验 VRS 邀请赛事列表响应结构。"""
    if not isinstance(value, dict):
        return False
    return isinstance(value.get("code"), int) and isinstance(
        value.get("result"), list
    )


def _is_event_match_detail_response(
    value: object,
) -> TypeGuard[EventMatchDetailResponse]:
    """校验赛事对局详情响应结构。"""
    if not isinstance(value, dict):
        return False
    return isinstance(value.get("code"), int) and isinstance(
        value.get("result"), dict
    )


def _is_event_player_analysis_response(
    value: object,
) -> TypeGuard[EventPlayerAnalysisResponse]:
    """校验对局选手分析响应结构。"""
    if not isinstance(value, dict):
        return False
    return isinstance(value.get("code"), int) and isinstance(
        value.get("result"), list
    )


def _is_match_share_response(value: object) -> TypeGuard[MatchShareResponse]:
    """校验赛事分享响应结构。"""
    if not isinstance(value, dict):
        return False
    return isinstance(value.get("code"), int) and isinstance(
        value.get("result"), dict
    )


def _is_event_list_response(value: object) -> TypeGuard[EventListResponse]:
    """校验赛事列表响应结构。"""
    if not isinstance(value, dict):
        return False
    return isinstance(value.get("code"), int) and isinstance(
        value.get("result"), dict
    )


def _is_search_request5_list(value: object) -> TypeGuard[list[SearchRequest5]]:
    """校验 5E 玩家搜索结果列表结构。"""
    if not isinstance(value, list):
        return False
    return all(
        isinstance(item, dict)
        and isinstance(item.get("username"), str)
        and isinstance(item.get("domain"), str)
        for item in value
    )


def _is_user_home_detail5(value: object) -> TypeGuard[UserHomeDetail5]:
    """校验 5E 玩家个人信息结构。"""
    if not isinstance(value, dict):
        return False
    return isinstance(value.get("user"), dict) and isinstance(
        value.get("season_data"), dict
    )


def _is_user_season5(value: object) -> TypeGuard[UserSeason5]:
    """校验 5E 赛季数据结构。"""
    if not isinstance(value, dict):
        return False
    return isinstance(value.get("match_data"), dict) and isinstance(
        value.get("max_data"), dict
    )


_PF_HEADER: dict[str, str] = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; WOW64) AppleWebKit/537.36"
        "(KHTML, like Gecko) perfectworldarena/1.0.24060811   "
        "Chrome/80.0.3987.163"
        "Electron/8.5.5"
        "Safari/537.36"
    ),
    "Content-Type": "application/json;charset=UTF-8",
}

_5E_HEADER: dict[str, str] = {
    "User-Agent": "okhttp/3.14.9",
    "version": "6.2.2",
}

# 设备指纹按进程随机生成, 不复用抓包得到的他人真机标识。
_DEVICE_ID: str = f"rGPS{int(time.time())}{uuid4().hex[:10]}"


class PerfectWorldApi:
    """完美世界平台 API 客户端。"""

    async def get_token(self) -> list[str] | None:
        return await token_manager.get_random_token("pf")

    async def _do_request(
        self,
        method: METHOD,
        url: str,
        header: dict[str, str],
        params: dict[str, QueryValue] | None,
        json: dict[str, JsonValue] | None,
        data: dict[str, str] | None,
    ) -> dict[str, object] | int:
        pool = get_pool()
        try:
            resp = await pool.request(
                method,
                url=url,
                headers=header,
                params=params,
                json=json,
                data=data,
            )
        except httpx.HTTPError as e:
            logger.warning(f"[CS2][PF] {method} {url} 请求失败: {e!r}")
            return NETWORK_ERROR

        raw = _parse_json(resp)
        if resp.status_code >= 400:
            logger.warning(
                f"[CS2][PF] {method} {url} HTTP {resp.status_code} "
                f"{safe_log_payload(raw, 200)}"
            )
            return NETWORK_ERROR
        logger.debug(
            f"[CS2][PF] {method} {url} -> {resp.status_code} "
            f"{safe_log_payload(raw, 200)}"
        )

        result = raw.get("result")
        if not isinstance(result, dict):
            return raw
        error_code = result.get("error_code")
        if error_code is not None:
            return _error_code(error_code)
        code = raw.get("code")
        if code not in (0, 1):
            return _error_code(code)
        return raw

    async def _pf_request(
        self,
        url: str,
        method: METHOD = "GET",
        header: dict[str, str] | None = None,
        params: dict[str, QueryValue] | None = None,
        json: dict[str, JsonValue] | None = None,
        data: dict[str, str] | None = None,
        pwasteamid: str | None = None,
    ) -> dict[str, object] | int:
        merged_header = (
            deepcopy(header) if header is not None else deepcopy(_PF_HEADER)
        )
        if pwasteamid:
            merged_header["pwasteamid"] = pwasteamid
        if json:
            method = "POST"

        async def _do() -> dict[str, object] | int:
            return await self._do_request(
                method, url, merged_header, params, json, data
            )

        if method == "GET":
            coalescer = get_coalescer()
            merged = await coalescer.request(
                _do, method, url, params or {}, merged_header.get("token")
            )
            if isinstance(merged, dict):
                return merged
            if isinstance(merged, int):
                return merged
            return _format_error(merged, "PF")
        return await _do()

    async def get_season_soyce(self, uid: str) -> UserSeasonScore | int:
        uid_token = await self.get_token()
        if uid_token is None:
            return TOKEN_MISSING
        data = await self._pf_request(
            UserSeasonScoreAPI,
            params={"uid": uid, "access_token": uid_token[-1]},
            pwasteamid=uid,
        )
        if isinstance(data, int):
            return data
        if _is_user_season_score(data):
            return data
        return _format_error(data, "赛季分")

    async def get_userinfo(self, uid: str) -> UserInfo | int:
        uid_token = await self.get_token()
        if uid_token is None:
            return TOKEN_MISSING
        token = uid_token[-1]
        header = deepcopy(_PF_HEADER)
        header["pwasteamid"] = uid
        header["Accept"] = "application/json, text/plain, */*"
        data = await self._pf_request(
            UserInfoAPI,
            header=header,
            method="POST",
            data={
                # 表单编码的值按字符串发送,与 httpx 直接传 int 的字节一致
                "with_green_info": "1",
                "with_perfect_power": "1",
                "with_roles": "1",
                "with_ladder_info": "1",
                "access_token": token,
                "lang": "zh",
            },
        )
        if isinstance(data, int):
            return data
        if _is_user_info(data):
            return data
        return _format_error(data, "用户信息")

    async def get_userdetail(
        self, uid: str, season: str = ""
    ) -> UserDetailRequest | int:
        cached = cs2_cache.get("pf", uid, "get_userdetail", season=season)
        if _is_user_detail_request(cached):
            logger.debug(f"[CS2][PF][Cache] get_userdetail 命中 uid={uid}")
            return cached

        uid_token = await self.get_token()
        if uid_token is None:
            return TOKEN_MISSING
        if season:
            season = "S" + season
            logger.info(f"[CS2][PF] 赛季: {season}")
        header = deepcopy(_PF_HEADER)
        header["appversion"] = "3.4.6.164"
        header["User-Agent"] = "okhttp/4.11.0"
        data = await self._pf_request(
            UserDetailAPI,
            header=header,
            method="POST",
            json={
                "toSteamId": uid,
                "csgoSeasonId": season,
                "mySteamId": uid_token[0],
                "accessToken": uid_token[-1],
            },
        )
        if isinstance(data, int):
            return data

        err = _check_api_error(data)
        if err is not None:
            return err

        if _is_user_detail_request(data):
            if _is_success_response(data):
                cs2_cache.set(
                    "pf", uid, "get_userdetail", data, ttl=300, season=season
                )
            return data
        return _format_error(data, "用户详情")

    async def get_steamgoods(self, uid: str) -> SteamGetRequest | int:
        cached = cs2_cache.get("pf", uid, "get_steamgoods")
        if _is_steam_get_request(cached):
            logger.debug(f"[CS2][PF][Cache] get_steamgoods 命中 uid={uid}")
            return cached

        uid_token = await self.get_token()
        if uid_token is None:
            return TOKEN_MISSING

        header = deepcopy(_PF_HEADER)
        header["appversion"] = "3.4.6.164"
        header["User-Agent"] = "okhttp/4.11.0"
        header["token"] = uid_token[-1]
        data = await self._pf_request(
            UserSteamPreview,
            header=header,
            params={"steamId": uid, "previewSize": 20},
        )
        if isinstance(data, int):
            return data

        err = _check_api_error(data)
        if err is not None:
            return err

        if _is_steam_get_request(data):
            if _is_success_response(data):
                cs2_cache.set("pf", uid, "get_steamgoods", data, ttl=300)
            return data
        return _format_error(data, "Steam库存")

    async def get_csgopfmatch(
        self, uid: str, csgoSeasonId: int, type: int
    ) -> UserMatchRequest | int:
        """完美对战信息。"""
        uid_token = await self.get_token()
        if uid_token is None:
            return TOKEN_MISSING

        header = deepcopy(_PF_HEADER)
        header["appversion"] = "3.4.6.164"
        header["User-Agent"] = "okhttp/4.11.0"
        header["token"] = uid_token[-1]
        data = await self._pf_request(
            UserHomematchApi,
            header=header,
            method="POST",
            json={
                "toSteamId": uid,
                "mySteamId": uid_token[0],
                "csgoSeasonId": "recent",
                "pvpType": type,
                # -1全部, 41pro, 12/0天梯, 20巅峰赛, 27周末联赛, 14自定义
                "page": 1,
                "pageSize": 50,
                "dataSource": csgoSeasonId,
                # 1是官匹，3是完美
            },
        )
        if isinstance(data, int):
            return data
        if _is_user_match_request(data):
            return data
        return _format_error(data, "对战信息")

    async def get_csgohomedetail(
        self, uid: str, search_number: int = 11
    ) -> UserHomedetailRequest | int:
        """国服个人信息。"""
        cached = cs2_cache.get("pf", uid, "get_csgohomedetail")
        if _is_user_homedetail_request(cached):
            logger.debug(f"[CS2][PF][Cache] get_csgohomedetail 命中 uid={uid}")
            return cached

        uid_token = await self.get_token()
        if uid_token is None:
            return TOKEN_MISSING

        header = deepcopy(_PF_HEADER)
        header["appversion"] = "3.4.6.164"
        header["User-Agent"] = "okhttp/4.11.0"
        header["token"] = uid_token[-1]
        data = await self._pf_request(
            UserHomeApi,
            header=header,
            method="POST",
            json={
                "toSteamId": uid,
                "mySteamId": uid_token[0],
                "accessToken": uid_token[-1],
            },
        )
        if isinstance(data, int):
            return data

        err = _check_api_error(data)
        if err is not None:
            return err

        if _is_user_homedetail_request(data):
            if _is_success_response(data):
                cs2_cache.set("pf", uid, "get_csgohomedetail", data, ttl=300)
            return data
        return _format_error(data, "国服个人信息")

    async def get_fall(self, uid: str) -> UserFallRequest | int:
        """获取掉落箱子信息。"""
        uid_token = await self.get_token()
        if uid_token is None:
            return TOKEN_MISSING

        header = deepcopy(_PF_HEADER)
        header["appversion"] = "3.4.6.164"
        header["User-Agent"] = "okhttp/4.11.0"
        header["token"] = uid_token[-1]
        data = await self._pf_request(
            CsgoFall,
            header=header,
            params={"steamId": uid, "token": uid_token[-1]},
        )
        if isinstance(data, int):
            return data
        if _is_user_fall_request(data):
            return data
        return _format_error(data, "掉落箱子")

    async def search_player(self, keyword: str) -> UserSearchRequest | int:
        """搜索玩家信息。"""
        uid_token = await self.get_token()
        if uid_token is None:
            return TOKEN_MISSING

        header = deepcopy(_PF_HEADER)
        header["appversion"] = "3.4.6.164"
        header["User-Agent"] = "okhttp/4.11.0"
        header["token"] = uid_token[-1]
        data = await self._pf_request(
            UserSearchApi,
            header=header,
            method="POST",
            json={"keyword": keyword, "page": 1},
        )
        if isinstance(data, int):
            return data
        if _is_user_search_request(data):
            return data
        return _format_error(data, "玩家搜索")

    async def get_match_mvp(self, matchid: str) -> MatchTitel | int:
        """搜索对局 MVP 信息。"""
        uid_token = await self.get_token()
        if uid_token is None:
            return TOKEN_MISSING

        header = deepcopy(_PF_HEADER)
        header["appversion"] = "3.4.6.164"
        header["accesstoken"] = uid_token[-1]
        data = await self._pf_request(
            MatchTitelAPI,
            header=header,
            params={"matchId": matchid},
        )
        if isinstance(data, int):
            return data
        if data.get("statusCode") != 0:
            return _error_code(data.get("data", NETWORK_ERROR))
        payload = data.get("data")
        if _is_match_titel(payload):
            return payload
        return _format_error(data, "对局MVP")

    async def get_match_detail(self, matchid: str) -> MatchTotal | int:
        """搜索对局详情信息。"""
        uid_token = await self.get_token()
        if uid_token is None:
            return TOKEN_MISSING

        header = deepcopy(_PF_HEADER)
        header["appversion"] = "3.4.6.164"
        header["accesstoken"] = uid_token[-1]
        data = await self._pf_request(
            MatchDetailAPI,
            header=header,
            json={
                "matchId": f"{matchid}",
                "platform": "admin",
                "dataSource": 3,
            },
        )
        if isinstance(data, int):
            return data
        if data.get("statusCode") != 0:
            return _error_code(data.get("data", NETWORK_ERROR))
        payload = data.get("data")
        if _is_match_total(payload):
            return payload
        return _format_error(data, "对局详情")

    async def get_match_advance(self, matchid: str) -> MatchAdvance | int:
        """搜索对局其他数据。"""
        uid_token = await self.get_token()
        if uid_token is None:
            return TOKEN_MISSING

        header = deepcopy(_PF_HEADER)
        header["appversion"] = "3.4.6.164"
        header["accesstoken"] = uid_token[-1]
        data = await self._pf_request(
            MatchAdvanceAPI,
            header=header,
            params={"matchId": matchid.replace("PVP@", "")},
        )
        if isinstance(data, int):
            return data
        if data.get("statusCode") != 0:
            return _error_code(data.get("data", NETWORK_ERROR))
        payload = data.get("data")
        if _is_match_advance(payload):
            return payload
        return _format_error(data, "对局其他数据")

    async def get_event_match_list(
        self, match_time: str = ""
    ) -> EventMatchListResponse | int:
        """获取赛事对局列表。

        Args:
            match_time: 时间范围,格式 ``"2026-06-24 00:00:00"``。
                       默认留空由服务端决定最近时间。
        """
        uid_token = await self.get_token()
        if uid_token is None:
            return TOKEN_MISSING

        header = deepcopy(_PF_HEADER)
        header["appversion"] = "4.0.9.215"
        header["token"] = uid_token[-1]
        header["platform"] = "h5_android"
        header["Referer"] = "https://news.wmpvp.com/"
        header["Origin"] = "https://news.wmpvp.com"
        header["X-Requested-With"] = "XMLHttpRequest"
        header["appTheme"] = "0"
        header["User-Agent"] = (
            "Mozilla/5.0 (Linux; Android 16; V2329A Build/BP2A.250605.031.A3; wv) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 "
            "Chrome/138.0.7204.179 Mobile Safari/537.36 "
            "EsportsApp Version=4.0.9.215"
        )

        params: dict[str, QueryValue] = {}
        if match_time:
            params["matchTime"] = match_time

        data = await self._pf_request(
            EventMatchListAPI,
            header=header,
            params=params,
        )
        if isinstance(data, int):
            return data
        err = _check_api_error(data)
        if err is not None:
            return err
        if _is_event_match_list_response(data):
            return data
        return _format_error(data, "赛事对局列表")

    async def get_event_card_detail(
        self, start_date: str, end_date: str
    ) -> EventCardDetailResponse | int:
        """获取赛事日历(按月分组)。"""
        uid_token = await self.get_token()
        if uid_token is None:
            return TOKEN_MISSING

        header = deepcopy(_PF_HEADER)
        header["appversion"] = "4.0.9.215"
        header["token"] = uid_token[-1]
        header["platform"] = "h5_android"
        header["Referer"] = "https://news.wmpvp.com/"
        header["Origin"] = "https://news.wmpvp.com"
        header["sec-ch-ua-platform"] = "Android"
        header["sec-ch-ua"] = (
            '"Not)A;Brand";v="8", "Chromium";v="138", "Android WebView";v="138"'
        )
        header["sec-ch-ua-mobile"] = "?1"
        header["X-Requested-With"] = "XMLHttpRequest"
        header["User-Agent"] = (
            "Mozilla/5.0 (Linux; Android 16; V2329A Build/BP2A.250605.031.A3; wv) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 "
            "Chrome/138.0.7204.179 Mobile Safari/537.36 "
            "EsportsApp Version=4.0.9.215"
        )

        data = await self._pf_request(
            EventCardDetailAPI,
            header=header,
            params={"startDate": start_date, "endDate": end_date},
        )
        if isinstance(data, int):
            return data
        err = _check_api_error(data)
        if err is not None:
            return err
        if _is_event_card_detail_response(data):
            return data
        return _format_error(data, "赛事日历")

    async def get_vrs_invites(self) -> EventVrsInvitesResponse | int:
        """获取 VRS 邀请赛事列表。"""
        uid_token = await self.get_token()
        if uid_token is None:
            return TOKEN_MISSING

        header = deepcopy(_PF_HEADER)
        header["appversion"] = "4.0.9.215"
        header["token"] = uid_token[-1]
        header["platform"] = "h5_android"
        header["Referer"] = "https://news.wmpvp.com/"
        header["Origin"] = "https://news.wmpvp.com"
        header["sec-ch-ua-platform"] = "Android"
        header["sec-ch-ua"] = (
            '"Not)A;Brand";v="8", "Chromium";v="138", "Android WebView";v="138"'
        )
        header["sec-ch-ua-mobile"] = "?1"
        header["X-Requested-With"] = "XMLHttpRequest"
        header["User-Agent"] = (
            "Mozilla/5.0 (Linux; Android 16; V2329A Build/BP2A.250605.031.A3; wv) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 "
            "Chrome/138.0.7204.179 Mobile Safari/537.36 "
            "EsportsApp Version=4.0.9.215"
        )

        data = await self._pf_request(
            EventVrsInvitesAPI,
            header=header,
        )
        if isinstance(data, int):
            return data
        err = _check_api_error(data)
        if err is not None:
            return err
        if _is_event_vrs_invites_response(data):
            return data
        return _format_error(data, "VRS邀请列表")

    async def get_event_match_detail(
        self, match_id: int
    ) -> EventMatchDetailResponse | int:
        """获取赛事对局详情(含地图、选手数据)。"""
        uid_token = await self.get_token()
        if uid_token is None:
            return TOKEN_MISSING

        header = deepcopy(_PF_HEADER)
        header["appversion"] = "4.0.9.215"
        header["token"] = uid_token[-1]
        header["platform"] = "h5_android"
        header["Referer"] = "https://news.wmpvp.com/"
        header["Origin"] = "https://news.wmpvp.com"
        header["sec-ch-ua-platform"] = "Android"
        header["sec-ch-ua"] = (
            '"Not)A;Brand";v="8", "Chromium";v="138", "Android WebView";v="138"'
        )
        header["sec-ch-ua-mobile"] = "?1"
        header["X-Requested-With"] = "XMLHttpRequest"
        header["User-Agent"] = (
            "Mozilla/5.0 (Linux; Android 16; V2329A Build/BP2A.250605.031.A3; wv) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 "
            "Chrome/138.0.7204.179 Mobile Safari/537.36 "
            "EsportsApp Version=4.0.9.215"
        )

        data = await self._pf_request(
            EventMatchDetailAPI,
            header=header,
            params={"matchId": match_id},
        )
        if isinstance(data, int):
            return data
        err = _check_api_error(data)
        if err is not None:
            return err
        if _is_event_match_detail_response(data):
            return data
        return _format_error(data, "赛事对局详情")

    async def get_player_analysis(
        self, match_id: int
    ) -> EventPlayerAnalysisResponse | int:
        """获取对局选手分析数据(KAST/KPR/ADR/rating)。"""
        uid_token = await self.get_token()
        if uid_token is None:
            return TOKEN_MISSING

        header = deepcopy(_PF_HEADER)
        header["appversion"] = "4.0.9.215"
        header["token"] = uid_token[-1]
        header["platform"] = "h5_android"
        header["Referer"] = "https://news.wmpvp.com/"
        header["Origin"] = "https://news.wmpvp.com"
        header["sec-ch-ua-platform"] = "Android"
        header["sec-ch-ua"] = (
            '"Not)A;Brand";v="8", "Chromium";v="138", "Android WebView";v="138"'
        )
        header["sec-ch-ua-mobile"] = "?1"
        header["X-Requested-With"] = "XMLHttpRequest"
        header["User-Agent"] = (
            "Mozilla/5.0 (Linux; Android 16; V2329A Build/BP2A.250605.031.A3; wv) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 "
            "Chrome/138.0.7204.179 Mobile Safari/537.36 "
            "EsportsApp Version=4.0.9.215"
        )

        data = await self._pf_request(
            EventPlayerAnalysisAPI,
            header=header,
            params={"matchId": match_id},
        )
        if isinstance(data, int):
            return data
        err = _check_api_error(data)
        if err is not None:
            return err
        if _is_event_player_analysis_response(data):
            return data
        return _format_error(data, "选手分析")

    async def get_match_share(self, match_id: int) -> MatchShareResponse | int:
        """获取赛事分享信息(含eventName用作标题)。"""
        uid_token = await self.get_token()
        if uid_token is None:
            return TOKEN_MISSING

        header = deepcopy(_PF_HEADER)
        header["appversion"] = "4.0.9.215"
        header["token"] = uid_token[-1]
        header["platform"] = "h5_android"
        header["Referer"] = "https://news.wmpvp.com/"
        header["Origin"] = "https://news.wmpvp.com"
        header["sec-ch-ua-platform"] = "Android"
        header["sec-ch-ua"] = (
            '"Not)A;Brand";v="8", "Chromium";v="138", "Android WebView";v="138"'
        )
        header["sec-ch-ua-mobile"] = "?1"
        header["X-Requested-With"] = "XMLHttpRequest"
        header["User-Agent"] = (
            "Mozilla/5.0 (Linux; Android 16; V2329A Build/BP2A.250605.031.A3; wv) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 "
            "Chrome/138.0.7204.179 Mobile Safari/537.36 "
            "EsportsApp Version=4.0.9.215"
        )

        data = await self._pf_request(
            MatchShareAPI,
            header=header,
            params={"gameType": 2, "matchId": match_id},
        )
        if isinstance(data, int):
            return data
        err = _check_api_error(data)
        if err is not None:
            return err
        if _is_match_share_response(data):
            return data
        return _format_error(data, "赛事分享")

    async def get_event_list(
        self,
        event_sub_type: int = 0,
        page_num: int = 1,
        page_size: int = 10,
        event_type: int = 1,
    ) -> EventListResponse | int:
        """获取赛事列表(按子类型筛选)。

        event_type: 1=近期(未开始), 2=往期(已结束)
        eventSubType: 0=全部, 4=Major, 5=热门, 1=Blast系列,
                      2=ESL系列, 3=IEM系列, 6=PGL系列,
                      7=PWE系列, 8=SL系列, 9=FISSURE系列, 10=其他
        """
        uid_token = await self.get_token()
        if uid_token is None:
            return TOKEN_MISSING

        header = deepcopy(_PF_HEADER)
        header["appversion"] = "4.0.9.215"
        header["accessToken"] = uid_token[-1]
        header["platform"] = "h5_android"
        header["Referer"] = "https://news.wmpvp.com/"
        header["Origin"] = "https://news.wmpvp.com"
        header["sec-ch-ua-platform"] = "Android"
        header["sec-ch-ua"] = (
            '"Not)A;Brand";v="8", "Chromium";v="138", "Android WebView";v="138"'
        )
        header["sec-ch-ua-mobile"] = "?1"
        header["X-Requested-With"] = "XMLHttpRequest"
        header["device"] = _DEVICE_ID
        header["User-Agent"] = (
            "Mozilla/5.0 (Linux; Android 16; V2329A Build/BP2A.250605.031.A3; wv) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 "
            "Chrome/138.0.7204.179 Mobile Safari/537.36 "
            "EsportsApp Version=4.0.9.215"
        )

        data = await self._pf_request(
            EventListAPI,
            header=header,
            params={
                "pageNum": page_num,
                "pageSize": page_size,
                "type": event_type,
                "eventSubType": event_sub_type,
            },
        )
        if isinstance(data, int):
            return data
        err = _check_api_error(data)
        if err is not None:
            return err
        if _is_event_list_response(data):
            return data
        return _format_error(data, "赛事列表")


# ponytail: x-ca 签名未实际验证, bare request 即可


class FiveEApi:
    """5E 平台 API 客户端。"""

    async def get_stoken(self) -> list[str] | None:
        return await token_manager.get_random_token("5e")

    async def _5e_request(
        self,
        url: str,
        method: METHOD = "GET",
        header: dict[str, str] | None = None,
        params: dict[str, QueryValue] | None = None,
        json: dict[str, JsonValue] | None = None,
        data: dict[str, str] | None = None,
        pwasteamid: str | None = None,
    ) -> dict[str, object] | int:
        merged_header = (
            deepcopy(header) if header is not None else deepcopy(_5E_HEADER)
        )
        if pwasteamid:
            merged_header["pwasteamid"] = pwasteamid
        if json:
            method = "POST"

        pool = get_pool()
        try:
            resp = await pool.request(
                method,
                url=url,
                headers=merged_header,
                params=params,
                json=json,
                data=data,
            )
        except httpx.HTTPError as e:
            logger.warning(f"[CS2][5E] {method} {url} 请求失败: {e!r}")
            return NETWORK_ERROR

        raw = _parse_json(resp)
        if resp.status_code >= 400:
            logger.warning(
                f"[CS2][5E] {method} {url} HTTP {resp.status_code} "
                f"{safe_log_payload(raw, 200)}"
            )
            return NETWORK_ERROR
        logger.debug(
            f"[CS2][5E] {method} {url} -> {resp.status_code} "
            f"{safe_log_payload(raw, 200)}"
        )

        if raw.get("success") is not True or raw.get("errcode") != 0:
            return _error_code(raw.get("errcode", NETWORK_ERROR))
        return raw

    async def search_player(self, keyword: str) -> list[SearchRequest5] | int:
        """搜索玩家信息。"""
        header = deepcopy(_5E_HEADER)
        uid_token = await self.get_stoken()
        if uid_token is None:
            logger.info("[CS2][5E]找不到stoken")
            return 1
        header["token"] = uid_token[1]
        data = await self._5e_request(
            SearchAPI,
            header=header,
            method="GET",
            params={"keywords": keyword, "page": 1},
        )
        if isinstance(data, int):
            return data
        payload = data.get("data")
        if isinstance(payload, dict):
            items = payload.get("list")
            if _is_search_request5_list(items):
                return items
        return _format_error(data, "5E玩家搜索")

    async def get_user_detail(
        self,
        domain: str,
        token: str | None = None,
    ) -> UserHomeDetail5 | int:
        """获取玩家信息。"""
        cached = cs2_cache.get("5e", domain, "get_user_detail")
        if _is_user_home_detail5(cached):
            logger.debug(
                f"[CS2][5E][Cache] get_user_detail 命中 domain={domain}"
            )
            return cached

        if token is None:
            uid_token = await self.get_stoken()
            if uid_token is None:
                return 1
            token = uid_token[1]

        header = {**_5E_HEADER, "token": token}
        data = await self._5e_request(
            f"{HomeDetailAPI}/{domain}",
            header=header,
            method="GET",
        )
        if isinstance(data, int):
            return data

        payload = data.get("data")
        if _is_user_home_detail5(payload):
            cs2_cache.set("5e", domain, "get_user_detail", payload, ttl=300)
            return payload
        return _format_error(data, "5E玩家信息")

    async def get_user_homepage(
        self,
        domain: str,
        token: str | None = None,
    ) -> dict[str, Any] | int:
        """获取5e玩家库存首页(POST form-urlencoded)。"""
        if token is None:
            uid_token = await self.get_stoken()
            if uid_token is None:
                return 1
            token = uid_token[1]

        header: dict[str, str] = {
            **_5E_HEADER,
            "token": token,
            "content-type": "application/x-www-form-urlencoded",
        }
        return await self._5e_request(
            HomePageAPI,
            header=header,
            method="POST",
            data={"domain": domain},
        )

    async def get_user_homeall(
        self,
        domain: str,
        year: str,
        season: str,
        token: str | None = None,
    ) -> UserSeason5 | int:
        """获取年度信息。"""
        cached = cs2_cache.get(
            "5e", domain, "get_user_homeall", year=year, season=season
        )
        if _is_user_season5(cached):
            logger.debug(
                f"[CS2][5E][Cache] get_user_homeall 命中 domain={domain}"
            )
            return cached

        if token is None:
            uid_token = await self.get_stoken()
            if uid_token is None:
                return 1
            token = uid_token[1]

        header = {**_5E_HEADER, "token": token}
        data = await self._5e_request(
            f"{HomeSeason}/{domain}",
            header=header,
            method="GET",
            params={"matchType": "9", "year": year, "season": season},
        )
        if isinstance(data, int):
            return data

        payload = data.get("data")
        if _is_user_season5(payload):
            cs2_cache.set(
                "5e",
                domain,
                "get_user_homeall",
                payload,
                ttl=300,
                year=year,
                season=season,
            )
            return payload
        return _format_error(data, "5E年度信息")

    async def get_my_v2(
        self,
        token: str | None = None,
    ) -> dict[str, Any] | int:
        """获取5e用户首页(含积分/任务/快捷入口)。"""
        if token is None:
            uid_token = await self.get_stoken()
            if uid_token is None:
                return 1
            token = uid_token[1]

        header: dict[str, str] = {**_5E_HEADER, "token": token}
        return await self._5e_request(MyV2API, header=header, method="GET")

    async def get_inventory(
        self,
        domain: str,
        token: str | None = None,
        *,
        page: int = 1,
        limit: int = 10,
        key_word: str = "",
        first_type: list[str] | None = None,
        sort_key: int = 0,
    ) -> dict[str, Any] | int:
        """获取5e库存(分页/搜索/筛类型)。"""
        if token is None:
            uid_token = await self.get_stoken()
            if uid_token is None:
                return 1
            token = uid_token[1]

        body: dict[str, JsonValue] = {
            "first_type": first_type or [],
            "domain": domain,
            "limit": limit,
            "key_word": key_word,
            "page": page,
            "sort_key": sort_key,
        }
        header: dict[str, str] = {
            **_5E_HEADER,
            "token": token,
            "content-type": "application/json",
        }
        return await self._5e_request(
            InventoryAPI,
            header=header,
            method="POST",
            json=body,
        )

    async def get_player_advanced(
        self,
        domain: str,
        season: str,
    ) -> dict[str, Any] | int:
        """获取5e玩家赛季高级数据(elo/角色/评分/游戏理解等)。"""
        uid_token = await self.get_stoken()
        if uid_token is None:
            return 1

        header = {**_5E_HEADER, "token": uid_token[1]}
        return await self._5e_request(
            PlayerAdvancedAPI,
            header=header,
            method="GET",
            params={"domain": domain, "season": season},
        )
