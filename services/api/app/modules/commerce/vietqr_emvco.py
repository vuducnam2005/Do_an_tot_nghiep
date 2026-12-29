"""Pure-Python EMVCo / NAPAS 247 Dynamic VietQR encoder & SePay bank gateway mapper.

Follows the official NAPAS IBFT 247 (VietQR) Merchant-Presented Mode specification:
- Payload Format Indicator (00): "01"
- Point of Initiation Method (01): "12" (dynamic, amount/memo locked) or "11" (static)
- Merchant Account Information (38): AID "A000000727", Beneficiary (00=6-digit BIN, 01=Account), Service "QRIBFTTA"
- Transaction Currency (53): "704" (VND)
- Transaction Amount (54): integer VND string (server-computed)
- Country Code (58): "VN"
- Additional Data Field (62): Purpose of Transaction (08) = sanitized ASCII order reference
- CRC (63): CRC-16/CCITT-FALSE (poly 0x1021, init 0xFFFF) uppercase 4-hex
"""

from __future__ import annotations

import hashlib
import io
import re
import unicodedata

import segno

_VIETQR_AID = "A000000727"
_VIETQR_SERVICE_ACCOUNT = "QRIBFTTA"
_BIN_RE = re.compile(r"^\d{6}$")
_ACCOUNT_RE = re.compile(r"^[A-Za-z0-9]{4,32}$")

# Official 6-digit NAPAS BINs mapped from normalized SePay gateway / bank short names.
NAPAS_BANK_BIN_BY_NAME: dict[str, str] = {
    "mb": "970422",
    "mbbank": "970422",
    "mbmilitary": "970422",
    "quandoah": "970422",
    "quandoi": "970422",
    "militarybank": "970422",
    "tcb": "970407",
    "techcombank": "970407",
    "kythuong": "970407",
    "vcb": "970436",
    "vietcombank": "970436",
    "ngoathuong": "970436",
    "ngoaithuong": "970436",
    "acb": "970416",
    "achau": "970416",
    "tpb": "970423",
    "tpbank": "970423",
    "tienphong": "970423",
    "bidv": "970418",
    "icb": "970415",
    "vietinbank": "970415",
    "congthuong": "970415",
    "vpb": "970432",
    "vpbank": "970432",
    "ocb": "970448",
    "phuongdong": "970448",
    "vba": "970405",
    "agribank": "970405",
    "stb": "970403",
    "sacombank": "970403",
    "hdb": "970437",
    "hdbank": "970437",
    "vib": "970441",
    "shb": "970443",
    "msb": "970426",
    "maritimebank": "970426",
    "eib": "970431",
    "eximbank": "970431",
    "klb": "970452",
    "kienlongbank": "970452",
    "ssb": "970440",
    "seabank": "970440",
    "lpb": "970449",
    "lpbank": "970449",
    "lienvietpostbank": "970449",
    "bvb": "970454",
    "bvbank": "970454",
    "vietcapitalbank": "970454",
    "banviet": "970454",
    "timo": "970454",
    "cake": "546034",
    "ubank": "546035",
    "nab": "970428",
    "namabank": "970428",
    "abb": "970425",
    "abbank": "970425",
    "bab": "970409",
    "bacabank": "970409",
    "ocb_bank": "970448",
    "scb": "970429",
    "woori": "970457",
    "wooribank": "970457",
    "shinhan": "970424",
    "shinhanbank": "970424",
}


def _strip_vietnamese_ascii(raw: str) -> str:
    decomposed = unicodedata.normalize("NFKD", raw.replace("đ", "d").replace("Đ", "D"))
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def resolve_bank_bin_from_gateway(gateway: str | None) -> str:
    """Resolve SePay gateway name (e.g. 'Techcombank', 'MBBank') to official 6-digit NAPAS BIN.

    Returns 'UNKNOWN' when unrecognized so downstream account/BIN checks remain fail-closed.
    """
    cleaned = (gateway or "").strip()
    if not cleaned:
        return "UNKNOWN"
    if _BIN_RE.fullmatch(cleaned):
        return cleaned
    ascii_key = re.sub(r"[^a-z0-9]+", "", _strip_vietnamese_ascii(cleaned).lower())
    if ascii_key in NAPAS_BANK_BIN_BY_NAME:
        return NAPAS_BANK_BIN_BY_NAME[ascii_key]
    for token, bin_code in NAPAS_BANK_BIN_BY_NAME.items():
        if len(token) >= 4 and token in ascii_key:
            return bin_code
    return "UNKNOWN"


