"""Give the five Hanoi stores working data for real decisions: suppliers, counter sales, stock that differs by store.

Every change goes through the same services the screens use (supplier terms, counter sales, stock transfers, stock
adjustment documents, lots), so the stock ledger stays reconciled and each step leaves its own document. No balance is
edited by hand. All sales keep the classification of the sales source profile.

Safe to run again: suppliers and terms are skipped when present, sales and lots carry fixed idempotency keys, and the
stock step of a store runs once (its audit entry is the marker).

    python scripts/prepare_decision_scenarios.py --dry-run
    python scripts/prepare_decision_scenarios.py --apply
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
import json
import math
from pathlib import Path
import random
import sys
from typing import Any
import zlib

REPO_ROOT = Path(__file__).resolve().parents[1]
CONTAINER_APP_DIR = Path("/app")
API_ROOT = CONTAINER_APP_DIR if (CONTAINER_APP_DIR / "app").is_dir() else (REPO_ROOT / "services" / "api")
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

from sqlalchemy import func, select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.core.config import Settings, get_settings  # noqa: E402
from app.db.session import session_scope  # noqa: E402
from app.modules.audit.models import CentralAuditEvent  # noqa: E402
from app.modules.audit.writer import record_central_audit_event  # noqa: E402
from app.modules.auth.models import AuthUser  # noqa: E402
from app.modules.auth.schemas import AuthUserPublic, get_permissions_for_role  # noqa: E402
from app.modules.inventory.lot_schemas import CreateOrAssignLotRequest  # noqa: E402
from app.modules.inventory.lot_service import create_or_assign_inventory_lot  # noqa: E402
from app.modules.inventory.models import StockBalance  # noqa: E402
from app.modules.inventory.schemas import (  # noqa: E402
    AdjustmentDocLineInput,
    CreateAdjustmentDocRequest,
    CreateTransferRequest,
    DispatchTransferRequest,
    ReceiveTransferRequest,
    TransferLineInput,
    TransferReceiptLineInput,
)
from app.modules.inventory.service import (  # noqa: E402
    create_adjustment_doc,
    create_transfer,
    dispatch_transfer,
    receive_transfer,
)
from app.modules.organization.models import OrgLocation  # noqa: E402
from app.modules.products.models import Product, ProductCategory  # noqa: E402
from app.modules.purchasing.models import Supplier, SupplierProductTerm  # noqa: E402
from app.modules.purchasing.schemas import CreateSupplierRequest, CreateSupplierTermRequest  # noqa: E402
from app.modules.purchasing.service import create_supplier, create_supplier_term  # noqa: E402
from app.modules.sales.models import OperationalSaleOrder, SalesImportJob, SalesOrder, SalesOrderItem  # noqa: E402
from app.modules.sales.operational_schemas import (  # noqa: E402
    ConfirmOperationalSaleRequest,
    CreateOperationalSaleRequest,
    OperationalSaleLineInput,
)
from app.modules.sales.operational_service import (  # noqa: E402
    confirm_operational_sale,
    create_operational_sale_draft,
)
from app.modules.sales.profiles import resolve_sales_source_profile  # noqa: E402
from app.modules.sales.worker import SalesImportWorker  # noqa: E402

SCENARIO = "KB202612"
SALES_FROM = date(2026, 12, 19)
SALES_TO = date(2026, 12, 24)
STORES = ("HN01", "HN02", "HN03", "HN04", "HN05")
LINES_PER_DOCUMENT = 180

DRINKS = ("Đồ uống", "Bia & Đồ uống tiệc")
NOODLES_AND_SPICES = ("Mì và thực phẩm ăn liền", "Gia vị", "Xốt nấu ăn & Gia vị lẩu")
MILK = ("Sữa và sản phẩm sữa", "Sữa chua, Phô mai & Bánh tươi")
ESSENTIALS = ("Gạo và ngũ cốc đóng gói", "Thực phẩm khô", "Vệ sinh gia đình", "Đồ hộp")


@dataclass(frozen=True)
class SupplierPlan:
    code: str
    name: str
    categories: tuple[str, ...]
    lead_days: int
    payment_days: int


SUPPLIERS = (
    SupplierPlan("NCC-DOUONG", "Nhà cung cấp Đồ uống khu vực Hà Nội", DRINKS, 2, 15),
    SupplierPlan("NCC-MI-GIAVI", "Nhà cung cấp Mì và Gia vị khu vực Hà Nội", NOODLES_AND_SPICES, 3, 15),
    SupplierPlan("NCC-SUA", "Nhà cung cấp Sữa và Hàng mát khu vực Hà Nội", MILK, 2, 7),
    SupplierPlan(
        "NCC-THUCPHAMKHO", "Nhà cung cấp Gạo và Thực phẩm khô khu vực Hà Nội",
        ("Gạo và ngũ cốc đóng gói", "Thực phẩm khô", "Đồ hộp"), 4, 30,
    ),
    SupplierPlan(
        "NCC-BANHKEO-TRA", "Nhà cung cấp Bánh kẹo, Trà và Cà phê khu vực Hà Nội", ("Bánh kẹo", "Trà và cà phê"), 4, 30
    ),
    SupplierPlan("NCC-DONGLANH", "Nhà cung cấp Thực phẩm đông lạnh khu vực Hà Nội", ("Thực phẩm đông lạnh & Chế biến",), 2, 7),
    SupplierPlan(
        "NCC-HOAMYPHAM", "Nhà cung cấp Hóa mỹ phẩm gia đình khu vực Hà Nội", ("Chăm sóc cá nhân", "Vệ sinh gia đình"), 5, 30
    ),
    SupplierPlan(
        "NCC-ME-BE-SUCKHOE", "Nhà cung cấp Mẹ và Bé, Sức khỏe khu vực Hà Nội",
        ("Mẹ và Bé", "Sức khỏe & Thực phẩm bổ sung"), 5, 30,
    ),
    SupplierPlan(
        "NCC-GIADUNG", "Nhà cung cấp Gia dụng và Văn phòng phẩm khu vực Hà Nội",
        ("Đồ gia dụng nhỏ", "Thú cưng & Văn phòng phẩm"), 7, 30,
    ),
)

# Base selling unit -> (unit on the purchase order, units inside it, smallest order)
PACKING: dict[str, tuple[str, int, int]] = {
    "gói": ("thùng", 24, 1),
    "chai": ("thùng", 12, 1),
    "lon": ("thùng", 24, 1),
    "hộp": ("thùng", 12, 1),
    "ly": ("thùng", 24, 1),
    "tô": ("thùng", 12, 1),
    "vỉ": ("thùng", 12, 1),
    "lọ": ("thùng", 12, 1),
    "hũ": ("thùng", 12, 1),
    "tuýp": ("thùng", 12, 1),
    "túi": ("kiện", 12, 1),
    "bao": ("kiện", 5, 1),
    "lốc": ("thùng", 6, 1),
}
DEFAULT_PACKING = (None, 1, 5)  # combos, cases and single items are ordered by the unit itself, five at a time


@dataclass(frozen=True)
class Need:
    """Some products of one store that should end up in the same situation.

    kind: MOVE (low here, plenty in the central warehouse) · BUY (low everywhere) · SURGE (selling fast, stock fine) ·
    AGEING (lots close to their date) · THIN (sold with a counter discount that eats the margin) · EXCESS (left as is)
    """

    kind: str
    categories: tuple[str, ...]
    count: int


NEEDS: dict[str, tuple[Need, ...]] = {
    "HN01": (Need("BUY", NOODLES_AND_SPICES, 4), Need("MOVE", NOODLES_AND_SPICES, 4), Need("SURGE", DRINKS, 1), Need("EXCESS", (), 2)),
    "HN02": (Need("SURGE", DRINKS, 4), Need("BUY", DRINKS, 2), Need("MOVE", DRINKS, 2), Need("EXCESS", (), 2)),
    "HN03": (
        Need("AGEING", MILK, 5), Need("MOVE", ("Thực phẩm đông lạnh & Chế biến",), 2),
        Need("BUY", ("Trà và cà phê",), 1), Need("EXCESS", (), 2),
    ),
    "HN04": (
        Need("THIN", ("Chăm sóc cá nhân", "Vệ sinh gia đình", "Bánh kẹo"), 4), Need("MOVE", ("Gia vị",), 2),
        Need("SURGE", DRINKS, 1), Need("EXCESS", (), 2),
    ),
    "HN05": (
        Need("MOVE", ESSENTIALS, 5), Need("BUY", ("Bánh kẹo",), 1), Need("AGEING", ("Sữa chua, Phô mai & Bánh tươi",), 1),
        Need("EXCESS", (), 2),
    ),
}
ORDERS_PER_DAY = {"HN01": 7, "HN02": 11, "HN03": 6, "HN04": 8, "HN05": 8}
DAILY_UNITS = {"MOVE": (3, 7), "BUY": (4, 8), "SURGE": (5, 10), "THIN": (1, 3), "AGEING": (0, 2)}
# Days of sales left on the shelf once the stock step is done
SHELF_DAYS = {"MOVE": (1.1, 2.6), "BUY": (0.8, 2.8), "SURGE": (19.0, 23.0)}
THIN_DISCOUNTS = (27, 25, 22, 20)
LOT_DAYS_LEFT = ((5, 0.55), (12, 0.3))
AGEING_STOCK = (54, 60, 48, 66, 42)


@dataclass
class Item:
    row_id: int
    external_id: str
    name: str
    category: str
    unit: str
    price: Decimal
    cost: Decimal | None
    reorder_point: int


@dataclass
class Picked:
    kind: str
    item: Item
    order: int  # position inside its need, so neighbours differ


@dataclass
class Plan:
    items: dict[int, Item]
    stores: dict[str, OrgLocation]
    warehouse: OrgLocation
    picked: dict[str, list[Picked]] = field(default_factory=dict)


def _seed(*parts: object) -> random.Random:
    return random.Random(zlib.crc32("|".join(map(str, parts)).encode("utf-8")))


def _chunks(rows: Sequence[Any], size: int) -> Iterator[tuple[int, Sequence[Any]]]:
    for start in range(0, len(rows), size):
        yield start // size + 1, rows[start : start + size]


def _say(text: str) -> None:
    print(text, flush=True)


def _admin(session: Session) -> AuthUserPublic:
    user = session.scalar(
        select(AuthUser).where(AuthUser.is_admin.is_(True), AuthUser.is_active.is_(True)).order_by(AuthUser.id).limit(1)
    )
    if user is None:
        raise SystemExit("Chưa có tài khoản quản trị đang hoạt động để đứng tên chứng từ.")
    return AuthUserPublic(
        id=int(user.id),
        username=user.username,
        display_name=user.display_name,
        role="admin",
        is_admin=True,
        is_active=True,
        must_change_password=False,
        location_access_mode="ALL_LOCATIONS",
        permissions=get_permissions_for_role("admin"),
    )


def load_plan(session: Session, *, ns: str) -> Plan:
    locations = list(session.scalars(select(OrgLocation).where(OrgLocation.source_namespace == ns, OrgLocation.status == "ACTIVE")))
    stores = {loc.location_code: loc for loc in locations if loc.location_code in STORES}
    missing = [code for code in STORES if code not in stores]
    warehouse = next((loc for loc in locations if loc.location_type == "WAREHOUSE"), None)
    if missing or warehouse is None:
        raise SystemExit(f"Thiếu cơ sở {', '.join(missing) or 'Kho trung tâm'}. Hãy chạy setup_hanoi_stores.py trước.")
    items = {
        int(row.id): Item(
            int(row.id), row.external_product_id, row.product_name, row.category, (row.unit or "đơn vị").strip(),
            Decimal(row.selling_price or 0), Decimal(row.cost_price) if row.cost_price is not None else None,
            int(row.reorder_point or 0),
        )
        for row in session.execute(
            select(
                Product.id, Product.external_product_id, Product.product_name, Product.unit, Product.selling_price,
                Product.cost_price, Product.reorder_point, ProductCategory.name.label("category"),
            )
            .join(ProductCategory, ProductCategory.id == Product.category_id)
            .where(Product.source_namespace == ns, Product.status == "ACTIVE")
        )
    }
    plan = Plan(items=items, stores=stores, warehouse=warehouse)
    _pick_items(session, plan, ns=ns)
    return plan


def _units_sold(session: Session, *, ns: str, first: date, last: date) -> dict[tuple[int | None, str], int]:
    """{(store row id, external product id): units}; the key with None adds up every store."""
    sold: dict[tuple[int | None, str], int] = defaultdict(int)
    for location_id, product_id, units in session.execute(
        select(SalesOrder.location_id, SalesOrderItem.product_id, func.sum(SalesOrderItem.quantity))
        .join(SalesOrderItem, SalesOrderItem.order_id == SalesOrder.id)
        .where(SalesOrder.source_namespace == ns, SalesOrder.order_date.between(first, last))
        .group_by(SalesOrder.location_id, SalesOrderItem.product_id)
    ):
        sold[(int(location_id) if location_id else 0, str(product_id))] += int(units)
        sold[(None, str(product_id))] += int(units)
    return sold


def _pick_items(session: Session, plan: Plan, *, ns: str) -> None:
    """Best sellers of each store before the scenario week, so a second run picks the same ones."""
    before = SALES_FROM - timedelta(days=1)
    sold = _units_sold(session, ns=ns, first=before - timedelta(days=59), last=before)
    taken: set[int] = set()
    for code in STORES:
        store_id = int(plan.stores[code].id)
        chosen: list[Picked] = []
        for need in NEEDS[code]:
            if need.kind == "EXCESS":
                candidates = [i for i in plan.items.values() if 250_000 <= i.price <= 900_000]
                candidates.sort(key=lambda i: (-sold[(store_id, i.external_id)] if sold[(store_id, i.external_id)] <= 3 else 1, i.external_id))
                candidates = [i for i in candidates if 1 <= sold[(store_id, i.external_id)] <= 3]
            else:
                candidates = [
                    i for i in plan.items.values()
                    if i.category in need.categories and Decimal(8_000) <= i.price <= Decimal(260_000) and i.cost
                ]
                candidates.sort(
                    key=lambda i: (
                        -(sold[(store_id, i.external_id)] * 3 + sold[(None, i.external_id)]), i.price, i.external_id
                    )
                )
            # One product per brand line reads better than four sizes of the same thing
            names: set[str] = {" ".join(p.item.name.split()[:4]).casefold() for p in chosen}
            count = 0
            for item in candidates:
                stem = " ".join(item.name.split()[:4]).casefold()
                if item.row_id in taken or stem in names:
                    continue
                names.add(stem)
                taken.add(item.row_id)
                chosen.append(Picked(need.kind, item, count))
                count += 1
                if count == need.count:
                    break
        plan.picked[code] = chosen


# --------------------------------------------------------------------------------------------------- 1. suppliers


def ensure_suppliers(settings: Settings, admin: AuthUserPublic, plan: Plan, *, ns: str, apply: bool) -> dict[str, int]:
    with session_scope(settings) as session:
        existing = {
            s.supplier_code: s.public_id for s in session.scalars(select(Supplier).where(Supplier.source_namespace == ns))
        }
        covered = {
            int(pid)
            for pid in session.scalars(
                select(SupplierProductTerm.product_id).where(
                    SupplierProductTerm.source_namespace == ns, SupplierProductTerm.is_active.is_(True)
                )
            )
        }
        by_category = {category: supplier for supplier in SUPPLIERS for category in supplier.categories}
        todo = [i for i in plan.items.values() if i.row_id not in covered and i.cost and i.category in by_category]
        result = {"suppliers_new": sum(1 for s in SUPPLIERS if s.code not in existing), "terms_new": len(todo)}
        if not apply:
            return result
        for supplier in SUPPLIERS:
            if supplier.code not in existing:
                created = create_supplier(
                    session,
                    settings=settings,
                    current_user=admin,
                    payload=CreateSupplierRequest(
                        supplier_code=supplier.code,
                        supplier_name=supplier.name,
                        default_lead_time_days=supplier.lead_days,
                        payment_terms_days=supplier.payment_days,
                        payment_terms_note=f"Thanh toán trong {supplier.payment_days} ngày sau khi nhận hàng",
                    ),
                )
                existing[supplier.code] = created.supplier_id
        for done, item in enumerate(todo, start=1):
            supplier = by_category[item.category]
            purchase_unit, factor, smallest = PACKING.get(item.unit.casefold(), DEFAULT_PACKING)
            assert item.cost is not None
            create_supplier_term(
                session,
                settings=settings,
                current_user=admin,
                payload=CreateSupplierTermRequest(
                    supplier_id=existing[supplier.code],
                    product_id=item.external_id,
                    purchase_unit=purchase_unit or item.unit,
                    base_stock_unit=item.unit,
                    unit_conversion_factor=factor,
                    contract_unit_price=item.cost * factor,
                    lead_time_days=supplier.lead_days,
                    moq_purchase_units=smallest,
                    order_multiple_purchase_units=1,
                    is_preferred=True,
                ),
            )
            if done % 1000 == 0:
                _say(f"   {done}/{len(todo)} điều kiện mua hàng")
        return result


# ------------------------------------------------------------------------------------------------ 2. counter sales


def _day_lines(session: Session, plan: Plan, code: str, day: date, usual: list[Item]) -> list[OperationalSaleLineInput]:
    rng = _seed(SCENARIO, code, day)
    lines: list[OperationalSaleLineInput] = []
    for picked in plan.picked[code]:
        if picked.kind not in DAILY_UNITS:
            continue
        low, high = DAILY_UNITS[picked.kind]
        units = rng.randint(low, high)
        # Dearer goods sell in smaller numbers
        units = max(min(units, 1), round(units * min(1.0, 60_000 / float(picked.item.price)))) if units else 0
        while units > 0:
            part = min(units, rng.randint(1, 3))
            discount = THIN_DISCOUNTS[picked.order % len(THIN_DISCOUNTS)] if picked.kind == "THIN" else 0
            lines.append(
                OperationalSaleLineInput(
                    product_id=picked.item.external_id,
                    quantity_sold=part,
                    line_discount_type="PERCENT" if discount else "NONE",
                    line_discount_value=Decimal(discount),
                )
            )
            units -= part
    for _ in range(ORDERS_PER_DAY[code] * 2):
        lines.append(OperationalSaleLineInput(product_id=rng.choice(usual).external_id, quantity_sold=rng.choice((1, 1, 1, 2))))
    rng.shuffle(lines)
    return lines


def _split_orders(lines: list[OperationalSaleLineInput], count: int) -> list[list[OperationalSaleLineInput]]:
    """Deal lines out over the day's orders; one product appears at most once per order."""
    orders: list[list[OperationalSaleLineInput]] = [[] for _ in range(count)]
    for line in lines:
        for order in sorted(orders, key=len):
            if all(line.product_id != other.product_id for other in order):
                order.append(line)
                break
    return [order for order in orders if order]


