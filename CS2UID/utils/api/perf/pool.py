"""连接池实现 - 复用 HTTP 连接，减少 TCP 握手开销。"""

import asyncio
from collections.abc import Mapping
from importlib.util import find_spec
from typing import Literal

import httpx
from httpx import AsyncClient, Limits, Timeout

from gsuid_core.logger import logger
from gsuid_core.server import on_core_shutdown

QueryValue = str | int | float | bool

# httpx 只有装了 h2 才支持 HTTP/2, 缺包会在建客户端时抛 ImportError。
# Core 只声明裸 httpx, 所以这里按 h2 是否可用决定是否启用 HTTP/2。
_HTTP2_AVAILABLE = find_spec("h2") is not None


class ConnectionPool:
    """单例连接池，复用 httpx AsyncClient。"""

    MAX_KEEPALIVE_CONNECTIONS = 20  # 保持多少个长连接
    MAX_CONNECTIONS = 100  # 最大并发连接数
    KEEPALIVE_EXPIRY = 30.0  # 连接保持时间(秒)
    DEFAULT_TIMEOUT = 60.0  # 默认超时时间(秒)
    CONNECT_TIMEOUT = 10.0  # 建连超时(秒)
    SHUTDOWN_TIMEOUT = 5.0  # 关闭等待上限(秒)

    def __init__(self) -> None:
        self._client: AsyncClient | None = None
        self._limits = Limits(
            max_keepalive_connections=self.MAX_KEEPALIVE_CONNECTIONS,
            max_connections=self.MAX_CONNECTIONS,
            keepalive_expiry=self.KEEPALIVE_EXPIRY,
        )
        self._timeout = Timeout(
            self.DEFAULT_TIMEOUT, connect=self.CONNECT_TIMEOUT
        )
        logger.debug(
            f"[CS2][ConnectionPool] 初始化连接池 "
            f"(max_keepalive={self.MAX_KEEPALIVE_CONNECTIONS}, "
            f"max_connections={self.MAX_CONNECTIONS})"
        )

    async def get_client(self) -> AsyncClient:
        """获取或创建 AsyncClient 单例。"""
        if self._client is None or self._client.is_closed:
            self._client = AsyncClient(
                limits=self._limits,
                timeout=self._timeout,
                http2=_HTTP2_AVAILABLE,
            )
            logger.debug(
                f"[CS2][ConnectionPool] AsyncClient已创建 "
                f"(http2={_HTTP2_AVAILABLE})"
            )
        return self._client

    async def request(
        self,
        method: Literal["GET", "POST"],
        url: str,
        headers: dict[str, str] | None = None,
        params: Mapping[str, QueryValue] | None = None,
        json: Mapping[str, object] | None = None,
        data: Mapping[str, str] | None = None,
        timeout: float | None = None,
    ) -> httpx.Response:
        """用连接池发起一次请求。"""
        client = await self.get_client()
        request_timeout = Timeout(timeout) if timeout else self._timeout

        logger.debug(f"[CS2][ConnectionPool] {method} {url}")

        return await client.request(
            method,
            url,
            headers=headers,
            params=params,
            json=json,
            data=data,
            timeout=request_timeout,
        )

    async def close(self) -> None:
        """关闭连接池。"""
        if self._client is not None and not self._client.is_closed:
            await self._client.aclose()
            logger.info("[CS2][ConnectionPool] 连接池已关闭")
        self._client = None

    @property
    def is_closed(self) -> bool:
        """检查连接池是否已关闭。"""
        return self._client is None or self._client.is_closed


# 全局单例
_pool: ConnectionPool | None = None


def get_pool() -> ConnectionPool:
    """获取连接池单例。"""
    global _pool
    if _pool is None:
        _pool = ConnectionPool()
    return _pool


async def close_pool() -> None:
    """关闭连接池。"""
    global _pool
    if _pool is not None:
        await _pool.close()
        _pool = None


@on_core_shutdown
async def _shutdown_pool() -> None:
    """退出前关闭连接池，避免连接泄漏。"""
    try:
        await asyncio.wait_for(
            close_pool(), timeout=ConnectionPool.SHUTDOWN_TIMEOUT
        )
    except TimeoutError:
        logger.warning("[CS2][ConnectionPool] 关闭超时，已跳过")
