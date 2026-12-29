from __future__ import annotations

from datetime import date
from decimal import Decimal
import csv
import io
import json
import math
from typing import Iterable

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.errors import SalesImportNotFoundError, SalesOrderNotFoundError
from app.data_pipeline.schemas import DataClassification
from app.modules.analytics.reports_service import sanitize_csv_cell
from app.modules.auth.models import AuthUser
from app.modules.organization.models import OrgLocation
from app.modules.products.models import Product
from app.modules.products.repository import load_primary_media_by_product
from app.modules.sales.parser import ExistingOrderSnapshot
from app.modules.sales.models import (
    OperationalSaleOrder,
    SalesImportBatch,
    SalesImportError,
    SalesImportJob,
    SalesImportMappingProfile,
    SalesOrder,
    SalesOrderItem,
)
from app.modules.sales.profiles import DEFAULT_SOURCE_PROFILE_ID
from app.modules.sales.sale_money import PAYMENT_STATUS_NOW
from app.modules.sales.schemas import (
    ImportStatus,
    JobCheckpoint,
    JobStatus,
    JobType,
    MappingProfileItem,
    MappingProfileListResponse,
    OrderSortOption,
    PublishStatus,
    SalesImportBatchSummary,
    SalesImportDetailResponse,
    SalesImportErrorItem,
    SalesImportErrorListResponse,
    SalesImportJobInfo,
    SalesImportListResponse,
    SalesImportWarning,
    SalesOrderDetailResponse,
    SalesOrderLineItem,
    SalesOrderListResponse,
    SalesOrderListSummary,
    SalesOrderLocationOption,
    SalesOrderOrigin,
    SalesOrderOriginFilter,
    SalesOrderSummaryItem,
    SalesPreviewRow,
    format_decimal_vnd,
)

SOURCE_LABELS: dict[str, str] = {
    DEFAULT_SOURCE_PROFILE_ID: "Nguồn bán hàng chuẩn (VND)",
}


def compute_job_step_label(
    *,
    import_status: str,
    publish_status: str,
    job: SalesImportJob | None,
) -> str:
    """Return an honest Vietnamese step label derived strictly from persisted states."""
    if import_status == "PREVIEW_VALID":
        return "Đã kiểm tra hợp lệ, đang chờ xác nhận nhập"
    if import_status == "PREVIEW_INVALID":
        return "Tệp có lỗi hoặc xung đột dữ liệu, chưa thể xác nhận"
    if import_status == "FAILED_COMMIT":
        return "Lưu giao dịch thất bại, không có đơn hàng nào được ghi"
    if import_status == "QUEUED":
        return "Đang xếp hàng chờ xử lý nền"
    if import_status == "COMMITTING":
        return "Đang lưu giao dịch vào hệ thống"
    if import_status == "COMMITTED":
        if publish_status == "PUBLISHED":
            return "Đã lưu giao dịch và cập nhật báo cáo thành công"
        if publish_status == "PUBLISHING":
            return "Đã lưu giao dịch; đang cập nhật báo cáo phân tích"
        if publish_status == "FAILED_PUBLISH":
            return "Đã lưu giao dịch nhưng cập nhật báo cáo thất bại"
        if publish_status == "PENDING":
            if job is not None and job.checkpoint == "SNAPSHOT_EXPORTED":
                return "Đã tổng hợp số liệu; đang hoàn tất cập nhật báo cáo"
            return "Đã lưu giao dịch; đang chờ cập nhật báo cáo"
    return "Đang xử lý"


def _decode_mapping_json(raw_json: str | None) -> dict[str, str]:
    if not raw_json:
        return {}
    try:
        parsed = json.loads(raw_json)
    except (ValueError, TypeError):
        return {}
    if not isinstance(parsed, dict):
        return {}
    return {
        str(k): str(v)
        for k, v in parsed.items()
        if isinstance(k, str) and isinstance(v, str)
    }


