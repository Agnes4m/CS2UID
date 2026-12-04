import asyncio
import os
import time
from functools import cache
from io import BytesIO
from pathlib import Path

import httpx
from PIL import Image, ImageDraw, ImageFont, UnidentifiedImageError

from gsuid_core.data_store import get_res_path
from gsuid_core.logger import logger
from gsuid_core.pool import to_thread
from gsuid_core.server import on_core_shutdown
from gsuid_core.utils.fonts.fonts import core_font
from gsuid_core.utils.image.image_tools import (
    draw_pic_with_ring,
    draw_text_by_line,
)
from gsuid_core.utils.image.utils import download_pic_to_image

ICON_PATH = Path(__file__).parent / "texture2d/icon"

_HTTP_TIMEOUT = httpx.Timeout(30.0)
_LOCK_STALE_SECONDS = 30.0
_LOCK_POLL_SECONDS = 0.1
_RETRY_TIMES = 3
_PLACEHOLDER_SIZE = (200, 600)

# 图片下载并发上限: 同一 CDN 单 IP 并发过高会触发 429/403, 限流后整条指令失败。
_MAX_IMAGE_CONCURRENCY = 6

# 按事件循环缓存的信号量与客户端, 保证同一进程内所有查询共用一份限流与连接池。
_image_semaphores: dict[asyncio.AbstractEventLoop, asyncio.Semaphore] = {}
_image_clients: dict[asyncio.AbstractEventLoop, httpx.AsyncClient] = {}


class ImageDownloadError(RuntimeError):
    """图片下载失败"""


@cache
def _get_font(size: int) -> ImageFont.FreeTypeFont:
    """带缓存的字体, 框架 core_font 每次调用都会重新读取字体文件。"""
    return core_font(size)


def fit_text(text: str, font: ImageFont.FreeTypeFont, max_width: int) -> str:
    """超宽文本按省略号截断, 避免溢出底图"""
    if font.getlength(text) <= max_width:
        return text
    clipped = text
    while len(clipped) > 1:
        clipped = clipped[:-1]
        if font.getlength(f"{clipped}…") <= max_width:
            return f"{clipped}…"
    return text[:1]


def format_ratio(value: float) -> str:
    """0-1 的比率统一格式化成百分比"""
    return f"{value * 100:.1f}%"


def _image_semaphore() -> asyncio.Semaphore:
    """取当前事件循环的图片下载信号量, 同一进程共用一份限流。"""
    loop = asyncio.get_running_loop()
    semaphore = _image_semaphores.get(loop)
    if semaphore is None:
        semaphore = asyncio.Semaphore(_MAX_IMAGE_CONCURRENCY)
        _image_semaphores[loop] = semaphore
    return semaphore


def _image_client() -> httpx.AsyncClient:
    """取当前事件循环的共享图片客户端, 复用 TLS 连接。"""
    loop = asyncio.get_running_loop()
    client = _image_clients.get(loop)
    if client is None:
        client = httpx.AsyncClient(
            timeout=_HTTP_TIMEOUT,
            limits=httpx.Limits(
                max_connections=_MAX_IMAGE_CONCURRENCY,
                max_keepalive_connections=_MAX_IMAGE_CONCURRENCY,
            ),
        )
        _image_clients[loop] = client
    return client


@on_core_shutdown
async def _close_image_clients() -> None:
    """退出前关闭共享图片客户端, 避免连接泄漏。"""
    for client in list(_image_clients.values()):
        await client.aclose()
    _image_clients.clear()
    _image_semaphores.clear()


def mask_steam_id(steam_id: str) -> str:
    """SteamID 掩码, 避免日志与用户可见文案泄露完整 ID"""
    return f"{steam_id[:4]}********{steam_id[12:]}"


def _open_rgba(path: Path) -> Image.Image:
    """打开本地图片并转换为 RGBA"""
    with Image.open(path) as img:
        img.load()
        return img.convert("RGBA")


def _save_rgba(img: Image.Image, path: Path) -> Image.Image:
    """落盘并返回 RGBA 副本"""
    img.save(path)
    if img.mode != "RGBA":
        img = img.convert("RGBA")
    return img


