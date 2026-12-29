from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import secrets
from typing import Callable

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import (
    InvalidSalesDataError,
    LocationAccessDeniedError,
    SalesImportConflictError,
    SalesImportForbiddenError,
    SalesImportNotFoundError,
)
from app.data_pipeline.gold_manifest import resolve_safe_lakehouse_path
from app.modules.auth.schemas import AuthUserPublic
from app.modules.jobs.policy import enforce_and_advance_watermark
from app.modules.organization.access import resolve_user_location_scope_from_session
from app.modules.organization.models import OrgLocation
from app.modules.sales.models import (
    SalesImportBatch,
    SalesImportError,
    SalesImportJob,
    SalesImportMappingProfile,
)
from app.modules.sales.parser import (
    CANONICAL_SALES_FIELD_SPECS,
    REQUIRED_SALES_COLUMNS,
    SalesCsvParseResult,
    inspect_csv_headers_and_sample,
    normalize_column_mapping,
    parse_and_validate_sales_csv,
    sanitize_import_filename,
    suggest_mapping_from_headers,
)
from app.modules.sales.profiles import SalesSourceProfile, resolve_sales_source_profile
from app.modules.sales.repository import (
    _decode_mapping_json,
    batch_to_summary,
    compute_job_step_label,
    load_existing_orders_map,
    mapping_profile_to_item,
)
from app.modules.sales.schemas import (
    BatchCommitRequest,
    BatchCommitResponse,
    FileFormat,
    FormulaPolicy,
    MappingProfileItem,
    SalesImportCommitResponse,
    SalesImportErrorItem,
    SalesImportInspectRequest,
    SalesImportInspectResponse,
    SalesImportPreviewRequest,
    SalesImportPreviewResponse,
    SalesImportWarning,
    SaveMappingProfileRequest,
)
from app.modules.sales.xlsx_parser import (
    decode_base64_xlsx,
    parse_xlsx_workbook,
)

PREVIEW_ERRORS_SLICE_LIMIT = 25


def _generate_public_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(10)}"


def _atomic_write_bytes(target: Path, payload: bytes) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target.with_name(f".{target.name}.{secrets.token_hex(4)}.tmp")
    with tmp_path.open("wb") as handle:
        handle.write(payload)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp_path, target)


def _date_headers_for_mapping(column_mapping: dict[str, str] | None) -> frozenset[str]:
    names = {"order_date", "ngay_ban", "Ngày bán"}
    if column_mapping:
        for src, dst in column_mapping.items():
            if dst == "order_date":
                names.add(src)
    return frozenset(names)


def _extract_upload_csv_and_bytes(
    *,
    filename: str,
    csv_text: str | None,
    file_content_base64: str | None,
    sheet_name: str | None,
    formula_policy: FormulaPolicy,
    column_mapping: dict[str, str] | None,
) -> tuple[
    str,
    FileFormat,
    str,
    bytes | None,
    list[str],
    str | None,
    tuple[str, ...],
    list[dict[str, str]],
    int,
    int,
    list[SalesImportWarning],
]:
    clean_name, file_format = sanitize_import_filename(filename)
    if file_format == "CSV":
        if file_content_base64 is not None and len(file_content_base64.strip()) > 0:
            raise InvalidSalesDataError("Tệp .csv phải gửi dưới dạng văn bản csv_text UTF-8.")
        assert csv_text is not None
        headers, sample_rows = inspect_csv_headers_and_sample(csv_text)
        return (
            clean_name,
            "CSV",
            csv_text,
            None,
            [],
            None,
            headers,
            sample_rows,
            0,
            0,
            [],
        )

    if csv_text is not None and len(csv_text) > 0:
        raise InvalidSalesDataError("Tệp Excel .xlsx phải gửi qua trường file_content_base64.")
    assert file_content_base64 is not None
    raw_xlsx_bytes = decode_base64_xlsx(file_content_base64)
    wb = parse_xlsx_workbook(
        filename=clean_name,
        raw_bytes=raw_xlsx_bytes,
        sheet_name=sheet_name,
        formula_policy=formula_policy,
        date_header_names=_date_headers_for_mapping(column_mapping),
    )
    sample_rows = [
        {
            wb.headers[idx]: (row[idx][:120] if idx < len(row) else "")
            for idx in range(len(wb.headers))
        }
        for row in wb.rows[:5]
    ]
    extra_warnings: list[SalesImportWarning] = []
    if wb.cached_formula_cells_count > 0:
        extra_warnings.append(
            SalesImportWarning(
                code="FORMULA_CACHED_VALUE_USED",
                message=(
                    f"Đã đọc giá trị tính sẵn (cached value) từ {wb.cached_formula_cells_count} ô công thức Excel; "
                    "hệ thống không tự thực thi công thức."
                ),
                count=wb.cached_formula_cells_count,
            )
        )
    return (
        wb.sanitized_filename,
        "XLSX",
        wb.csv_text,
        raw_xlsx_bytes,
        list(wb.sheet_names),
        wb.selected_sheet,
        wb.headers,
        sample_rows,
        wb.formula_cells_count,
        wb.cached_formula_cells_count,
        extra_warnings,
    )


