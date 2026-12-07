from __future__ import annotations

from datetime import date
import json

from fastapi.testclient import TestClient
import pytest

from app.core.config import Settings, get_settings
from app.core.errors import InvalidSalesDataError, PayloadTooLargeError, SalesConfigurationError
from app.main import app
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.schemas import AuthUserPublic
from app.modules.sales.parser import (
    MAX_CSV_BYTES,
    MAX_CSV_DATA_ROWS,
    MAX_JSON_COMMAND_BODY_BYTES,
    MAX_JSON_PREVIEW_BODY_BYTES,
    parse_and_validate_sales_csv,
    sanitize_csv_filename,
)
from app.modules.sales.profiles import resolve_sales_source_profile


def _default_profile():
    return resolve_sales_source_profile(
        Settings(
            sales_default_namespace="operational_sales",
            sales_default_classification="DEMO_SYNTHETIC_DATA",
        )
    )


def test_sanitize_csv_filename_strips_paths_and_rejects_bad_names() -> None:
    assert sanitize_csv_filename(r"C:\fakepath\thang_11.csv") == "thang_11.csv"
    assert sanitize_csv_filename("../../export/sales.CSV") == "sales.CSV"
    for bad in ("", "sales.xlsx", ".hidden.csv", "bad\x00.csv", "no_ext"):
        with pytest.raises(InvalidSalesDataError):
            sanitize_csv_filename(bad)


def test_profile_fail_closed_for_real_data_without_confirmation() -> None:
    with pytest.raises(SalesConfigurationError):
        resolve_sales_source_profile(
            Settings(
                sales_default_namespace="operational_sales",
                sales_default_classification="REAL_DATA",
                sales_provenance_confirmed_by=None,
            )
        )
    with pytest.raises(InvalidSalesDataError):
        resolve_sales_source_profile(_settings := Settings(), "other_profile")

    ok_real = resolve_sales_source_profile(
        Settings(
            sales_default_namespace="operational_sales",
            sales_default_classification="REAL_DATA",
            sales_provenance_confirmed_by="Le Van A - Ops Lead",
        )
    )
    assert ok_real.data_classification == "REAL_DATA"
    assert ok_real.currency == "VND"
    assert ok_real.provenance_confirmed_by == "Le Van A - Ops Lead"


def test_parser_accepts_utf8_bom_aliases_and_zero_price_warning() -> None:
    # Currency column omitted -> profile defaults to VND cleanly
    csv_text = (
        "\ufeffinvoice_no,date,sku,description,category,qty,price,channel\n"
        "ORD-BOM-1,2026-11-20,SKU-1,Cà phê rang,Cà phê,2,45000,POS\n"
        "ORD-BOM-1,2026-11-20,SKU-2,Mẫu thử tặng kèm,Khuyến mãi,1,0,POS\n"
    )
    parsed = parse_and_validate_sales_csv(
        filename="bom_import.csv",
        csv_text=csv_text,
        profile=_default_profile(),
        existing_orders={},
    )
    assert parsed.is_valid is True
    assert parsed.total_rows == 2
    assert parsed.valid_rows == 2
    assert parsed.error_rows == 0
    assert parsed.total_orders_in_file == 1
    assert parsed.new_orders_count == 1
    assert parsed.warning_count == 1
    assert parsed.warnings[0].code == "ZERO_PRICE_PROMO_WARNING"
    order = parsed.classified_orders[0].order
    assert order.currency == "VND"
    assert order.total_quantity == 3
    assert str(order.total_revenue) == "90000"


@pytest.mark.parametrize(
    "csv_text",
    [
        "order_id;order_date;product_id;product_name;quantity;unit_price\nO1;2026-11-20;P1;A;1;1000\n",
        "order_id\torder_date\tproduct_id\tproduct_name\tquantity\tunit_price\nO1\t2026-11-20\tP1\tA\t1\t1000\n",
        "order_id,order_date,product_id,product_name\nO1,2026-11-20,P1,A\n",
        "order_id,order_date,product_id,product_name,product_id,quantity,unit_price\nO1,2026-11-20,P1,A,P1,1,1000\n",
        "order_id,order_date,sku,product_id,product_name,quantity,unit_price\nO1,2026-11-20,P1,P1,A,1,1000\n",
    ],
)
def test_parser_rejects_bad_delimiters_missing_cols_and_duplicate_headers(csv_text: str) -> None:
    with pytest.raises(InvalidSalesDataError):
        parse_and_validate_sales_csv(
            filename="bad.csv",
            csv_text=csv_text,
            profile=_default_profile(),
            existing_orders={},
        )


