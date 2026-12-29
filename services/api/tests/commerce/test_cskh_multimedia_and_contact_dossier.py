"""Comprehensive tests for CSKH multimedia draft uploads, Lightbox inline viewing, security isolation, and Staff Contact Dossier."""

from __future__ import annotations

import io
from PIL import Image

from tests.commerce.conftest import CommerceTestEnv


def _hdr(u: dict[str, str]) -> dict[str, str]:
    return {"Authorization": u["Authorization"]}


def _make_png_bytes(color: tuple[int, int, int] = (21, 128, 61)) -> bytes:
    buf = io.BytesIO()
    img = Image.new("RGB", (64, 64), color)
    img.save(buf, format="PNG")
    return buf.getvalue()


def _make_jpeg_bytes(color: tuple[int, int, int] = (180, 90, 20)) -> bytes:
    buf = io.BytesIO()
    img = Image.new("RGB", (96, 72), color)
    img.save(buf, format="JPEG", quality=85)
    return buf.getvalue()


def test_cskh_staged_attachments_before_ticket_and_cross_customer_isolation(
    commerce_env: CommerceTestEnv,
) -> None:
    env = commerce_env
    c = env.client
    cust_a = _hdr(env.customer_a)
    cust_b = _hdr(env.customer_b)
    bm_a = _hdr(env.bm_a_user)
    bm_b = _hdr(env.bm_b_user)
    admin = _hdr(env.admin_user)

    # 1. Prefill endpoint returns profile info & suggested phone
    prefill_res = c.get("/api/v1/storefront/cskh/prefill", headers=cust_a)
    assert prefill_res.status_code == 200, prefill_res.text
    prefill = prefill_res.json()
    assert prefill["email"]
    assert isinstance(prefill["recent_orders"], list)

    # 2. Customer A uploads 3 STAGED attachments WITHOUT conversation_id (2 PNG/JPEG + 1 to delete)
    up1 = c.post(
        "/api/v1/storefront/cskh/attachments",
        files={"file": ("hoadon-1.png", io.BytesIO(_make_png_bytes()), "image/png")},
        headers=cust_a,
    )
    assert up1.status_code == 201, up1.text
    att1 = up1.json()
    assert att1["has_thumbnail"] is True
    assert att1["detected_mime"] == "image/webp"

    up2 = c.post(
        "/api/v1/storefront/cskh/attachments",
        files={"file": ("sanpham-2.jpg", io.BytesIO(_make_jpeg_bytes()), "image/jpeg")},
        headers=cust_a,
    )
    assert up2.status_code == 201, up2.text
    att2 = up2.json()

    up_del = c.post(
        "/api/v1/storefront/cskh/attachments",
        files={"file": ("nhap-xoa.png", io.BytesIO(_make_png_bytes((200, 10, 10))), "image/png")},
        headers=cust_a,
    )
    assert up_del.status_code == 201, up_del.text
    att_del_id = up_del.json()["attachment_id"]

    # Customer A CAN preview thumbnail & inline download of their own STAGED draft
    th_a = c.get(f"/api/v1/storefront/cskh/attachments/{att1['attachment_id']}/thumbnail", headers=cust_a)
    assert th_a.status_code == 200
    assert th_a.headers["content-type"] == "image/webp"
    dl_inline = c.get(
        f"/api/v1/storefront/cskh/attachments/{att1['attachment_id']}/download?inline=1",
        headers=cust_a,
    )
    assert dl_inline.status_code == 200
    assert dl_inline.headers["content-disposition"] == "inline"

    # Customer B CANNOT view thumbnail, download, delete, or attach Customer A's STAGED draft (404)
    assert (
        c.get(f"/api/v1/storefront/cskh/attachments/{att1['attachment_id']}/thumbnail", headers=cust_b).status_code
        == 404
    )
    assert (
        c.get(f"/api/v1/storefront/cskh/attachments/{att1['attachment_id']}/download", headers=cust_b).status_code
        == 404
    )
    assert c.delete(f"/api/v1/storefront/cskh/attachments/{att1['attachment_id']}", headers=cust_b).status_code == 404

    hijack = c.post(
        "/api/v1/storefront/cskh/tickets",
        json={
            "subject": "Thử chiếm ảnh nháp người khác",
            "message_text": "Thử gắn ảnh của khách A",
            "attachment_ids": [att1["attachment_id"]],
        },
        headers=cust_b,
    )
    assert hijack.status_code == 404, hijack.text

    # Customer A deletes unwanted STAGED draft
    del_ok = c.delete(f"/api/v1/storefront/cskh/attachments/{att_del_id}", headers=cust_a)
    assert del_ok.status_code == 200, del_ok.text
    assert del_ok.json()["deleted"] is True
    assert c.get(f"/api/v1/storefront/cskh/attachments/{att_del_id}/thumbnail", headers=cust_a).status_code == 404

    # Invalid phone format returns friendly 422
    bad_phone = c.post(
        "/api/v1/storefront/cskh/tickets",
        json={
            "subject": "Kiểm tra số điện thoại",
            "message_text": "Nội dung kiểm tra",
            "contact_phone": "12345-abc",
        },
        headers=cust_a,
    )
    assert bad_phone.status_code == 422, bad_phone.text

    # 3. Customer A creates ticket WITH staged attachments + topic + phone + preferred contact method
    t_res = c.post(
        "/api/v1/storefront/cskh/tickets",
        json={
            "subject": "Sản phẩm bị móp vỏ khi giao",
            "message_text": "Mình gửi kèm 2 ảnh chụp sản phẩm nhờ shop kiểm tra giúp.",
            "topic_category": "PRODUCT_QUALITY",
            "contact_phone": "+84 912-345-678",
            "preferred_contact_method": "ZALO_MESSAGE",
            "location_id": env.loc_a_pub,
            "attachment_ids": [att1["attachment_id"], att2["attachment_id"]],
        },
        headers=cust_a,
    )
    assert t_res.status_code == 201, t_res.text
    created = t_res.json()
    tid = created["conversation_id"]
    assert created["topic_category"] == "PRODUCT_QUALITY"
    assert created["contact_phone"] == "0912345678"
    assert created["preferred_contact_method"] == "ZALO_MESSAGE"
    assert created["has_attachments"] is True
    # Customer DTO MUST NOT expose staff-only customer_contact dossier
    assert created["customer_contact"] is None
    assert created["customer_phone"] is None
    assert created["customer_email"] is None
    assert len(created["messages"]) == 1
    assert len(created["messages"][0]["attachments"]) == 2

    # Customer B still cannot access attached images of Customer A's ticket
    assert (
        c.get(f"/api/v1/storefront/cskh/attachments/{att1['attachment_id']}/download", headers=cust_b).status_code
        == 404
    )

    # 4. Staff list & detail expose full Customer Contact Dossier (strictly branch-scoped)
    bm_b_res = c.get(f"/api/v1/cskh/staff/tickets/{tid}", headers=bm_b)
    assert bm_b_res.status_code == 403

    staff_list = c.get("/api/v1/cskh/staff/tickets", headers=bm_a)
    assert staff_list.status_code == 200
    row = next(r for r in staff_list.json() if r["conversation_id"] == tid)
    assert row["customer_phone"] == "0912345678"
    assert row["customer_email"] == prefill["email"]
    assert row["topic_category"] == "PRODUCT_QUALITY"
    assert row["has_attachments"] is True

    staff_detail_res = c.get(f"/api/v1/cskh/staff/tickets/{tid}", headers=bm_a)
    assert staff_detail_res.status_code == 200, staff_detail_res.text
    detail = staff_detail_res.json()
    dossier = detail["customer_contact"]
    assert dossier is not None
    assert dossier["primary_phone"] == "0912345678"
    assert dossier["primary_phone_zalo_digits"] == "0912345678"
    assert dossier["ticket_contact_phone"] == "0912345678"
    assert dossier["phone_source_label_vi"] == "SĐT khách ghi trên phiếu hỗ trợ"
    assert dossier["preferred_contact_method"] == "ZALO_MESSAGE"
    assert "Zalo" in dossier["preferred_contact_label_vi"]
    assert dossier["email"] == prefill["email"]
    assert isinstance(dossier["total_orders_count"], int)
    assert isinstance(dossier["total_spent_vnd"], int)
    assert isinstance(dossier["recent_orders"], list)

    # Staff can view customer's attached image inline for Lightbox (BM A allowed, BM B blocked 403)
    staff_inline = c.get(
        f"/api/v1/cskh/staff/attachments/{att1['attachment_id']}/download?inline=1",
        headers=bm_a,
    )
    assert staff_inline.status_code == 200
    assert staff_inline.headers["content-disposition"] == "inline"
    assert (
        c.get(f"/api/v1/cskh/staff/attachments/{att1['attachment_id']}/download?inline=1", headers=bm_b).status_code
        == 403
    )

    # 5. Staff uploads staged attachment, deletes one, sends another, plus internal note stays hidden from customer
    s_up_del = c.post(
        "/api/v1/cskh/staff/attachments",
        data={"conversation_id": tid, "visibility": "PUBLIC_THREAD"},
        files={"file": ("staff-temp.png", io.BytesIO(_make_png_bytes()), "image/png")},
        headers=bm_a,
    )
    assert s_up_del.status_code == 201
    s_del_id = s_up_del.json()["attachment_id"]
    assert c.delete(f"/api/v1/cskh/staff/attachments/{s_del_id}", headers=bm_a).status_code == 200

    s_note_att = c.post(
        "/api/v1/cskh/staff/attachments",
        data={"conversation_id": tid, "visibility": "STAFF_INTERNAL_NOTE"},
        files={"file": ("noi-bo.png", io.BytesIO(_make_png_bytes()), "image/png")},
        headers=admin,
    )
    assert s_note_att.status_code == 201
    note_att_id = s_note_att.json()["attachment_id"]
    assert (
        c.post(
            f"/api/v1/cskh/staff/tickets/{tid}/messages",
            json={
                "body_text": "Ảnh đối chiếu nội bộ kho",
                "visibility": "STAFF_INTERNAL_NOTE",
                "attachment_ids": [note_att_id],
            },
            headers=admin,
        ).status_code
        == 201
    )
    # Customer A CANNOT view internal note or internal note's attachment
    cust_after = c.get(f"/api/v1/storefront/cskh/tickets/{tid}", headers=cust_a).json()
    assert all(m["visibility"] == "PUBLIC_THREAD" for m in cust_after["messages"])
    assert (
        c.get(f"/api/v1/storefront/cskh/attachments/{note_att_id}/download", headers=cust_a).status_code == 404
    )


