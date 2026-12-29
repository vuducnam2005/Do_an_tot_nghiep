from __future__ import annotations

from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path as FastApiPath, Query, Request, Response, status

from app.core.config import Settings, get_settings
from app.core.errors import ErrorResponse, LocationAccessDeniedError
from app.db.session import get_db_session, session_scope
from app.modules.analytics.reports_governance import (
    attempt_report_email_delivery,
    create_report_template,
    delete_report_template,
    download_report_export_artifact,
    enqueue_report_export_job,
    get_reports_workspace,
    record_interactive_export_run,
    update_report_delivery_policy,
    update_report_template,
)
from app.modules.analytics.reports_schemas import (
    CreateReportTemplateRequest,
    EnqueueReportExportRequest,
    ReportDeliveryLogItem,
    ReportDeliveryPolicyPublic,
    ReportExportRunItem,
    ReportMarginBandFilter,
    ReportPeriodGrain,
    ReportPreviewResponse,
    ReportProductStatusFilter,
    ReportStockLevelFilter,
    ReportsWorkspaceResponse,
    ReportTemplateItem,
    ReportType,
    TriggerReportDeliveryRequest,
    UpdateReportDeliveryPolicyRequest,
    UpdateReportTemplateRequest,
)
from app.modules.analytics.reports_service import (
    build_report_export_artifact,
    build_report_preview,
    ensure_user_can_access_report,
)
from app.modules.analytics.xlsx_writer import XLSX_MEDIA_TYPE
from app.modules.auth.dependencies import require_business_user, require_permission
from app.modules.auth.schemas import AuthUserPublic
from app.modules.metrics.schemas import MetricCompareMode
from app.modules.sales.parser import MAX_JSON_COMMAND_BODY_BYTES
from app.modules.sales.router import read_bounded_json_model

_TEMPLATE_ID_PATTERN = r"^rtpl_[0-9a-f]{16,24}$"
_EXPORT_ID_PATTERN = r"^rexp_[0-9a-f]{16,24}$"
_require_reports_manage = require_permission("reports:manage")

reports_router = APIRouter(
    prefix="/api/v1/reports",
    tags=["Business Reports & Exports"],
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
    },
)


def _wake_platform_worker(request: Request) -> None:
    worker = getattr(request.app.state, "platform_worker", None)
    if worker is not None:
        worker.wake()


@reports_router.get(
    "/preview",
    response_model=ReportPreviewResponse,
    summary="Xem trước bảng số liệu báo cáo kinh doanh có lọc và phân trang",
)
def get_report_preview(
    current_user: Annotated[AuthUserPublic, Depends(require_business_user)],
    settings: Annotated[Settings, Depends(get_settings)],
    report_type: Annotated[
        ReportType,
        Query(description="Loại báo cáo kinh doanh (10 loại có nguồn kiểm chứng)"),
    ],
    start_date: Annotated[date | None, Query(description="Ngày bắt đầu lọc (YYYY-MM-DD)")] = None,
    end_date: Annotated[date | None, Query(description="Ngày kết thúc lọc (YYYY-MM-DD)")] = None,
    category: Annotated[str | None, Query(max_length=120, description="Lọc theo danh mục")] = None,
    channel: Annotated[str | None, Query(max_length=120, description="Lọc theo kênh bán hàng")] = None,
    product_id: Annotated[str | None, Query(max_length=120, description="Lọc theo mã sản phẩm")] = None,
    location_id: Annotated[str | None, Query(max_length=32, description="Lọc theo mã đơn vị/cửa hàng")] = None,
    location: Annotated[str | None, Query(max_length=120, description="Lọc theo địa điểm (chỉ cho tồn kho)")] = None,
    grain: Annotated[ReportPeriodGrain | None, Query(description="Mức gộp thời gian: week | month")] = None,
    compare_mode: Annotated[MetricCompareMode, Query(description="Chế độ đối chiếu kỳ")] = "none",
    stock_level: Annotated[ReportStockLevelFilter, Query(description="Mức tồn kho")] = "ALL",
    status: Annotated[ReportProductStatusFilter, Query(description="Trạng thái sản phẩm")] = "ALL",
    margin_band: Annotated[ReportMarginBandFilter, Query(description="Phân nhóm biên lợi nhuận")] = "ALL",
    q: Annotated[str | None, Query(max_length=100, description="Tìm theo mã hoặc tên sản phẩm")] = None,
    sort_by: Annotated[str | None, Query(max_length=64, description="Cột sắp xếp theo danh sách cho phép")] = None,
    sort_dir: Annotated[Literal["asc", "desc"], Query(description="Chiều sắp xếp: asc | desc")] = "desc",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
    include_all_rows: Annotated[bool, Query(description="Trả đủ toàn bộ kết quả sau lọc để chuẩn bị in")] = False,
) -> ReportPreviewResponse:
    """Return read-only structured preview data for any of the supported reports."""
    ensure_user_can_access_report(current_user, report_type)
    return build_report_preview(
        settings,
        report_type=report_type,
        start_date=start_date,
        end_date=end_date,
        category=category,
        channel=channel,
        product_id=product_id,
        location_id=location_id,
        location=location,
        grain=grain,
        compare_mode=compare_mode,
        stock_level=stock_level,
        status=status,
        margin_band=margin_band,
        q=q,
        sort_by=sort_by,
        sort_dir=sort_dir,
        page=page,
        page_size=page_size,
        include_all_rows=include_all_rows,
        current_user=current_user,
    )


