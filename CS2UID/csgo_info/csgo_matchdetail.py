from pathlib import Path

from PIL import Image

from gsuid_core.logger import logger
from gsuid_core.pool import to_thread
from gsuid_core.utils.image.convert import convert_img

from ..utils.api.models import MatchTotal
from ..utils.csgo_api import pf_api
from ..utils.error_reply import get_error
from .utils import (
    ImageDownloadError,
    add_detail,
    load_background,
    paste_img,
    save_img,
    save_img_or_placeholder,
    simple_paste_img,
)

TEXTURE = Path(__file__).parent / "texture2d"


def _open_resized(path: Path, size: tuple[int, int]) -> Image.Image:
    """打开贴图并缩放(同步重活, 必须经 to_thread 调用)"""
    with Image.open(path) as img:
        img.load()
        return img.convert("RGBA").resize(size)


async def get_csgo_match_detail_img(match_id: str) -> str | bytes:
    detail = await pf_api.get_match_detail(match_id)
    if isinstance(detail, int):
        return get_error(detail)
    logger.debug(f"[CS2] 对局详情 match_id={match_id} 加载完成")

    try:
        return await draw_csgo_match_img(detail)
    except ImageDownloadError as e:
        logger.warning(f"[CS2] 对局详情贴图下载失败: {e}")
        return "图片下载失败，请稍后再试"


async def draw_csgo_match_img(detail: MatchTotal) -> bytes | str:
    """做图"""
    if not detail:
        return "数据已过期，请重新查询"
    base = detail["base"]
    players = detail["players"]
    img_bg = await load_background(Path(TEXTURE / "bg" / "5.jpg"))

    # 总分数部分
    # 750*480
    map_img = await save_img(base["mapUrl"], "map")
    if base["winTeam"] == 1:
        team1 = "green"
        team2 = "grey"
    else:
        team1 = "grey"
        team2 = "green"
    await paste_img(
        map_img, str(base["score1"]), size=70, site=(200, 150), color=team1
    )
    await paste_img(
        map_img, str(base["score2"]), size=70, site=(500, 150), color=team2
    )
    await paste_img(
        map_img,
        str(base["halfScore1"]),
        size=40,
        site=(350, 150),
        color="gold",
    )
    await paste_img(
        map_img,
        str(base["halfScore2"]),
        size=40,
        site=(400, 150),
        color="blue",
    )
    await paste_img(
        map_img,
        str(base["score1"] - base["halfScore1"]),
        size=40,
        site=(350, 180),
        color="blue",
    )
    await paste_img(
        map_img,
        str(base["score2"] - base["halfScore2"]),
        size=40,
        site=(400, 180),
        color="gold",
    )
    await simple_paste_img(map_img, "-", (375, 150), size=40)
    await simple_paste_img(map_img, "-", (375, 180), size=40)

    await simple_paste_img(map_img, "比赛地图", (50, 250), size=30)
    await simple_paste_img(map_img, base["map"], (50, 300), size=30)
    await simple_paste_img(map_img, "地图时长", (220, 250), size=30)
    await simple_paste_img(
        map_img, f"{base['duration']}分钟", (220, 300), size=30
    )
    await simple_paste_img(map_img, "结束时间", (390, 250), size=30)
    await simple_paste_img(
        map_img, str(base["endTime"][:10]).strip(), (390, 300), size=30
    )
    await simple_paste_img(
        map_img, str(base["endTime"][11:]).strip(), (390, 340), size=30
    )
    await simple_paste_img(map_img, "匹配方式", (560, 250), size=30)
    if base["greenMatch"]:
        await simple_paste_img(
            map_img, "天梯绿色对局", (560, 300), size=30, color="green"
        )
    else:
        await simple_paste_img(
            map_img, "天梯普通对局", (560, 300), size=30, color="blue"
        )
    img_bg.paste(map_img, (75, -100), mask=map_img)

    for index, player in enumerate(players):
        play_bg = await to_thread(_open_resized)(
            TEXTURE / "icon" / "main1.png", (700, 100)
        )
        avatar_img = await save_img_or_placeholder(
            player["avatar"], "avatar", (50, 50)
        )
        head = await to_thread(avatar_img.resize)((50, 50))
        play_bg.paste(head, (25, 25), mask=head)
        await simple_paste_img(play_bg, "昵称", (100, 20))
        await simple_paste_img(play_bg, player["nickName"][:8], (100, 60))
        await simple_paste_img(play_bg, "K/D/A", (280, 20))
        await simple_paste_img(
            play_bg,
            f"{player['kill']}/{player['death']}/{player['assist']}",
            (280, 60),
        )
        await simple_paste_img(play_bg, "首K/D", (380, 20))
        await simple_paste_img(
            play_bg,
            f"{player['entryKill']}/{player['entryDeath']}",
            (380, 60),
        )
        await simple_paste_img(play_bg, "爆头率", (470, 20))
        await simple_paste_img(
            play_bg, f"{player['headShotRatio']:.2f}%", (470, 60)
        )
        await simple_paste_img(play_bg, "WE", (550, 20))
        await simple_paste_img(play_bg, f"{player['we']:.2f}", (550, 60))
        await simple_paste_img(play_bg, "RT", (630, 20))
        await simple_paste_img(play_bg, f"{player['rating']:.2f}", (630, 60))

        ex_spwan = 100 if index >= 5 else 0
        img_bg.paste(
            play_bg, (100, 400 + index * 110 + ex_spwan), mask=play_bg
        )

    return await convert_img(await add_detail(img_bg))
