"""Live permission-checked business card resolver for Internal Messaging."""

from __future__ import annotations

from decimal import Decimal
import json
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.alerts.models import AlertOperationalTask
from app.modules.analytics.models import ReportExportRun
from app.modules.auth.schemas import AuthUserPublic
from app.modules.inventory.lot_models import InventoryLot
from app.modules.inventory.models import StockBalance
from app.modules.messaging.models import MsgPolicyDirective, MsgPolicyDirectiveTarget
from app.modules.messaging.schemas import (
    BusinessCardMetricPair,
    BusinessCardSummary,
    BusinessCardType,
)
from app.modules.organization.access import UserLocationScope
from app.modules.products.profitability import user_can_view_cost
from app.modules.organization.branch_ops_models import (
    BranchDailyClosing,
    BranchOperationalRequest,
)
from app.modules.organization.models import OrgLocation
from app.modules.products.models import Product


def _fmt_vnd(val: Decimal | int | float | None) -> str:
    if val is None:
        return "Chưa có dữ liệu"
    return f"{int(round(float(val))):,}".replace(",", ".") + " ₫"


def _denied_card(card_type: BusinessCardType, entity_id: str, reason: str) -> BusinessCardSummary:
    return BusinessCardSummary(
        card_type=card_type,
        entity_id=entity_id,
        title="Nội dung giới hạn theo phân quyền",
        subtitle=reason,
        status_label_vi="Không đủ quyền xem",
        status_tone="warning",
        metrics_preview=[],
        target_href=None,
        access_status="PERMISSION_DENIED",
        cost_visibility="RESTRICTED",
    )


def _not_found_card(card_type: BusinessCardType, entity_id: str) -> BusinessCardSummary:
    return BusinessCardSummary(
        card_type=card_type,
        entity_id=entity_id,
        title="Đối tượng không còn tồn tại",
        subtitle=f"Mã tham chiếu: {entity_id}",
        status_label_vi="Không tìm thấy",
        status_tone="neutral",
        metrics_preview=[],
        target_href=None,
        access_status="NOT_FOUND",
        cost_visibility="RESTRICTED",
    )


def _location_allowed(scope: UserLocationScope, location_id: int | None) -> bool:
    if not scope.enforced or scope.has_all_access:
        return True
    if location_id is None:
        return True
    return location_id in scope.allowed_location_ids