def _parse_against_live_db(
    session: Session,
    *,
    filename: str,
    csv_text: str,
    profile: SalesSourceProfile,
    column_mapping: dict[str, str] | None = None,
    formula_policy: FormulaPolicy = "REJECT",
    raw_bytes_override: bytes | None = None,
    raw_filename_override: str | None = None,
    extra_warnings: list[SalesImportWarning] | tuple[SalesImportWarning, ...] = (),
) -> SalesCsvParseResult:
    # First pass without DB lookup identifies all candidate external_order_ids cleanly.
    initial = parse_and_validate_sales_csv(
        filename=filename,
        csv_text=csv_text,
        profile=profile,
        existing_orders={},
        column_mapping=column_mapping,
        formula_policy=formula_policy,
        raw_bytes_override=raw_bytes_override,
        raw_filename_override=raw_filename_override,
        extra_warnings=extra_warnings,
    )
    candidate_ids = [entry.order.external_order_id for entry in initial.classified_orders]
    if not candidate_ids:
        return initial

    existing_map = load_existing_orders_map(
        session,
        source_namespace=profile.source_namespace,
        external_order_ids=candidate_ids,
    )
    if not existing_map:
        return initial

    return parse_and_validate_sales_csv(
        filename=filename,
        csv_text=csv_text,
        profile=profile,
        existing_orders=existing_map,
        column_mapping=column_mapping,
        formula_policy=formula_policy,
        raw_bytes_override=raw_bytes_override,
        raw_filename_override=raw_filename_override,
        extra_warnings=extra_warnings,
    )


def inspect_sales_upload(
    payload: SalesImportInspectRequest,
) -> SalesImportInspectResponse:
    """Inspect CSV/XLSX sheet names, column headers, sample rows, and alias mapping."""
    (
        clean_name,
        file_format,
        _csv_text,
        _raw_bytes,
        sheet_names,
        selected_sheet,
        headers,
        sample_rows,
        formula_count,
        cached_formula_count,
        _warnings,
    ) = _extract_upload_csv_and_bytes(
        filename=payload.filename,
        csv_text=payload.csv_text,
        file_content_base64=payload.file_content_base64,
        sheet_name=payload.sheet_name,
        formula_policy=payload.formula_policy,
        column_mapping=None,
    )
    suggested_mapping, _ = suggest_mapping_from_headers(headers)
    missing_required = sorted(REQUIRED_SALES_COLUMNS - set(suggested_mapping.values()))
    return SalesImportInspectResponse(
        filename=clean_name,
        file_format=file_format,
        sheet_names=sheet_names,
        selected_sheet_name=selected_sheet,
        headers=list(headers),
        sample_rows=sample_rows,
        suggested_mapping=suggested_mapping,
        unmapped_required_fields=missing_required,
        formula_cells_count=formula_count,
        cached_formula_cells_count=cached_formula_count,
        canonical_fields=list(CANONICAL_SALES_FIELD_SPECS),
    )


