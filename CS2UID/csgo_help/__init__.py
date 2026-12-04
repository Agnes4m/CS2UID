from PIL import Image

from gsuid_core.bot import Bot
from gsuid_core.help.utils import register_help
from gsuid_core.logger import logger
from gsuid_core.models import Event
from gsuid_core.sv import SV

from .get_help import ICON, get_help

sv_csgo_help = SV("cs帮助")


@sv_csgo_help.on_fullmatch("帮助")
async def send_help_img(bot: Bot, ev: Event) -> None:
    logger.debug("开始执行[cs帮助]")
    im = await get_help()
    await bot.send(im)


with Image.open(ICON) as _raw_icon:
    _HELP_ICON = _raw_icon.convert("RGBA")

register_help("CS2UID", "cs帮助", _HELP_ICON)