def resolve_business_card_for_viewer(
    session: Session,
    *,
    source_namespace: str,
    current_user: AuthUserPublic,
    scope: UserLocationScope,
    card_type: BusinessCardType,
    entity_id: str,
) -> BusinessCardSummary:
    """
    Dynamically resolve a business card using the VIEWER's current permissions & branch scope.
    Never trusts stale static text so forwarding or role revocation cannot leak restricted info.
    """
    can_cost = user_can_view_cost(current_user)
    cost_vis = "VISIBLE" if can_cost else "RESTRICTED"
    perms = set(current_user.permissions)

    if card_type == "BRANCH_REQUEST":
        if not (
            "branch_requests:create" in perms
            or "branch_requests:approve" in perms
            or "org:view" in perms
        ):
            return _denied_card(card_type, entity_id, "Tài khoản không có quyền xem đề xuất vận hành.")
        row = session.scalar(
            select(BranchOperationalRequest).where(
                BranchOperationalRequest.source_namespace == source_namespace,
                BranchOperationalRequest.public_id == entity_id,
            )
        )
        if row is None:
            return _not_found_card(card_type, entity_id)
        if not _location_allowed(scope, row.location_id):
            return _denied_card(card_type, entity_id, "Đề xuất thuộc chi nhánh ngoài phạm vi của bạn.")
        loc = session.get(OrgLocation, row.location_id)
        status_map = {
            "PENDING_APPROVAL": ("Chờ phê duyệt", "warning"),
            "APPROVED": ("Đã phê duyệt", "success"),
            "REJECTED": ("Từ chối", "danger"),
            "CANCELLED": ("Đã hủy", "neutral"),
        }
        st_lbl, st_tone = status_map.get(row.status, (row.status, "neutral"))
        exec_map = {
            "NOT_APPLICABLE": "Không áp dụng",
            "PENDING_EXECUTION": "Chờ thực hiện",
            "IN_PROGRESS": "Đang thực hiện",
            "COMPLETED": "Đã hoàn tất",
            "VERIFIED_OUTCOME": "Đã đối chiếu",
        }
        metrics = [
            BusinessCardMetricPair(label="Thực hiện", value=exec_map.get(row.execution_status, row.execution_status)),
        ]
        if row.estimated_value_vnd is not None:
            metrics.append(
                BusinessCardMetricPair(label="Giá trị ước tính", value=_fmt_vnd(row.estimated_value_vnd))
            )
        return BusinessCardSummary(
            card_type=card_type,
            entity_id=row.public_id,
            title=row.title,
            subtitle=row.reason_vi[:140],
            status_label_vi=st_lbl,
            status_tone=st_tone,  # type: ignore[arg-type]
            location_name=loc.location_name if loc else None,
            metrics_preview=metrics,
            target_href=f"/ops?tab=requests&request_id={row.public_id}",
            access_status="ACCESSIBLE",
            cost_visibility=cost_vis,  # type: ignore[arg-type]
        )

    if card_type == "DAILY_CLOSING":
        if "branch_closing:view" not in perms:
            return _denied_card(card_type, entity_id, "Tài khoản không có quyền xem phiếu chốt sổ.")
        row = session.scalar(
            select(BranchDailyClosing).where(
                BranchDailyClosing.source_namespace == source_namespace,
                BranchDailyClosing.public_id == entity_id,
            )
        )
        if row is None:
            return _not_found_card(card_type, entity_id)
        if not _location_allowed(scope, row.location_id):
            return _denied_card(card_type, entity_id, "Phiếu chốt sổ thuộc chi nhánh ngoài phạm vi của bạn.")
        loc = session.get(OrgLocation, row.location_id)
        st_map = {
            "DRAFT": ("Bản nháp", "neutral"),
            "SUBMITTED": ("Đã gửi đối soát", "info"),
            "VERIFIED": ("Đã xác nhận", "success"),
            "DISCREPANCY_FLAGGED": ("Cần giải trình", "danger"),
        }
        st_lbl, st_tone = st_map.get(row.status, (row.status, "neutral"))
        metrics = [
            BusinessCardMetricPair(label="Doanh thu thuần", value=_fmt_vnd(row.system_net_revenue_vnd)),
            BusinessCardMetricPair(label="Chênh lệch khai báo", value=_fmt_vnd(row.variance_vnd)),
        ]
        if can_cost and row.system_gross_profit_vnd is not None:
            metrics.append(
                BusinessCardMetricPair(label="Lãi gộp", value=_fmt_vnd(row.system_gross_profit_vnd))
            )
        return BusinessCardSummary(
            card_type=card_type,
            entity_id=row.public_id,
            title=f"Chốt sổ ngày {row.closing_date.strftime('%d/%m/%Y')}",
            subtitle=f"{loc.location_name if loc else 'Cửa hàng'} · {row.system_orders_count} đơn",
            status_label_vi=st_lbl,
            status_tone=st_tone,  # type: ignore[arg-type]
            location_name=loc.location_name if loc else None,
            metrics_preview=metrics,
            target_href=f"/ops?tab=closings&closing_date={row.closing_date.isoformat()}",
            access_status="ACCESSIBLE",
            cost_visibility=cost_vis,  # type: ignore[arg-type]
        )

    if card_type == "PRODUCT":
        if "products:view" not in perms:
            return _denied_card(card_type, entity_id, "Tài khoản không có quyền xem sản phẩm.")
        prod = session.scalar(
            select(Product).where(
                Product.source_namespace == source_namespace,
                (Product.public_id == entity_id) | (Product.external_product_id == entity_id),
            )
        )
        if prod is None:
            return _not_found_card(card_type, entity_id)
        bal_stmt = select(func.coalesce(func.sum(StockBalance.on_hand_quantity), 0)).where(
            StockBalance.source_namespace == source_namespace,
            StockBalance.product_id == prod.id,
        )
        if scope.enforced and not scope.has_all_access:
            bal_stmt = bal_stmt.where(StockBalance.location_id.in_(scope.allowed_location_ids or [-1]))
        stock_qty = int(session.scalar(bal_stmt) or 0)
        metrics = [
            BusinessCardMetricPair(label="Giá bán", value=_fmt_vnd(prod.selling_price)),
            BusinessCardMetricPair(label="Tồn hiện tại", value=f"{stock_qty:,}".replace(",", ".")),
        ]
        if can_cost and prod.cost_price is not None:
            metrics.append(
                BusinessCardMetricPair(label="Giá vốn tham chiếu", value=_fmt_vnd(prod.cost_price))
            )
        return BusinessCardSummary(
            card_type=card_type,
            entity_id=prod.external_product_id,
            title=prod.product_name,
            subtitle=f"Mã: {prod.external_product_id}",
            status_label_vi="Đang bán" if prod.status == "ACTIVE" else "Ngừng bán",
            status_tone="success" if prod.status == "ACTIVE" else "neutral",
            metrics_preview=metrics,
            target_href=f"/products?q={prod.external_product_id}",
            access_status="ACCESSIBLE",
            cost_visibility=cost_vis,  # type: ignore[arg-type]
        )

    if card_type == "INVENTORY_LOT":
        if "inventory:view" not in perms:
            return _denied_card(card_type, entity_id, "Tài khoản không có quyền xem tồn kho & lô hàng.")
        lot = session.scalar(
            select(InventoryLot).where(
                InventoryLot.source_namespace == source_namespace,
                InventoryLot.public_id == entity_id,
            )
        )
        if lot is None:
            return _not_found_card(card_type, entity_id)
        if not _location_allowed(scope, lot.location_id):
            return _denied_card(card_type, entity_id, "Lô hàng thuộc chi nhánh ngoài phạm vi của bạn.")
        prod = session.get(Product, lot.product_id)
        loc = session.get(OrgLocation, lot.location_id)
        exp_txt = lot.expiry_date.strftime("%d/%m/%Y") if lot.expiry_date else "Chưa có hạn dùng"
        return BusinessCardSummary(
            card_type=card_type,
            entity_id=lot.public_id,
            title=f"Lô {lot.lot_code} — {prod.product_name if prod else 'Sản phẩm'}",
            subtitle=f"Hạn dùng: {exp_txt}",
            status_label_vi=lot.status,
            status_tone="warning" if lot.status == "QUARANTINED" else "info",
            location_name=loc.location_name if loc else None,
            metrics_preview=[
                BusinessCardMetricPair(label="Tồn lô", value=str(lot.remaining_quantity)),
                BusinessCardMetricPair(label="Hạn sử dụng", value=exp_txt),
            ],
            target_href=f"/advisor?advisor_tab=inventory&q={prod.external_product_id if prod else lot.lot_code}",
            access_status="ACCESSIBLE",
            cost_visibility=cost_vis,  # type: ignore[arg-type]
        )

    if card_type == "ALERT_TASK":
        if "alerts:view" not in perms:
            return _denied_card(card_type, entity_id, "Tài khoản không có quyền xem việc vận hành.")
        task = session.scalar(
            select(AlertOperationalTask).where(
                AlertOperationalTask.source_namespace == source_namespace,
                AlertOperationalTask.public_id == entity_id,
            )
        )
        if task is None:
            return _not_found_card(card_type, entity_id)
        if task.location_public_id and scope.enforced and not scope.has_all_access:
            if task.location_public_id not in scope.allowed_location_public_ids:
                return _denied_card(card_type, entity_id, "Công việc thuộc chi nhánh ngoài phạm vi của bạn.")
        st_map = {
            "OPEN": ("Cần xử lý", "warning"),
            "IN_PROGRESS": ("Đang thực hiện", "info"),
            "RESOLVED": ("Đã hoàn tất", "success"),
        }
        st_lbl, st_tone = st_map.get(task.status, (task.status, "neutral"))
        metrics = [BusinessCardMetricPair(label="Ưu tiên", value=task.priority)]
        if task.due_date:
            metrics.append(BusinessCardMetricPair(label="Hạn xử lý", value=task.due_date.strftime("%d/%m/%Y")))
        return BusinessCardSummary(
            card_type=card_type,
            entity_id=task.public_id,
            title=task.title,
            subtitle=(task.description or "")[:120] or None,
            status_label_vi=st_lbl,
            status_tone=st_tone,  # type: ignore[arg-type]
            location_name=task.location_name,
            metrics_preview=metrics,
            target_href=task.source_link_path or "/decisions",
            access_status="ACCESSIBLE",
            cost_visibility=cost_vis,  # type: ignore[arg-type]
        )

    if card_type == "REPORT_EXPORT":
        if "analytics:view" not in perms and "reports:manage" not in perms:
            return _denied_card(card_type, entity_id, "Tài khoản không có quyền xem báo cáo phân tích.")
        job = session.scalar(
            select(ReportExportRun).where(
                ReportExportRun.source_namespace == source_namespace,
                ReportExportRun.public_id == entity_id,
            )
        )
        if job is None:
            return _not_found_card(card_type, entity_id)
        rep_loc = job.location_id
        if not rep_loc:
            try:
                flt = json.loads(job.filters_json) if job.filters_json else {}
                if isinstance(flt, dict):
                    rep_loc = flt.get("location_id")
            except Exception:
                rep_loc = None
        if scope.enforced and not scope.has_all_access:
            if not rep_loc or str(rep_loc) not in scope.allowed_location_public_ids:
                return _denied_card(
                    card_type,
                    entity_id,
                    "Báo cáo chứa phạm vi ngoài chi nhánh được phân công của bạn.",
                )
        return BusinessCardSummary(
            card_type=card_type,
            entity_id=job.public_id,
            title=job.report_title or f"Báo cáo {job.report_type}",
            subtitle=job.artifact_filename or f"Định dạng {job.export_format.upper()}",
            status_label_vi="Sẵn sàng tải" if job.status == "SUCCEEDED" else job.status,
            status_tone="success" if job.status == "SUCCEEDED" else "info",
            metrics_preview=[
                BusinessCardMetricPair(label="Định dạng", value=str(job.export_format).upper()),
                BusinessCardMetricPair(label="Số dòng", value=str(job.row_count or 0)),
            ],
            target_href="/reports",
            access_status="ACCESSIBLE",
            cost_visibility=cost_vis,  # type: ignore[arg-type]
        )

    if card_type == "POLICY_DIRECTIVE":
        directive = session.scalar(
            select(MsgPolicyDirective).where(
                MsgPolicyDirective.source_namespace == source_namespace, MsgPolicyDirective.public_id == entity_id
            )
        )
        if directive is None:
            return _not_found_card(card_type, entity_id)
        stores = session.execute(
            select(OrgLocation.id, OrgLocation.location_name)
            .join(MsgPolicyDirectiveTarget, MsgPolicyDirectiveTarget.location_id == OrgLocation.id)
            .where(MsgPolicyDirectiveTarget.directive_id == directive.id)
            .order_by(OrgLocation.location_code)
        ).all()
        if not any(_location_allowed(scope, int(store_id)) for store_id, _ in stores):
            return _denied_card(card_type, entity_id, "Chính sách này áp dụng cho cơ sở khác.")
        return BusinessCardSummary(
            card_type=card_type,
            entity_id=directive.public_id,
            title=directive.title,
            subtitle=f"Chính sách {directive.directive_code}",
            status_label_vi={"URGENT": "Khẩn cấp", "IMPORTANT": "Quan trọng"}.get(directive.priority, "Định kỳ"),
            status_tone={"URGENT": "danger", "IMPORTANT": "warning"}.get(directive.priority, "info"),  # type: ignore[arg-type]
            location_name="Toàn chuỗi"
            if directive.is_chain_wide
            else ", ".join(name for store_id, name in stores if _location_allowed(scope, int(store_id)))[:200],
            metrics_preview=[BusinessCardMetricPair(label="Mục tiêu" if directive.source_type == "MANUAL" else "Tổng cộng", value=directive.key_metric)] if directive.key_metric else [],
            target_href=f"/messages?tab=policies&directive={directive.public_id}",
            access_status="ACCESSIBLE",
            cost_visibility="RESTRICTED",
        )

    return _not_found_card(card_type, entity_id)