def compact_vietqr_memo(raw_memo: str | None, *, max_len: int = 50) -> str | None:
    """Build a bank-safe ASCII transfer memo (strips hyphens so all VN banks preserve the order code)."""
    if not raw_memo:
        return None
    ascii_str = _strip_vietnamese_ascii(raw_memo).strip()
    # Replace hyphens/underscores inside canonical order refs like ONL-261228-ABC123 -> ONL261228ABC123
    compact = re.sub(r"[^A-Za-z0-9 ]+", "", ascii_str)
    compact = re.sub(r"\s+", " ", compact).strip()
    if not compact:
        return None
    return compact[:max_len]


def _tlv(tag: str, value: str) -> str:
    encoded = value.encode("ascii")
    if len(encoded) > 99:
        raise ValueError(f"EMVCo TLV field {tag} exceeds 99 ASCII bytes.")
    return f"{tag}{len(encoded):02d}{value}"


def crc16_ccitt_false(data: str) -> str:
    """Compute EMVCo CRC-16/CCITT-FALSE (poly 0x1021, init 0xFFFF, no reflection)."""
    crc = 0xFFFF
    for byte in data.encode("ascii"):
        crc ^= byte << 8
        for _ in range(8):
            if crc & 0x8000:
                crc = ((crc << 1) ^ 0x1021) & 0xFFFF
            else:
                crc = (crc << 1) & 0xFFFF
    return f"{crc:04X}"


def verify_vietqr_crc(payload: str) -> bool:
    """Verify EMVCo CRC-16 checksum on a VietQR payload string."""
    if not payload or len(payload) < 12 or not payload[-8:-4] == "6304":
        return False
    body_with_crc_header = payload[:-4]
    expected = crc16_ccitt_false(body_with_crc_header)
    return payload[-4:].upper() == expected


def build_vietqr_emvco_payload(
    *,
    bank_bin: str,
    account_number: str,
    amount_vnd: int | None = None,
    memo: str | None = None,
) -> str:
    """Generate a valid EMVCo / NAPAS 247 VietQR string for any Vietnamese bank."""
    clean_bin = (bank_bin or "").strip()
    clean_account = re.sub(r"[\s\-]+", "", (account_number or "").strip())
    if not _BIN_RE.fullmatch(clean_bin):
        raise ValueError(f"Invalid 6-digit NAPAS bank BIN: {clean_bin!r}")
    if not _ACCOUNT_RE.fullmatch(clean_account):
        raise ValueError("Invalid bank account number for VietQR.")

    has_amount = amount_vnd is not None and int(amount_vnd) > 0
    clean_memo = compact_vietqr_memo(memo)
    initiation_method = "12" if (has_amount or clean_memo) else "11"

    beneficiary = _tlv("00", clean_bin) + _tlv("01", clean_account)
    merchant_account_info = (
        _tlv("00", _VIETQR_AID)
        + _tlv("01", beneficiary)
        + _tlv("02", _VIETQR_SERVICE_ACCOUNT)
    )

    parts = [
        _tlv("00", "01"),
        _tlv("01", initiation_method),
        _tlv("38", merchant_account_info),
        _tlv("53", "704"),
    ]
    if has_amount:
        parts.append(_tlv("54", str(int(amount_vnd))))
    parts.append(_tlv("58", "VN"))
    if clean_memo:
        parts.append(_tlv("62", _tlv("08", clean_memo)))

    body = "".join(parts) + "6304"
    return body + crc16_ccitt_false(body)


def render_vietqr_png_bytes(
    payload: str,
    *,
    scale: int = 8,
    border: int = 4,
) -> tuple[bytes, str]:
    """Render an EMVCo VietQR payload as a crisp high-contrast PNG and return (png_bytes, sha256_hex)."""
    qr = segno.make(payload, error="m")
    buf = io.BytesIO()
    qr.save(buf, kind="png", scale=scale, border=border, dark="#0E2419", light="#FFFFFF")
    raw = buf.getvalue()
    return raw, hashlib.sha256(raw).hexdigest()
