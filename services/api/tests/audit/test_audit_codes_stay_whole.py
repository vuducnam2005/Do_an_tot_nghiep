"""The audit must hide phone numbers without cutting the codes and amounts people search it by."""

from __future__ import annotations

import json
import random

import pytest

from app.modules.audit.redaction import redact_audit_details, sanitize_audit_text


def test_generated_ids_are_never_cut() -> None:
    rng = random.Random(20261223)
    for _ in range(20_000):
        for prefix, size in (("cord", 20), ("trf", 24), ("imp", 16), ("scus", 20)):
            code = f"{prefix}_{rng.getrandbits(size * 4):0{size}x}"
            text = f"Đơn {code}, chuyển 2 món"
            assert sanitize_audit_text(text) == (text, False)
        digest = f"{rng.getrandbits(256):064x}"
        assert sanitize_audit_text(digest) == (digest, False)


@pytest.mark.parametrize(
    "text",
    [
        "ONL-261223-123456",
        "Phiếu KK-20261223-123456 xong",
        "CK-20261223-901234",
        "HDB-20261222-71C882 và THO-20261222-000123",
        "SYN-260622-00001",
        "DEC-20261223-4567",
        "LO-20261201-01",
        "Khớp giao dịch FT261215999001",
        "C2612231420551234ABCD",
        "/api/v1/commerce/admin/orders/cord_466680873cc680577bef/fulfillment",
        "Đã nhận 123.456.789 ₫, còn thiếu 1.250.000.000đ",
        "Doanh thu 2453812960 VND",
    ],
)
def test_codes_and_amounts_stay_whole(text: str) -> None:
    assert sanitize_audit_text(text) == (text, False)


@pytest.mark.parametrize(
    ("text", "cleaned"),
    [
        ("Gọi 0912 345 678", "Gọi ***5678"),
        ("+84 912 345 678", "***5678"),
        ("SĐT0912345678", "SĐT***5678"),
        ("SDT-0901234567", "SDT-***4567"),
        ("HDB-0901234567", "HDB-***4567"),
        ("phone_0912345678", "phone_***5678"),
        ("cord_466680873cc680577bef gọi 0912345678", "cord_466680873cc680577bef gọi ***5678"),
        ("ONL-261223-123456 0912345678", "ONL-261223-123456 ***5678"),
        ("0912345678 đi giao", "***5678 đi giao"),
        ("0912345678 đ", "***5678 đ"),
        ("0912.345.678 VND", "***5678 VND"),
    ],
)
def test_phone_numbers_are_still_hidden(text: str, cleaned: str) -> None:
    assert sanitize_audit_text(text) == (cleaned, True)


def test_a_session_key_is_still_a_secret() -> None:
    assert sanitize_audit_text("ses_0123456789abcdef0123") == ("[REDACTED_KEY]", True)


def test_amount_fields_keep_their_number_but_not_a_phone() -> None:
    details = {"variance_vnd": "-12345678.00", "system_net_revenue_vnd": "98765432.50", "amount_vnd": 120000}
    raw, redacted = redact_audit_details(details)
    assert (json.loads(raw), redacted) == (details, False)
    raw, redacted = redact_audit_details({"estimated_value_vnd": "0912345678", "note": "98765432.50"})
    assert (json.loads(raw), redacted) == ({"estimated_value_vnd": "***5678", "note": "***3250"}, True)
