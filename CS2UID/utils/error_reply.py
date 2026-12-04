from typing import Protocol

from gsuid_core.logger import logger


class SupportsSend(Protocol):
    """只要能发消息就够的最小接口, 便于测试替身与降级发送。"""

    async def send(self, message: str | bytes) -> object: ...


UID_HINT = "[CS2] 你还没有绑定UID，请先使用[cs绑定]命令进行绑定"
CK_HINT = "[CS2] 你还没有添加可用完美TOKEN，请先使用[cs添加tk]命令进行绑定"
SK_HINT = "[CS2] 你还没有添加可用5E TOKEN，请先使用[cs添加sk]命令进行绑定"

SEND_FAILED_HINT = "网络开小差了呢，图片没发出来，请重发指令试试"

error_dict: dict[int, str] = {
    -51: UID_HINT,
    -511: CK_HINT,
    4001: "4001 - 登录已失效，请重新添加sk",
    8000102: "8000102 - auth check failed!\n该tk失效或不正确, 请检查错误tk!",
    500: "请求参数错误,请输入正确的参数",
    1: "5e sk已过期,请重新添加",
}


def _to_int(raw: str) -> int | None:
    """把接口回传的字符串错误码转成整数，非数字返回 None。"""
    try:
        return int(raw)
    except ValueError:
        return None


def get_error(retcode: int | str) -> str:
    """把接口错误码翻译成面向用户的提示。"""
    unknown = (
        f"未知错误, 错误码为{retcode}, 可能由于完美平台隐私设置不允许搜索!"
    )
    code = retcode if isinstance(retcode, int) else _to_int(retcode)
    if code is None:
        return unknown
    return error_dict.get(code, unknown)


not_msg = "本赛季完美平台未有匹配记录"
not_player = "查无此人"


async def try_send(bot: SupportsSend, msg: str | bytes) -> None:
    """发送消息；发送失败时降级成一条文案，避免整条指令无响应。"""
    try:
        await bot.send(msg)
    except Exception:
        logger.exception("[CS2] 消息发送失败，尝试发送提示文案")
        try:
            await bot.send(SEND_FAILED_HINT)
        except Exception:
            logger.exception("[CS2] 提示文案发送失败")
