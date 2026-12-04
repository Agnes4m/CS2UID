"""CS2 扫码登录 (handler 层)。"""

import asyncio
import hashlib
from pathlib import Path

from gsuid_core.bot import Bot
from gsuid_core.data_store import get_res_path
from gsuid_core.logger import logger
from gsuid_core.models import Event
from gsuid_core.pool import to_thread
from gsuid_core.segment import MessageSegment
from gsuid_core.sv import SV

from ..utils.api.login import (
    MAX_POLL_COUNT as PF_MAX_POLL_COUNT,
)
from ..utils.api.login import (
    POLL_INTERVAL as PF_POLL_INTERVAL,
)
from ..utils.api.login import (
    CS2Login,
    build_qrcode_payload,
)
from ..utils.api.login_5e import (
    CS25ELogin,
    _decode_jwt_uid,
)
from ..utils.csgo_config import majs_config
from ..utils.database.models import CS2Bind, CS2User
from ..utils.platform import Platform, detect_platform

# 扫码登录会下发个人登录凭证, 只能在私聊里触发
cs2_qr_login = SV("CS2扫码登录", area="DIRECT")

_LOGIN_FAILED_HINT = "❌ 登录失败，请稍后重试或联系管理员"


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
    await CS2User.insert_data(
        ev.user_id, ev.bot_id, cookie=token, uid=steam_id
    )
    await CS2Bind.insert_uid(
        ev.user_id, ev.bot_id, steam_id, ev.group_id, is_digit=False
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
        domain = user_info["data"]["domain"]
        username = user_info["data"]["username"]
        if not domain:
            domain = _decode_jwt_uid(result.token)
            logger.warning("[CS2][5E] my_v2 未返回 domain, 回退 JWT uid")

        # 5E stoken: 已有CS2User行就只更新stoken,
        # 没有就新插入(需要cookie=""满足NOT NULL约束)
        if await CS2User.data_exist(user_id=ev.user_id, bot_id=ev.bot_id):
            await CS2User.update_data(
                ev.user_id, ev.bot_id, stoken=result.token
            )
        else:
            await CS2User.insert_data(
                ev.user_id, ev.bot_id, stoken=result.token, cookie=""
            )
        await CS2Bind.insert_data(ev.user_id, ev.bot_id, domain=f"5e{domain}")
        await bot.send(
            f"✅ 5E登录成功！\n用户名: {username}\nDomain: {domain}\n已自动绑定"
        )
        logger.info(f"[CS2][5E] 登录成功 domain={_mask_uid(domain)}")
    except Exception:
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

        for i in range(PF_MAX_POLL_COUNT):
            result = await login.check_qr_status()
            status = result["status"]

            if status == 2:
                steam_id = result["accountItem"]["steamId"]
                token = result["token"]
                msg = await _save_qr_login(ev, steam_id, token)
                await bot.send(f"✅ {msg}")
                return

            if status == 3:
                await bot.send("❌ 二维码已过期，请重新扫码")
                return

            if status == 1 and i % 5 == 0:
                await bot.send(f"等待扫码中... [{i + 1}/{PF_MAX_POLL_COUNT}]")

            await asyncio.sleep(PF_POLL_INTERVAL)

        await bot.send("❌ 扫码超时，请重新操作")
    except Exception:
        logger.exception("[CS2][QR] 登录异常")
        await bot.send(_LOGIN_FAILED_HINT)
    finally:
        await to_thread(_remove_quietly)(path)
