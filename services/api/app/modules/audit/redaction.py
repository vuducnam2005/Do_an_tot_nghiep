"""Deterministic secret, DSN, bearer token, IP, and PII redaction utilities (AUDIT-67)."""

from __future__ import annotations

import json
import re
from typing import Any

_BEARER_RE = re.compile(r"(Bearer\s+)[A-Za-z0-9._~+/=-]{8,}", re.IGNORECASE)
_DSN_RE = re.compile(
    r"(postgres(?:ql)?(?:\+[a-z0-9_]+)?://[^:\s/]+:)([^@\s/]+)(@)",
    re.IGNORECASE,
)
_API_KEY_RE = re.compile(
    r"(AIzaSy[0-9A-Za-z_-]{12,}|sk-[A-Za-z0-9_-]{12,}|rdai_live_[0-9a-f]{12,}|ses_[0-9a-f]{16,})"
)
_PEM_RE = re.compile(
    r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY-----",
    re.IGNORECASE,
)
_EMAIL_RE = re.compile(r"\b([A-Za-z0-9._%+-]{1,32})@([A-Za-z0-9.-]+\.[A-Za-z]{2,})\b")
# Codes and amounts whose digits can read like a phone number. The audit is searched by them, so they stay whole.
# Dates start at 2020 and amounts never start with 0, so a local phone number cannot pass for either.
_NOT_A_PHONE = r"""
    (?<![A-Za-z0-9])(?:
        [a-z]{2,10}_[0-9a-f]{16,32}                      # cord_…, trf_…: ids made by the system
      | [0-9a-f]{32,64}                                  # checksums
      | [A-Z]{2,8}-(?:20)?[2-9]\d(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])-[0-9A-Z]{2,8}  # ONL-261223-12AB34
      | FT\d{10,16}                                      # bank transaction
      | C\d{12}[0-9A-F]{8}                               # VNPAY transaction
    )(?![A-Za-z0-9])
  | (?<![\d.,])[1-9][\d.,]*\d\s?(?:₫|(?:đ|VND|VNĐ)(?!\w))  # amounts
"""
_PHONE_RE = re.compile(rf"{_NOT_A_PHONE}|(?<!\d)(?P<phone>\+?\d[\d\s.-]{{7,13}}\d)(?!\d)", re.VERBOSE)
_AMOUNT_RE = re.compile(r"-?(?:0|[1-9]\d*)(?:\.\d+)?")

_SENSITIVE_FIELD_TOKENS = (
    "password",
    "passphrase",
    "token",
    "secret",
    "api_key",
    "apikey",
    "authorization",
    "cookie",
    "private_key",
    "database_url",
    "dsn",
    "phone",
    "email",
    "raw_credential",
    "backup_passphrase",
)


def mask_ip_address(raw_ip: str | None, *, mask_enabled: bool = True) -> str | None:
    """Mask the host portion of an IPv4 or IPv6 address while preserving coarse network context."""
    if not raw_ip:
        return None
    cleaned = raw_ip.strip()[:64]
    if not cleaned:
        return None
    if not mask_enabled:
        return cleaned
    if "." in cleaned:
        parts = cleaned.split(".")
        if len(parts) == 4:
            return f"{parts[0]}.{parts[1]}.{parts[2]}.xxx"
    if ":" in cleaned:
        prefix = cleaned.rsplit(":", 1)[0]
        return f"{prefix}:xxxx" if prefix else "::xxxx"
    return "masked"


def sanitize_audit_text(raw_text: str | None) -> tuple[str | None, bool]:
    """Redact secrets, tokens, DSN passwords, private keys, emails, and phones from audit text."""
    if raw_text is None:
        return None, False
    text = str(raw_text)
    redacted = False

    for pattern, repl in (
        (_PEM_RE, "[REDACTED_PRIVATE_KEY]"),
        (_DSN_RE, r"\1[REDACTED]\3"),
        (_BEARER_RE, r"\1[REDACTED]"),
        (_API_KEY_RE, "[REDACTED_KEY]"),
    ):
        updated = pattern.sub(repl, text)
        if updated != text:
            redacted = True
            text = updated

    def _mask_email(match: re.Match[str]) -> str:
        nonlocal redacted
        redacted = True
        local, domain = match.group(1), match.group(2)
        keep = local[:1] if local else "*"
        return f"{keep}***@{domain}"

    def _mask_phone(match: re.Match[str]) -> str:
        nonlocal redacted
        digits = "".join(ch for ch in match.group("phone") or "" if ch.isdigit())
        if len(digits) < 9:
            return match.group(0)
        redacted = True
        return f"***{digits[-4:]}"

    text = _EMAIL_RE.sub(_mask_email, text)
    text = _PHONE_RE.sub(_mask_phone, text)
    return text, redacted


def _is_sensitive_key(key: str) -> bool:
    lowered = key.strip().lower()
    return any(tok in lowered for tok in _SENSITIVE_FIELD_TOKENS)


def _redact_value(value: Any, *, key_name: str = "") -> tuple[Any, bool]:
    if key_name and _is_sensitive_key(key_name):
        return "[REDACTED]", True
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        any_redacted = False
        for k, v in sorted(value.items(), key=lambda item: str(item[0])):
            k_str = str(k)
            clean_v, changed = _redact_value(v, key_name=k_str)
            out[k_str] = clean_v
            any_redacted = any_redacted or changed
        return out, any_redacted
    if isinstance(value, (list, tuple)):
        items: list[Any] = []
        any_redacted = False
        for item in value:
            clean_item, changed = _redact_value(item)
            items.append(clean_item)
            any_redacted = any_redacted or changed
        return items, any_redacted
    if isinstance(value, str):
        if key_name.endswith("_vnd") and _AMOUNT_RE.fullmatch(value):
            return value, False
        clean_s, changed = sanitize_audit_text(value)
        return clean_s, changed
    return value, False


def redact_audit_details(details: dict[str, Any] | None) -> tuple[str, bool]:
    """Produce a deterministic, redacted JSON string from arbitrary structured audit context."""
    if not details:
        return "{}", False
    clean_obj, redacted = _redact_value(details)
    return json.dumps(clean_obj, ensure_ascii=False, sort_keys=True), redacted