def resize_lanczos(img: Image.Image, size: tuple[int, int]) -> Image.Image:
    """缩小图标必须用 LANCZOS, 默认重采样会把小图标糊掉"""
    return img.resize(size, Image.Resampling.LANCZOS, reducing_gap=3.0)


def _apply_transparent(img: Image.Image, alpha_percent: float) -> Image.Image:
    """叠加半透明白色遮罩"""
    transparent_img = Image.new(
        "RGBA", img.size, (255, 255, 255, int(255 * alpha_percent))
    )
    img.paste(transparent_img, None, transparent_img)
    return img


def _break_stale_lock(lock_path: Path) -> None:
    """回收超时未更新的锁, mtime 未超时的锁保持不动"""
    try:
        if time.time() - lock_path.stat().st_mtime <= _LOCK_STALE_SECONDS:
            return
        lock_path.unlink()
    except OSError as e:
        logger.debug(f"[CS2] 回收陈旧锁失败: {e}")


async def _acquire_lock(lock_path: Path) -> None:
    """原子抢锁, 抢不到时轮询等待, 陈旧锁会被自动回收"""
    while True:
        try:
            fd = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            _break_stale_lock(lock_path)
            await asyncio.sleep(_LOCK_POLL_SECONDS)
            continue
        os.close(fd)
        return


async def _download_with_headers(img_url: str) -> Image.Image:
    """带防盗链请求头下载 wmpvp CDN 图片"""
    headers = {
        "Referer": "https://www.wmpvp.com/",
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; WOW64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "perfectworldarena/1.0.24060811 "
            "Chrome/80.0.3987.163 "
            "Electron/8.5.5 "
            "Safari/537.36"
        ),
    }
    client = _image_client()
    resp = await client.get(url=img_url, headers=headers)
    resp.raise_for_status()
    return Image.open(BytesIO(resp.content))


async def _download_img(img_url: str) -> Image.Image | None:
    """下载图片, 与 save_img 使用相同的 CDN 防盗链策略。"""
    async with _image_semaphore():
        if "wmpvp.com" in img_url:
            return await _download_with_headers(img_url)
        return await download_pic_to_image(img_url)


async def _download_to_disk(img_url: str, img_path: Path) -> Image.Image:
    """下载图片并落盘, 连续失败抛出 ImageDownloadError"""
    last_error: Exception | None = None
    for attempt in range(1, _RETRY_TIMES + 1):
        try:
            img = await _download_img(img_url)
            if img is None:
                raise ImageDownloadError(f"图片内容为空: {img_url}")
            return await to_thread(_save_rgba)(img, img_path)
        except (httpx.HTTPError, OSError, ImageDownloadError) as e:
            last_error = e
            logger.warning(f"[CS2] 图片下载失败, 第 {attempt} 次: {e}")
            img_path.unlink(missing_ok=True)
    raise ImageDownloadError(f"图片下载失败: {img_url}") from last_error


async def save_img(
    img_url: str, img_type: str, size: tuple[int, int] | None = None
) -> Image.Image:
    """下载图片并缓存到本地"""
    img_path = get_res_path("CS2UID") / img_type / img_url.split("/")[-1]
    lock_path = img_path.parent / (img_path.stem + ".lock")
    img_path.parent.mkdir(parents=True, exist_ok=True)

    if img_path.is_file():
        map_img = await to_thread(_open_rgba)(img_path)
    else:
        await _acquire_lock(lock_path)
        try:
            if img_path.is_file():
                map_img = await to_thread(_open_rgba)(img_path)
            else:
                map_img = await _download_to_disk(img_url, img_path)
        finally:
            lock_path.unlink(missing_ok=True)

    if size:
        map_img = await to_thread(resize_lanczos)(map_img, size)
    return map_img


