"""FastAPI routers for SAAS-70 plans, entitlements, metered billing, white-label branding/domains & signed payment webhooks."""

from __future__ import annotations

import json
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Path as FastApiPath, Request, Response
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError

from app.core.config import Settings, get_settings
from app.core.errors import ErrorResponse, PayloadTooLargeError, UnsupportedMediaTypeError
from app.db.session import session_scope
from app.modules.auth.dependencies import require_business_user
from app.modules.auth.schemas import AuthUserPublic
from app.modules.auth.service import sanitize_client_ip
from app.modules.tenant.saas_schemas import (
    BillingProviderConfigPublic,
    BillingWebhookReceiptResponse,
    MeterAndIssueInvoiceRequest,
    SaasCapabilitiesResponse,
    SaasInvoicePublic,
    SaasPlanPublic,
    SaasWorkspaceResponse,
    SignedBillingWebhookPayload,
    TenantBrandDomainPublic,
    UpdateBillingProviderRequest,
    UpdateBrandDomainRequest,
    UpdateSubscriptionRequest,
    VerifyDomainPolicyRequest,
)
from app.modules.tenant.saas_service import (
    get_invoice_for_export,
    get_saas_capabilities,
    get_saas_plans,
    get_saas_workspace,
    meter_usage_and_issue_invoice,
    process_billing_webhook,
    update_billing_provider_config,
    update_tenant_brand_domain,
    update_tenant_subscription,
    verify_domain_policy,
)

_MAX_BILLING_WEBHOOK_BYTES = 262144  # 256 KiB
_TENANT_ID_PATTERN = r"^ten_[a-zA-Z0-9_-]{4,28}$"
_INVOICE_ID_PATTERN = r"^inv_[a-zA-Z0-9_-]{4,28}$"
_PROVIDER_PATTERN = r"^(VNPAY_SIGNED|STRIPE_SIGNED|CUSTOM_HMAC)$"
_NO_STORE = {"Cache-Control": "private, no-store"}

saas_router = APIRouter(
    prefix="/api/v1/saas",
    tags=["SaaS Subscriptions, Billing & White-Label Branding"],
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)

billing_webhook_router = APIRouter(
    prefix="/api/v1/billing/webhooks",
    tags=["Signed Billing Webhooks"],
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        413: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)