def record_counter_sales(settings: Settings, admin: AuthUserPublic, plan: Plan, *, ns: str, apply: bool) -> dict[str, Any]:
    prices = {item.external_id: item.price for item in plan.items.values()}
    by_external = {item.external_id: item for item in plan.items.values()}
    report: dict[str, Any] = {"orders_new": 0, "orders_present": 0, "value_vnd": 0, "by_store": {}}
    with session_scope(settings) as session:
        before = SALES_FROM - timedelta(days=1)
        sold = _units_sold(session, ns=ns, first=before - timedelta(days=59), last=before)
        picked_anywhere = {p.item.external_id for picks in plan.picked.values() for p in picks}
        usual: dict[str, list[Item]] = {}
        for code in STORES:
            store_id = int(plan.stores[code].id)
            ranked = sorted(
                ((units, ext) for (loc, ext), units in sold.items() if loc == store_id and ext in by_external and ext not in picked_anywhere),
                key=lambda pair: (-pair[0], pair[1]),
            )
            usual[code] = [by_external[ext] for _, ext in ranked[:120] if prices[ext] <= Decimal(450_000)]
            if not usual[code]:
                raise SystemExit(f"{code} chưa có lịch sử bán trong 60 ngày trước {SALES_FROM:%d/%m/%Y}; không dựng đơn bán từ dữ liệu này.")
        present = set(
            session.scalars(
                select(OperationalSaleOrder.confirm_idempotency_key).where(
                    OperationalSaleOrder.source_namespace == ns,
                    OperationalSaleOrder.confirm_idempotency_key.startswith(f"{SCENARIO}:sale:", autoescape=True),
                )
            )
        )
        day = SALES_FROM
        while day <= SALES_TO:
            for code in STORES:
                lines = _day_lines(session, plan, code, day, usual[code])
                for number, order_lines in enumerate(_split_orders(lines, ORDERS_PER_DAY[code]), start=1):
                    key = f"{SCENARIO}:sale:{code}:{day:%m%d}:{number}"
                    value = sum(
                        prices[line.product_id] * line.quantity_sold * (100 - line.line_discount_value) / 100
                        for line in order_lines
                    )
                    report["value_vnd"] += int(value)
                    report["by_store"][code] = report["by_store"].get(code, 0) + int(value)
                    if key in present:
                        report["orders_present"] += 1
                        continue
                    report["orders_new"] += 1
                    if not apply:
                        continue
                    draft = create_operational_sale_draft(
                        session,
                        settings=settings,
                        current_user=admin,
                        payload=CreateOperationalSaleRequest(
                            location_id=plan.stores[code].public_id,
                            sale_date=day,
                            payment_method=_seed(key).choice(("CASH_MANUAL", "BANK_TRANSFER_MANUAL", "CARD_POS_MANUAL")),
                            lines=order_lines,
                            idempotency_key=f"{key}:draft",
                        ),
                    )
                    confirm_operational_sale(
                        session,
                        settings=settings,
                        current_user=admin,
                        sale_id=draft.sale_id,
                        payload=ConfirmOperationalSaleRequest(
                            idempotency_key=key,
                            backdate_reason="Bổ sung đơn bán tại quầy của tuần 19–24/12 vào sổ",
                        ),
                    )
            if apply:
                _say(f"   xong ngày {day:%d/%m}")
            day += timedelta(days=1)
    return report


