"""Tests for EMVCo Dynamic VietQR (Techcombank & MB Bank) and SePay official webhook reconciliation."""

from __future__ import annotations

from sqlalchemy import select

from app.core.config import Settings, get_settings
from app.db.session import session_scope
from app.main import app
from app.modules.commerce.bank_transfer_service import _normalize_bank_name_vi
from app.modules.commerce.models import CommerceOrder, CommerceReconciliationException
from app.modules.commerce.vietqr_emvco import (
    build_vietqr_emvco_payload,
    crc16_ccitt_false,
    render_vietqr_png_bytes,
    resolve_bank_bin_from_gateway,
    verify_vietqr_crc,
)
from app.modules.inventory.models import StockBalance
from tests.commerce.conftest import CommerceTestEnv


def _place_order(
    env: CommerceTestEnv,
    *,
    headers: dict[str, str],
    idemp_key: str,
    qty: int = 1,
    location_id: str | None = None,
) -> dict:
    r = env.client.put(
        "/api/v1/storefront/cart/items",
        headers=headers,
        json={"product_sku": env.prod_sku, "quantity": qty},
    )
    assert r.status_code == 200, r.text
    r_ord = env.client.post(
        "/api/v1/storefront/checkout/orders",
        headers=headers,
        json={
            "location_id": location_id or env.loc_b_pub,
            "fulfillment_mode": "PICKUP_IN_STOCK",
            "payment_method": "BANK_TRANSFER_MANUAL",
            "idempotency_key": idemp_key,
        },
    )
    assert r_ord.status_code == 201, r_ord.text
    return r_ord.json()


def test_emvco_vietqr_crc_and_techcombank_payload() -> None:
    # Standard EMVCo CRC-16/CCITT-FALSE check value
    assert crc16_ccitt_false("123456789") == "29B1"

    # Gateway -> official 6-digit NAPAS BIN mapping
    assert resolve_bank_bin_from_gateway("Techcombank") == "970407"
    assert resolve_bank_bin_from_gateway("TCB") == "970407"
    assert resolve_bank_bin_from_gateway("MBBank") == "970422"
    assert resolve_bank_bin_from_gateway("MB") == "970422"
    assert resolve_bank_bin_from_gateway("Vietcombank") == "970436"
    assert resolve_bank_bin_from_gateway("UnknownFakeBank") == "UNKNOWN"

    # Dynamic Techcombank VietQR with exact amount and memo
    payload = build_vietqr_emvco_payload(
        bank_bin="970407",
        account_number="19071040184010",
        amount_vnd=120000,
        memo="ONL-261228-AB12CD",
    )
    assert payload.startswith("000201010212")  # Format 01, Initiation 12 (dynamic)
    assert "A000000727" in payload
    assert "970407" in payload
    assert "19071040184010" in payload
    assert "QRIBFTTA" in payload
    assert "5303704" in payload  # VND
    assert "5406120000" in payload  # Exact amount
    assert "5802VN" in payload
    assert "0815ONL261228AB12CD" in payload  # Compact bank-safe memo
    assert verify_vietqr_crc(payload) is True
    assert verify_vietqr_crc(payload[:-1] + ("0" if payload[-1] != "0" else "1")) is False

    png_bytes, sha256_hex = render_vietqr_png_bytes(payload)
    assert png_bytes.startswith(b"\x89PNG\r\n\x1a\n")
    assert len(png_bytes) > 500
    assert len(sha256_hex) == 64


