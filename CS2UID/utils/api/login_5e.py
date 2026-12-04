"""5E 扫码登录 — 异步实现。"""

import asyncio
import base64
import binascii
import json
import uuid
from dataclasses import dataclass
from typing import TypedDict

import httpx

from gsuid_core.logger import logger

from .perf.pool import get_pool
from .safe_log import token_fingerprint

API_BASE = "https://www.5eplay.com"
QR_APPLY_URL = f"{API_BASE}/api/user/scan_code_login_qr_code"
QR_CHECK_URL = f"{API_BASE}/api/user/scan_code_login_result"
CONFIRM_LOGIN_URL = f"{API_BASE}/api/user/login"
MY_V2_URL = "https://app.5eplay.com/api/app/my_v2"

POLL_INTERVAL = 2
MAX_POLL_COUNT = 30

# 扫码状态
POLL_STATUS_TIMEOUT = 0
POLL_STATUS_SCANNED = 2
POLL_STATUS_NO_KEY = -1


_HEADERS = {
    "x-requested-with": "XMLHttpRequest",
    "user-agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    ),
    "content-type": "application/x-www-form-urlencoded; charset=UTF-8",
    "origin": "https://www.5eplay.com",
    "referer": "https://www.5eplay.com/user/login",
}

_5E_APP_HEADER = {
    "user-agent": "okhttp/3.14.9",
    "version": "6.2.2",
}


@dataclass
class QRCodeResult:
    key: str
    qr_code_bytes: bytes


@dataclass
class PollResult:
    status: int
    """0=未扫码/超时 2=已扫码成功 -1=key 不存在"""

    @property
    def success(self) -> bool:
        """是否已扫码成功。"""
        return self.status == POLL_STATUS_SCANNED

    @property
    def message(self) -> str:
        """给用户看的提示文案。"""
        if self.status == POLL_STATUS_SCANNED:
            return "扫码成功"
        if self.status == POLL_STATUS_NO_KEY:
            return "key 不存在，请先申请二维码"
        return "扫码超时，请重新操作"


@dataclass
class LoginResult:
    success: bool
    message: str
    token: str = ""
    """5E JWT token，确认登录后可用"""


class MyV2User(TypedDict):
    """5E 用户信息（昵称与域名都不进日志）。"""

    domain: str
    username: str


class MyV2Result(TypedDict):
    """my_v2 接口响应。"""

    success: bool
    data: MyV2User


def _as_dict(value: object) -> dict[str, object] | None:
    """把上游 JSON 收敛成字典，形状不对返回 None。"""
    if not isinstance(value, dict):
        return None
    return {str(key): item for key, item in value.items()}


def _require_dict(value: object, context: str) -> dict[str, object]:
    """把上游 JSON 收敛成字典，形状不对直接报错。"""
    data = _as_dict(value)
    if data is None:
        raise ValueError(f"{context} 响应格式异常")
    return data


def _require_str(data: dict[str, object], key: str, context: str) -> str:
    """取上游字符串字段，缺失或类型不对直接报错。"""
    if key not in data:
        raise ValueError(f"{context} 响应缺少 {key} 字段")
    value = data[key]
    if not isinstance(value, str):
        raise ValueError(f"{context} 响应 {key} 字段类型异常")
    return value


def _require_int(data: dict[str, object], key: str, context: str) -> int:
    """取上游整数字段，缺失或类型不对直接报错。"""
    if key not in data:
        raise ValueError(f"{context} 响应缺少 {key} 字段")
    value = data[key]
    if not isinstance(value, int):
        raise ValueError(f"{context} 响应 {key} 字段类型异常")
    return value


def _decode_jwt_payload(token: str) -> dict[str, object]:
    """从JWT payload中提取完整内容 (不验签)。"""
    parts = token.split(".")
    if len(parts) < 2:
        return {}
    payload_b64 = parts[1]
    padding = 4 - len(payload_b64) % 4
    if padding != 4:
        payload_b64 += "=" * padding
    try:
        raw = base64.b64decode(payload_b64)
    except (binascii.Error, ValueError):
        return {}
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return {}
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        return {}
    data = _as_dict(payload)
    if data is None:
        return {}
    return data


def _decode_jwt_uid(token: str) -> str:
    """从JWT payload中提取 uid (不验签)。"""
    payload = _decode_jwt_payload(token)
    if "uid" not in payload:
        return ""
    uid = payload["uid"]
    if isinstance(uid, str):
        return uid
    if isinstance(uid, int):
        return str(uid)
    return ""