def test_parser_row_validations_all_or_nothing() -> None:
    csv_text = (
        "order_id,order_date,product_id,product_name,category,quantity,unit_price,channel,currency,status\n"
        # Order 1: cleanly valid
        "ORD-OK,2026-11-18,P1,Cà phê sữa,Đồ uống,2,35000,POS,VND,COMPLETED\n"
        # Row 3: fractional VND rejected
        "ORD-ERR1,2026-11-18,P2,Trà đào,Đồ uống,1,50000.5,POS,VND,COMPLETED\n"
        # Row 4: non-VND currency rejected
        "ORD-ERR2,2026-11-18,P3,Sữa yến mạch,Nguyên liệu,1,12000,POS,USD,COMPLETED\n"
        # Row 5: quantity == 0 rejected
        "ORD-ERR3,2026-11-18,P4,Đường nâu,Nguyên liệu,0,12000,POS,VND,COMPLETED\n"
        # Row 6: date before MIN_VALID_DATE (2000-01-01) rejected
        "ORD-ERR4,1999-12-31,P5,Bánh mì,Bánh ngọt,1,20000,POS,VND,COMPLETED\n"
        # Row 7: cancelled order rejected
        "ORD-ERR5,2026-11-18,P6,Nước ép,Đồ uống,1,25000,POS,VND,CANCELLED\n"
        # Row 8: empty cell when currency column exists -> MISSING_CURRENCY
        "ORD-ERR6,2026-11-18,P6B,Sữa tươi,Đồ uống,1,25000,POS,,COMPLETED\n"
        # Rows 9-10: inconsistent channel within same order
        "ORD-INCONS,2026-11-18,P7,Matcha,Đồ uống,1,40000,POS,VND,COMPLETED\n"
        "ORD-INCONS,2026-11-18,P8,Latte,Đồ uống,2,40000,Online,VND,COMPLETED\n"
        # Rows 11-12: duplicate SKU within same order
        "ORD-DUP,2026-11-18,P9,Trà đen,Đồ uống,1,30000,POS,VND,COMPLETED\n"
        "ORD-DUP,2026-11-18,P9,Trà đen,Đồ uống,1,30000,POS,VND,COMPLETED\n"
    )
    parsed = parse_and_validate_sales_csv(
        filename="mixed_errors.csv",
        csv_text=csv_text,
        profile=_default_profile(),
        existing_orders={},
    )
    assert parsed.is_valid is False
    assert parsed.new_orders_count == 1  # Only ORD-OK valid; all others invalid or blocked by row errors
    assert parsed.error_rows == 8
    codes = {err.error_code for err in parsed.errors}
    assert {
        "UNSUPPORTED_CURRENCY_PRECISION",
        "UNSUPPORTED_CURRENCY",
        "INVALID_QUANTITY",
        "INVALID_DATE",
        "CANCELLED_TRANSACTION",
        "MISSING_CURRENCY",
        "INCONSISTENT_ORDER_METADATA",
        "DUPLICATE_LINE_ITEM",
    }.issubset(codes)


