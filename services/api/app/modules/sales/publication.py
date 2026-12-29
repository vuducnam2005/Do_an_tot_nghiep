"""One place that asks for the published figures to be rebuilt, and that says how far they are behind the ledger.

A sale or a return raises `data_version` and queues one worker job in its own transaction. The worker publishes a new
snapshot and raises `published_version`; until then every report keeps reading the previous snapshot.
"""

from __future__ import annotations

from datetime import date, datetime, timezone
import secrets
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import func, select, text, update
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppServiceError, GoldDatasetNotReadyError
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.gold_manifest import load_active_gold_snapshot
from app.modules.commerce.models import CommerceOrder, CommerceOutboxEvent
from app.modules.finance.models import SalesCustomerReturn
from app.modules.organization.access import UserLocationScope
from app.modules.sales.models import SalesImportBatch, SalesImportJob, SalesOrder, SalesPublishState
from app.modules.sales.profiles import SalesSourceProfile, resolve_sales_source_profile

ReportState = Literal["NOT_COUNTED", "RECORDED", "UPDATING", "UPDATED", "INCOMPLETE", "FAILED"]
REPORT_STATE_LABELS: dict[str, str] = {
    "NOT_COUNTED": "Chưa tính vào doanh thu",
    "RECORDED": "Đã ghi nhận giao dịch",
    "UPDATING": "Đang cập nhật báo cáo",
    "UPDATED": "Đã cập nhật báo cáo",
    "INCOMPLETE": "Cập nhật chưa hoàn tất",
    "FAILED": "Cập nhật lỗi, cần thử lại",
}
_ACTIVE_JOBS = ("QUEUED", "RUNNING")
# A completed order that was paid belongs in the revenue book, whatever happens to its money afterwards.
COUNTED_PAYMENT_STATUSES = ("PAID", "PARTIALLY_REFUNDED", "REFUND_PENDING", "REFUNDED", "OVERPAID_REVIEW")


class OrderReturnReportStatus(BaseModel):
    return_id: str
    return_code: str
    return_date: date
    returned_revenue_vnd: int
    state: ReportState
    state_label_vi: str


class OrderReportStatus(BaseModel):
    """Where one online order stands on its way into the revenue reports."""

    state: ReportState
    state_label_vi: str
    sale_date: date | None = None
    returns: list[OrderReturnReportStatus] = []


class DataStatusResponse(BaseModel):
    """How current the published figures are. `state` never says UP_TO_DATE while a change is only queued."""

    state: Literal["UP_TO_DATE", "UPDATING", "INCOMPLETE", "FAILED"]
    title_vi: str
    message_vi: str
    data_updated_at: datetime | None = None
    published_at: datetime | None = None
    latest_data_date: date | None = None
    latest_return_date: date | None = None  # may be later than the last sale day
    snapshot_id: str | None = None
    data_version: int = 0
    published_version: int = 0
    pending_orders_count: int = 0
    pending_returns_count: int = 0
    returns_included: bool = False
    can_refresh: bool = False


