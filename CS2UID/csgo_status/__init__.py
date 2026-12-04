from pathlib import Path

from PIL import Image

from gsuid_core.status.plugin_status import register_status

from ..utils.database.models import CS2Bind, CS2User

ICON = Path(__file__).parent.parent / "img" / "logo.png"


def get_ICON() -> Image.Image:
    """读插件图标，转成 RGBA 避免 PIL 一直持有文件句柄。"""
    with Image.open(ICON) as raw:
        return raw.convert("RGBA")


async def get_account_num() -> int:
    """已保存凭据的账号数量。"""
    cookies = await CS2User.get_all_cookie()
    return len(cookies)


async def get_user_num() -> int:
    """绑定了 UID 的去重用户数量。"""
    datas = await CS2Bind.get_all_data()
    all_uid: list[str] = []
    for data in datas:
        if data.uid:
            all_uid.extend(data.user_id.split("_"))
    return len(set(all_uid))


register_status(
    get_ICON(),
    "CS2UID",
    {
        "账户数量": get_account_num,
        "用户数量": get_user_num,
    },
)
