"""CSKH strict isolation tests: Customer A/B IDOR, BM A/B, unassigned queue, internal note strip, reassignment, SVG 415, internal DIRECT chat still 403."""

from __future__ import annotations

import io

from tests.commerce.conftest import CommerceTestEnv


def _hdr(u: dict[str, str]) -> dict[str, str]:
    return {"Authorization": u["Authorization"]}


def test_cskh_customer_branch_internal_note_and_attachment_isolation(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    c = env.client
    cust_a = _hdr(env.customer_a)
    cust_b = _hdr(env.customer_b)
    bm_a = _hdr(env.bm_a_user)
    bm_b = _hdr(env.bm_b_user)
    admin = _hdr(env.admin_user)

    # 1. Customer A creates ticket assigned to Store A
    t_res = c.post(
        "/api/v1/storefront/cskh/tickets",
        json={"subject": "Hỏi đơn Quận 1", "message_text": "Xin kiểm tra giúp mình đơn.", "location_id": env.loc_a_pub},
        headers=cust_a,
    )
    assert t_res.status_code == 201, t_res.text
    tid = t_res.json()["conversation_id"]

    # 2. Customer B CANNOT read or reply to Customer A's ticket (404)
    assert c.get(f"/api/v1/storefront/cskh/tickets/{tid}", headers=cust_b).status_code == 404
    assert c.post(f"/api/v1/storefront/cskh/tickets/{tid}/messages", json={"body_text": "hack"}, headers=cust_b).status_code == 404

    # 3. BM B CANNOT read Store A's ticket (403); BM A CAN read Store A's ticket (200)
    assert c.get(f"/api/v1/cskh/staff/tickets/{tid}", headers=bm_b).status_code == 403
    assert c.get(f"/api/v1/cskh/staff/tickets/{tid}", headers=bm_a).status_code == 200

    # 4. BM A adds an INTERNAL NOTE -> customer MUST NOT see it!
    note_res = c.post(
        f"/api/v1/cskh/staff/tickets/{tid}/messages",
        json={"body_text": "Ghi chú riêng giữa nhân viên: kiểm kho lô 12.", "visibility": "STAFF_INTERNAL_NOTE"},
        headers=bm_a,
    )
    assert note_res.status_code == 201
    cust_view = c.get(f"/api/v1/storefront/cskh/tickets/{tid}", headers=cust_a).json()
    assert all("Ghi chú riêng" not in m["body_text"] for m in cust_view["messages"])
    assert all(m["visibility"] == "PUBLIC_THREAD" for m in cust_view["messages"])

    # 5. Customer A sends SVG disguised upload -> rejected 415
    svg_bytes = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
    up_bad = c.post(
        "/api/v1/storefront/cskh/attachments",
        data={"conversation_id": tid},
        files={"file": ("evil.png", io.BytesIO(svg_bytes), "image/png")},
        headers=cust_a,
    )
    assert up_bad.status_code == 415

    # 6. Admin reassigns ticket from Store A -> Store B -> BM A immediately loses REST access!
    assign_res = c.post(
        f"/api/v1/cskh/staff/tickets/{tid}/assign",
        json={"location_id": env.loc_b_pub, "note_vi": "Chuyển chi nhánh Quận 3 xử lý"},
        headers=admin,
    )
    assert assign_res.status_code == 200
    assert c.get(f"/api/v1/cskh/staff/tickets/{tid}", headers=bm_a).status_code == 403
    assert c.get(f"/api/v1/cskh/staff/tickets/{tid}", headers=bm_b).status_code == 200

    # 7. Unassigned ticket (location_id=NULL) hidden from BM A/B, visible to admin (cskh:manage_all)
    u_res = c.post(
        "/api/v1/storefront/cskh/tickets",
        json={"subject": "Hỏi chung chuỗi", "message_text": "Giờ mở cửa dịp lễ?"},
        headers=cust_a,
    )
    assert u_res.status_code == 201
    utid = u_res.json()["conversation_id"]
    assert c.get(f"/api/v1/cskh/staff/tickets/{utid}", headers=bm_a).status_code == 403
    assert c.get(f"/api/v1/cskh/staff/tickets/{utid}", headers=bm_b).status_code == 403
    assert c.get(f"/api/v1/cskh/staff/tickets/{utid}", headers=admin).status_code == 200

    # 8. Internal messaging DIRECT chat remains completely isolated (customer token rejected 401 on staff API!)
    assert c.get("/api/v1/messages/conversations", headers=cust_a).status_code == 401
    assert c.get("/api/v1/commerce/admin/overview", headers=cust_a).status_code == 401
    # Staff token rejected on customer storefront private endpoints!
    assert c.get("/api/v1/storefront/auth/me", headers=admin).status_code == 401
