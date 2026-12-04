"""CS2 扫码登录 (handler 层)。"""

import hashlib
from pathlib import Path

import httpx
from sqlalchemy.exc import SQLAlchemyError

from gsuid_core.bot import Bot
from gsuid_core.data_store import get_res_path
from gsuid_core.logger import logger
from gsuid_core.models import Event
from gsuid_core.pool import to_thread
from gsuid_core.segment import MessageSegment
from gsuid_core.sv import SV

from ..utils.api.login import (
    SERVICE_ERROR_MESSAGE,
    CS2Login,
    build_qrcode_payload,
)
from ..utils.api.login_5e import (
    CS25ELogin,
    decode_jwt_uid,
)
from ..utils.csgo_config import majs_config
from ..utils.database.models import CS2User
from ..utils.platform import Platform, detect_platform

# 扫码登录会下发个人登录凭证, 只能在私聊里触发
cs2_qr_login = SV("CS2扫码登录", area="DIRECT")

_LOGIN_FAILED_HINT = "❌ 登录失败，请稍后重试或联系管理员"

# 上游与本地可能的失败类型, 不做 Exception 兜底
_LOGIN_ERRORS = (
    httpx.HTTPError,
    OSError,
    ValueError,
    RuntimeError,
    SQLAlchemyError,
)


def _mask_uid(value: str) -> str:
    """日志里只保留账号前后少量字符。"""
    if len(value) <= 6:
        return "***"
    return f"{value[:4]}***{value[-2:]}"


def _qr_path(prefix: str, user_id: str) -> Path:
    """二维码文件名不落原始 user_id, 避免本地残留文件带用户标识。"""
    digest = hashlib.sha256(user_id.encode("utf-8")).hexdigest()[:16]
    return get_res_path(["CS2UID", "qr"]) / f"{prefix}_{digest}.png"


def _remove_quietly(path: Path) -> None:
    path.unlink(missing_ok=True)


def _resolve_platform(ev: Event) -> Platform:
    text = ev.text.strip()
    if text:
        detected = detect_platform(text)
        if detected is not None:
            return detected
    default = str(majs_config.get_config("DefaultLoginPlatform").data).strip()
    configured = detect_platform(default)
    return configured if configured is not None else "pf"


async def _save_qr_login(ev: Event, steam_id: str, token: str) -> str:
    """凭据与绑定同事务写入, 中途失败整体回滚。"""
    await CS2User.save_login_result(
        ev.user_id,
        ev.bot_id,
        "pf",
        uid=steam_id,
        cookie=token,
        group_id=ev.group_id,
    )
    logger.info(f"[CS2][QR] 绑定成功 steam_id={_mask_uid(steam_id)}")
    return f"扫码登录成功！\nSteamID: {steam_id}\n已自动绑定"


@cs2_qr_login.on_command(("扫码登录", "登录"), block=True)
async def handle_qr_login(bot: Bot, ev: Event) -> None:
    platform = _resolve_platform(ev)
    if platform == "5e":
        await _handle_5e_login(bot, ev)
    else:
        await _handle_pf_login(bot, ev)


async def _handle_5e_login(bot: Bot, ev: Event) -> None:
    path = _qr_path("cs2_5e_qr", ev.user_id)
    login = CS25ELogin()
    try:
        logger.info("正在申请5E二维码...")
        qr = await login.apply_qr()
        if not qr.key:
            await bot.send(f"❌ {SERVICE_ERROR_MESSAGE}")
            return
        await to_thread(path.write_bytes)(qr.qr_code_bytes)

        await bot.send(
            [
                MessageSegment.text("请使用5E对战平台APP扫描下方二维码登录："),
                MessageSegment.image(qr.qr_code_bytes),
                MessageSegment.text(
                    "扫描后请在APP中确认登录... (等待时间约60秒)"
                ),
            ]
        )

        scan_result = await login.wait_for_scan()
        if not scan_result.success:
            await bot.send(f"❌ {scan_result.message}")
            return

        result = await login.confirm_login()
        if not (result.success and result.token):
            await bot.send(f"❌ {result.message}")
            return

        user_info = await login.get_user_info(result.token)
        if not user_info["success"]:
            logger.warning("[CS2][5E] 获取用户信息失败")
            await bot.send("❌ 获取用户信息失败，请稍后重试")
            return
        domain = user_info["data"]["domain"]
        username = user_info["data"]["username"]
        if not domain:
            domain = decode_jwt_uid(result.token)
            logger.warning("[CS2][5E] my_v2 未返回 domain, 回退 JWT uid")

        await CS2User.save_login_result(
            ev.user_id,
            ev.bot_id,
            "5e",
            stoken=result.token,
            domain=domain,
        )
        await bot.send(
            f"✅ 5E登录成功！\n用户名: {username}\nDomain: {domain}\n已自动绑定"
        )
        logger.info(f"[CS2][5E] 登录成功 domain={_mask_uid(domain)}")
    except _LOGIN_ERRORS:
        logger.exception("[CS2][5E] 登录异常")
        await bot.send(_LOGIN_FAILED_HINT)
    finally:
        await to_thread(_remove_quietly)(path)


async def _handle_pf_login(bot: Bot, ev: Event) -> None:
    path = _qr_path("cs2_qr", ev.user_id)
    login = CS2Login()
    try:
        logger.info("正在申请二维码...")
        qr_url = await login.apply_qr()
        if not qr_url:
            await bot.send(f"❌ {SERVICE_ERROR_MESSAGE}")
            return

        img_data = build_qrcode_payload(qr_url, path, ev.bot_id)
        await bot.send(
            [
                MessageSegment.text(
                    "请使用完美世界电竞APP扫描下方二维码登录："
                ),
                MessageSegment.image(img_data),
                MessageSegment.text(
                    "扫描后请在APP中确认登录... (等待时间约60秒)"
                ),
            ]
        )

        async def _on_wait(current: int, total: int) -> None:
            if current % 5 == 1:
                await bot.send(f"等待扫码中... [{current}/{total}]")

        scan_result = await login.wait_for_scan(on_wait=_on_wait)
        if not scan_result.success:
            await bot.send(f"❌ {scan_result.message}")
            return

        msg = await _save_qr_login(ev, scan_result.steam_id, scan_result.token)
        await bot.send(f"✅ {msg}")
    except _LOGIN_ERRORS:
        logger.exception("[CS2][QR] 登录异常")
        await bot.send(_LOGIN_FAILED_HINT)
    finally:
        await to_thread(_remove_quietly)(path)
