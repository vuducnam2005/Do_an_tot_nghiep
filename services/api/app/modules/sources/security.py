from __future__ import annotations

import base64
from datetime import datetime, timezone
import hashlib
import hmac
import ipaddress
import os
from pathlib import Path
import re
import secrets
import socket
from typing import Callable
from urllib.parse import urlparse

from app.core.config import Settings
from app.core.errors import (
    SourceSecurityError,
    SourceValidationError,
    WebhookAuthError,
)

_CTRL_OR_WS_RE = re.compile(r"[\x00-\x20\x7f]")
_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
_BLOCKED_HOST_SUFFIXES = (".local", ".internal", ".localhost")
_BLOCKED_EXACT_HOSTS = frozenset({"metadata.google.internal", "metadata", "0.0.0.0"})
_WEBHOOK_MAX_SKEW_SECONDS = 300

DnsResolverFn = Callable[[str, int], list[str]]


def default_dns_resolver(hostname: str, port: int) -> list[str]:
    """Resolve hostname to unique IP strings via OS resolver."""
    infos = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    ips: list[str] = []
    seen: set[str] = set()
    for info in infos:
        sockaddr = info[4]
        if not sockaddr:
            continue
        ip_str = str(sockaddr[0]).split("%", 1)[0]
        if ip_str not in seen:
            seen.add(ip_str)
            ips.append(ip_str)
    return ips


def _is_forbidden_ip(
    raw_ip: str,
    *,
    allow_loopback: bool,
) -> bool:
    addr = ipaddress.ip_address(raw_ip)
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped is not None:
        addr = addr.ipv4_mapped
    if allow_loopback and addr.is_loopback:
        return False
    return (
        addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_multicast
        or addr.is_reserved
        or addr.is_unspecified
        or not addr.is_global
    )


def validate_connector_url(
    raw_url: str,
    *,
    settings: Settings,
    dns_resolver: DnsResolverFn | None = None,
) -> str:
    """Validate an external connector base URL against HTTPS, SSRF, private-network, and DNS rules."""
    cleaned = (raw_url or "").strip()
    if not cleaned or _CTRL_OR_WS_RE.search(cleaned):
        raise SourceSecurityError("URL kết nối không hợp lệ hoặc chứa ký tự không được phép.")
    try:
        parsed = urlparse(cleaned)
    except ValueError as exc:
        raise SourceSecurityError("Không thể phân tích cú pháp URL kết nối.") from exc

    scheme = parsed.scheme.lower()
    hostname = (parsed.hostname or "").lower().rstrip(".")
    if not parsed.netloc or not hostname:
        raise SourceSecurityError("URL kết nối phải bao gồm tên miền hoặc địa chỉ máy chủ hợp lệ.")
    if parsed.username is not None or parsed.password is not None:
        raise SourceSecurityError("Không được nhúng thông tin đăng nhập trực tiếp trong URL kết nối.")
    if parsed.fragment:
        raise SourceSecurityError("URL kết nối không được chứa fragment (#).")

    allow_loopback = (
        settings.source_allow_loopback_http
        and settings.api_env.strip().lower() != "production"
        and hostname in _LOOPBACK_HOSTS
    )

    if scheme == "https":
        pass
    elif scheme == "http" and allow_loopback:
        pass
    else:
        raise SourceSecurityError(
            "Chỉ cho phép kết nối tới nguồn ngoài qua HTTPS (không hỗ trợ HTTP không mã hóa)."
        )

    if not allow_loopback:
        if hostname in _LOOPBACK_HOSTS or hostname in _BLOCKED_EXACT_HOSTS:
            raise SourceSecurityError(
                "Chính sách bảo mật chặn kết nối tới địa chỉ nội bộ hoặc metadata cloud."
            )
        if any(hostname.endswith(sfx) for sfx in _BLOCKED_HOST_SUFFIXES):
            raise SourceSecurityError(
                "Chính sách bảo mật chặn tên miền nội bộ (.local/.internal)."
            )

    port = parsed.port or (443 if scheme == "https" else 80)

    # Direct IP literal check before DNS lookup
    try:
        ipaddress.ip_address(hostname)
        if _is_forbidden_ip(hostname, allow_loopback=allow_loopback):
            raise SourceSecurityError(
                "Chính sách bảo mật chặn kết nối tới dải IP riêng tư, loopback hoặc link-local."
            )
    except ValueError:
        resolver = dns_resolver or default_dns_resolver
        try:
            resolved_ips = resolver(hostname, port)
        except OSError as exc:
            raise SourceSecurityError(
                "Không thể phân giải tên miền của nguồn kết nối theo chính sách bảo mật."
            ) from exc
        if not resolved_ips:
            raise SourceSecurityError("Tên miền nguồn kết nối không trả về địa chỉ IP hợp lệ.")
        for ip_str in resolved_ips:
            if _is_forbidden_ip(ip_str, allow_loopback=allow_loopback):
                raise SourceSecurityError(
                    "Tên miền đích phân giải về địa chỉ mạng riêng tư/nội bộ bị chặn bởi chính sách chống SSRF."
                )

    return cleaned.rstrip("/")


