"""
CS2UID 查询缓存模块

提供 API 返回数据的缓存功能，减少重复 API 调用

注意: 本模块的同步文件 IO 函数请用 `await to_thread(fn)(...)` 调用
(AGENTS.md §4.2)，不要在协程里直接调用。
"""

import hashlib
import inspect
import json
import time
from collections import OrderedDict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from functools import wraps
from pathlib import Path
from typing import Generic, ParamSpec, TypedDict, TypeVar

from gsuid_core.logger import logger

T = TypeVar("T")
P = ParamSpec("P")

DEFAULT_MAXSIZE = 1000


@dataclass
class CacheEntry(Generic[T]):
    """缓存条目"""

    value: T
    created_at: float
    ttl: float  # 过期时间戳

    def is_expired(self) -> bool:
        return time.time() > self.ttl


class CacheStats(TypedDict):
    """缓存统计"""

    total: int
    expired: int
    valid: int
    maxsize: int


class CS2Cache(Generic[T]):
    """
    CS2 查询缓存管理器

    使用内存缓存，支持 TTL 过期机制与 LRU 淘汰上限
    """

    def __init__(self, maxsize: int = DEFAULT_MAXSIZE, default_ttl: int = 300):
        self._cache: OrderedDict[str, CacheEntry[T]] = OrderedDict()
        self._maxsize = maxsize
        self._default_ttl = default_ttl  # 默认 5 分钟

    def _make_key(
        self, platform: str, uid: str, method: str, **kwargs: object
    ) -> str:
        """
        生成缓存 key

        格式: {platform}:{uid}:{method}:{params_hash}
        """
        params_str = json.dumps(kwargs, sort_keys=True, default=str)
        params_hash = hashlib.md5(params_str.encode()).hexdigest()[:8]
        return f"{platform}:{uid}:{method}:{params_hash}"

    def get(
        self, platform: str, uid: str, method: str, **kwargs: object
    ) -> T | None:
        """获取缓存值"""
        key = self._make_key(platform, uid, method, **kwargs)
        if key not in self._cache:
            logger.debug(f"[CS2][Cache] 未命中: {key}")
            return None

        entry = self._cache[key]
        if entry.is_expired():
            logger.debug(f"[CS2][Cache] 已过期: {key}")
            del self._cache[key]
            return None

        self._cache.move_to_end(key)
        logger.debug(f"[CS2][Cache] 命中: {key}")
        return entry.value

    def set(
        self,
        platform: str,
        uid: str,
        method: str,
        value: T,
        ttl: int | None = None,
        **kwargs: object,
    ) -> None:
        """设置缓存值"""
        key = self._make_key(platform, uid, method, **kwargs)
        expire_ttl = ttl or self._default_ttl

        self.clear_expired()
        self._cache[key] = CacheEntry(
            value=value, created_at=time.time(), ttl=time.time() + expire_ttl
        )
        self._cache.move_to_end(key)
        self._evict_overflow()
        logger.debug(f"[CS2][Cache] 设置: {key} (TTL: {expire_ttl}s)")

    def _evict_overflow(self) -> None:
        """超出上限时按 LRU 淘汰最久未用的条目。"""
        while len(self._cache) > self._maxsize:
            evicted_key, _ = self._cache.popitem(last=False)
            logger.debug(f"[CS2][Cache] LRU 淘汰: {evicted_key}")

    def invalidate(
        self,
        platform: str,
        uid: str,
        method: str | None = None,
        **kwargs: object,
    ) -> None:
        """使缓存失效"""
        if method:
            key = self._make_key(platform, uid, method, **kwargs)
            if key in self._cache:
                del self._cache[key]
                logger.debug(f"[CS2][Cache] 失效: {key}")
            return

        # 删除该用户的所有缓存
        prefix = f"{platform}:{uid}:"
        keys_to_delete = [k for k in self._cache if k.startswith(prefix)]
        for k in keys_to_delete:
            del self._cache[k]
        logger.debug(f"[CS2][Cache] 失效 {len(keys_to_delete)} 条")

    def clear_expired(self) -> None:
        """清除所有过期缓存"""
        expired_keys = [k for k, v in self._cache.items() if v.is_expired()]
        for k in expired_keys:
            del self._cache[k]
        if expired_keys:
            logger.debug(f"[CS2][Cache] 清理 {len(expired_keys)} 条过期缓存")

    def get_stats(self) -> CacheStats:
        """获取缓存统计"""
        total = len(self._cache)
        expired = sum(1 for v in self._cache.values() if v.is_expired())
        return {
            "total": total,
            "expired": expired,
            "valid": total - expired,
            "maxsize": self._maxsize,
        }


