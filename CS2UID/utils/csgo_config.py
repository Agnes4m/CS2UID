from gsuid_core.data_store import get_res_path
from gsuid_core.utils.plugins_config.gs_config import StringConfig
from gsuid_core.utils.plugins_config.models import (
    GSC,
    GsIntConfig,
    GsStrConfig,
)

CONFIG_DEFAULT: dict[str, GSC] = {
    "EventPageSize": GsIntConfig(
        "赛事列表请求数量",
        "cs赛事指令每次请求的赛事数量 (默认10)",
        10,
    ),
    "DefaultLoginPlatform": GsStrConfig(
        "默认登录平台",
        "使用【登录】时默认的平台 完美/5e (默认完美)",
        "完美",
    ),
}

CONFIG_PATH = get_res_path("CS2UID") / "config.json"

majs_config = StringConfig("CS2UID", CONFIG_PATH, CONFIG_DEFAULT)

# 平台 tag: -1 全部, 41 pro, 12/0 天梯, 20 巅峰赛, 27 周末联赛, 14 自定义
DEFAULT_MATCH_TYPES: dict[str, int] = {
    "天梯": 12,
    "pro": 41,
    "巅峰": 20,
    "周末": 27,
    "自定义": 14,
}

_DEFAULT_EVENT_PAGE_SIZE = 10
_DEFAULT_LOGIN_PLATFORM = "完美"


def get_match_types() -> dict[str, int]:
    """返回当前生效的对局类型映射。"""
    return dict(DEFAULT_MATCH_TYPES)


def get_event_page_size() -> int:
    """赛事列表每次请求的条目数。"""
    item = majs_config.get_config("EventPageSize")
    if isinstance(item, GsIntConfig):
        return item.data
    return _DEFAULT_EVENT_PAGE_SIZE


def get_login_platform() -> str:
    """【登录】指令的默认平台。"""
    item = majs_config.get_config("DefaultLoginPlatform")
    if isinstance(item, GsStrConfig):
        return item.data
    return _DEFAULT_LOGIN_PLATFORM
