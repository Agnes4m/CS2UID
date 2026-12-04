"""safe_log.py 单元测试。"""

from CS2UID.utils.api.safe_log import (
    safe_log_payload,
    safe_log_response,
    token_fingerprint,
)


def test_redact_token_top_level():
    raw = '{"access_token": "abcd1234", "name": "alice"}'
    out = safe_log_response(raw)
    assert "abcd1234" not in out
    assert "REDACTED" in out
    assert "alice" in out


def test_redact_token_nested():
    raw = '{"result": {"data": {"accessToken": "secret-XYZ"}}}'
    out = safe_log_response(raw)
    assert "secret-XYZ" not in out
    assert "REDACTED" in out


def test_redact_in_list():
    raw = '{"items": [{"token": "t1"}, {"token": "t2"}]}'
    out = safe_log_response(raw)
    assert "t1" not in out
    assert "t2" not in out


def test_redact_authorization_header():
    raw = '{"headers": {"Authorization": "Bearer abc.def.ghi"}}'
    out = safe_log_response(raw)
    assert "abc.def.ghi" not in out
    assert "REDACTED" in out


def test_passthrough_non_sensitive():
    raw = '{"steamId": "76561198", "level": 42}'
    out = safe_log_response(raw)
    assert "76561198" in out
    assert "42" in out


def test_invalid_json_not_echoed():
    """非 JSON 响应体不回显原文, 只报告长度。"""
    raw = "<html>not json</html>"
    out = safe_log_response(raw)
    assert "not json" not in out
    assert "21 chars" in out


def test_truncation():
    raw = '{"data": "' + ("x" * 1000) + '"}'
    out = safe_log_response(raw, max_len=100)
    assert len(out) <= 120
    assert "truncated" in out


def test_empty_value_preserved():
    raw = '{"token": ""}'
    out = safe_log_response(raw)
    assert '"token": ""' in out


def test_plain_field_not_masked():
    """子串匹配会误伤 task/ask 之类正常字段, 这里确保不被误脱敏。"""
    raw = '{"task": "abc", "skeleton": "def", "ask": "ghi"}'
    out = safe_log_response(raw)
    assert "abc" in out
    assert "def" in out
    assert "ghi" in out


def test_user_token_suffix_masked():
    raw = '{"userToken": "leak-me"}'
    out = safe_log_response(raw)
    assert "leak-me" not in out
    assert "REDACTED" in out


def test_safe_log_payload_on_parsed_object():
    """已解析对象直接脱敏, 不再二次解析。"""
    payload = {"data": {"accessToken": "abc"}, "name": "alice"}
    out = safe_log_payload(payload)
    assert "abc" not in out
    assert "alice" in out


def test_token_fingerprint_is_stable_and_short():
    fp = token_fingerprint("super-secret-token")
    assert len(fp) == 8
    assert fp == token_fingerprint("super-secret-token")
    assert "super-secret-token" not in fp