def _resolve_master_secret_bytes(settings: Settings) -> bytes:
    configured = settings.source_secret_key.strip()
    if configured:
        return hashlib.sha256(configured.encode("utf-8")).digest()

    if settings.api_env.strip().lower() == "production":
        raise SourceValidationError(
            "Cần cấu hình SOURCE_SECRET_KEY ở môi trường production để mã hóa bí mật kết nối."
        )

    key_file = Path(settings.metadata_dir) / ".local_source_master.key"
    if key_file.is_file():
        raw_hex = key_file.read_text(encoding="utf-8").strip()
        if len(raw_hex) >= 32:
            return hashlib.sha256(raw_hex.encode("utf-8")).digest()

    key_file.parent.mkdir(parents=True, exist_ok=True)
    generated = secrets.token_hex(32)
    key_file.write_text(generated, encoding="utf-8")
    try:
        os.chmod(key_file, 0o600)
    except OSError:
        pass
    return hashlib.sha256(generated.encode("utf-8")).digest()


def _keystream(enc_key: bytes, nonce: bytes, length: int) -> bytes:
    blocks: list[bytes] = []
    counter = 0
    total = 0
    while total < length:
        block = hashlib.sha256(enc_key + nonce + counter.to_bytes(4, "big")).digest()
        blocks.append(block)
        total += len(block)
        counter += 1
    return b"".join(blocks)[:length]


def encrypt_source_secret(plaintext: str, *, settings: Settings) -> str:
    """Encrypt a connector token/secret using authenticated CTR-HMAC-SHA256 envelope."""
    cleaned = plaintext.strip()
    if not cleaned:
        raise SourceValidationError("Giá trị bí mật không được để trống.")
    if len(cleaned) > 2048:
        raise SourceValidationError("Giá trị bí mật vượt quá độ dài tối đa cho phép.")

    master = _resolve_master_secret_bytes(settings)
    salt = secrets.token_bytes(16)
    nonce = secrets.token_bytes(16)
    enc_key = hmac.new(master, b"enc|" + salt, hashlib.sha256).digest()
    mac_key = hmac.new(master, b"mac|" + salt, hashlib.sha256).digest()

    plain_bytes = cleaned.encode("utf-8")
    stream = _keystream(enc_key, nonce, len(plain_bytes))
    cipher = bytes(a ^ b for a, b in zip(plain_bytes, stream))
    mac = hmac.new(mac_key, b"v1|" + salt + nonce + cipher, hashlib.sha256).digest()

    return "v1:" + ":".join(
        base64.urlsafe_b64encode(part).decode("ascii")
        for part in (salt, nonce, cipher, mac)
    )


