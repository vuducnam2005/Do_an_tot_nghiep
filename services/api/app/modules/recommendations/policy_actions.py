"""Write side of the policy board: one approval turns a card into draft documents or a decision with a task.

Nothing here orders goods or moves stock. Drafts still go through the purchasing and inventory screens.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
import secrets

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import (
    AppServiceError,
    InvalidReplenishmentOperationError,
    ReplenishmentConflictError,
    RolePermissionDeniedError,
)
from app.modules.realtime.pulse_engine import emit_realtime_pulse
from app.db.session import session_scope
from app.modules.audit.writer import record_central_audit_event_safe
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic
from app.modules.commerce.bundle_service import invalidate_bundle_cache
from app.modules.commerce.closed_loop_service import approve_expiry_markdown_offer
from app.modules.commerce.models import CommerceExpiryMarkdownOffer
from app.modules.commerce.schemas import AdminExpiryMarkdownApproveRequest
from app.modules.commerce.search_utils import invalidate_catalog_cache
from app.modules.commerce.storefront_recommender import invalidate_storefront_recommendation_cache
from app.modules.inventory.lot_models import InventoryLot
from app.modules.inventory.lot_service import business_today_vn
from app.modules.inventory.models import StockBalance, StockTransfer
from app.modules.marketing.models import (
    MarketingCampaign,
    MarketingCampaignLocation,
    MarketingCampaignTarget,
)
from app.modules.messaging.models import MsgPolicyDirective
from app.modules.messaging.realtime import notify_messaging_subscribers
from app.modules.organization.access import (
    assert_location_id_permitted,
    resolve_user_location_scope_from_session,
)
from app.modules.organization.models import OrgLocation
from app.modules.organization.service import ensure_org_baseline_for_namespace
from app.modules.products.models import Product, ProductPriceAudit
from app.modules.recommendations.decision_schemas import (
    CreateDecisionProposalRequest,
    DecisionProposalType,
    DecisionScopeFilters,
)
from app.modules.recommendations.decision_service import create_decision_proposal
from app.modules.recommendations.models import DecisionOutcomeEvaluation, DecisionProposal
from app.modules.recommendations.policy_board import (
    can_approve_policies,
    find_row,
    pending_and_running,
    visible_plans,
    visible_proposals,
)
from app.modules.recommendations.policy_cards import (
    PROPOSAL_STATUS_VI,
    build_card,
    conflicts_of,
    plan_document,
    policy_key,
    proposal_document,
    purchase_document,
    transfer_document,
)
from app.modules.recommendations.policy_rows import PolicyData, PolicyRow, load_policy_data
from app.modules.recommendations.policy_schemas import (
    PipelineStage,
    PolicyDecisionRequest,
    PolicyDecisionResponse,
    PolicyDocument,
    PolicyPipelineItem,
    PolicyPipelineResponse,
    PolicyPriceRevertRequest,
    PolicyPriceRevertResponse,
)
from app.modules.purchasing.models import PurchaseOrder
from app.modules.replenishment.models import ReplenishmentPlan, ReplenishmentPlanLine
from app.modules.replenishment.schemas import (
    AdjustReplenishmentPlanRequest,
    ApproveReplenishmentPlanRequest,
    CreateReplenishmentPlanRequest,
    ReplenishmentLineAdjustmentInput,
    ReplenishmentPlanDetailResponse,
)
from app.modules.replenishment.service import (
    adjust_replenishment_plan,
    approve_replenishment_plan,
    create_replenishment_plan,
)
from app.modules.sales.profiles import resolve_sales_source_profile

PROPOSAL_TYPE: dict[str, DecisionProposalType] = {
    "RAISE_MIN_STOCK": "ASSORTMENT_FOCUS",
    "CLEAR_STOCK": "PRICE_ADJUSTMENT",
    "REVIEW_PRICE": "PRICE_ADJUSTMENT",
}
TASK_DUE_DAYS = 3
ALL_LOCATIONS_LABEL_VI = "Toàn chuỗi"


def decide_policy(
    settings: Settings, current_user: AuthUserPublic, payload: PolicyDecisionRequest, *, approve: bool
) -> PolicyDecisionResponse:
    """Approve a card (drafts or a task are created) or send it to someone who can."""
    ns = resolve_sales_source_profile(settings).source_namespace
    with session_scope(settings) as session:
        ensure_org_baseline_for_namespace(session, source_namespace=ns, settings=settings)
        session.commit()
        if not payload.location_id:
            raise InvalidReplenishmentOperationError("Cần chọn cơ sở cho chính sách này.")
        scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
        assert_location_id_permitted(scope, payload.location_id)
        # Two people pressing at the same moment take turns; the second one then sees the first one's documents
        session.execute(
            select(
                func.pg_advisory_xact_lock(
                    func.hashtextextended(f"policy:{ns}:{payload.location_id}:{payload.product_id}", 0)
                )
            )
        )
        if payload.kind == "RESTOCK":
            return _decide_restock(session, settings, current_user, payload, ns=ns, approve=approve)
        return _decide_proposal(session, settings, current_user, payload, ns=ns, approve=approve)


def _load_row(
    session: Session, settings: Settings, current_user: AuthUserPublic, payload: PolicyDecisionRequest
) -> tuple[PolicyData, PolicyRow]:
    data = load_policy_data(
        session,
        settings=settings,
        current_user=current_user,
        location_id=payload.location_id,
        horizon_days=payload.horizon_days,
        service_level=payload.service_level,
    )
    row = find_row(data, kind=payload.kind, product_id=payload.product_id, location_id=payload.location_id)
    if row is None:
        raise ReplenishmentConflictError(
            "Tình hình tồn kho đã thay đổi, mặt hàng này không còn cần chính sách vừa chọn. Vui lòng tải lại.",
            error_code="POLICY_NO_LONGER_NEEDED",
        )
    if conflicts_of(row) and not payload.acknowledge_conflicts:
        raise ReplenishmentConflictError(
            "Mặt hàng đang có cảnh báo cận hạn hoặc bán dưới giá vốn. Cần xác nhận đã xem cảnh báo trước khi duyệt.",
            error_code="POLICY_CONFLICT_NOT_ACKNOWLEDGED",
        )
    return data, row


def _decide_restock(
    session: Session,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: PolicyDecisionRequest,
    *,
    ns: str,
    approve: bool,
) -> PolicyDecisionResponse:
    create_key = f"pb:{payload.idempotency_key}"
    earlier = session.scalar(
        select(ReplenishmentPlan).where(
            ReplenishmentPlan.source_namespace == ns, ReplenishmentPlan.create_idempotency_key == create_key
        )
    )
    if earlier is not None:
        _assert_same_request(session, earlier, payload)
        return PolicyDecisionResponse(
            outcome="APPROVED" if earlier.status == "APPROVED" else "SUBMITTED",
            replayed=True,
            message_vi="Yêu cầu này đã được xử lý trước đó.",
            documents=_plan_documents(session, earlier),
        )

    _, row = _load_row(session, settings, current_user, payload)
    waiting = session.scalar(
        select(ReplenishmentPlan)
        .join(ReplenishmentPlanLine, ReplenishmentPlanLine.plan_id == ReplenishmentPlan.id)
        .join(OrgLocation, OrgLocation.id == ReplenishmentPlanLine.destination_location_id)
        .where(
            ReplenishmentPlan.source_namespace == ns,
            ReplenishmentPlan.status == "PENDING_APPROVAL",
            OrgLocation.public_id == row.location_id,
            ReplenishmentPlanLine.external_product_id_snapshot == row.product_id,
        )
        .limit(1)
    )
    if waiting is not None:
        raise ReplenishmentConflictError(
            f"Mặt hàng này đã có đề xuất {waiting.plan_code} đang chờ phê duyệt.",
            error_code="POLICY_ALREADY_SUBMITTED",
        )

    plan, _ = create_replenishment_plan(
        session,
        settings=settings,
        current_user=current_user,
        payload=CreateReplenishmentPlanRequest(
            title=f"Bổ sung {row.product_name} — {row.location_name}"[:180],
            target_location_id=row.location_id,
            product_id=row.product_id,
            review_horizon_days=7 if int(payload.horizon_days) == 1 else payload.horizon_days,
            target_service_level=payload.service_level,
            notes=payload.note,
            submit_immediately=not approve,
            idempotency_key=create_key,
        ),
        commit=False,
    )
    line = plan.lines[0] if plan.lines else None
    if line is None or plan.actionable_lines_count == 0:
        raise ReplenishmentConflictError(
            "Mặt hàng này chưa đủ căn cứ để lập phiếu, hoặc phần thiếu đã có phiếu khác.",
            error_code="POLICY_NO_LONGER_NEEDED",
        )
    moved = line.system_suggested_transfer_base_qty or 0
    bought = line.system_suggested_buy_purchase_qty or 0
    wanted_move = moved if payload.transfer_base_qty is None else payload.transfer_base_qty
    wanted_buy = bought if payload.buy_purchase_qty is None else payload.buy_purchase_qty
    if wanted_move + wanted_buy == 0:
        raise InvalidReplenishmentOperationError(
            "Cần ít nhất một số lượng lớn hơn 0 để lập phiếu.", error_code="POLICY_EMPTY_QUANTITY"
        )
    if (wanted_move, wanted_buy) != (moved, bought):
        reason = payload.note or "Điều chỉnh số lượng khi duyệt"
        plan = adjust_replenishment_plan(
            session,
            settings=settings,
            current_user=current_user,
            plan_id=plan.plan_id,
            payload=AdjustReplenishmentPlanRequest(
                expected_version=plan.current_version,
                change_note=reason if len(reason) >= 3 else f"Ghi chú: {reason}",
                adjustments=[
                    ReplenishmentLineAdjustmentInput(
                        line_id=str(line.line_id),
                        manager_transfer_base_qty=wanted_move,
                        manager_buy_purchase_qty=wanted_buy,
                        override_reason=reason if len(reason) >= 3 else f"Ghi chú: {reason}",
                    )
                ],
            ),
            commit=False,
        )
    if approve:
        plan, _ = approve_replenishment_plan(
            session,
            settings=settings,
            current_user=current_user,
            plan_id=plan.plan_id,
            payload=ApproveReplenishmentPlanRequest(
                expected_version=plan.current_version,
                idempotency_key=f"pb:{payload.idempotency_key}",
                decision_reason=payload.note,
                create_drafts_immediately=True,
            ),
            commit=False,
        )
    _audit_plan(session, ns=ns, plan=plan, row=row, current_user=current_user, approved=approve)
    if approve:
        _mark_alert_handled(session, ns=ns, current_user=current_user, row=row, code=plan.plan_code)
    stored = session.scalar(select(ReplenishmentPlan).where(ReplenishmentPlan.public_id == plan.plan_id))
    assert stored is not None
    documents = _plan_documents(session, stored)
    session.commit()
    notify_messaging_subscribers()
    return PolicyDecisionResponse(
        outcome="APPROVED" if approve else "SUBMITTED",
        message_vi=(
            "Đã tạo phiếu nháp và gửi chính sách cho quản lý cơ sở. "
            "Hàng chưa được đặt hay chuyển cho tới khi xử lý phiếu."
            if approve
            else "Đã gửi đề xuất chờ phê duyệt."
        ),
        documents=documents,
    )


def _mark_alert_handled(
    session: Session, *, ns: str, current_user: AuthUserPublic, row: PolicyRow, code: str
) -> None:
    from app.modules.alerts.policy_signals import acknowledge_policy_alert

    acknowledge_policy_alert(
        session,
        source_namespace=ns,
        current_user=current_user,
        kind=row.kind,
        location_id=row.location_id,
        product_id=row.product_id,
        note=f"Đã duyệt chính sách {code}.",
    )


def _assert_same_request(session: Session, plan: ReplenishmentPlan, payload: PolicyDecisionRequest) -> None:
    """A repeated key must describe the same request, or the caller would think a different order was placed."""
    line, location = session.execute(
        select(ReplenishmentPlanLine, OrgLocation.public_id)
        .join(OrgLocation, OrgLocation.id == ReplenishmentPlanLine.destination_location_id)
        .where(ReplenishmentPlanLine.plan_id == plan.id)
        .limit(1)
    ).one()

    def effective(chosen: int | None, suggested: int | None) -> int:
        return int(chosen if chosen is not None else suggested or 0)

    moved = effective(line.manager_transfer_base_qty, line.system_suggested_transfer_base_qty)
    bought = effective(line.manager_buy_purchase_qty, line.system_suggested_buy_purchase_qty)
    if (
        location != payload.location_id
        or line.external_product_id_snapshot != payload.product_id
        or payload.transfer_base_qty not in (None, moved)
        or payload.buy_purchase_qty not in (None, bought)
    ):
        raise ReplenishmentConflictError(
            "Khóa chống gửi lặp đã dùng cho nội dung khác.", error_code="IDEMPOTENCY_KEY_CONFLICT"
        )


def _plan_documents(session: Session, plan: ReplenishmentPlan) -> list[PolicyDocument]:
    """Draft transfers and purchase orders made from a plan, then the plan itself."""
    lines = session.execute(
        select(ReplenishmentPlanLine.generated_transfer_id, ReplenishmentPlanLine.generated_po_id).where(
            ReplenishmentPlanLine.plan_id == plan.id
        )
    ).all()
    transfer_ids = {t for t, _ in lines if t is not None}
    order_ids = {o for _, o in lines if o is not None}
    documents = [
        transfer_document(t.public_id, t.transfer_code, t.status)
        for t in session.scalars(select(StockTransfer).where(StockTransfer.id.in_(transfer_ids)).order_by(StockTransfer.id))
    ]
    documents += [
        purchase_document(o.public_id, o.po_code, o.status)
        for o in session.scalars(select(PurchaseOrder).where(PurchaseOrder.id.in_(order_ids)).order_by(PurchaseOrder.id))
    ]
    return [*documents, plan_document(plan)]


def _audit_plan(
    session: Session,
    *,
    ns: str,
    plan: ReplenishmentPlanDetailResponse,
    row: PolicyRow,
    current_user: AuthUserPublic,
    approved: bool,
) -> None:
    location_pk = session.scalar(
        select(OrgLocation.id).where(OrgLocation.source_namespace == ns, OrgLocation.public_id == row.location_id)
    )
    record_central_audit_event_safe(
        session,
        source_namespace=ns,
        event_domain="APPROVAL",
        event_action="REPLENISHMENT_POLICY_APPROVED" if approved else "REPLENISHMENT_POLICY_SUBMITTED",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        location_id=int(location_pk) if location_pk is not None else None,
        target_type="REPLENISHMENT_PLAN",
        target_id=plan.plan_code,
        summary_vi=(
            f"{'Duyệt và tạo phiếu nháp' if approved else 'Gửi duyệt'} chính sách bổ sung {plan.plan_code} "
            f"cho {row.location_name}."
        ),
        details={
            "plan_id": plan.plan_id,
            "product_id": row.product_id,
            "transfer_drafts": [d.transfer_code for d in plan.generated_transfer_drafts],
            "purchase_drafts": [d.po_code for d in plan.generated_po_drafts],
        },
    )


def _execute_real_policy_mutation(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    ns: str,
    classification: str,
    row: PolicyRow,
    payload: PolicyDecisionRequest,
) -> dict[str, object]:
    """Perform real, audited operational writes for REVIEW_PRICE, CLEAR_STOCK, and RAISE_MIN_STOCK."""
    now = datetime.now(timezone.utc)
    today = business_today_vn()
    prod = session.scalar(
        select(Product)
        .where(
            Product.source_namespace == ns,
            Product.external_product_id == row.product_id,
        )
        .with_for_update()
    )
    if prod is None:
        raise ReplenishmentConflictError("Không tìm thấy sản phẩm để thực thi chính sách.")
    loc = (
        session.scalar(
            select(OrgLocation).where(
                OrgLocation.source_namespace == ns,
                OrgLocation.public_id == row.location_id,
            )
        )
        if row.location_id
        else None
    )

    if row.kind == "REVIEW_PRICE":
        if not current_user.is_admin and "products:write" not in current_user.permissions:
            raise RolePermissionDeniedError("Tài khoản cần quyền products:write để cập nhật giá bán.")
        target_price = int(payload.new_selling_price_vnd or row.suggested_price or 0)
        if target_price < 500:
            raise InvalidReplenishmentOperationError("Giá bán mới phải từ 500 ₫ trở lên.")
        old_price_dec = Decimal(str(prod.selling_price)) if prod.selling_price is not None else None
        old_price_int = int(old_price_dec.quantize(Decimal("1"), rounding=ROUND_HALF_UP)) if old_price_dec is not None else None
        new_price_dec = Decimal(target_price).quantize(Decimal("0.01"))
        prod.selling_price = new_price_dec
        prod.updated_by_user_id = current_user.id
        prod.updated_at = now

        audit_pub_id = f"paud_{secrets.token_hex(8)}"
        session.add(
            ProductPriceAudit(
                public_id=audit_pub_id,
                source_namespace=ns,
                product_id=prod.id,
                variant_id=None,
                price_list_id=None,
                price_field="BASE_SELLING_PRICE",
                old_price=old_price_dec,
                new_price=new_price_dec,
                currency="VND",
                effective_from=today,
                effective_to=None,
                reason=(payload.note or f"Cập nhật giá bán từ Hỗ trợ quyết định ({row.location_name})")[:255],
                changed_by_user_id=current_user.id,
                created_at=now,
            )
        )
        record_central_audit_event_safe(
            session,
            source_namespace=ns,
            event_domain="OPERATIONS",
            event_action="DECISION_PRICE_UPDATED",
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
            location_id=int(loc.id) if loc is not None else None,
            target_type="PRODUCT",
            target_id=prod.public_id,
            summary_vi=(
                f"Cập nhật giá bán {prod.product_name}: "
                f"{old_price_int or 0:,} ₫ → {target_price:,} ₫".replace(",", ".")
            ),
            details={
                "product_id": prod.external_product_id,
                "old_price_vnd": old_price_int,
                "new_price_vnd": target_price,
                "price_audit_id": audit_pub_id,
            },
        )
        session.flush()
        invalidate_catalog_cache(ns)
        invalidate_bundle_cache(ns)
        invalidate_storefront_recommendation_cache(ns)
        old_txt = f"{old_price_int:,} ₫".replace(",", ".") if old_price_int is not None else "chưa đặt"
        new_txt = f"{target_price:,} ₫".replace(",", ".")
        return {
            "execution_summary_vi": f"Đã cập nhật giá bán {prod.product_name}: {old_txt} → {new_txt} trên POS & trang bán hàng.",
            "price_audit_id": audit_pub_id,
            "previous_selling_price_vnd": old_price_int,
            "applied_selling_price_vnd": target_price,
            "extra_step_vi": f"Áp dụng giá bán mới {new_txt} (cũ: {old_txt}) đồng bộ POS & trực tuyến",
            "pulse_domains": ("products_pricing", "decisions_alerts", "messages_directives"),
        }

    if row.kind == "CLEAR_STOCK":
        disc_pct = int(payload.discount_pct or row.discount_pct or 15)
        disc_pct = max(5, min(70, disc_pct))
        campaign_code: str | None = None
        expiry_offer_id: str | None = None
        if payload.publish_to_shop:
            if not current_user.is_admin and "marketing:manage" not in current_user.permissions:
                raise RolePermissionDeniedError("Tài khoản cần quyền marketing:manage để mở ưu đãi trên trang bán hàng.")
            if loc is None:
                raise InvalidReplenishmentOperationError("Cần xác định cơ sở để áp dụng chiến dịch xả tồn.")
            near_lot = session.scalar(
                select(InventoryLot)
                .where(
                    InventoryLot.source_namespace == ns,
                    InventoryLot.location_id == loc.id,
                    InventoryLot.product_id == prod.id,
                    InventoryLot.status == "ACTIVE",
                    InventoryLot.remaining_quantity > InventoryLot.quarantined_quantity,
                    InventoryLot.expiry_date.is_not(None),
                    InventoryLot.expiry_date >= today,
                    InventoryLot.expiry_date <= today + timedelta(days=30),
                )
                .order_by(InventoryLot.expiry_date.asc(), InventoryLot.id.asc())
                .limit(1)
            )
            if near_lot is not None and near_lot.expiry_date is not None:
                existing_offer = session.scalar(
                    select(CommerceExpiryMarkdownOffer)
                    .where(
                        CommerceExpiryMarkdownOffer.source_namespace == ns,
                        CommerceExpiryMarkdownOffer.lot_id == near_lot.id,
                        CommerceExpiryMarkdownOffer.status.in_(("PROPOSED", "APPROVED", "ACTIVE")),
                    )
                    .order_by(CommerceExpiryMarkdownOffer.id.desc())
                    .limit(1)
                )
                if existing_offer is not None and existing_offer.status == "ACTIVE":
                    expiry_offer_id = existing_offer.public_id
                    if existing_offer.campaign_id:
                        existing_camp = session.get(MarketingCampaign, int(existing_offer.campaign_id))
                        if existing_camp is not None:
                            campaign_code = existing_camp.campaign_code
                else:
                    if existing_offer is None:
                        orig_vnd = Decimal(str(prod.selling_price or row.list_price or 10000)).quantize(
                            Decimal("1"), rounding=ROUND_HALF_UP
                        )
                        pct_dec = Decimal(disc_pct).quantize(Decimal("0.01"))
                        md_vnd = (orig_vnd * (Decimal("100") - pct_dec) / Decimal("100")).quantize(
                            Decimal("1"), rounding=ROUND_HALF_UP
                        )
                        avail_qty = max(1, int(near_lot.remaining_quantity) - int(near_lot.quarantined_quantity))
                        existing_offer = CommerceExpiryMarkdownOffer(
                            public_id=f"expmd_{secrets.token_hex(10)}",
                            source_namespace=ns,
                            product_id=prod.id,
                            location_id=loc.id,
                            lot_id=near_lot.id,
                            campaign_id=None,
                            lot_code_snapshot=near_lot.lot_code,
                            expiry_date_snapshot=near_lot.expiry_date,
                            remaining_qty_snapshot=avail_qty,
                            discount_pct=pct_dec,
                            original_price_vnd=orig_vnd,
                            markdown_price_vnd=md_vnd,
                            estimated_salvage_vnd=(md_vnd * Decimal(avail_qty)).quantize(
                                Decimal("1"), rounding=ROUND_HALF_UP
                            ),
                            status="PROPOSED",
                            proposed_by_user_id=current_user.id,
                            note_vi=(payload.note or f"Xả lô cận hạn {near_lot.lot_code} (-{disc_pct}%) từ Hỗ trợ quyết định")[:300],
                            created_at=now,
                            updated_at=now,
                        )
                        session.add(existing_offer)
                        session.flush()
                    approved = approve_expiry_markdown_offer(
                        session,
                        settings=settings,
                        current_user=current_user,
                        offer_public_id=existing_offer.public_id,
                        payload=AdminExpiryMarkdownApproveRequest(
                            discount_pct=Decimal(disc_pct),
                            note_vi=payload.note,
                        ),
                    )
                    expiry_offer_id = str(approved["offer_id"])
                    campaign_code = str(approved["campaign_code"]) if approved.get("campaign_code") else None
            else:
                # Overstock without near-expiry lot: publish real branch-scoped MarketingCampaign on storefront
                campaign_code = f"CLR-{today:%m%d}-{secrets.token_hex(3).upper()}"
                camp = MarketingCampaign(
                    public_id=f"mktcmp_{secrets.token_hex(10)}",
                    source_namespace=ns,
                    campaign_code=campaign_code[:64],
                    campaign_name=f"Ưu đãi xả tồn · {prod.product_name[:90]} ({loc.location_code})"[:160],
                    description=(
                        payload.note
                        or f"Chiến dịch kích cầu giải phóng tồn cao (-{disc_pct}%) tại {loc.location_name}."
                    )[:500],
                    campaign_type="PERCENT_DISCOUNT",
                    status="ACTIVE",
                    start_date=today,
                    end_date=today + timedelta(days=14),
                    currency="VND",
                    discount_value=Decimal(disc_pct).quantize(Decimal("0.01")),
                    min_order_subtotal_vnd=Decimal("0"),
                    conflict_policy="BEST_DISCOUNT_WINS",
                    priority_rank=55,
                    max_stack_discount_pct=Decimal("70.00"),
                    location_scope_mode="SELECTED_LOCATIONS",
                    target_scope_mode="PRODUCT",
                    exposure_channel="ONLINE_STOREFRONT",
                    delivery_execution_mode="NO_AUTO_CUSTOMER_DELIVERY",
                    banner_badge_text=f"Ưu đãi xả tồn -{disc_pct}%"[:60],
                    sale_banner_subtitle=f"Áp dụng tại {loc.location_name} đến {(today + timedelta(days=14)):%d/%m/%Y}"[:240],
                    is_featured_sale=True,
                    data_classification=classification,
                    created_by_user_id=current_user.id,
                    created_at=now,
                    updated_at=now,
                )
                session.add(camp)
                session.flush()
                session.add(MarketingCampaignLocation(campaign_id=camp.id, location_id=loc.id, created_at=now))
                session.add(
                    MarketingCampaignTarget(
                        public_id=f"mkttgt_{secrets.token_hex(10)}",
                        campaign_id=camp.id,
                        target_type="PRODUCT",
                        product_id=prod.id,
                        min_quantity=1,
                        created_at=now,
                    )
                )
                session.flush()
                invalidate_catalog_cache(ns)
                invalidate_bundle_cache(ns)
                invalidate_storefront_recommendation_cache(ns)
            record_central_audit_event_safe(
                session,
                source_namespace=ns,
                event_domain="OPERATIONS",
                event_action="DECISION_CLEARANCE_PUBLISHED",
                actor_user_id=current_user.id,
                actor_username=current_user.username,
                actor_role=current_user.role,
                location_id=int(loc.id),
                target_type="MARKETING_CAMPAIGN",
                target_id=campaign_code or prod.public_id,
                summary_vi=f"Mở ưu đãi xả tồn -{disc_pct}% cho {prod.product_name} tại {loc.location_name} ({campaign_code}).",
                details={"product_id": prod.external_product_id, "discount_pct": disc_pct, "campaign_code": campaign_code, "expiry_offer_id": expiry_offer_id},
            )
        summary_parts = [f"Ưu đãi xả tồn -{disc_pct}%"]
        if campaign_code:
            summary_parts.append(f"đã mở bán trực tiếp trên trang bán hàng (mã {campaign_code})")
        if payload.notify_branch_managers:
            summary_parts.append(f"và gửi chỉ đạo xuống Quản lý {row.location_name}")
        return {
            "execution_summary_vi": " ".join(summary_parts) + ".",
            "campaign_code": campaign_code,
            "expiry_offer_id": expiry_offer_id,
            "extra_step_vi": (
                f"Kích hoạt giảm giá -{disc_pct}% ({campaign_code}) trên trang bán hàng & ưu tiên trưng bày xả tồn"
                if campaign_code
                else f"Triển khai xả tồn tại quầy với mức ưu đãi tối đa -{disc_pct}%"
            ),
            "pulse_domains": ("promotions_vouchers", "products_pricing", "decisions_alerts", "messages_directives"),
        }

    if row.kind == "RAISE_MIN_STOCK":
        if loc is None:
            raise InvalidReplenishmentOperationError("Cần xác định cơ sở để cập nhật định mức tồn tối thiểu.")
        target_min = int(payload.new_reorder_level or row.suggested_minimum or max(row.minimum_stock + 5, 10))
        bal = session.scalar(
            select(StockBalance)
            .where(
                StockBalance.source_namespace == ns,
                StockBalance.location_id == loc.id,
                StockBalance.product_id == prod.id,
            )
            .with_for_update()
        )
        old_min = int(bal.reorder_level or 0) if bal is not None else int(row.minimum_stock)
        if bal is not None:
            bal.reorder_level = target_min
            bal.updated_at = now
        else:
            prod.reorder_point = target_min
            prod.updated_at = now
        record_central_audit_event_safe(
            session,
            source_namespace=ns,
            event_domain="OPERATIONS",
            event_action="DECISION_REORDER_LEVEL_UPDATED",
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
            location_id=int(loc.id),
            target_type="STOCK_BALANCE",
            target_id=f"{loc.public_id}:{prod.public_id}",
            summary_vi=f"Nâng định mức tồn tối thiểu {prod.product_name} tại {loc.location_name}: {old_min} → {target_min} {row.unit}.",
            details={"product_id": prod.external_product_id, "old_reorder_level": old_min, "new_reorder_level": target_min},
        )
        session.flush()
        return {
            "execution_summary_vi": f"Đã nâng định mức tồn tối thiểu tại {loc.location_name}: {old_min} → {target_min} {row.unit}.",
            "applied_reorder_level": target_min,
            "extra_step_vi": f"Áp dụng định mức tồn tối thiểu mới {target_min} {row.unit} (cũ: {old_min})",
            "pulse_domains": ("inventory", "decisions_alerts", "messages_directives"),
        }

    return {}


def revert_policy_price(
    settings: Settings,
    current_user: AuthUserPublic,
    payload: PolicyPriceRevertRequest,
) -> PolicyPriceRevertResponse:
    """One-click undo of a price change approved from /decisions, preserving full immutable audit history."""
    if not current_user.is_admin and "products:write" not in current_user.permissions:
        raise RolePermissionDeniedError("Tài khoản cần quyền products:write để hoàn tác giá bán.")
    ns = resolve_sales_source_profile(settings).source_namespace
    with session_scope(settings) as session:
        audit = session.scalar(
            select(ProductPriceAudit).where(
                ProductPriceAudit.source_namespace == ns,
                ProductPriceAudit.public_id == payload.price_audit_id.strip(),
                ProductPriceAudit.price_field == "BASE_SELLING_PRICE",
            )
        )
        if audit is None:
            raise AppServiceError(404, "PRICE_AUDIT_NOT_FOUND", "Không tìm thấy bản ghi thay đổi giá cần hoàn tác.")
        if audit.old_price is None:
            raise InvalidReplenishmentOperationError("Bản ghi này không có giá cũ hợp lệ để hoàn tác.")
        prod = session.scalar(
            select(Product).where(Product.id == audit.product_id).with_for_update()
        )
        if prod is None:
            raise AppServiceError(404, "PRODUCT_NOT_FOUND", "Không tìm thấy sản phẩm tương ứng.")
        now = datetime.now(timezone.utc)
        cur_dec = Decimal(str(prod.selling_price)) if prod.selling_price is not None else Decimal("0")
        restored_dec = Decimal(str(audit.old_price)).quantize(Decimal("0.01"))
        prod.selling_price = restored_dec
        prod.updated_by_user_id = current_user.id
        prod.updated_at = now

        rev_audit_id = f"paud_{secrets.token_hex(8)}"
        session.add(
            ProductPriceAudit(
                public_id=rev_audit_id,
                source_namespace=ns,
                product_id=prod.id,
                variant_id=None,
                price_list_id=None,
                price_field="BASE_SELLING_PRICE",
                old_price=cur_dec,
                new_price=restored_dec,
                currency="VND",
                effective_from=business_today_vn(),
                effective_to=None,
                reason=(payload.reason or f"Hoàn tác thay đổi giá {audit.public_id}")[:255],
                changed_by_user_id=current_user.id,
                created_at=now,
            )
        )
        record_central_audit_event_safe(
            session,
            source_namespace=ns,
            event_domain="OPERATIONS",
            event_action="DECISION_PRICE_REVERTED",
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
            target_type="PRODUCT",
            target_id=prod.public_id,
            summary_vi=f"Hoàn tác giá bán {prod.product_name} về {int(restored_dec):,} ₫.".replace(",", "."),
            details={"reverted_audit_id": audit.public_id, "new_audit_id": rev_audit_id},
        )
        session.commit()
        invalidate_catalog_cache(ns)
        invalidate_bundle_cache(ns)
        invalidate_storefront_recommendation_cache(ns)
        emit_realtime_pulse("products_pricing", "decisions_alerts", source_namespace=ns)
        reverted_from = int(cur_dec.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        restored_int = int(restored_dec.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        return PolicyPriceRevertResponse(
            product_id=prod.external_product_id,
            product_name=prod.product_name,
            reverted_from_vnd=reverted_from,
            restored_price_vnd=restored_int,
            price_audit_id=rev_audit_id,
            message_vi=f"Đã hoàn tác giá bán {prod.product_name} về {restored_int:,} ₫.".replace(",", "."),
        )


def _decide_proposal(
    session: Session,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: PolicyDecisionRequest,
    *,
    ns: str,
    approve: bool,
) -> PolicyDecisionResponse:
    """Threshold, clearance and price policies execute real operational changes when approved + emit branch directives."""
    repeated = session.scalar(
        select(DecisionProposal).where(
            DecisionProposal.source_namespace == ns,
            DecisionProposal.source_alert_target_key.startswith(f"policy:{payload.kind}:", autoescape=True),
            DecisionProposal.source_alert_target_key.endswith(f":{payload.idempotency_key}", autoescape=True),
        )
    )
    if repeated is not None:
        if (repeated.location_public_id, repeated.external_product_id) != (payload.location_id, payload.product_id):
            raise ReplenishmentConflictError(
                "Khóa chống gửi lặp đã dùng cho nội dung khác.", error_code="IDEMPOTENCY_KEY_CONFLICT"
            )
        return PolicyDecisionResponse(
            outcome="APPROVED" if repeated.status == "APPROVED" else "SUBMITTED",
            replayed=True,
            message_vi="Yêu cầu này đã được xử lý trước đó.",
            documents=[proposal_document(repeated)],
        )
    data, row = _load_row(session, settings, current_user, payload)
    key = policy_key(row.kind, row.location_id, row.product_public_id)
    current = session.scalar(
        select(DecisionProposal)
        .where(
            DecisionProposal.source_namespace == ns,
            DecisionProposal.status.in_(tuple(PROPOSAL_STATUS_VI)),
            DecisionProposal.source_alert_target_key.startswith(key, autoescape=True),
        )
        .order_by(DecisionProposal.id.desc())
        .limit(1)
    )
    if current is not None:
        raise ReplenishmentConflictError(
            f"Mặt hàng này đã có quyết định {current.proposal_code}.", error_code="POLICY_ALREADY_SUBMITTED"
        )
    card = build_card(row, data, documents=[], proposal=None)
    steps = [action.text_vi for action in card.actions]
    exec_meta: dict[str, object] = {}
    if approve:
        exec_meta = _execute_real_policy_mutation(
            session,
            settings=settings,
            current_user=current_user,
            ns=ns,
            classification=data.data_classification,
            row=row,
            payload=payload,
        )
        extra_step = exec_meta.get("extra_step_vi")
        if isinstance(extra_step, str) and extra_step:
            steps = [extra_step, *steps]

    # Commit operational write first so downstream proposal / storefront reads see updated prices/campaigns/reorder levels
    if approve and exec_meta:
        session.commit()

    # Uses its own session; the lock held here keeps a second request for the same item waiting
    created = create_decision_proposal(
        settings,
        current_user,
        CreateDecisionProposalRequest(
            title=f"{card.policy_title_vi}: {row.product_name} — {row.location_name}"[:160],
            summary=" ".join(
                filter(
                    None,
                    [
                        str(exec_meta.get("execution_summary_vi") or card.headline_vi),
                        payload.note and f"Ghi chú: {payload.note}",
                    ],
                )
            )[:1000],
            proposal_type=PROPOSAL_TYPE[row.kind],
            scope_filters=DecisionScopeFilters(
                location_id=row.location_id,
                external_product_id=row.product_id,
                window_days=7 if int(payload.horizon_days) == 1 else payload.horizon_days,
            ),
            source_alert_target_key=f"{key}{payload.idempotency_key}",
            urgency_hint={"CRITICAL": 90.0, "WARNING": 70.0, "INFO": 45.0}[row.severity],
            action_summary_vi=" · ".join(steps)[:500],
            action_steps_vi=steps,
            due_date=business_today_vn() + timedelta(days=TASK_DUE_DAYS),
            submit_immediately=not approve,
            approve_immediately=approve,
            create_operational_task=approve and payload.notify_branch_managers,
        ),
    )
    proposal = session.scalar(
        select(DecisionProposal).where(DecisionProposal.public_id == created.proposal.proposal_id)
    )
    assert proposal is not None
    directive_code: str | None = None
    if approve:
        _mark_alert_handled(session, ns=ns, current_user=current_user, row=row, code=proposal.proposal_code)
        directive_code = session.scalar(
            select(MsgPolicyDirective.directive_code)
            .where(
                MsgPolicyDirective.source_namespace == ns,
                MsgPolicyDirective.source_key == f"proposal:{proposal.public_id}",
            )
            .limit(1)
        )
        session.commit()
        notify_messaging_subscribers()
        pulse_domains = exec_meta.get("pulse_domains")
        if isinstance(pulse_domains, tuple) and pulse_domains:
            emit_realtime_pulse(*pulse_domains, source_namespace=ns)
    exec_summary = str(exec_meta["execution_summary_vi"]) if exec_meta.get("execution_summary_vi") else None
    return PolicyDecisionResponse(
        outcome="APPROVED" if approve else "SUBMITTED",
        message_vi=(
            exec_summary
            or "Đã áp dụng quyết định và gửi chính sách cho quản lý cơ sở."
            if approve
            else "Đã gửi đề xuất chờ phê duyệt."
        ),
        documents=[proposal_document(proposal)],
        execution_summary_vi=exec_summary,
        price_audit_id=str(exec_meta["price_audit_id"]) if exec_meta.get("price_audit_id") else None,
        previous_selling_price_vnd=(
            int(exec_meta["previous_selling_price_vnd"])  # type: ignore[arg-type]
            if exec_meta.get("previous_selling_price_vnd") is not None
            else None
        ),
        applied_selling_price_vnd=(
            int(exec_meta["applied_selling_price_vnd"])  # type: ignore[arg-type]
            if exec_meta.get("applied_selling_price_vnd") is not None
            else None
        ),
        campaign_code=str(exec_meta["campaign_code"]) if exec_meta.get("campaign_code") else None,
        expiry_offer_id=str(exec_meta["expiry_offer_id"]) if exec_meta.get("expiry_offer_id") else None,
        applied_reorder_level=(
            int(exec_meta["applied_reorder_level"])  # type: ignore[arg-type]
            if exec_meta.get("applied_reorder_level") is not None
            else None
        ),
        directive_code=directive_code,
    )


def list_policy_pipeline(
    settings: Settings, current_user: AuthUserPublic, *, location_id: str | None = None, limit: int = 30
) -> PolicyPipelineResponse:
    """What waits for approval and what is being carried out, plans and decisions in one list."""
    ns = resolve_sales_source_profile(settings).source_namespace
    with session_scope(settings) as session:
        scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
        if location_id:
            assert_location_id_permitted(scope, location_id)
        pending, running = pending_and_running(session, ns=ns, scope=scope, location_id=location_id)
        names = {
            pub: name
            for pub, name in session.execute(
                select(OrgLocation.public_id, OrgLocation.location_name).where(OrgLocation.source_namespace == ns)
            )
        }
        plans = session.scalars(
            select(ReplenishmentPlan)
            .where(
                ReplenishmentPlan.id.in_(visible_plans(ns, scope, location_id)),
                ReplenishmentPlan.status.in_(("PENDING_APPROVAL", "APPROVED")),
                ReplenishmentPlan.outcome_summary_json.is_(None),
            )
            .order_by((ReplenishmentPlan.status == "PENDING_APPROVAL").desc(), ReplenishmentPlan.updated_at.desc())
            .limit(limit)
        ).all()
        linked = select(ReplenishmentPlan.linked_decision_proposal_id).where(
            ReplenishmentPlan.source_namespace == ns, ReplenishmentPlan.linked_decision_proposal_id.is_not(None)
        )
        proposals = session.scalars(
            select(DecisionProposal)
            .where(
                DecisionProposal.id.in_(visible_proposals(ns, scope, location_id)),
                DecisionProposal.status.in_(("PENDING_APPROVAL", "APPROVED")),
                DecisionProposal.id.not_in(linked),
                DecisionProposal.id.not_in(select(DecisionOutcomeEvaluation.proposal_id)),
            )
            .order_by((DecisionProposal.status == "PENDING_APPROVAL").desc(), DecisionProposal.updated_at.desc())
            .limit(limit)
        ).all()
        author_ids = {p.created_by_user_id for p in plans} | {p.proposer_user_id for p in proposals}
        authors = {
            int(uid): name
            for uid, name in session.execute(
                select(AuthUser.id, AuthUser.display_name).where(AuthUser.id.in_(author_ids))
            )
        }
        plan_places: dict[int, set[str]] = {}
        for plan_id, name in session.execute(
            select(ReplenishmentPlanLine.plan_id, OrgLocation.location_name)
            .join(OrgLocation, OrgLocation.id == ReplenishmentPlanLine.destination_location_id)
            .where(ReplenishmentPlanLine.plan_id.in_([p.id for p in plans]))
            .distinct()
        ):
            plan_places.setdefault(int(plan_id), set()).add(name)

        def stage(status: str) -> PipelineStage:
            return "PENDING" if status == "PENDING_APPROVAL" else "IN_PROGRESS"

        items = [
            PolicyPipelineItem(
                kind="PLAN",
                item_id=plan.public_id,
                code=plan.plan_code,
                title=plan.title,
                stage=stage(plan.status),
                status=plan.status,
                status_label_vi=PROPOSAL_STATUS_VI[plan.status],
                version=int(plan.current_version),
                location_name=(
                    next(iter(plan_places.get(int(plan.id), {ALL_LOCATIONS_LABEL_VI})))
                    if len(plan_places.get(int(plan.id), set())) <= 1
                    else f"{len(plan_places[int(plan.id)])} cơ sở"
                ),
                summary_vi=" · ".join(
                    part
                    for part in (
                        f"Điều chuyển {plan.recommended_transfer_base_qty} đơn vị"
                        if plan.recommended_transfer_base_qty
                        else "",
                        f"Đặt mua {plan.recommended_buy_base_qty} đơn vị" if plan.recommended_buy_base_qty else "",
                    )
                    if part
                )
                or "Chưa có số lượng",
                created_by_name=authors.get(int(plan.created_by_user_id)),
                created_at=plan.created_at,
                decided_at=plan.decided_at,
                href=plan_document(plan).href,
                documents=[doc for doc in _plan_documents(session, plan) if doc.kind != "PLAN"],
            )
            for plan in plans
        ] + [
            PolicyPipelineItem(
                kind="PROPOSAL",
                item_id=proposal.public_id,
                code=proposal.proposal_code,
                title=proposal.title,
                stage=stage(proposal.status),
                status=proposal.status,
                status_label_vi=PROPOSAL_STATUS_VI[proposal.status],
                version=int(proposal.current_version),
                location_name=names.get(proposal.location_public_id or "", ALL_LOCATIONS_LABEL_VI),
                summary_vi=proposal.summary or proposal.title,
                created_by_name=authors.get(int(proposal.proposer_user_id)),
                created_at=proposal.created_at,
                decided_at=proposal.decided_at,
                href=proposal_document(proposal).href,
            )
            for proposal in proposals
        ]
        items.sort(key=lambda i: (i.stage != "PENDING", -(i.decided_at or i.created_at).timestamp()))
        return PolicyPipelineResponse(
            can_approve=can_approve_policies(current_user),
            pending_count=pending,
            in_progress_count=running,
            items=items[:limit],
        )
