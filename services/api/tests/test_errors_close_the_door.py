"""W3-02 (RISK-02): when a check cannot be made, the answer is no. An error never widens access or frees stock."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from types import SimpleNamespace
from typing import Any

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import Engine, event
from sqlalchemy.exc import OperationalError

from app.core.errors import AppServiceError
from app.db.session import session_scope
from app.modules.inventory import lot_service
from app.modules.messaging.service import _assert_report_attachment_download_allowed
from app.modules.organization.access import resolve_user_location_scope_from_session
from app.modules.sales.profiles import resolve_sales_source_profile
from app.modules.tenant import context as tenant_context
from tests.commerce.conftest import CommerceTestEnv, commerce_env  # noqa: F401
from tests.commerce.test_issue_costing import (  # noqa: F401  (shop is a fixture)
    _book,
    _counter_payload,
    _receive,
    _rows,
    _sell_at_counter,
    shop,
)
from tests.commerce.test_order_money_stock_closure import _hdr


@contextmanager
def _reading_fails(table: str) -> Iterator[list[str]]:
    """Every query that reads this table fails, as it does when the database drops the connection."""
    failed: list[str] = []

    def _fail(conn: Any, cursor: Any, statement: str, *rest: Any) -> None:
        if f"FROM {table}" in statement:
            failed.append(statement)
            raise OperationalError(statement, {}, Exception("connection lost"))

    event.listen(Engine, "before_cursor_execute", _fail)
    try:
        yield failed
    finally:
        event.remove(Engine, "before_cursor_execute", _fail)


def _boom(*args: Any, **kwargs: Any) -> Any:
    raise RuntimeError("the check could not be made")


def test_no_sale_while_the_lots_cannot_be_read(shop: CommerceTestEnv) -> None:  # noqa: F811
    _receive(shop, 10, 1000, location=shop.loc_b_pub)
    client = TestClient(shop.client.app, raise_server_exceptions=False)
    headers = _hdr(shop.admin_user)
    draft = client.post("/api/v1/sales/operational-orders", headers=headers, json=_counter_payload(shop, None, 2))
    assert draft.status_code == 201, draft.text
    with _reading_fails("inventory_lots") as failed:
        r = client.post(
            f"/api/v1/sales/operational-orders/{draft.json()['sale_id']}/confirm",
            headers=headers,
            json={"payment_method": "CASH_MANUAL", "payment_status": "PAID_MANUAL"},
        )
    assert failed and r.status_code >= 500
    assert "inventory_lots" not in r.text
    assert _book(shop)[0] == 10
    assert _rows(shop, "SELECT 1 FROM stock_ledger_entries WHERE movement_type = 'SALE_ISSUE'") == []


def test_a_sale_always_takes_its_units_out_of_the_lots(shop: CommerceTestEnv, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    _receive(shop, 10, 1000, location=shop.loc_b_pub)
    with session_scope(shop.settings) as s:
        lot = {
            "source_namespace": shop.source_namespace, "location_id": shop.loc_b_id, "product_id": shop.prod_id,
        }
        s.add(_lot(lot))
        s.commit()
    monkeypatch.setattr(lot_service, "sa_inspect", _boom, raising=False)
    _sell_at_counter(shop, 3)
    assert [r["q"] for r in _rows(shop, "SELECT remaining_quantity AS q FROM inventory_lots")] == [7]


def _lot(where: dict[str, Any]) -> Any:
    from datetime import date

    from app.modules.inventory.lot_models import InventoryLot

    return InventoryLot(
        public_id="lot_w302_0001", lot_code="LO-W302", received_date=date(2026, 1, 1), expiry_date=date(2099, 1, 1),
        initial_quantity=10, remaining_quantity=10, quarantined_quantity=0, status="ACTIVE", **where,
    )


def _other_company(monkeypatch: pytest.MonkeyPatch) -> None:
    ctx = SimpleNamespace(tenant_code="doanh_nghiep_khac", tenant_db_id=2, bound_source_namespace="doanh_nghiep_khac")
    monkeypatch.setattr(tenant_context, "get_current_tenant_execution_context", lambda: ctx)


def test_branches_of_another_company_stay_hidden_when_its_list_cannot_be_read(
    shop: CommerceTestEnv, monkeypatch: pytest.MonkeyPatch  # noqa: F811
) -> None:
    user = SimpleNamespace(id=-1, role="admin", location_access_mode="ALL_LOCATIONS")
    _other_company(monkeypatch)
    with session_scope(shop.settings) as s:
        scope = resolve_user_location_scope_from_session(
            s, current_user=user, source_namespace=shop.source_namespace  # type: ignore[arg-type]
        )
        assert scope.allowed_location_ids == ()
    monkeypatch.setattr(tenant_context, "get_current_tenant_execution_context", _boom)
    with session_scope(shop.settings) as s, pytest.raises(RuntimeError):
        resolve_user_location_scope_from_session(
            s, current_user=user, source_namespace=shop.source_namespace  # type: ignore[arg-type]
        )


def test_an_unknown_company_does_not_fall_back_to_the_main_data(
    shop: CommerceTestEnv, monkeypatch: pytest.MonkeyPatch  # noqa: F811
) -> None:
    _other_company(monkeypatch)
    assert resolve_sales_source_profile(shop.settings).source_namespace == "doanh_nghiep_khac"
    monkeypatch.setattr(tenant_context, "get_current_tenant_execution_context", _boom)
    with pytest.raises(RuntimeError):
        resolve_sales_source_profile(shop.settings)


def test_a_report_whose_reference_is_unreadable_cannot_be_downloaded() -> None:
    def _check(card: str | None) -> None:
        _assert_report_attachment_download_allowed(
            None, source_namespace="x", current_user=None, msg=SimpleNamespace(business_card_json=card)  # type: ignore[arg-type]
        )

    _check(None)
    _check('{"card_type": "PRODUCT", "entity_id": "1"}')
    with pytest.raises(AppServiceError) as refused:
        _check('{"card_type": "REPORT_EXPORT", ')
    assert refused.value.error_code == "REPORT_ATTACHMENT_FORBIDDEN"