def decrypt_source_secret(token: str, *, settings: Settings) -> str:
    """Decrypt and authenticate a stored connector secret envelope."""
    try:
        prefix, salt_b64, nonce_b64, cipher_b64, mac_b64 = token.split(":", 4)
        if prefix != "v1":
            raise ValueError("Unsupported envelope version")
        salt = base64.urlsafe_b64decode(salt_b64.encode("ascii"))
        nonce = base64.urlsafe_b64decode(nonce_b64.encode("ascii"))
        cipher = base64.urlsafe_b64decode(cipher_b64.encode("ascii"))
        mac = base64.urlsafe_b64decode(mac_b64.encode("ascii"))
    except Exception as exc:
        raise SourceValidationError("Không thể giải mã cấu hình bí mật của nguồn kết nối.") from exc

    master = _resolve_master_secret_bytes(settings)
    enc_key = hmac.new(master, b"enc|" + salt, hashlib.sha256).digest()
    mac_key = hmac.new(master, b"mac|" + salt, hashlib.sha256).digest()
    expected_mac = hmac.new(mac_key, b"v1|" + salt + nonce + cipher, hashlib.sha256).digest()
    if not hmac.compare_digest(mac, expected_mac):
        raise SourceValidationError("Mã xác thực bí mật kết nối không hợp lệ.")

    stream = _keystream(enc_key, nonce, len(cipher))
    plain_bytes = bytes(a ^ b for a, b in zip(cipher, stream))
    return plain_bytes.decode("utf-8")


def mask_secret(raw_secret: str) -> str:
    """Return an irreversible masked secret preview (never reveals full credential)."""
    cleaned = raw_secret.strip()
    if len(cleaned) <= 6:
        return "••••••••"
    return f"••••••••{cleaned[-4:]}"


def generate_integration_key() -> tuple[str, str, str]:
    """Create a scoped machine API key -> (plaintext_once, prefix, sha256_hash)."""
    secret_part = secrets.token_hex(20)
    plaintext = f"rdai_live_{secret_part}"
    prefix = plaintext[:18]
    digest = hashlib.sha256(plaintext.encode("utf-8")).hexdigest()
    return plaintext, prefix, digest


def hash_integration_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.strip().encode("utf-8")).hexdigest()


def verify_webhook_hmac_signature(
    *,
    webhook_secret: str,
    timestamp_header: str | None,
    signature_header: str | None,
    raw_body: bytes,
    now: datetime | None = None,
) -> None:
    """Verify HMAC-SHA256 timestamped webhook signature inside replay skew window."""
    if not timestamp_header or not signature_header:
        raise WebhookAuthError("Thiếu header X-Webhook-Timestamp hoặc X-Webhook-Signature.")

    ts_str = timestamp_header.strip()
    if not ts_str.isdigit():
        raise WebhookAuthError("Header X-Webhook-Timestamp phải là số nguyên Unix epoch.")

    ts_int = int(ts_str)
    current_dt = now or datetime.now(timezone.utc)
    if abs(int(current_dt.timestamp()) - ts_int) > _WEBHOOK_MAX_SKEW_SECONDS:
        raise WebhookAuthError("Dấu thời gian webhook đã hết hạn (chống phát lại quá 5 phút).")

    sig_clean = signature_header.strip()
    if not sig_clean.lower().startswith("sha256="):
        raise WebhookAuthError("Chữ ký webhook phải có định dạng sha256=<hex>.")
    provided_hex = sig_clean[7:].strip().lower()
    if len(provided_hex) != 64:
        raise WebhookAuthError("Độ dài chữ ký HMAC-SHA256 không hợp lệ.")

    signed_payload = f"{ts_str}.".encode("utf-8") + raw_body
    expected_hex = hmac.new(
        webhook_secret.encode("utf-8"),
        signed_payload,
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(provided_hex, expected_hex):
        raise WebhookAuthError("Chữ ký HMAC webhook không khớp.")


_SQL_IDENT_RE = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]{0,62}$")
_SENSITIVE_KEY_TOKENS = (
    "password",
    "passwd",
    "secret",
    "token",
    "api_key",
    "apikey",
    "authorization",
    "credential",
    "dsn",
    "connection_string",
    "private_key",
    "card_number",
    "cvv",
)


def validate_sql_identifier(raw: str, *, label: str) -> str:
    """Strictly validate a schema/table/column SQL identifier to prevent injection and blind scanning."""
    cleaned = (raw or "").strip()
    if not _SQL_IDENT_RE.fullmatch(cleaned):
        raise SourceValidationError(
            f"Tên định danh {label} không hợp lệ (chỉ chấp nhận chữ cái, số, dấu gạch dưới và không vượt quá 63 ký tự)."
        )
    return cleaned


