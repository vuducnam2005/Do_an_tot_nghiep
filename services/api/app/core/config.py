from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal
from urllib.parse import urlparse

# Resolve repository root safely in both repo checkout and container (/app) layouts.
def _resolve_repo_root() -> Path:
    override = os.getenv("APP_REPO_ROOT", "").strip()
    if override:
        return Path(override).resolve()
    resolved = Path(__file__).resolve()
    if len(resolved.parents) > 4 and (resolved.parents[4] / "services" / "api").is_dir():
        return resolved.parents[4]
    for parent in resolved.parents:
        if (parent / "app" / "main.py").is_file() and (parent / "data").is_dir():
            return parent
    return resolved.parents[2] if len(resolved.parents) > 2 else resolved.parent


REPO_ROOT = _resolve_repo_root()
DEFAULT_DATA_PATH = REPO_ROOT / "data" / "demo_sales.csv"
DEFAULT_LAKEHOUSE_DIR = REPO_ROOT / "data" / "lake"
DEFAULT_METADATA_DIR = REPO_ROOT / "data" / "metadata"
DEFAULT_QUALITY_DIR = REPO_ROOT / "data" / "quality"
DEFAULT_MESSAGING_DIR = REPO_ROOT / "data" / "messaging"
DEFAULT_AVATARS_DIR = REPO_ROOT / "data" / "avatars"
DEFAULT_COMMERCE_DIR = REPO_ROOT / "data" / "commerce"
DEFAULT_CSKH_DIR = REPO_ROOT / "data" / "cskh"

AnalyticsSourceMode = Literal["auto", "csv", "gold"]
_TRUTHY_FLAG_VALUES = frozenset({"true", "1", "yes"})


def _strip_env_quotes(raw_value: str) -> str:
    trimmed = raw_value.strip()
    if len(trimmed) >= 2 and trimmed[0] == trimmed[-1] and trimmed[0] in ('"', "'"):
        return trimmed[1:-1].strip()
    return trimmed


def parse_bool_flag(raw_value: str | None) -> bool:
    """Fail-closed boolean parser: only explicit truthy tokens enable the flag."""
    if raw_value is None:
        return False
    return raw_value.strip().lower() in _TRUTHY_FLAG_VALUES


def resolve_primary_storefront_origin(
    raw_value: str | None,
    fallback: str = "",
) -> str:
    """Extract the single primary HTTP(S) storefront origin from a possibly comma-separated env list."""
    if not raw_value:
        return fallback
    cleaned = _strip_env_quotes(raw_value)
    for part in cleaned.split(","):
        candidate = _strip_env_quotes(part).strip()
        if not candidate or any(ch.isspace() for ch in candidate):
            continue
        parsed = urlparse(candidate)
        scheme = parsed.scheme.lower()
        if scheme in ("http", "https") and parsed.netloc:
            return f"{scheme}://{parsed.netloc}"
    return fallback


