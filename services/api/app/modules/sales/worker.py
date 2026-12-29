from __future__ import annotations

import csv
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import logging
from pathlib import Path
import secrets
import shutil
import threading
from typing import Callable

from sqlalchemy import func, or_, select, text, update
from sqlalchemy.orm import Session, selectinload

from app.core.config import Settings
from app.core.errors import AuthNotConfiguredError, DatabaseUnavailableError, LateArrivalPolicyError
from app.data_pipeline.aggregation.gold import RETURN_COLUMNS, build_and_publish_gold
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.gold_manifest import resolve_safe_lakehouse_path
from app.data_pipeline.ingestion.bronze import ingest_csv_to_bronze
from app.data_pipeline.schemas import DataClassification, LineageRecord
from app.data_pipeline.transformation.silver import transform_bronze_to_silver
from app.db.session import get_engine, session_scope
from app.modules.commerce.models import CommerceOrder
from app.modules.finance.models import SalesCustomerReturn, SalesCustomerReturnLine
from app.modules.sales.models import (
    OperationalSaleOrder,
    SalesImportBatch,
    SalesImportError,
    SalesImportJob,
    SalesOrder,
    SalesOrderItem,
    SalesPublishState,
)
from app.modules.sales.parser import (
    ExistingOrderSnapshot,
    SalesCsvParseResult,
    parse_and_validate_sales_csv,
)
from app.modules.sales.profiles import SalesSourceProfile, resolve_sales_source_profile
from app.modules.sales.repository import _decode_mapping_json, load_existing_orders_map
from app.modules.sales.xlsx_parser import parse_xlsx_workbook
from app.modules.jobs.policy import enforce_and_advance_watermark
from app.modules.organization.models import OrgChannelLocationMapping, OrgLocation
from app.modules.products.models import Product

logger = logging.getLogger(__name__)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _generate_public_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(10)}"


class _SupersededByNewerSnapshot(Exception):
    """Internal control flow raised when a newer published_version already covers our snapshot."""

    def __init__(self, gold_run_id: str | None, snapshot_id: str | None, version: int) -> None:
        super().__init__("Superseded by newer snapshot")
        self.gold_run_id = gold_run_id
        self.snapshot_id = snapshot_id
        self.version = version