# ------------------------------------------------------------------------------------- 3. stock that fits each store


def _stock_marker(session: Session, *, ns: str, code: str) -> bool:
    return bool(
        session.scalar(
            select(func.count(CentralAuditEvent.id)).where(
                CentralAuditEvent.source_namespace == ns,
                CentralAuditEvent.target_type == "STOCK_SCENARIO",
                CentralAuditEvent.target_id == f"{SCENARIO}:{code}",
            )
        )
    )


def _targets(session: Session, plan: Plan, *, ns: str, code: str, balances: dict[int, StockBalance]) -> dict[int, int]:
    """Units each product should have on this store's shelf."""
    store_id = int(plan.stores[code].id)
    week = _units_sold(session, ns=ns, first=SALES_TO - timedelta(days=6), last=SALES_TO)
    month = _units_sold(session, ns=ns, first=SALES_TO - timedelta(days=29), last=SALES_TO)
    here = {p.item.row_id: p for p in plan.picked[code]}
    short_everywhere = {p.item.row_id for picks in plan.picked.values() for p in picks if p.kind == "BUY"}
    targets: dict[int, int] = {}
    for row_id, balance in balances.items():
        item = plan.items.get(row_id)
        if item is None:
            continue
        floor = max(int(balance.reorder_level or 0), item.reorder_point)
        monthly_rate = month[(store_id, item.external_id)] / 30
        rng = _seed(SCENARIO, "stock", code, item.external_id)
        picked = here.get(row_id)
        if picked is None:
            if row_id in short_everywhere:
                # No spare units here either, or the board would move them instead of buying
                targets[row_id] = max(floor, math.ceil(monthly_rate * 14))
            else:
                targets[row_id] = floor + rng.randint(2, 9) + math.ceil(monthly_rate * 25)
        elif picked.kind == "EXCESS":
            continue
        elif picked.kind == "AGEING":
            targets[row_id] = AGEING_STOCK[picked.order % len(AGEING_STOCK)]
        elif picked.kind == "THIN":
            targets[row_id] = floor + 6 + math.ceil(monthly_rate * 20)
        else:
            low, high = SHELF_DAYS[picked.kind]
            daily = max(week[(store_id, item.external_id)] / 7, 0.5)
            targets[row_id] = max(1, round(daily * rng.uniform(low, high)))
    return targets


