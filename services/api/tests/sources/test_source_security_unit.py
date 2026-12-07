from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json

import httpx
import pytest

from app.core.config import Settings
from app.core.errors import (
    SourceSecurityError,
    SourceUpstreamError,
    SourceValidationError,
    WebhookAuthError,
)
from app.main import app
from app.modules.sources.connector import fetch_rest_read_pages, probe_rest_read_connector
from app.modules.sources.schemas import RestConnectorConfig
from app.modules.sources.security import (
    decrypt_source_secret,
    encrypt_source_secret,
    mask_secret,
    validate_connector_url,
    verify_webhook_hmac_signature,
)
from app.modules.sources.service import build_connector_catalog


def _public_dns(_host: str, _port: int) -> list[str]:
    return ["93.184.216.34"]


def _private_dns(_host: str, _port: int) -> list[str]:
    return ["10.24.0.15"]


def test_ssrf_url_policy_blocks_http_private_metadata_and_dns_rebinding() -> None:
    dev_settings = Settings(api_env="development", source_allow_loopback_http=False)
    assert (
        validate_connector_url(
            "https://api.partner-retail.example/v1",
            settings=dev_settings,
            dns_resolver=_public_dns,
        )
        == "https://api.partner-retail.example/v1"
    )

    for bad_url in [
        "http://api.partner-retail.example/orders",
        "https://user:pass@api.partner-retail.example/orders",
        "https://api.partner-retail.example/orders#frag",
        "https://127.0.0.1/admin",
        "https://localhost/internal",
        "https://169.254.169.254/latest/meta-data/",
        "https://10.0.0.5/api",
        "https://192.168.1.10/pos",
        "https://[::1]/local",
        "https://[::ffff:127.0.0.1]/local",
        "https://metadata.google.internal/computeMetadata/v1/",
        "https://pos.corp.local/orders",
    ]:
        with pytest.raises(SourceSecurityError):
            validate_connector_url(bad_url, settings=dev_settings, dns_resolver=_public_dns)

    # DNS resolving to private RFC1918 IP blocked even for benign hostname
    with pytest.raises(SourceSecurityError, match="SSRF"):
        validate_connector_url(
            "https://rebind.attacker.example/api",
            settings=dev_settings,
            dns_resolver=_private_dns,
        )


def test_connector_blocks_redirects_oversize_and_html_responses() -> None:
    settings = Settings(api_env="development")
    cfg = RestConnectorConfig(base_url="https://api.partner.example", endpoint_path="/orders")

    def _redirect_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"Location": "http://169.254.169.254/"})

    with pytest.raises(SourceSecurityError, match="redirect"):
        probe_rest_read_connector(
            config=cfg,
            secret_plaintext="sec_1234567890",
            settings=settings,
            dns_resolver=_public_dns,
            http_client_factory=lambda **kw: httpx.Client(
                transport=httpx.MockTransport(_redirect_handler),
                **kw,
            ),
        )

    def _huge_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"content-type": "application/json"},
            content=b'{"items": []}' + b" " * (1_048_576 + 100),
        )

    with pytest.raises(SourceUpstreamError, match="1 MiB"):
        fetch_rest_read_pages(
            config=cfg,
            secret_plaintext="sec_1234567890",
            settings=settings,
            cursor=None,
            window_start=None,
            window_end=None,
            dns_resolver=_public_dns,
            http_client_factory=lambda **kw: httpx.Client(
                transport=httpx.MockTransport(_huge_handler),
                **kw,
            ),
        )


def test_secret_encryption_masking_and_production_fail_closed(tmp_path) -> None:
    prod_settings = Settings(api_env="production", source_secret_key="", metadata_dir=tmp_path)
    with pytest.raises(SourceValidationError, match="SOURCE_SECRET_KEY"):
        encrypt_source_secret("super_secret_token_999", settings=prod_settings)

    keyed_settings = Settings(
        api_env="production",
        source_secret_key="0123456789abcdef0123456789abcdef",
        metadata_dir=tmp_path,
    )
    cipher = encrypt_source_secret("tok_retail_abc12345", settings=keyed_settings)
    assert "tok_retail" not in cipher
    assert decrypt_source_secret(cipher, settings=keyed_settings) == "tok_retail_abc12345"
    assert mask_secret("tok_retail_abc12345") == "••••••••2345"

    # Tampered MAC rejected
    parts = cipher.split(":")
    tampered = ":".join(parts[:-1] + ["AAAA"])
    with pytest.raises(SourceValidationError):
        decrypt_source_secret(tampered, settings=keyed_settings)


