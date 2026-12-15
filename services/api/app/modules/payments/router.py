from typing import Annotated

from fastapi import APIRouter, Depends, Path, Request, Response
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import Settings, get_settings
from app.core.errors import AppServiceError, DatabaseUnavailableError
from app.db.session import session_scope
from app.modules.auth.dependencies import require_permission
from app.modules.auth.schemas import AuthUserPublic
from app.modules.payments.schemas import (
    CreateSandboxAttempt, SandboxAttemptView, VnpayIpnAck, VnpayReadiness, VnpayReturnView,
)
from app.modules.payments.service import apply_ipn, create_attempt, get_attempt
from app.modules.payments.vnpay import configuration_issues, sandbox_config, verified_callback

payments_router = APIRouter(prefix="/api/v1/payments/vnpay", tags=["VNPAY Sandbox"])
_operator = require_permission("sales:operate")


def _no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"


def _ip(request: Request) -> str:
    import ipaddress
    candidate = request.client.host if request.client else "0.0.0.0"
    try:
        return str(ipaddress.ip_address(candidate))
    except ValueError:
        return "0.0.0.0"


@payments_router.get("/status", response_model=VnpayReadiness)
def readiness(
    response: Response,
    user: Annotated[AuthUserPublic, Depends(_operator)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> VnpayReadiness:
    _no_store(response)
    issues = configuration_issues(settings)
    return VnpayReadiness(enabled=settings.vnpay_enabled, configured=not issues, missing_or_invalid_fields=issues)


@payments_router.post("/attempts", response_model=SandboxAttemptView, status_code=201)
def start_payment(
    payload: CreateSandboxAttempt, request: Request, response: Response,
    user: Annotated[AuthUserPublic, Depends(_operator)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> SandboxAttemptView:
    _no_store(response)
    config = sandbox_config(settings)
    with session_scope(settings) as session:
        return create_attempt(session, settings=settings, config=config, user=user, payload=payload, client_ip=_ip(request))


@payments_router.get("/attempts/{attempt_id}", response_model=SandboxAttemptView)
def payment_status(
    attempt_id: Annotated[str, Path(pattern=r"^vpa_[0-9a-f]{20}$")],
    request: Request, response: Response,
    user: Annotated[AuthUserPublic, Depends(_operator)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> SandboxAttemptView:
    _no_store(response)
    config = sandbox_config(settings)
    with session_scope(settings) as session:
        return get_attempt(session, settings=settings, config=config, user=user, attempt_id=attempt_id, client_ip=_ip(request))


@payments_router.get("/ipn", response_model=VnpayIpnAck)
def payment_ipn(
    request: Request, response: Response, settings: Annotated[Settings, Depends(get_settings)],
) -> VnpayIpnAck:
    _no_store(response)
    if len(request.scope.get("query_string", b"")) > 8192:
        return VnpayIpnAck(RspCode="97", Message="Invalid signature")
    try:
        config = sandbox_config(settings)
        params = verified_callback(request.query_params.multi_items(), config)
    except ValueError:
        return VnpayIpnAck(RspCode="97", Message="Invalid signature")
    except AppServiceError:
        return VnpayIpnAck(RspCode="99", Message="Payment unavailable")
    try:
        with session_scope(settings) as session:
            return apply_ipn(session, params=params, config=config)
    except (SQLAlchemyError, DatabaseUnavailableError):
        return VnpayIpnAck(RspCode="99", Message="Please retry later")


@payments_router.get("/return", response_model=VnpayReturnView)
def payment_return(
    request: Request, response: Response, settings: Annotated[Settings, Depends(get_settings)],
) -> VnpayReturnView:
    """Browser return never writes payment or sale state, even with a valid signature."""
    _no_store(response)
    valid = False
    if len(request.scope.get("query_string", b"")) <= 8192:
        try:
            verified_callback(request.query_params.multi_items(), sandbox_config(settings))
            valid = True
        except (ValueError, AppServiceError):
            pass
    return VnpayReturnView(
        signature_valid=valid,
        message="Đã nhận kết quả chuyển hướng. Cần kiểm tra trạng thái thanh toán từ máy chủ."
        if valid else "Chưa thể xác thực kết quả thanh toán.",
    )
