"""Declaring the cost of many products from one Excel file: the file to fill in, and reading it back.

Nothing is written here. Reading the file yields ordinary cost declarations with exact quantities, which the browser
sends in parts; every part is checked again when it is booked, so a file never holds the stock of the whole shop.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
import io
import re
import secrets
from xml.etree.ElementTree import ParseError

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.business_time import vietnam_date
from app.core.config import Settings
from app.core.errors import FinanceNotFoundError, InvalidFinanceOperationError
from app.modules.analytics.xlsx_styles import create_workbook, safe_excel_text
from app.modules.auth.schemas import AuthUserPublic
from app.modules.finance.cost_declarations import _may_see, _open
from app.modules.finance.schemas import (
    CostDeclarationFilePreviewRequest,
    CostDeclarationFilePreviewResponse,
    CostDeclarationFileRow,
    CostDeclarationLineInput,
    CreateCostDeclarationRequest,
    _clean_text,
)
from app.modules.inventory.lot_service import _parse_flexible_date
from app.modules.inventory.models import StockBalance
from app.modules.organization.access import assert_location_id_permitted
from app.modules.organization.models import OrgLocation
from app.modules.products.models import Product
from app.modules.products.schemas import format_decimal_amount
from app.modules.sales.xlsx_parser import MAX_XLSX_DATA_ROWS, decode_base64_xlsx, parse_xlsx_workbook

CODE, NAME, UNIT = "Mã sản phẩm", "Tên sản phẩm", "Đơn vị"
PLACE, LEFT, QUANTITY = "Cửa hàng hoặc kho", "Đang tồn chưa có giá vốn", "Số lượng khai"
COST, EVIDENCE, EVIDENCE_DATE = "Giá vốn mỗi đơn vị", "Số chứng từ", "Ngày chứng từ"
_COLUMNS = {CODE: 15, NAME: 44, UNIT: 10, PLACE: 28, LEFT: 16, QUANTITY: 14, COST: 18, EVIDENCE: 22, EVIDENCE_DATE: 15}
_TO_FILL = (QUANTITY, COST, EVIDENCE, EVIDENCE_DATE)
_REQUIRED = (CODE, COST, EVIDENCE, EVIDENCE_DATE)
_GUIDE = (
    "Điền giá vốn, số chứng từ và ngày chứng từ cho mặt hàng có hóa đơn hoặc phiếu nhập.",
    "Để trống giá vốn nếu chưa có chứng từ; dòng đó được bỏ qua.",
    "Cột Cửa hàng hoặc kho để trống nghĩa là mọi nơi còn hàng chưa có giá vốn. Ghi tên một nơi nếu chứng từ chỉ thuộc nơi đó.",
    "Cột Số lượng khai để trống nghĩa là toàn bộ số chưa có giá vốn. Nhập số lượng thì phải ghi rõ cửa hàng hoặc kho.",
    "Hai chứng từ khác giá cho cùng một mặt hàng: chép thành hai dòng, mỗi dòng ghi cửa hàng và số lượng riêng.",
    "Không đổi tên các cột. Mỗi tệp tối đa 10.000 dòng.",
)
_SHOWN = 100
_SAMPLE = 10
_MAX_COST = Decimal("1000000000")
# A price has at most two decimals, so three digits after a separator are always thousands: 12.500 is 12500, not 12,5.
_PRICE_VI = re.compile(r"(\d+|\d{1,3}(?:\.\d{3})+)(?:,(\d{1,2}))?")
_PRICE_EN = re.compile(r"(\d+|\d{1,3}(?:,\d{3})+)(?:\.(\d{1,2}))?")


def build_cost_declaration_template(
    session: Session, *, settings: Settings, current_user: AuthUserPublic, location_id: str | None
) -> bytes:
    """One row per product that still has goods without a cost, at one location or at all of the reader's locations."""
    ns, scope = _open(session, settings, current_user)
    left = func.sum(StockBalance.on_hand_quantity - StockBalance.verified_costed_quantity)
    query = (
        select(Product.product_code, Product.product_name, Product.unit, left)
        .join(StockBalance, StockBalance.product_id == Product.id)
        .where(
            StockBalance.source_namespace == ns,
            StockBalance.on_hand_quantity > StockBalance.verified_costed_quantity,
        )
        .group_by(Product.id)
        .order_by(Product.product_code)
        .limit(MAX_XLSX_DATA_ROWS)  # products filled in drop out, so the next download starts with the rest
    )
    place = ""
    if location_id:
        assert_location_id_permitted(scope, location_id)
        location = session.scalar(
            select(OrgLocation).where(OrgLocation.source_namespace == ns, OrgLocation.public_id == location_id)
        )
        if location is None:
            raise FinanceNotFoundError("Không tìm thấy cửa hàng hoặc kho đã chọn.")
        query, place = query.where(StockBalance.location_id == location.id), location.location_name
    elif scope.enforced and not scope.has_all_access:
        query = query.where(StockBalance.location_id.in_(scope.allowed_location_ids))
    rows = session.execute(query).all()
    if not rows:
        raise InvalidFinanceOperationError("Toàn bộ hàng đang tồn ở nơi đã chọn đã có giá vốn.")

    out = io.BytesIO()
    book = create_workbook(out, title="Khai giá vốn hàng đang tồn", subject="Khai giá vốn")
    sheet = book.add_worksheet("Khai giá vốn")
    head = book.add_format({"bold": True, "font_color": "#FFFFFF", "bg_color": "#102A43", "text_wrap": True, "valign": "vcenter"})
    fill_head = book.add_format({"bold": True, "font_color": "#FFFFFF", "bg_color": "#2457D6", "text_wrap": True, "valign": "vcenter"})
    number, text = book.add_format({"num_format": "#,##0"}), book.add_format({"num_format": "@"})
    money, day = book.add_format({"num_format": "#,##0.##"}), book.add_format({"num_format": "dd/mm/yyyy"})
    formats = {LEFT: number, QUANTITY: number, COST: money, EVIDENCE: text, EVIDENCE_DATE: day}
    for col, (title, width) in enumerate(_COLUMNS.items()):
        sheet.set_column(col, col, width, formats.get(title))
        sheet.write_string(0, col, title, fill_head if title in _TO_FILL else head)
    sheet.set_row(0, 32)
    sheet.freeze_panes(1, 2)
    for i, (code, name, unit, quantity) in enumerate(rows, start=1):
        for col, value in enumerate((code, name, unit or "", place)):
            sheet.write_string(i, col, safe_excel_text(value))
        sheet.write_number(i, 4, int(quantity), number)
    sheet.autofilter(0, 0, len(rows), len(_COLUMNS) - 1)
    guide = book.add_worksheet("Hướng dẫn")
    guide.set_column(0, 0, 110, book.add_format({"text_wrap": True}))
    for i, line in enumerate(_GUIDE):
        guide.write_string(i, 0, line)
    book.close()
    return out.getvalue()