def batch_to_summary(
    batch: SalesImportBatch,
    *,
    created_by_username: str,
    mapping_profile_public_id: str | None = None,
) -> SalesImportBatchSummary:
    can_commit = batch.import_status == "PREVIEW_VALID"
    can_retry = (
        batch.import_status == "COMMITTED"
        and batch.publish_status == "FAILED_PUBLISH"
    )
    return SalesImportBatchSummary(
        import_id=batch.public_id,
        filename=batch.original_filename,
        source_profile=batch.source_profile,
        source_label=SOURCE_LABELS.get(batch.source_profile, "Nguồn bán hàng chuẩn (VND)"),
        source_namespace=batch.source_namespace,
        data_classification=batch.data_classification,  # type: ignore[arg-type]
        provenance_confirmed_by=batch.provenance_confirmed_by,
        currency=batch.currency,
        file_format=batch.file_format,  # type: ignore[arg-type]
        selected_sheet_name=batch.selected_sheet_name,
        formula_policy=batch.formula_policy,  # type: ignore[arg-type]
        mapping_profile_id=mapping_profile_public_id,
        applied_mapping=_decode_mapping_json(batch.applied_mapping_json),
        batch_group_id=batch.batch_group_id,
        file_checksum_sha256=batch.file_checksum_sha256,
        file_size_bytes=batch.file_size_bytes,
        import_status=batch.import_status,  # type: ignore[arg-type]
        publish_status=batch.publish_status,  # type: ignore[arg-type]
        total_rows=batch.total_rows,
        valid_rows=batch.valid_rows,
        error_rows=batch.error_rows,
        warning_count=batch.warning_count,
        total_orders_in_file=batch.total_orders_in_file,
        new_orders_count=batch.new_orders_count,
        duplicate_orders_count=batch.duplicate_orders_count,
        conflict_orders_count=batch.conflict_orders_count,
        invalid_orders_count=max(
            0,
            batch.total_orders_in_file
            - batch.new_orders_count
            - batch.duplicate_orders_count
            - batch.conflict_orders_count,
        ),
        inserted_orders_count=batch.inserted_orders_count,
        inserted_items_count=batch.inserted_items_count,
        skipped_duplicate_orders_count=batch.skipped_duplicate_orders_count,
        error_code=batch.error_code,
        error_message=batch.error_message,
        gold_run_id=batch.gold_run_id,
        snapshot_id=batch.snapshot_id,
        snapshot_watermark=batch.snapshot_watermark,
        created_by_username=created_by_username,
        can_commit=can_commit,
        can_retry=can_retry,
        created_at=batch.created_at,
        committed_at=batch.committed_at,
        published_at=batch.published_at,
    )


def job_to_info(batch: SalesImportBatch, job: SalesImportJob) -> SalesImportJobInfo:
    return SalesImportJobInfo(
        job_id=job.public_id,
        job_type=job.job_type,  # type: ignore[arg-type]
        status=job.status,  # type: ignore[arg-type]
        checkpoint=job.checkpoint,  # type: ignore[arg-type]
        attempt_count=job.attempt_count,
        max_attempts=job.max_attempts,
        step_label=compute_job_step_label(
            import_status=batch.import_status,
            publish_status=batch.publish_status,
            job=job,
        ),
        error_code=job.error_code,
        error_message=job.error_message,
        created_at=job.created_at,
        started_at=job.started_at,
        db_committed_at=job.db_committed_at,
        finished_at=job.finished_at,
        updated_at=job.updated_at,
    )


def load_existing_orders_map(
    session: Session,
    *,
    source_namespace: str,
    external_order_ids: Iterable[str],
) -> dict[str, ExistingOrderSnapshot]:
    """Load existing committed order fingerprints for exact full-order deduplication/conflict checks."""
    id_list = sorted({oid for oid in external_order_ids if oid})
    if not id_list:
        return {}

    result: dict[str, ExistingOrderSnapshot] = {}
    chunk_size = 500
    for idx in range(0, len(id_list), chunk_size):
        chunk = id_list[idx : idx + chunk_size]
        rows = session.execute(
            select(
                SalesOrder.external_order_id,
                SalesOrder.content_hash_sha256,
                SalesOrder.order_date,
                SalesOrder.channel,
                SalesOrder.currency,
                SalesOrder.item_count,
            ).where(
                SalesOrder.source_namespace == source_namespace,
                SalesOrder.external_order_id.in_(chunk),
            )
        ).all()
        for row in rows:
            result[str(row[0])] = ExistingOrderSnapshot(
                external_order_id=str(row[0]),
                content_hash_sha256=str(row[1]),
                order_date=row[2],
                channel=str(row[3]),
                currency=str(row[4]),
                item_count=int(row[5]),
            )
    return result


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


ONLINE_ORDER_CHANNELS = ("ONLINE_STOREFRONT", "ONLINE_SANDBOX_TEST")


def _classify_order_origin(
    *,
    op_sale_pub_id: str | None,
    channel: str,
    raw_artifact_relpath: str | None,
) -> SalesOrderOrigin:
    if op_sale_pub_id:
        return "OPERATIONAL_POS"
    if (
        channel in ONLINE_ORDER_CHANNELS
        or (raw_artifact_relpath or "").startswith("commerce_sync/")
    ):
        return "ONLINE_STOREFRONT"
    return "HISTORICAL_IMPORT"