def test_cskh_blocks_malicious_and_oversized_uploads(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    c = env.client
    cust_a = _hdr(env.customer_a)

    # SVG blocked
    assert (
        c.post(
            "/api/v1/storefront/cskh/attachments",
            files={"file": ("xss.svg", io.BytesIO(b"<svg><script>alert(1)</script></svg>"), "image/svg+xml")},
            headers=cust_a,
        ).status_code
        == 415
    )
    # HTML blocked
    assert (
        c.post(
            "/api/v1/storefront/cskh/attachments",
            files={"file": ("evil.html", io.BytesIO(b"<!doctype html><script>x</script>"), "text/html")},
            headers=cust_a,
        ).status_code
        == 415
    )
    # PE executable (MZ header) blocked
    assert (
        c.post(
            "/api/v1/storefront/cskh/attachments",
            files={"file": ("run.exe", io.BytesIO(b"MZ\x90\x00\x03\x00\x00\x00" + b"\x00" * 64), "application/octet-stream")},
            headers=cust_a,
        ).status_code
        == 415
    )
    # Oversized (> 5 MB) blocked with 413
    oversized = b"%PDF-1.4\n" + (b"0" * (5 * 1024 * 1024 + 64))
    assert (
        c.post(
            "/api/v1/storefront/cskh/attachments",
            files={"file": ("huge.pdf", io.BytesIO(oversized), "application/pdf")},
            headers=cust_a,
        ).status_code
        == 413
    )
    # Valid small PDF accepted
    valid_pdf = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF\n"
    pdf_res = c.post(
        "/api/v1/storefront/cskh/attachments",
        files={"file": ("hoa-don.pdf", io.BytesIO(valid_pdf), "application/pdf")},
        headers=cust_a,
    )
    assert pdf_res.status_code == 201, pdf_res.text
    assert pdf_res.json()["detected_mime"] == "application/pdf"
    assert pdf_res.json()["has_thumbnail"] is False
