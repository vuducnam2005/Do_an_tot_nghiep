"""End-to-end PostgreSQL tests for BANK_TRANSFER_MANUAL static MB VietQR flow & manual refund guard."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import select

from app.core.config import Settings
from app.db.session import session_scope
from app.main import app
from app.core.config import get_settings
from app.modules.audit.models import CentralAuditEvent
from app.modules.commerce.bank_transfer_service import (
    VERIFIED_MB_QR_SHA256,
    get_payment_methods_status,
)
from app.modules.commerce.models import (
    CommerceBankTransferRequest,
    CommerceOrder,
    CommerceReconciliationException,
    CommerceRefund,
)
from app.modules.commerce.reservation_service import expire_overdue_reservations_in_tx
from app.modules.inventory.models import StockBalance
from tests.commerce.conftest import CommerceTestEnv


def _place_pickup_order(
    env: CommerceTestEnv,
    *,
    headers: dict[str, str],
    location_id: str,
    qty: int = 1,
    idemp_key: str,
    payment_method: str | None = "BANK_TRANSFER_MANUAL",
) -> dict:
    r = env.client.put(
        "/api/v1/storefront/cart/items",
        headers=headers,
        json={"product_sku": env.prod_sku, "quantity": qty},
    )
    assert r.status_code == 200, r.text
    body = {
        "location_id": location_id,
        "fulfillment_mode": "PICKUP_IN_STOCK",
        "idempotency_key": idemp_key,
    }
    if payment_method is not None:
        body["payment_method"] = payment_method
    r_ord = env.client.post("/api/v1/storefront/checkout/orders", headers=headers, json=body)
    assert r_ord.status_code == 201, r_ord.text
    return r_ord.json()


def test_qr_asset_and_payment_methods_contract(commerce_env: CommerceTestEnv, tmp_path: Path) -> None:
    env = commerce_env
    # Default runtime Settings exposes strictly BANK_TRANSFER_MANUAL.
    default_settings = Settings()
    assert default_settings.commerce_payment_methods == ("BANK_TRANSFER_MANUAL",)
    assert get_payment_methods_status(default_settings).default_method == "BANK_TRANSFER_MANUAL"

    # Configured endpoint exposes BANK_TRANSFER_MANUAL with verified MB static QR info.
    r_pm = env.client.get("/api/v1/storefront/payment-methods")
    assert r_pm.status_code == 200, r_pm.text
    pm = r_pm.json()
    assert pm["default_method"] == "BANK_TRANSFER_MANUAL"
    manual = next(m for m in pm["methods"] if m["code"] == "BANK_TRANSFER_MANUAL")
    assert manual["enabled"] is True
    assert manual["requires_manual_verification"] is True
    info = manual["bank_info"]
    assert info["bank_bin"] == "970422"
    assert info["bank_short_name"] == "MB"
    assert info["account_number"] == "023620059999"
    assert info["account_name"] == "VU DUC NAM"
    assert info["qr_is_static"] is True
    assert info["has_fixed_amount"] is False
    assert info["has_fixed_memo"] is False
    assert "Chuyển đúng số tiền và nhập nội dung bên dưới" in info["guidance_vi"]

    # QR PNG endpoint returns exact verified lossless crop bytes.
    r_qr = env.client.get("/api/v1/storefront/payments/bank-transfer-qr")
    assert r_qr.status_code == 200
    assert r_qr.headers["content-type"].startswith("image/png")
    assert r_qr.headers["x-content-type-options"] == "nosniff"
    assert hashlib.sha256(r_qr.content).hexdigest() == VERIFIED_MB_QR_SHA256

    # Fail-closed 503 if wrong/unverified QR file or mismatched account is configured.
    fake_qr = tmp_path / "wrong.png"
    fake_qr.write_bytes(b"\x89PNG\r\n\x1a\n" + b"X" * 2048)
    bad_settings = Settings(
        **{
            **env.settings.__dict__,
            "bank_transfer_qr_asset_path": fake_qr,
        }
    )
    app.dependency_overrides[get_settings] = lambda: bad_settings
    try:
        r_bad = env.client.get("/api/v1/storefront/payments/bank-transfer-qr")
        assert r_bad.status_code == 503
    finally:
        app.dependency_overrides[get_settings] = lambda: env.settings

    mismatch_settings = Settings(
        **{
            **env.settings.__dict__,
            "bank_transfer_account_number": "999999999999",
        }
    )
    app.dependency_overrides[get_settings] = lambda: mismatch_settings
    try:
        r_mis = env.client.get("/api/v1/storefront/payments/bank-transfer-qr")
        assert r_mis.status_code == 503
    finally:
        app.dependency_overrides[get_settings] = lambda: env.settings


def test_manual_transfer_lifecycle_isolation_rbac_and_manual_refund(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    # 1. Customer A places order at Store A (120,000 VND, qty 1).
    ord_a = _place_pickup_order(
        env,
        headers=env.customer_a,
        location_id=env.loc_a_pub,
        qty=1,
        idemp_key="btr_ord_a_0001",
    )
    assert ord_a["selected_payment_method"] == "BANK_TRANSFER_MANUAL"
    assert ord_a["total_payable_vnd"] == 120000
    assert ord_a["payment_status"] == "UNPAID"

    # VNPAY attempt is blocked when VNPAY is not in commerce_payment_methods.
    manual_only_settings = Settings(
        **{
            **env.settings.__dict__,
            "commerce_payment_methods": ("BANK_TRANSFER_MANUAL",),
        }
    )
    app.dependency_overrides[get_settings] = lambda: manual_only_settings
    try:
        r_vnp_block = env.client.post(
            f"/api/v1/storefront/orders/{ord_a['order_id']}/payment-attempts",
            headers=env.customer_a,
            json={"env_mode": "sandbox"},
        )
        assert r_vnp_block.status_code == 503
    finally:
        app.dependency_overrides[get_settings] = lambda: env.settings

    # Create bank transfer instruction snapshot.
    r_btr = env.client.post(
        f"/api/v1/storefront/orders/{ord_a['order_id']}/bank-transfer",
        headers=env.customer_a,
    )
    assert r_btr.status_code == 200, r_btr.text
    btr_a = r_btr.json()
    assert btr_a["expected_amount_vnd"] == 120000
    assert btr_a["account_number"] == "023620059999"
    assert btr_a["bank_short_name"] == "MB"
    assert btr_a["transfer_reference"] == ord_a["order_code"]
    assert btr_a["status"] == "AWAITING_TRANSFER"
    orig_expires_at = ord_a["reservation_expires_at"]

    # 2. Customer B cannot read or report Customer A's order/bank transfer!
    assert env.client.get(f"/api/v1/storefront/orders/{ord_a['order_id']}", headers=env.customer_b).status_code == 404
    assert env.client.post(f"/api/v1/storefront/orders/{ord_a['order_id']}/bank-transfer", headers=env.customer_b).status_code == 404
    assert env.client.post(
        f"/api/v1/storefront/orders/{ord_a['order_id']}/bank-transfer/report",
        headers=env.customer_b,
        json={"note": "giả mạo"},
    ).status_code == 404

    # 3. Customer A clicks "Tôi đã chuyển khoản" -> ONLY CUSTOMER_REPORTED, never PAID, no stock deduction, no hold extension!
    r_rep = env.client.post(
        f"/api/v1/storefront/orders/{ord_a['order_id']}/bank-transfer/report",
        headers=env.customer_a,
        json={"note": "Chuyển qua app MB lúc 14:15"},
    )
    assert r_rep.status_code == 200, r_rep.text
    assert r_rep.json()["status"] == "CUSTOMER_REPORTED"
    assert r_rep.json()["status_label_vi"] == "Chờ xác nhận chuyển khoản"

    ord_after_rep = env.client.get(f"/api/v1/storefront/orders/{ord_a['order_id']}", headers=env.customer_a).json()
    assert ord_after_rep["payment_status"] == "PENDING"
    assert ord_after_rep["paid_amount_vnd"] == 0
    assert datetime.fromisoformat(ord_after_rep["reservation_expires_at"]) == datetime.fromisoformat(orig_expires_at)

    with session_scope(env.settings) as s:
        bal_a = s.scalar(
            select(StockBalance).where(
                StockBalance.location_id == env.loc_a_id,
                StockBalance.product_id == env.prod_id,
            )
        )
        assert bal_a is not None
        assert bal_a.on_hand_quantity == 1
        assert bal_a.reserved_quantity == 1

    # 4. Authorization boundaries: customer, branch_staff, and Branch Manager B MUST be denied!
    verify_url = f"/api/v1/commerce/admin/bank-transfers/{btr_a['request_id']}/verify"
    verify_payload = {
        "action": "CONFIRM_RECEIVED",
        "bank_transaction_ref": "FT261215999001",
        "received_amount_vnd": 120000,
        "bank_statement_note": "Đã kiểm tra sao kê MB",
    }
    assert env.client.post(verify_url, headers=env.customer_a, json=verify_payload).status_code in (401, 403)
    assert env.client.post(verify_url, headers=env.staff_a_user, json=verify_payload).status_code == 403
    assert env.client.post(verify_url, headers=env.bm_b_user, json=verify_payload).status_code == 403

    # 5. Branch Manager A (in scope) verifies exact amount -> VERIFIED_PAID, stock deducted once, audit recorded!
    r_ok = env.client.post(verify_url, headers=env.bm_a_user, json=verify_payload)
    assert r_ok.status_code == 200, r_ok.text
    assert r_ok.json()["status"] == "VERIFIED_PAID"
    assert r_ok.json()["order_status"] == "CONFIRMED"
    assert r_ok.json()["payment_status"] == "PAID"

    # Sending the same bank transaction again reports the stored result and adds nothing (W1-01).
    r_replay = env.client.post(verify_url, headers=env.bm_a_user, json=verify_payload)
    assert (r_replay.status_code, r_replay.json()["idempotent_replay"]) == (200, True)
    assert r_replay.json()["received_amount_vnd"] == 120000
    # Another transaction on an already verified transfer is still refused.
    r_second = env.client.post(
        verify_url, headers=env.bm_a_user, json={**verify_payload, "bank_transaction_ref": "FT261215999002"}
    )
    assert (r_second.status_code, r_second.json()["error_code"]) == (409, "BANK_TRANSFER_ALREADY_VERIFIED")

    with session_scope(env.settings) as s:
        bal_a2 = s.scalar(
            select(StockBalance).where(
                StockBalance.location_id == env.loc_a_id,
                StockBalance.product_id == env.prod_id,
            )
        )
        assert bal_a2 is not None
        assert bal_a2.on_hand_quantity == 0
        assert bal_a2.reserved_quantity == 0
        audit_row = s.scalar(
            select(CentralAuditEvent).where(
                CentralAuditEvent.event_action == "BANK_TRANSFER_CONFIRM_RECEIVED",
                CentralAuditEvent.target_id == ord_a["order_id"],
            )
        )
        assert audit_row is not None
        assert audit_row.event_domain == "APPROVAL"

    # 6. Duplicate bank_transaction_ref (case-insensitive trimmed) rejected on another order!
    ord_b = _place_pickup_order(
        env,
        headers=env.customer_b,
        location_id=env.loc_b_pub,
        qty=1,
        idemp_key="btr_ord_b_0001",
    )
    btr_b = env.client.post(
        f"/api/v1/storefront/orders/{ord_b['order_id']}/bank-transfer",
        headers=env.customer_b,
    ).json()
    r_dup = env.client.post(
        f"/api/v1/commerce/admin/bank-transfers/{btr_b['request_id']}/verify",
        headers=env.bm_b_user,
        json={
            "action": "CONFIRM_RECEIVED",
            "bank_transaction_ref": "  ft261215999001  ",
            "received_amount_vnd": 120000,
        },
    )
    assert r_dup.status_code == 409
    assert r_dup.json()["error_code"] == "DUPLICATE_BANK_TRANSACTION_REF"

    # 7. Underpayment routes to RECONCILIATION_REQUIRED without marking PAID or deducting Store B stock!
    r_under = env.client.post(
        f"/api/v1/commerce/admin/bank-transfers/{btr_b['request_id']}/verify",
        headers=env.bm_b_user,
        json={
            "action": "CONFIRM_RECEIVED",
            "bank_transaction_ref": "FT261215999002",
            "received_amount_vnd": 100000,
            "bank_statement_note": "Khách chuyển thiếu 20.000đ",
        },
    )
    assert r_under.status_code == 200, r_under.text
    assert r_under.json()["status"] == "RECONCILIATION_REQUIRED"
    assert r_under.json()["payment_status"] != "PAID"
    with session_scope(env.settings) as s:
        bal_b = s.scalar(
            select(StockBalance).where(
                StockBalance.location_id == env.loc_b_id,
                StockBalance.product_id == env.prod_id,
            )
        )
        assert bal_b is not None
        assert bal_b.on_hand_quantity == 5
        assert bal_b.reserved_quantity == 1

    # 8. Manual refund on ord_a NEVER invokes VNPAY Refund API and requires payout reference!
    with patch("app.modules.commerce.payment_service.resolve_vnpay_config") as mock_vnpay_cfg:
        r_rf = env.client.post(
            f"/api/v1/commerce/admin/orders/{ord_a['order_id']}/refunds",
            headers=env.admin_user,
            json={
                "amount_vnd": 120000,
                "reason_vi": "Hoàn tiền đơn chuyển khoản thủ công",
                "idempotency_key": "manual_rf_key_001",
                "current_password": env.admin_user["password"],
                "env_mode": "sandbox",
            },
        )
        assert r_rf.status_code == 201, r_rf.text
        mock_vnpay_cfg.assert_not_called()
        rf_data = r_rf.json()
        assert rf_data["refund_channel"] == "BANK_TRANSFER_MANUAL"
        assert rf_data["status"] == "APPROVED_PENDING_MANUAL_PAYOUT"

    # Confirm manual payout with step-up + bank voucher reference -> REFUNDED!
    r_pay_out = env.client.post(
        f"/api/v1/commerce/admin/refunds/{rf_data['refund_id']}/confirm-manual-payout",
        headers=env.admin_user,
        json={
            "payout_reference": "MB-REFUND-20261215-01",
            "note_vi": "Đã chuyển trả khách qua MB",
            "current_password": env.admin_user["password"],
        },
    )
    assert r_pay_out.status_code == 200, r_pay_out.text
    assert r_pay_out.json()["status"] == "REFUNDED"
    assert r_pay_out.json()["order_payment_status"] == "REFUNDED"
    with session_scope(env.settings) as s:
        rf_row = s.scalar(select(CommerceRefund).where(CommerceRefund.public_id == rf_data["refund_id"]))
        assert rf_row is not None
        assert rf_row.refund_channel == "BANK_TRANSFER_MANUAL"
        assert rf_row.payout_reference == "MB-REFUND-20261215-01"
        rf_audit = s.scalar(
            select(CentralAuditEvent).where(
                CentralAuditEvent.event_action == "MANUAL_REFUND_PAYOUT_CONFIRMED",
                CentralAuditEvent.target_id == ord_a["order_id"],
            )
        )
        assert rf_audit is not None
        assert rf_audit.event_domain == "APPROVAL"


def test_reported_transfer_still_expires_and_late_transfer_goes_to_exception(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    ord_c = _place_pickup_order(
        env,
        headers=env.customer_a,
        location_id=env.loc_b_pub,
        qty=1,
        idemp_key="btr_ord_expire_001",
    )
    btr_c = env.client.post(
        f"/api/v1/storefront/orders/{ord_c['order_id']}/bank-transfer",
        headers=env.customer_a,
    ).json()
    env.client.post(
        f"/api/v1/storefront/orders/{ord_c['order_id']}/bank-transfer/report",
        headers=env.customer_a,
        json={"note": "Báo đã chuyển nhưng quá hạn"},
    )

    # Simulate reservation deadline passed even though customer reported transfer!
    with session_scope(env.settings) as s:
        from app.modules.commerce.models import CommerceStockReservation

        past = datetime.now(timezone.utc) - timedelta(minutes=2)
        ord_row = s.scalar(select(CommerceOrder).where(CommerceOrder.public_id == ord_c["order_id"]))
        assert ord_row is not None
        ord_row.reservation_expires_at = past
        for rsv in s.scalars(select(CommerceStockReservation).where(CommerceStockReservation.order_id == ord_row.id)):
            rsv.expires_at = past
        s.commit()
        expired_cnt = expire_overdue_reservations_in_tx(s)
        s.commit()
        assert expired_cnt == 1

        ord_chk = s.scalar(select(CommerceOrder).where(CommerceOrder.public_id == ord_c["order_id"]))
        btr_chk = s.scalar(select(CommerceBankTransferRequest).where(CommerceBankTransferRequest.public_id == btr_c["request_id"]))
        assert ord_chk is not None and ord_chk.order_status == "EXPIRED"
        assert btr_chk is not None and btr_chk.status == "EXPIRED"

    # Late bank transfer arriving after expiry MUST route to reconciliation exception, never reopen or deduct stock!
    r_late = env.client.post(
        f"/api/v1/commerce/admin/bank-transfers/{btr_c['request_id']}/verify",
        headers=env.bm_b_user,
        json={
            "action": "CONFIRM_RECEIVED",
            "bank_transaction_ref": "FT261215LATE001",
            "received_amount_vnd": 120000,
        },
    )
    assert r_late.status_code == 200, r_late.text
    assert r_late.json()["status"] == "RECONCILIATION_REQUIRED"
    assert r_late.json()["order_status"] == "EXCEPTION_REVIEW"
    with session_scope(env.settings) as s:
        exc = s.scalar(
            select(CommerceReconciliationException).where(
                CommerceReconciliationException.exception_type == "LATE_BANK_TRANSFER_CANCELLED_OR_EXPIRED"
            )
        )
        assert exc is not None
        bal_b = s.scalar(
            select(StockBalance).where(
                StockBalance.location_id == env.loc_b_id,
                StockBalance.product_id == env.prod_id,
            )
        )
        assert bal_b is not None
        assert bal_b.on_hand_quantity == 5
        assert bal_b.reserved_quantity == 0


def test_cannot_silently_switch_pending_vnpay_to_manual(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    both_settings = Settings(
        **{
            **env.settings.__dict__,
            "commerce_payment_methods": ("BANK_TRANSFER_MANUAL", "VNPAY"),
        }
    )
    app.dependency_overrides[get_settings] = lambda: both_settings
    try:
        ord_v = _place_pickup_order(
            env,
            headers=env.customer_a,
            location_id=env.loc_b_pub,
            qty=1,
            idemp_key="btr_vnpay_guard_01",
            payment_method="VNPAY",
        )
        r_att = env.client.post(
            f"/api/v1/storefront/orders/{ord_v['order_id']}/payment-attempts",
            headers=env.customer_a,
            json={"env_mode": "sandbox"},
        )
        assert r_att.status_code == 201, r_att.text

        # Blocking silent switch from active PENDING VNPAY attempt to manual transfer.
        r_switch = env.client.post(
            f"/api/v1/storefront/orders/{ord_v['order_id']}/bank-transfer",
            headers=env.customer_a,
        )
        assert r_switch.status_code == 409
        assert r_switch.json()["error_code"] == "ACTIVE_VNPAY_ATTEMPT_EXISTS"
    finally:
        app.dependency_overrides[get_settings] = lambda: env.settings
