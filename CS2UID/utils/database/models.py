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
