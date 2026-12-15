"""Fulfillment state machine (Modes A/B/C/D), one-time pickup code verification, returns/QC & durable Retail sync worker."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import hmac
import json
import secrets
import threading
from typing import Any, Callable

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppServiceError
from app.db.session import session_scope
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic
from app.modules.commerce.models import (
    CommerceOrder,
    CommerceOrderEvent,
    CommerceOrderItem,
    CommerceOrderScheduleHistory,
    CommerceOutboxEvent,
    CommercePickupToken,
    CommerceReconciliationException,
    CommerceReturnLine,
    CommerceReturnRequest,
    CommerceStoreConfig,
)
from app.modules.commerce.reservation_service import (
    expire_overdue_reservations_in_tx,
    release_order_reservations_in_tx,
)
from app.modules.commerce.schemas import AdminFulfillmentTransitionRequest, AdminReturnQcRequest
from app.modules.customers.models import CustomerOrderLink
from app.modules.inventory.models import StockTransfer, StockTransferLine
from app.modules.inventory.service import (
    _append_ledger_and_apply_balance,
    _ensure_and_lock_balances,
)
from app.modules.organization.access import (
    assert_location_id_permitted,
    resolve_user_location_scope_from_session,
)
from app.modules.organization.models import OrgLocation
from app.modules.sales.models import SalesImportBatch, SalesOrder, SalesOrderItem
from app.modules.sales.profiles import resolve_sales_source_profile
from app.modules.sources.security import encrypt_source_secret

_PICKUP_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _pickup_hmac(code: str, settings: Settings) -> str:
    from app.modules.sources.security import _resolve_master_secret_bytes

    key = _resolve_master_secret_bytes(settings)
    return hmac.new(key, code.strip().upper().encode("utf-8"), hashlib.sha256).hexdigest()


def _issue_pickup_token_in_tx(
    session: Session,
    *,
    settings: Settings,
    order: CommerceOrder,
    hold_hours: int = 48,
) -> datetime:
    now = _now()
    expires_at = now + timedelta(hours=hold_hours)
    existing = session.scalar(
        select(CommercePickupToken).where(CommercePickupToken.order_id == order.id)
    )
    if existing is not None:
        existing.status = "REVOKED"
        session.delete(existing)
        session.flush()
    raw_code = "".join(secrets.choice(_PICKUP_ALPHABET) for _ in range(8))
    session.add(
        CommercePickupToken(
            order_id=order.id,
            code_hmac_hash=_pickup_hmac(raw_code, settings),
            code_ciphertext=encrypt_source_secret(raw_code, settings=settings),
            status="ACTIVE",
            failed_attempts=0,
            max_attempts=5,
            expires_at=expires_at,
            created_at=now,
        )
    )
    order.pickup_ready_at = now
    order.pickup_expires_at = expires_at
    return expires_at


def _sync_completed_order_to_sales_in_tx(session: Session, *, order: CommerceOrder) -> SalesOrder | None:
    """Idempotently sync a COMPLETED online order into SalesOrder (single attribution to fulfilling_location_id)."""
    if order.synced_sales_order_id is not None:
        return session.get(SalesOrder, order.synced_sales_order_id)
    existing = session.scalar(
        select(SalesOrder).where(
            SalesOrder.source_namespace == order.source_namespace,
            SalesOrder.external_order_id == order.order_code,
        )
    )
    if existing is not None:
        order.synced_sales_order_id = existing.id
        return existing

    # Keep SANDBOX_TEST checkouts isolated from LIVE REAL_DATA Retail KPIs by accurate classification.
    now = _now()
    sale_date = (order.completed_at or now).date()
    order_items = list(
        session.scalars(
            select(CommerceOrderItem).where(CommerceOrderItem.order_id == order.id)
        )
    )
    grouped: dict[str, dict[str, Any]] = {}
    for it in order_items:
        sku = it.sku_snapshot
        entry = grouped.get(sku)
        qty_i = max(1, int(it.base_quantity))
        rev_d = Decimal(it.line_net_vnd)
        if entry is None:
            grouped[sku] = {
                "product_name": it.product_name_snapshot,
                "category": it.category_snapshot or "Khác",
                "quantity": qty_i,
                "line_revenue": rev_d,
            }
        else:
            entry["quantity"] += qty_i
            entry["line_revenue"] += rev_d
    if not grouped:
        return None

    actor_uid: int | None = session.scalar(
        select(CommercePickupToken.consumed_by_user_id).where(
            CommercePickupToken.order_id == order.id,
            CommercePickupToken.consumed_by_user_id.is_not(None),
        )
    )
    if actor_uid is None:
        actor_uid = session.scalar(
            select(AuthUser.id).where(AuthUser.is_admin.is_(True), AuthUser.is_active.is_(True)).limit(1)
        )
    if actor_uid is None:
        actor_uid = session.scalar(select(AuthUser.id).order_by(AuthUser.id.asc()).limit(1))
    if actor_uid is None:
        return None

    raw_csv = "\n".join(
        f"{order.order_code},{sku},{vals['quantity']},{int(vals['line_revenue'])}"
        for sku, vals in sorted(grouped.items())
    ).encode("utf-8")
    checksum = hashlib.sha256(raw_csv).hexdigest()
    total_qty = sum(int(v["quantity"]) for v in grouped.values())
    total_rev = sum((Decimal(v["line_revenue"]) for v in grouped.values()), Decimal("0")).quantize(Decimal("1"))

    batch = SalesImportBatch(
        public_id=f"imp_{secrets.token_hex(8)}",
        source_namespace=order.source_namespace,
        source_profile=order.source_namespace,
        data_classification=order.data_classification,
        currency="VND",
        original_filename=f"{order.order_code.lower()}.csv",
        file_checksum_sha256=checksum,
        file_size_bytes=max(1, len(raw_csv)),
        raw_artifact_relpath=f"commerce_sync/{order.order_code.lower()}.csv",
        import_status="COMMITTED",
        publish_status="NOT_STARTED",
        file_format="CSV",
        formula_policy="REJECT",
        total_rows=len(grouped),
        valid_rows=len(grouped),
        total_orders_in_file=1,
        new_orders_count=1,
        inserted_orders_count=1,
        inserted_items_count=len(grouped),
        created_by_user_id=int(actor_uid),
        committed_at=now,
        created_at=now,
        updated_at=now,
    )
    session.add(batch)
    session.flush()

    so = SalesOrder(
        public_id=f"ord_{secrets.token_hex(10)}",
        source_namespace=order.source_namespace,
        external_order_id=order.order_code,
        order_date=sale_date,
        channel="ONLINE_STOREFRONT" if order.environment_mode == "LIVE_PRODUCTION" else "ONLINE_SANDBOX_TEST",
        location_id=order.fulfilling_location_id,
        branch_attribution_basis="EXPLICIT_ORDER",
        currency="VND",
        data_classification=order.data_classification,
        item_count=len(grouped),
        total_quantity=total_qty,
        total_revenue=total_rev,
        content_hash_sha256=checksum,
        import_batch_id=batch.id,
        created_at=now,
    )
    session.add(so)
    session.flush()

    for row_idx, (sku, vals) in enumerate(sorted(grouped.items()), start=2):
        qty = int(vals["quantity"])
        rev = Decimal(vals["line_revenue"]).quantize(Decimal("1"))
        unit_net = (rev / Decimal(qty)).quantize(Decimal("1"))
        session.add(
            SalesOrderItem(
                order_id=so.id,
                product_id=sku,
                product_name=vals["product_name"],
                category=vals["category"],
                quantity=qty,
                unit_price=unit_net,
                line_revenue=rev,
                cost_basis_source="UNVERIFIED_MISSING_COST",
                source_row_number=row_idx,
            )
        )
    if order.customer_profile_id is not None:
        dup_link = session.scalar(
            select(CustomerOrderLink.id).where(CustomerOrderLink.sales_order_id == so.id)
        )
        if dup_link is None:
            session.add(
                CustomerOrderLink(
                    public_id=f"col_{secrets.token_hex(10)}",
                    source_namespace=order.source_namespace,
                    customer_id=order.customer_profile_id,
                    sales_order_id=so.id,
                    location_id=order.fulfilling_location_id,
                    link_source="OPERATIONAL_POS_REF",
                    data_classification=order.data_classification,
                )
            )
    order.synced_sales_order_id = so.id
    session.flush()
    return so


def transition_order_fulfillment(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    order_public_id: str,
    payload: AdminFulfillmentTransitionRequest,
) -> dict[str, Any]:
    ns = resolve_sales_source_profile(settings).source_namespace
    scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
    order = session.scalar(
        select(CommerceOrder)
        .where(CommerceOrder.source_namespace == ns, CommerceOrder.public_id == order_public_id)
        .with_for_update()
    )
    if order is None:
        raise AppServiceError(404, "ORDER_NOT_FOUND", "Không tìm thấy đơn hàng online.")
    dest_loc = session.get(OrgLocation, order.fulfilling_location_id)
    if dest_loc is None:
        raise AppServiceError(404, "LOCATION_NOT_FOUND", "Không tìm thấy chi nhánh xử lý.")
    assert_location_id_permitted(scope, dest_loc.public_id)

    now = _now()
    act = payload.action
    cfg = session.scalar(
        select(CommerceStoreConfig).where(
            CommerceStoreConfig.source_namespace == ns,
            CommerceStoreConfig.location_id == dest_loc.id,
        )
    )
    hold_hours = int(cfg.pickup_hold_hours) if cfg else 48

    if act == "CANCEL_UNPAID":
        if order.order_status in ("COMPLETED", "CANCELLED", "EXPIRED") or order.payment_status not in (
            "UNPAID",
            "FAILED",
            "PENDING",
            "NOT_PAYABLE_YET",
        ):
            raise AppServiceError(
                409,
                "CANNOT_CANCEL_PAID_DIRECTLY",
                "Đơn đã thanh toán hoặc đã kết thúc; vui lòng xử lý qua luồng Hủy & Hoàn tiền.",
            )
        release_order_reservations_in_tx(session, order=order, target_status="RELEASED", reason="STAFF_CANCELLED")
        order.order_status = "CANCELLED"
        order.fulfillment_status = "CANCELLED"
        order.cancelled_at = now
        order.cancel_reason = payload.note_vi or "Hủy bởi nhân viên quản trị"
        summary = f"Đã hủy đơn chưa thanh toán: {order.cancel_reason}"
    elif act == "PROPOSE_SCHEDULE":
        if payload.proposed_ready_at is None:
            raise AppServiceError(422, "SCHEDULE_DATE_REQUIRED", "Vui lòng chọn ngày giờ dự kiến sẵn sàng hàng.")
        prop_dt = payload.proposed_ready_at
        if prop_dt.tzinfo is None:
            prop_dt = prop_dt.replace(tzinfo=timezone.utc)
        order.promised_ready_at = prop_dt
        if order.order_status == "DRAFT_PREORDER":
            order.order_status = "AWAITING_CUSTOMER_ACCEPT"
        session.add(
            CommerceOrderScheduleHistory(
                public_id=f"sch_{secrets.token_hex(10)}",
                order_id=order.id,
                proposed_ready_at=prop_dt,
                reason_vi=payload.note_vi or "Cập nhật lịch dự kiến sẵn sàng hàng",
                customer_decision="PENDING",
                created_by_user_id=current_user.id,
                created_at=now,
            )
        )
        summary = f"Đã đề xuất lịch hẹn mới ({prop_dt.strftime('%d/%m/%Y %H:%M')}) chờ khách hàng chấp nhận."
    elif act == "INITIATE_TRANSFER":
        if order.fulfillment_mode != "TRANSFER_PICKUP":
            raise AppServiceError(409, "NOT_TRANSFER_ORDER", "Chỉ áp dụng cho đơn nhận qua điều chuyển chi nhánh.")
        if order.payment_status != "PAID":
            raise AppServiceError(409, "PAYMENT_REQUIRED_BEFORE_TRANSFER", "Cần khách xác nhận lịch và hoàn tất thanh toán trước khi lập phiếu điều chuyển.")
        if not payload.source_location_id:
            raise AppServiceError(422, "SOURCE_LOCATION_REQUIRED", "Vui lòng chọn chi nhánh nguồn điều chuyển.")
        src_loc = session.scalar(
            select(OrgLocation).where(
                OrgLocation.source_namespace == ns,
                OrgLocation.public_id == payload.source_location_id,
                OrgLocation.status == "ACTIVE",
                OrgLocation.is_system_unknown.is_(False),
            )
        )
        if src_loc is None or src_loc.id == dest_loc.id:
            raise AppServiceError(422, "INVALID_SOURCE_LOCATION", "Chi nhánh nguồn không hợp lệ hoặc đã ngừng hoạt động.")
        order.source_location_id = src_loc.id
        if order.linked_transfer_id is None:
            xfer = StockTransfer(
                public_id=f"stx_{secrets.token_hex(10)}",
                source_namespace=ns,
                transfer_code=f"XFR-{order.order_code[-6:]}",
                source_location_id=src_loc.id,
                destination_location_id=dest_loc.id,
                status="DRAFT",
                note=f"Điều chuyển cho đơn online {order.order_code}",
                created_by_user_id=current_user.id,
                created_at=now,
                updated_at=now,
            )
            session.add(xfer)
            session.flush()
            for it in session.scalars(select(CommerceOrderItem).where(CommerceOrderItem.order_id == order.id)):
                session.add(
                    StockTransferLine(
                        transfer_id=xfer.id,
                        product_id=it.product_id,
                        requested_qty=int(it.base_quantity),
                        dispatched_qty=0,
                        received_qty=0,
                    )
                )
            order.linked_transfer_id = xfer.id
        order.fulfillment_status = "WAITING_STOCK_TRANSFER"
        summary = f"Đã lập phiếu điều chuyển liên chi nhánh từ {src_loc.location_name} -> {dest_loc.location_name}. Chưa sẵn sàng nhận cho tới khi nhập kho đích."
    elif act == "START_PREPARING":
        if order.payment_status != "PAID" or order.order_status != "CONFIRMED" or order.fulfillment_status in (
            "READY_FOR_PICKUP",
            "PICKED_UP",
            "HANDED_TO_CARRIER",
            "DELIVERED",
            "CANCELLED",
        ):
            raise AppServiceError(409, "PAYMENT_REQUIRED", "Trạng thái đơn hiện không thể chuyển sang đang chuẩn bị.")
        order.fulfillment_status = "PREPARING"
        summary = "Cửa hàng bắt đầu chuẩn bị đơn hàng."
    elif act == "MARK_READY_FOR_PICKUP":
        if order.fulfillment_mode not in ("PICKUP_IN_STOCK", "TRANSFER_PICKUP", "PREORDER_PICKUP"):
            raise AppServiceError(409, "INVALID_FULFILLMENT_MODE", "Chỉ áp dụng cho đơn nhận tại cửa hàng.")
        if order.payment_status != "PAID" or order.order_status != "CONFIRMED" or order.fulfillment_status not in (
            "PENDING",
            "PREPARING",
            "WAITING_STOCK_TRANSFER",
            "READY_FOR_PICKUP",
            "PICKUP_OVERDUE",
        ):
            raise AppServiceError(409, "PAYMENT_REQUIRED", "Không thể báo sẵn sàng nhận với trạng thái hiện tại của đơn.")
        existing_tok = session.scalar(select(CommercePickupToken).where(CommercePickupToken.order_id == order.id))
        if existing_tok is not None and existing_tok.status == "LOCKED":
            raise AppServiceError(409, "PICKUP_CODE_LOCKED", "Mã nhận đang bị khóa do nhập sai nhiều lần; cần quản trị mở khóa.")
        if order.fulfillment_mode == "TRANSFER_PICKUP":
            if order.linked_transfer_id is None:
                raise AppServiceError(409, "TRANSFER_NOT_INITIATED", "Cần lập và hoàn tất nhập phiếu điều chuyển trước khi sẵn sàng nhận.")
            xfer = session.get(StockTransfer, order.linked_transfer_id)
            if xfer is None or xfer.status != "RECEIVED":
                raise AppServiceError(
                    409,
                    "TRANSFER_NOT_RECEIVED",
                    "Hàng điều chuyển vẫn đang vận chuyển hoặc chưa nhập kho tại chi nhánh đích.",
                )
        order.fulfillment_status = "READY_FOR_PICKUP"
        _issue_pickup_token_in_tx(session, settings=settings, order=order, hold_hours=hold_hours)
        summary = "Đơn hàng đã sẵn sàng tại quầy và đã cấp mã nhận dùng một lần cho khách."
    elif act == "PACK_READY_TO_SHIP":
        if (
            order.payment_status != "PAID"
            or order.fulfillment_mode != "DELIVERY"
            or order.order_status != "CONFIRMED"
            or order.fulfillment_status in ("HANDED_TO_CARRIER", "DELIVERED", "CANCELLED")
        ):
            raise AppServiceError(409, "INVALID_FULFILLMENT_TRANSITION", "Chỉ áp dụng cho đơn giao hàng đã thanh toán đang chờ đóng gói.")
        order.fulfillment_status = "PACKED_READY_TO_SHIP"
        summary = "Đơn hàng đã đóng gói sẵn sàng bàn giao đơn vị vận chuyển."
    elif act == "HAND_TO_CARRIER":
        if order.fulfillment_status not in ("PACKED_READY_TO_SHIP", "DELIVERY_FAILED") or order.payment_status != "PAID":
            raise AppServiceError(409, "INVALID_FULFILLMENT_TRANSITION", "Đơn cần đóng gói và thanh toán trước khi bàn giao vận chuyển.")
        order.carrier_name = (payload.carrier_name or "Giao nhận nội bộ").strip()[:80]
        order.tracking_code = (payload.tracking_code or "").strip()[:80] or None
        order.fulfillment_status = "HANDED_TO_CARRIER"
        order.delivery_attempt_count = int(order.delivery_attempt_count) + 1
        summary = f"Đã bàn giao vận chuyển thủ công ({order.carrier_name}{' - ' + order.tracking_code if order.tracking_code else ''})."
    elif act == "MARK_DELIVERED":
        if order.fulfillment_status != "HANDED_TO_CARRIER":
            raise AppServiceError(409, "INVALID_FULFILLMENT_TRANSITION", "Đơn chưa ở trạng thái đang giao.")
        order.fulfillment_status = "DELIVERED"
        order.order_status = "COMPLETED"
        order.completed_at = now
        session.add(
            CommerceOutboxEvent(
                public_id=f"cout_{secrets.token_hex(10)}",
                source_namespace=ns,
                event_type="ORDER_COMPLETED_SYNC_SALES",
                aggregate_type="COMMERCE_ORDER",
                aggregate_id=order.public_id,
                dedup_key=f"sync_sales:{order.public_id}",
                payload_json=json.dumps({"order_code": order.order_code}),
                status="PENDING",
                next_retry_at=now,
                created_at=now,
            )
        )
        summary = "Xác nhận đã giao hàng thành công. Đã đưa đơn vào hàng đợi đồng bộ doanh thu Retail."
    elif act == "MARK_DELIVERY_FAILED":
        if order.fulfillment_status != "HANDED_TO_CARRIER":
            raise AppServiceError(409, "INVALID_FULFILLMENT_TRANSITION", "Đơn chưa ở trạng thái đang giao.")
        order.fulfillment_status = "DELIVERY_FAILED"
        order.last_delivery_failure_reason = (payload.note_vi or "Không liên hệ được người nhận")[:255]
        # Never auto-restock on failed delivery before physical return QC!
        summary = f"Giao thất bại (lần {order.delivery_attempt_count}): {order.last_delivery_failure_reason}. Chưa nhập lại kho khi hàng chưa hoàn về kiểm tra."
    else:
        raise AppServiceError(422, "UNKNOWN_ACTION", "Thao tác không hợp lệ.")

    order.version = int(order.version) + 1
    order.updated_at = now
    session.add(
        CommerceOrderEvent(
            order_id=order.id,
            actor_type="STAFF",
            actor_ref_id=current_user.username,
            event_type=f"FULFILLMENT_{act}",
            summary_vi=summary,
            created_at=now,
        )
    )
    session.commit()
    return {
        "order_id": order.public_id,
        "order_status": order.order_status,
        "payment_status": order.payment_status,
        "fulfillment_status": order.fulfillment_status,
        "pickup_ready_at": order.pickup_ready_at.isoformat() if order.pickup_ready_at else None,
        "summary_vi": summary,
    }


def verify_one_time_pickup_code(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    order_public_id: str,
    supplied_code: str,
) -> dict[str, Any]:
    """Rate-limited, constant-time one-time pickup verification completing handover without exposing extra PII."""
    ns = resolve_sales_source_profile(settings).source_namespace
    scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
    order = session.scalar(
        select(CommerceOrder)
        .where(CommerceOrder.source_namespace == ns, CommerceOrder.public_id == order_public_id)
        .with_for_update()
    )
    if order is None:
        raise AppServiceError(404, "ORDER_NOT_FOUND", "Không tìm thấy đơn hàng.")
    loc = session.get(OrgLocation, order.fulfilling_location_id)
    if loc is not None:
        assert_location_id_permitted(scope, loc.public_id)
    if order.payment_status != "PAID" or order.fulfillment_status not in ("READY_FOR_PICKUP", "PICKUP_OVERDUE"):
        raise AppServiceError(409, "ORDER_NOT_READY_FOR_PICKUP", "Đơn hàng hiện chưa ở trạng thái sẵn sàng bàn giao.")

    tok = session.scalar(
        select(CommercePickupToken).where(CommercePickupToken.order_id == order.id).with_for_update()
    )
    now = _now()
    if tok is None or tok.status == "REVOKED":
        raise AppServiceError(409, "PICKUP_CODE_MISSING", "Đơn hàng chưa có mã nhận hợp lệ.")
    if tok.status == "CONSUMED":
        raise AppServiceError(409, "PICKUP_CODE_ALREADY_USED", "Mã nhận hàng này đã được sử dụng trước đó.")
    if tok.status == "LOCKED":
        raise AppServiceError(429, "PICKUP_CODE_LOCKED", "Mã nhận bị khóa tạm do nhập sai quá số lần cho phép.")
    exp = tok.expires_at.replace(tzinfo=timezone.utc) if tok.expires_at.tzinfo is None else tok.expires_at
    if exp <= now:
        tok.status = "EXPIRED"
        session.commit()
        raise AppServiceError(409, "PICKUP_CODE_EXPIRED", "Mã nhận hàng đã hết hạn. Vui lòng cấp lại sau khi khách đổi lịch.")

    expected_hash = tok.code_hmac_hash
    actual_hash = _pickup_hmac(supplied_code, settings)
    if not hmac.compare_digest(expected_hash, actual_hash):
        tok.failed_attempts = int(tok.failed_attempts) + 1
        if tok.failed_attempts >= int(tok.max_attempts):
            tok.status = "LOCKED"
        session.commit()
        raise AppServiceError(
            403,
            "PICKUP_CODE_INVALID",
            f"Mã nhận hàng không chính xác (đã thử {tok.failed_attempts}/{tok.max_attempts} lần).",
        )

    tok.status = "CONSUMED"
    tok.consumed_at = now
    tok.consumed_by_user_id = current_user.id
    order.fulfillment_status = "PICKED_UP"
    order.order_status = "COMPLETED"
    order.completed_at = now
    order.version = int(order.version) + 1
    order.updated_at = now
    session.add(
        CommerceOrderEvent(
            order_id=order.id,
            actor_type="STAFF",
            actor_ref_id=current_user.username,
            event_type="PICKUP_VERIFIED_COMPLETED",
            summary_vi="Đã xác thực mã nhận dùng một lần và hoàn tất bàn giao đơn hàng.",
            created_at=now,
        )
    )
    session.add(
        CommerceOutboxEvent(
            public_id=f"cout_{secrets.token_hex(10)}",
            source_namespace=ns,
            event_type="ORDER_COMPLETED_SYNC_SALES",
            aggregate_type="COMMERCE_ORDER",
            aggregate_id=order.public_id,
            dedup_key=f"sync_sales:{order.public_id}",
            payload_json=json.dumps({"order_code": order.order_code}),
            status="PENDING",
            next_retry_at=now,
            created_at=now,
        )
    )
    session.commit()
    return {
        "order_id": order.public_id,
        "order_code": order.order_code,
        "order_status": order.order_status,
        "fulfillment_status": order.fulfillment_status,
        "verified": True,
    }


def review_return_qc(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    return_public_id: str,
    payload: AdminReturnQcRequest,
) -> dict[str, Any]:
    """Review return request & inspect physical goods before restocking (never refunds money automatically)."""
    ns = resolve_sales_source_profile(settings).source_namespace
    scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
    ret = session.scalar(
        select(CommerceReturnRequest)
        .where(CommerceReturnRequest.source_namespace == ns, CommerceReturnRequest.public_id == return_public_id)
        .with_for_update()
    )
    if ret is None:
        raise AppServiceError(404, "RETURN_NOT_FOUND", "Không tìm thấy yêu cầu hủy/đổi trả.")
    loc = session.get(OrgLocation, ret.location_id)
    if loc is not None:
        assert_location_id_permitted(scope, loc.public_id)

    if ret.status != "REQUESTED":
        raise AppServiceError(409, "RETURN_ALREADY_REVIEWED", "Yêu cầu hủy/đổi trả này đã được kiểm hàng trước đó.")
    now = _now()
    if not payload.approve:
        ret.status = "REJECTED"
        ret.staff_note = payload.staff_note
        ret.reviewed_by_user_id = current_user.id
        ret.updated_at = now
        session.commit()
        return {"return_id": ret.public_id, "status": ret.status}

    lines = list(
        session.scalars(
            select(CommerceReturnLine).where(CommerceReturnLine.return_request_id == ret.id)
        )
    )
    disp_by_line_id: dict[int, str] = {}
    disp_by_oi_id: dict[int, str] = {}
    for d in payload.line_dispositions:
        if not isinstance(d, dict):
            continue
        raw_disp = str(d.get("qc_disposition", "PENDING_QC"))
        if raw_disp == "DAMAGED_QUARANTINE":
            raw_disp = "QUARANTINE_DAMAGED"
        if "return_line_id" in d:
            disp_by_line_id[int(d["return_line_id"])] = raw_disp
        if "order_item_id" in d:
            disp_by_oi_id[int(d["order_item_id"])] = raw_disp
    order = session.get(CommerceOrder, ret.order_id)
    approved_total = Decimal("0")
    for ln in lines:
        oi = session.get(CommerceOrderItem, ln.order_item_id)
        approved_total += Decimal(getattr(ln, "line_refund_estimate_vnd", Decimal("0")))
        disp = disp_by_line_id.get(int(ln.id), disp_by_oi_id.get(int(ln.order_item_id), ln.qc_disposition))
        if disp not in ("RESTOCK_SELLABLE", "QUARANTINE_DAMAGED", "NO_PHYSICAL_RETURN", "PENDING_QC"):
            disp = "QUARANTINE_DAMAGED"
        ln.qc_disposition = disp
        # Only RESTOCK_SELLABLE posts back into sellable StockBalance!
        if disp == "RESTOCK_SELLABLE" and ln.restocked_quantity == 0 and oi is not None and order is not None and order.stock_deducted:
            base_restock = int(Decimal(ln.quantity) * Decimal(str(oi.unit_conversion_factor)))
            locked = _ensure_and_lock_balances(
                session,
                source_namespace=ns,
                pairs=[(int(ret.location_id), int(oi.product_id))],
                now=now,
            )
            bal = locked[(int(ret.location_id), int(oi.product_id))]
            _append_ledger_and_apply_balance(
                session,
                balance=bal,
                movement_type="CUSTOMER_RETURN_RESTOCK",
                quantity_delta=base_restock,
                reference_doc_type="CUSTOMER_RETURN",
                reference_doc_id=ret.public_id,
                reference_code=ret.public_id[:48],
                reason=f"Nhập lại hàng đạt QC từ yêu cầu trả {ret.public_id}",
                actor_user_id=current_user.id,
                occurred_at=now,
                idempotency_key=f"com_ret_in:{ret.public_id}:{ln.id}"[:64],
            )
            ln.restocked_quantity = int(ln.quantity)
            oi.returned_quantity = min(int(oi.quantity), int(oi.returned_quantity) + int(ln.quantity))

    ret.status = "QC_COMPLETED"
    ret.approved_refund_vnd = approved_total
    ret.staff_note = payload.staff_note
    ret.reviewed_by_user_id = current_user.id
    ret.updated_at = now
    session.commit()
    return {
        "return_id": ret.public_id,
        "status": ret.status,
        "approved_refund_vnd": int(ret.approved_refund_vnd),
        "note_vi": "Đã hoàn tất kiểm tra hàng hoàn; tiền hoàn cần được phê duyệt và thực thi riêng.",
    }


def process_commerce_outbox_batch(session: Session, *, limit: int = 50) -> dict[str, int]:
    """Process due durable outbox events idempotently + expire reservations + flag overdue pickups."""
    now = _now()
    expired_resv = expire_overdue_reservations_in_tx(session, limit=limit)

    # Flag overdue READY_FOR_PICKUP orders honestly without marking delivered or forfeiting money!
    overdue_pickups = 0
    for ord_row in session.scalars(
        select(CommerceOrder)
        .where(
            CommerceOrder.fulfillment_status == "READY_FOR_PICKUP",
            CommerceOrder.pickup_expires_at.is_not(None),
            CommerceOrder.pickup_expires_at <= now,
        )
        .limit(limit)
        .with_for_update(skip_locked=True)
    ):
        ord_row.fulfillment_status = "PICKUP_OVERDUE"
        ord_row.updated_at = now
        session.add(
            CommerceOrderEvent(
                order_id=ord_row.id,
                actor_type="SYSTEM",
                event_type="PICKUP_OVERDUE",
                summary_vi="Quá thời hạn giữ tại quầy; chờ khách đổi lịch hoặc hủy hoàn tiền theo chính sách (không tự coi là đã giao).",
                created_at=now,
            )
        )
        overdue_pickups += 1

    processed = 0
    failed = 0
    due_events = list(
        session.scalars(
            select(CommerceOutboxEvent)
            .where(
                CommerceOutboxEvent.status.in_(("PENDING", "FAILED_RETRY")),
                CommerceOutboxEvent.next_retry_at <= now,
            )
            .order_by(CommerceOutboxEvent.id.asc())
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
    )
    for ev in due_events:
        ev.status = "PROCESSING"
        ev.attempt_count = int(ev.attempt_count) + 1
        ev.lease_token = secrets.token_hex(12)
        ev.lease_expires_at = now + timedelta(seconds=60)
        try:
            if ev.event_type == "ORDER_COMPLETED_SYNC_SALES":
                order = session.scalar(
                    select(CommerceOrder).where(CommerceOrder.public_id == ev.aggregate_id)
                )
                if order is not None:
                    _sync_completed_order_to_sales_in_tx(session, order=order)
            ev.status = "DONE"
            ev.processed_at = now
            ev.last_error = None
            processed += 1
        except Exception as exc:
            ev.last_error = str(exc)[:450]
            if ev.attempt_count >= int(ev.max_attempts):
                ev.status = "DEAD_LETTER"
            else:
                ev.status = "FAILED_RETRY"
                ev.next_retry_at = now + timedelta(seconds=min(300, 15 * ev.attempt_count))
            failed += 1
    session.commit()
    return {
        "expired_reservations": expired_resv,
        "overdue_pickups": overdue_pickups,
        "outbox_processed": processed,
        "outbox_failed": failed,
    }


def compute_admin_commerce_kpis(session: Session, *, settings: Settings, current_user: AuthUserPublic) -> dict[str, Any]:
    """Return strictly separated Commerce KPIs (Placed / Paid / Settled / Pending Liability / Completed Revenue / Refunds)."""
    ns = resolve_sales_source_profile(settings).source_namespace
    scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
    stmt = select(CommerceOrder).where(CommerceOrder.source_namespace == ns)
    if scope.enforced and not scope.has_all_access:
        if not scope.allowed_location_ids:
            return {
                "orders_placed_count": 0,
                "paid_collected_vnd": 0,
                "settled_amount_vnd": 0,
                "pending_fulfillment_liability_vnd": 0,
                "completed_revenue_vnd": 0,
                "refunded_total_vnd": 0,
                "gateway_fees_vnd": 0,
                "open_exceptions_count": 0,
                "sandbox_orders_count": 0,
                "live_orders_count": 0,
            }
        stmt = stmt.where(CommerceOrder.fulfilling_location_id.in_(scope.allowed_location_ids))
    orders = list(session.scalars(stmt).all())
    open_exc_stmt = select(func.count(CommerceReconciliationException.id)).where(
        CommerceReconciliationException.source_namespace == ns,
        CommerceReconciliationException.status.in_(("OPEN", "IN_REVIEW")),
    )
    if scope.enforced and not scope.has_all_access:
        open_exc_stmt = open_exc_stmt.join(
            CommerceOrder, CommerceOrder.id == CommerceReconciliationException.order_id
        ).where(CommerceOrder.fulfilling_location_id.in_(scope.allowed_location_ids))
    open_exc = int(session.scalar(open_exc_stmt) or 0)
    return {
        "orders_placed_count": len(orders),
        "paid_collected_vnd": int(sum(Decimal(o.paid_amount_vnd) for o in orders)),
        "settled_amount_vnd": int(sum(Decimal(o.settled_amount_vnd) for o in orders)),
        "pending_fulfillment_liability_vnd": int(
            sum(
                max(Decimal("0"), Decimal(o.paid_amount_vnd) - Decimal(o.refunded_amount_vnd))
                for o in orders
                if o.order_status not in ("COMPLETED", "CANCELLED", "EXPIRED")
            )
        ),
        "completed_revenue_vnd": int(
            sum(Decimal(o.total_payable_vnd) for o in orders if o.order_status == "COMPLETED")
        ),
        "refunded_total_vnd": int(sum(Decimal(o.refunded_amount_vnd) for o in orders)),
        "gateway_fees_vnd": int(sum(Decimal(o.gateway_fee_vnd) for o in orders)),
        "open_exceptions_count": open_exc,
        "sandbox_orders_count": sum(1 for o in orders if o.environment_mode == "SANDBOX_TEST"),
        "live_orders_count": sum(1 for o in orders if o.environment_mode == "LIVE_PRODUCTION"),
    }


class CommerceOutboxWorker:
    """Lightweight daemon thread sweeping reservation expiry, overdue pickups & durable SalesOrder sync."""

    def __init__(self, settings_getter: Callable[[], Settings]) -> None:
        self._settings_getter = settings_getter
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        settings = self._settings_getter()
        if not settings.commerce_worker_enabled or not settings.database_url.strip():
            return
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, name="commerce-outbox-worker", daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 5.0) -> None:
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=timeout)
            self._thread = None

    def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                settings = self._settings_getter()
                if settings.database_url.strip():
                    with session_scope(settings) as session:
                        process_commerce_outbox_batch(session, limit=25)
            except Exception:
                pass
            self._stop_event.wait(timeout=max(1.0, float(self._settings_getter().commerce_worker_poll_interval_seconds)))
