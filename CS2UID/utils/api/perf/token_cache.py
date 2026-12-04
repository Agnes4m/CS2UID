"""Token缓存管理 - 避免每次请求都查数据库"""

import random
import time
from collections import OrderedDict
from dataclasses import dataclass
from typing import TypedDict

from gsuid_core.logger import logger

from ...database.models import (
    PLATFORM_5E,
    PLATFORM_PF,
    CredentialCandidate,
    CS2User,
)


@dataclass
class CachedToken:
    """缓存的Token对象"""

    uid: str
    token: str
    platform: str  # 'pf' or '5e'
    expires_at: float  # 过期时间戳
    is_valid: bool = True

    def is_expired(self) -> bool:
        """检查是否过期"""
        return time.time() > self.expires_at


@dataclass
class CredentialSnapshot:
    """候选用户快照, 短 TTL 内复用, 避免每次请求都全表扫。"""

    candidates: list[CredentialCandidate]
    expires_at: float

    def is_expired(self) -> bool:
        """检查是否过期"""
        return time.time() > self.expires_at


class TokenCacheStats(TypedDict):
    """Token缓存统计"""

    total: int
    expired: int
    valid: int
    maxsize: int


class TokenManager:
    """
    Token管理器 - 内存缓存 + 数据库双层访问
    避免每次API请求都查数据库
    """

    # Token缓存 (LRU, 有上限)
    _cache: OrderedDict[str, CachedToken] = OrderedDict()

    # 候选用户快照 (短 TTL, 避免每次请求都全表扫)
    _snapshots: dict[str, CredentialSnapshot] = {}

    # 缓存配置
    CACHE_TTL = 3600  # 缓存有效期1小时
    TOKEN_EXPIRY_BUFFER = 300  # 提前5分钟过期
    MAXSIZE = 1000  # 缓存条目上限，超出按 LRU 淘汰
    SNAPSHOT_TTL = 60  # 候选快照有效期60秒

    @classmethod
    def _make_cache_key(cls, uid: str, platform: str) -> str:
        """生成缓存key"""
        return f"{platform}:{uid}"

    @classmethod
    def _evict_overflow(cls) -> None:
        """超出上限时按 LRU 淘汰最久未用的条目。"""
        while len(cls._cache) > cls.MAXSIZE:
            cls._cache.popitem(last=False)
            logger.debug("[CS2][TokenCache] LRU 淘汰一条缓存")

    @classmethod
    async def get_token(
        cls, uid: str, platform: str = PLATFORM_PF
    ) -> str | None:
        """
        获取有效token

        1. 先查内存缓存
        2. 缓存有效则直接返回
        3. 缓存失效或不存在则查数据库
        4. 查库后更新缓存
        """
        cache_key = cls._make_cache_key(uid, platform)

        # 1. 检查缓存
        if cache_key in cls._cache:
            cached = cls._cache[cache_key]
            if not cached.is_expired():
                cls._cache.move_to_end(cache_key)
                logger.debug(f"[CS2][TokenCache] 命中缓存 uid={uid[:4]}***")
                return cached.token

        # 2. 缓存未命中，查数据库
        logger.debug(
            f"[CS2][TokenCache] 缓存未命中，查数据库 uid={uid[:4]}***"
        )

        if platform == PLATFORM_PF:
            token = await CS2User.get_user_cookie_by_uid(uid)
        elif platform == PLATFORM_5E:
            token = await CS2User.get_user_stoken_by_uid(uid)
        else:
            token = None

        # 3. 更新缓存
        if token:
            cls._cache[cache_key] = CachedToken(
                uid=uid,
                token=token,
                platform=platform,
                expires_at=time.time() + cls.CACHE_TTL,
            )
            cls._cache.move_to_end(cache_key)
            cls._evict_overflow()
            logger.debug(f"[CS2][TokenCache] 已缓存 uid={uid[:4]}***")

        return token

    @classmethod
    async def _get_candidates(cls, platform: str) -> list[CredentialCandidate]:
        """取候选用户, 快照未过期时直接复用。"""
        snapshot = cls._snapshots.get(platform)
        if snapshot is not None and not snapshot.is_expired():
            return snapshot.candidates

        candidates = await CS2User.list_credential_candidates(platform)
        cls._snapshots[platform] = CredentialSnapshot(
            candidates=candidates,
            expires_at=time.time() + cls.SNAPSHOT_TTL,
        )
        logger.debug(
            f"[CS2][TokenCache] 刷新候选快照 platform={platform} "
            f"count={len(candidates)}"
        )
        return candidates

    @classmethod
    def _drop_candidate(
        cls, platform: str, candidate: CredentialCandidate
    ) -> None:
        """把失效候选从快照摘掉, 下次不再重复校验。"""
        snapshot = cls._snapshots.get(platform)
        if snapshot is None:
            return
        snapshot.candidates = [
            item
            for item in snapshot.candidates
            if not (
                item.user_id == candidate.user_id
                and item.bot_id == candidate.bot_id
            )
        ]

    @classmethod
    async def get_random_token(
        cls, platform: str = PLATFORM_PF
    ) -> list[str] | None:
        """
        随机取一个可用凭据

        逐个校验候选, 命中即返回; 全部无效时返回 None
        """
        candidates = await cls._get_candidates(platform)
        if not candidates:
            logger.warning("[CS2][TokenCache] 无可用凭据用户")
            return None

        order = list(candidates)
        random.shuffle(order)
        for candidate in order:
            if platform == PLATFORM_5E:
                token = await CS2User.get_user_stoken_by_user_id(
                    candidate.user_id, candidate.bot_id
                )
                if token is None:
                    cls._drop_candidate(platform, candidate)
                    continue
                return [candidate.user_id, token]

            if not candidate.uid:
                cls._drop_candidate(platform, candidate)
                continue

            token = await cls.get_token(candidate.uid, platform)
            if token is None:
                cls._drop_candidate(platform, candidate)
                continue

            return [candidate.uid, token]

        logger.warning("[CS2][TokenCache] 候选用户均无可用凭据")
        return None

    @classmethod
    def invalidate(cls, uid: str, platform: str = PLATFORM_PF) -> None:
        """使指定token缓存失效"""
        cache_key = cls._make_cache_key(uid, platform)
        if cache_key in cls._cache:
            del cls._cache[cache_key]
            logger.debug(
                f"[CS2][TokenCache] 已失效 uid={uid[:4]}*** platform={platform}"
            )

    @classmethod
    def invalidate_all(cls) -> None:
        """清空所有缓存"""
        count = len(cls._cache)
        cls._cache.clear()
        logger.info(f"[CS2][TokenCache] 已清空 {count} 条缓存")

    @classmethod
    def get_cache_stats(cls) -> TokenCacheStats:
        """获取缓存统计信息"""
        total = len(cls._cache)
        expired = sum(1 for t in cls._cache.values() if t.is_expired())
        return {
            "total": total,
            "expired": expired,
            "valid": total - expired,
            "maxsize": cls.MAXSIZE,
        }


# 全局实例
token_manager = TokenManager()