def _load_product_meta_by_ext_ids(
    session: Session,
    *,
    source_namespace: str,
    external_ids: Iterable[str],
) -> dict[str, tuple[str | None, str | None, str | None]]:
    """Batch-load (product_code, unit, thumbnail_url) keyed by external_product_id or product_code."""
    keys = sorted({k.strip() for k in external_ids if k and k.strip()})
    if not keys:
        return {}
    prod_rows = session.execute(
        select(
            Product.id,
            Product.external_product_id,
            Product.product_code,
            Product.unit,
        ).where(
            Product.source_namespace == source_namespace,
            or_(
                Product.external_product_id.in_(keys),
                Product.product_code.in_(keys),
            ),
        )
    ).all()
    if not prod_rows:
        return {}

    prod_ids = [int(r[0]) for r in prod_rows]
    photos = load_primary_media_by_product(session, source_namespace=source_namespace, product_ids=prod_ids)

    result: dict[str, tuple[str | None, str | None, str | None]] = {}
    for pid, ext_id, pcode, unit in prod_rows:
        val = (
            str(pcode) if pcode else None,
            str(unit) if unit else None,
            f"/api/v1/products/media/{media_id}/thumb"
            if (media_id := photos.get(int(pid), (None, None))[0]) is not None
            else None,
        )
        if ext_id:
            result[str(ext_id)] = val
        if pcode:
            result[str(pcode)] = val
    return result