@reports_router.get(
    "/export.csv",
    summary="Tải báo cáo dạng CSV UTF-8 (có BOM) đối chiếu phiên bản dữ liệu",
)
def export_report_csv(
    current_user: Annotated[AuthUserPublic, Depends(require_business_user)],
    settings: Annotated[Settings, Depends(get_settings)],
    report_type: Annotated[
        ReportType,
        Query(description="Loại báo cáo cần xuất CSV"),
    ],
    start_date: Annotated[date | None, Query()] = None,
    end_date: Annotated[date | None, Query()] = None,
    category: Annotated[str | None, Query(max_length=120)] = None,
    channel: Annotated[str | None, Query(max_length=120)] = None,
    product_id: Annotated[str | None, Query(max_length=120)] = None,
    location_id: Annotated[str | None, Query(max_length=32)] = None,
    location: Annotated[str | None, Query(max_length=120)] = None,
    grain: Annotated[ReportPeriodGrain | None, Query()] = None,
    compare_mode: Annotated[MetricCompareMode, Query()] = "none",
    stock_level: Annotated[ReportStockLevelFilter, Query()] = "ALL",
    status: Annotated[ReportProductStatusFilter, Query()] = "ALL",
    margin_band: Annotated[ReportMarginBandFilter, Query()] = "ALL",
    q: Annotated[str | None, Query(max_length=100)] = None,
    sort_by: Annotated[str | None, Query(max_length=64)] = None,
    sort_dir: Annotated[Literal["asc", "desc"], Query()] = "desc",
    expected_snapshot_token: Annotated[
        str | None,
        Query(max_length=128, description="Mã phiên bản dữ liệu từ bản xem trước để đối chiếu trước khi tải"),
    ] = None,
    template_id: Annotated[str | None, Query(max_length=32)] = None,
    record_history: Annotated[bool, Query(description="Ghi nhận tệp vào lịch sử xuất báo cáo")] = False,
) -> Response:
    """Stream complete filtered report as UTF-8 BOM CSV with formula-injection neutralization."""
    ensure_user_can_access_report(current_user, report_type)
    csv_bytes, safe_filename, _, full_report = build_report_export_artifact(
        settings,
        report_type=report_type,
        export_format="csv",
        start_date=start_date,
        end_date=end_date,
        category=category,
        channel=channel,
        product_id=product_id,
        location_id=location_id,
        location=location,
        grain=grain,
        compare_mode=compare_mode,
        stock_level=stock_level,
        status=status,
        margin_band=margin_band,
        q=q,
        sort_by=sort_by,
        sort_dir=sort_dir,
        expected_snapshot_token=expected_snapshot_token,
        current_user=current_user,
    )
    if record_history and settings.database_url.strip():
        try:
            with session_scope(settings) as session:
                record_interactive_export_run(
                    session,
                    settings=settings,
                    current_user=current_user,
                    export_format="csv",
                    artifact_bytes=csv_bytes,
                    safe_filename=safe_filename,
                    full_report=full_report,
                    template_public_id=template_id,
                )
        except LocationAccessDeniedError:
            pass

    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{safe_filename}"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "X-Report-Snapshot-Token": full_report.snapshot_token,
        },
    )


