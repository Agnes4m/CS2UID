from dataclasses import dataclass

from sqlalchemy import func
from sqlalchemy.engine import CursorResult
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import Field, and_, col, select, update

from gsuid_core.utils.database.base_models import (
    Bind,
    User,
    with_read_session,
    with_session,
)
from gsuid_core.webconsole.mount_app import GsAdminModel, PageSchema, site

from .migrations import register_migrations

register_migrations()

PLATFORM_PF = "pf"
PLATFORM_5E = "5e"


@dataclass
class CredentialCandidate:
    """持有该平台有效凭据的用户候选。"""

    user_id: str
    bot_id: str
    uid: str


class CS2Bind(Bind, table=True):
    __table_args__ = {"extend_existing": True}

    uid: str | None = Field(default=None, title="CS2UID")
    platform: str = Field(default="pf", title="平台")
    domain: str = Field(default="", title="5e域名")

    @classmethod
    @with_session
    async def switch_paltform(
        cls,
        session: AsyncSession,
        user_id: str,
        bot_id: str,
        platform: str,
    ) -> int:
        """切换用户绑定的平台，返回被更新的行数。"""
        stmt = update(cls).where(
            and_(col(cls.user_id) == user_id, col(cls.bot_id) == bot_id)
        )
        result = await session.execute(stmt.values(platform=platform))
        return result.rowcount if isinstance(result, CursorResult) else 0

    @classmethod
    @with_read_session
    async def get_platform(
        cls,
        session: AsyncSession,
        user_id: str,
    ) -> str | None:
        """查询用户绑定的平台，未绑定时返回 None。"""
        result = await session.execute(
            select(cls).where(col(cls.user_id) == user_id)
        )
        row = result.scalars().first()
        return row.platform if row is not None else None

    @classmethod
    @with_read_session
    async def get_domain(
        cls,
        session: AsyncSession,
        user_id: str,
    ) -> str | None:
        """查询用户绑定的 5e 域名，未绑定时返回 None。"""
        result = await session.execute(
            select(cls).where(col(cls.user_id) == user_id)
        )
        row = result.scalars().first()
        return row.domain if row is not None else None


class CS2User(User, table=True):
    __table_args__ = {"extend_existing": True}

    uid: str | None = Field(default=None, title="CS2UID")

    @classmethod
    @with_read_session
    async def list_credential_candidates(
        cls,
        session: AsyncSession,
        platform: str,
        limit: int = 200,
    ) -> list[CredentialCandidate]:
        """列出持有该平台有效凭据的用户候选，随机取样。"""
        if platform == PLATFORM_PF:
            stmt = select(cls.user_id, cls.bot_id, cls.uid).where(
                col(cls.status).is_(None),
                col(cls.cookie).is_not(None),
                col(cls.cookie) != "",
                col(cls.uid).is_not(None),
                col(cls.uid) != "",
            )
        elif platform == PLATFORM_5E:
            stmt = select(cls.user_id, cls.bot_id, cls.uid).where(
                col(cls.status).is_(None),
                col(cls.stoken).is_not(None),
                col(cls.stoken) != "",
            )
        else:
            return []

        stmt = stmt.order_by(func.random()).limit(limit)
        rows = (await session.execute(stmt)).all()
        candidates: list[CredentialCandidate] = []
        for user_id, bot_id, uid in rows:
            candidates.append(
                CredentialCandidate(
                    user_id=user_id,
                    bot_id=bot_id,
                    uid=uid if uid is not None else "",
                )
            )
        return candidates

    @classmethod
    @with_session
    async def save_login_result(
        cls,
        session: AsyncSession,
        user_id: str,
        bot_id: str,
        platform: str,
        uid: str = "",
        cookie: str = "",
        stoken: str = "",
        group_id: str | None = None,
        domain: str = "",
    ) -> int:
        """凭据与绑定在同一事务写入，任一步失败整体回滚。"""
        if platform == PLATFORM_PF:
            await cls.insert_data(user_id, bot_id, cookie=cookie, uid=uid)
            await CS2Bind.insert_uid(
                user_id, bot_id, uid, group_id, is_digit=False
            )
        elif platform == PLATFORM_5E:
            if await cls.data_exist(user_id=user_id, bot_id=bot_id):
                await cls.update_data(user_id, bot_id, stoken=stoken)
            else:
                await cls.insert_data(
                    user_id, bot_id, stoken=stoken, cookie=""
                )
            # 5E 绑定的 domain 带平台前缀, 与完美世界的 steam_id 区分
            await CS2Bind.insert_data(user_id, bot_id, domain=f"5e{domain}")
        else:
            raise ValueError(f"未知登录平台: {platform}")
        return 0


@site.register_admin
class CS2Bindadmin(GsAdminModel):
    pk_name = "id"
    page_schema = PageSchema(
        label="CS2绑定管理",
        icon="fa fa-users",
    )

    # 配置管理模型
    model = CS2Bind


@site.register_admin
class CS2Useradmin(GsAdminModel):
    pk_name = "id"
    page_schema = PageSchema(
        label="CS2用户管理",
        icon="fa fa-users",
    )

    # 配置管理模型
    model = CS2User