@dataclass
class _Stock:
    """What the file may still declare; each row takes its goods from here, so rows cannot claim the same unit."""

    left: dict[int, dict[int, int]] = field(default_factory=lambda: defaultdict(dict))  # product -> location -> units
    taken_by: dict[tuple[int, int], int] = field(default_factory=dict)  # (product, location) -> row number


def preview_cost_declaration_file(
    session: Session, *, settings: Settings, current_user: AuthUserPublic, payload: CostDeclarationFilePreviewRequest
) -> CostDeclarationFilePreviewResponse:
    ns, scope = _open(session, settings, current_user)
    try:
        # A formula counts as the value Excel saved for it; the server never computes one.
        sheet = parse_xlsx_workbook(
            filename=payload.filename,
            raw_bytes=decode_base64_xlsx(payload.file_content_base64),
            formula_policy="CACHED_VALUE_ONLY",
            date_header_names=frozenset({EVIDENCE_DATE}),
        )
    except ParseError as exc:
        raise InvalidFinanceOperationError("Tệp Excel bị hỏng. Hãy lưu lại tệp rồi thử lại.") from exc
    at = {_plain(title): i for i, title in reversed(list(enumerate(sheet.headers)))}
    missing = [title for title in _REQUIRED if _plain(title) not in at]
    if missing:
        raise InvalidFinanceOperationError(f"Tệp thiếu cột: {', '.join(missing)}. Hãy dùng tệp mẫu của phần mềm.")

    locations = {
        loc.id: loc for loc in session.scalars(select(OrgLocation).where(OrgLocation.source_namespace == ns)) if _may_see(scope, loc.id)
    }
    by_place: dict[str, set[int]] = defaultdict(set)
    for loc in locations.values():
        by_place[_plain(loc.location_name)].add(loc.id)
        by_place[_plain(loc.location_code)].add(loc.id)
    products = {
        str(p.product_code).upper(): p
        for p in session.execute(
            select(
                Product.id, Product.public_id, Product.product_code, Product.product_name, Product.unit, Product.selling_price
            ).where(Product.source_namespace == ns)
        )
    }
    stock = _Stock()
    for product_id, place_id, units in session.execute(
        select(
            StockBalance.product_id,
            StockBalance.location_id,
            StockBalance.on_hand_quantity - StockBalance.verified_costed_quantity,
        )
        .where(
            StockBalance.source_namespace == ns,
            StockBalance.location_id.in_(locations),
            StockBalance.on_hand_quantity > StockBalance.verified_costed_quantity,
        )
        .order_by(StockBalance.location_id)
    ):
        stock.left[product_id][place_id] = int(units)

    today = vietnam_date(datetime.now(timezone.utc))
    source = " ".join(sheet.sanitized_filename.split())[:60]
    file_key = f"tep-{secrets.token_hex(12)}"
    unpriced = costed = units_total = 0
    value_total = Decimal(0)
    errors: list[CostDeclarationFileRow] = []
    above: list[CostDeclarationFileRow] = []
    sample: list[CostDeclarationFileRow] = []
    entries: list[CreateCostDeclarationRequest] = []
    for row_number, cells in zip(sheet.row_numbers, sheet.rows, strict=True):

        def cell(title: str) -> str:
            i = at.get(_plain(title))
            return cells[i].strip() if i is not None else ""

        if not cell(COST):
            unpriced += 1
            continue
        shown = CostDeclarationFileRow(row_number=row_number, product_code=cell(CODE)[:40], product_name=cell(NAME)[:200])
        try:
            cost = _price(cell(COST))
            product = products.get(cell(CODE).upper())
            if product is None:
                raise ValueError("Không tìm thấy mã sản phẩm này.")
            shown.product_name = product.product_name
            evidence_date, wrong_date = _parse_flexible_date(cell(EVIDENCE_DATE))
            if wrong_date:
                raise ValueError("Ngày chứng từ không đúng. Hãy nhập ngày/tháng/năm.")
            if evidence_date is None:
                raise ValueError("Thiếu ngày chứng từ.")
            if evidence_date > today:
                raise ValueError("Ngày chứng từ không được sau hôm nay.")
            evidence = _clean_text(cell(EVIDENCE), field_label=EVIDENCE, min_len=3, max_len=120)
            # Last, so that a row with a mistake never uses up goods a later row declares.
            taken = _take(stock, product.id, product.unit or "đơn vị", cell(PLACE), cell(QUANTITY), by_place, locations, row_number)
            if not taken:
                costed += 1
                continue
            entry = CreateCostDeclarationRequest(
                product_id=product.public_id,
                unit_cost=cost,
                evidence_reference=evidence,
                evidence_date=evidence_date,
                reason=f"{payload.reason} (tệp {source}, dòng {row_number})",
                lines=[CostDeclarationLineInput(location_id=locations[i].public_id, quantity=n) for i, n in taken.items()],
                idempotency_key=f"{file_key}-{row_number}",
            )
        except ValueError as exc:
            shown.message = str(exc)
            errors.append(shown)
            continue
        shown.units, shown.unit_cost = sum(taken.values()), format_decimal_amount(cost)
        units_total += shown.units
        value_total += shown.units * cost
        entries.append(entry)
        if len(sample) < _SAMPLE:
            sample.append(shown)
        if product.selling_price is not None and cost > product.selling_price:
            above.append(
                shown.model_copy(update={"message": f"Giá bán đang là {int(product.selling_price):,} ₫".replace(",", ".")})
            )
    return CostDeclarationFilePreviewResponse(
        total_rows=len(sheet.rows),
        unpriced_rows=unpriced,
        already_costed_rows=costed,
        error_rows=len(errors),
        above_selling_price_rows=len(above),
        products_count=len({entry.product_id for entry in entries}),
        total_units=units_total,
        total_value=format_decimal_amount(value_total) or "0",
        errors=errors[:_SHOWN],
        above_selling_price=above[:_SHOWN],
        sample=sample,
        entries=[] if errors else entries,
    )


