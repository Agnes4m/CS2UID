"""CS2 二维码登录 — 异步实现 (统一登录入口)。"""

import asyncio
import io
import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import TypedDict, TypeGuard

import httpx
import qrcode
from qrcode.constants import ERROR_CORRECT_L
from qrcode.image.pil import PilImage

from gsuid_core.logger import logger

from .perf.pool import get_pool
from .safe_log import token_fingerprint

API_BASE = "https://passport.pwesports.cn"
QR_APPLY_URL = f"{API_BASE}/qrAuth/applyToken"
QR_CHECK_URL = f"{API_BASE}/qrAuth/check"

APP_ID = "5"
QR_TYPE = "1"
WEBSITE = "pvp"
POLL_INTERVAL = 2
MAX_POLL_COUNT = 30
MAX_CONSECUTIVE_FAILURES = 3

# 上游二维码状态
STATUS_WAITING = 1
STATUS_SCANNED = 2
STATUS_EXPIRED = 3
# 本地状态: 尚未申请二维码
STATUS_NO_REQUEST = -1
# 本地状态: 上游返回非 2xx
STATUS_SERVICE_ERROR = -2

# 固定文案, 上游响应体不回显给用户
SERVICE_ERROR_MESSAGE = "登录服务返回异常，请稍后再试"
NETWORK_ERROR_MESSAGE = "网络连接异常，请稍后再试"

PollProgress = Callable[[int, int], Awaitable[None]]
"""轮询进度回调: (当前次数, 总次数)。"""


class QrAccountItem(TypedDict):
    """扫码结果里的账号信息。"""

    steamId: str


class QrCheckResult(TypedDict):
    """二维码状态查询结果（字段恒存在，缺失时填默认值）。"""

    status: int
    token: str
    accountItem: QrAccountItem


@dataclass
class QRLoginResult:
    """二维码登录结果。"""

    steam_id: str
    token: str
    success: bool
    message: str


def _empty_qr_check_result() -> QrCheckResult:
    """构造一份缺省的状态结果。"""
    return QrCheckResult(
        status=0, token="", accountItem=QrAccountItem(steamId="")
    )


def _as_dict(value: object) -> dict[str, object] | None:
    """把上游 JSON 收敛成字典，形状不对返回 None。"""
    if not isinstance(value, dict):
        return None
    return {str(key): item for key, item in value.items()}


def _opt_str(data: dict[str, object], key: str) -> str:
    """取上游字符串字段，缺失或类型不对返回空串。"""
    if key not in data:
        return ""
    value = data[key]
    if not isinstance(value, str):
        return ""
    return value


def _parse_json_body(
    resp: httpx.Response, context: str
) -> dict[str, object] | None:
    """解析上游 JSON，状态码异常或响应体非法时返回 None。"""
    # 只记状态码不回显响应体, 避免上游错误页里的凭据进日志
    if not 200 <= resp.status_code < 300:
        logger.warning(
            f"[CS2][QR] {context} 上游状态码异常: {resp.status_code}"
        )
        return None
    try:
        payload: object = resp.json()
    except (json.JSONDecodeError, UnicodeDecodeError):
        logger.warning(f"[CS2][QR] {context} 响应体不是合法 JSON")
        return None
    data = _as_dict(payload)
    if data is None:
        logger.warning(f"[CS2][QR] {context} 响应体不是 JSON 对象")
        return None
    return data


def _is_qr_check_result(value: object) -> TypeGuard[QrCheckResult]:
    """校验对象是否符合 QrCheckResult 结构。"""
    if not isinstance(value, dict):
        return False
    if "status" not in value or "token" not in value:
        return False
    if "accountItem" not in value:
        return False
    item = value["accountItem"]
    if not isinstance(item, dict) or "steamId" not in item:
        return False
    return (
        isinstance(value["status"], int)
        and isinstance(value["token"], str)
        and isinstance(item["steamId"], str)
    )


def _parse_qr_check_result(payload: object) -> QrCheckResult:
    """解析二维码状态响应，字段缺失时填默认值。"""
    if _is_qr_check_result(payload):
        return payload

    result = _as_dict(payload)
    if result is None:
        return _empty_qr_check_result()

    status = 0
    if "status" in result:
        raw_status = result["status"]
        if isinstance(raw_status, int):
            status = raw_status

    token = ""
    if "token" in result:
        raw_token = result["token"]
        if isinstance(raw_token, str):
            token = raw_token

    steam_id = ""
    if "accountItem" in result:
        item = _as_dict(result["accountItem"])
        if item is not None and "steamId" in item:
            raw_steam = item["steamId"]
            if isinstance(raw_steam, str):
                steam_id = raw_steam

    return QrCheckResult(
        status=status,
        token=token,
        accountItem=QrAccountItem(steamId=steam_id),
    )


def _extract_access_token(qr_url: str) -> str:
    """从 accessUrl 里取出 accessToken。"""
    marker = "accessToken="
    if marker not in qr_url:
        return ""
    tail = qr_url.split(marker, 1)[1]
    return tail.split("&", 1)[0]


def generate_qrcode_image(url: str, bot_id: str = "") -> bytes:
    """生成登录二维码图片 (bytes)。"""
    qr = qrcode.QRCode(
        version=1, error_correction=ERROR_CORRECT_L, box_size=10, border=4
    )
    qr.add_data(url)
    qr.make(fit=True)
    img = qr.make_image(fill_color=(255, 134, 36), back_color="white")
    assert isinstance(img, PilImage)

    if bot_id == "onebot":
        img = img.resize((700, 700))

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


