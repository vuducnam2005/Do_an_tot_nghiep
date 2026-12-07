"""Pure-Python RFC 6238 TOTP, recovery codes, PKCE, and OIDC ID token verification helpers (IDENTITY-68)."""

from __future__ import annotations

import base64
from datetime import datetime, timezone
import hashlib
import hmac
import json
import re
import secrets
import struct
import time
from typing import Any
from urllib.parse import quote

from app.core.errors import MfaVerificationError, OidcProviderNotConfiguredError

_TOTP_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
_SHA256_DIGEST_INFO_PREFIX = bytes.fromhex("3031300d060960864801650304020105000420")
_USER_AGENT_CTRL_RE = re.compile(r"[\x00-\x1f\x7f]")


def b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def b64url_decode(raw: str) -> bytes:
    cleaned = raw.strip()
    pad = (-len(cleaned)) % 4
    return base64.urlsafe_b64decode(cleaned + ("=" * pad))


def hash_opaque_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_totp_secret_base32(num_bytes: int = 20) -> str:
    return base64.b32encode(secrets.token_bytes(num_bytes)).decode("ascii").rstrip("=")


def normalize_totp_secret(secret_b32: str) -> bytes:
    cleaned = secret_b32.strip().replace(" ", "").upper()
    pad = (-len(cleaned)) % 8
    return base64.b32decode(cleaned + ("=" * pad), casefold=True)