class SalesImportWorker:
    """Lightweight single-process background worker draining durable PostgreSQL sales jobs."""

    def __init__(
        self,
        settings_provider: Callable[[], Settings],
        *,
        worker_id: str | None = None,
    ) -> None:
        self._settings_provider = settings_provider
        self._worker_id = worker_id or f"sales_worker_{secrets.token_hex(4)}"
        self._stop_event = threading.Event()
        self._wake_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()

    def start(self) -> None:
        settings = self._settings_provider()
        if not settings.sales_worker_enabled:
            return
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop_event.clear()
            self._wake_event.clear()
            self._thread = threading.Thread(
                target=self._run_loop,
                name="sales-import-worker",
                daemon=True,
            )
            self._thread.start()

    def stop(self, timeout: float = 5.0) -> None:
        self._stop_event.set()
        self._wake_event.set()
        thread = self._thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=timeout)
        self._thread = None

    def wake(self) -> None:
        self._wake_event.set()

    def _run_loop(self) -> None:
        idle_streak = 0
        while not self._stop_event.is_set():
            settings = self._settings_provider()
            base_poll = max(0.2, float(settings.sales_worker_poll_interval_seconds))
            if not settings.sales_worker_enabled or not settings.database_url.strip():
                self._wake_event.wait(timeout=min(5.0, base_poll * 4.0))
                self._wake_event.clear()
                continue

            processed = False
            try:
                processed = self.run_once(settings)
            except (AuthNotConfiguredError, DatabaseUnavailableError):
                processed = False
            except Exception:
                logger.exception("Unexpected error in SalesImportWorker loop")
                processed = False

            if processed:
                idle_streak = 0
            else:
                idle_streak = min(idle_streak + 1, 6)
                wait_s = base_poll if base_poll < 0.25 else min(5.0, base_poll * (1.5 ** idle_streak))
                self._wake_event.wait(timeout=wait_s)
                self._wake_event.clear()

    def run_once(
        self,
        settings: Settings,
        *,
        publish_hook: Callable[[LineageRecord], None] | None = None,
        fail_after_db_commit: bool = False,
        fail_before_gold_publish: bool = False,
    ) -> bool:
        """Claim and execute at most one queued or expired-lease sales import job."""
        claimed = self._claim_next_job(settings)
        if claimed is None:
            return False

        job_id, batch_id, lease_token = claimed
        try:
            needs_publish = self._run_checkpoint_commit(
                settings=settings,
                job_id=job_id,
                batch_id=batch_id,
                lease_token=lease_token,
            )
            if fail_after_db_commit:
                raise RuntimeError("Simulated worker crash right after PostgreSQL commit")
            if needs_publish:
                self._run_checkpoint_publish(
                    settings=settings,
                    job_id=job_id,
                    batch_id=batch_id,
                    lease_token=lease_token,
                    publish_hook=publish_hook,
                    fail_before_gold_publish=fail_before_gold_publish,
                )
        except Exception as exc:
            logger.warning("Sales worker job_id=%s failed: %s", job_id, type(exc).__name__)
            self._mark_job_failed(
                settings=settings,
                job_id=job_id,
                batch_id=batch_id,
                lease_token=lease_token,
                error_code="GOLD_PUBLISH_FAILED",
                error_message=(
                    "Không thể cập nhật dữ liệu phân tích Gold. "
                    "Dữ liệu đơn hàng đã lưu vẫn an toàn và có thể thử lại."
                ),
            )
        return True

    def _claim_next_job(self, settings: Settings) -> tuple[int, int, str] | None:
        profile = resolve_sales_source_profile(settings, None)
        now = _utc_now()
        lease_token = secrets.token_hex(16)
        lease_expires = now + timedelta(seconds=max(10, settings.sales_worker_lease_seconds))

        with session_scope(settings) as session:
            job = session.scalar(
                select(SalesImportJob)
                .join(SalesImportBatch, SalesImportJob.batch_id == SalesImportBatch.id)
                .where(
                    SalesImportBatch.source_namespace == profile.source_namespace,
                    SalesImportBatch.source_profile == profile.profile_id,
                    SalesImportBatch.currency == profile.currency,
                    SalesImportBatch.data_classification == profile.data_classification,
                    or_(
                        SalesImportJob.status == "QUEUED",
                        (SalesImportJob.status == "RUNNING")
                        & (SalesImportJob.lease_expires_at < now),
                    ),
                )
                .order_by(SalesImportJob.created_at.asc(), SalesImportJob.id.asc())
                .limit(1)
                .with_for_update(of=SalesImportJob, skip_locked=True)
            )
            if job is None:
                return None

            job.status = "RUNNING"
            job.attempt_count += 1
            job.worker_id = self._worker_id
            job.lease_token = lease_token
            job.lease_expires_at = lease_expires
            job.heartbeat_at = now
            if job.started_at is None:
                job.started_at = now
            job.updated_at = now
            session.commit()
            return job.id, job.batch_id, lease_token

    def _run_checkpoint_commit(
        self,
        *,
        settings: Settings,
        job_id: int,
        batch_id: int,
        lease_token: str,
    ) -> bool:
        """Checkpoint 1: Commit all new orders + increment data_version atomically in PostgreSQL."""
        with session_scope(settings) as session:
            job = session.scalar(
                select(SalesImportJob)
                .where(SalesImportJob.id == job_id)
                .with_for_update()
            )
            batch = session.scalar(
                select(SalesImportBatch)
                .where(SalesImportBatch.id == batch_id)
                .with_for_update()
            )
            if job is None or batch is None:
                return False
            if job.lease_token != lease_token or job.status != "RUNNING":
                return False

            if job.checkpoint in ("DB_COMMITTED", "SNAPSHOT_EXPORTED", "GOLD_PUBLISHED") or batch.import_status == "COMMITTED":
                # Already safely committed to PostgreSQL in an earlier run; proceed straight to publish!
                return True

            # Serialize order insertion within the source namespace.
            session.execute(
                text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"),
                {"lock_key": f"sales_commit:{batch.source_namespace}"},
            )

            now = _utc_now()
            batch.import_status = "COMMITTING"
            batch.updated_at = now
            session.flush()

            artifact_abs = resolve_safe_lakehouse_path(
                settings.lakehouse_dir,
                batch.raw_artifact_relpath,
            )
            if not artifact_abs.is_file():
                self._fail_commit_in_tx(
                    session,
                    batch=batch,
                    job=job,
                    now=now,
                    error_code="RAW_ARTIFACT_MISSING",
                    error_message="Không tìm thấy tệp dữ liệu gốc của phiên nhập.",
                )
                session.commit()
                return False

            raw_bytes = artifact_abs.read_bytes()
            if hashlib.sha256(raw_bytes).hexdigest() != batch.file_checksum_sha256:
                self._fail_commit_in_tx(
                    session,
                    batch=batch,
                    job=job,
                    now=now,
                    error_code="CHECKSUM_MISMATCH",
                    error_message="Tệp nguồn không khớp mã kiểm tra toàn vẹn ban đầu.",
                )
                session.commit()
                return False

            profile = resolve_sales_source_profile(settings, batch.source_profile)
            parsed = self._parse_batch_artifact_bytes(
                batch=batch,
                raw_bytes=raw_bytes,
                profile=profile,
                session=session,
            )

            if not parsed.is_valid:
                session.query(SalesImportError).filter(
                    SalesImportError.batch_id == batch.id
                ).delete()
                if parsed.errors:
                    session.add_all(
                        [
                            SalesImportError(
                                batch_id=batch.id,
                                row_number=err.row_number,
                                field_name=err.field_name,
                                error_code=err.error_code,
                                message=err.message[:500],
                                order_id_ref=err.order_id_ref,
                                product_id_ref=err.product_id_ref,
                            )
                            for err in parsed.errors
                        ]
                    )
                err_code = (
                    "ORDER_CONFLICT"
                    if parsed.conflict_orders_count > 0
                    else "CSV_VALIDATION_FAILED"
                )
                err_msg = (
                    "Phát hiện xung đột đơn hàng tại thời điểm ghi dữ liệu; "
                    "toàn bộ phiên nhập đã được hủy an toàn (không ghi một phần)."
                    if parsed.conflict_orders_count > 0
                    else "Dữ liệu CSV không hợp lệ tại thời điểm ghi; không có đơn hàng nào được lưu."
                )
                batch.conflict_orders_count = parsed.conflict_orders_count
                batch.error_rows = parsed.error_rows
                self._fail_commit_in_tx(
                    session,
                    batch=batch,
                    job=job,
                    now=now,
                    error_code=err_code,
                    error_message=err_msg,
                )
                session.commit()
                return False

            new_order_dates = [
                entry.order.order_date
                for entry in parsed.classified_orders
                if entry.action != "DUPLICATE_SKIP"
            ]
            if new_order_dates:
                try:
                    enforce_and_advance_watermark(
                        session,
                        source_namespace=batch.source_namespace,
                        min_order_date=min(new_order_dates),
                        max_order_date=max(new_order_dates),
                        actor_user_id=batch.created_by_user_id,
                        source_ref=batch.public_id,
                        advance_watermark=True,
                    )
                except LateArrivalPolicyError as exc:
                    self._fail_commit_in_tx(
                        session,
                        batch=batch,
                        job=job,
                        now=now,
                        error_code=exc.error_code,
                        error_message=exc.message,
                    )
                    session.commit()
                    return False

            # Preload branch lookup, verified channel mappings, and product catalog cost prices
            loc_by_key: dict[str, int] = {}
            for loc in session.scalars(
                select(OrgLocation).where(
                    OrgLocation.source_namespace == batch.source_namespace,
                    OrgLocation.status == "ACTIVE",
                    OrgLocation.is_system_unknown.is_(False),
                )
            ).all():
                loc_by_key[loc.location_code.strip().casefold()] = loc.id
                loc_by_key[loc.location_name.strip().casefold()] = loc.id
                loc_by_key[loc.public_id.strip().casefold()] = loc.id

            valid_loc_ids = set(loc_by_key.values())
            channel_loc_map: dict[str, int] = {
                m.legacy_channel.strip(): m.location_id
                for m in session.scalars(
                    select(OrgChannelLocationMapping).where(
                        OrgChannelLocationMapping.source_namespace == batch.source_namespace,
                        OrgChannelLocationMapping.mapping_status == "VERIFIED",
                    )
                ).all()
                if m.location_id in valid_loc_ids
            }
            catalog_cost_by_sku: dict[str, Decimal] = {
                str(ext_pid): Decimal(c_price).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                for ext_pid, c_price in session.execute(
                    select(Product.external_product_id, Product.cost_price).where(
                        Product.source_namespace == batch.source_namespace,
                        Product.cost_price.is_not(None),
                    )
                ).all()
            }

            inserted_orders = 0
            inserted_items = 0
            skipped_duplicates = 0
            for entry in parsed.classified_orders:
                if entry.action == "DUPLICATE_SKIP":
                    skipped_duplicates += 1
                    continue
                order_data = entry.order
                resolved_loc_id: int | None = None
                attribution_basis = "UNMAPPED"
                if order_data.branch_code:
                    matched_id = loc_by_key.get(order_data.branch_code.strip().casefold())
                    if matched_id is not None:
                        resolved_loc_id = matched_id
                        attribution_basis = "EXPLICIT_ORDER"
                if resolved_loc_id is None and batch.default_location_id is not None:
                    resolved_loc_id = batch.default_location_id
                    attribution_basis = "EXPLICIT_ORDER"
                if resolved_loc_id is None and order_data.channel.strip() in channel_loc_map:
                    resolved_loc_id = channel_loc_map[order_data.channel.strip()]
                    attribution_basis = "CHANNEL_MAPPING"

                order_row = SalesOrder(
                    public_id=_generate_public_id("ord"),
                    source_namespace=batch.source_namespace,
                    external_order_id=order_data.external_order_id,
                    order_date=order_data.order_date,
                    channel=order_data.channel,
                    location_id=resolved_loc_id,
                    branch_attribution_basis=attribution_basis,
                    currency=order_data.currency,
                    data_classification=batch.data_classification,
                    item_count=order_data.item_count,
                    total_quantity=order_data.total_quantity,
                    total_revenue=order_data.total_revenue,
                    content_hash_sha256=order_data.content_hash_sha256,
                    import_batch_id=batch.id,
                )
                session.add(order_row)
                session.flush()
                inserted_orders += 1

                for item in order_data.items:
                    cat_cost = catalog_cost_by_sku.get(item.product_id)
                    if cat_cost is not None:
                        item_cogs: Decimal | None = (cat_cost * Decimal(item.quantity)).quantize(
                            Decimal("1"), rounding=ROUND_HALF_UP
                        )
                        item_profit: Decimal | None = item.line_revenue - item_cogs
                        c_basis = "CATALOG_REFERENCE_COST"
                    else:
                        item_cogs = None
                        item_profit = None
                        c_basis = "UNVERIFIED_MISSING_COST"
                    session.add(
                        SalesOrderItem(
                            order_id=order_row.id,
                            product_id=item.product_id,
                            product_name=item.product_name,
                            category=item.category,
                            quantity=item.quantity,
                            unit_price=item.unit_price,
                            line_revenue=item.line_revenue,
                            unit_cost_snapshot=cat_cost,
                            line_cogs=item_cogs,
                            line_gross_profit=item_profit,
                            cost_basis_source=c_basis,
                            source_row_number=item.source_row_number,
                        )
                    )
                    inserted_items += 1

            publish_state = self._get_or_create_publish_state_locked(
                session,
                source_namespace=batch.source_namespace,
                currency=batch.currency,
                data_classification=batch.data_classification,
            )
            if inserted_orders > 0 or publish_state.data_version == 0:
                publish_state.data_version += 1
            publish_state.updated_at = now
            watermark = publish_state.data_version

            batch.import_status = "COMMITTED"
            batch.publish_status = "PENDING"
            batch.inserted_orders_count = inserted_orders
            batch.inserted_items_count = inserted_items
            batch.skipped_duplicate_orders_count = skipped_duplicates
            batch.committed_at = now
            batch.snapshot_watermark = watermark
            batch.error_code = None
            batch.error_message = None
            batch.updated_at = now

            job.checkpoint = "DB_COMMITTED"
            job.db_committed_at = now
            job.snapshot_watermark = watermark
            job.heartbeat_at = now
            job.updated_at = now

            session.commit()
            if inserted_orders > 0:
                from app.modules.analytics.live_today import notify_live_sale_recorded

                notify_live_sale_recorded(batch.source_namespace)
            return True

    def _parse_batch_artifact_bytes(
        self,
        *,
        batch: SalesImportBatch,
        raw_bytes: bytes,
        profile: SalesSourceProfile,
        session: Session,
    ) -> SalesCsvParseResult:
        applied_mapping = _decode_mapping_json(batch.applied_mapping_json) or None
        if batch.file_format == "XLSX":
            date_headers = {"order_date", "ngay_ban", "Ngày bán"}
            if applied_mapping:
                for src, dst in applied_mapping.items():
                    if dst == "order_date":
                        date_headers.add(src)
            wb = parse_xlsx_workbook(
                filename=batch.original_filename,
                raw_bytes=raw_bytes,
                sheet_name=batch.selected_sheet_name,
                formula_policy=batch.formula_policy,  # type: ignore[arg-type]
                date_header_names=frozenset(date_headers),
            )
            csv_text = wb.csv_text
            raw_override: bytes | None = raw_bytes
            raw_name_override: str | None = batch.original_filename
        else:
            csv_text = raw_bytes.decode("utf-8")
            raw_override = None
            raw_name_override = None

        initial = parse_and_validate_sales_csv(
            filename=batch.original_filename,
            csv_text=csv_text,
            profile=profile,
            existing_orders={},
            column_mapping=applied_mapping,
            formula_policy=batch.formula_policy,  # type: ignore[arg-type]
            raw_bytes_override=raw_override,
            raw_filename_override=raw_name_override,
        )
        candidate_ids = [entry.order.external_order_id for entry in initial.classified_orders]
        existing_map: dict[str, ExistingOrderSnapshot] = load_existing_orders_map(
            session,
            source_namespace=batch.source_namespace,
            external_order_ids=candidate_ids,
        )
        return parse_and_validate_sales_csv(
            filename=batch.original_filename,
            csv_text=csv_text,
            profile=profile,
            existing_orders=existing_map,
            column_mapping=applied_mapping,
            formula_policy=batch.formula_policy,  # type: ignore[arg-type]
            raw_bytes_override=raw_override,
            raw_filename_override=raw_name_override,
        )

    def _fail_commit_in_tx(
        self,
        session: Session,
        *,
        batch: SalesImportBatch,
        job: SalesImportJob,
        now: datetime,
        error_code: str,
        error_message: str,
    ) -> None:
        batch.import_status = "FAILED_COMMIT"
        batch.publish_status = "NOT_STARTED"
        batch.error_code = error_code
        batch.error_message = error_message[:500]
        batch.updated_at = now

        job.status = "FAILED"
        job.error_code = error_code
        job.error_message = error_message[:500]
        job.finished_at = now
        job.lease_token = None
        job.lease_expires_at = None
        job.updated_at = now

    def _get_or_create_publish_state_locked(
        self,
        session: Session,
        *,
        source_namespace: str,
        currency: str,
        data_classification: str,
    ) -> SalesPublishState:
        state = session.scalar(
            select(SalesPublishState)
            .where(
                SalesPublishState.source_namespace == source_namespace,
                SalesPublishState.currency == currency,
                SalesPublishState.data_classification == data_classification,
            )
            .with_for_update()
        )
        if state is not None:
            return state

        session.execute(
            text(
                "INSERT INTO sales_publish_state "
                "(source_namespace, currency, data_classification, data_version, published_version) "
                "VALUES (:ns, :curr, :cls, 0, 0) "
                "ON CONFLICT (source_namespace, currency, data_classification) DO NOTHING"
            ),
            {"ns": source_namespace, "curr": currency, "cls": data_classification},
        )
        state = session.scalar(
            select(SalesPublishState)
            .where(
                SalesPublishState.source_namespace == source_namespace,
                SalesPublishState.currency == currency,
                SalesPublishState.data_classification == data_classification,
            )
            .with_for_update()
        )
        assert state is not None
        return state

    def _run_checkpoint_publish(
        self,
        *,
        settings: Settings,
        job_id: int,
        batch_id: int,
        lease_token: str,
        publish_hook: Callable[[LineageRecord], None] | None,
        fail_before_gold_publish: bool,
    ) -> None:
        """Checkpoint 2: Export full-namespace PostgreSQL snapshot and publish immutable Gold atomically."""
        now = _utc_now()
        pub_lease_expires = now + timedelta(seconds=max(15, settings.sales_worker_lease_seconds))

        # Short Tx A: Acquire per-scope publisher fencing lease
        with session_scope(settings) as session:
            job = session.scalar(
                select(SalesImportJob)
                .where(SalesImportJob.id == job_id)
                .with_for_update()
            )
            batch = session.scalar(
                select(SalesImportBatch)
                .where(SalesImportBatch.id == batch_id)
                .with_for_update()
            )
            if job is None or batch is None or job.lease_token != lease_token:
                return

            pub_state = self._get_or_create_publish_state_locked(
                session,
                source_namespace=batch.source_namespace,
                currency=batch.currency,
                data_classification=batch.data_classification,
            )
            if (
                pub_state.active_publisher_lease_token
                and pub_state.active_publisher_lease_token != lease_token
                and pub_state.active_publisher_lease_expires_at is not None
                and pub_state.active_publisher_lease_expires_at > now
            ):
                # Yield cleanly to the active publisher; put job back in QUEUED without dropping attempts.
                job.status = "QUEUED"
                job.lease_token = None
                job.lease_expires_at = None
                job.updated_at = now
                session.commit()
                return

            if (
                job.job_type == "PUBLISH_ONLY"
                and job.snapshot_watermark is not None
                and job.snapshot_watermark <= pub_state.published_version
            ):
                # Another job published this change while this one waited; building it again would change nothing.
                batch.publish_status = "PUBLISHED"
                batch.snapshot_watermark = pub_state.published_version
                batch.gold_run_id = pub_state.published_gold_run_id
                batch.snapshot_id = pub_state.published_snapshot_id
                batch.published_at = pub_state.published_at
                batch.error_code = None
                batch.error_message = None
                batch.updated_at = now
                job.status = "SUCCEEDED"
                job.checkpoint = "GOLD_PUBLISHED"
                job.snapshot_watermark = pub_state.published_version
                job.finished_at = now
                job.lease_token = None
                job.lease_expires_at = None
                job.updated_at = now
                session.commit()
                return

            pub_state.active_publisher_lease_token = lease_token
            pub_state.active_publisher_lease_expires_at = pub_lease_expires
            pub_state.updated_at = now

            batch.publish_status = "PUBLISHING"
            batch.updated_at = now

            source_namespace = batch.source_namespace
            currency = batch.currency
            classification: DataClassification = batch.data_classification  # type: ignore[assignment]
            job_public_id = job.public_id
            session.commit()

        paths = PipelinePaths.from_settings(settings)
        paths.ensure_directories()
        snapshot_dir = paths.gold_staging_dir / f"pg_export_{job_public_id}_{secrets.token_hex(4)}"
        snapshot_dir.mkdir(parents=True, exist_ok=True)
        snapshot_csv = snapshot_dir / "operational_sales_snapshot.csv"

        try:
            # Short Tx B: REPEATABLE READ snapshot of ALL committed orders in the namespace/scope
            engine = get_engine(settings.database_url)
            with engine.connect() as conn:
                iso_conn = conn.execution_options(isolation_level="REPEATABLE READ")
                with Session(iso_conn, expire_on_commit=False) as snap_session:
                    pub_row = snap_session.scalar(
                        select(SalesPublishState).where(
                            SalesPublishState.source_namespace == source_namespace,
                            SalesPublishState.currency == currency,
                            SalesPublishState.data_classification == classification,
                        )
                    )
                    snapshot_version = pub_row.data_version if pub_row is not None else 0

                    orders = snap_session.scalars(
                        select(SalesOrder)
                        .options(selectinload(SalesOrder.items))
                        .where(
                            SalesOrder.source_namespace == source_namespace,
                            SalesOrder.currency == currency,
                            SalesOrder.data_classification == classification,
                        )
                        .order_by(SalesOrder.order_date.asc(), SalesOrder.external_order_id.asc())
                    ).all()

                    loc_meta_by_id: dict[int, tuple[str, str, str, str]] = {
                        loc.id: (
                            loc.public_id,
                            loc.location_code,
                            loc.location_name,
                            loc.location_type,
                        )
                        for loc in snap_session.scalars(
                            select(OrgLocation).where(
                                OrgLocation.source_namespace == source_namespace
                            )
                        ).all()
                        if not loc.is_system_unknown
                    }

                    returns_csv = snapshot_dir / "customer_returns.csv"
                    return_totals = self._export_customer_returns(
                        snap_session,
                        target=returns_csv,
                        source_namespace=source_namespace,
                        currency=currency,
                        classification=classification,
                    )

                    total_orders = len(orders)
                    total_qty = sum(o.total_quantity for o in orders)
                    total_rev = sum(int(o.total_revenue) for o in orders)

                    with snapshot_csv.open("w", encoding="utf-8", newline="") as handle:
                        writer = csv.writer(handle)
                        writer.writerow(
                            [
                                "order_id",
                                "order_date",
                                "product_id",
                                "product_name",
                                "category",
                                "quantity",
                                "unit_price",
                                "line_revenue",
                                "channel",
                                "currency",
                                "location_id",
                                "location_code",
                                "location_name",
                                "location_type",
                                "unit_cost",
                                "line_cogs",
                                "line_gross_profit",
                                "cost_basis_source",
                            ]
                        )
                        for order in orders:
                            loc_pub, loc_code, loc_name, loc_type = (
                                loc_meta_by_id.get(order.location_id, ("", "", "", ""))
                                if order.location_id is not None
                                else ("", "", "", "")
                            )
                            sorted_items = sorted(
                                order.items,
                                key=lambda item: (item.source_row_number, item.product_id),
                            )
                            for item in sorted_items:
                                unit_cost_str = (
                                    str(Decimal(item.unit_cost_snapshot).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
                                    if item.unit_cost_snapshot is not None
                                    else ""
                                )
                                line_cogs_str = (
                                    str(Decimal(item.line_cogs).quantize(Decimal("1")))
                                    if item.line_cogs is not None
                                    else ""
                                )
                                line_profit_str = (
                                    str(Decimal(item.line_gross_profit).quantize(Decimal("1")))
                                    if item.line_gross_profit is not None
                                    else ""
                                )
                                writer.writerow(
                                    [
                                        order.external_order_id,
                                        order.order_date.isoformat(),
                                        item.product_id,
                                        item.product_name,
                                        item.category,
                                        str(item.quantity),
                                        str(Decimal(item.unit_price).quantize(Decimal("1"))),
                                        str(Decimal(item.line_revenue).quantize(Decimal("1"))),
                                        order.channel,
                                        order.currency,
                                        loc_pub,
                                        loc_code,
                                        loc_name,
                                        loc_type,
                                        unit_cost_str,
                                        line_cogs_str,
                                        line_profit_str,
                                        item.cost_basis_source or "UNVERIFIED_MISSING_COST",
                                    ]
                                )

            if fail_before_gold_publish:
                raise RuntimeError("Simulated Gold pipeline failure before manifest swap")

            if total_orders == 0:
                # Edge case: duplicate-only batch when no orders exist yet (cannot normally happen since empty CSV fails)
                self._mark_job_succeeded_no_orders(
                    settings=settings,
                    job_id=job_id,
                    batch_id=batch_id,
                    lease_token=lease_token,
                )
                return

            bronze = ingest_csv_to_bronze(
                source_path=snapshot_csv,
                paths=paths,
                data_classification=classification,
                force_new_batch=True,
                source_name_override=f"sales_operational:{source_namespace}",
            )
            silver = transform_bronze_to_silver(
                bronze=bronze,
                paths=paths,
                max_rejection_rate=0.0,
            )
            if not silver.quality_report.quality_gate_passed:
                raise ValueError(
                    silver.quality_report.failure_reason
                    or "Silver quality gate không đạt khi tổng hợp snapshot."
                )

            with session_scope(settings) as contract_session:
                from sqlalchemy import inspect as sa_inspect

                if sa_inspect(contract_session.connection()).has_table("data_contract_versions"):
                    from app.modules.quality.service import enforce_active_contract_on_silver

                    contract_ok, contract_reason = enforce_active_contract_on_silver(
                        contract_session,
                        source_namespace=source_namespace,
                        silver=silver,
                        paths=paths,
                    )
                    if not contract_ok:
                        # Persist halted quality report so /data-quality accurately surfaces halted_batch_alert
                        try:
                            from app.data_pipeline.io_utils import atomic_write_json

                            failed_report = silver.quality_report.model_copy(
                                update={
                                    "quality_gate_passed": False,
                                    "failure_reason": (
                                        contract_reason
                                        or "Vi phạm quy tắc cấu trúc dữ liệu đang hoạt động."
                                    ),
                                }
                            )
                            payload = failed_report.model_dump(mode="json")
                            atomic_write_json(paths.latest_quality_report_path, payload)
                            atomic_write_json(
                                paths.quality_dir / f"quality_report_{silver.silver_run_id}.json",
                                payload,
                            )
                        except Exception:  # noqa: BLE001
                            pass
                        raise ValueError(
                            contract_reason
                            or "Vi phạm quy tắc cấu trúc dữ liệu đang hoạt động."
                        )

            snapshot_id = _generate_public_id("snap")

            def _fenced_pointer_swap(swap_fn: Callable[[], None], lineage: LineageRecord) -> None:
                if publish_hook is not None:
                    publish_hook(lineage)

                done_at = _utc_now()
                with session_scope(settings) as session:
                    job_lock = session.scalar(
                        select(SalesImportJob)
                        .where(SalesImportJob.id == job_id)
                        .with_for_update()
                    )
                    batch_lock = session.scalar(
                        select(SalesImportBatch)
                        .where(SalesImportBatch.id == batch_id)
                        .with_for_update()
                    )
                    state_lock = session.scalar(
                        select(SalesPublishState)
                        .where(
                            SalesPublishState.source_namespace == source_namespace,
                            SalesPublishState.currency == currency,
                            SalesPublishState.data_classification == classification,
                        )
                        .with_for_update()
                    )
                    if (
                        job_lock is None
                        or batch_lock is None
                        or state_lock is None
                        or job_lock.lease_token != lease_token
                    ):
                        raise RuntimeError("Job lease invalidated before pointer swap.")
                    if state_lock.active_publisher_lease_token != lease_token:
                        raise RuntimeError("Publisher lease invalidated before pointer swap.")

                    if state_lock.published_version > snapshot_version:
                        # A newer snapshot was already published while we built an older one; fence cleanly.
                        raise _SupersededByNewerSnapshot(
                            state_lock.published_gold_run_id,
                            state_lock.published_snapshot_id,
                            state_lock.published_version,
                        )

                    swap_fn()

                    state_lock.published_version = snapshot_version
                    state_lock.published_gold_run_id = lineage.gold_run_id
                    state_lock.published_snapshot_id = snapshot_id
                    state_lock.published_at = done_at
                    state_lock.active_publisher_lease_token = None
                    state_lock.active_publisher_lease_expires_at = None
                    state_lock.updated_at = done_at

                    batch_lock.publish_status = "PUBLISHED"
                    batch_lock.bronze_batch_id = bronze.batch_id
                    batch_lock.silver_run_id = silver.silver_run_id
                    batch_lock.gold_run_id = lineage.gold_run_id
                    batch_lock.snapshot_id = snapshot_id
                    batch_lock.snapshot_watermark = snapshot_version
                    batch_lock.published_at = done_at
                    batch_lock.error_code = None
                    batch_lock.error_message = None
                    batch_lock.updated_at = done_at

                    # This snapshot also holds the changes whose own publish failed earlier.
                    covered = (
                        select(SalesImportBatch.id)
                        .where(
                            SalesImportBatch.source_namespace == source_namespace,
                            SalesImportBatch.currency == currency,
                            SalesImportBatch.data_classification == classification,
                            SalesImportBatch.publish_status == "FAILED_PUBLISH",
                            SalesImportBatch.snapshot_watermark <= snapshot_version,
                        )
                        .with_for_update(skip_locked=True)
                    )
                    session.execute(
                        update(SalesImportBatch)
                        .where(SalesImportBatch.id.in_(session.scalars(covered).all()))
                        .values(
                            publish_status="PUBLISHED",
                            gold_run_id=lineage.gold_run_id,
                            snapshot_id=snapshot_id,
                            published_at=done_at,
                            error_code=None,
                            error_message=None,
                            updated_at=done_at,
                        )
                    )

                    job_lock.status = "SUCCEEDED"
                    job_lock.checkpoint = "GOLD_PUBLISHED"
                    job_lock.snapshot_watermark = snapshot_version
                    job_lock.finished_at = done_at
                    job_lock.heartbeat_at = done_at
                    job_lock.lease_token = None
                    job_lock.lease_expires_at = None
                    job_lock.error_code = None
                    job_lock.error_message = None
                    job_lock.updated_at = done_at

                    session.commit()
                from app.modules.realtime.pulse_engine import emit_realtime_pulse

                emit_realtime_pulse(
                    "sales",
                    "decisions_alerts",
                    "org_ops",
                    source_namespace=source_namespace,
                )

            try:
                build_and_publish_gold(
                    bronze=bronze,
                    silver=silver,
                    paths=paths,
                    expected_totals=(total_rev, total_orders, total_qty),
                    source_namespace=source_namespace,
                    snapshot_id=snapshot_id,
                    snapshot_version=snapshot_version,
                    source_origin="postgresql_sales",
                    pointer_swap_wrapper=_fenced_pointer_swap,
                    returns_csv=returns_csv,
                    expected_returns=return_totals,
                )
            except _SupersededByNewerSnapshot as superseded:
                done_at = _utc_now()
                with session_scope(settings) as session:
                    job_lock = session.scalar(
                        select(SalesImportJob).where(SalesImportJob.id == job_id).with_for_update()
                    )
                    batch_lock = session.scalar(
                        select(SalesImportBatch).where(SalesImportBatch.id == batch_id).with_for_update()
                    )
                    state_lock = session.scalar(
                        select(SalesPublishState)
                        .where(
                            SalesPublishState.source_namespace == source_namespace,
                            SalesPublishState.currency == currency,
                            SalesPublishState.data_classification == classification,
                        )
                        .with_for_update()
                    )
                    if state_lock is not None and state_lock.active_publisher_lease_token == lease_token:
                        state_lock.active_publisher_lease_token = None
                        state_lock.active_publisher_lease_expires_at = None
                    if batch_lock is not None:
                        batch_lock.publish_status = "PUBLISHED"
                        batch_lock.gold_run_id = superseded.gold_run_id
                        batch_lock.snapshot_id = superseded.snapshot_id
                        batch_lock.snapshot_watermark = superseded.version
                        batch_lock.published_at = done_at
                        batch_lock.updated_at = done_at
                    if job_lock is not None:
                        job_lock.status = "SUCCEEDED"
                        job_lock.checkpoint = "GOLD_PUBLISHED"
                        job_lock.snapshot_watermark = superseded.version
                        job_lock.finished_at = done_at
                        job_lock.lease_token = None
                        job_lock.lease_expires_at = None
                        job_lock.updated_at = done_at
                    session.commit()
                from app.modules.realtime.pulse_engine import emit_realtime_pulse

                emit_realtime_pulse(
                    "sales",
                    "decisions_alerts",
                    "org_ops",
                    source_namespace=source_namespace,
                )
        finally:
            if snapshot_dir.exists():
                shutil.rmtree(snapshot_dir, ignore_errors=True)

    @staticmethod
    def _export_customer_returns(
        session: Session, *, target: Path, source_namespace: str, currency: str, classification: str
    ) -> tuple[int, int]:
        """Write every posted return of the exported sales, counter and online; returns (rows, returned revenue)."""
        sale_id = func.coalesce(OperationalSaleOrder.linked_sales_order_id, CommerceOrder.synced_sales_order_id)
        rows = session.execute(
            select(SalesCustomerReturn, SalesCustomerReturnLine, SalesOrder, OrgLocation)
            .join(SalesCustomerReturnLine, SalesCustomerReturnLine.customer_return_id == SalesCustomerReturn.id)
            .outerjoin(OperationalSaleOrder, OperationalSaleOrder.id == SalesCustomerReturn.operational_sale_id)
            .outerjoin(CommerceOrder, CommerceOrder.id == SalesCustomerReturn.commerce_order_id)
            .join(SalesOrder, SalesOrder.id == sale_id)
            .join(OrgLocation, OrgLocation.id == SalesCustomerReturn.location_id)
            .where(
                SalesCustomerReturn.source_namespace == source_namespace,
                SalesCustomerReturn.status == "POSTED",
                SalesOrder.source_namespace == source_namespace,
                SalesOrder.currency == currency,
                SalesOrder.data_classification == classification,
            )
            .order_by(SalesCustomerReturn.id, SalesCustomerReturnLine.id)
        ).all()
        total = 0
        with target.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(RETURN_COLUMNS)
            for ret, line, sale, location in rows:
                revenue = int(line.reversed_net_revenue_amount)
                total += revenue
                cost = 0 if line.item_condition != "RESTOCKABLE" else line.restocked_cogs_reversed_amount
                writer.writerow(
                    [
                        ret.public_id,
                        ret.return_date.isoformat(),
                        sale.external_order_id,
                        line.external_product_id_snapshot,
                        line.product_name_snapshot,
                        line.category_name_snapshot,
                        int(line.return_base_qty),
                        revenue,
                        "" if cost is None else int(cost),
                        sale.channel,
                        "" if location.is_system_unknown else location.public_id,
                    ]
                )
        return len(rows), total

    def _mark_job_succeeded_no_orders(
        self,
        *,
        settings: Settings,
        job_id: int,
        batch_id: int,
        lease_token: str,
    ) -> None:
        done_at = _utc_now()
        with session_scope(settings) as session:
            job = session.scalar(select(SalesImportJob).where(SalesImportJob.id == job_id).with_for_update())
            batch = session.scalar(select(SalesImportBatch).where(SalesImportBatch.id == batch_id).with_for_update())
            if batch is not None:
                state = self._get_or_create_publish_state_locked(
                    session,
                    source_namespace=batch.source_namespace,
                    currency=batch.currency,
                    data_classification=batch.data_classification,
                )
                if state.active_publisher_lease_token == lease_token:
                    state.active_publisher_lease_token = None
                    state.active_publisher_lease_expires_at = None
                batch.publish_status = "PUBLISHED"
                batch.published_at = done_at
            if job is not None and job.lease_token == lease_token:
                job.status = "SUCCEEDED"
                job.checkpoint = "GOLD_PUBLISHED"
                job.finished_at = done_at
                job.lease_token = None
                job.lease_expires_at = None
            session.commit()
        from app.modules.realtime.pulse_engine import emit_realtime_pulse

        emit_realtime_pulse("sales", "org_ops")

    def _mark_job_failed(
        self,
        *,
        settings: Settings,
        job_id: int,
        batch_id: int,
        lease_token: str,
        error_code: str,
        error_message: str,
    ) -> None:
        now = _utc_now()
        try:
            with session_scope(settings) as session:
                job = session.scalar(
                    select(SalesImportJob).where(SalesImportJob.id == job_id).with_for_update()
                )
                batch = session.scalar(
                    select(SalesImportBatch).where(SalesImportBatch.id == batch_id).with_for_update()
                )
                if batch is not None:
                    state = session.scalar(
                        select(SalesPublishState)
                        .where(
                            SalesPublishState.source_namespace == batch.source_namespace,
                            SalesPublishState.currency == batch.currency,
                            SalesPublishState.data_classification == batch.data_classification,
                        )
                        .with_for_update()
                    )
                    if state is not None and state.active_publisher_lease_token == lease_token:
                        state.active_publisher_lease_token = None
                        state.active_publisher_lease_expires_at = None
                        state.updated_at = now

                    if batch.import_status == "COMMITTED":
                        batch.publish_status = "FAILED_PUBLISH"
                    elif batch.import_status in ("QUEUED", "COMMITTING"):
                        batch.import_status = "FAILED_COMMIT"
                        batch.publish_status = "NOT_STARTED"
                    batch.error_code = error_code
                    batch.error_message = error_message[:500]
                    batch.updated_at = now

                if job is not None and job.lease_token == lease_token:
                    job.status = "FAILED"
                    job.error_code = error_code
                    job.error_message = error_message[:500]
                    job.finished_at = now
                    job.lease_token = None
                    job.lease_expires_at = None
                    job.updated_at = now

                session.commit()
            from app.modules.realtime.pulse_engine import emit_realtime_pulse

            emit_realtime_pulse("sales", "org_ops")
        except Exception:
            logger.exception("Failed to persist failure status for sales job_id=%s", job_id)