@dataclass(frozen=True)
class Settings:
    """Application runtime configuration resolved from environment variables."""

    app_name: str = "Retail Decision AI API"
    app_version: str = "0.2.0"
    api_env: str = "development"
    cors_origins: tuple[str, ...] = ("http://localhost:3000", "http://127.0.0.1:3000")
    data_source_path: Path = DEFAULT_DATA_PATH
    lakehouse_dir: Path = DEFAULT_LAKEHOUSE_DIR
    metadata_dir: Path = DEFAULT_METADATA_DIR
    quality_dir: Path = DEFAULT_QUALITY_DIR
    messaging_storage_dir: Path = DEFAULT_MESSAGING_DIR
    avatar_storage_dir: Path = DEFAULT_AVATARS_DIR
    commerce_storage_dir: Path = DEFAULT_COMMERCE_DIR
    cskh_storage_dir: Path = DEFAULT_CSKH_DIR
    analytics_source_mode: AnalyticsSourceMode = "auto"
    forecast_models_dir: Path | None = None
    database_url: str = field(default="", repr=False)
    gemini_api_key: str = field(default="", repr=False)
    gemini_model: str = ""
    gemini_base_url: str = ""
    gemini_generation_enabled: bool = False
    sales_default_namespace: str = "default_retail"
    sales_default_classification: str = "DEMO_SYNTHETIC_DATA"
    sales_provenance_confirmed_by: str | None = None
    sales_worker_enabled: bool = True
    sales_worker_poll_interval_seconds: float = 0.5
    sales_worker_lease_seconds: int = 60
    platform_job_worker_enabled: bool = True
    platform_job_poll_interval_seconds: float = 0.5
    platform_job_lease_seconds: int = 120
    source_secret_key: str = field(default="", repr=False)
    source_allow_loopback_http: bool = False
    report_email_delivery_enabled: bool = False
    report_smtp_host: str = ""
    report_smtp_port: int = 587
    report_smtp_username: str = field(default="", repr=False)
    report_smtp_password: str = field(default="", repr=False)
    report_smtp_sender: str = ""
    report_smtp_use_tls: bool = True
    oidc_google_client_id: str = ""
    oidc_google_client_secret: str = field(default="", repr=False)
    oidc_google_redirect_uri: str = ""
    oidc_microsoft_client_id: str = ""
    oidc_microsoft_client_secret: str = field(default="", repr=False)
    oidc_microsoft_tenant_id: str = "common"
    oidc_microsoft_redirect_uri: str = ""
    # VNPAY v2.1.0 configuration (Sandbox & Production strictly separated; fail-closed when unset).
    vnpay_enabled: bool = False
    vnpay_env: str = "sandbox"
    vnpay_tmn_code: str = field(default="", repr=False)
    vnpay_hash_secret: str = field(default="", repr=False)
    vnpay_return_url: str = ""
    vnpay_pay_url: str = "https://sandbox.vnpayment.vn/paymentv2/vpcpay.html"
    vnpay_api_url: str = "https://sandbox.vnpayment.vn/merchant_webapi/api/transaction"
    vnpay_live_enabled: bool = False
    vnpay_prod_tmn_code: str = field(default="", repr=False)
    vnpay_prod_hash_secret: str = field(default="", repr=False)
    vnpay_prod_return_url: str = ""
    vnpay_prod_pay_url: str = "https://pay.vnpay.vn/vpcpay.html"
    vnpay_prod_api_url: str = "https://merchant.vnpay.vn/merchant_webapi/api/transaction"
    # Backend-controlled storefront payment methods (keep VNPAY/SePay cleanly separate; BANK_TRANSFER_MANUAL uses bundled static MB QR).
    commerce_payment_methods: tuple[str, ...] = ("BANK_TRANSFER_MANUAL",)
    bank_transfer_manual_enabled: bool = True
    bank_transfer_bank_bin: str = "970422"
    bank_transfer_bank_short_name: str = "MB"
    bank_transfer_bank_name: str = "Ngân hàng TMCP Quân Đội (MB)"
    bank_transfer_account_number: str = "023620059999"
    bank_transfer_account_name: str = "VU DUC NAM"
    bank_transfer_qr_asset_path: Path | None = None
    bank_transfer_dynamic_qr_enabled: bool = True
    sepay_enabled: bool = False
    sepay_webhook_api_key: str = field(default="", repr=False)
    storefront_app_origin: str = "http://127.0.0.1:3100"
    commerce_worker_enabled: bool = True
    commerce_worker_poll_interval_seconds: float = 2.0
    commerce_reservation_ttl_seconds: int = 900
    commerce_bank_transfer_ttl_seconds: int = 900
    commerce_vnpay_ttl_seconds: int = 900
    # How long a customer may think about a pickup date before the store has to offer a new one.
    commerce_schedule_response_hours: int = 48
    # How long goods wait for the rest after a customer sent only part of the money.
    commerce_short_payment_hold_minutes: int = 120
    commerce_bank_webhook_secret: str = field(default="", repr=False)
    # Free OpenStreetMap + OpenFreeMap + OSRM map configuration (zero API keys required)
    map_tile_style_url: str = "https://tiles.openfreemap.org/styles/liberty"
    map_photon_base_url: str = "https://photon.komoot.io"
    map_nominatim_base_url: str = "https://nominatim.openstreetmap.org"
    map_osrm_base_url: str = "https://router.project-osrm.org"
    map_timeout_seconds: float = 8.0
    map_daily_quota_soft_limit: int = 10000


def _resolve_repo_path(raw_path: str, default: Path) -> Path:
    trimmed = raw_path.strip()
    if not trimmed:
        return default
    candidate = Path(trimmed)
    return candidate if candidate.is_absolute() else (REPO_ROOT / candidate)


