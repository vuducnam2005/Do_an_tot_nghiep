from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import logging
from urllib.parse import parse_qs, urlsplit

from fastapi.testclient import TestClient
from pydantic import ValidationError
import pytest

from app.core.config import Settings, get_settings
from app.core.errors import AppServiceError
from app.main import app
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.schemas import AuthUserPublic
from app.modules.payments.access_logging import VnpayCallbackLogFilter
from app.modules.payments.schemas import CreateSandboxAttempt
from app.modules.payments.vnpay import (
    SandboxConfig, configuration_issues, payment_url, sandbox_config, sign_parameters,
    verified_callback, vnd_amount,
)

# Test-only fixture, not a provider credential; never used against the provider.
TEST_SECRET = "offline-fixture-not-a-merchant-secret"
CONFIG = SandboxConfig("TESTONLY", TEST_SECRET, "http://127.0.0.1:3000/api/v1/payments/vnpay/return")


def configured_settings(**overrides) -> Settings:
    return replace(Settings(), vnpay_enabled=True, vnpay_tmn_code=CONFIG.tmn_code,
                   vnpay_hash_secret=TEST_SECRET, vnpay_return_url=CONFIG.return_url,
                   sales_worker_enabled=False, platform_job_worker_enabled=False, **overrides)


def callback(reference="VNP0123456789", **overrides) -> dict[str, str]:
    result = {
        "vnp_TmnCode": CONFIG.tmn_code, "vnp_TxnRef": reference, "vnp_Amount": "20000000",
        "vnp_ResponseCode": "00", "vnp_TransactionStatus": "00", "vnp_TransactionNo": "1234567",
        **overrides,
    }
    result["vnp_SecureHash"] = sign_parameters(result, TEST_SECRET)
    return result


def test_signature_has_stable_canonical_form_and_does_not_sign_hash_fields():
    params = {"vnp_TmnCode": "TESTONLY", "vnp_TxnRef": "VNP0123456789",
              "vnp_Amount": "20000000", "vnp_OrderInfo": "Thanh toan don hang"}
    expected = ("6f28580f4a33d02161b2caee3525d9458932e5ba95ac16bca611cbc3b817b8d20bcc5d9ef831b73c13e1e67fe1997c4321e62f4690f7cf15d21f8c001152b9ae")
    assert sign_parameters(params, TEST_SECRET) == expected
    assert sign_parameters({**params, "vnp_SecureHash": "ignore", "vnp_SecureHashType": "SHA512", "empty": ""}, TEST_SECRET) == expected


def test_payment_url_uses_exact_server_amount_qr_and_vietnam_time():
    now = datetime(2026, 1, 1, 1, 2, 3, tzinfo=timezone.utc)
    url = payment_url(CONFIG, reference="VNPABC123", amount_vnd=200000, created_at=now,
                      expires_at=now + timedelta(minutes=15), client_ip="127.0.0.1", bank_code="VNPAYQR")
    parsed = urlsplit(url)
    assert parsed.hostname == "sandbox.vnpayment.vn"
    params = {key: values[0] for key, values in parse_qs(parsed.query).items()}
    assert params["vnp_Amount"] == "20000000"
    assert params["vnp_CreateDate"] == "20260101080203"
    assert params["vnp_ExpireDate"] == "20260101081703"
    assert params["vnp_BankCode"] == "VNPAYQR"
    assert params["vnp_SecureHash"] == sign_parameters(params, TEST_SECRET)
    assert TEST_SECRET not in url and TEST_SECRET not in repr(CONFIG)


def test_new_merchant_test_endpoint_is_allowlisted_but_live_and_arbitrary_hosts_are_not():
    endpoint = "https://sandbox.vnpaytest.vn/paymentv2/vpcpay.html"
    config = sandbox_config(replace(configured_settings(), vnpay_pay_url=endpoint))
    now = datetime.now(timezone.utc)
    assert payment_url(config, reference="VNPABC123", amount_vnd=200000, created_at=now,
                       expires_at=now + timedelta(minutes=15), client_ip="127.0.0.1", bank_code=None).startswith(endpoint + "?")
    for endpoint in ["https://pay.vnpay.vn/vpcpay.html", "https://evil.example/vpcpay.html",
                     "https://sandbox.vnpaytest.vn/paymentv2/vpcpay.html?target=evil"]:
        assert "VNPAY_SANDBOX_PAY_URL" in configuration_issues(replace(configured_settings(), vnpay_pay_url=endpoint))
        with pytest.raises(AppServiceError):
            payment_url(replace(CONFIG, pay_url=endpoint), reference="VNPABC123", amount_vnd=200000,
                        created_at=now, expires_at=now + timedelta(minutes=15), client_ip="127.0.0.1", bank_code=None)


@pytest.mark.parametrize("amount", ["0", "-1", "0.5", "NaN", "Infinity", "10000000000"])
def test_invalid_vnd_amount_never_produces_payment_url(amount):
    with pytest.raises(AppServiceError):
        vnd_amount(Decimal(amount))