def list_orders(
    session: Session,
    *,
    source_namespace: str,
    q: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    channel: str | None = None,
    category: str | None = None,
    origin: SalesOrderOriginFilter = "ALL",
    allowed_channels: tuple[str, ...] | None = None,
    allowed_location_ids: tuple[int, ...] | None = None,
    requested_location_pk: int | None = None,
    force_empty_location: bool = False,
    page: int = 1,
    page_size: int = 20,
    sort: OrderSortOption = "order_date_desc",
) -> SalesOrderListResponse:
    """Query committed PostgreSQL sales orders with parameterized search, filter, sort, and totals."""
    loc_conds = [
        OrgLocation.source_namespace == source_namespace,
        OrgLocation.status == "ACTIVE",
        OrgLocation.is_system_unknown.is_(False),
    ]
    if allowed_location_ids is not None:
        if allowed_location_ids:
            loc_conds.append(OrgLocation.id.in_(allowed_location_ids))
        else:
            loc_conds.append(OrgLocation.id == -1)
    available_locations = [
        SalesOrderLocationOption(
            location_id=str(pub_id),
            location_code=str(code),
            location_name=str(name),
        )
        for pub_id, code, name in session.execute(
            select(OrgLocation.public_id, OrgLocation.location_code, OrgLocation.location_name)
            .where(*loc_conds)
            .order_by(OrgLocation.location_name.asc(), OrgLocation.id.asc())
        ).all()
    ]

    draft_conds = [
        OperationalSaleOrder.source_namespace == source_namespace,
        OperationalSaleOrder.status == "DRAFT",
    ]
    if allowed_location_ids is not None:
        if allowed_location_ids:
            draft_conds.append(OperationalSaleOrder.location_id.in_(allowed_location_ids))
        else:
            draft_conds.append(OperationalSaleOrder.id == -1)
    if requested_location_pk is not None:
        draft_conds.append(OperationalSaleOrder.location_id == requested_location_pk)
    pending_draft_count = int(
        session.scalar(select(func.count(OperationalSaleOrder.id)).where(*draft_conds)) or 0
    )

    def _empty_response() -> SalesOrderListResponse:
        return SalesOrderListResponse(
            items=[],
            total=0,
            page=page,
            page_size=page_size,
            total_pages=0,
            summary=SalesOrderListSummary(
                total_orders=0,
                total_quantity=0,
                total_revenue="0",
                currency="VND",
                pending_draft_orders_count=pending_draft_count,
                unpublished_orders_count=0,
            ),
            available_channels=[],
            available_locations=available_locations,
        )

    if force_empty_location:
        return _empty_response()

    filters = [SalesOrder.source_namespace == source_namespace]
    scope_predicate = None
    if allowed_location_ids is not None:
        if not allowed_location_ids:
            return _empty_response()
        if allowed_channels:
            scope_predicate = or_(
                SalesOrder.location_id.in_(allowed_location_ids),
                and_(
                    SalesOrder.location_id.is_(None),
                    SalesOrder.channel.in_(allowed_channels),
                ),
            )
        else:
            scope_predicate = SalesOrder.location_id.in_(allowed_location_ids)
        filters.append(scope_predicate)
    elif allowed_channels is not None:
        if not allowed_channels:
            return _empty_response()
        scope_predicate = SalesOrder.channel.in_(allowed_channels)
        filters.append(scope_predicate)

    if requested_location_pk is not None:
        filters.append(SalesOrder.location_id == requested_location_pk)
    if origin != "ALL":
        op_order_exists = (
            select(OperationalSaleOrder.id)
            .where(OperationalSaleOrder.linked_sales_order_id == SalesOrder.id)
            .correlate(SalesOrder)
            .exists()
        )
        online_batch_exists = (
            select(SalesImportBatch.id)
            .where(
                SalesImportBatch.id == SalesOrder.import_batch_id,
                SalesImportBatch.raw_artifact_relpath.like("commerce_sync/%"),
            )
            .correlate(SalesOrder)
            .exists()
        )
        is_online_pred = or_(
            SalesOrder.channel.in_(ONLINE_ORDER_CHANNELS),
            online_batch_exists,
        )
        if origin == "OPERATIONAL_POS":
            filters.append(op_order_exists)
        elif origin == "ONLINE_STOREFRONT":
            filters.append(and_(~op_order_exists, is_online_pred))
        else:
            filters.append(and_(~op_order_exists, ~is_online_pred))

    normalized_q = q.strip() if q else ""
    if normalized_q:
        pattern = f"%{_escape_like(normalized_q)}%"
        item_exists = (
            select(SalesOrderItem.id)
            .where(
                SalesOrderItem.order_id == SalesOrder.id,
                or_(
                    SalesOrderItem.product_id.ilike(pattern, escape="\\"),
                    SalesOrderItem.product_name.ilike(pattern, escape="\\"),
                    SalesOrderItem.category.ilike(pattern, escape="\\"),
                ),
            )
            .exists()
        )
        sp_code_ext_ids = [
            str(ext)
            for ext in session.scalars(
                select(Product.external_product_id).where(
                    Product.source_namespace == source_namespace,
                    Product.product_code.ilike(pattern, escape="\\"),
                )
            ).all()
            if ext
        ]
        search_preds = [
            SalesOrder.external_order_id.ilike(pattern, escape="\\"),
            SalesOrder.channel.ilike(pattern, escape="\\"),
            item_exists,
        ]
        if sp_code_ext_ids:
            search_preds.append(
                select(SalesOrderItem.id)
                .where(
                    SalesOrderItem.order_id == SalesOrder.id,
                    SalesOrderItem.product_id.in_(sp_code_ext_ids),
                )
                .exists()
            )
        filters.append(or_(*search_preds))

    if date_from is not None:
        filters.append(SalesOrder.order_date >= date_from)
    if date_to is not None:
        filters.append(SalesOrder.order_date <= date_to)

    normalized_channel = channel.strip() if channel else ""
    if normalized_channel:
        filters.append(SalesOrder.channel == normalized_channel)

    normalized_category = category.strip() if category else ""
    if normalized_category:
        cat_exists = (
            select(SalesOrderItem.id)
            .where(
                SalesOrderItem.order_id == SalesOrder.id,
                func.lower(SalesOrderItem.category) == normalized_category.lower(),
            )
            .exists()
        )
        filters.append(cat_exists)

    agg_row = session.execute(
        select(
            func.count(SalesOrder.id),
            func.coalesce(func.sum(SalesOrder.total_quantity), 0),
            func.coalesce(func.sum(SalesOrder.total_revenue), 0),
        ).where(*filters)
    ).one()
    total = int(agg_row[0] or 0)
    total_qty = int(agg_row[1] or 0)
    total_rev = Decimal(agg_row[2] or 0)

    unpublished_orders_count = int(
        session.scalar(
            select(func.count(SalesOrder.id))
            .join(SalesImportBatch, SalesOrder.import_batch_id == SalesImportBatch.id)
            .where(*filters, SalesImportBatch.publish_status != "PUBLISHED")
        )
        or 0
    )

    sort_clauses = {
        "order_date_desc": (SalesOrder.order_date.desc(), SalesOrder.id.desc()),
        "order_date_asc": (SalesOrder.order_date.asc(), SalesOrder.id.asc()),
        "total_revenue_desc": (SalesOrder.total_revenue.desc(), SalesOrder.id.desc()),
        "total_revenue_asc": (SalesOrder.total_revenue.asc(), SalesOrder.id.asc()),
        "created_at_desc": (SalesOrder.created_at.desc(), SalesOrder.id.desc()),
    }[sort]

    offset = (page - 1) * page_size
    order_rows = session.execute(
        select(
            SalesOrder,
            SalesImportBatch.public_id,
            SalesImportBatch.publish_status,
            SalesImportBatch.raw_artifact_relpath,
            OperationalSaleOrder.public_id,
            OperationalSaleOrder.status,
            PAYMENT_STATUS_NOW,
            OperationalSaleOrder.customer_display_label,
            OrgLocation.public_id,
            OrgLocation.location_code,
            OrgLocation.location_name,
        )
        .join(SalesImportBatch, SalesOrder.import_batch_id == SalesImportBatch.id)
        .outerjoin(
            OperationalSaleOrder,
            OperationalSaleOrder.linked_sales_order_id == SalesOrder.id,
        )
        .outerjoin(OrgLocation, SalesOrder.location_id == OrgLocation.id)
        .where(*filters)
        .order_by(*sort_clauses)
        .offset(offset)
        .limit(page_size)
    ).all()

    chan_filters = [SalesOrder.source_namespace == source_namespace]
    if scope_predicate is not None:
        chan_filters.append(scope_predicate)
    if requested_location_pk is not None:
        chan_filters.append(SalesOrder.location_id == requested_location_pk)
    available_channels = [
        str(val)
        for val in session.scalars(
            select(SalesOrder.channel)
            .where(*chan_filters)
            .distinct()
            .order_by(SalesOrder.channel.asc())
        ).all()
    ]

    items: list[SalesOrderSummaryItem] = []
    for (
        order,
        import_public_id,
        batch_publish_status,
        raw_artifact_relpath,
        op_sale_pub_id,
        op_status,
        op_payment_status,
        op_customer_label,
        loc_pub_id,
        loc_code,
        loc_name,
    ) in order_rows:
        ord_origin = _classify_order_origin(
            op_sale_pub_id=str(op_sale_pub_id) if op_sale_pub_id else None,
            channel=order.channel,
            raw_artifact_relpath=str(raw_artifact_relpath) if raw_artifact_relpath else None,
        )
        # Never fabricate operational statuses for historical imported rows.
        if ord_origin == "OPERATIONAL_POS":
            order_status = str(op_status) if op_status else "CONFIRMED"
            payment_status = str(op_payment_status) if op_payment_status else None
            stock_issue_status = "ISSUED"
            customer_name = str(op_customer_label) if op_customer_label else "Khách lẻ"
        elif ord_origin == "ONLINE_STOREFRONT":
            order_status = "COMPLETED"
            payment_status = "PAID"
            stock_issue_status = "ISSUED"
            customer_name = "Khách đặt trực tuyến"
        else:
            order_status = None
            payment_status = None
            stock_issue_status = None
            customer_name = None

        items.append(
            SalesOrderSummaryItem(
                order_id=order.public_id,
                external_order_id=order.external_order_id,
                order_origin=ord_origin,
                operational_sale_id=str(op_sale_pub_id) if op_sale_pub_id else None,
                order_date=order.order_date,
                channel=order.channel,
                location_id=str(loc_pub_id) if loc_pub_id else None,
                branch_code=str(loc_code) if loc_code else None,
                location_name=str(loc_name) if loc_name else None,
                customer_name=customer_name,
                order_status=order_status,
                payment_status=payment_status,
                stock_issue_status=stock_issue_status,
                publish_status=batch_publish_status,  # type: ignore[arg-type]
                currency=order.currency,
                item_count=order.item_count,
                total_quantity=order.total_quantity,
                total_revenue=format_decimal_vnd(order.total_revenue),
                import_id=str(import_public_id),
                created_at=order.created_at,
            )
        )

    total_pages = math.ceil(total / page_size) if total > 0 else 0
    return SalesOrderListResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
        summary=SalesOrderListSummary(
            total_orders=total,
            total_quantity=total_qty,
            total_revenue=format_decimal_vnd(total_rev),
            currency="VND",
        ),
        available_channels=available_channels,
        available_locations=available_locations,
        pending_draft_orders_count=pending_draft_count,
        unpublished_orders_count=unpublished_orders_count,
    )