def test_parser_enforces_2mib_and_10000_row_caps() -> None:
    huge_row = "ORD-BIG,2026-11-18,SKU-BIG,San pham dai,Coffee,1,50000,POS,VND\n"
    header = "order_id,order_date,product_id,product_name,category,quantity,unit_price,channel,currency\n"
    repeat_count = (MAX_CSV_BYTES // len(huge_row.encode("utf-8"))) + 10
    oversized_csv = header + (huge_row * repeat_count)
    with pytest.raises(PayloadTooLargeError) as exc_size:
        parse_and_validate_sales_csv(
            filename="oversized.csv",
            csv_text=oversized_csv,
            profile=_default_profile(),
            existing_orders={},
        )
    assert exc_size.value.error_code == "CSV_TOO_LARGE"

    tiny_header = "order_id,order_date,product_id,product_name,quantity,unit_price\n"
    tiny_row = "O1,2026-11-18,P1,A,1,1\n"
    too_many_rows = tiny_header + (tiny_row * (MAX_CSV_DATA_ROWS + 1))
    with pytest.raises(InvalidSalesDataError, match="10"):
        parse_and_validate_sales_csv(
            filename="many_rows.csv",
            csv_text=too_many_rows,
            profile=_default_profile(),
            existing_orders={},
        )


def test_sales_router_content_type_body_cap_and_param_validation() -> None:
    admin_user = AuthUserPublic(
        id=1,
        username="admin",
        display_name="Admin",
        is_admin=True,
        must_change_password=False,
    )
    previous = app.dependency_overrides.copy()
    app.dependency_overrides[get_current_user] = lambda: admin_user
    app.dependency_overrides[get_settings] = lambda: Settings(sales_worker_enabled=False)
    try:
        with TestClient(app) as client:
            # 1. Wrong Content-Type -> 415
            res_415 = client.post(
                "/api/v1/sales/imports/preview",
                content="order_id,order_date\n",
                headers={"Content-Type": "text/csv"},
            )
            assert res_415.status_code == 415
            assert res_415.json()["error_code"] == "UNSUPPORTED_MEDIA_TYPE"

            # 2. Oversized preview JSON body -> 413 PAYLOAD_TOO_LARGE
            too_big_preview = json.dumps(
                {
                    "filename": "big.csv",
                    "csv_text": "x" * (MAX_JSON_PREVIEW_BODY_BYTES + 128),
                }
            )
            res_413_preview = client.post(
                "/api/v1/sales/imports/preview",
                content=too_big_preview,
                headers={"Content-Type": "application/json"},
            )
            assert res_413_preview.status_code == 413
            assert res_413_preview.json()["error_code"] == "PAYLOAD_TOO_LARGE"

            # 3. Oversized commit JSON body -> 413 PAYLOAD_TOO_LARGE
            too_big_commit = json.dumps({"pad": "y" * (MAX_JSON_COMMAND_BODY_BYTES + 64)})
            res_413_commit = client.post(
                "/api/v1/sales/imports/imp_0123456789abcdef0123/commit",
                content=too_big_commit,
                headers={"Content-Type": "application/json"},
            )
            assert res_413_commit.status_code == 413
            assert res_413_commit.json()["error_code"] == "PAYLOAD_TOO_LARGE"

            # 4. Commit rejects unexpected fields (extra='forbid')
            res_extra = client.post(
                "/api/v1/sales/imports/imp_0123456789abcdef0123/commit",
                json={"rows": [{"order_id": "injected"}]},
            )
            assert res_extra.status_code == 422

            # 5. Malformed public ID path rejected with 422 before hitting DB
            assert client.get("/api/v1/sales/orders/not-a-valid-id").status_code == 422
            assert client.get("/api/v1/sales/imports/imp_UPPERCASE012345").status_code == 422

            # 6. Inverted date range -> 422
            res_dates = client.get(
                "/api/v1/sales/orders?date_from=2026-11-25&date_to=2026-11-10"
            )
            assert res_dates.status_code == 422
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)


def test_preview_requires_source_confirmation_and_step_labels_are_plain_vietnamese() -> None:
    from app.modules.sales.repository import compute_job_step_label

    admin_user = AuthUserPublic(
        id=1,
        username="admin",
        display_name="Admin",
        is_admin=True,
        must_change_password=False,
    )
    previous = app.dependency_overrides.copy()
    app.dependency_overrides[get_current_user] = lambda: admin_user
    app.dependency_overrides[get_settings] = lambda: Settings(sales_worker_enabled=False)
    try:
        with TestClient(app) as client:
            res = client.post(
                "/api/v1/sales/imports/preview",
                json={
                    "filename": "sales.csv",
                    "csv_text": "order_id,order_date,product_id,product_name,quantity,unit_price\nO1,2026-11-20,P1,Ca phe,1,20000\n",
                    "source_profile": "standard_retail_vnd",
                    "source_confirmed": False,
                },
            )
            assert res.status_code == 422
            assert res.json()["error_code"] == "VALIDATION_ERROR"
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)

    for imp_status, pub_status in [
        ("COMMITTING", "PENDING"),
        ("COMMITTED", "PENDING"),
        ("COMMITTED", "PUBLISHING"),
        ("COMMITTED", "PUBLISHED"),
        ("COMMITTED", "FAILED_PUBLISH"),
    ]:
        label = compute_job_step_label(
            import_status=imp_status,
            publish_status=pub_status,
            job=None,
        )
        assert "PostgreSQL" not in label
        assert "Gold" not in label