def validate_connector_host_policy(
    host: str,
    port: int,
    *,
    settings: Settings,
    dns_resolver: DnsResolverFn | None = None,
) -> str:
    """Validate database host/port against SSRF, private network, metadata IP, and DNS rebinding rules."""
    cleaned = (host or "").strip().lower().rstrip(".")
    if not cleaned or _CTRL_OR_WS_RE.search(cleaned) or "/" in cleaned or "@" in cleaned or ":" in cleaned:
        raise SourceSecurityError("Tên máy chủ cơ sở dữ liệu nguồn không hợp lệ.")
    if port < 1 or port > 65535:
        raise SourceValidationError("Cổng kết nối cơ sở dữ liệu phải nằm trong khoảng 1–65535.")

    allow_loopback = (
        settings.source_allow_loopback_http
        and settings.api_env.strip().lower() != "production"
        and cleaned in _LOOPBACK_HOSTS
    )

    if not allow_loopback:
        if cleaned in _LOOPBACK_HOSTS or cleaned in _BLOCKED_EXACT_HOSTS:
            raise SourceSecurityError(
                "Chính sách bảo mật chặn kết nối trực tiếp tới máy chủ nội bộ hoặc metadata cloud."
            )
        if any(cleaned.endswith(sfx) for sfx in _BLOCKED_HOST_SUFFIXES):
            raise SourceSecurityError(
                "Chính sách bảo mật chặn tên miền nội bộ (.local/.internal)."
            )

    try:
        ipaddress.ip_address(cleaned)
        if _is_forbidden_ip(cleaned, allow_loopback=allow_loopback):
            raise SourceSecurityError(
                "Chính sách bảo mật chặn dải IP riêng tư, loopback hoặc link-local."
            )
    except ValueError:
        resolver = dns_resolver or default_dns_resolver
        try:
            resolved_ips = resolver(cleaned, port)
        except OSError as exc:
            raise SourceSecurityError(
                "Không thể phân giải tên miền máy chủ dữ liệu nguồn theo chính sách bảo mật."
            ) from exc
        if not resolved_ips:
            raise SourceSecurityError("Máy chủ dữ liệu nguồn không trả về địa chỉ IP hợp lệ.")
        for ip_str in resolved_ips:
            if _is_forbidden_ip(ip_str, allow_loopback=allow_loopback):
                raise SourceSecurityError(
                    "Tên miền máy chủ dữ liệu nguồn phân giải về địa chỉ mạng riêng tư/nội bộ bị chặn."
                )

    return cleaned


def validate_safe_proxy_url(
    raw_proxy_url: str | None,
    *,
    settings: Settings,
    dns_resolver: DnsResolverFn | None = None,
) -> str | None:
    """Validate optional explicit outbound HTTPS proxy URL without allowing credential embedding or SSRF."""
    if raw_proxy_url is None or not raw_proxy_url.strip():
        return None
    return validate_connector_url(
        raw_proxy_url.strip(),
        settings=settings,
        dns_resolver=dns_resolver,
    )


def sanitize_dlq_payload(obj: object, *, _depth: int = 0) -> object:
    """Recursively redact any sensitive credential keys before persisting dead-letter diagnostics."""
    if _depth > 6:
        return "[TRUNCATED]"
    if isinstance(obj, dict):
        sanitized: dict[str, object] = {}
        for k, v in obj.items():
            key_str = str(k)
            lowered = key_str.lower()
            if any(tok in lowered for tok in _SENSITIVE_KEY_TOKENS):
                sanitized[key_str] = "[REDACTED]"
            else:
                sanitized[key_str] = sanitize_dlq_payload(v, _depth=_depth + 1)
        return sanitized
    if isinstance(obj, list):
        return [sanitize_dlq_payload(item, _depth=_depth + 1) for item in obj[:200]]
    if isinstance(obj, str) and len(obj) > 512:
        return obj[:512] + "…"
    return obj
