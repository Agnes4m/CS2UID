"""csgo_config 业务常量 + 数据库迁移单元测试。"""

from CS2UID.utils.csgo_config import (
    DEFAULT_MATCH_TYPES,
    get_event_page_size,
    get_login_platform,
    get_match_types,
)
from CS2UID.utils.database.migrations import MIGRATIONS


def test_default_match_types_contains_all_categories():
    for kw in ("天梯", "pro", "巅峰", "周末", "自定义"):
        assert kw in DEFAULT_MATCH_TYPES
        assert isinstance(DEFAULT_MATCH_TYPES[kw], int)


def test_get_match_types_returns_copy():
    """外部修改返回值不应影响默认映射。"""
    a = get_match_types()
    a["新类型"] = 99
    b = get_match_types()
    assert "新类型" not in b


def test_match_types_known_values():
    assert DEFAULT_MATCH_TYPES["天梯"] == 12
    assert DEFAULT_MATCH_TYPES["pro"] == 41
    assert DEFAULT_MATCH_TYPES["巅峰"] == 20
    assert DEFAULT_MATCH_TYPES["周末"] == 27
    assert DEFAULT_MATCH_TYPES["自定义"] == 14


def test_config_readers_return_typed_values():
    assert isinstance(get_event_page_size(), int)
    assert get_event_page_size() > 0
    assert isinstance(get_login_platform(), str)
    assert get_login_platform()


def test_migrations_are_cross_database_safe():
    """MySQL 不允许 TEXT 列带 DEFAULT, SQLite 会把双引号当标识符。"""
    assert MIGRATIONS
    for sql in MIGRATIONS:
        assert "TEXT DEFAULT" not in sql.upper()
        assert '"' not in sql
        assert sql.upper().startswith("ALTER TABLE CS2BIND ADD COLUMN")