def _plain(value: str) -> str:
    return " ".join(value.split()).casefold()


def _price(raw: str) -> Decimal:
    compact = re.sub(r"[\s₫đ]|vnd", "", raw.casefold())
    matched = _PRICE_VI.fullmatch(compact) or _PRICE_EN.fullmatch(compact)
    if matched is None:
        raise ValueError(f"Giá vốn '{raw[:30]}' không đúng. Hãy nhập số, tối đa 2 chữ số thập phân.")
    value = Decimal(f"{re.sub(r'[.,]', '', matched.group(1))}.{matched.group(2) or 0}")
    if not 0 < value <= _MAX_COST:
        raise ValueError("Giá vốn phải lớn hơn 0 và không quá 1 tỷ đồng.")
    return value


def _take(
    stock: _Stock,
    product_id: int,
    unit: str,
    place: str,
    quantity: str,
    by_place: dict[str, set[int]],
    locations: dict[int, OrgLocation],
    row_number: int,
) -> dict[int, int]:
    """The goods this row declares, per location. Empty when they all have a cost already."""
    left = stock.left[product_id]
    where = list(left)
    if place:
        found = by_place.get(_plain(place), set())
        if len(found) != 1:
            raise ValueError(f"Không tìm thấy cửa hàng hoặc kho '{place[:60]}'." if not found else f"Có nhiều nơi tên '{place[:60]}'. Hãy ghi mã cửa hàng.")
        where = [i for i in left if i in found]
    open_places = [i for i in where if left[i] > 0]
    if not open_places:
        earlier = next((stock.taken_by[(product_id, i)] for i in where if (product_id, i) in stock.taken_by), None)
        if earlier is not None:
            raise ValueError(f"Dòng {earlier} đã khai hết số hàng này.")
        return {}
    if quantity:
        if not re.fullmatch(r"\d{1,9}", quantity) or int(quantity) == 0:
            raise ValueError("Số lượng khai phải là số nguyên lớn hơn 0.")
        if len(open_places) > 1:
            raise ValueError(f"Hàng đang ở {len(open_places)} nơi. Hãy ghi rõ cửa hàng hoặc kho khi nhập số lượng.")
        here = left[open_places[0]]
        if int(quantity) > here:
            raise ValueError(f"{locations[open_places[0]].location_name} chỉ còn {here} {unit} chưa có giá vốn.")
        taken = {open_places[0]: int(quantity)}
    else:
        taken = {i: left[i] for i in open_places}
    for i, n in taken.items():
        left[i] -= n
        stock.taken_by[(product_id, i)] = row_number
    return taken