def create_mapping_profile(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: SaveMappingProfileRequest,
) -> MappingProfileItem:
    """Create a validated reusable column mapping profile scoped to source_namespace."""
    profile = resolve_sales_source_profile(settings, payload.source_profile)
    cleaned_map = normalize_column_mapping(payload.column_mapping)
    missing_req = sorted(REQUIRED_SALES_COLUMNS - set(cleaned_map.values()))
    if missing_req:
        raise InvalidSalesDataError(
            "Mẫu ghép cột cần ánh xạ đủ các trường bắt buộc: " + ", ".join(missing_req) + "."
        )
    row = SalesImportMappingProfile(
        public_id=_generate_public_id("smp"),
        source_namespace=profile.source_namespace,
        source_profile=profile.profile_id,
        profile_name=payload.profile_name.strip(),
        file_format=payload.file_format,
        sheet_name=payload.sheet_name.strip() if payload.sheet_name else None,
        formula_policy=payload.formula_policy,
        column_mapping_json=json.dumps(cleaned_map, ensure_ascii=False),
        created_by_user_id=current_user.id,
        updated_by_user_id=current_user.id,
    )
    session.add(row)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise SalesImportConflictError(
            f"Tên mẫu ghép cột '{payload.profile_name.strip()}' đã tồn tại trong nguồn dữ liệu này.",
            error_code="MAPPING_PROFILE_DUPLICATE",
        ) from exc
    session.refresh(row)
    return mapping_profile_to_item(row, created_by_username=current_user.username)


def update_mapping_profile(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    profile_public_id: str,
    payload: SaveMappingProfileRequest,
) -> MappingProfileItem:
    """Update an existing column mapping profile cleanly."""
    profile = resolve_sales_source_profile(settings, payload.source_profile)
    row = session.scalar(
        select(SalesImportMappingProfile).where(
            SalesImportMappingProfile.source_namespace == profile.source_namespace,
            SalesImportMappingProfile.public_id == profile_public_id,
        )
    )
    if row is None:
        raise SalesImportNotFoundError("Không tìm thấy mẫu ghép cột tương ứng.")

    cleaned_map = normalize_column_mapping(payload.column_mapping)
    missing_req = sorted(REQUIRED_SALES_COLUMNS - set(cleaned_map.values()))
    if missing_req:
        raise InvalidSalesDataError(
            "Mẫu ghép cột cần ánh xạ đủ các trường bắt buộc: " + ", ".join(missing_req) + "."
        )

    row.profile_name = payload.profile_name.strip()
    row.file_format = payload.file_format
    row.sheet_name = payload.sheet_name.strip() if payload.sheet_name else None
    row.formula_policy = payload.formula_policy
    row.column_mapping_json = json.dumps(cleaned_map, ensure_ascii=False)
    row.updated_by_user_id = current_user.id
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise SalesImportConflictError(
            f"Tên mẫu ghép cột '{payload.profile_name.strip()}' đã tồn tại trong nguồn dữ liệu này.",
            error_code="MAPPING_PROFILE_DUPLICATE",
        ) from exc
    session.refresh(row)
    return mapping_profile_to_item(row, created_by_username=current_user.username)


def _validate_parsed_branch_scope(
    session: Session,
    *,
    source_namespace: str,
    scope: UserLocationScope,
    parsed: SalesCsvParseResult,
) -> list[SalesImportErrorItem]:
    """Validate row-level branch_code values against active OrgLocation and caller's current branch scope."""
    branch_errors: list[SalesImportErrorItem] = []
    has_any_branch_code = any(entry.order.branch_code for entry in parsed.classified_orders)
    if (
        scope.enforced
        and not scope.has_all_access
        and len(scope.allowed_location_ids) > 1
    ):
        for entry in parsed.classified_orders:
            if not entry.order.branch_code:
                branch_errors.append(
                    SalesImportErrorItem(
                        row_number=entry.order.first_row_number,
                        field_name="branch_code",
                        error_code="BRANCH_CODE_REQUIRED_FOR_SCOPED",
                        message=(
                            "Tài khoản được phân quyền nhiều chi nhánh bắt buộc phải khai báo cột mã chi nhánh hợp lệ trên từng dòng đơn."
                        ),
                        order_id_ref=entry.order.external_order_id,
                        product_id_ref=None,
                    )
                )
    if has_any_branch_code:
        active_locs = list(
            session.scalars(
                select(OrgLocation).where(
                    OrgLocation.source_namespace == source_namespace,
                    OrgLocation.status == "ACTIVE",
                    OrgLocation.is_system_unknown.is_(False),
                )
            )
        )
        loc_by_key: dict[str, OrgLocation] = {}
        for loc in active_locs:
            loc_by_key[loc.location_code.strip().casefold()] = loc
            loc_by_key[loc.location_name.strip().casefold()] = loc
            loc_by_key[loc.public_id.strip().casefold()] = loc
        for entry in parsed.classified_orders:
            bcode = entry.order.branch_code
            if not bcode:
                continue
            matched_loc = loc_by_key.get(bcode.strip().casefold())
            if matched_loc is None:
                branch_errors.append(
                    SalesImportErrorItem(
                        row_number=entry.order.first_row_number,
                        field_name="branch_code",
                        error_code="UNKNOWN_BRANCH_CODE",
                        message=f"Mã/tên chi nhánh '{bcode}' không tồn tại hoặc không hoạt động.",
                        order_id_ref=entry.order.external_order_id,
                        product_id_ref=None,
                    )
                )
            elif (
                scope.enforced
                and not scope.has_all_access
                and matched_loc.id not in scope.allowed_location_ids
            ):
                branch_errors.append(
                    SalesImportErrorItem(
                        row_number=entry.order.first_row_number,
                        field_name="branch_code",
                        error_code="CROSS_BRANCH_IMPORT_FORBIDDEN",
                        message=(
                            f"Tài khoản không được phép nhập đơn hàng thuộc chi nhánh '{matched_loc.location_name}'."
                        ),
                        order_id_ref=entry.order.external_order_id,
                        product_id_ref=None,
                    )
                )
    return branch_errors