def lock_publish_state(
    session: Session, *, source_namespace: str, currency: str, data_classification: str
) -> SalesPublishState:
    """Row lock on the version counter of one data scope, created on first use."""
    stmt = (
        select(SalesPublishState)
        .where(
            SalesPublishState.source_namespace == source_namespace,
            SalesPublishState.currency == currency,
            SalesPublishState.data_classification == data_classification,
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    state = session.scalar(stmt)
    if state is None:
        session.execute(
            text(
                "INSERT INTO sales_publish_state "
                "(source_namespace, currency, data_classification, data_version, published_version) "
                "VALUES (:ns, :curr, :cls, 0, 0) "
                "ON CONFLICT (source_namespace, currency, data_classification) DO NOTHING"
            ),
            {"ns": source_namespace, "curr": currency, "cls": data_classification},
        )
        state = session.scalar(stmt)
        assert state is not None
    return state


def queue_publication_in_tx(session: Session, *, batch: SalesImportBatch, now: datetime) -> int:
    """Raise the data version and queue one job, inside the transaction that recorded the change."""
    state = lock_publish_state(
        session,
        source_namespace=batch.source_namespace,
        currency=batch.currency,
        data_classification=batch.data_classification,
    )
    state.data_version += 1
    state.updated_at = now
    watermark = int(state.data_version)
    batch.publish_status = "PENDING"
    batch.snapshot_watermark = watermark
    batch.error_code = None
    batch.error_message = None
    batch.updated_at = now
    session.add(
        SalesImportJob(
            public_id=f"job_{secrets.token_hex(8)}",
            batch_id=batch.id,
            job_type="PUBLISH_ONLY",
            status="QUEUED",
            checkpoint="DB_COMMITTED",
            attempt_count=0,
            max_attempts=3,
            snapshot_watermark=watermark,
            created_at=now,
            db_committed_at=now,
            updated_at=now,
        )
    )
    return watermark


def queue_return_publication_in_tx(
    session: Session,
    *,
    profile: SalesSourceProfile,
    customer_return: SalesCustomerReturn,
    data_classification: str,
    actor_user_id: int,
    now: datetime,
) -> None:
    """Every posted return asks for one rebuild of its own; the return keeps the link, so its state can be shown."""
    code = customer_return.return_code
    batch = SalesImportBatch(
        public_id=f"imp_{secrets.token_hex(8)}",
        source_namespace=customer_return.source_namespace,
        source_profile=profile.profile_id,
        data_classification=data_classification,
        currency=customer_return.currency,
        original_filename=f"{code.lower()}.csv",
        file_checksum_sha256=secrets.token_hex(32),
        file_size_bytes=1,
        raw_artifact_relpath=f"customer_returns/{code.lower()}.csv",
        import_status="COMMITTED",
        publish_status="NOT_STARTED",
        file_format="CSV",
        formula_policy="REJECT",
        total_rows=int(customer_return.total_returned_items_count),
        valid_rows=int(customer_return.total_returned_items_count),
        created_by_user_id=actor_user_id,
        committed_at=now,
        created_at=now,
        updated_at=now,
    )
    session.add(batch)
    session.flush()
    customer_return.publication_batch_id = batch.id
    if data_classification == profile.data_classification:
        queue_publication_in_tx(session, batch=batch, now=now)


def published_version_in_use(settings: Settings, *, state: SalesPublishState | None, source_namespace: str) -> int:
    """Version of the snapshot people read now: an older one may have been put back after the last publish."""
    try:
        manifest = load_active_gold_snapshot(PipelinePaths.from_settings(settings)).manifest
    except GoldDatasetNotReadyError:
        return 0
    if state is None or manifest.source_namespace != source_namespace:
        return 0
    return min(int(state.published_version), int(manifest.snapshot_version or 0))


def report_state_of_batch(
    session: Session, *, batch: SalesImportBatch | None, state: SalesPublishState | None, version_in_use: int
) -> ReportState:
    """How far one recorded sale or return has come on its way into the reports."""
    if batch is None:
        return "RECORDED"
    if batch.snapshot_watermark is None:
        # Recorded before requests were tracked. Every snapshot holds all orders saved until then.
        covered = state is not None and state.published_at is not None and batch.created_at < state.published_at
        return "UPDATED" if covered and version_in_use > 0 else "RECORDED"
    if int(batch.snapshot_watermark) <= version_in_use:
        return "UPDATED"
    active = session.scalar(
        select(SalesImportJob.id)
        .where(SalesImportJob.batch_id == batch.id, SalesImportJob.status.in_(_ACTIVE_JOBS))
        .limit(1)
    )
    if active is not None:
        return "UPDATING"
    return "FAILED" if batch.publish_status == "FAILED_PUBLISH" else "INCOMPLETE"


def get_order_report_status(session: Session, *, settings: Settings, order: CommerceOrder) -> OrderReportStatus:
    def status(value: ReportState, **fields: object) -> OrderReportStatus:
        return OrderReportStatus(state=value, state_label_vi=REPORT_STATE_LABELS[value], **fields)

    if order.synced_sales_order_id is None:
        counts = (
            order.order_status == "COMPLETED"
            and order.payment_status in COUNTED_PAYMENT_STATUSES
            and order.paid_amount_vnd > 0
        )
        return status("INCOMPLETE" if counts else "NOT_COUNTED")
    sale = session.get(SalesOrder, order.synced_sales_order_id)
    if sale is None:
        return status("INCOMPLETE")
    state = session.scalar(
        select(SalesPublishState).where(
            SalesPublishState.source_namespace == sale.source_namespace,
            SalesPublishState.currency == sale.currency,
            SalesPublishState.data_classification == sale.data_classification,
        )
    )
    in_use = published_version_in_use(settings, state=state, source_namespace=sale.source_namespace)

    def of(batch_id: int | None) -> ReportState:
        batch = session.get(SalesImportBatch, batch_id) if batch_id is not None else None
        return report_state_of_batch(session, batch=batch, state=state, version_in_use=in_use)

    returns = []
    for item in session.scalars(
        select(SalesCustomerReturn)
        .where(SalesCustomerReturn.commerce_order_id == order.id)
        .order_by(SalesCustomerReturn.id)
    ):
        item_state = of(item.publication_batch_id)
        returns.append(
            OrderReturnReportStatus(
                return_id=item.public_id,
                return_code=item.return_code,
                return_date=item.return_date,
                returned_revenue_vnd=int(item.reversed_net_revenue_amount),
                state=item_state,
                state_label_vi=REPORT_STATE_LABELS[item_state],
            )
        )
    return status(of(sale.import_batch_id), sale_date=sale.order_date, returns=returns)


def _in_scope(column: object, scope: UserLocationScope | None) -> list[object]:
    if scope is None or not scope.enforced or scope.has_all_access:
        return []
    return [column.in_(scope.allowed_location_ids)]  # type: ignore[attr-defined]


def _profile_batches(profile: SalesSourceProfile) -> list[object]:
    return [
        SalesImportBatch.source_namespace == profile.source_namespace,
        SalesImportBatch.source_profile == profile.profile_id,
        SalesImportBatch.currency == profile.currency,
        SalesImportBatch.data_classification == profile.data_classification,
        SalesImportBatch.import_status == "COMMITTED",
    ]


def get_data_status(
    session: Session | None, *, settings: Settings, scope: UserLocationScope | None, may_refresh: bool
) -> DataStatusResponse:
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    try:
        snapshot = load_active_gold_snapshot(PipelinePaths.from_settings(settings))
    except GoldDatasetNotReadyError:
        snapshot = None
    if snapshot is not None and snapshot.manifest.source_namespace not in (ns, None):
        snapshot = None
    manifest = snapshot.manifest if snapshot is not None else None
    figures = {
        "data_updated_at": manifest.published_at if manifest else None,
        "latest_data_date": manifest.period_end if manifest else None,
        "snapshot_id": manifest.snapshot_id if manifest else None,
        "returns_included": snapshot is not None and snapshot.returns_parquet is not None,
    }
    if session is None:
        return DataStatusResponse(
            state="UP_TO_DATE" if manifest else "INCOMPLETE",
            title_vi="Số liệu báo cáo" if manifest else "Chưa có số liệu báo cáo",
            message_vi="" if manifest else "Chưa có lần cập nhật báo cáo nào.",
            **figures,
        )

    state = session.scalar(
        select(SalesPublishState).where(
            SalesPublishState.source_namespace == ns,
            SalesPublishState.currency == profile.currency,
            SalesPublishState.data_classification == profile.data_classification,
        )
    )
    in_use = published_version_in_use(settings, state=state, source_namespace=ns)
    recorded = int(state.data_version) if state is not None else 0

    not_synced = [
        CommerceOrder.source_namespace == ns,
        CommerceOrder.data_classification == profile.data_classification,
        CommerceOrder.order_status == "COMPLETED",
        CommerceOrder.payment_status.in_(COUNTED_PAYMENT_STATUSES),
        CommerceOrder.paid_amount_vnd > 0,
        CommerceOrder.synced_sales_order_id.is_(None),
    ]

    def _count(stmt: object) -> int:
        return int(session.scalar(stmt) or 0)  # type: ignore[arg-type]

    waiting_all = _count(select(func.count(CommerceOrder.id)).where(*not_synced))
    pending_orders = _count(
        select(func.count(CommerceOrder.id)).where(*not_synced, *_in_scope(CommerceOrder.fulfilling_location_id, scope))
    ) + _count(
        select(func.count(SalesOrder.id))
        .join(SalesImportBatch, SalesImportBatch.id == SalesOrder.import_batch_id)
        .where(
            *_profile_batches(profile),
            SalesImportBatch.snapshot_watermark > in_use,
            *_in_scope(SalesOrder.location_id, scope),
        )
    )
    pending_returns = _count(
        select(func.count(SalesCustomerReturn.id))
        .join(SalesImportBatch, SalesImportBatch.id == SalesCustomerReturn.publication_batch_id)
        .where(
            *_profile_batches(profile),
            SalesImportBatch.snapshot_watermark > in_use,
            *_in_scope(SalesCustomerReturn.location_id, scope),
        )
    )
    latest_return = session.scalar(
        select(func.max(SalesCustomerReturn.return_date))
        .join(SalesImportBatch, SalesImportBatch.id == SalesCustomerReturn.publication_batch_id)
        .where(
            *_profile_batches(profile),
            SalesImportBatch.snapshot_watermark <= in_use,
            *_in_scope(SalesCustomerReturn.location_id, scope),
        )
    )
    jobs = select(SalesImportJob.status).join(SalesImportBatch, SalesImportBatch.id == SalesImportJob.batch_id)
    active = session.scalar(jobs.where(*_profile_batches(profile), SalesImportJob.status.in_(_ACTIVE_JOBS)).limit(1))
    last = session.scalar(jobs.where(*_profile_batches(profile)).order_by(SalesImportJob.id.desc()).limit(1))
    stuck = _count(
        select(func.count(CommerceOutboxEvent.id)).where(
            CommerceOutboxEvent.source_namespace == ns,
            CommerceOutboxEvent.event_type == "ORDER_COMPLETED_SYNC_SALES",
            CommerceOutboxEvent.status == "DEAD_LETTER",
        )
    )
    behind = recorded > in_use
    rebuild_needed = behind or (recorded > 0 and not figures["returns_included"])

    if not rebuild_needed and not waiting_all:
        result, title, message = (
            ("UP_TO_DATE", "Báo cáo đã cập nhật", "Báo cáo đã gồm mọi đơn bán và phiếu trả hàng đã ghi nhận.")
            if manifest is not None
            else ("INCOMPLETE", "Chưa có số liệu báo cáo", "Chưa có đơn bán nào được đưa vào báo cáo.")
        )
    elif active is not None:
        result, title = "UPDATING", "Đang cập nhật báo cáo"
        message = "Giao dịch đã được ghi nhận. Số liệu bên dưới là của lần cập nhật trước, sẽ đổi khi cập nhật xong."
    elif (behind and last == "FAILED") or stuck:
        result, title = "FAILED", "Cập nhật báo cáo bị lỗi"
        message = "Giao dịch vẫn được lưu đầy đủ. Số liệu bên dưới là của lần cập nhật trước; hãy thử cập nhật lại."
    elif waiting_all and not rebuild_needed:
        result, title = "INCOMPLETE", "Cập nhật chưa hoàn tất"
        message = "Có đơn trực tuyến vừa hoàn tất đang chờ ghi nhận vào doanh thu."
    elif not behind:
        result, title = "INCOMPLETE", "Cập nhật chưa hoàn tất"
        message = "Lần cập nhật gần nhất chưa có số liệu trả hàng. Hãy cập nhật báo cáo để xem doanh thu thuần."
    else:
        result, title = "INCOMPLETE", "Cập nhật chưa hoàn tất"
        message = "Có giao dịch mới chưa vào báo cáo. Số liệu bên dưới là của lần cập nhật trước."
    return DataStatusResponse(
        state=result,  # type: ignore[arg-type]
        title_vi=title,
        message_vi=message,
        published_at=state.published_at if state is not None else None,
        data_version=recorded,
        published_version=in_use,
        latest_return_date=latest_return if figures["returns_included"] else None,
        pending_orders_count=pending_orders,
        pending_returns_count=pending_returns,
        can_refresh=may_refresh and result in ("FAILED", "INCOMPLETE") and bool(rebuild_needed or stuck),
        **figures,
    )


def request_refresh(session: Session, *, settings: Settings) -> None:
    """Queue one rebuild when the reports are behind and nothing is running yet. Never adds a sale or a return."""
    profile = resolve_sales_source_profile(settings, None)
    now = datetime.now(timezone.utc)
    # Two people pressing the button at once queue one rebuild.
    lock_publish_state(
        session,
        source_namespace=profile.source_namespace,
        currency=profile.currency,
        data_classification=profile.data_classification,
    )
    before = get_data_status(session, settings=settings, scope=None, may_refresh=True)
    if not before.can_refresh:
        session.rollback()
        return
    session.execute(
        update(CommerceOutboxEvent)
        .where(
            CommerceOutboxEvent.source_namespace == profile.source_namespace,
            CommerceOutboxEvent.event_type == "ORDER_COMPLETED_SYNC_SALES",
            CommerceOutboxEvent.status == "DEAD_LETTER",
        )
        .values(status="PENDING", attempt_count=0, next_retry_at=now)
    )
    if before.published_version < before.data_version or not before.returns_included:
        batch = session.scalar(
            select(SalesImportBatch)
            .where(*_profile_batches(profile))
            .order_by(
                (SalesImportBatch.publish_status == "FAILED_PUBLISH").desc(),
                SalesImportBatch.snapshot_watermark.desc().nulls_last(),
                SalesImportBatch.id.desc(),
            )
            .limit(1)
            .with_for_update()
        )
        if batch is None:
            raise AppServiceError(409, "NO_SALES_TO_PUBLISH", "Chưa có giao dịch bán hàng nào để đưa vào báo cáo.")
        # A version of its own, so the worker builds it even when an older snapshot was put back in use.
        queue_publication_in_tx(session, batch=batch, now=now)
    session.commit()