def get_order_detail(
    session: Session,
    *,
    source_namespace: str,
    order_public_id: str,
    allowed_channels: tuple[str, ...] | None = None,
    allowed_location_ids: tuple[int, ...] | None = None,
) -> SalesOrderDetailResponse:
    """Load full order header, exact totals, and line items by strict public ID."""
    row = session.execute(
        select(
            SalesOrder,
            SalesImportBatch.public_id,
            SalesImportBatch.publish_status,
            SalesImportBatch.raw_artifact_relpath,
            OperationalSaleOrder.public_id,
            OperationalSaleOrder.status,
            PAYMENT_STATUS_NOW,
            OperationalSaleOrder.customer_display_label,
            OrgLocation.public_id,
            OrgLocation.location_code,
            OrgLocation.location_name,
        )
        .join(SalesImportBatch, SalesOrder.import_batch_id == SalesImportBatch.id)
        .outerjoin(
            OperationalSaleOrder,
            OperationalSaleOrder.linked_sales_order_id == SalesOrder.id,
        )
        .outerjoin(OrgLocation, SalesOrder.location_id == OrgLocation.id)
        .options(selectinload(SalesOrder.items))
        .where(
            SalesOrder.source_namespace == source_namespace,
            SalesOrder.public_id == order_public_id,
        )
    ).first()
    if row is None:
        raise SalesOrderNotFoundError()

    (
        order,
        import_public_id,
        batch_publish_status,
        raw_artifact_relpath,
        op_sale_pub_id,
        op_status,
        op_payment_status,
        op_customer_label,
        loc_pub_id,
        loc_code,
        loc_name,
    ) = row
    if allowed_location_ids is not None:
        if order.location_id is not None:
            if order.location_id not in allowed_location_ids:
                from app.core.errors import LocationAccessDeniedError

                raise LocationAccessDeniedError()
        elif not allowed_channels or order.channel not in allowed_channels:
            from app.core.errors import LocationAccessDeniedError

            raise LocationAccessDeniedError()
    elif allowed_channels is not None and order.channel not in allowed_channels:
        from app.core.errors import LocationAccessDeniedError

        raise LocationAccessDeniedError()
    sorted_items = sorted(
        order.items,
        key=lambda item: (item.source_row_number, item.product_id),
    )

    prod_meta = _load_product_meta_by_ext_ids(
        session,
        source_namespace=source_namespace,
        external_ids=[item.product_id for item in sorted_items],
    )
    ord_origin = _classify_order_origin(
        op_sale_pub_id=str(op_sale_pub_id) if op_sale_pub_id else None,
        channel=order.channel,
        raw_artifact_relpath=str(raw_artifact_relpath) if raw_artifact_relpath else None,
    )
    if ord_origin == "OPERATIONAL_POS":
        order_status = str(op_status) if op_status else "CONFIRMED"
        payment_status = str(op_payment_status) if op_payment_status else None
        stock_issue_status = "ISSUED"
        customer_name = str(op_customer_label) if op_customer_label else "Khách lẻ"
    elif ord_origin == "ONLINE_STOREFRONT":
        order_status = "COMPLETED"
        payment_status = "PAID"
        stock_issue_status = "ISSUED"
        customer_name = "Khách đặt trực tuyến"
    else:
        order_status = None
        payment_status = None
        stock_issue_status = None
        customer_name = None

    return SalesOrderDetailResponse(
        order_id=order.public_id,
        external_order_id=order.external_order_id,
        order_origin=ord_origin,
        operational_sale_id=str(op_sale_pub_id) if op_sale_pub_id else None,
        source_namespace=order.source_namespace,
        order_date=order.order_date,
        channel=order.channel,
        location_id=str(loc_pub_id) if loc_pub_id else None,
        branch_code=str(loc_code) if loc_code else None,
        location_name=str(loc_name) if loc_name else None,
        customer_name=customer_name,
        order_status=order_status,
        payment_status=payment_status,
        stock_issue_status=stock_issue_status,
        publish_status=batch_publish_status,  # type: ignore[arg-type]
        currency=order.currency,
        data_classification=order.data_classification,  # type: ignore[arg-type]
        item_count=order.item_count,
        total_quantity=order.total_quantity,
        total_revenue=format_decimal_vnd(order.total_revenue),
        import_id=str(import_public_id),
        created_at=order.created_at,
        items=[
            SalesOrderLineItem(
                product_id=item.product_id,
                product_code=(prod_meta.get(item.product_id) or (None, None, None))[0],
                product_name=item.product_name,
                category=item.category,
                unit=(prod_meta.get(item.product_id) or (None, None, None))[1],
                thumbnail_url=(prod_meta.get(item.product_id) or (None, None, None))[2],
                quantity=item.quantity,
                unit_price=format_decimal_vnd(item.unit_price),
                line_revenue=format_decimal_vnd(item.line_revenue),
                source_row_number=item.source_row_number,
            )
            for item in sorted_items
        ],
    )


