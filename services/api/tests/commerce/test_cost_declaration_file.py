"""Declaring the cost of many products from one Excel file."""

from __future__ import annotations

import base64
from datetime import timedelta
from decimal import Decimal
import io
import json
import secrets
from typing import Any

import pytest
from sqlalchemy import text
import xlsxwriter

from app.db.session import session_scope
from app.modules.sales.xlsx_parser import parse_xlsx_workbook
from tests.commerce.conftest import CommerceTestEnv
from tests.commerce.test_cost_declarations import API, _declare
from tests.commerce.test_issue_costing import _book, _moves, _opening, _rows, _sell_at_counter, shop  # noqa: F401
from tests.commerce.test_order_money_stock_closure import _hdr, _run_together
from tests.commerce.test_pack_pricing import _today

D = Decimal
HEAD = ["Mã sản phẩm", "Cửa hàng hoặc kho", "Số lượng khai", "Giá vốn mỗi đơn vị", "Số chứng từ", "Ngày chứng từ"]


def _excel(rows: list[list[Any]], head: list[str] = HEAD) -> bytes:
    """Rows as Excel saves them. A None row stays empty; ("=", value) is a formula with its saved value."""
    out = io.BytesIO()
    book = xlsxwriter.Workbook(out)
    sheet, day = book.add_worksheet(), book.add_format({"num_format": "dd/mm/yyyy"})
    sheet.write_row(0, 0, head)
    for i, row in enumerate(rows, start=1):
        for j, value in enumerate(row or []):
            if isinstance(value, tuple):
                sheet.write_formula(i, j, "=1+1", None, value[1])
            elif hasattr(value, "year"):
                sheet.write_datetime(i, j, value, day)
            elif value is not None:
                sheet.write(i, j, value)
    book.close()
    return out.getvalue()


def _preview(env: CommerceTestEnv, content: bytes, *, user: dict[str, str] | None = None, **extra: Any) -> Any:
    body = {
        "filename": "gia-von.xlsx",
        "file_content_base64": base64.b64encode(content).decode(),
        "reason": "Hóa đơn nhập trước khi dùng phần mềm",
        **extra,
    }
    return env.client.post(f"{API}/file-preview", headers=_hdr(user or env.admin_user), json=body)


def _post(env: CommerceTestEnv, items: list[dict[str, Any]], *, user: dict[str, str] | None = None) -> Any:
    return env.client.post(f"{API}/batch", headers=_hdr(user or env.admin_user), json={"items": items})


def _code(env: CommerceTestEnv) -> str:
    [row] = _rows(env, "SELECT product_code FROM products WHERE id = :p", p=env.prod_id)
    return str(row["product_code"])


def _stock_a(env: CommerceTestEnv, units: int) -> None:
    with session_scope(env.settings) as s:
        s.execute(
            text("UPDATE stock_balances SET opening_quantity = :n, on_hand_quantity = :n WHERE location_id = :l AND product_id = :p"),
            {"n": units, "l": env.loc_a_id, "p": env.prod_id},
        )
        s.commit()


def _names(env: CommerceTestEnv) -> dict[int, str]:
    return {r["id"]: r["location_name"] for r in _rows(env, "SELECT id, location_name FROM org_locations")}


def test_the_template_can_be_filled_in_and_sent_back(shop: CommerceTestEnv) -> None:
    _opening(shop, 5)
    _stock_a(shop, 3)
    r = shop.client.get(f"{API}/template.xlsx", headers=_hdr(shop.admin_user))
    assert r.status_code == 200, r.text
    sheet = parse_xlsx_workbook(filename="a.xlsx", raw_bytes=r.content)
    mine = [row for row in sheet.rows if row[0] == _code(shop)]
    assert [(row[3], row[4]) for row in mine] == [("", "8")]  # one row for both stores
    # Nothing in the file proposes a price.
    assert all(row[6] == "" for row in sheet.rows)

    untouched = _preview(shop, r.content).json()
    assert (untouched["total_rows"], untouched["unpriced_rows"], untouched["entries"]) == (len(sheet.rows), len(sheet.rows), [])

    filled = _excel(
        [[*row[:5], "", 12000.5, "HĐ 0012/2026", _today()] if row[0] == _code(shop) else list(row) for row in sheet.rows],
        list(sheet.headers),
    )
    before = _rows(shop, "SELECT id, on_hand_quantity, reserved_quantity FROM stock_balances ORDER BY id")
    plan = _preview(shop, filled).json()
    assert (plan["products_count"], plan["total_units"], plan["total_value"], plan["error_rows"]) == (1, 8, "96004", 0)
    assert _book(shop) == (5, 0, D("0.00"))  # looking at a file writes nothing

    done = _post(shop, plan["entries"])
    assert done.status_code == 200, done.text
    [result] = done.json()["results"]
    assert result["declaration_code"].startswith("KGV-") and result["message"] == ""
    assert _book(shop) == (5, 5, D("60002.50"))
    assert before == _rows(shop, "SELECT id, on_hand_quantity, reserved_quantity FROM stock_balances ORDER BY id")
    [paper] = _rows(shop, "SELECT reason, evidence_reference, unit_cost FROM stock_cost_declarations")
    assert paper["reason"].startswith("Hóa đơn nhập trước khi dùng phần mềm (tệp gia-von.xlsx, dòng ")
    assert (paper["evidence_reference"], paper["unit_cost"]) == ("HĐ 0012/2026", D("12000.50"))
    # Sending the same file again finds nothing left to declare.
    again = _preview(shop, filled).json()
    assert (again["already_costed_rows"], again["entries"]) == (1, [])