def fit_stock(settings: Settings, admin: AuthUserPublic, plan: Plan, *, ns: str, apply: bool) -> dict[str, Any]:
    """Send surplus back to the central warehouse; goods meant to be bought are counted down to the reserve level."""
    report: dict[str, Any] = {"transfers": 0, "units_returned": 0, "adjustments": 0, "units_adjusted": 0, "skipped": []}
    short_everywhere = {p.item.row_id for picks in plan.picked.values() for p in picks if p.kind == "BUY"}
    reason = "Hiệu chỉnh tồn mở đầu cho khớp sức bán của từng cơ sở"

    def adjust(session: Session, place: OrgLocation, code: str, lines: list[tuple[int, int]]) -> None:
        for part, chunk in _chunks(lines, LINES_PER_DOCUMENT):
            report["adjustments"] += 1
            report["units_adjusted"] += sum(delta for _, delta in chunk)
            if apply:
                create_adjustment_doc(
                    session,
                    settings=settings,
                    current_user=admin,
                    payload=CreateAdjustmentDocRequest(
                        location_id=place.public_id,
                        doc_type="DISCREPANCY_ADJUSTMENT",
                        reason=reason,
                        idempotency_key=f"{SCENARIO}:adj:{code}:{part}",
                        lines=[
                            AdjustmentDocLineInput(product_id=plan.items[row_id].external_id, quantity_delta=delta)
                            for row_id, delta in chunk
                        ],
                    ),
                )

    def mark(session: Session, place: OrgLocation, code: str, summary: str) -> None:
        record_central_audit_event(
            session,
            source_namespace=ns,
            event_domain="OPERATIONS",
            event_action="STOCK_REBALANCED",
            summary_vi=summary,
            actor_user_id=admin.id,
            actor_username=admin.username,
            actor_role=admin.role,
            location_id=int(place.id),
            target_type="STOCK_SCENARIO",
            target_id=f"{SCENARIO}:{code}",
        )
        session.commit()

    def balances_of(session: Session, place: OrgLocation) -> dict[int, StockBalance]:
        return {
            int(b.product_id): b
            for b in session.scalars(
                select(StockBalance).where(StockBalance.source_namespace == ns, StockBalance.location_id == place.id)
            )
        }

    for code in STORES:
        place = plan.stores[code]
        with session_scope(settings) as session:
            if _stock_marker(session, ns=ns, code=code):
                report["skipped"].append(code)
                continue
            balances = balances_of(session, place)
            back: list[tuple[int, int]] = []
            down: list[tuple[int, int]] = []
            for row_id, target in _targets(session, plan, ns=ns, code=code, balances=balances).items():
                balance = balances[row_id]
                spare = int(balance.on_hand_quantity) - int(balance.reserved_quantity) - target
                if spare > 0:
                    (down if row_id in short_everywhere else back).append((row_id, spare))
            session.expunge_all()
            for part, chunk in _chunks(back, LINES_PER_DOCUMENT):
                report["transfers"] += 1
                report["units_returned"] += sum(units for _, units in chunk)
                if not apply:
                    continue
                key = f"{SCENARIO}:back:{code}:{part}"
                transfer = create_transfer(
                    session,
                    settings=settings,
                    current_user=admin,
                    payload=CreateTransferRequest(
                        source_location_id=place.public_id,
                        destination_location_id=plan.warehouse.public_id,
                        note=f"Chuyển hàng dư về Kho trung tâm để điều phối lại (đợt {part})",
                        lines=[
                            TransferLineInput(product_id=plan.items[row_id].external_id, requested_qty=units)
                            for row_id, units in chunk
                        ],
                    ),
                )
                dispatch_transfer(
                    session, settings=settings, current_user=admin, transfer_id=transfer.transfer_id,
                    payload=DispatchTransferRequest(idempotency_key=f"{key}:out"),
                )
                receive_transfer(
                    session, settings=settings, current_user=admin, transfer_id=transfer.transfer_id,
                    payload=ReceiveTransferRequest(
                        idempotency_key=f"{key}:in",
                        lines=[
                            TransferReceiptLineInput(product_id=plan.items[row_id].external_id, received_qty=units)
                            for row_id, units in chunk
                        ],
                    ),
                )
                if part % 5 == 0:
                    _say(f"   {code}: {part} phiếu chuyển về Kho trung tâm")
            adjust(session, place, code, [(row_id, -units) for row_id, units in down])
            if apply:
                mark(session, place, code, f"Phân bổ lại tồn kho {place.location_name} theo sức bán thực tế.")
                _say(f"   xong {code}")

    with session_scope(settings) as session:
        if _stock_marker(session, ns=ns, code="KHO"):
            report["skipped"].append("KHO")
        else:
            balances = balances_of(session, plan.warehouse)
            down = []
            for row_id in sorted(short_everywhere):
                balance = balances.get(row_id)
                if balance is None:
                    continue
                reserve = max(int(balance.reorder_level or 0), plan.items[row_id].reorder_point)
                spare = int(balance.on_hand_quantity) - int(balance.reserved_quantity) - reserve
                if spare > 0:
                    down.append((row_id, -spare))
            session.expunge_all()
            adjust(session, plan.warehouse, "KHO", down)
            if apply:
                mark(session, plan.warehouse, "KHO", "Hiệu chỉnh tồn dự trữ của Kho trung tâm theo mức tối thiểu.")
    return report