def test_callback_valid_signature_and_duplicate_or_tampered_fields():
    params = callback()
    assert verified_callback(params.items(), CONFIG)["vnp_Amount"] == "20000000"
    params["vnp_Amount"] = "1"
    with pytest.raises(ValueError):
        verified_callback(params.items(), CONFIG)
    params = callback()
    with pytest.raises(ValueError):
        verified_callback([*params.items(), ("vnp_Amount", "20000000")], CONFIG)


@pytest.mark.parametrize("values", [
    {"vnp_TmnCode": "DIFFERENT"}, {"vnp_Amount": "-1"}, {"vnp_Amount": "20000000.0"},
    {"vnp_ResponseCode": "0"}, {"vnp_TransactionStatus": "success"}, {"vnp_TxnRef": "a/b"},
    {"vnp_OrderInfo": "x"*9000}, {"vnp_OrderInfo": "bad\x00text"}, {"tenant_id": "foreign"},
])
def test_even_signed_malformed_callbacks_are_rejected(values):
    with pytest.raises(ValueError):
        verified_callback(callback(**values).items(), CONFIG)


@pytest.mark.parametrize("url", [
    "https://evil.example/api/v1/payments/vnpay/return", "http://retail.ducnamdev.site/api/v1/payments/vnpay/return",
    "http://127.0.0.1:3000/api/v1/payments/vnpay/return?next=https://evil.example",
    "http://127.0.0.1:3000/other", "http://user:pass@127.0.0.1:3000/api/v1/payments/vnpay/return",
])
def test_return_url_is_an_exact_allowlisted_origin_and_fixed_path(url):
    settings = replace(configured_settings(), vnpay_return_url=url)
    assert "VNPAY_RETURN_URL" in configuration_issues(settings)


def test_disabled_or_missing_credentials_fail_closed_and_do_not_expose_secret():
    assert configuration_issues(configured_settings()) == []
    with pytest.raises(AppServiceError) as err:
        sandbox_config(replace(configured_settings(), vnpay_enabled=False))
    assert err.value.error_code == "VNPAY_NOT_CONFIGURED"
    assert TEST_SECRET not in repr(configured_settings())
    with pytest.raises(ValidationError):
        CreateSandboxAttempt.model_validate({"sale_id": "opso_"+"a"*20, "idempotency_key": "request001", "amount": 1})


def test_access_logs_strip_callback_query_without_disabling_logging():
    filt = VnpayCallbackLogFilter()
    record = logging.LogRecord("uvicorn.access", 20, "", 1, "%s %s %s %s %s", (
        "127.0.0.1", "GET", "/api/v1/payments/vnpay/ipn?vnp_SecureHash=private&vnp_BankTranNo=private", "1.1", 200,
    ), None)
    assert filt.filter(record)
    assert "private" not in record.getMessage()
    record.args = ("127.0.0.1", "GET", "/health?check=ready", "1.1", 200)
    assert filt.filter(record) and "check=ready" in record.getMessage()


def test_callback_http_is_public_but_invalid_payload_does_not_open_database():
    previous = app.dependency_overrides.copy()
    app.dependency_overrides[get_settings] = lambda: configured_settings()
    try:
        with TestClient(app) as client:
            result = client.get("/api/v1/payments/vnpay/ipn", params={"vnp_SecureHash": "bad"})
            assert result.status_code == 200 and result.json()["RspCode"] == "97"
            assert result.headers["cache-control"] == "no-store"
            result = client.get("/api/v1/payments/vnpay/return", params=callback())
            assert result.json()["signature_valid"] is True
            assert result.json()["payment_confirmed"] is False
            assert client.get("/api/v1/payments/vnpay/status").status_code == 401
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)


def test_readiness_does_not_need_merchant_secret_and_operator_is_required():
    previous = app.dependency_overrides.copy()
    app.dependency_overrides[get_settings] = lambda: Settings(sales_worker_enabled=False, platform_job_worker_enabled=False)
    actor = AuthUserPublic(id=1, username="operator", display_name="Operator", role="admin", is_admin=True, must_change_password=False)
    app.dependency_overrides[get_current_user] = lambda: actor
    try:
        with TestClient(app) as client:
            response = client.get("/api/v1/payments/vnpay/status")
            assert response.status_code == 200
            assert response.json()["live_payments_enabled"] is False
            assert response.json()["configured"] is False
            result = client.post("/api/v1/payments/vnpay/attempts", json={
                "sale_id": "opso_"+"a"*20, "idempotency_key": "request001",
            })
            assert result.status_code == 503 and result.json()["error_code"] == "VNPAY_NOT_CONFIGURED"
            actor = actor.model_copy(update={"role": "viewer", "is_admin": False, "permissions": ["dashboard:view"]})
            assert client.get("/api/v1/payments/vnpay/status").status_code == 403
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)