def test_webhook_hmac_verification_and_openapi_no_secret_examples() -> None:
    secret = "whsec_retail_test_1234567890"
    now = datetime(2026, 11, 24, 15, 0, 0, tzinfo=timezone.utc)
    ts = str(int(now.timestamp()))
    body = json.dumps({"event_type": "sales.order.created", "rows": []}).encode("utf-8")
    sig = "sha256=" + hmac.new(secret.encode("utf-8"), f"{ts}.".encode("utf-8") + body, hashlib.sha256).hexdigest()

    verify_webhook_hmac_signature(
        webhook_secret=secret,
        timestamp_header=ts,
        signature_header=sig,
        raw_body=body,
        now=now,
    )

    with pytest.raises(WebhookAuthError, match="khớp"):
        verify_webhook_hmac_signature(
            webhook_secret=secret,
            timestamp_header=ts,
            signature_header="sha256=" + "0" * 64,
            raw_body=body,
            now=now,
        )

    old_ts = str(int((now - timedelta(minutes=10)).timestamp()))
    with pytest.raises(WebhookAuthError, match="hết hạn"):
        verify_webhook_hmac_signature(
            webhook_secret=secret,
            timestamp_header=old_ts,
            signature_header=sig,
            raw_body=body,
            now=now,
        )

    # Catalog must honestly reflect implemented CONNECT-71 providers and optional driver availability
    catalog = build_connector_catalog()
    by_type = {item.connector_type: item for item in catalog.items}
    assert {
        "MANUAL_FILE",
        "REST_API_READ",
        "POSTGRES_READ",
        "MYSQL_READ",
        "SQLSERVER_READ",
        "POS_HTTP_READ",
        "ERP_HTTP_READ",
        "WEBHOOK_INTAKE",
        "CDC_EVENT_INTAKE",
    } <= set(by_type.keys())
    assert by_type["POSTGRES_READ"].status == "READY"
    assert by_type["POSTGRES_READ"].read_only_enforced is True
    assert by_type["POS_HTTP_READ"].status == "READY"
    assert by_type["ERP_HTTP_READ"].status == "READY"
    assert by_type["CDC_EVENT_INTAKE"].status == "READY"
    assert by_type["CDC_EVENT_INTAKE"].supports_cdc is True
    assert by_type["MYSQL_READ"].status in ("READY", "OPTIONAL_DRIVER_MISSING")
    assert by_type["SQLSERVER_READ"].status in ("READY", "OPTIONAL_DRIVER_MISSING")

    schema_json = json.dumps(app.openapi())
    assert "whsec_" not in schema_json
    assert "tok_retail" not in schema_json


def test_connect_71_host_tls_sql_identifier_proxy_and_dlq_redaction() -> None:
    from app.modules.sources.schemas import DatabaseConnectorConfig
    from app.modules.sources.sdk import CONNECTOR_REGISTRY
    from app.modules.sources.security import (
        sanitize_dlq_payload,
        validate_connector_host_policy,
        validate_safe_proxy_url,
        validate_sql_identifier,
    )

    dev_settings = Settings(api_env="development", source_allow_loopback_http=False)
    prod_settings = Settings(api_env="production", source_allow_loopback_http=True)

    # SQL identifier guard rejects SQL injection and wildcard scanning
    assert validate_sql_identifier("sales_orders_v2", label="table") == "sales_orders_v2"
    for bad_ident in ["orders; DROP TABLE users--", "*", "public.orders", "123abc", ""]:
        with pytest.raises(SourceValidationError):
            validate_sql_identifier(bad_ident, label="table")

    # Host SSRF guard blocks RFC1918, loopback, metadata, .internal, DNS rebinding
    assert (
        validate_connector_host_policy(
            "db.partner-retail.example",
            5432,
            settings=dev_settings,
            dns_resolver=_public_dns,
        )
        == "db.partner-retail.example"
    )
    for bad_host in ["127.0.0.1", "localhost", "10.0.0.8", "169.254.169.254", "pg.corp.internal"]:
        with pytest.raises(SourceSecurityError):
            validate_connector_host_policy(bad_host, 5432, settings=dev_settings, dns_resolver=_public_dns)
    with pytest.raises(SourceSecurityError):
        validate_connector_host_policy("rebind.example", 5432, settings=dev_settings, dns_resolver=_private_dns)

    # Production forbids PREFER_DEV_LOOPBACK TLS downgrade even if flag is set
    pg_conn = CONNECTOR_REGISTRY.get("POSTGRES_READ")
    weak_cfg = DatabaseConnectorConfig(
        host="127.0.0.1",
        port=5432,
        database_name="retail_src",
        username="ro_user",
        allowed_schema="public",
        source_table="orders_view",
        tls_mode="PREFER_DEV_LOOPBACK",
    )
    with pytest.raises(SourceSecurityError):
        pg_conn.validate_config(weak_cfg.model_dump(mode="json"), settings=prod_settings, dns_resolver=_public_dns)

    # Safe proxy blocks HTTP or internal proxy
    assert (
        validate_safe_proxy_url(
            "https://proxy.partner-retail.example:8443",
            settings=dev_settings,
            dns_resolver=_public_dns,
        )
        == "https://proxy.partner-retail.example:8443"
    )
    with pytest.raises(SourceSecurityError):
        validate_safe_proxy_url("http://127.0.0.1:8080", settings=dev_settings, dns_resolver=_public_dns)

    # DLQ redaction scrubs credentials recursively
    redacted = sanitize_dlq_payload(
        {
            "order_id": "ORD-1",
            "api_key": "rdai_live_secret_1234",
            "nested": {"db_password": "plain_password", "amount": 50000},
        }
    )
    assert isinstance(redacted, dict)
    assert redacted["api_key"] == "[REDACTED]"
    assert redacted["nested"]["db_password"] == "[REDACTED]"  # type: ignore[index]
    assert redacted["nested"]["amount"] == 50000  # type: ignore[index]
