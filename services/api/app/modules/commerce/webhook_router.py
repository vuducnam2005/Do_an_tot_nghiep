"""Public server-to-server payment webhook router (VNPAY IPN & authenticated Bank Transfer webhook)."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Request, Response

from app.core.config import Settings, get_settings
from app.db.session import session_scope
from app.modules.commerce.bank_transfer_service import (
    process_sepay_webhook,
    reconcile_incoming_bank_transaction,
    verify_bank_webhook_signature,
    verify_sepay_webhook_auth,
)
from app.modules.commerce.payment_service import process_vnpay_ipn
from app.modules.commerce.schemas import BankTransferIncomingTransactionInput, SepayWebhookPayload

commerce_webhook_router = APIRouter(
    prefix="/api/v1/commerce/payments",
    tags=["Commerce Webhooks"],
)


@commerce_webhook_router.get("/vnpay/{env_mode}/ipn")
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


@commerce_webhook_router.post("/bank-transfer/webhook")
async def bank_transfer_webhook_endpoint(
    request: Request,
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    """Server-to-server authenticated bank credit webhook reconciling strictly by bank_transaction_ref & order_code."""
    response.headers["Cache-Control"] = "no-store"
    raw_body = await request.body()
    verify_bank_webhook_signature(
        settings=settings,
        raw_body=raw_body,
        signature_header=request.headers.get("x-bank-webhook-signature"),
        token_header=request.headers.get("x-bank-webhook-token"),
    )
    payload = BankTransferIncomingTransactionInput.model_validate_json(raw_body)
    with session_scope(settings) as session:
        return reconcile_incoming_bank_transaction(
            session,
            settings=settings,
            tx=payload,
            current_user=None,
            source_label="BANK_WEBHOOK",
        )


@commerce_webhook_router.post("/sepay/webhook")
async def sepay_commerce_webhook_endpoint(
    request: Request,
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    """Official SePay bank webhook endpoint (Authorization: Apikey <key>) supporting Techcombank, MB & NAPAS banks."""
    response.headers["Cache-Control"] = "no-store"
    verify_sepay_webhook_auth(
        settings=settings,
        authorization_header=request.headers.get("authorization"),
    )
    raw_body = await request.body()
    payload = SepayWebhookPayload.model_validate_json(raw_body)
    with session_scope(settings) as session:
        return process_sepay_webhook(
            session,
            settings=settings,
            payload=payload,
        )
