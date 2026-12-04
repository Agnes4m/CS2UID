"""API 响应日志工具 — 自动脱敏 token/cookie 等敏感字段。"""

import hashlib
import json as _json
import re

_SENSITIVE_KEYS = (
    "token",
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
)

# 非 JSON 响应体里的 key=value 形式凭据
_SECRET_PATTERN = re.compile(
    r"(?i)(token|cookie|authorization|secret|session|password|passwd|csrf|jwt)"
    r"\s*[=:]\s*[\"']?[\w\-.]+"
)


def _is_sensitive_key(key: str) -> bool:
    """判断字段名是否敏感（大小写不敏感）。"""
    lowered = key.lower()
    return any(sensitive in lowered for sensitive in _SENSITIVE_KEYS)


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
    """纯文本响应体：含敏感关键字时只回显长度，否则抹掉凭据片段。"""
    lowered = text.lower()
    if any(sensitive in lowered for sensitive in _SENSITIVE_KEYS):
        return f"<non-json response: {len(text)} chars>"
    return _SECRET_PATTERN.sub("***REDACTED***", text)


def safe_log_response(resp_text: str, max_len: int = 500) -> str:
    """把响应体解析为 JSON 后脱敏；非 JSON 时不回显原文。"""
    try:
        data = _json.loads(resp_text)
    except (ValueError, TypeError):
        text = _redact_plain_text(resp_text)
    else:
        if isinstance(data, (dict, list)):
            text = _json.dumps(_redact(data), ensure_ascii=False, default=str)
        else:
            text = _redact_plain_text(resp_text)

    if len(text) > max_len:
        text = text[:max_len] + "...(truncated)"
    return text


def token_fingerprint(token: str) -> str:
    """返回凭据的不可逆指纹，日志里用它代替明文。"""
    return hashlib.md5(token.encode()).hexdigest()[:8]