def test_a_part_sent_twice_counts_once(shop: CommerceTestEnv) -> None:
    _opening(shop, 5)
    entries = _preview(shop, _excel([[_code(shop), None, None, 10000, "HĐ 1/26", _today()]])).json()["entries"]
    first, second = _run_together(lambda: _post(shop, entries), lambda: _post(shop, entries))
    assert (first.status_code, second.status_code) == (200, 200)
    assert first.json() == second.json() == _post(shop, entries).json()
    assert _book(shop) == (5, 5, D("50000.00"))
    assert len(_moves(shop, "COST_DECLARATION")) == 1
    [event] = _rows(shop, "SELECT details_redacted_json AS d, summary_vi FROM central_audit_events WHERE event_action = 'STOCK_COST_DECLARED'")
    assert json.loads(event["d"]) == {"units": 5, "declaration_codes": [first.json()["results"][0]["declaration_code"]]}
    assert "10000" not in event["summary_vi"]


def test_goods_sold_after_the_preview_refuse_only_their_own_row(shop: CommerceTestEnv) -> None:
    _opening(shop, 5)
    _stock_a(shop, 3)
    names = _names(shop)
    rows = [[_code(shop), names[loc], None, 10000, "HĐ 1/26", _today()] for loc in (shop.loc_a_id, shop.loc_b_id)]
    entries = _preview(shop, _excel(rows)).json()["entries"]
    _sell_at_counter(shop, 1)  # store B
    a, b = _post(shop, entries).json()["results"]
    assert a["declaration_code"] and b["declaration_code"] is None
    assert "chỉ còn 4" in b["message"]
    assert _book(shop) == (4, 0, D("0.00"))
    # Reading the file again picks up what is left.
    plan = _preview(shop, _excel(rows)).json()
    assert (plan["already_costed_rows"], plan["total_units"]) == (1, 4)
    assert _post(shop, plan["entries"]).json()["results"][0]["declaration_code"]
    assert _book(shop) == (4, 4, D("40000.00"))


def test_two_documents_for_one_product(shop: CommerceTestEnv) -> None:
    _opening(shop, 5)
    b = _names(shop)[shop.loc_b_id]
    rows = [[_code(shop), b, 2, 10000, "HĐ 1/26", _today()], [_code(shop), b, None, 20000, "HĐ 2/26", _today()]]
    plan = _preview(shop, _excel(rows)).json()
    assert [e["lines"][0]["quantity"] for e in plan["entries"]] == [2, 3]
    assert all(r["declaration_code"] for r in _post(shop, plan["entries"]).json()["results"])
    assert _book(shop) == (5, 5, D("80000.00"))


@pytest.mark.parametrize(
    ("written", "read"),
    [
        (12500, "12500"),
        ("12.500", "12500"),
        ("12,500", "12500"),
        ("1.250.000 ₫", "1250000"),
        ("12.500,5", "12500.5"),
        ("12500.75", "12500.75"),
        (("=", 9000), "9000"),
    ],
)
def test_prices_are_read_the_way_people_write_them(shop: CommerceTestEnv, written: Any, read: str) -> None:
    _opening(shop, 1)
    plan = _preview(shop, _excel([[_code(shop), None, None, written, "HĐ 1/26", "05/01/2026"]])).json()
    assert (plan["error_rows"], plan["sample"][0]["unit_cost"]) == (0, read)
    assert plan["entries"][0]["evidence_date"] == "2026-01-05"


