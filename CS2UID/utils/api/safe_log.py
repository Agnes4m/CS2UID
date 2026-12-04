"""API 响应日志工具 — 自动脱敏 token/cookie 等敏感字段。"""

import hashlib
import json as _json

# 精确匹配这些字段名时脱敏, 不做子串匹配, 避免误伤 task/ask/skeleton 等正常字段。
_SENSITIVE_KEYS = frozenset(
    {
        "token",
        "accesstoken",
        "access_token",
        "refreshtoken",
        "refresh_token",
        "cookie",
        "authorization",
        "auth",
        "password",
        "passwd",
        "secret",
        "session",
        "sessionid",
        "phpsessid",
        "csrf",
        "jwt",
        "sk",
        "tk",
        "stoken",
        "pwasteamid",
    }
)

# 这些后缀同样视为凭据字段, 例如 userToken / accessSecret。
_SENSITIVE_SUFFIXES = ("token", "secret", "password")


def _is_sensitive_key(key: str) -> bool:
    """判断字段名是否敏感（大小写不敏感）。"""
    lowered = key.lower()
    if lowered in _SENSITIVE_KEYS:
        return True
    return lowered.endswith(_SENSITIVE_SUFFIXES)


def _redact(value: object) -> object:
    """递归把敏感字段的值替换成占位符。"""
    if isinstance(value, dict):
        out: dict[str, object] = {}
        for raw_key, item in value.items():
            key = str(raw_key)
            if _is_sensitive_key(key):
                out[key] = "***REDACTED***" if item else item
            else:
                out[key] = _redact(item)
        return out
    if isinstance(value, list):
        return [_redact(item) for item in value]
    return value


def _redact_plain_text(text: str) -> str:
    """纯文本响应体不回显原文, 只报告长度, 避免泄露 HTML 错误页里的凭据。"""
    return f"<non-json response: {len(text)} chars>"


def _truncate(text: str, max_len: int) -> str:
    """按长度截断, 超出部分标注已截断。"""
    if len(text) > max_len:
        return text[:max_len] + "...(truncated)"
    return text


def safe_log_response(resp_text: str, max_len: int = 500) -> str:
    """把响应体解析为 JSON 后脱敏；非 JSON 时不回显原文。"""
    try:
        data = _json.loads(resp_text)
    except (ValueError, TypeError):
        text = _redact_plain_text(resp_text)
    else:
        if isinstance(data, (dict, list)):
            text = safe_log_payload(data, max_len)
            return text
        text = _redact_plain_text(resp_text)

    return _truncate(text, max_len)


def safe_log_payload(payload: object, max_len: int = 500) -> str:
    """对已解析的对象脱敏, 避免为了打日志再解析一次响应体。"""
    text = _json.dumps(_redact(payload), ensure_ascii=False, default=str)
    return _truncate(text, max_len)


def token_fingerprint(token: str) -> str:
    """返回凭据的不可逆指纹，日志里用它代替明文。"""
    return hashlib.md5(token.encode()).hexdigest()[:8]