class CS25ELogin:
    def __init__(self) -> None:
        self._key: str = ""
        self._unique_id: str = ""

    async def apply_qr(self) -> QRCodeResult:
        self._unique_id = str(uuid.uuid4())
        pool = get_pool()
        resp = await pool.request(
            "POST",
            url=QR_APPLY_URL,
            data={"unique_id": self._unique_id},
            headers=_HEADERS,
        )
        root = _require_dict(resp.json(), "5E 申请二维码")
        if "data" not in root:
            raise ValueError("5E 申请二维码响应缺少 data 字段")
        result = _require_dict(root["data"], "5E 申请二维码.data")
        self._key = _require_str(result, "key", "5E 申请二维码.data")
        qr_code = _require_str(result, "qr_code", "5E 申请二维码.data")
        if "base64," not in qr_code:
            raise ValueError("5E 申请二维码.qr_code 缺少 base64 前缀")
        b64 = qr_code.split("base64,", 1)[1]
        try:
            img_bytes = base64.b64decode(b64)
        except (binascii.Error, ValueError) as e:
            raise ValueError("5E 二维码 base64 解码失败") from e
        logger.info(
            "[CS2][5E] 申请二维码成功, key 指纹: "
            f"{token_fingerprint(self._key)}"
        )
        return QRCodeResult(key=self._key, qr_code_bytes=img_bytes)

    async def check_qr_status(self) -> int:
        if not self._key:
            return POLL_STATUS_NO_KEY
        pool = get_pool()
        resp = await pool.request(
            "POST",
            url=QR_CHECK_URL,
            data={"key": self._key},
            headers=_HEADERS,
        )
        root = _require_dict(resp.json(), "5E 扫码状态")
        if "data" not in root:
            raise ValueError("5E 扫码状态响应缺少 data 字段")
        result = _require_dict(root["data"], "5E 扫码状态.data")
        return _require_int(result, "status", "5E 扫码状态.data")

    async def wait_for_scan(self) -> PollResult:
        """轮询扫码状态。"""
        for i in range(MAX_POLL_COUNT):
            status = await self.check_qr_status()
            if status == POLL_STATUS_SCANNED:
                logger.info("[CS2][5E] 扫码成功")
                return PollResult(status=POLL_STATUS_SCANNED)
            if status == POLL_STATUS_NO_KEY:
                return PollResult(status=POLL_STATUS_NO_KEY)
            logger.debug(f"[CS2][5E] 等待扫码... [{i + 1}/{MAX_POLL_COUNT}]")
            await asyncio.sleep(POLL_INTERVAL)
        return PollResult(status=POLL_STATUS_TIMEOUT)

    async def confirm_login(self) -> LoginResult:
        """扫码后调 `/api/user/login` 换取正式 token。"""
        if not self._key:
            return LoginResult(success=False, message="key 不存在")
        pool = get_pool()
        try:
            resp = await pool.request(
                "POST",
                url=CONFIRM_LOGIN_URL,
                data={
                    "scan_code_login_yn": "true",
                    "scan_code_login_key": self._key,
                },
                headers=_HEADERS,
            )
        except httpx.HTTPError as e:
            logger.warning(f"[CS2][5E] 登录确认网络异常: {e}")
            return LoginResult(success=False, message="登录确认失败，请重试")

        body = _require_dict(resp.json(), "5E 登录确认")
        if "success" in body and body["success"] is True:
            if "data" not in body:
                raise ValueError("5E 登录确认响应缺少 data 字段")
            data = _require_dict(body["data"], "5E 登录确认.data")
            token = _require_str(data, "token", "5E 登录确认.data")
            logger.info(
                "[CS2][5E] 登录确认成功, token 指纹: "
                f"{token_fingerprint(token)}"
            )
            return LoginResult(
                success=True,
                message="登录成功",
                token=token,
            )

        message = "登录确认失败"
        if "message" in body:
            raw_message = body["message"]
            if isinstance(raw_message, str):
                message = raw_message
        return LoginResult(success=False, message=message)

    async def get_user_info(self, token: str) -> MyV2Result:
        """登录后用 token 换取用户信息 (含 domain)。"""
        pool = get_pool()
        resp = await pool.request(
            "GET",
            url=MY_V2_URL,
            headers={**_5E_APP_HEADER, "token": token},
        )
        body = _require_dict(resp.json(), "5E my_v2")

        success = True
        if "success" in body and isinstance(body["success"], bool):
            success = body["success"]

        user_info = MyV2User(domain="", username="")
        if "data" in body:
            data = _as_dict(body["data"])
            if data is not None and "user" in data:
                user = _as_dict(data["user"])
                if user is not None:
                    if "domain" in user:
                        raw_domain = user["domain"]
                        if isinstance(raw_domain, str):
                            user_info["domain"] = raw_domain
                    if "username" in user:
                        raw_username = user["username"]
                        if isinstance(raw_username, str):
                            user_info["username"] = raw_username

        logger.debug(
            "[CS2][5E] my_v2 返回, domain 指纹: "
            f"{token_fingerprint(user_info['domain'])}, "
            f"username 指纹: {token_fingerprint(user_info['username'])}"
        )
        return MyV2Result(success=success, data=user_info)

    async def login_by_qr(self) -> tuple[QRCodeResult, LoginResult]:
        qr = await self.apply_qr()
        poll = await self.wait_for_scan()
        if poll.status == POLL_STATUS_NO_KEY:
            return qr, LoginResult(
                success=False, message="key 不存在，请先申请二维码"
            )
        if poll.status != POLL_STATUS_SCANNED:
            return qr, LoginResult(
                success=False, message="扫码超时，请重新操作"
            )
        return qr, await self.confirm_login()