def test_wrong_rows_are_named_and_hold_back_the_whole_file(shop: CommerceTestEnv) -> None:
    _opening(shop, 5)
    _stock_a(shop, 3)
    code, b, today = _code(shop), _names(shop)[shop.loc_b_id], _today()
    rows = [
        ["SP99999999", None, None, 10000, "HĐ 1/26", today],
        None,  # an empty row must not shift the row numbers people see in Excel
        [code, None, None, "mười nghìn", "HĐ 1/26", today],
        [code, None, None, 0, "HĐ 1/26", today],
        [code, None, None, "12.5000", "HĐ 1/26", today],
        [code, None, None, 10000, None, today],
        [code, None, None, 10000, "HĐ 1/26", None],
        [code, None, None, 10000, "HĐ 1/26", today + timedelta(days=1)],
        [code, "Kho không có", None, 10000, "HĐ 1/26", today],
        [code, None, 2, 10000, "HĐ 1/26", today],
        [code, b, 9, 10000, "HĐ 1/26", today],
        [code, b, 1.5, 10000, "HĐ 1/26", today],
        [code, None, None, 10000, "HĐ 1/26", today],
        [code, b, None, 10000, "HĐ 1/26", today],
    ]
    plan = _preview(shop, _excel(rows)).json()
    said = {e["row_number"]: e["message"] for e in plan["errors"]}
    expected = {
        2: "Không tìm thấy mã sản phẩm",
        4: "không đúng",
        5: "lớn hơn 0",
        6: "không đúng",
        7: "Số chứng từ",
        8: "Thiếu ngày",
        9: "sau hôm nay",
        10: "Không tìm thấy cửa hàng",
        11: "2 nơi",
        12: "chỉ còn 5",
        13: "số nguyên",
        15: "Dòng 14 đã khai hết",
    }
    assert set(said) == set(expected)
    for row, words in expected.items():
        assert words in said[row], (row, said[row])
    assert (plan["error_rows"], plan["entries"]) == (len(expected), [])


def test_a_price_above_the_selling_price_is_pointed_out(shop: CommerceTestEnv) -> None:
    _opening(shop, 5)
    with session_scope(shop.settings) as s:
        s.execute(text("UPDATE products SET selling_price = 15000 WHERE id = :p"), {"p": shop.prod_id})
        s.commit()
    plan = _preview(shop, _excel([[_code(shop), None, None, 15001, "HĐ 1/26", _today()]])).json()
    assert plan["above_selling_price_rows"] == 1 and "15.000 ₫" in plan["above_selling_price"][0]["message"]
    assert len(plan["entries"]) == 1  # a warning: goods can really have cost more


def test_files_that_cannot_be_used(shop: CommerceTestEnv) -> None:
    _opening(shop, 5)
    no_price = _preview(shop, _excel([["SP0001"]], ["Mã sản phẩm"]))
    assert no_price.status_code == 422 and "Giá vốn mỗi đơn vị" in no_price.json()["message"]
    assert _preview(shop, b"PK not really").status_code == 422
    assert _preview(shop, _excel([]), filename="gia-von.xls").status_code == 422
    assert _preview(shop, _excel([]), reason="abc").status_code == 422
    item = _preview(shop, _excel([[_code(shop), None, None, 1, "HĐ 1/26", _today()]])).json()["entries"][0]
    assert _post(shop, [item, item]).status_code == 422
    assert _post(shop, [{**item, "idempotency_key": secrets.token_hex(8)} for _ in range(101)]).status_code == 422
    assert _book(shop) == (5, 0, D("0.00"))


def test_only_people_who_may_declare_and_only_their_own_store(shop: CommerceTestEnv) -> None:
    _opening(shop, 5)
    _stock_a(shop, 3)
    code, b = _code(shop), _names(shop)[shop.loc_b_id]
    file = _excel([[code, None, None, 10000, "HĐ 1/26", _today()]])
    entries = _preview(shop, file).json()["entries"]
    staff = _hdr(shop.staff_a_user)
    assert shop.client.get(f"{API}/template.xlsx").status_code == 401
    assert shop.client.get(f"{API}/template.xlsx", headers=staff).status_code == 403
    assert _preview(shop, file, user=shop.staff_a_user).status_code == 403
    assert _post(shop, entries, user=shop.staff_a_user).status_code == 403

    # The manager of store A gets, reads and books goods of store A only.
    manager = _hdr(shop.bm_a_user)
    assert shop.client.get(f"{API}/template.xlsx", headers=manager, params={"location_id": shop.loc_b_pub}).status_code == 403
    sheet = parse_xlsx_workbook(filename="a.xlsx", raw_bytes=shop.client.get(f"{API}/template.xlsx", headers=manager).content)
    assert [row[4] for row in sheet.rows if row[0] == code] == ["3"]
    own = _preview(shop, file, user=shop.bm_a_user).json()
    assert [(line["location_id"], line["quantity"]) for line in own["entries"][0]["lines"]] == [(shop.loc_a_pub, 3)]
    other = _preview(shop, _excel([[code, b, None, 10000, "HĐ 1/26", _today()]]), user=shop.bm_a_user).json()
    assert "Không tìm thấy cửa hàng" in other["errors"][0]["message"]
    assert _post(shop, entries, user=shop.bm_a_user).status_code == 403
    assert _book(shop) == (5, 0, D("0.00"))
    assert _declare(shop, 5).status_code == 201
