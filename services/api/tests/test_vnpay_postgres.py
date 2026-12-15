"""Real PostgreSQL tests, owned disposable schema only. No provider or payment network calls."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.main import app
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic
from app.modules.inventory.models import StockLedgerEntry
from app.modules.organization.models import OrgLocation, UserLocationMembership
from app.modules.payments.models import VnpaySandboxAttempt
from app.modules.sales.models import OperationalSaleOrder, SalesOrder
from tests.sales.test_sales_postgres_integration import SalesPgTestContext, sales_pg_env  # noqa: F401
from tests.test_vnpay_protocol import CONFIG, TEST_SECRET, callback

pytestmark = pytest.mark.postgres_integration


def _seed(env, engine):
    ns = env.settings.sales_default_namespace
    with Session(engine) as session:
        users = [AuthUser(username=f"vnp_user_{i}", display_name=f"Operator {i}", password_hash="unused-test-fixture",
                          role=role, is_admin=role == "admin", location_access_mode=mode,
                          is_active=True, must_change_password=False)
                 for i, (role, mode) in enumerate([("admin", "ALL_LOCATIONS"), ("branch_manager", "SCOPED"), ("branch_manager", "SCOPED")])]
        locations = [OrgLocation(public_id=f"loc_{i:020x}", source_namespace=ns, location_code=f"STORE{i}",
                                 location_name=f"Store {i}", location_type="STORE", status="ACTIVE", is_system_unknown=False)
                     for i in (1, 2)]
        session.add_all([*users, *locations]); session.flush()
        for user, location in zip(users[1:], locations):
            session.add(UserLocationMembership(user_id=user.id, location_id=location.id, source_namespace=ns, is_active=True))
        sales = []
        for i in range(1, 8):
            sale = OperationalSaleOrder(
                public_id=f"opso_{i:020x}", source_namespace=ns, sale_code=f"VNP-{i}", location_id=locations[0].id,
                sales_channel_snapshot="Store 1", status="DRAFT", sale_date=date(2026, 1, 1), currency="VND",
                subtotal_amount=200000, line_discount_total_amount=0, order_discount_amount=0, total_discount_amount=0,
                net_revenue_amount=200000, tax_amount=0, grand_total_amount=200000,
                payment_method="BANK_TRANSFER_MANUAL", payment_status="UNPAID_MANUAL",
                payment_execution_mode="MANUAL_RECORD_ONLY_NO_LIVE_BANK",
                total_items_count=1, total_quantity_sold=1, total_issued_base_qty=1, created_by_user_id=users[0].id,
            )
            sales.append(sale); session.add(sale)
        session.commit()
        return [AuthUserPublic(id=u.id, username=u.username, display_name=u.display_name, is_admin=u.is_admin,
                               role=u.role, location_access_mode=u.location_access_mode, must_change_password=False)
                for u in users], [sale.public_id for sale in sales]


def test_vnpay_scoped_durable_callbacks_idempotency_and_no_erp_side_effects(sales_pg_env: SalesPgTestContext):
    env = sales_pg_env
    settings = replace(env.settings, vnpay_enabled=True, vnpay_tmn_code=CONFIG.tmn_code,
                       vnpay_hash_secret=TEST_SECRET, vnpay_return_url=CONFIG.return_url)
    engine = create_engine(env.scoped_dsn)
    users, sales = _seed(env, engine)
    current = users[0]
    prev = app.dependency_overrides.copy()
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_current_user] = lambda: current

    def start(client, sale_id, key):
        result = client.post("/api/v1/payments/vnpay/attempts", json={"sale_id": sale_id, "idempotency_key": key, "bank_code": "VNPAYQR"})
        assert result.status_code == 201, result.text
        return result.json()

    def ipn(client, view, **overrides):
        with Session(engine) as session:
            attempt = session.scalar(select(VnpaySandboxAttempt).where(VnpaySandboxAttempt.public_id == view["attempt_id"]))
            reference = attempt.reference
        return client.get("/api/v1/payments/vnpay/ipn", params=callback(reference, **overrides))

    try:
        with TestClient(app) as client:
            view = start(client, sales[0], "request001")
            assert view["amount_vnd"] == 200000 and view["affects_revenue"] is False
            assert "vnp_Amount=20000000" in view["payment_url"]
            assert start(client, sales[0], "request001")["attempt_id"] == view["attempt_id"]
            assert client.post("/api/v1/payments/vnpay/attempts", json={"sale_id": sales[0], "idempotency_key": "request002"}).status_code == 409

            current = users[2]  # other branch, same tenant
            assert client.get(f"/api/v1/payments/vnpay/attempts/{view['attempt_id']}").status_code in {403, 404}
            assert client.post("/api/v1/payments/vnpay/attempts", json={"sale_id": sales[1], "idempotency_key": "wrongbranch"}).status_code in {403, 404}
            current = users[1]
            assert client.get(f"/api/v1/payments/vnpay/attempts/{view['attempt_id']}").status_code == 200
            current = users[0]

            assert ipn(client, view, vnp_Amount="19999999").json()["RspCode"] == "04"
            with Session(engine) as session:
                row = session.scalar(select(VnpaySandboxAttempt).where(VnpaySandboxAttempt.public_id == view["attempt_id"]))
                ref = row.reference
            returned = client.get("/api/v1/payments/vnpay/return", params=callback(ref))
            assert returned.json()["payment_confirmed"] is False
            assert client.get(f"/api/v1/payments/vnpay/attempts/{view['attempt_id']}").json()["status"] == "PENDING"
            assert ipn(client, view).json()["RspCode"] == "00"
            assert ipn(client, view).json()["RspCode"] == "02"
            assert client.get(f"/api/v1/payments/vnpay/attempts/{view['attempt_id']}").json()["status"] == "SUCCEEDED"
            assert ipn(client, view, vnp_ResponseCode="24", vnp_TransactionStatus="02").json()["RspCode"] == "02"

            failed = start(client, sales[1], "request003")
            assert ipn(client, failed, vnp_ResponseCode="24", vnp_TransactionStatus="02").json()["RspCode"] == "00"
            assert client.get(f"/api/v1/payments/vnpay/attempts/{failed['attempt_id']}").json()["status"] == "FAILED"
            assert ipn(client, failed, vnp_TransactionNo="1234568").json()["RspCode"] == "00"
            assert client.get(f"/api/v1/payments/vnpay/attempts/{failed['attempt_id']}").json()["review_reason"] == "CONFLICTING_PROVIDER_RESULT"

            late = start(client, sales[2], "request004")
            with Session(engine) as session:
                row = session.scalar(select(VnpaySandboxAttempt).where(VnpaySandboxAttempt.public_id == late["attempt_id"]))
                row.expires_at = row.created_at - timedelta(seconds=1); session.commit()
            assert ipn(client, late, vnp_TransactionNo="1234569").json()["RspCode"] == "00"
            assert client.get(f"/api/v1/payments/vnpay/attempts/{late['attempt_id']}").json()["review_reason"] == "LATE_PAYMENT"

            changed = start(client, sales[3], "request005")
            with Session(engine) as session:
                sale = session.scalar(select(OperationalSaleOrder).where(OperationalSaleOrder.public_id == sales[3]))
                sale.subtotal_amount = sale.net_revenue_amount = sale.grand_total_amount = Decimal(250000); session.commit()
            assert ipn(client, changed, vnp_TransactionNo="1234570").json()["RspCode"] == "00"
            assert client.get(f"/api/v1/payments/vnpay/attempts/{changed['attempt_id']}").json()["review_reason"] == "ORDER_AMOUNT_CHANGED"

            duplicate = start(client, sales[4], "request006")
            assert ipn(client, duplicate).json()["RspCode"] == "02"
            assert client.get(f"/api/v1/payments/vnpay/attempts/{duplicate['attempt_id']}").json()["status"] == "PENDING"
            assert client.get("/api/v1/payments/vnpay/ipn", params=callback("VNPUNKNOWN")).json()["RspCode"] == "01"

            race = start(client, sales[5], "request007")
            with Session(engine) as session:
                reference = session.scalar(select(VnpaySandboxAttempt.reference).where(VnpaySandboxAttempt.public_id == race["attempt_id"]))
            # No user session is required by the signed server callback.
            def concurrent_callback(_):
                with TestClient(app) as other:
                    return other.get("/api/v1/payments/vnpay/ipn", params=callback(reference, vnp_TransactionNo="1234571")).json()["RspCode"]
            app.dependency_overrides.pop(get_current_user)
            with ThreadPoolExecutor(max_workers=2) as pool:
                assert sorted(pool.map(concurrent_callback, range(2))) == ["00", "02"]

        with Session(engine) as session:
            assert session.scalar(select(func.count()).select_from(SalesOrder)) == 0
            assert session.scalar(select(func.count()).select_from(StockLedgerEntry)) == 0
            for sale in session.scalars(select(OperationalSaleOrder)):
                assert sale.status == "DRAFT" and sale.payment_status == "UNPAID_MANUAL"
                assert sale.stock_issued_at is None and sale.linked_sales_order_id is None
    finally:
        app.dependency_overrides.clear(); app.dependency_overrides.update(prev)
        engine.dispose()
