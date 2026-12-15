"""M1 security remediation regression proofs (SEC-01..11, public catalog zero cost leak, mass assignment)."""

from __future__ import annotations

from tests.commerce.conftest import CommerceTestEnv


def _hdr(u: dict[str, str]) -> dict[str, str]:
    return {"Authorization": u["Authorization"]}


def test_public_catalog_zero_cost_leak_and_registration_rejects_privileged_fields(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    c = env.client

    cat = c.get("/api/v1/storefront/catalog")
    assert cat.status_code == 200
    body_text = cat.text.lower()
    for forbidden in ("cost_price", "avg_unit_cost", "gross_profit", "gross_margin", "supplier", "70000"):
        assert forbidden not in body_text, f"Leaked internal field/value '{forbidden}' in public catalog"

    det = c.get(f"/api/v1/storefront/catalog/{env.prod_slug}")
    assert det.status_code == 200
    for forbidden in ("cost_price", "avg_unit_cost", "gross_profit", "gross_margin", "supplier"):
        assert forbidden not in det.text.lower()

    # Client mass-assignment attempt on customer registration MUST fail 422 (extra='forbid')
    mass = c.post(
        "/api/v1/storefront/auth/register",
        json={
            "email": "attacker@example.test",
            "password": "StrongPassword!123",
            "full_name": "Kẻ thử",
            "role": "admin",
            "is_admin": True,
        },
    )
    assert mass.status_code == 422


def test_scoped_branch_manager_blocked_from_chain_writes_and_cross_branch_orders(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    c = env.client
    bm_a = _hdr(env.bm_a_user)

    # SEC-05: Scoped branch manager cannot publish/edit chain-level product profile
    r_prof = c.put(
        f"/api/v1/commerce/admin/products/{env.prod_pub}/profile",
        json={"slug": env.prod_slug, "is_published_online": False},
        headers=bm_a,
    )
    assert r_prof.status_code == 403

    # SEC-05: Scoped branch manager cannot update Store B config
    r_cfg = c.put(
        f"/api/v1/commerce/admin/stores/{env.loc_b_pub}/config",
        json={"is_online_enabled": False},
        headers=bm_a,
    )
    assert r_cfg.status_code == 403

    # SEC-05: Scoped branch manager cannot create product CSV preview
    r_csv = c.post(
        "/api/v1/products/preview",
        json={"filename": "test.csv", "csv_text": "external_product_id,product_name\nX,Y"},
        headers=bm_a,
    )
    assert r_csv.status_code == 403

    # Staff cannot view another branch's listing via URL param manipulation
    r_lst = c.get(f"/api/v1/commerce/admin/stores/{env.loc_b_pub}/listings", headers=bm_a)
    assert r_lst.status_code == 403

    # Customer cannot register staff/admin endpoints
    assert c.get("/api/v1/commerce/admin/orders", headers=_hdr(env.customer_a)).status_code == 401