@reports_router.get(
    "/export.xlsx",
    summary="Tải báo cáo Excel chuẩn OpenXML (.xlsx) gồm trang số liệu và trang đối chiếu",
)
def export_report_xlsx(
    current_user: Annotated[AuthUserPublic, Depends(require_business_user)],
    settings: Annotated[Settings, Depends(get_settings)],
    report_type: Annotated[
        ReportType,
        Query(description="Loại báo cáo cần xuất Excel (.xlsx)"),
    ],
    start_date: Annotated[date | None, Query()] = None,
    end_date: Annotated[date | None, Query()] = None,
    category: Annotated[str | None, Query(max_length=120)] = None,
    channel: Annotated[str | None, Query(max_length=120)] = None,
    product_id: Annotated[str | None, Query(max_length=120)] = None,
    location_id: Annotated[str | None, Query(max_length=32)] = None,
    location: Annotated[str | None, Query(max_length=120)] = None,
    grain: Annotated[ReportPeriodGrain | None, Query()] = None,
    compare_mode: Annotated[MetricCompareMode, Query()] = "none",
    stock_level: Annotated[ReportStockLevelFilter, Query()] = "ALL",
    status: Annotated[ReportProductStatusFilter, Query()] = "ALL",
    margin_band: Annotated[ReportMarginBandFilter, Query()] = "ALL",
    q: Annotated[str | None, Query(max_length=100)] = None,
    sort_by: Annotated[str | None, Query(max_length=64)] = None,
    sort_dir: Annotated[Literal["asc", "desc"], Query()] = "desc",
    expected_snapshot_token: Annotated[
        str | None,
        Query(max_length=128, description="Mã phiên bản dữ liệu từ bản xem trước để đối chiếu trước khi tải"),
    ] = None,
    template_id: Annotated[str | None, Query(max_length=32)] = None,
    record_history: Annotated[bool, Query(description="Ghi nhận tệp vào lịch sử xuất báo cáo")] = False,
) -> Response:
    """Stream complete filtered report as native OpenXML (.xlsx) workbook with metadata sheet."""
    ensure_user_can_access_report(current_user, report_type)
    xlsx_bytes, safe_filename, _, full_report = build_report_export_artifact(
        settings,
        report_type=report_type,
        export_format="xlsx",
        start_date=start_date,
        end_date=end_date,
        category=category,
        channel=channel,
        product_id=product_id,
        location_id=location_id,
        location=location,
        grain=grain,
        compare_mode=compare_mode,
        stock_level=stock_level,
        status=status,
        margin_band=margin_band,
        q=q,
        sort_by=sort_by,
        sort_dir=sort_dir,
        expected_snapshot_token=expected_snapshot_token,
        current_user=current_user,
    )
    if record_history and settings.database_url.strip():
        try:
            with session_scope(settings) as session:
                record_interactive_export_run(
                    session,
                    settings=settings,
                    current_user=current_user,
                    export_format="xlsx",
                    artifact_bytes=xlsx_bytes,
                    safe_filename=safe_filename,
                    full_report=full_report,
                    template_public_id=template_id,
                )
        except LocationAccessDeniedError:
            pass

    return Response(
        content=xlsx_bytes,
        media_type=XLSX_MEDIA_TYPE,
        headers={
            "Content-Disposition": f'attachment; filename="{safe_filename}"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "X-Report-Snapshot-Token": full_report.snapshot_token,
        },
    )


@reports_router.get(
    "/workspace",
    response_model=ReportsWorkspaceResponse,
    summary="Lấy không gian quản trị mẫu báo cáo, lịch sử xuất, lịch định kỳ và chính sách gửi thư",
)
def get_workspace(
    current_user: Annotated[AuthUserPublic, Depends(require_business_user)],
    settings: Annotated[Settings, Depends(get_settings)],
    session=Depends(get_db_session),
) -> ReportsWorkspaceResponse:
    return get_reports_workspace(
        session,
        settings=settings,
        current_user=current_user,
    )


@reports_router.post(
    "/templates",
    response_model=ReportTemplateItem,
    status_code=status.HTTP_201_CREATED,
    summary="Lưu mẫu báo cáo mới kèm lịch sử phiên bản v1",
)
async def post_report_template(
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(require_business_user)],
    settings: Annotated[Settings, Depends(get_settings)],
    session=Depends(get_db_session),
) -> ReportTemplateItem:
    payload = await read_bounded_json_model(
        request,
        max_bytes=MAX_JSON_COMMAND_BODY_BYTES,
        model_cls=CreateReportTemplateRequest,
    )
    return create_report_template(
        session,
        settings=settings,
        current_user=current_user,
        payload=payload,
    )


