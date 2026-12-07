from __future__ import annotations

from decimal import Decimal
import pytest
from pydantic import ValidationError

from app.core.errors import InvalidProductDataError, PayloadTooLargeError
from app.modules.products.inventory_parser import (
    ExistingInventoryCatalogTarget,
    ExistingSnapshotEntry,
    parse_and_validate_inventory_csv,
)
from app.modules.products.parser import (
    ExistingProductSnapshot,
    MAX_PRODUCT_CSV_BYTES,
    parse_and_validate_product_csv,
)
from app.modules.products.schemas import (
    CreateInventoryAdjustmentRequest,
    CreateProductRequest,
    format_decimal_amount,
)
from app.modules.sales.profiles import SalesSourceProfile


def _test_profile() -> SalesSourceProfile:
    return SalesSourceProfile(
        profile_id="standard_retail_vnd",
        display_label="Nguồn bán hàng chuẩn (VND)",
        source_namespace="default_retail",
        currency="VND",
        data_classification="DEMO_SYNTHETIC_DATA",
        provenance_confirmed_by=None,
    )


def test_parse_product_csv_happy_path_and_vietnamese_headers() -> None:
    csv_text = (
        "ma_san_pham,ten_san_pham,danh_muc,gia_ban,gia_von,ton_kho,muc_toi_thieu,trang_thai\n"
        "SP-001,Cà phê rang xay 500g,Đồ uống,145000.50,98000,40,10,ACTIVE\n"
        "SP-002,Trà xanh túi lọc,,65000,,0,,Ngừng bán\n"
    )
    result = parse_and_validate_product_csv(
        filename="catalog_test.csv",
        csv_text=csv_text,
        profile=_test_profile(),
        existing_products={},
    )
    assert result.total_rows == 2
    assert result.valid_rows == 2
    assert result.error_rows == 0
    assert result.can_commit is True
    assert result.new_products_count == 2

    first = result.classified_rows[0].item
    assert first.external_product_id == "SP-001"
    assert first.selling_price == Decimal("145000.50")
    assert first.cost_price == Decimal("98000.00")
    assert first.initial_stock == 40
    assert first.status == "ACTIVE"

    second = result.classified_rows[1].item
    assert second.category == "Chưa phân loại"
    assert second.cost_price is None
    assert second.status == "INACTIVE"
    assert format_decimal_amount(first.selling_price) == "145000.5"
    assert format_decimal_amount(first.cost_price) == "98000"


def test_parse_product_csv_rejects_currency_decimal_duplicates_and_conflicts() -> None:
    csv_text = (
        "product_id,product_name,category,selling_price,cost_price,currency,initial_stock\n"
        "SP-DUP,Sản phẩm A,Đồ uống,50000,,VND,5\n"
        "SP-DUP,Sản phẩm A lặp,Đồ uống,50000,,VND,5\n"
        "SP-FX,Sản phẩm ngoại tệ,Đồ uống,12,,USD,3\n"
        "SP-DEC,Sản phẩm lẻ,Đồ uống,12000.123,,VND,-2\n"
        "SP-EXIST,Sản phẩm cũ tên khác,Đồ uống,80000,,VND,0\n"
    )
    existing = {
        "SP-EXIST": ExistingProductSnapshot(
            external_product_id="SP-EXIST",
            product_name="Sản phẩm cũ",
            category_normalized="đồ uống",
            selling_price=Decimal("80000.00"),
            cost_price=None,
            currency="VND",
            reorder_point=None,
            status="ACTIVE",
            on_hand_quantity=5,
            unit=None,
            data_classification="DEMO_SYNTHETIC_DATA",
        )
    }
    result = parse_and_validate_product_csv(
        filename="bad_catalog.csv",
        csv_text=csv_text,
        profile=_test_profile(),
        existing_products=existing,
    )
    assert result.can_commit is False
    codes = {err.error_code for err in result.errors}
    assert "DUPLICATE_PRODUCT_IN_FILE" in codes
    assert "UNSUPPORTED_CURRENCY" in codes
    assert "INVALID_PRICE_PRECISION" in codes
    assert "INVALID_QUANTITY_RANGE" in codes
    assert "PRODUCT_CONFLICT" in codes