def _decode_json_list[T](raw_json: str | None, validator: type[T]) -> list[T]:
    if not raw_json:
        return []
    try:
        parsed = json.loads(raw_json)
    except (json.JSONDecodeError, TypeError):
        return []
    if not isinstance(parsed, list):
        return []
    return [validator.model_validate(item) for item in parsed]  # type: ignore[attr-defined]


def list_imports(
    session: Session,
    *,
    source_namespace: str,
    created_by_user_id: int | None = None,
    page: int = 1,
    page_size: int = 10,
) -> SalesImportListResponse:
    """List paginated CSV/XLSX import history ordered newest first (excluding internal POS & storefront sync batches)."""
    internal_op_batch_exists = (
        select(OperationalSaleOrder.id)
        .where(OperationalSaleOrder.linked_import_batch_id == SalesImportBatch.id)
        .correlate(SalesImportBatch)
        .exists()
    )
    conds = [
        SalesImportBatch.source_namespace == source_namespace,
        ~internal_op_batch_exists,
        ~SalesImportBatch.raw_artifact_relpath.like("commerce_sync/%"),
    ]
    if created_by_user_id is not None:
        conds.append(SalesImportBatch.created_by_user_id == created_by_user_id)
    total = int(
        session.scalar(
            select(func.count(SalesImportBatch.id)).where(*conds)
        )
        or 0
    )
    offset = (page - 1) * page_size
    rows = session.execute(
        select(SalesImportBatch, AuthUser.username, SalesImportMappingProfile.public_id)
        .join(AuthUser, SalesImportBatch.created_by_user_id == AuthUser.id)
        .outerjoin(
            SalesImportMappingProfile,
            SalesImportBatch.mapping_profile_id == SalesImportMappingProfile.id,
        )
        .where(*conds)
        .order_by(SalesImportBatch.created_at.desc(), SalesImportBatch.id.desc())
        .offset(offset)
        .limit(page_size)
    ).all()

    items = [
        batch_to_summary(
            batch,
            created_by_username=str(username),
            mapping_profile_public_id=str(mp_public_id) if mp_public_id else None,
        )
        for batch, username, mp_public_id in rows
    ]
    total_pages = math.ceil(total / page_size) if total > 0 else 0
    return SalesImportListResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