class CS2Login:
    """CS2 二维码登录(走项目统一连接池)。"""

    def __init__(self) -> None:
        self.access_token: str | None = None

    async def apply_qr(self) -> str:
        """申请二维码,返回 access_url; 上游异常时返回空串。"""
        pool = get_pool()
        resp = await pool.request(
            "POST",
            url=QR_APPLY_URL,
            json={
                "appId": APP_ID,
                "qrType": QR_TYPE,
                "redirect": False,
                "website": WEBSITE,
            },
        )
        root = _parse_json_body(resp, "qrAuth/applyToken")
        if root is None:
            return ""
        result = _as_dict(root["result"]) if "result" in root else None
        if result is None:
            logger.warning("[CS2][QR] 申请二维码响应缺少 result 字段")
            return ""
        qr_url = _opt_str(result, "accessUrl")
        if not qr_url:
            logger.warning("[CS2][QR] 申请二维码响应缺少 accessUrl 字段")
            return ""

        self.access_token = _extract_access_token(qr_url)
        logger.info(
            "[CS2][QR] 申请二维码成功, access_token 指纹: "
            f"{token_fingerprint(self.access_token)}"
        )
        return qr_url

    async def check_qr_status(self) -> QrCheckResult:
        """检查二维码状态。"""
        if not self.access_token:
            logger.warning("[CS2][QR] access_token 不存在，请先调用 apply_qr")
            return QrCheckResult(
                status=STATUS_NO_REQUEST,
                token="",
                accountItem=QrAccountItem(steamId=""),
            )

        pool = get_pool()
        resp = await pool.request(
            "POST",
            url=QR_CHECK_URL,
            json={"appId": APP_ID, "accessToken": self.access_token},
        )
        root = _parse_json_body(resp, "qrAuth/check")
        if root is None:
            return QrCheckResult(
                status=STATUS_SERVICE_ERROR,
                token="",
                accountItem=QrAccountItem(steamId=""),
            )
        if "result" not in root:
            logger.warning("[CS2][QR] 状态响应缺少 result 字段")
            return _empty_qr_check_result()
        return _parse_qr_check_result(root["result"])

    async def wait_for_scan(
        self, on_wait: PollProgress | None = None
    ) -> QRLoginResult:
        """轮询等待扫码完成，单次网络异常只算本次失败。"""
        if not self.access_token:
            return QRLoginResult(
                steam_id="",
                token="",
                success=False,
                message="access_token 不存在，请先调用 apply_qr",
            )

        failures = 0
        for i in range(MAX_POLL_COUNT):
            try:
                result = await self.check_qr_status()
            except httpx.HTTPError as e:
                failures += 1
                logger.warning(
                    f"[CS2][QR] 轮询网络异常({failures}/"
                    f"{MAX_CONSECUTIVE_FAILURES}): {type(e).__name__}"
                )
                if failures >= MAX_CONSECUTIVE_FAILURES:
                    return QRLoginResult(
                        steam_id="",
                        token="",
                        success=False,
                        message=NETWORK_ERROR_MESSAGE,
                    )
                await asyncio.sleep(POLL_INTERVAL)
                continue

            status = result["status"]
            if status == STATUS_SERVICE_ERROR:
                failures += 1
                logger.warning(
                    f"[CS2][QR] 上游服务异常({failures}/"
                    f"{MAX_CONSECUTIVE_FAILURES})"
                )
                if failures >= MAX_CONSECUTIVE_FAILURES:
                    return QRLoginResult(
                        steam_id="",
                        token="",
                        success=False,
                        message=SERVICE_ERROR_MESSAGE,
                    )
                await asyncio.sleep(POLL_INTERVAL)
                continue

            failures = 0
            if status == STATUS_SCANNED:
                steam_id = result["accountItem"]["steamId"]
                token = result["token"]
                if not token:
                    logger.warning("[CS2][QR] 扫码成功但未返回 token")
                    return QRLoginResult(
                        steam_id=steam_id,
                        token="",
                        success=False,
                        message="扫码成功但未获取到 token，请重试",
                    )
                logger.info(
                    f"[CS2][QR] 登录成功! steam_id 尾号: {steam_id[-4:]}, "
                    f"token 指纹: {token_fingerprint(token)}"
                )
                return QRLoginResult(
                    steam_id=steam_id,
                    token=token,
                    success=True,
                    message="登录成功",
                )

            if status == STATUS_EXPIRED:
                logger.info("[CS2][QR] 二维码已过期")
                return QRLoginResult(
                    steam_id="",
                    token="",
                    success=False,
                    message="二维码已过期，请重新扫码",
                )

            if status == STATUS_WAITING:
                logger.debug(
                    f"[CS2][QR] 等待扫码... [{i + 1}/{MAX_POLL_COUNT}]"
                )
                if on_wait is not None:
                    await on_wait(i + 1, MAX_POLL_COUNT)
            else:
                logger.warning(f"[CS2][QR] 未知状态: {status}")

            await asyncio.sleep(POLL_INTERVAL)

        logger.info("[CS2][QR] 扫码超时")
        return QRLoginResult(
            steam_id="",
            token="",
            success=False,
            message="扫码超时，请重新操作",
        )

    async def login_by_qr(self) -> QRLoginResult:
        """完整二维码登录流程。"""
        qr_url = await self.apply_qr()
        if not qr_url:
            return QRLoginResult(
                steam_id="",
                token="",
                success=False,
                message=SERVICE_ERROR_MESSAGE,
            )
        return await self.wait_for_scan()


def build_qrcode_payload(url: str, save_path: Path, bot_id: str) -> bytes:
    """生成二维码图片,onebot 平台保存到磁盘,其他平台返回 bytes。"""
    if bot_id == "onebot":
        payload = generate_qrcode_image(url, bot_id)
        save_path.parent.mkdir(parents=True, exist_ok=True)
        save_path.write_bytes(payload)
        return payload
    return generate_qrcode_image(url, bot_id)
