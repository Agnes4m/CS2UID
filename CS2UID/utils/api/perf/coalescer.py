"""请求去重 - 防止并发重复请求。"""

import asyncio
import hashlib
import time
from collections import OrderedDict
from collections.abc import Awaitable, Callable
from typing import Final

from gsuid_core.logger import logger

# 命中缓存的哨兵, 用来区分"没有缓存"和"缓存值恰好是 None"。
_MISSING: Final = object()

# 合并结果的保留时间(秒)与条目上限, 结果只做短期缓存避免上游数据被缓存成旧值。
DEFAULT_TTL = 60.0
DEFAULT_MAXSIZE = 256


class RequestCoalescer:
    """
    并发请求合并器

    多个请求同时发起且目标相同时只执行一次实际网络请求,
    其他请求等待该请求完成并共享结果。

    场景：10 个用户同时查询同一玩家的信息, 只会发起 1 次网络请求。

    合并结果只保留 DEFAULT_TTL 秒, 并且最多缓存 DEFAULT_MAXSIZE 条,
    避免把上游数据长期缓存成旧值, 也避免无限增长。
    """

    def __init__(
        self,
        ttl: float = DEFAULT_TTL,
        maxsize: int = DEFAULT_MAXSIZE,
    ) -> None:
        self._ttl = ttl
        self._maxsize = maxsize
        self._results: OrderedDict[str, tuple[object, float]] = OrderedDict()
        self._pending: dict[str, asyncio.Future[object]] = {}
        self._lock = asyncio.Lock()

    def _make_key(self, *args: object, **kwargs: object) -> str:
        """生成请求唯一标识, 用于判断是否是相同请求。"""
        key_parts = [str(arg) for arg in args]
        key_parts.extend(f"{k}={v}" for k, v in sorted(kwargs.items()))
        key_str = "|".join(key_parts)
        return hashlib.md5(key_str.encode()).hexdigest()

    def _read_result(self, key: str) -> object:
        """读短期缓存, 过期或不存在时返回 _MISSING。"""
        item = self._results.get(key)
        if item is None:
            return _MISSING
        value, expires_at = item
        if time.monotonic() > expires_at:
            del self._results[key]
            return _MISSING
        self._results.move_to_end(key)
        return value

    def _write_result(self, key: str, value: object) -> None:
        """写短期缓存, 满了按 LRU 淘汰最旧的一条。"""
        self._results.pop(key, None)
        while len(self._results) >= self._maxsize:
            self._results.popitem(last=False)
        self._results[key] = (value, time.monotonic() + self._ttl)

    async def get(
        self,
        key: str,
        coro: Callable[[], Awaitable[object]],
    ) -> object:
        """
        获取结果，如果已有相同请求在执行中则等待

        Args:
            key: 请求唯一标识
            coro: 实际执行请求的协程函数

        Returns:
            请求结果
        """
        async with self._lock:
            cached = self._read_result(key)
            if cached is not _MISSING:
                return cached
            existing = self._pending.get(key)
            if existing is not None:
                future = existing
                owner = False
            else:
                future = asyncio.ensure_future(coro())
                self._pending[key] = future
                owner = True

        # 锁外等待, 不同 key 的请求才能并发, 相同 key 才会被合并
        if not owner:
            logger.debug(f"[CS2][Coalescer] 请求合并，等待中: {key[:8]}...")
            return await future

        logger.debug(f"[CS2][Coalescer] 新建请求: {key[:8]}...")
        try:
            result = await future
        except BaseException:
            future.cancel()
            raise
        finally:
            async with self._lock:
                self._pending.pop(key, None)

        # 错误码(int)不进缓存, 否则一次网络抖动会被缓存成整段时间的错误结果。
        if not isinstance(result, int):
            async with self._lock:
                self._write_result(key, result)
        return result

    async def request(
        self,
        coro: Callable[[], Awaitable[object]],
        *args: object,
        **kwargs: object,
    ) -> object:
        """
        便捷方法，自动生成key并执行

        Args:
            coro: 实际执行请求的协程函数
            *args, **kwargs: 用于生成key的参数

        Returns:
            请求结果
        """
        key = self._make_key(*args, **kwargs)
        return await self.get(key, coro)

    def get_cached(self, key: str) -> object | None:
        """直接获取已缓存的结果（不等待）"""
        value = self._read_result(key)
        if value is _MISSING:
            return None
        return value

    def clear_cache(self, key: str | None = None) -> None:
        """清除缓存结果"""
        if key is None:
            self._results.clear()
        else:
            self._results.pop(key, None)

    def get_stats(self) -> dict[str, int]:
        """获取统计信息"""
        return {
            "pending_count": len(self._pending),
            "cached_count": len(self._results),
        }


# 全局实例
_coalescer: RequestCoalescer | None = None


def get_coalescer() -> RequestCoalescer:
    """获取请求合并器单例"""
    global _coalescer
    if _coalescer is None:
        _coalescer = RequestCoalescer()
    return _coalescer