@reports_router.patch(
    "/templates/{template_id}",
    response_model=ReportTemplateItem,
    summary="Cập nhật mẫu báo cáo và lưu phiên bản bất biến tiếp theo (v2, v3, ...)",
)
async def patch_report_template(
    request: Request,
    template_id: Annotated[str, FastApiPath(pattern=_TEMPLATE_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(require_business_user)],
    settings: Annotated[Settings, Depends(get_settings)],
    session=Depends(get_db_session),
) -> ReportTemplateItem:
    payload = await read_bounded_json_model(
        request,
        max_bytes=MAX_JSON_COMMAND_BODY_BYTES,
        model_cls=UpdateReportTemplateRequest,
    )
    return update_report_template(
        session,
        settings=settings,
        current_user=current_user,
        template_public_id=template_id,
        payload=payload,
    )


@reports_router.delete(
    "/templates/{template_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Xóa mẫu báo cáo thuộc sở hữu hoặc theo quyền quản lý báo cáo",
)
def remove_report_template(
    template_id: Annotated[str, FastApiPath(pattern=_TEMPLATE_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(require_business_user)],
    settings: Annotated[Settings, Depends(get_settings)],
    session=Depends(get_db_session),
) -> Response:
    delete_report_template(
        session,
        settings=settings,
        current_user=current_user,
        template_public_id=template_id,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@reports_router.post(
    "/exports",
    response_model=ReportExportRunItem,
    status_code=status.HTTP_201_CREATED,
    summary="Đưa yêu cầu tạo báo cáo Excel/CSV vào hàng đợi nền (PlatformJobWorker)",
)
async def post_enqueue_report_export(
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(require_business_user)],
    settings: Annotated[Settings, Depends(get_settings)],
    session=Depends(get_db_session),
) -> ReportExportRunItem:
    payload = await read_bounded_json_model(
        request,
        max_bytes=MAX_JSON_COMMAND_BODY_BYTES,
        model_cls=EnqueueReportExportRequest,
    )
    return enqueue_report_export_job(
        session,
        settings=settings,
        current_user=current_user,
        payload=payload,
        wake_worker=lambda: _wake_platform_worker(request),
    )


@reports_router.get(
    "/exports/{export_id}/download",
    summary="Tải lại tệp báo cáo lưu trữ sau khi kiểm tra lại quyền và phạm vi chi nhánh",
)
def get_export_run_download(
    export_id: Annotated[str, FastApiPath(pattern=_EXPORT_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(require_business_user)],
    settings: Annotated[Settings, Depends(get_settings)],
    session=Depends(get_db_session),
) -> Response:
    raw_bytes, safe_filename, media_type, snap_token = download_report_export_artifact(
        session,
        settings=settings,
        current_user=current_user,
        export_public_id=export_id,
    )
    headers = {
        "Content-Disposition": f'attachment; filename="{safe_filename}"',
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
    }
    if snap_token:
        headers["X-Report-Snapshot-Token"] = snap_token
    return Response(
        content=raw_bytes,
        media_type=media_type,
        headers=headers,
    )


@reports_router.put(
    "/delivery-policy",
    response_model=ReportDeliveryPolicyPublic,
    summary="Cập nhật chính sách gửi thư điện tử và danh sách địa chỉ nhận được ủy quyền",
)
async def put_delivery_policy(
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_reports_manage)],
    settings: Annotated[Settings, Depends(get_settings)],
    session=Depends(get_db_session),
) -> ReportDeliveryPolicyPublic:
    payload = await read_bounded_json_model(
        request,
        max_bytes=MAX_JSON_COMMAND_BODY_BYTES,
        model_cls=UpdateReportDeliveryPolicyRequest,
    )
    return update_report_delivery_policy(
        session,
        settings=settings,
        current_user=current_user,
        payload=payload,
    )


@reports_router.post(
    "/exports/{export_id}/deliver",
    response_model=list[ReportDeliveryLogItem],
    summary="Thực thi gửi báo cáo qua thư điện tử theo cơ chế fail-closed và ghi nhận nhật ký",
)
async def post_deliver_export_run(
    request: Request,
    export_id: Annotated[str, FastApiPath(pattern=_EXPORT_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_reports_manage)],
    settings: Annotated[Settings, Depends(get_settings)],
    session=Depends(get_db_session),
) -> list[ReportDeliveryLogItem]:
    payload = await read_bounded_json_model(
        request,
        max_bytes=MAX_JSON_COMMAND_BODY_BYTES,
        model_cls=TriggerReportDeliveryRequest,
    )
    return attempt_report_email_delivery(
        session,
        settings=settings,
        current_user=current_user,
        export_public_id=export_id,
        payload=payload,
    )