@saas_router.get(
    "/plans",
    response_model=list[SaasPlanPublic],
    summary="Danh mục gói thuê bao, bảng giá VND, mục tiêu sẵn sàng và danh sách quyền lợi",
)
def read_saas_plans(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(require_business_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> list[SaasPlanPublic]:
    del current_user
    response.headers.update(_NO_STORE)
    with session_scope(settings) as session:
        result = get_saas_plans(session)
        session.commit()
        return result


@saas_router.get(
    "/capabilities",
    response_model=SaasCapabilitiesResponse,
    summary="Quyền lợi thực tế hợp nhất giữa vai trò và gói tổ chức cùng thương hiệu hiển thị (không chứa bí mật thanh toán)",
)
def read_saas_capabilities(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(require_business_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> SaasCapabilitiesResponse:
    response.headers.update(_NO_STORE)
    with session_scope(settings) as session:
        result = get_saas_capabilities(session, settings=settings, current_user=current_user)
        session.commit()
        return result


@saas_router.get(
    "/workspace",
    response_model=SaasWorkspaceResponse,
    summary="Không gian quản trị thuê bao, định lượng sử dụng thật, bảng kê VND, cổng thu hộ, SLA & thương hiệu",
)
def read_saas_workspace(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(require_business_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> SaasWorkspaceResponse:
    response.headers.update(_NO_STORE)
    with session_scope(settings) as session:
        result = get_saas_workspace(session, settings=settings, current_user=current_user)
        session.commit()
        return result


@saas_router.put(
    "/subscription",
    response_model=SaasWorkspaceResponse,
    summary="Cập nhật gói thuê bao và đồng bộ hạn mức tổ chức (không tự đánh dấu đã thu tiền với gói trả phí)",
)
def put_saas_subscription(
    request: Request,
    response: Response,
    payload: UpdateSubscriptionRequest,
    current_user: Annotated[AuthUserPublic, Depends(require_business_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> SaasWorkspaceResponse:
    response.headers.update(_NO_STORE)
    client_ip = sanitize_client_ip(request.client.host if request.client else None)
    with session_scope(settings) as session:
        result = update_tenant_subscription(
            session,
            settings=settings,
            current_user=current_user,
            payload=payload,
            client_ip=client_ip,
        )
        session.commit()
        return result


@saas_router.post(
    "/usage/meter-invoice",
    response_model=SaasInvoicePublic,
    summary="Đo định lượng sử dụng thật trong kỳ và phát hành hoặc cập nhật bảng kê chi phí VND",
)
def post_meter_and_issue_invoice(
    request: Request,
    response: Response,
    payload: MeterAndIssueInvoiceRequest,
    current_user: Annotated[AuthUserPublic, Depends(require_business_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> SaasInvoicePublic:
    response.headers.update(_NO_STORE)
    client_ip = sanitize_client_ip(request.client.host if request.client else None)
    with session_scope(settings) as session:
        result = meter_usage_and_issue_invoice(
            session,
            settings=settings,
            current_user=current_user,
            payload=payload,
            client_ip=client_ip,
        )
        session.commit()
        return result


@saas_router.put(
    "/billing-provider",
    response_model=BillingProviderConfigPublic,
    summary="Cấu hình cổng thanh toán và khóa ký xác thực webhook được mã hóa CTR-HMAC-SHA256",
)
def put_billing_provider(
    request: Request,
    response: Response,
    payload: UpdateBillingProviderRequest,
    current_user: Annotated[AuthUserPublic, Depends(require_business_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> BillingProviderConfigPublic:
    response.headers.update(_NO_STORE)
    client_ip = sanitize_client_ip(request.client.host if request.client else None)
    with session_scope(settings) as session:
        result = update_billing_provider_config(
            session,
            settings=settings,
            current_user=current_user,
            payload=payload,
            client_ip=client_ip,
        )
        session.commit()
        return result


@saas_router.put(
    "/branding",
    response_model=TenantBrandDomainPublic,
    summary="Cập nhật thương hiệu hiển thị, màu nhấn, tiêu đề báo cáo và chính sách tên miền riêng của tổ chức",
)
def put_tenant_branding(
    request: Request,
    response: Response,
    payload: UpdateBrandDomainRequest,
    current_user: Annotated[AuthUserPublic, Depends(require_business_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> TenantBrandDomainPublic:
    response.headers.update(_NO_STORE)
    client_ip = sanitize_client_ip(request.client.host if request.client else None)
    with session_scope(settings) as session:
        result = update_tenant_brand_domain(
            session,
            settings=settings,
            current_user=current_user,
            payload=payload,
            client_ip=client_ip,
        )
        session.commit()
        return result


@saas_router.post(
    "/branding/verify-domain-policy",
    response_model=TenantBrandDomainPublic,
    summary="Kiểm tra chính sách tên miền tùy chỉnh và trạng thái xác minh bản ghi DNS TXT / TLS",
)
def post_verify_domain_policy(
    response: Response,
    payload: VerifyDomainPolicyRequest,
    current_user: Annotated[AuthUserPublic, Depends(require_business_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> TenantBrandDomainPublic:
    response.headers.update(_NO_STORE)
    with session_scope(settings) as session:
        result = verify_domain_policy(
            session,
            settings=settings,
            current_user=current_user,
            payload=payload,
        )
        session.commit()
        return result


@saas_router.get(
    "/invoices/{invoice_id}/export",
    summary="Xuất chi tiết bảng kê chi phí VND theo tổ chức hiện tại (không chứa bí mật)",
)
def get_invoice_export(
    invoice_id: Annotated[str, FastApiPath(pattern=_INVOICE_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(require_business_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> Response:
    with session_scope(settings) as session:
        data = get_invoice_for_export(
            session,
            settings=settings,
            current_user=current_user,
            invoice_public_id=invoice_id,
        )
    content = json.dumps(data, ensure_ascii=False, indent=2)
    return Response(
        content=content,
        media_type="application/json; charset=utf-8",
        headers={
            "Cache-Control": "private, no-store",
            "Content-Disposition": f'attachment; filename="{data["invoice"]["invoice_number"]}.json"',
        },
    )


@billing_webhook_router.post(
    "/{tenant_id}/{provider_code}",
    response_model=BillingWebhookReceiptResponse,
    summary="Điểm tiếp nhận sự kiện thanh toán có chữ ký HMAC-SHA256 và chống xử lý lặp",
)
async def post_signed_billing_webhook(
    tenant_id: Annotated[str, FastApiPath(pattern=_TENANT_ID_PATTERN)],
    provider_code: Annotated[str, FastApiPath(pattern=_PROVIDER_PATTERN)],
    request: Request,
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
    x_webhook_timestamp: Annotated[str | None, Header(alias="X-Webhook-Timestamp")] = None,
    x_webhook_signature: Annotated[str | None, Header(alias="X-Webhook-Signature")] = None,
) -> BillingWebhookReceiptResponse:
    response.headers.update(_NO_STORE)
    ctype = (request.headers.get("content-type") or "").split(";")[0].strip().lower()
    if ctype != "application/json":
        raise UnsupportedMediaTypeError()

    chunks: list[bytes] = []
    received = 0
    async for chunk in request.stream():
        if not chunk:
            continue
        received += len(chunk)
        if received > _MAX_BILLING_WEBHOOK_BYTES:
            raise PayloadTooLargeError("Dữ liệu webhook thanh toán vượt quá giới hạn tối đa 256 KiB.")
        chunks.append(chunk)

    raw_bytes = b"".join(chunks)
    if not raw_bytes.strip():
        raise RequestValidationError(
            [{"loc": ("body",), "msg": "Thiếu dữ liệu JSON thông báo thanh toán.", "type": "missing"}]
        )
    try:
        parsed_json = json.loads(raw_bytes.decode("utf-8"))
        payload = SignedBillingWebhookPayload.model_validate(parsed_json)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RequestValidationError(
            [{"loc": ("body",), "msg": "Payload JSON không hợp lệ.", "type": "json_invalid"}]
        ) from exc
    except ValidationError as exc:
        raise RequestValidationError(exc.errors()) from None

    client_ip = sanitize_client_ip(request.client.host if request.client else None)
    with session_scope(settings) as session:
        result = process_billing_webhook(
            session,
            settings=settings,
            tenant_public_id=tenant_id,
            provider_code=provider_code,
            timestamp_header=x_webhook_timestamp,
            signature_header=x_webhook_signature,
            raw_body=raw_bytes,
            payload=payload,
            client_ip=client_ip,
        )
        session.commit()
        return result