def create_import_preview(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: SalesImportPreviewRequest,
) -> SalesImportPreviewResponse:
    """Validate CSV/XLSX, store immutable raw upload artifact, and create preview batch without writing orders."""
    if not payload.source_confirmed:
        raise InvalidSalesDataError(
            "Vui lòng đánh dấu xác nhận nguồn dữ liệu trước khi kiểm tra tệp."
        )
    profile = resolve_sales_source_profile(settings, payload.source_profile)

    resolved_mapping: dict[str, str] | None = (
        normalize_column_mapping(payload.column_mapping)
        if payload.column_mapping is not None
        else None
    )
    effective_sheet_name = payload.sheet_name
    effective_formula_policy: FormulaPolicy = payload.formula_policy

    mp_db_id: int | None = None
    mp_public_id: str | None = None
    if payload.mapping_profile_id:
        mp = session.scalar(
            select(SalesImportMappingProfile).where(
                SalesImportMappingProfile.source_namespace == profile.source_namespace,
                SalesImportMappingProfile.public_id == payload.mapping_profile_id,
            )
        )
        if mp is None:
            raise SalesImportNotFoundError("Không tìm thấy mẫu ghép cột đã chọn.")
        mp_db_id = mp.id
        mp_public_id = mp.public_id
        if resolved_mapping is None:
            resolved_mapping = normalize_column_mapping(_decode_mapping_json(mp.column_mapping_json))
        if not effective_sheet_name and mp.sheet_name:
            effective_sheet_name = mp.sheet_name
        if payload.formula_policy == "REJECT" and mp.formula_policy in ("REJECT", "CACHED_VALUE_ONLY"):
            effective_formula_policy = mp.formula_policy  # type: ignore[assignment]

    (
        clean_name,
        file_format,
        extracted_csv,
        raw_xlsx_bytes,
        _sheet_names,
        selected_sheet,
        _headers,
        _sample_rows,
        _formula_count,
        _cached_formula_count,
        extra_warnings,
    ) = _extract_upload_csv_and_bytes(
        filename=payload.filename,
        csv_text=payload.csv_text,
        file_content_base64=payload.file_content_base64,
        sheet_name=effective_sheet_name,
        formula_policy=effective_formula_policy,
        column_mapping=resolved_mapping,
    )

    parsed = _parse_against_live_db(
        session,
        filename=clean_name,
        csv_text=extracted_csv,
        profile=profile,
        column_mapping=resolved_mapping,
        formula_policy=effective_formula_policy,
        raw_bytes_override=raw_xlsx_bytes,
        raw_filename_override=clean_name if file_format == "XLSX" else None,
        extra_warnings=extra_warnings,
    )

    # Validate branch_code column and enforce SCOPED user branch isolation during preview
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    if scope.enforced and not scope.has_all_access and not scope.allowed_location_ids:
        raise LocationAccessDeniedError(
            "Tài khoản chi nhánh chưa được phân công cửa hàng hoạt động nên không thể nhập dữ liệu bán hàng."
        )
    default_location_id: int | None = None
    if scope.enforced and not scope.has_all_access and len(scope.allowed_location_ids) == 1:
        default_location_id = scope.allowed_location_ids[0]

    branch_errors = _validate_parsed_branch_scope(
        session,
        source_namespace=profile.source_namespace,
        scope=scope,
        parsed=parsed,
    )

    combined_errors = sorted(
        [*parsed.errors, *branch_errors],
        key=lambda item: (item.row_number, item.error_code),
    )
    combined_error_rows = len({e.row_number for e in combined_errors})
    is_preview_valid = (
        parsed.is_valid and len(branch_errors) == 0 and combined_error_rows == 0
    )

    public_id = _generate_public_id("imp")
    raw_ext = "xlsx" if file_format == "XLSX" else "csv"
    relpath = f"bronze/sales_uploads/batch={public_id}/raw.{raw_ext}"
    artifact_abs = resolve_safe_lakehouse_path(settings.lakehouse_dir, relpath)
    _atomic_write_bytes(artifact_abs, parsed.raw_utf8_bytes)

    import_status = "PREVIEW_VALID" if is_preview_valid else "PREVIEW_INVALID"
    err_code: str | None = None
    err_message: str | None = None
    if not is_preview_valid:
        if any(e.error_code == "CROSS_BRANCH_IMPORT_FORBIDDEN" for e in branch_errors):
            err_code = "CROSS_BRANCH_IMPORT_FORBIDDEN"
            err_message = (
                "Tệp chứa đơn hàng thuộc chi nhánh ngoài phạm vi tài khoản; không thể xác nhận nhập."
            )
        elif parsed.conflict_orders_count > 0:
            err_code = "ORDER_CONFLICT"
            err_message = (
                f"Phát hiện {parsed.conflict_orders_count} đơn hàng xung đột nội dung với dữ liệu đã lưu."
            )
        else:
            err_code = "CSV_VALIDATION_FAILED"
            err_message = (
                f"Phát hiện {combined_error_rows} dòng không hợp lệ. Tệp không thể xác nhận nhập."
            )

    batch = SalesImportBatch(
        public_id=public_id,
        source_namespace=profile.source_namespace,
        source_profile=profile.profile_id,
        data_classification=profile.data_classification,
        provenance_confirmed_by=profile.provenance_confirmed_by,
        currency=profile.currency,
        file_format=file_format,
        selected_sheet_name=selected_sheet,
        formula_policy=effective_formula_policy,
        mapping_profile_id=mp_db_id,
        applied_mapping_json=json.dumps(parsed.applied_mapping, ensure_ascii=False),
        batch_group_id=payload.batch_group_id,
        default_location_id=default_location_id,
        original_filename=parsed.sanitized_filename,
        file_checksum_sha256=parsed.file_checksum_sha256,
        file_size_bytes=parsed.file_size_bytes,
        raw_artifact_relpath=relpath,
        import_status=import_status,
        publish_status="NOT_STARTED",
        total_rows=parsed.total_rows,
        valid_rows=parsed.valid_rows,
        error_rows=combined_error_rows,
        warning_count=parsed.warning_count,
        total_orders_in_file=parsed.total_orders_in_file,
        new_orders_count=parsed.new_orders_count,
        duplicate_orders_count=parsed.duplicate_orders_count,
        conflict_orders_count=parsed.conflict_orders_count,
        inserted_orders_count=0,
        inserted_items_count=0,
        skipped_duplicate_orders_count=0,
        preview_sample_json=json.dumps(
            [row.model_dump(mode="json") for row in parsed.preview_rows],
            ensure_ascii=False,
        ),
        warnings_json=json.dumps(
            [w.model_dump(mode="json") for w in parsed.warnings],
            ensure_ascii=False,
        ),
        error_code=err_code,
        error_message=err_message,
        created_by_user_id=current_user.id,
    )
    session.add(batch)
    session.flush()

    if combined_errors:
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
                for err in combined_errors
            ]
        )

    session.commit()
    session.refresh(batch)

    summary = batch_to_summary(
        batch,
        created_by_username=current_user.username,
        mapping_profile_public_id=mp_public_id,
    )
    preview_errors = list(combined_errors[:PREVIEW_ERRORS_SLICE_LIMIT])
    return SalesImportPreviewResponse(
        **summary.model_dump(),
        warnings=list(parsed.warnings),
        preview_rows=list(parsed.preview_rows),
        errors_preview=preview_errors,
        has_more_errors=len(combined_errors) > len(preview_errors),
    )