def get_import_detail(
    session: Session,
    *,
    source_namespace: str,
    import_public_id: str,
    error_preview_limit: int = 25,
) -> SalesImportDetailResponse:
    """Fetch import batch status, warnings, bounded preview sample, error preview, and latest job."""
    row = session.execute(
        select(SalesImportBatch, AuthUser.username, SalesImportMappingProfile.public_id)
        .join(AuthUser, SalesImportBatch.created_by_user_id == AuthUser.id)
        .outerjoin(
            SalesImportMappingProfile,
            SalesImportBatch.mapping_profile_id == SalesImportMappingProfile.id,
        )
        .where(
            SalesImportBatch.source_namespace == source_namespace,
            SalesImportBatch.public_id == import_public_id,
        )
    ).first()
    if row is None:
        raise SalesImportNotFoundError()

    batch, username, mp_public_id = row
    total_errors = int(
        session.scalar(
            select(func.count(SalesImportError.id)).where(
                SalesImportError.batch_id == batch.id
            )
        )
        or 0
    )
    error_rows = session.scalars(
        select(SalesImportError)
        .where(SalesImportError.batch_id == batch.id)
        .order_by(SalesImportError.row_number.asc(), SalesImportError.id.asc())
        .limit(error_preview_limit)
    ).all()

    latest_job = session.scalar(
        select(SalesImportJob)
        .where(SalesImportJob.batch_id == batch.id)
        .order_by(SalesImportJob.created_at.desc(), SalesImportJob.id.desc())
        .limit(1)
    )

    warnings = _decode_json_list(batch.warnings_json, SalesImportWarning)
    preview_rows = _decode_json_list(batch.preview_sample_json, SalesPreviewRow)

    return SalesImportDetailResponse(
        batch=batch_to_summary(
            batch,
            created_by_username=str(username),
            mapping_profile_public_id=str(mp_public_id) if mp_public_id else None,
        ),
        warnings=warnings,
        preview_rows=preview_rows,
        errors_preview=[
            SalesImportErrorItem(
                row_number=err.row_number,
                field_name=err.field_name,
                error_code=err.error_code,
                message=err.message,
                order_id_ref=err.order_id_ref,
                product_id_ref=err.product_id_ref,
            )
            for err in error_rows
        ],
        has_more_errors=total_errors > len(error_rows),
        latest_job=job_to_info(batch, latest_job) if latest_job is not None else None,
    )


