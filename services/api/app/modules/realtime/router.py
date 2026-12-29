"""FastAPI SSE routers for Staff (/api/v1/realtime/pulse/stream) and Storefront (/api/v1/storefront/realtime/stream)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse

from app.core.config import Settings, get_settings
from app.modules.auth.dependencies import extract_optional_bearer_token, require_business_user
from app.modules.auth.schemas import AuthUserPublic
from app.modules.commerce.customer_auth import extract_customer_bearer
from app.modules.realtime.pulse_engine import (
    stream_staff_pulse_sse,
    stream_storefront_pulse_sse,
)

realtime_router = APIRouter(prefix="/api/v1/realtime", tags=["Realtime"])
storefront_realtime_router = APIRouter(prefix="/api/v1/storefront/realtime", tags=["Storefront Realtime"])


@realtime_router.get(
    "/pulse/stream",
    summary="Luồng SSE xung Real-Time đa miền cho nền tảng điều hành Retail & Admin Shop",
)
async def staff_realtime_pulse_stream(
    current_user: Annotated[AuthUserPublic, Depends(require_business_user)],
    raw_token: Annotated[str | None, Depends(extract_optional_bearer_token)],
    settings: Annotated[Settings, Depends(get_settings)],
    max_duration_seconds: Annotated[float, Query(ge=0.2, le=600.0)] = 300.0,
) -> StreamingResponse:
    return StreamingResponse(
        stream_staff_pulse_sse(
            settings=settings,
            current_user=current_user,
            raw_access_token=raw_token,
            max_duration_seconds=max_duration_seconds,
        ),
        media_type="text/event-stream; charset=utf-8",
        headers={
            "Cache-Control": "private, no-cache, no-store, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@storefront_realtime_router.get(
    "/stream",
    summary="Luồng SSE Real-Time đa miền cho Trang Bán Hàng (hỗ trợ cả khách vãng lai và khách đăng nhập)",
)
async def storefront_realtime_pulse_stream(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    max_duration_seconds: Annotated[float, Query(ge=0.2, le=600.0)] = 300.0,
) -> StreamingResponse:
    raw_customer_token = extract_customer_bearer(request)
    return StreamingResponse(
        stream_storefront_pulse_sse(
            settings=settings,
            raw_customer_token=raw_customer_token,
            max_duration_seconds=max_duration_seconds,
        ),
        media_type="text/event-stream; charset=utf-8",
        headers={
            "Cache-Control": "private, no-cache, no-store, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