def _commit_response_for(
    batch: SalesImportBatch,
    job: SalesImportJob,
    *,
    idempotent_replay: bool,
    message: str,
) -> SalesImportCommitResponse:
    return SalesImportCommitResponse(
        import_id=batch.public_id,
        job_id=job.public_id,
        import_status=batch.import_status,  # type: ignore[arg-type]
        publish_status=batch.publish_status,  # type: ignore[arg-type]
        job_status=job.status,  # type: ignore[arg-type]
        checkpoint=job.checkpoint,  # type: ignore[arg-type]
        step_label=compute_job_step_label(
            import_status=batch.import_status,
            publish_status=batch.publish_status,
            job=job,
        ),
        status_url=f"/api/v1/sales/imports/{batch.public_id}",
        idempotent_replay=idempotent_replay,
        message=message,
    )


def enqueue_import_commit(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    import_public_id: str,
    batch_group_id: str | None = None,
    wake_worker: Callable[[], None] | None = None,
) -> SalesImportCommitResponse:
    """Validate preview ownership/freshness and idempotently enqueue durable commit+publish job."""
    profile = resolve_sales_source_profile(settings, None)
    batch = session.scalar(
        select(SalesImportBatch)
        .where(SalesImportBatch.public_id == import_public_id)
        .with_for_update()
    )
    if batch is None:
        raise SalesImportNotFoundError()

    if batch.source_namespace != profile.source_namespace:
        raise SalesImportForbiddenError(
            "Phiên nhập không thuộc không gian nguồn dữ liệu đang cấu hình.",
            error_code="IMPORT_NAMESPACE_MISMATCH",
        )
    if batch.created_by_user_id != current_user.id:
        raise SalesImportForbiddenError(
            "Chỉ người dùng đã tạo bản xem trước mới có quyền xác nhận phiên nhập này.",
            error_code="IMPORT_ACTOR_MISMATCH",
        )
    # Re-verify caller's branch scope at commit time in case membership changed after preview.
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    if scope.enforced and not scope.has_all_access and not scope.allowed_location_ids:
        raise LocationAccessDeniedError(
            "Quyền chi nhánh của bạn đã thay đổi; không thể xác nhận phiên nhập khi chưa được phân công cửa hàng."
        )

    if batch.import_status in ("QUEUED", "COMMITTING", "COMMITTED"):
        latest_job = session.scalar(
            select(SalesImportJob)
            .where(SalesImportJob.batch_id == batch.id)
            .order_by(SalesImportJob.created_at.desc(), SalesImportJob.id.desc())
            .limit(1)
        )
        if latest_job is not None:
            session.rollback()
            if latest_job.status == "QUEUED" and wake_worker is not None:
                wake_worker()
            return _commit_response_for(
                batch,
                latest_job,
                idempotent_replay=True,
                message="Phiên nhập đã được tiếp nhận trước đó; trả về trạng thái xử lý hiện tại.",
            )

    if batch.import_status != "PREVIEW_VALID":
        err_code = (
            "ORDER_CONFLICT"
            if batch.conflict_orders_count > 0 or batch.error_code == "ORDER_CONFLICT"
            else "IMPORT_NOT_COMMITTABLE"
        )
        raise SalesImportConflictError(
            batch.error_message
            or "Phiên nhập có lỗi hoặc xung đột nên không thể xác nhận.",
            error_code=err_code,
        )

    # Re-verify raw artifact integrity and live DB conflicts so stale previews cannot race past commit.
    artifact_abs = resolve_safe_lakehouse_path(
        settings.lakehouse_dir,
        batch.raw_artifact_relpath,
    )
    if not artifact_abs.is_file():
        raise InvalidSalesDataError("Không tìm thấy tệp dữ liệu đã lưu cho phiên xem trước này.")

    raw_bytes = artifact_abs.read_bytes()
    if hashlib.sha256(raw_bytes).hexdigest() != batch.file_checksum_sha256:
        raise SalesImportConflictError(
            "Tệp nguồn đã lưu không khớp mã kiểm tra toàn vẹn ban đầu.",
            error_code="CHECKSUM_MISMATCH",
        )

    applied_mapping = _decode_mapping_json(batch.applied_mapping_json) or None
    extra_warnings: list[SalesImportWarning] = []
    if batch.file_format == "XLSX":
        wb = parse_xlsx_workbook(
            filename=batch.original_filename,
            raw_bytes=raw_bytes,
            sheet_name=batch.selected_sheet_name,
            formula_policy=batch.formula_policy,  # type: ignore[arg-type]
            date_header_names=_date_headers_for_mapping(applied_mapping),
        )
        csv_text = wb.csv_text
        if wb.cached_formula_cells_count > 0:
            extra_warnings.append(
                SalesImportWarning(
                    code="FORMULA_CACHED_VALUE_USED",
                    message=(
                        f"Đã đọc giá trị tính sẵn (cached value) từ {wb.cached_formula_cells_count} ô công thức Excel; "
                        "hệ thống không tự thực thi công thức."
                    ),
                    count=wb.cached_formula_cells_count,
                )
            )
    else:
        csv_text = raw_bytes.decode("utf-8")

    fresh_parse = _parse_against_live_db(
        session,
        filename=batch.original_filename,
        csv_text=csv_text,
        profile=profile,
        column_mapping=applied_mapping,
        formula_policy=batch.formula_policy,  # type: ignore[arg-type]
        raw_bytes_override=raw_bytes if batch.file_format == "XLSX" else None,
        raw_filename_override=batch.original_filename if batch.file_format == "XLSX" else None,
        extra_warnings=extra_warnings,
    )
    commit_branch_errors = _validate_parsed_branch_scope(
        session,
        source_namespace=profile.source_namespace,
        scope=scope,
        parsed=fresh_parse,
    )
    combined_commit_errors = sorted(
        [*fresh_parse.errors, *commit_branch_errors],
        key=lambda item: (item.row_number, item.error_code),
    )

    if not fresh_parse.is_valid or len(commit_branch_errors) > 0:
        batch.import_status = "PREVIEW_INVALID"
        batch.new_orders_count = fresh_parse.new_orders_count
        batch.duplicate_orders_count = fresh_parse.duplicate_orders_count
        batch.conflict_orders_count = fresh_parse.conflict_orders_count
        batch.error_rows = len({e.row_number for e in combined_commit_errors})
        if commit_branch_errors:
            batch.error_code = commit_branch_errors[0].error_code
            batch.error_message = (
                "Phạm vi chi nhánh trong tệp không còn hợp lệ với quyền hiện tại của tài khoản."
            )
        else:
            batch.error_code = (
                "ORDER_CONFLICT"
                if fresh_parse.conflict_orders_count > 0
                else "CSV_VALIDATION_FAILED"
            )
            batch.error_message = (
                "Dữ liệu xem trước đã phát sinh xung đột với đơn hàng mới được lưu trong hệ thống."
                if fresh_parse.conflict_orders_count > 0
                else "Dữ liệu xem trước không còn hợp lệ để xác nhận."
            )
        session.query(SalesImportError).filter(SalesImportError.batch_id == batch.id).delete()
        if combined_commit_errors:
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
                    for err in combined_commit_errors
                ]
            )
        session.commit()
        raise SalesImportConflictError(
            batch.error_message,
            error_code=batch.error_code,
        )

    new_order_dates = [
        entry.order.order_date
        for entry in fresh_parse.classified_orders
        if entry.action != "DUPLICATE_SKIP"
    ]
    if new_order_dates:
        enforce_and_advance_watermark(
            session,
            source_namespace=profile.source_namespace,
            min_order_date=min(new_order_dates),
            max_order_date=max(new_order_dates),
            actor_user_id=current_user.id,
            source_ref=batch.public_id,
            advance_watermark=False,
        )

    batch.new_orders_count = fresh_parse.new_orders_count
    batch.duplicate_orders_count = fresh_parse.duplicate_orders_count
    batch.import_status = "QUEUED"
    batch.publish_status = "PENDING"
    if batch_group_id and not batch.batch_group_id:
        batch.batch_group_id = batch_group_id
    batch.error_code = None
    batch.error_message = None

    job = SalesImportJob(
        public_id=_generate_public_id("job"),
        batch_id=batch.id,
        job_type="COMMIT_AND_PUBLISH",
        status="QUEUED",
        checkpoint="ENQUEUED",
        attempt_count=0,
        max_attempts=3,
    )
    session.add(job)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        existing_job = session.scalar(
            select(SalesImportJob)
            .where(SalesImportJob.batch_id == batch.id)
            .order_by(SalesImportJob.created_at.desc(), SalesImportJob.id.desc())
            .limit(1)
        )
        refreshed_batch = session.scalar(
            select(SalesImportBatch).where(SalesImportBatch.id == batch.id)
        )
        if existing_job is not None and refreshed_batch is not None:
            return _commit_response_for(
                refreshed_batch,
                existing_job,
                idempotent_replay=True,
                message="Phiên nhập đang được xử lý; trả về trạng thái công việc hiện tại.",
            )
        raise

    session.refresh(batch)
    session.refresh(job)
    if wake_worker is not None:
        wake_worker()

    return _commit_response_for(
        batch,
        job,
        idempotent_replay=False,
        message="Đã tiếp nhận xác nhận nhập dữ liệu vào hàng đợi xử lý nền.",
    )


