"""Core facade for Unified Realtime Pulse architecture."""

from app.modules.realtime.pulse_engine import (
    ALL_REALTIME_DOMAINS,
    CUSTOMER_STOREFRONT_DOMAINS,
    GLOBAL_REALTIME_PULSE_BUS,
    PUBLIC_STOREFRONT_DOMAINS,
    RealtimeDomain,
    RealtimePulseBus,
    StorefrontRealtimeDomain,
    compute_staff_domain_watermarks,
    compute_storefront_domain_watermarks,
    emit_realtime_pulse,
    emit_realtime_pulse_for_http_mutation,
    infer_domains_for_http_mutation,
    stream_staff_pulse_sse,
    stream_storefront_pulse_sse,
)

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
    "infer_domains_for_http_mutation",
    "stream_staff_pulse_sse",
    "stream_storefront_pulse_sse",
]