async def save_img_or_placeholder(
    img_url: str, img_type: str, size: tuple[int, int] | None = None
) -> Image.Image:
    """下载图片并缓存, 失败时返回占位图, 避免一张图失败让整张卡片作废。"""
    try:
        return await save_img(img_url, img_type, size)
    except ImageDownloadError as e:
        logger.warning(f"[CS2] 图片下载失败, 使用占位图: {img_url} ({e})")
        return Image.new("RGBA", size or (50, 50), (60, 60, 60, 255))


async def save_img_or_none(img_url: str, img_type: str) -> Image.Image | None:
    """下载图片并缓存, 失败时返回 None, 由调用方决定跳过还是画占位。"""
    try:
        return await save_img(img_url, img_type)
    except ImageDownloadError as e:
        logger.warning(f"[CS2] 图片下载失败, 已跳过: {img_url} ({e})")
        return None


async def batch_download_images(
    url_list: list[tuple[str, str]],
) -> dict[str, Image.Image]:
    unique_urls: dict[str, str] = {}
    for url, typ in url_list:
        if url not in unique_urls:
            unique_urls[url] = typ

    async def download_one(
        img_url: str, img_type: str
    ) -> tuple[str, Image.Image]:
        img_path = get_res_path("CS2UID") / img_type / img_url.split("/")[-1]

        if img_path.is_file():
            try:
                img = await to_thread(_open_rgba)(img_path)
            except (UnidentifiedImageError, OSError) as e:
                logger.warning(f"[CS2] 本地图片损坏, 重新下载: {e}")
                img_path.unlink(missing_ok=True)
            else:
                return img_url, img

        for attempt in range(1, _RETRY_TIMES + 1):
            try:
                img_path.parent.mkdir(parents=True, exist_ok=True)
                img = await _download_img(img_url)
                if img is None:
                    raise ImageDownloadError(f"图片内容为空: {img_url}")
                return img_url, await to_thread(_save_rgba)(img, img_path)
            except (httpx.HTTPError, OSError, ImageDownloadError) as e:
                logger.warning(f"[CS2] 图片下载失败, 第 {attempt} 次: {e}")
                img_path.unlink(missing_ok=True)

        logger.warning(f"[CS2] 图片下载失败, 使用占位图: {img_url}")
        return img_url, Image.new("RGBA", _PLACEHOLDER_SIZE, (0, 0, 0, 255))

    results = await asyncio.gather(
        *[download_one(url, typ) for url, typ in unique_urls.items()],
        return_exceptions=True,
    )
    output: dict[str, Image.Image] = {}
    for (url, _img_type), result in zip(
        unique_urls.items(), results, strict=True
    ):
        if isinstance(result, BaseException):
            logger.warning(f"[CS2] 图片下载异常, 使用占位图: {url} ({result})")
            output[url] = Image.new("RGBA", _PLACEHOLDER_SIZE, (0, 0, 0, 255))
        else:
            output[result[0]] = result[1]
    return output


async def paste_img(
    img: Image.Image,
    msg: str,
    size: int,
    site: tuple[int, int] = (0, 0),
    is_mid: bool = False,
    fonts: str | None = None,
    long: tuple[int, int] = (0, 900),
    color: tuple[int, int, int, int] | str = (0, 0, 0, 255),
    is_white: bool = True,
) -> None:
    """贴文字"""
    # 字体
    font = _get_font(size)

    # 行数
    aa, ab, ba, bb = font.getbbox(msg)
    site_x = round((long[1] - long[0] - ba + aa) / 2) if is_mid else site[0]
    s = 160 if is_white else 0
    # 绘制白色矩形遮罩
    rect_color = (255, 255, 255, 128)
    site_white = (
        site_x + aa - 5,
        site[1] + ab,
        site_x + ba + 5,
        site[1] + bb + 7,
    )
    mask = Image.new(
        "RGBA", (int(ba - aa + 5), int(bb - ab + 5)), (255, 255, 255, s)
    )
    draw_mask = ImageDraw.Draw(mask)
    draw_mask.rectangle(site_white, fill=rect_color)

    draw_mask.text(xy=(0, 0), text=msg, font=font, fill=color)
    img.paste(mask, site, mask)