def test_order_dynamic_vietqr_endpoint_techcombank_and_customer_isolation(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    tcb_settings = Settings(
        **{
            **env.settings.__dict__,
            "bank_transfer_bank_bin": "970407",
            "bank_transfer_bank_short_name": "TCB",
            "bank_transfer_bank_name": "Ngân hàng TMCP Kỹ Thương Việt Nam (Techcombank)",
            "bank_transfer_account_number": "19071040184010",
            "bank_transfer_account_name": "VU DUC NAM",
            "bank_transfer_qr_asset_path": None,
            "bank_transfer_dynamic_qr_enabled": True,
        }
    )
    app.dependency_overrides[get_settings] = lambda: tcb_settings
    try:
        # Payment methods enabled cleanly for Techcombank without needing static MB PNG file
        r_pm = env.client.get("/api/v1/storefront/payment-methods")
        assert r_pm.status_code == 200, r_pm.text
        manual = next(m for m in r_pm.json()["methods"] if m["code"] == "BANK_TRANSFER_MANUAL")
        assert manual["enabled"] is True
        assert manual["bank_info"]["bank_bin"] == "970407"
        assert manual["bank_info"]["account_number"] == "19071040184010"
        assert manual["bank_info"]["supports_dynamic_order_qr"] is True

        # Public fallback static QR endpoint also renders valid PNG for Techcombank
        r_pub_qr = env.client.get("/api/v1/storefront/payments/bank-transfer-qr")
        assert r_pub_qr.status_code == 200
        assert r_pub_qr.content.startswith(b"\x89PNG\r\n\x1a\n")

        # Customer A places order & creates bank transfer instruction
        ord_a = _place_order(env, headers=env.customer_a, idemp_key="tcb_qr_ord_0001")
        order_id = ord_a["order_id"]
        order_code = ord_a["order_code"]

        r_btr = env.client.post(f"/api/v1/storefront/orders/{order_id}/bank-transfer", headers=env.customer_a)
        assert r_btr.status_code == 200, r_btr.text
        btr = r_btr.json()
        assert btr["bank_bin"] == "970407"
        assert btr["account_number"] == "19071040184010"
        assert btr["dynamic_qr_url"] == f"/api/v1/storefront/orders/{order_id}/bank-transfer/qr"
        assert btr["vietqr_payload"] is not None
        assert verify_vietqr_crc(btr["vietqr_payload"]) is True
        assert "970407" in btr["vietqr_payload"]
        assert "19071040184010" in btr["vietqr_payload"]
        assert f"5406{ord_a['total_payable_vnd']}" in btr["vietqr_payload"]
        assert order_code.replace("-", "") in btr["vietqr_payload"]

        # Unauthenticated request rejected (401)
        r_unauth = env.client.get(f"/api/v1/storefront/orders/{order_id}/bank-transfer/qr")
        assert r_unauth.status_code == 401

        # Cross-account isolation: Customer B cannot fetch Customer A's order QR (404)
        r_other = env.client.get(f"/api/v1/storefront/orders/{order_id}/bank-transfer/qr", headers=env.customer_b)
        assert r_other.status_code == 404

        # Owning customer gets valid dynamic VietQR PNG with private no-store headers
        r_qr = env.client.get(f"/api/v1/storefront/orders/{order_id}/bank-transfer/qr", headers=env.customer_a)
        assert r_qr.status_code == 200
        assert r_qr.headers["content-type"].startswith("image/png")
        assert "no-store" in r_qr.headers["cache-control"]
        assert r_qr.headers["x-content-type-options"] == "nosniff"
        assert r_qr.content.startswith(b"\x89PNG\r\n\x1a\n")
    finally:
        app.dependency_overrides[get_settings] = lambda: env.settings


def test_sepay_webhook_security_techcombank_reconciliation_idempotency_and_exceptions(
    commerce_env: CommerceTestEnv,
) -> None:
    env = commerce_env
    # 1. Fail-closed 503 when SEPAY_ENABLED=False (default)
    r_disabled = env.client.post(
        "/api/v1/commerce/payments/sepay/webhook",
        headers={"Authorization": "Apikey any_key"},
        json={
            "id": 1001,
            "gateway": "Techcombank",
            "accountNumber": "19071040184010",
            "transferType": "in",
            "transferAmount": 120000,
            "content": "ONL261228AAAAAA",
        },
    )
    assert r_disabled.status_code == 503

    sepay_secret = "sepay_tcb_live_test_key_9f8e7d6c5b4a"
    tcb_sepay_settings = Settings(
        **{
            **env.settings.__dict__,
            "bank_transfer_bank_bin": "970407",
            "bank_transfer_bank_short_name": "TCB",
            "bank_transfer_bank_name": "Ngân hàng TMCP Kỹ Thương Việt Nam (Techcombank)",
            "bank_transfer_account_number": "19071040184010",
            "bank_transfer_account_name": "VU DUC NAM",
            "bank_transfer_qr_asset_path": None,
            "bank_transfer_dynamic_qr_enabled": True,
            "sepay_enabled": True,
            "sepay_webhook_api_key": sepay_secret,
        }
    )
    app.dependency_overrides[get_settings] = lambda: tcb_sepay_settings
    try:
        # 2. Missing or wrong Authorization header -> 401
        r_no_auth = env.client.post(
            "/api/v1/commerce/payments/sepay/webhook",
            json={
                "id": 1002,
                "gateway": "Techcombank",
                "accountNumber": "19071040184010",
                "transferType": "in",
                "transferAmount": 120000,
                "content": "test",
            },
        )
        assert r_no_auth.status_code == 401

        r_bad_auth = env.client.post(
            "/api/v1/commerce/payments/sepay/webhook",
            headers={"Authorization": "Apikey wrong_secret"},
            json={
                "id": 1003,
                "gateway": "Techcombank",
                "accountNumber": "19071040184010",
                "transferType": "in",
                "transferAmount": 120000,
                "content": "test",
            },
        )
        assert r_bad_auth.status_code == 401

        # 3. Outbound transfer (transferType="out") -> safely ignored with HTTP 200 {"success": true}
        r_out = env.client.post(
            "/api/v1/commerce/payments/sepay/webhook",
            headers={"Authorization": f"Apikey {sepay_secret}"},
            json={
                "id": 1004,
                "gateway": "Techcombank",
                "transactionDate": "2026-12-28 09:20:00",
                "accountNumber": "19071040184010",
                "transferType": "out",
                "transferAmount": 50000,
                "content": "Rut tien",
            },
        )
        assert r_out.status_code == 200, r_out.text
        assert r_out.json()["success"] is True
        assert r_out.json()["ignored"] is True

        # 4. Exact inbound Techcombank transfer with hyphen-stripped memo -> order flips to PAID & stock deducted once
        with session_scope(tcb_sepay_settings) as session:
            bal_before = session.scalar(
                select(StockBalance.on_hand_quantity).where(
                    StockBalance.location_id == env.loc_b_id,
                    StockBalance.product_id == env.prod_id,
                )
            )
            assert bal_before is not None

        ord_exact = _place_order(env, headers=env.customer_a, idemp_key="sepay_tcb_exact_01", qty=1)
        compact_code = ord_exact["order_code"].replace("-", "")
        sepay_payload = {
            "id": 900101,
            "gateway": "Techcombank",
            "transactionDate": "2026-12-28 09:25:12",
            "accountNumber": "19071040184010",
            "subAccount": None,
            "code": compact_code,
            "content": f"CT DEN:123456 {compact_code} thanh toan don hang",
            "transferType": "in",
            "transferAmount": ord_exact["total_payable_vnd"],
            "accumulated": 5250000,
            "referenceCode": "FT26362000111",
        }
        r_paid = env.client.post(
            "/api/v1/commerce/payments/sepay/webhook",
            headers={"Authorization": f"Apikey {sepay_secret}"},
            json=sepay_payload,
        )
        assert r_paid.status_code == 200, r_paid.text
        body_paid = r_paid.json()
        assert body_paid["success"] is True
        assert body_paid["outcome_status"] == "VERIFIED_PAID"
        assert body_paid["payment_status"] == "PAID"
        assert body_paid["order_status"] == "CONFIRMED"
        assert body_paid["idempotent_replay"] is False

        # Verify order auto_reconcile_enabled flag and PAID state from customer view
        r_ord_after = env.client.get(f"/api/v1/storefront/orders/{ord_exact['order_id']}", headers=env.customer_a)
        assert r_ord_after.status_code == 200
        ord_view = r_ord_after.json()
        assert ord_view["payment_status"] == "PAID"
        assert ord_view["order_status"] == "CONFIRMED"
        assert ord_view["bank_transfer"]["auto_reconcile_enabled"] is True

        # 5. Idempotent replay of exact same SePay webhook ID -> HTTP 200 idempotent_replay=True, zero double deduction
        r_replay = env.client.post(
            "/api/v1/commerce/payments/sepay/webhook",
            headers={"Authorization": f"Apikey {sepay_secret}"},
            json=sepay_payload,
        )
        assert r_replay.status_code == 200, r_replay.text
        assert r_replay.json()["success"] is True
        assert r_replay.json()["idempotent_replay"] is True

        with session_scope(tcb_sepay_settings) as session:
            bal_after = session.scalar(
                select(StockBalance.on_hand_quantity).where(
                    StockBalance.location_id == env.loc_b_id,
                    StockBalance.product_id == env.prod_id,
                )
            )
            assert int(bal_after) == int(bal_before) - 1

        # 6. Underpayment -> RECONCILIATION_REQUIRED (never PAID!)
        ord_short = _place_order(env, headers=env.customer_a, idemp_key="sepay_tcb_short_02", qty=1)
        r_short = env.client.post(
            "/api/v1/commerce/payments/sepay/webhook",
            headers={"Authorization": f"Apikey {sepay_secret}"},
            json={
                "id": 900102,
                "gateway": "Techcombank",
                "transactionDate": "2026-12-28 09:26:00",
                "accountNumber": "19071040184010",
                "content": ord_short["order_code"].replace("-", ""),
                "transferType": "in",
                "transferAmount": ord_short["total_payable_vnd"] - 10000,
                "referenceCode": "FT26362000112",
            },
        )
        assert r_short.status_code == 200, r_short.text
        assert r_short.json()["success"] is True
        assert r_short.json()["outcome_status"] == "RECONCILIATION_REQUIRED"
        assert r_short.json()["payment_status"] != "PAID"

        # Dynamic QR for short-paid order automatically encodes the EXACT remaining 10,000 VND!
        r_short_view = env.client.get(f"/api/v1/storefront/orders/{ord_short['order_id']}", headers=env.customer_a)
        assert r_short_view.status_code == 200
        assert "540510000" in r_short_view.json()["bank_transfer"]["vietqr_payload"]

        # 7. Wrong recipient accountNumber -> REJECTED_INVALID_ACCOUNT + ReconciliationException
        ord_wrong_acct = _place_order(env, headers=env.customer_a, idemp_key="sepay_tcb_wrongacct_03", qty=1)
        r_wrong = env.client.post(
            "/api/v1/commerce/payments/sepay/webhook",
            headers={"Authorization": f"Apikey {sepay_secret}"},
            json={
                "id": 900103,
                "gateway": "Techcombank",
                "transactionDate": "2026-12-28 09:27:00",
                "accountNumber": "99998888777766",
                "content": ord_wrong_acct["order_code"].replace("-", ""),
                "transferType": "in",
                "transferAmount": ord_wrong_acct["total_payable_vnd"],
                "referenceCode": "FT26362000113",
            },
        )
        assert r_wrong.status_code == 200, r_wrong.text
        assert r_wrong.json()["success"] is True
        assert r_wrong.json()["outcome_status"] == "REJECTED_INVALID_ACCOUNT"

        with session_scope(tcb_sepay_settings) as session:
            ord_row = session.scalar(
                select(CommerceOrder).where(CommerceOrder.public_id == ord_wrong_acct["order_id"])
            )
            assert ord_row is not None
            assert ord_row.payment_status == "UNPAID"
            exc_row = session.scalar(
                select(CommerceReconciliationException).where(
                    CommerceReconciliationException.exception_type == "BANK_TRANSFER_WRONG_ACCOUNT_OR_CURRENCY"
                )
            )
            assert exc_row is not None
    finally:
        app.dependency_overrides[get_settings] = lambda: env.settings


def test_normalize_bank_name_vi_repairs_cp1252_mojibake_and_edge_cases() -> None:
    mojibake_cp1258 = "Ngân hàng TMCP Quân Đội (MB)".encode("utf-8").decode("cp1258", errors="replace")
    mojibake_latin1 = "Ngân hàng TMCP Quân Đội (MB)".encode("utf-8").decode("latin-1")
    mojibake_observed = "NgĂ¢n hĂ ng TMCP QuĂ¢n Ä á»™i (MB)"
    assert _normalize_bank_name_vi(mojibake_cp1258, "970422") == "Ngân hàng TMCP Quân Đội (MB)"
    assert _normalize_bank_name_vi(mojibake_latin1) == "Ngân hàng TMCP Quân Đội (MB)"
    assert _normalize_bank_name_vi(mojibake_observed, "970422") == "Ngân hàng TMCP Quân Đội (MB)"
    assert _normalize_bank_name_vi(mojibake_observed) == "Ngân hàng TMCP Quân Đội (MB)"
    assert _normalize_bank_name_vi("  Ngân hàng TMCP Quân Đội (MB)  ", "970422") == "Ngân hàng TMCP Quân Đội (MB)"
    assert (
        _normalize_bank_name_vi("Ngân hàng TMCP Kỹ Thương Việt Nam (Techcombank)", "970407")
        == "Ngân hàng TMCP Kỹ Thương Việt Nam (Techcombank)"
    )
    assert _normalize_bank_name_vi("", "970422") == "Ngân hàng TMCP Quân Đội (MB)"
    assert _normalize_bank_name_vi("   ", "") == ""