def get_settings() -> Settings:
    """Build immutable settings from environment variables with safe defaults."""
    raw_origins = os.getenv(
        "CORS_ORIGINS",
        "http://localhost:3000,http://127.0.0.1:3000",
    )
    origins = tuple(item.strip() for item in raw_origins.split(",") if item.strip())

    raw_mode = os.getenv("ANALYTICS_SOURCE_MODE", "auto").strip().lower()
    source_mode: AnalyticsSourceMode = (
        raw_mode if raw_mode in ("auto", "csv", "gold") else "auto"  # type: ignore[assignment]
    )

    raw_confirmed_by = os.getenv("SALES_PROVENANCE_CONFIRMED_BY", "").strip()
    raw_worker_enabled = os.getenv("SALES_WORKER_ENABLED")
    worker_enabled = (
        True if raw_worker_enabled is None else parse_bool_flag(raw_worker_enabled)
    )
    raw_platform_worker_enabled = os.getenv("PLATFORM_JOB_WORKER_ENABLED")
    platform_worker_enabled = (
        True
        if raw_platform_worker_enabled is None
        else parse_bool_flag(raw_platform_worker_enabled)
    )

    return Settings(
        api_env=os.getenv("API_ENV", "development").strip() or "development",
        cors_origins=origins,
        data_source_path=_resolve_repo_path(
            os.getenv("DATA_SOURCE_PATH", ""),
            DEFAULT_DATA_PATH,
        ),
        lakehouse_dir=_resolve_repo_path(
            os.getenv("LAKEHOUSE_DIR", ""),
            DEFAULT_LAKEHOUSE_DIR,
        ),
        metadata_dir=_resolve_repo_path(
            os.getenv("METADATA_DIR", ""),
            DEFAULT_METADATA_DIR,
        ),
        quality_dir=_resolve_repo_path(
            os.getenv("QUALITY_DIR", ""),
            DEFAULT_QUALITY_DIR,
        ),
        messaging_storage_dir=_resolve_repo_path(
            os.getenv("MESSAGING_STORAGE_DIR", ""),
            DEFAULT_MESSAGING_DIR,
        ),
        avatar_storage_dir=_resolve_repo_path(
            os.getenv("AVATAR_STORAGE_DIR", ""),
            DEFAULT_AVATARS_DIR,
        ),
        commerce_storage_dir=_resolve_repo_path(
            os.getenv("COMMERCE_STORAGE_DIR", ""),
            DEFAULT_COMMERCE_DIR,
        ),
        cskh_storage_dir=_resolve_repo_path(
            os.getenv("CSKH_STORAGE_DIR", ""),
            DEFAULT_CSKH_DIR,
        ),
        analytics_source_mode=source_mode,
        forecast_models_dir=_resolve_repo_path(os.getenv("FORECAST_MODELS_DIR", ""), REPO_ROOT / "data/models") if os.getenv("FORECAST_MODELS_DIR", "").strip() else None,
        database_url=_strip_env_quotes(os.getenv("DATABASE_URL", "")),
        gemini_api_key=_strip_env_quotes(os.getenv("GEMINI_API_KEY", "")),
        gemini_model=_strip_env_quotes(os.getenv("GEMINI_MODEL", "")),
        gemini_base_url=_strip_env_quotes(os.getenv("GEMINI_BASE_URL", "")),
        gemini_generation_enabled=parse_bool_flag(
            _strip_env_quotes(os.getenv("GEMINI_GENERATION_ENABLED", ""))
        ),
        sales_default_namespace=(
            os.getenv("SALES_DEFAULT_NAMESPACE", "default_retail").strip()
            or "default_retail"
        ),
        sales_default_classification=(
            os.getenv("SALES_DEFAULT_CLASSIFICATION", "DEMO_SYNTHETIC_DATA").strip()
            or "DEMO_SYNTHETIC_DATA"
        ),
        sales_provenance_confirmed_by=raw_confirmed_by or None,
        sales_worker_enabled=worker_enabled,
        platform_job_worker_enabled=platform_worker_enabled,
        source_secret_key=os.getenv("SOURCE_SECRET_KEY", "").strip(),
        source_allow_loopback_http=parse_bool_flag(
            os.getenv("SOURCE_ALLOW_LOOPBACK_HTTP")
        ),
        report_email_delivery_enabled=parse_bool_flag(
            os.getenv("REPORT_EMAIL_DELIVERY_ENABLED")
        ),
        report_smtp_host=os.getenv("REPORT_SMTP_HOST", "").strip(),
        report_smtp_port=int(os.getenv("REPORT_SMTP_PORT", "587").strip() or "587"),
        report_smtp_username=os.getenv("REPORT_SMTP_USERNAME", "").strip(),
        report_smtp_password=os.getenv("REPORT_SMTP_PASSWORD", "").strip(),
        report_smtp_sender=os.getenv("REPORT_SMTP_SENDER", "").strip(),
        report_smtp_use_tls=(
            True
            if os.getenv("REPORT_SMTP_USE_TLS") is None
            else parse_bool_flag(os.getenv("REPORT_SMTP_USE_TLS"))
        ),
        oidc_google_client_id=os.getenv("OIDC_GOOGLE_CLIENT_ID", "").strip(),
        oidc_google_client_secret=os.getenv("OIDC_GOOGLE_CLIENT_SECRET", "").strip(),
        oidc_google_redirect_uri=os.getenv("OIDC_GOOGLE_REDIRECT_URI", "").strip(),
        oidc_microsoft_client_id=os.getenv("OIDC_MICROSOFT_CLIENT_ID", "").strip(),
        oidc_microsoft_client_secret=os.getenv("OIDC_MICROSOFT_CLIENT_SECRET", "").strip(),
        oidc_microsoft_tenant_id=(
            os.getenv("OIDC_MICROSOFT_TENANT_ID", "common").strip() or "common"
        ),
        oidc_microsoft_redirect_uri=os.getenv("OIDC_MICROSOFT_REDIRECT_URI", "").strip(),
        vnpay_enabled=parse_bool_flag(os.getenv("VNPAY_ENABLED")),
        vnpay_env=(os.getenv("VNPAY_ENV", "sandbox").strip().lower() or "sandbox"),
        vnpay_tmn_code=_strip_env_quotes(os.getenv("VNPAY_SANDBOX_TMN_CODE") or os.getenv("VNPAY_TMN_CODE", "")),
        vnpay_hash_secret=_strip_env_quotes(os.getenv("VNPAY_SANDBOX_HASH_SECRET") or os.getenv("VNPAY_HASH_SECRET", "")),
        vnpay_return_url=_strip_env_quotes(os.getenv("VNPAY_SANDBOX_RETURN_URL") or os.getenv("VNPAY_RETURN_URL", "")),
        vnpay_pay_url=(
            _strip_env_quotes(os.getenv("VNPAY_SANDBOX_PAY_URL", ""))
            or "https://sandbox.vnpayment.vn/paymentv2/vpcpay.html"
        ),
        vnpay_api_url=(
            _strip_env_quotes(os.getenv("VNPAY_SANDBOX_API_URL", ""))
            or "https://sandbox.vnpayment.vn/merchant_webapi/api/transaction"
        ),
        vnpay_live_enabled=parse_bool_flag(os.getenv("VNPAY_LIVE_ENABLED")),
        vnpay_prod_tmn_code=_strip_env_quotes(os.getenv("VNPAY_PROD_TMN_CODE", "")),
        vnpay_prod_hash_secret=_strip_env_quotes(os.getenv("VNPAY_PROD_HASH_SECRET", "")),
        vnpay_prod_return_url=_strip_env_quotes(os.getenv("VNPAY_PROD_RETURN_URL", "")),
        vnpay_prod_pay_url=(
            _strip_env_quotes(os.getenv("VNPAY_PROD_PAY_URL", ""))
            or "https://pay.vnpay.vn/vpcpay.html"
        ),
        vnpay_prod_api_url=(
            _strip_env_quotes(os.getenv("VNPAY_PROD_API_URL", ""))
            or "https://merchant.vnpay.vn/merchant_webapi/api/transaction"
        ),
        commerce_payment_methods=tuple(
            tok.strip().upper()
            for tok in _strip_env_quotes(
                os.getenv("COMMERCE_PAYMENT_METHODS", "BANK_TRANSFER_MANUAL")
            ).split(",")
            if tok.strip()
        )
        or ("BANK_TRANSFER_MANUAL",),
        bank_transfer_manual_enabled=(
            True
            if os.getenv("BANK_TRANSFER_MANUAL_ENABLED") is None
            else parse_bool_flag(os.getenv("BANK_TRANSFER_MANUAL_ENABLED"))
        ),
        bank_transfer_bank_bin=(
            _strip_env_quotes(os.getenv("BANK_TRANSFER_BANK_BIN", "")) or "970422"
        ),
        bank_transfer_bank_short_name=(
            _strip_env_quotes(os.getenv("BANK_TRANSFER_BANK_SHORT_NAME", "")) or "MB"
        ),
        bank_transfer_bank_name=(
            _strip_env_quotes(os.getenv("BANK_TRANSFER_BANK_NAME", ""))
            or "Ngân hàng TMCP Quân Đội (MB)"
        ),
        bank_transfer_account_number=(
            _strip_env_quotes(os.getenv("BANK_TRANSFER_ACCOUNT_NUMBER", ""))
            or "023620059999"
        ),
        bank_transfer_account_name=(
            _strip_env_quotes(os.getenv("BANK_TRANSFER_ACCOUNT_NAME", ""))
            or "VU DUC NAM"
        ),
        bank_transfer_qr_asset_path=(
            _resolve_repo_path(
                _strip_env_quotes(os.getenv("BANK_TRANSFER_QR_ASSET_PATH", "")),
                REPO_ROOT
                / "services"
                / "api"
                / "app"
                / "modules"
                / "commerce"
                / "assets"
                / "mb-bank-transfer-qr.png",
            )
            if _strip_env_quotes(os.getenv("BANK_TRANSFER_QR_ASSET_PATH", ""))
            else None
        ),
        bank_transfer_dynamic_qr_enabled=(
            True
            if os.getenv("BANK_TRANSFER_DYNAMIC_QR_ENABLED") is None
            else parse_bool_flag(os.getenv("BANK_TRANSFER_DYNAMIC_QR_ENABLED"))
        ),
        sepay_enabled=parse_bool_flag(os.getenv("SEPAY_ENABLED")),
        sepay_webhook_api_key=_strip_env_quotes(os.getenv("SEPAY_WEBHOOK_API_KEY", "")),
        storefront_app_origin=resolve_primary_storefront_origin(
            os.getenv("STOREFRONT_APP_ORIGIN", ""),
            fallback="http://127.0.0.1:3100",
        ),
        commerce_worker_enabled=(
            True
            if os.getenv("COMMERCE_WORKER_ENABLED") is None
            else parse_bool_flag(os.getenv("COMMERCE_WORKER_ENABLED"))
        ),
        commerce_reservation_ttl_seconds=max(
            60,
            min(86400, int(_strip_env_quotes(os.getenv("COMMERCE_RESERVATION_TTL_SECONDS", "")) or "900")),
        ),
        commerce_bank_transfer_ttl_seconds=max(
            60,
            min(86400, int(_strip_env_quotes(os.getenv("COMMERCE_BANK_TRANSFER_TTL_SECONDS", "")) or "900")),
        ),
        commerce_vnpay_ttl_seconds=max(
            60,
            min(86400, int(_strip_env_quotes(os.getenv("COMMERCE_VNPAY_TTL_SECONDS", "")) or "900")),
        ),
        commerce_schedule_response_hours=max(
            1,
            min(336, int(_strip_env_quotes(os.getenv("COMMERCE_SCHEDULE_RESPONSE_HOURS", "")) or "48")),
        ),
        commerce_short_payment_hold_minutes=max(
            15,
            min(2880, int(_strip_env_quotes(os.getenv("COMMERCE_SHORT_PAYMENT_HOLD_MINUTES", "")) or "120")),
        ),
        commerce_bank_webhook_secret=_strip_env_quotes(os.getenv("COMMERCE_BANK_WEBHOOK_SECRET", "")),
        map_tile_style_url=(
            _strip_env_quotes(os.getenv("MAP_TILE_STYLE_URL", ""))
            or "https://tiles.openfreemap.org/styles/liberty"
        ),
        map_photon_base_url=(
            _strip_env_quotes(os.getenv("MAP_PHOTON_BASE_URL", "")).rstrip("/")
            or "https://photon.komoot.io"
        ),
        map_nominatim_base_url=(
            _strip_env_quotes(os.getenv("MAP_NOMINATIM_BASE_URL", "")).rstrip("/")
            or "https://nominatim.openstreetmap.org"
        ),
        map_osrm_base_url=(
            _strip_env_quotes(os.getenv("MAP_OSRM_BASE_URL", "")).rstrip("/")
            or "https://router.project-osrm.org"
        ),
        map_timeout_seconds=max(
            2.0,
            min(30.0, float(_strip_env_quotes(os.getenv("MAP_TIMEOUT_SECONDS", "")) or "8.0")),
        ),
        map_daily_quota_soft_limit=max(
            100,
            int(_strip_env_quotes(os.getenv("MAP_DAILY_QUOTA_SOFT_LIMIT", "")) or "10000"),
        ),
    )
