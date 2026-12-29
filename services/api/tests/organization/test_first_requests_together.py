"""A new account that opens several screens at once is set up once, and none of its requests fails."""

from __future__ import annotations

from sqlalchemy import text

from app.db.session import session_scope
from tests.commerce.conftest import CommerceTestEnv, commerce_env
from tests.commerce.test_order_money_stock_closure import _hdr, _run_together

__all__ = ["commerce_env"]


def test_first_requests_of_a_new_account_all_succeed(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    for user in (env.admin_user, env.bm_a_user, env.bm_b_user):
        with session_scope(env.settings) as s:
            s.execute(text("DELETE FROM tenant_user_active_contexts"))
            s.execute(text("DELETE FROM tenant_memberships"))
            s.commit()
        ask = lambda: env.client.get("/api/v1/inventory/transfers", headers=_hdr(user)).status_code  # noqa: B023, E731
        assert _run_together(*[ask] * 6) == [200] * 6
        with session_scope(env.settings) as s:
            assert s.scalar(text("SELECT count(*) FROM tenant_memberships")) == 1
