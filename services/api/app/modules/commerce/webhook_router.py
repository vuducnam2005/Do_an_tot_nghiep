"""Public server-to-server VNPAY IPN webhook router (/api/v1/commerce/payments/vnpay/{env_mode}/ipn)."""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request, Response

from app.core.config import Settings, get_settings
from app.db.session import session_scope
from app.modules.commerce.payment_service import process_vnpay_ipn

commerce_webhook_router = APIRouter(
    prefix="/api/v1/commerce/payments/vnpay",
    tags=["Commerce Webhooks"],
)


@commerce_webhook_router.get("/{env_mode}/ipn")
def vnpay_commerce_ipn_endpoint(
    env_mode: Literal["sandbox", "live"],
    request: Request,
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, str]:
    """Official VNPAY v2.1.0 IPN callback endpoint (GET). Always returns RspCode/Message JSON with no-store."""
    response.headers["Cache-Control"] = "no-store"
    with session_scope(settings) as session:
        return process_vnpay_ipn(
            session,
            settings=settings,
            env_mode=env_mode,
            query_pairs=request.query_params.multi_items(),
        )