# ------------------------------------------------------------------------------------------------------- 4. lots


def record_lots(settings: Settings, admin: AuthUserPublic, plan: Plan, *, ns: str, apply: bool) -> int:
    """Dates of the milk and fresh goods that are close to their last day."""
    count = 0
    with session_scope(settings) as session:
        for code in STORES:
            for picked in plan.picked[code]:
                if picked.kind != "AGEING":
                    continue
                on_hand = AGEING_STOCK[picked.order % len(AGEING_STOCK)]
                for number, (days_left, share) in enumerate(LOT_DAYS_LEFT, start=1):
                    count += 1
                    if not apply:
                        continue
                    last_day = SALES_TO + timedelta(days=days_left + picked.order * 3)
                    create_or_assign_inventory_lot(
                        session,
                        settings=settings,
                        current_user=admin,
                        payload=CreateOrAssignLotRequest(
                            location_id=plan.stores[code].public_id,
                            product_id=picked.item.external_id,
                            lot_code=f"{code}-{last_day:%d%m%y}-{picked.order + 1}{number}",
                            quantity=max(1, int(on_hand * share)),
                            manufactured_date=last_day - timedelta(days=45),
                            expiry_date=last_day,
                            received_date=last_day - timedelta(days=38),
                            note="Hạn dùng ghi theo bao bì",
                            idempotency_key=f"{SCENARIO}:lot:{code}:{picked.item.external_id}:{number}"[:80],
                        ),
                    )
    return count


