"""CS2UID 数据库迁移。

框架的 trans_adapter 会在启动时逐条执行这里登记的 DDL，
已存在的列会抛 SQLAlchemyError 并被回滚跳过，不会中断启动。
"""

from gsuid_core.utils.database.startup import exec_list

# 列定义必须跨 SQLite / MySQL / PostgreSQL 通用：
# MySQL 不允许 TEXT 列带 DEFAULT，VARCHAR 可以。
MIGRATIONS: tuple[str, ...] = (
    "ALTER TABLE CS2Bind ADD COLUMN platform VARCHAR(32) DEFAULT 'pf'",
    "ALTER TABLE CS2Bind ADD COLUMN domain VARCHAR(255) DEFAULT ''",
)


def register_migrations() -> None:
    """把 CS2UID 的迁移语句登记到框架启动迁移队列。"""
    exec_list.extend(MIGRATIONS)