def list_import_errors(
    session: Session,
    *,
    source_namespace: str,
    import_public_id: str,
    page: int = 1,
    page_size: int = 25,
) -> SalesImportErrorListResponse:
    """List paginated row-level validation/conflict errors for a batch."""
    batch = session.scalar(
        select(SalesImportBatch).where(
            SalesImportBatch.source_namespace == source_namespace,
            SalesImportBatch.public_id == import_public_id,
        )
    )
    if batch is None:
        raise SalesImportNotFoundError()

    total = int(
        session.scalar(
            select(func.count(SalesImportError.id)).where(
                SalesImportError.batch_id == batch.id
            )
        )
        or 0
    )
    offset = (page - 1) * page_size
    err_rows = session.scalars(
        select(SalesImportError)
        .where(SalesImportError.batch_id == batch.id)
        .order_by(SalesImportError.row_number.asc(), SalesImportError.id.asc())
        .offset(offset)
        .limit(page_size)
    ).all()

    total_pages = math.ceil(total / page_size) if total > 0 else 0
    return SalesImportErrorListResponse(
        import_id=batch.public_id,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
        items=[
            SalesImportErrorItem(
                row_number=err.row_number,
                field_name=err.field_name,
                error_code=err.error_code,
                message=err.message,
                order_id_ref=err.order_id_ref,
                product_id_ref=err.product_id_ref,
            )
            for err in err_rows
        ],
    )


def mapping_profile_to_item(
    row: SalesImportMappingProfile,
    *,
    created_by_username: str | None = None,
) -> MappingProfileItem:
    return MappingProfileItem(
        profile_id=row.public_id,
        source_namespace=row.source_namespace,
        source_profile=row.source_profile,
        profile_name=row.profile_name,
        file_format=row.file_format,  # type: ignore[arg-type]
        sheet_name=row.sheet_name,
        formula_policy=row.formula_policy,  # type: ignore[arg-type]
        column_mapping=_decode_mapping_json(row.column_mapping_json),
        created_by_username=created_by_username,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def list_mapping_profiles(
    session: Session,
    *,
    source_namespace: str,
) -> MappingProfileListResponse:
    """List reusable saved column mapping profiles for the active source namespace."""
    rows = session.execute(
        select(SalesImportMappingProfile, AuthUser.username)
        .outerjoin(AuthUser, SalesImportMappingProfile.created_by_user_id == AuthUser.id)
        .where(SalesImportMappingProfile.source_namespace == source_namespace)
        .order_by(SalesImportMappingProfile.updated_at.desc(), SalesImportMappingProfile.id.desc())
    ).all()
    items = [
        mapping_profile_to_item(profile_row, created_by_username=username)
        for profile_row, username in rows
    ]
    return MappingProfileListResponse(items=items, total=len(items))


def export_import_errors_csv(
    session: Session,
    *,
    source_namespace: str,
    import_public_id: str,
) -> tuple[bytes, str]:
    """Export all validation/conflict errors for an import batch as sanitized UTF-8 BOM CSV."""
    batch = session.scalar(
        select(SalesImportBatch).where(
            SalesImportBatch.source_namespace == source_namespace,
            SalesImportBatch.public_id == import_public_id,
        )
    )
    if batch is None:
        raise SalesImportNotFoundError()

    err_rows = session.scalars(
        select(SalesImportError)
        .where(SalesImportError.batch_id == batch.id)
        .order_by(SalesImportError.row_number.asc(), SalesImportError.id.asc())
    ).all()

    buf = io.StringIO(newline="")
    writer = csv.writer(buf, lineterminator="\r\n")
    writer.writerow(["row_number", "field_name", "error_code", "message", "order_id_ref", "product_id_ref"])
    for err in err_rows:
        writer.writerow(
            [
                str(err.row_number),
                sanitize_csv_cell(err.field_name or ""),
                sanitize_csv_cell(err.error_code),
                sanitize_csv_cell(err.message),
                sanitize_csv_cell(err.order_id_ref or ""),
                sanitize_csv_cell(err.product_id_ref or ""),
            ]
        )

    csv_bytes = ("\ufeff" + buf.getvalue()).encode("utf-8")
    download_filename = f"import-errors-{batch.public_id}.csv"
    return csv_bytes, download_filename