# ---------------------------------------------------------------------------------------------------- 5. publish


def publish(settings: Settings) -> int:
    """Rebuild the published figures; most queued jobs find their change already published and stop at once."""
    worker = SalesImportWorker(lambda: settings)
    done = 0
    while worker.run_once(settings):
        done += 1
    with session_scope(settings) as session:
        waiting = session.scalar(
            select(func.count(SalesImportJob.id)).where(SalesImportJob.status.in_(("QUEUED", "RUNNING")))
        )
    if waiting:
        _say(f"   còn {waiting} việc cập nhật số liệu do tiến trình máy chủ đang giữ")
    return done


def _describe(plan: Plan) -> Iterable[str]:
    for code in STORES:
        yield f"{code} {plan.stores[code].location_name}"
        for picked in plan.picked[code]:
            yield f"   {picked.kind:<7} {picked.item.name} · {picked.item.unit} · {int(picked.item.price):,} ₫"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true", help="Chỉ in kế hoạch, không ghi gì.")
    mode.add_argument("--apply", action="store_true", help="Ghi chứng từ.")
    parser.add_argument("--no-publish", action="store_true", help="Để tiến trình API tự cập nhật số liệu phân tích.")
    args = parser.parse_args()

    settings = get_settings()
    ns = resolve_sales_source_profile(settings, None).source_namespace
    with session_scope(settings) as session:
        admin = _admin(session)
        plan = load_plan(session, ns=ns)
        session.expunge_all()
    for line in _describe(plan):
        _say(line)
    report: dict[str, Any] = {"mode": "apply" if args.apply else "dry-run", "source_namespace": ns}
    _say("1. Nhà cung cấp và điều kiện mua hàng")
    report["purchasing"] = ensure_suppliers(settings, admin, plan, ns=ns, apply=args.apply)
    _say("2. Đơn bán tại quầy")
    report["sales"] = record_counter_sales(settings, admin, plan, ns=ns, apply=args.apply)
    _say("3. Tồn kho từng cơ sở")
    report["stock"] = fit_stock(settings, admin, plan, ns=ns, apply=args.apply)
    _say("4. Hạn dùng")
    report["lots"] = record_lots(settings, admin, plan, ns=ns, apply=args.apply)
    if args.apply and not args.no_publish:
        _say("5. Cập nhật số liệu phân tích")
        report["publish_jobs"] = publish(settings)
    _say(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
