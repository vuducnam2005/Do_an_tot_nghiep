"""Unified multi-domain real-time pulse & watermark engine for Retail, Admin Shop, and Storefront."""

from app.modules.realtime.pulse_engine import (
    ALL_REALTIME_DOMAINS,
    GLOBAL_REALTIME_PULSE_BUS,
     PUBLIC_STOREFRONT_DOMAINS,
    CUSTOMER_STOREFRONT_DOMAINS,
    RealtimeDomain,
    RealtimePulseBus,
    StorefrontRealtimeDomain,
    compute_staff_domain_watermarks,
    compute_storefront_domain_watermarks,
    emit_realtime_pulse,
    emit_realtime_pulse_for_http_mutation,
    stream_staff_pulse_sse,
    stream_storefront_pulse_sse,
)
from app.modules.realtime.router import realtime_router, storefront_realtime_router

__all__ = [
    "ALL_REALTIME_DOMAINS",
    "CUSTOMER_STOREFRONT_DOMAINS",
    "GLOBAL_REALTIME_PULSE_BUS",
    "PUBLIC_STOREFRONT_DOMAINS",
    "RealtimeDomain",
    "RealtimePulseBus",
    "StorefrontRealtimeDomain",
    "compute_staff_domain_watermarks",
    "compute_storefront_domain_watermarks",
    "emit_realtime_pulse",
    "emit_realtime_pulse_for_http_mutation",
    "realtime_router",
    "storefront_realtime_router",
    "stream_staff_pulse_sse",
    "stream_storefront_pulse_sse",
]