async def simple_paste_img(
    img: Image.Image,
    msg: str,
    site: tuple[int, int],
    size: int = 20,
    fonts: str | None = None,
    color: tuple[int, int, int, int] | str = (0, 0, 0, 255),
    max_length: int = 1000,
    center: bool = False,
    line_space: float | None = None,
) -> None:
    """无白框贴文字"""
    font = _get_font(size)
    # 只用 draw_text_by_line 画一次, 它本身就能画单行, 避免重复光栅化。
    draw_text_by_line(
        img=img,
        pos=site,
        text=msg,
        font=font,
        fill=color,
        max_length=max_length,
        center=center,
        line_space=line_space,
    )


async def assign_rank(
    rank_score: int, is_rank: bool = True
) -> tuple[str, float]:
    if not is_rank:
        return "未定级", 0

    if rank_score <= 1000:
        return "D", rank_score / 1000
    elif rank_score <= 1150:
        return "C", (rank_score - 1001) / 150
    elif rank_score <= 1300:
        return "C+", (rank_score - 1151) / 150
    elif rank_score <= 1450:
        return "金C+", (rank_score - 1301) / 150
    elif rank_score <= 1600:
        return "B-", (rank_score - 1451) / 150
    elif rank_score <= 1750:
        return "B", (rank_score - 1601) / 150
    elif rank_score <= 1900:
        return "B+", (rank_score - 1751) / 150
    elif rank_score <= 2050:
        return "A-", (rank_score - 1901) / 150
    elif rank_score <= 2200:
        return "A", (rank_score - 2051) / 150
    elif rank_score <= 2400:
        return "A+", (rank_score - 2201) / 150
    else:
        return "S", (rank_score - 2401) / 200


def resize_image_to_percentage(
    img: Image.Image, percentage: float
) -> Image.Image:
    """图片缩放(同步重活, 请在 to_thread 内调用)"""
    width, height = img.size
    new_width = int(width * percentage / 100)
    new_height = int(height * percentage / 100)
    out_img = Image.new(
        "RGBA", (new_width, new_height), color=(255, 255, 255, 255)
    )
    pic_new = resize_lanczos(img, (new_width, new_height))
    out_img.paste(pic_new)
    return out_img


async def add_detail(img: Image.Image) -> Image.Image:
    Create = "Create by GsCore"
    Power = "Powered by CS2UID"
    Design = "Design by Agnes Digital"
    Data = "Data by Perfect World"
    await paste_img(
        img,
        f"{Create} & {Power} & {Design} & {Data}",
        20,
        (0, 1970),
    )
    return img


async def load_background(
    bg_img_path: Path | Image.Image, alpha_percent: float = 0.5
) -> Image.Image:
    """加载背景图
    透明一半"""
    if isinstance(bg_img_path, Path):
        first_img = await to_thread(_open_rgba)(bg_img_path)
    else:
        first_img = bg_img_path
    return await to_thread(_apply_transparent)(first_img, alpha_percent)


async def make_head_img(uid: str, name: str, avatar: str) -> Image.Image:
    """制作图片标题部分
    大小像素900*500
    """
    head_bg = await to_thread(_open_rgba)(ICON_PATH / "header.png")
    head_img = Image.new("RGBA", head_bg.size, (0, 0, 0, 0))
    head_img.paste(head_bg, (0, 100))

    # 写字
    await simple_paste_img(head_img, name, (35, 130), size=40, fonts="head")
    await simple_paste_img(head_img, uid, (20, 205), size=35, fonts="head")

    head = await save_img(avatar, "map")
    round_head = await to_thread(draw_pic_with_ring)(head, 200)
    head_img.paste(round_head, (620, 70), round_head)

    return head_img


async def rank_to_color(
    rank: str, green: str = "A", blue: str = "B", red: str = "C"
) -> str:
    if rank.upper() == green:
        return "green"
    if rank.upper() == blue:
        return "blue"
    if rank.upper() == red:
        return "red"
    return "black"


async def score_to_color(
    rank: float, green: float, blue: float, red: float = 0
) -> str:
    if rank == green:
        return "green"
    if rank == blue:
        return "blue"
    if rank == red:
        return "red"
    return "black"