def enqueue_import_retry(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    import_public_id: str,
    wake_worker: Callable[[], None] | None = None,
) -> SalesImportCommitResponse:
    """Retry only failed Gold publication for an already-committed batch (never re-inserts orders)."""
    profile = resolve_sales_source_profile(settings, None)
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    batch = session.scalar(
        select(SalesImportBatch)
        .where(SalesImportBatch.public_id == import_public_id)
        .with_for_update()
    )
    if batch is None:
        raise SalesImportNotFoundError()

    if batch.source_namespace != profile.source_namespace:
        raise SalesImportForbiddenError(
            "Phiên nhập không thuộc không gian nguồn dữ liệu đang cấu hình.",
            error_code="IMPORT_NAMESPACE_MISMATCH",
        )
    if scope.enforced and not scope.has_all_access and batch.created_by_user_id != current_user.id:
        raise LocationAccessDeniedError(
            "Bạn chỉ được phép thử lại cập nhật báo cáo cho phiên nhập do chính mình tạo."
        )

    if batch.import_status != "COMMITTED":
        raise SalesImportConflictError(
            "Chỉ có thể thử lại cập nhật báo cáo cho phiên nhập đã lưu giao dịch vào PostgreSQL.",
            error_code="IMPORT_NOT_RETRYABLE",
        )

    if batch.publish_status in ("PENDING", "PUBLISHING"):
        active_job = session.scalar(
            select(SalesImportJob)
            .where(SalesImportJob.batch_id == batch.id)
            .order_by(SalesImportJob.created_at.desc(), SalesImportJob.id.desc())
            .limit(1)
        )
        if active_job is not None:
            session.rollback()
            if active_job.status == "QUEUED" and wake_worker is not None:
                wake_worker()
            return _commit_response_for(
                batch,
                active_job,
                idempotent_replay=True,
                message="Yêu cầu cập nhật báo cáo đang được xử lý.",
            )

    if batch.publish_status != "FAILED_PUBLISH":
        raise SalesImportConflictError(
            "Phiên nhập này không ở trạng thái lỗi cập nhật báo cáo để thử lại.",
            error_code="IMPORT_NOT_RETRYABLE",
        )

    batch.publish_status = "PENDING"
    batch.error_code = None
    batch.error_message = None

    job = SalesImportJob(
        public_id=_generate_public_id("job"),
        batch_id=batch.id,
        job_type="PUBLISH_ONLY",
        status="QUEUED",
        checkpoint="DB_COMMITTED",
        attempt_count=0,
        max_attempts=3,
        snapshot_watermark=batch.snapshot_watermark,
    )
    session.add(job)
    session.commit()
    session.refresh(batch)
    session.refresh(job)

    if wake_worker is not None:
        wake_worker()

    return _commit_response_for(
        batch,
        job,
        idempotent_replay=False,
        message="Đã xếp hàng thử lại bước cập nhật báo cáo phân tích (không chèn lại đơn hàng).",
    )


def enqueue_batch_commits(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: BatchCommitRequest,
    wake_worker: Callable[[], None] | None = None,
) -> BatchCommitResponse:
    """Queue a sequential list of validated preview batches sharing one batch_group_id."""
    ordered_ids: list[str] = []
    seen_ids: set[str] = set()
    for import_id in payload.import_ids:
        cleaned = import_id.strip()
        if cleaned and cleaned not in seen_ids:
            seen_ids.add(cleaned)
            ordered_ids.append(cleaned)
    if not ordered_ids:
        raise InvalidSalesDataError("Danh sách import_ids không hợp lệ.")

    batch_group_id = _generate_public_id("grp")
    items: list[SalesImportCommitResponse] = []
    for import_id in ordered_ids:
        items.append(
            enqueue_import_commit(
                session,
                settings=settings,
                current_user=current_user,
                import_public_id=import_id,
                batch_group_id=batch_group_id,
                wake_worker=None,
            )
        )

    if wake_worker is not None:
        wake_worker()

    return BatchCommitResponse(
        batch_group_id=batch_group_id,
        queued_count=len(items),
        items=items,
    )