def test_parse_product_csv_rejects_bad_extension_and_oversize() -> None:
    with pytest.raises(InvalidProductDataError):
        parse_and_validate_product_csv(
            filename="catalog.xlsx",
            csv_text="product_id,product_name\nSP-1,Test",
            profile=_test_profile(),
        )

    big_payload = "product_id,product_name\n" + ("SP-1,A\n" * (MAX_PRODUCT_CSV_BYTES // 5))
    with pytest.raises(PayloadTooLargeError):
        parse_and_validate_product_csv(
            filename="huge.csv",
            csv_text=big_payload,
            profile=_test_profile(),
        )


def test_pydantic_schemas_reject_float_and_zero_adjustment() -> None:
    with pytest.raises(ValidationError):
        CreateProductRequest(
            external_product_id="SP-1",
            product_name="Cà phê",
            selling_price=12.5,  # type: ignore[arg-type]
        )

    with pytest.raises(ValidationError):
        CreateProductRequest(
            external_product_id="SP-1",
            product_name="Cà phê",
            currency="USD",
        )

    with pytest.raises(ValidationError):
        CreateInventoryAdjustmentRequest(
            product_id="prd_0123456789abcdef",
            adjustment_type="RESTOCK",
            quantity_delta=0,
            reason="Kiểm kê",
        )


def test_parse_product_csv_supports_list_price_is_active_unit_and_rejects_duplicate_headers() -> None:
    list_price_csv = (
        "product_id,product_name,category,unit,currency,list_price,cost_price,is_active\n"
        "P-0001,Sữa tươi ít đường,Sữa,hộp,VND,38000,29000,true\n"
        "P-0002,Trà ô long lạnh,Đồ uống,chai,VND,15000,9000,false\n"
    )
    selling_price_csv = (
        "product_id,product_name,category,unit,currency,selling_price,cost_price,is_active\n"
        "P-0001,Sữa tươi ít đường,Sữa,hộp,VND,38000,29000,true\n"
        "P-0002,Trà ô long lạnh,Đồ uống,chai,VND,15000,9000,false\n"
    )
    res_list = parse_and_validate_product_csv(
        filename="products_master_list.csv",
        csv_text=list_price_csv,
        profile=_test_profile(),
    )
    res_sell = parse_and_validate_product_csv(
        filename="products_master_sell.csv",
        csv_text=selling_price_csv,
        profile=_test_profile(),
    )
    assert res_list.can_commit is True
    assert res_sell.can_commit is True
    assert res_list.classified_rows[0].item.selling_price == Decimal("38000.00")
    assert res_list.classified_rows[0].item.unit == "hộp"
    assert res_list.classified_rows[0].item.status == "ACTIVE"
    assert res_list.classified_rows[1].item.status == "INACTIVE"
    assert [
        (c.item.external_product_id, c.item.selling_price, c.item.unit, c.item.status)
        for c in res_list.classified_rows
    ] == [
        (c.item.external_product_id, c.item.selling_price, c.item.unit, c.item.status)
        for c in res_sell.classified_rows
    ]

    with pytest.raises(InvalidProductDataError):
        parse_and_validate_product_csv(
            filename="dup_price_cols.csv",
            csv_text=(
                "product_id,product_name,selling_price,list_price\n"
                "P-0001,Sữa tươi,38000,38000\n"
            ),
            profile=_test_profile(),
        )


def test_parse_product_csv_controlled_repair_vs_conflict() -> None:
    csv_text = (
        "product_id,product_name,category,unit,currency,list_price,cost_price,is_active\n"
        "P-0001,Sữa tươi ít đường,Sữa,hộp,VND,38000,29000,false\n"
    )
    existing_demo_missing_price = {
        "P-0001": ExistingProductSnapshot(
            external_product_id="P-0001",
            product_name="Sữa tươi ít đường",
            category_normalized="sữa",
            selling_price=None,
            cost_price=Decimal("29000.00"),
            currency="VND",
            reorder_point=None,
            status="ACTIVE",
            on_hand_quantity=0,
            unit=None,
            data_classification="DEMO_SYNTHETIC_DATA",
        )
    }
    repair_res = parse_and_validate_product_csv(
        filename="repair.csv",
        csv_text=csv_text,
        profile=_test_profile(),
        existing_products=existing_demo_missing_price,
    )
    assert repair_res.can_commit is True
    assert repair_res.repaired_products_count == 1
    assert repair_res.classified_rows[0].action == "REPAIR_UPDATE"

    # Real data or conflicting confirmed selling_price MUST stay CONFLICT
    existing_real = {
        "P-0001": ExistingProductSnapshot(
            external_product_id="P-0001",
            product_name="Sữa tươi ít đường",
            category_normalized="sữa",
            selling_price=None,
            cost_price=Decimal("29000.00"),
            currency="VND",
            reorder_point=None,
            status="ACTIVE",
            on_hand_quantity=0,
            unit=None,
            data_classification="REAL_DATA",
        )
    }
    real_res = parse_and_validate_product_csv(
        filename="real_no_repair.csv",
        csv_text=csv_text,
        profile=_test_profile(),
        existing_products=existing_real,
    )
    assert real_res.can_commit is False
    assert real_res.conflict_products_count == 1


def test_parse_inventory_snapshot_csv_valid_invalid_and_duplicates() -> None:
    targets = {
        "P-0001": ExistingInventoryCatalogTarget(
            product_db_id=1,
            external_product_id="P-0001",
            product_name="Sữa tươi ít đường",
            unit="hộp",
        ),
        "P-0002": ExistingInventoryCatalogTarget(
            product_db_id=2,
            external_product_id="P-0002",
            product_name="Trà ô long",
            unit="chai",
        ),
    }
    valid_csv = (
        "snapshot_date,product_id,location,quantity_on_hand,reorder_level,unit,currency\n"
        "2026-11-22,P-0001,Kho trung tâm,45,10,hộp,VND\n"
        "2026-11-22,P-0001,Cửa hàng trung tâm,12,5,hộp,VND\n"
        "2026-11-22,P-0002,Kho trung tâm,0,8,chai,VND\n"
    )
    ok_res = parse_and_validate_inventory_csv(
        filename="inventory_snapshot.csv",
        csv_text=valid_csv,
        profile=_test_profile(),
        catalog_products=targets,
        existing_exact_snapshots={},
        existing_latest_locations={},
    )
    assert ok_res.can_commit is True
    assert ok_res.total_rows == 3
    assert ok_res.valid_rows == 3
    assert ok_res.total_quantity_in_file == 57
    assert ok_res.new_snapshots_count == 3

    # Existing snapshot with identical values -> DUPLICATE_SKIP; changed value -> CONFLICT; older date -> STALE
    existing_snaps = {
        (date_val, "P-0001", "Kho trung tâm"): ExistingSnapshotEntry(
            snapshot_date=date_val,
            quantity_on_hand=45,
            reorder_level=10,
            unit="hộp",
            currency="VND",
        )
        for date_val in [__import__("datetime").date(2026, 11, 22)]
    }
    dup_res = parse_and_validate_inventory_csv(
        filename="inventory_snapshot.csv",
        csv_text=valid_csv,
        profile=_test_profile(),
        catalog_products=targets,
        existing_exact_snapshots=existing_snaps,
        existing_latest_locations={},
    )
    assert dup_res.can_commit is True
    assert dup_res.duplicate_rows_count == 1
    assert dup_res.new_snapshots_count == 2

    invalid_csv = (
        "snapshot_date,product_id,location,quantity_on_hand,reorder_level,unit,currency\n"
        "2026-11-22,P-0001,Kho trung tâm,-5,10,hộp,VND\n"
        "2026-11-22,P-9999,Kho trung tâm,10,5,hộp,VND\n"
        "2026-11-22,P-0001,Cửa hàng trung tâm,10,5,hộp,USD\n"
        "22/11/2026,P-0002,Kho trung tâm,10,5,chai,VND\n"
        "2026-11-22,P-0002,Kho trung tâm,8,5,chai,VND\n"
        "2026-11-22,P-0002,Kho trung tâm,9,5,chai,VND\n"
    )
    bad_res = parse_and_validate_inventory_csv(
        filename="inventory_invalid.csv",
        csv_text=invalid_csv,
        profile=_test_profile(),
        catalog_products=targets,
        existing_exact_snapshots={},
        existing_latest_locations={},
    )
    assert bad_res.can_commit is False
    codes = {e.error_code for e in bad_res.errors}
    assert "NEGATIVE_STOCK" in codes
    assert "UNKNOWN_PRODUCT_ID" in codes
    assert "UNSUPPORTED_CURRENCY" in codes
    assert "INVALID_DATE_FORMAT" in codes
    assert "DUPLICATE_SNAPSHOT_ROW" in codes


def test_parse_product_csv_and_schemas_for_units_parent_category_and_conversion() -> None:
    from pydantic import ValidationError
    from app.modules.products.schemas import (
        CreatePriceListRequest,
        CreateProductRequest,
        UpsertPriceListItemRequest,
    )

    csv_text = (
        "product_id,product_name,category,parent_category,unit,purchase_unit,unit_conversion_factor,selling_price,cost_price,currency\n"
        "P-UNIT-1,Trà đào đóng hộp,Trà giải khát,Đồ uống,lon,thùng,24,18000,12500,VND\n"
    )
    res = parse_and_validate_product_csv(
        filename="catalog_units.csv",
        csv_text=csv_text,
        profile=_test_profile(),
    )
    assert res.can_commit is True
    row = res.classified_rows[0].item
    assert row.parent_category == "Đồ uống"
    assert row.unit == "lon"
    assert row.purchase_unit == "thùng"
    assert row.unit_conversion_factor == Decimal("24.0000")

    bad_csv = (
        "product_id,product_name,category,parent_category,unit,purchase_unit,unit_conversion_factor\n"
        "P-BAD-1,Trùng cha con,Đồ uống,Đồ uống,lon,thùng,0\n"
    )
    bad = parse_and_validate_product_csv(
        filename="bad_units.csv",
        csv_text=bad_csv,
        profile=_test_profile(),
    )
    assert bad.can_commit is False
    err_codes = {e.error_code for e in bad.errors}
    assert "CATEGORY_CYCLE" in err_codes
    assert "INVALID_UNIT_CONVERSION" in err_codes

    with pytest.raises(ValidationError):
        CreateProductRequest(
            external_product_id="P-FLT",
            product_name="Sản phẩm sai hệ số",
            category="Đồ uống",
            unit_conversion_factor=1.5,  # type: ignore[arg-type]
        )

    with pytest.raises(ValidationError):
        CreateProductRequest(
            external_product_id="P-ZERO",
            product_name="Sản phẩm hệ số 0",
            category="Đồ uống",
            unit_conversion_factor="0",
        )

    with pytest.raises(ValidationError):
        CreatePriceListRequest(
            price_list_code="PL_CH",
            price_list_name="Thiếu kênh",
            scope_type="CHANNEL",
        )

    with pytest.raises(ValidationError):
        UpsertPriceListItemRequest(
            product_id="P-1",
            unit_price="10000",
            effective_from=__import__("datetime").date(2026, 12, 10),
            effective_to=__import__("datetime").date(2026, 12, 1),
        )