def compute_totp_code(
    secret_b32: str,
    *,
    for_step: int,
    digits: int = 6,
) -> str:
    key = normalize_totp_secret(secret_b32)
    msg = struct.pack(">Q", for_step)
    digest = hmac.new(key, msg, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code_int = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return str(code_int % (10**digits)).zfill(digits)


def verify_totp_code_with_step(
    secret_b32: str,
    raw_code: str,
    *,
    now_ts: int | None = None,
    period_seconds: int = 30,
    valid_window: int = 1,
    last_verified_step: int | None = None,
) -> int:
    """Verify a 6-digit RFC 6238 TOTP code strictly rejecting already-used time steps."""
    cleaned = raw_code.strip().replace(" ", "").replace("-", "")
    if not cleaned.isdigit() or len(cleaned) != 6:
        raise MfaVerificationError("Mã xác thực gồm 6 chữ số không đúng định dạng.")

    current_ts = int(now_ts if now_ts is not None else time.time())
    current_step = current_ts // period_seconds

    matched_step: int | None = None
    for delta in range(-valid_window, valid_window + 1):
        candidate_step = current_step + delta
        if candidate_step < 0:
            continue
        expected = compute_totp_code(secret_b32, for_step=candidate_step)
        if hmac.compare_digest(cleaned, expected):
            matched_step = candidate_step
            break

    if matched_step is None:
        raise MfaVerificationError("Mã xác thực hai bước không đúng hoặc đã hết hạn.")

    if last_verified_step is not None and matched_step <= last_verified_step:
        raise MfaVerificationError(
            "Mã xác thực bước thời gian này đã được sử dụng. Vui lòng đợi mã 30 giây tiếp theo.",
            error_code="MFA_CODE_REPLAY_BLOCKED",
        )
    return matched_step


def build_otpauth_uri(
    *,
    username: str,
    secret_b32: str,
    issuer: str = "Retail Decision AI",
) -> str:
    label = quote(f"{issuer}:{username}", safe=":")
    iss_q = quote(issuer, safe="")
    sec_q = quote(secret_b32, safe="")
    return f"otpauth://totp/{label}?secret={sec_q}&issuer={iss_q}&algorithm=SHA1&digits=6&period=30"


def normalize_recovery_code(raw_code: str) -> str:
    return "".join(ch for ch in raw_code.strip().upper() if ch.isalnum())


def hash_recovery_code(code_id: str, raw_code: str) -> str:
    norm = normalize_recovery_code(raw_code)
    return hashlib.sha256(f"{code_id}:{norm}".encode("utf-8")).hexdigest()


def generate_recovery_codes(count: int = 8) -> tuple[list[str], list[dict[str, Any]]]:
    """Generate human-readable one-time backup codes plus hashed DB entries."""
    display_codes: list[str] = []
    hashed_entries: list[dict[str, Any]] = []
    for idx in range(count):
        part1 = "".join(secrets.choice(_TOTP_ALPHABET) for _ in range(4))
        part2 = "".join(secrets.choice(_TOTP_ALPHABET) for _ in range(4))
        display = f"{part1}-{part2}"
        code_id = f"rc_{idx + 1}_{secrets.token_hex(4)}"
        display_codes.append(display)
        hashed_entries.append(
            {
                "id": code_id,
                "hash": hash_recovery_code(code_id, display),
                "used_at": None,
            }
        )
    return display_codes, hashed_entries


def verify_and_consume_recovery_code(
    entries_json: str,
    raw_code: str,
    *,
    now: datetime,
) -> tuple[bool, str]:
    """Attempt constant-check consumption of an unused backup recovery code."""
    norm = normalize_recovery_code(raw_code)
    if len(norm) != 8:
        return False, entries_json
    try:
        entries = list(json.loads(entries_json or "[]"))
    except Exception:  # noqa: BLE001
        return False, entries_json

    matched_idx: int | None = None
    for idx, item in enumerate(entries):
        if not isinstance(item, dict) or item.get("used_at") is not None:
            continue
        code_id = str(item.get("id") or "")
        stored_hash = str(item.get("hash") or "")
        if code_id and stored_hash and hmac.compare_digest(
            hash_recovery_code(code_id, norm), stored_hash
        ):
            matched_idx = idx
            break

    if matched_idx is None:
        return False, entries_json

    entries[matched_idx] = {
        **entries[matched_idx],
        "used_at": now.astimezone(timezone.utc).isoformat(),
    }
    return True, json.dumps(entries, ensure_ascii=False)


def build_pkce_pair() -> tuple[str, str]:
    """Generate RFC 7636 PKCE (code_verifier, S256 code_challenge)."""
    verifier = secrets.token_urlsafe(48)
    challenge = b64url_encode(hashlib.sha256(verifier.encode("ascii")).digest())
    return verifier, challenge


def summarize_user_agent(raw_ua: str | None) -> tuple[str, str | None]:
    """Produce safe device label + bounded summary from raw HTTP User-Agent."""
    if not raw_ua:
        return "Trình duyệt Web", None
    cleaned = _USER_AGENT_CTRL_RE.sub("", raw_ua).strip()[:160]
    lower = cleaned.lower()
    if "mobile" in lower or "android" in lower or "iphone" in lower:
        label = "Thiết bị di động"
    elif "edg" in lower:
        label = "Microsoft Edge"
    elif "chrome" in lower or "chromium" in lower:
        label = "Google Chrome / Chromium"
    elif "firefox" in lower:
        label = "Mozilla Firefox"
    elif "safari" in lower:
        label = "Apple Safari"
    else:
        label = "Trình duyệt / Ứng dụng"
    return label, cleaned or None


def _verify_rsa_pkcs1_sha256_signature(
    signing_input: bytes,
    signature: bytes,
    *,
    n_b64url: str,
    e_b64url: str,
) -> bool:
    """Verify RS256 (RSASSA-PKCS1-v1_5 + SHA-256) using Python big-int modular exponentiation."""
    n_bytes = b64url_decode(n_b64url)
    e_bytes = b64url_decode(e_b64url)
    n = int.from_bytes(n_bytes, "big")
    e = int.from_bytes(e_bytes, "big")
    k = len(n_bytes)
    if k < 64 or len(signature) != k:
        return False
    s_int = int.from_bytes(signature, "big")
    if s_int >= n:
        return False
    m_int = pow(s_int, e, n)
    em = m_int.to_bytes(k, "big")
    digest = hashlib.sha256(signing_input).digest()
    t = _SHA256_DIGEST_INFO_PREFIX + digest
    ps_len = k - len(t) - 3
    if ps_len < 8:
        return False
    expected_em = b"\x00\x01" + (b"\xff" * ps_len) + b"\x00" + t
    return hmac.compare_digest(em, expected_em)


def verify_oidc_id_token(
    id_token: str,
    *,
    expected_issuer: str,
    expected_audience: str,
    expected_nonce: str,
    jwks_keys: list[dict[str, Any]] | None = None,
    shared_hs256_secret: str | None = None,
    now_ts: int | None = None,
) -> dict[str, Any]:
    """Verify OIDC ID token signature (RS256 via JWKS or HS256 for explicit test fixture) and standard claims."""
    parts = id_token.strip().split(".")
    if len(parts) != 3:
        raise OidcProviderNotConfiguredError(
            "Token xác thực OIDC không đúng cấu trúc 3 phần.",
            error_code="OIDC_INVALID_ID_TOKEN",
        )
    header_b64, payload_b64, sig_b64 = parts
    try:
        header = dict(json.loads(b64url_decode(header_b64).decode("utf-8")))
        claims = dict(json.loads(b64url_decode(payload_b64).decode("utf-8")))
        sig = b64url_decode(sig_b64)
    except Exception as exc:
        raise OidcProviderNotConfiguredError(
            "Không thể giải mã payload token OIDC.",
            error_code="OIDC_INVALID_ID_TOKEN",
        ) from exc

    alg = str(header.get("alg") or "")
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    sig_ok = False
    if alg == "RS256" and jwks_keys:
        kid = header.get("kid")
        for key in jwks_keys:
            if not isinstance(key, dict) or key.get("kty") != "RSA":
                continue
            if kid and key.get("kid") and key.get("kid") != kid:
                continue
            n_val = str(key.get("n") or "")
            e_val = str(key.get("e") or "")
            if n_val and e_val and _verify_rsa_pkcs1_sha256_signature(
                signing_input, sig, n_b64url=n_val, e_b64url=e_val
            ):
                sig_ok = True
                break
    elif alg == "HS256" and shared_hs256_secret:
        expected_mac = hmac.new(
            shared_hs256_secret.encode("utf-8"), signing_input, hashlib.sha256
        ).digest()
        sig_ok = hmac.compare_digest(sig, expected_mac)

    if not sig_ok:
        raise OidcProviderNotConfiguredError(
            "Chữ ký token OIDC không hợp lệ hoặc không khớp khóa công khai.",
            error_code="OIDC_SIGNATURE_INVALID",
        )

    current_ts = int(now_ts if now_ts is not None else time.time())
    exp = claims.get("exp")
    if not isinstance(exp, (int, float)) or int(exp) <= current_ts - 60:
        raise OidcProviderNotConfiguredError(
            "Token OIDC đã hết hạn.",
            error_code="OIDC_TOKEN_EXPIRED",
        )

    iss = str(claims.get("iss") or "").rstrip("/")
    if expected_issuer and iss != expected_issuer.strip().rstrip("/"):
        raise OidcProviderNotConfiguredError(
            "Issuer của token OIDC không khớp nhà cung cấp.",
            error_code="OIDC_CLAIMS_MISMATCH",
        )

    aud = claims.get("aud")
    aud_ok = (aud == expected_audience) or (
        isinstance(aud, list) and expected_audience in aud
    )
    if not aud_ok:
        raise OidcProviderNotConfiguredError(
            "Audience của token OIDC không khớp cấu hình ứng dụng.",
            error_code="OIDC_CLAIMS_MISMATCH",
        )

    nonce = str(claims.get("nonce") or "")
    if not expected_nonce or not hmac.compare_digest(nonce, expected_nonce):
        raise OidcProviderNotConfiguredError(
            "Nonce bảo vệ phát lại trong token OIDC không khớp.",
            error_code="OIDC_CLAIMS_MISMATCH",
        )

    sub = str(claims.get("sub") or "").strip()
    if not sub:
        raise OidcProviderNotConfiguredError(
            "Token OIDC thiếu định danh subject.",
            error_code="OIDC_CLAIMS_MISMATCH",
        )
    return claims