# 全局缓存实例
cs2_cache = CS2Cache()


def _extract_uid(args: tuple[object, ...]) -> str:
    """从调用参数里取第二个位置参数作为缓存维度（约定为 uid）。"""
    if len(args) < 2:
        return ""
    uid = args[1]
    return uid if isinstance(uid, str) else str(uid)


def cached_query(
    platform: str, ttl: int = 300
) -> Callable[[Callable[P, Awaitable[T]]], Callable[P, Awaitable[T]]]:
    """
    API 查询缓存装饰器

    用于包装 API 方法，自动处理缓存逻辑

    Args:
        platform: 平台标识 ('pf' 或 '5e')
        ttl: 缓存过期时间（秒），默认 5 分钟

    Example:
        @cached_query('pf', ttl=300)
        async def get_userdetail(self, uid: str, season: str = ""):
            ...
    """

    def decorator(
        func: Callable[P, Awaitable[T]],
    ) -> Callable[P, Awaitable[T]]:
        if not inspect.iscoroutinefunction(func):
            raise TypeError("cached_query 只支持 async 函数")

        @wraps(func)
        async def wrapper(*args: P.args, **kwargs: P.kwargs) -> T:
            uid = _extract_uid(tuple(args))
            # 先检查缓存
            cached = cs2_cache.get(
                platform, uid, func.__name__, args=args, kwargs=kwargs
            )
            if cached is not None:
                return cached

            # 调用原函数
            result = await func(*args, **kwargs)

            # 缓存结果
            if result is not None and not isinstance(result, int):
                cs2_cache.set(
                    platform,
                    uid,
                    func.__name__,
                    result,
                    ttl,
                    args=args,
                    kwargs=kwargs,
                )

            return result

        return wrapper

    return decorator


def invalidate_user_cache(platform: str, uid: str) -> None:
    """
    使指定用户的缓存失效

    当用户数据更新时调用
    """
    cs2_cache.invalidate(platform, uid)


def load_json_cached(
    file_path: Path,
    platform: str,
    uid: str,
    method: str,
    ttl: int = 300,
) -> T | None:
    """优先从内存缓存读 JSON,缓存未命中时尝试从文件读。"""
    cached = cs2_cache.get(platform, uid, method)
    if cached is not None:
        return cached
    if not file_path.is_file():
        return None
    try:
        raw_text = file_path.read_text(encoding="utf-8")
    except OSError as e:
        logger.warning(f"[CS2][Cache] 读 JSON 失败: {e}")
        return None
    try:
        # JSON 载荷结构由上游决定，交给调用方收窄
        data: T = json.loads(raw_text)
    except json.JSONDecodeError as e:
        logger.warning(f"[CS2][Cache] 解析 JSON 失败: {e}")
        return None
    cs2_cache.set(platform, uid, method, data, ttl=ttl)
    return data


def save_json_cached(
    data: object,
    file_path: Path,
    platform: str,
    uid: str,
    method: str,
    ttl: int = 300,
) -> None:
    """同时写入文件和内存缓存。"""
    file_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        file_path.write_text(
            json.dumps(data, ensure_ascii=False, indent=4), encoding="utf-8"
        )
    except OSError as e:
        logger.warning(f"[CS2][Cache] 写 JSON 失败: {e}")
    cs2_cache.set(platform, uid, method, data, ttl=ttl)
