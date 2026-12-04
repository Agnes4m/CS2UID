"""utils/api/api.py 端点常量单元测试。"""

from CS2UID.utils.api import api

_ALL_ENDPOINTS = (
    api.UserInfoAPI,
    api.UserSeasonScoreAPI,
    api.DailyStatsAPI,
    api.UserDetailAPI,
    api.UserHomematchApi,
    api.UserHomeApi,
    api.UserSearchApi,
    api.MatchShareAPI,
    api.MatchDetailAPI,
    api.UserSteamPreview,
    api.CsgoFall,
    api.MatchTitelAPI,
    api.MatchAdvanceAPI,
    api.EventMatchListAPI,
    api.EventCardDetailAPI,
    api.EventVrsInvitesAPI,
    api.EventListAPI,
    api.EventMatchDetailAPI,
    api.EventPlayerAnalysisAPI,
    api.SearchAPI,
    api.HomeDetailAPI,
    api.HomePageAPI,
    api.HomeSeason,
    api.MyV2API,
    api.InventoryAPI,
    api.PlayerAdvancedAPI,
)


def test_required_endpoints_defined():
    """直接引用即证明端点存在。"""
    assert all(url for url in _ALL_ENDPOINTS)


def test_endpoints_use_https():
    assert all(url.startswith("https://") for url in _ALL_ENDPOINTS)


def test_pf_and_5e_hosts_separated():
    """完美域(wmpvp/pwesports)和 5E 域(5eplay)不能混淆。"""
    for url in (api.UserInfoAPI, api.UserDetailAPI):
        assert "wmpvp" in url or "pwesports" in url, f"PF 端点错了: {url}"

    for url in (
        api.SearchAPI,
        api.HomeDetailAPI,
        api.HomeSeason,
        api.MyV2API,
        api.InventoryAPI,
        api.PlayerAdvancedAPI,
    ):
        assert "5eplay" in url, f"5E 端点错了: {url}"
