from gsuid_core.logger import logger
from gsuid_core.sv import SV, Bot, Event
from gsuid_core.utils.message import send_diff_msg

from ..utils.database.models import CS2Bind
from ..utils.platform import detect_platform
from .add_ck import add_stoken, add_token, add_uid
from .login import cs2_qr_login  # noqa: F401

csgo_user_bind = SV("CS2用户绑定")
csgo_add_tk = SV("CS2添加TK", area="DIRECT")
csgo_add_uids = SV("CS2添加UID", area="DIRECT")
csgo_switch_paltform = SV("CS2切换平台", area="DIRECT")

_PLATFORM_NAMES = {"pf": "完美", "5e": "5e", "gf": "国服官匹"}


def _extract_uid(text: str) -> str:
    """从命令参数里取出 uid, 跳过其中的平台关键词。"""
    tokens = [t for t in text.split() if detect_platform(t) is None]
    return tokens[-1] if tokens else ""


def _mask_uid(value: str) -> str:
    """日志里只保留账号前后少量字符。"""
    if len(value) <= 6:
        return "***"
    return f"{value[:4]}***{value[-2:]}"


@csgo_add_tk.on_prefix(("添加TK", "添加tk"))
async def send_csgo_add_tk_msg(bot: Bot, ev: Event) -> None:
    tk = ev.text.strip()
    if not tk:
        await bot.send("该命令需要带上你的token!")
        return
    await bot.send(await add_token(ev, tk))


@csgo_add_tk.on_prefix(("添加SK", "添加sk"))
async def send_csgo_add_st_msg(bot: Bot, ev: Event) -> None:
    tk = ev.text.strip()
    if not tk:
        await bot.send("该命令需要带上你的token!")
        return
    await bot.send(await add_stoken(ev, tk))


@csgo_add_uids.on_prefix(("添加uid", "添加uid", "添加UID"))
async def send_csgo_add_uid_msg(bot: Bot, ev: Event) -> None:
    tk = ev.text.strip()
    if not tk:
        await bot.send("该命令需要带上你的uid!")
        return
    await bot.send(await add_uid(ev, tk))


@csgo_user_bind.on_command(
    (
        "绑定uid",
        "绑定UID",
        "绑定",
        "切换uid",
        "切换UID",
        "删除uid",
        "删除UID",
    ),
    block=True,
)
async def send_csgo_bind_uid_msg(bot: Bot, ev: Event) -> None:
    platform = detect_platform(ev.text)
    uid = _extract_uid(ev.text)
    qid = ev.user_id
    is_5e = platform == "5e"

    logger.debug(
        f"[CS2][绑定/解绑]UserID: {_mask_uid(qid)} platform={platform or 'pf'}"
    )

    if is_5e:
        if "绑定" in ev.command:
            if not uid:
                await bot.send(
                    "该命令需要带上正确的uid!\n如果不知道, 可以使用[cs搜索5e xxx]查询uid"
                )
                return
            data = await CS2Bind.insert_data(
                qid, ev.bot_id, domain=uid, group_id=ev.group_id
            )
            await send_diff_msg(
                bot,
                data,
                {
                    0: f"[CS2][5E] 绑定UID{uid}成功！",
                    -1: f"[CS2][5E] UID{uid}的位数不正确！",
                    -2: f"[CS2][5E] UID{uid}已经绑定过了！",
                    -3: "[CS2][5E] 你输入了错误的格式!",
                },
            )
            return
        if "切换" in ev.command:
            retcode = await CS2Bind.switch_uid_by_game(qid, ev.bot_id, uid)
            if retcode == 0:
                await bot.send(f"[CS2][5E] 切换UID{uid}成功！")
            else:
                await bot.send(f"[CS2][5E] 尚未绑定该UID{uid}")
            return
        data = await CS2Bind.delete_uid(qid, ev.bot_id, uid)
        await send_diff_msg(
            bot,
            data,
            {
                0: f"[CS2][5E] 删除UID{uid}成功！",
                -1: f"[CS2][5E] 该UID{uid}不在已绑定列表中！",
            },
        )
        return

    if uid and (not uid.isdigit() or len(uid) != 17):
        await bot.send(
            "你输入了错误的格式!\n正确的UID是个人资料steam64位id\n可以使用[cs搜索 xxx]查询uid"
        )
        return

    if "绑定" in ev.command:
        if not uid:
            await bot.send(
                "该命令需要带上正确的uid!(steam64位id)\n如果不知道, 可以使用[cs搜索 xxx]查询uid"
            )
            return
        data = await CS2Bind.insert_uid(
            qid, ev.bot_id, uid, ev.group_id, is_digit=False
        )
        await send_diff_msg(
            bot,
            data,
            {
                0: f"[CS2] 绑定UID{uid}成功！",
                -1: f"[CS2] UID{uid}的位数不正确！",
                -2: f"[CS2] UID{uid}已经绑定过了！",
                -3: "[CS2] 你输入了错误的格式!",
            },
        )
        return
    if "切换" in ev.command:
        retcode = await CS2Bind.switch_uid_by_game(qid, ev.bot_id, uid)
        if retcode == 0:
            await bot.send(f"[CS2] 切换UID{uid}成功！")
        else:
            await bot.send(f"[CS2] 尚未绑定该UID{uid}")
        return
    data = await CS2Bind.delete_uid(qid, ev.bot_id, uid)
    await send_diff_msg(
        bot,
        data,
        {
            0: f"[CS2] 删除UID{uid}成功！",
            -1: f"[CS2] 该UID{uid}不在已绑定列表中！",
        },
    )


@csgo_switch_paltform.on_command(
    ("切换平台",),
    block=True,
)
async def send_csgo_switch_paltform_msg(bot: Bot, ev: Event) -> None:
    platform = detect_platform(ev.text)
    if platform is None:
        await bot.send("[CS2] 平台错误！支持: 完美 / 5e / 官匹")
        return

    changed = await CS2Bind.switch_paltform(ev.user_id, ev.bot_id, platform)
    if changed <= 0:
        await bot.send("[CS2] 还没有绑定账号，无法切换平台！")
        return
    await bot.send(f"[CS2] 切换{_PLATFORM_NAMES[platform]}平台成功！")
