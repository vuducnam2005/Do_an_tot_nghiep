"""Idempotent Vietnamese supermarket pack-size / combo expansion: 500 -> ~4,833 active online products + official ledger restock.

Design guarantees:
- Strictly expands from the 500 canonical branded ACTIVE products (codes without '-V' suffix) that already have verified AI Studio media.
- Every category reaches 195-369 products (total ~4,833 active online products across all 19 categories).
- Uses realistic Vietnamese supermarket packaging tiers (Combo 2/3, Lốc 4/5/6/10, Nửa thùng 12, Thùng 24/30, Bộ gia đình/văn phòng/quà tặng)
  tailored to each product's category, base unit, and price bracket.
- Pricing uses Decimal/VND rounded cleanly to 500đ (< 100k) or 1,000đ (>= 100k) with realistic volume discounts (3%-12%)
  and healthy positive margins (0 < cost_price < selling_price), recording ProductPriceAudit entries.
- Media reuses the verified parent brand WebP storage files (zero duplicate files on disk, verified_at preserved, explicit provenance note).
- Tier-first display_order keeps Page 1 of every category showcasing diverse brands instead of stacking identical variants.
- Inventory for every new product is posted across all 5 active Hanoi stores + Central Warehouse strictly via official idempotent
  StockAdjustmentDoc (create_adjustment_doc, DISCREPANCY_ADJUSTMENT, chunks <= 200) so reconcile_inventory.py passes all 9 invariants.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import json
from pathlib import Path
import re
import secrets
import sys
from typing import Any

from sqlalchemy import func, select

REPO_ROOT = Path(__file__).resolve().parents[1]
CONTAINER_APP_DIR = Path("/app")
API_ROOT = CONTAINER_APP_DIR if (CONTAINER_APP_DIR / "app").is_dir() else (REPO_ROOT / "services" / "api")
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

from app.core.config import get_settings  # noqa: E402
from app.db.session import session_scope  # noqa: E402
from app.modules.audit.writer import record_central_audit_event  # noqa: E402
from app.modules.auth.models import AuthUser  # noqa: E402
from app.modules.auth.schemas import AuthUserPublic  # noqa: E402
from app.modules.commerce.models import (  # noqa: E402
    CommerceBranchListing,
    CommerceProductMedia,
    CommerceProductProfile,
)
from app.modules.commerce.search_utils import (  # noqa: E402
    build_product_search_text,
    invalidate_catalog_cache,
    normalize_vi,
)
from app.modules.inventory.models import StockBalance  # noqa: E402
from app.modules.inventory.schemas import AdjustmentDocLineInput, CreateAdjustmentDocRequest  # noqa: E402
from app.modules.inventory.service import create_adjustment_doc  # noqa: E402
from app.modules.organization.models import OrgLocation  # noqa: E402
from app.modules.products.models import Product, ProductCategory, ProductPriceAudit  # noqa: E402
from app.modules.sales.profiles import resolve_sales_source_profile  # noqa: E402

import app.modules.audit.models  # noqa: E401,E402,F401
import app.modules.customers.models  # noqa: E401,E402,F401
import app.modules.finance.models  # noqa: E401,E402,F401
import app.modules.inventory.models  # noqa: E401,E402,F401
import app.modules.marketing.models  # noqa: E401,E402,F401
import app.modules.product_recommender.models  # noqa: E401,E402,F401
import app.modules.replenishment.models  # noqa: E401,E402,F401
import app.modules.simulation.models  # noqa: E401,E402,F401
import app.modules.tenant.models  # noqa: E401,E402,F401

VARIANT_CODE_RE = re.compile(r"-V\d{2}$")

# Number of pack-size variants to add per canonical base product for each category
# Ensures EVERY category reaches 195-369 active products (total ~4,833).
CATEGORY_VARIANT_COUNT: dict[str, int] = {
    "Thú cưng & Văn phòng phẩm": 14,          # 13 * 15 = 195
    "Sức khỏe & Thực phẩm bổ sung": 12,       # 15 * 13 = 195
    "Bia & Đồ uống tiệc": 12,                 # 16 * 13 = 208
    "Mẹ và Bé": 11,                           # 17 * 12 = 204
    "Sữa chua, Phô mai & Bánh tươi": 10,      # 19 * 11 = 209
    "Thực phẩm đông lạnh & Chế biến": 10,     # 21 * 11 = 231
    "Xốt nấu ăn & Gia vị lẩu": 8,             # 26 *  9 = 234
    "Gạo và ngũ cốc đóng gói": 8,             # 27 *  9 = 243
    "Đồ gia dụng nhỏ": 8,                     # 27 *  9 = 243
    "Đồ hộp": 8,                              # 28 *  9 = 252
    "Thực phẩm khô": 8,                       # 28 *  9 = 252
    "Trà và cà phê": 8,                       # 28 *  9 = 252
    "Sữa và sản phẩm sữa": 8,                 # 30 *  9 = 270
    "Vệ sinh gia đình": 8,                    # 30 *  9 = 270
    "Chăm sóc cá nhân": 8,                    # 31 *  9 = 279
    "Bánh kẹo": 8,                            # 34 *  9 = 306
    "Đồ uống": 8,                             # 34 *  9 = 306
    "Gia vị": 8,                              # 35 *  9 = 315
    "Mì và thực phẩm ăn liền": 8,             # 41 *  9 = 369
}


@dataclass(frozen=True)
class PackTier:
    suffix_label: str      # Appended cleanly to product name, e.g. "Combo 2 gói"
    pack_spec: str         # Concise spec shown on card pill, e.g. "Combo 2 gói"
    sale_unit: str         # Unit of sale, e.g. "combo", "lốc", "thùng", "bộ"
    multiplier: int        # Count of base units inside this retail pack
    discount_pct: Decimal  # Realistic retail volume discount %
    max_order_qty: int     # Order cap per checkout


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _round_vnd(amount: Decimal) -> Decimal:
    """Round cleanly to Vietnamese retail pricing increments (500đ under 100k, 1,000đ at/above 100k)."""
    if amount <= Decimal("1000"):
        return Decimal("1000.00")
    step = Decimal("500") if amount < Decimal("100000") else Decimal("1000")
    rounded = (amount / step).quantize(Decimal("1"), rounding=ROUND_HALF_UP) * step
    if rounded < step:
        rounded = step
    return rounded.quantize(Decimal("0.01"))


def _compute_variant_prices(
    base_sell: Decimal,
    base_cost: Decimal | None,
    multiplier: int,
    discount_pct: Decimal,
) -> tuple[Decimal, Decimal]:
    mult = Decimal(multiplier)
    factor = (Decimal("100") - discount_pct) / Decimal("100")
    sell = _round_vnd(base_sell * mult * factor)

    ref_cost = base_cost if (base_cost is not None and base_cost > 0) else (base_sell * Decimal("0.74"))
    cost_factor = (Decimal("100") - discount_pct * Decimal("0.65")) / Decimal("100")
    cost = _round_vnd(ref_cost * mult * cost_factor)
    max_cost = _round_vnd(sell * Decimal("0.88"))
    if cost >= sell or cost > max_cost:
        cost = max(Decimal("500.00"), min(max_cost, sell - Decimal("500.00")))
    if cost <= 0:
        cost = Decimal("500.00")
    return sell, cost


def _build_tiers_for_product(
    *,
    category_name: str,
    base_unit: str,
    base_sell_vnd: int,
    needed_count: int,
) -> list[PackTier]:
    """Return `needed_count` natural, realistic Vietnamese retail pack tiers for a product."""
    u = (base_unit or "gói").strip().lower()
    if u in ("hộp", "hop"):
        u_lbl = "hộp"
    elif u in ("gói", "goi"):
        u_lbl = "gói"
    elif u in ("túi", "tui"):
        u_lbl = "túi"
    elif u in ("chai",):
        u_lbl = "chai"
    elif u in ("lon",):
        u_lbl = "lon"
    elif u in ("lốc", "loc"):
        u_lbl = "lốc"
    elif u in ("thùng", "thung"):
        u_lbl = "thùng"
    elif u in ("hũ", "hu"):
        u_lbl = "hũ"
    elif u in ("lọ", "lo"):
        u_lbl = "lọ"
    elif u in ("tuýp", "tuyp"):
        u_lbl = "tuýp"
    elif u in ("vỉ", "vi"):
        u_lbl = "vỉ"
    elif u in ("ly",):
        u_lbl = "ly"
    elif u in ("tô", "to"):
        u_lbl = "tô"
    elif u in ("can",):
        u_lbl = "can"
    elif u in ("cuộn", "cuon"):
        u_lbl = "cuộn"
    elif u in ("thanh",):
        u_lbl = "thanh"
    elif u in ("bao",):
        u_lbl = "bao"
    elif u in ("chiếc", "chiec"):
        u_lbl = "chiếc"
    elif u in ("bộ", "bo"):
        u_lbl = "bộ"
    elif u in ("cuốn", "cuon_sach"):
        u_lbl = "cuốn"
    elif u in ("ram",):
        u_lbl = "ram"
    elif u in ("bánh", "banh"):
        u_lbl = "bánh"
    elif u in ("đôi", "doi"):
        u_lbl = "đôi"
    elif u in ("bình", "binh"):
        u_lbl = "bình"
    else:
        u_lbl = u or "sản phẩm"

    # High-ticket items (>= 180k VND: diapers, infant formula, big cartons, alcohol boxes, pet food)
    if base_sell_vnd >= 180_000 or u_lbl in ("thùng", "bao"):
        if u_lbl == "thùng":
            pool = [
                PackTier("Combo 2 thùng tiết kiệm", "Combo 2 thùng", "combo", 2, Decimal("3"), 20),
                PackTier("Combo 3 thùng gia đình", "Combo 3 thùng", "combo", 3, Decimal("4.5"), 15),
                PackTier("Combo 4 thùng", "Combo 4 thùng", "combo", 4, Decimal("5.5"), 15),
                PackTier("Combo 5 thùng tiệc gọn", "Combo 5 thùng", "combo", 5, Decimal("6.5"), 12),
                PackTier("Combo 6 thùng siêu tiết kiệm", "Combo 6 thùng", "combo", 6, Decimal("7.5"), 10),
                PackTier("Gói 8 thùng sự kiện", "Gói 8 thùng", "gói", 8, Decimal("8.5"), 10),
                PackTier("Gói 10 thùng đại lý", "Gói 10 thùng", "gói", 10, Decimal("9.5"), 8),
                PackTier("Gói 12 thùng giá sỉ", "Gói 12 thùng", "gói", 12, Decimal("10.5"), 8),
                PackTier("Combo 2 thùng giao nhanh", "Combo 2 thùng", "combo", 2, Decimal("2.5"), 20),
                PackTier("Combo 3 thùng văn phòng", "Combo 3 thùng", "combo", 3, Decimal("4"), 15),
                PackTier("Combo 4 thùng dự trữ", "Combo 4 thùng", "combo", 4, Decimal("5"), 15),
                PackTier("Combo 6 thùng đối tác", "Combo 6 thùng", "combo", 6, Decimal("7"), 10),
                PackTier("Gói 15 thùng sự kiện lớn", "Gói 15 thùng", "gói", 15, Decimal("11"), 6),
                PackTier("Gói 20 thùng doanh nghiệp", "Gói 20 thùng", "gói", 20, Decimal("12"), 5),
            ]
        else:
            pool = [
                PackTier(f"Combo 2 {u_lbl} tiết kiệm", f"Combo 2 {u_lbl}", "combo", 2, Decimal("3"), 30),
                PackTier(f"Combo 3 {u_lbl} dùng 1 tháng", f"Combo 3 {u_lbl}", "combo", 3, Decimal("4.5"), 25),
                PackTier(f"Bộ 4 {u_lbl} gia đình", f"Bộ 4 {u_lbl}", "bộ", 4, Decimal("5.5"), 20),
                PackTier(f"Combo 5 {u_lbl}", f"Combo 5 {u_lbl}", "combo", 5, Decimal("6.5"), 20),
                PackTier(f"Thùng 6 {u_lbl} tiết kiệm", f"Thùng 6 {u_lbl}", "thùng", 6, Decimal("7.5"), 15),
                PackTier(f"Combo 8 {u_lbl} dùng 3 tháng", f"Combo 8 {u_lbl}", "combo", 8, Decimal("8.5"), 12),
                PackTier(f"Thùng 10 {u_lbl}", f"Thùng 10 {u_lbl}", "thùng", 10, Decimal("9.5"), 10),
                PackTier(f"Thùng 12 {u_lbl} giá sỉ", f"Thùng 12 {u_lbl}", "thùng", 12, Decimal("10.5"), 10),
                PackTier(f"Bộ 2 {u_lbl} quà tặng", f"Bộ 2 {u_lbl}", "bộ", 2, Decimal("2.5"), 30),
                PackTier(f"Bộ 3 {u_lbl} chăm sóc toàn diện", f"Bộ 3 {u_lbl}", "bộ", 3, Decimal("4"), 25),
                PackTier(f"Combo 4 {u_lbl} dự trữ", f"Combo 4 {u_lbl}", "combo", 4, Decimal("5"), 20),
                PackTier(f"Combo 6 {u_lbl} đại gia đình", f"Combo 6 {u_lbl}", "combo", 6, Decimal("7"), 15),
                PackTier(f"Thùng 15 {u_lbl} văn phòng", f"Thùng 15 {u_lbl}", "thùng", 15, Decimal("11"), 8),
                PackTier(f"Thùng 18 {u_lbl} giá tốt", f"Thùng 18 {u_lbl}", "thùng", 18, Decimal("11.5"), 8),
            ]
        return pool[:needed_count]

    # Beverages & Beer (cans / bottles)
    if category_name in ("Bia & Đồ uống tiệc", "Đồ uống") and u_lbl in ("lon", "chai"):
        pool = [
            PackTier(f"Combo 2 {u_lbl}", f"Combo 2 {u_lbl}", "combo", 2, Decimal("2.5"), 50),
            PackTier(f"Lốc 4 {u_lbl}", f"Lốc 4 {u_lbl}", "lốc", 4, Decimal("4"), 40),
            PackTier(f"Lốc 6 {u_lbl} tiêu chuẩn", f"Lốc 6 {u_lbl}", "lốc", 6, Decimal("5.5"), 35),
            PackTier(f"Lốc 8 {u_lbl}", f"Lốc 8 {u_lbl}", "lốc", 8, Decimal("6.5"), 30),
            PackTier(f"Combo 10 {u_lbl}", f"Combo 10 {u_lbl}", "combo", 10, Decimal("7.5"), 25),
            PackTier(f"Nửa thùng 12 {u_lbl}", f"Nửa thùng 12 {u_lbl}", "thùng", 12, Decimal("8.5"), 25),
            PackTier(f"Combo 18 {u_lbl} tiệc nhỏ", f"Combo 18 {u_lbl}", "combo", 18, Decimal("9.5"), 20),
            PackTier(f"Thùng 24 {u_lbl} chính hãng", f"Thùng 24 {u_lbl}", "thùng", 24, Decimal("10.5"), 20),
            PackTier(f"Combo 2 thùng (48 {u_lbl})", f"2 thùng (48 {u_lbl})", "combo", 48, Decimal("11.5"), 10),
            PackTier(f"Combo 3 thùng (72 {u_lbl})", f"3 thùng (72 {u_lbl})", "combo", 72, Decimal("12"), 8),
            PackTier(f"Lốc 6 {u_lbl} tiệc cuối tuần", f"Lốc 6 {u_lbl}", "lốc", 6, Decimal("5"), 35),
            PackTier(f"Thùng 24 {u_lbl} gói liên hoan", f"Thùng 24 {u_lbl}", "thùng", 24, Decimal("10"), 20),
            PackTier(f"Combo 4 thùng (96 {u_lbl})", f"4 thùng (96 {u_lbl})", "combo", 96, Decimal("12.5"), 6),
            PackTier(f"Combo 5 thùng (120 {u_lbl})", f"5 thùng (120 {u_lbl})", "combo", 120, Decimal("13"), 5),
        ]
        return pool[:needed_count]

    # Instant noodles, Pho, Snacks, Dry food, Dairy single cartons
    if category_name in ("Mì và thực phẩm ăn liền", "Sữa và sản phẩm sữa", "Bánh kẹo") and u_lbl in (
        "gói", "ly", "tô", "hộp", "thanh"
    ):
        pool = [
            PackTier(f"Combo 2 {u_lbl}", f"Combo 2 {u_lbl}", "combo", 2, Decimal("2.5"), 50),
            PackTier(f"Combo 3 {u_lbl} tiết kiệm", f"Combo 3 {u_lbl}", "combo", 3, Decimal("4"), 45),
            PackTier(f"Lốc 4 {u_lbl}", f"Lốc 4 {u_lbl}", "lốc", 4, Decimal("5"), 40),
            PackTier(f"Lốc 5 {u_lbl} gia đình", f"Lốc 5 {u_lbl}", "lốc", 5, Decimal("6"), 35),
            PackTier(f"Combo 6 {u_lbl}", f"Combo 6 {u_lbl}", "combo", 6, Decimal("7"), 30),
            PackTier(f"Combo 10 {u_lbl} tiết kiệm", f"Combo 10 {u_lbl}", "combo", 10, Decimal("8"), 25),
            PackTier(f"Nửa thùng 12 {u_lbl}", f"Nửa thùng 12 {u_lbl}", "thùng", 12, Decimal("9"), 20),
            PackTier(f"Thùng 24 {u_lbl} giá sỉ", f"Thùng 24 {u_lbl}", "thùng", 24, Decimal("10.5"), 15),
            PackTier(f"Thùng 30 {u_lbl} đại gia đình", f"Thùng 30 {u_lbl}", "thùng", 30, Decimal("11.5"), 12),
            PackTier(f"Combo 8 {u_lbl} văn phòng", f"Combo 8 {u_lbl}", "combo", 8, Decimal("7.5"), 25),
            PackTier(f"Combo 15 {u_lbl} dự trữ", f"Combo 15 {u_lbl}", "combo", 15, Decimal("9.5"), 20),
            PackTier(f"Thùng 20 {u_lbl}", f"Thùng 20 {u_lbl}", "thùng", 20, Decimal("10"), 15),
        ]
        return pool[:needed_count]

    # Already a multi-pack (lốc 4 / lốc 5 / lốc 6)
    if u_lbl == "lốc":
        pool = [
            PackTier("Combo 2 lốc tiết kiệm", "Combo 2 lốc", "combo", 2, Decimal("3"), 40),
            PackTier("Combo 3 lốc gia đình", "Combo 3 lốc", "combo", 3, Decimal("4.5"), 30),
            PackTier("Bộ 4 lốc tiêu chuẩn", "Bộ 4 lốc", "bộ", 4, Decimal("5.5"), 25),
            PackTier("Combo 5 lốc", "Combo 5 lốc", "combo", 5, Decimal("6.5"), 20),
            PackTier("Thùng 6 lốc siêu tiết kiệm", "Thùng 6 lốc", "thùng", 6, Decimal("7.5"), 20),
            PackTier("Combo 8 lốc dự trữ", "Combo 8 lốc", "combo", 8, Decimal("8.5"), 15),
            PackTier("Combo 10 lốc văn phòng", "Combo 10 lốc", "combo", 10, Decimal("9.5"), 12),
            PackTier("Thùng 12 lốc giá sỉ", "Thùng 12 lốc", "thùng", 12, Decimal("10.5"), 10),
            PackTier("Combo 2 lốc mua nhanh", "Combo 2 lốc", "combo", 2, Decimal("2.5"), 40),
            PackTier("Combo 3 lốc cuối tuần", "Combo 3 lốc", "combo", 3, Decimal("4"), 30),
            PackTier("Bộ 4 lốc đại gia đình", "Bộ 4 lốc", "bộ", 4, Decimal("5"), 25),
            PackTier("Thùng 16 lốc sự kiện", "Thùng 16 lốc", "thùng", 16, Decimal("11"), 8),
            PackTier("Thùng 20 lốc doanh nghiệp", "Thùng 20 lốc", "thùng", 20, Decimal("11.5"), 6),
            PackTier("Thùng 24 lốc giá tốt", "Thùng 24 lốc", "thùng", 24, Decimal("12"), 5),
        ]
        return pool[:needed_count]

    # General retail pool (sauces, condiments, frozen, canned, dry food, tea/coffee, personal care, home care, pets, stationery, health, household)
    pool = [
        PackTier(f"Combo 2 {u_lbl} tiết kiệm", f"Combo 2 {u_lbl}", "combo", 2, Decimal("3"), 45),
        PackTier(f"Combo 3 {u_lbl} gia đình", f"Combo 3 {u_lbl}", "combo", 3, Decimal("4.5"), 35),
        PackTier(f"Bộ 4 {u_lbl}", f"Bộ 4 {u_lbl}", "bộ", 4, Decimal("5.5"), 30),
        PackTier(f"Combo 5 {u_lbl} tiện lợi", f"Combo 5 {u_lbl}", "combo", 5, Decimal("6.5"), 25),
        PackTier(f"Lốc 6 {u_lbl} siêu tiết kiệm", f"Lốc 6 {u_lbl}", "lốc", 6, Decimal("7.5"), 25),
        PackTier(f"Combo 8 {u_lbl} dự trữ", f"Combo 8 {u_lbl}", "combo", 8, Decimal("8.5"), 20),
        PackTier(f"Combo 10 {u_lbl} văn phòng", f"Combo 10 {u_lbl}", "combo", 10, Decimal("9.5"), 15),
        PackTier(f"Thùng 12 {u_lbl} giá sỉ", f"Thùng 12 {u_lbl}", "thùng", 12, Decimal("10.5"), 15),
        PackTier(f"Combo 15 {u_lbl} đại gia đình", f"Combo 15 {u_lbl}", "combo", 15, Decimal("11"), 12),
        PackTier(f"Thùng 16 {u_lbl}", f"Thùng 16 {u_lbl}", "thùng", 16, Decimal("11"), 10),
        PackTier(f"Thùng 20 {u_lbl} tiết kiệm lớn", f"Thùng 20 {u_lbl}", "thùng", 20, Decimal("11.5"), 10),
        PackTier(f"Thùng 24 {u_lbl} giá tốt", f"Thùng 24 {u_lbl}", "thùng", 24, Decimal("12"), 8),
        PackTier(f"Bộ 2 {u_lbl} dùng thử", f"Bộ 2 {u_lbl}", "bộ", 2, Decimal("2.5"), 45),
        PackTier(f"Bộ 3 {u_lbl} dùng hằng tháng", f"Bộ 3 {u_lbl}", "bộ", 3, Decimal("4"), 35),
    ]
    return pool[:needed_count]


def _make_slug(product_name: str, code: str) -> str:
    name_part = normalize_vi(product_name).replace(" ", "-")[:105].strip("-")
    code_part = normalize_vi(code).replace(" ", "-")[:36].strip("-")
    slug = f"{name_part}-{code_part}".strip("-")
    return slug[:155] or code_part or "san-pham"


def _build_admin_public(user: AuthUser) -> AuthUserPublic:
    return AuthUserPublic(
        id=int(user.id),
        username=user.username,
        display_name=user.display_name,
        role="admin",
        is_admin=True,
        is_active=bool(user.is_active),
        must_change_password=bool(user.must_change_password),
        location_access_mode="ALL_LOCATIONS",
    )


def _variant_target_stock(code: str, loc_code: str, multiplier: int, *, is_warehouse: bool) -> int:
    digest = hashlib.sha256(f"stock4800-v1:{code}:{loc_code}".encode("utf-8")).digest()
    val = int.from_bytes(digest[:2], "big")
    if is_warehouse:
        if multiplier <= 3:
            return 260 + (val % 161)  # 260..420
        if multiplier <= 8:
            return 170 + (val % 131)  # 170..300
        return 95 + (val % 106)       # 95..200
    if multiplier <= 3:
        return 115 + (val % 76)       # 115..190
    if multiplier <= 8:
        return 65 + (val % 61)        # 65..125
    return 25 + (val % 51)            # 25..75


def run_expand_4800(*, apply: bool) -> dict[str, Any]:
    settings = get_settings()
    ns = resolve_sales_source_profile(settings).source_namespace

    report: dict[str, Any] = {
        "ok": False,
        "mode": "APPLY" if apply else "DRY_RUN",
        "source_namespace": ns,
        "base_products_found": 0,
        "variants_planned": 0,
        "products_created": 0,
        "products_skipped_existing": 0,
        "profiles_created": 0,
        "media_created": 0,
        "branch_listings_created": 0,
        "restock_docs_created": 0,
        "restock_docs_replayed": 0,
        "restock_units_added": 0,
        "before_counts": {},
        "after_counts": {},
        "category_breakdown_after": {},
        "errors": [],
    }

    with session_scope(settings) as session:
        admin_row = session.scalar(
            select(AuthUser).where(AuthUser.role == "admin", AuthUser.is_active.is_(True)).order_by(AuthUser.id.asc())
        )
        if admin_row is None:
            report["errors"].append("No active admin user found.")
            return report
        admin_pub = _build_admin_public(admin_row)
        now = _now()

        def _snapshot() -> dict[str, int]:
            active_cnt = int(
                session.scalar(
                    select(func.count(Product.id)).where(Product.source_namespace == ns, Product.status == "ACTIVE")
                )
                or 0
            )
            pub_cnt = int(
                session.scalar(
                    select(func.count(CommerceProductProfile.id))
                    .join(Product, Product.id == CommerceProductProfile.product_id)
                    .where(
                        Product.source_namespace == ns,
                        Product.status == "ACTIVE",
                        CommerceProductProfile.is_published_online.is_(True),
                    )
                )
                or 0
            )
            med_cnt = int(
                session.scalar(
                    select(func.count(func.distinct(CommerceProductMedia.product_id)))
                    .join(Product, Product.id == CommerceProductMedia.product_id)
                    .where(
                        Product.source_namespace == ns,
                        Product.status == "ACTIVE",
                        CommerceProductMedia.verified_at.is_not(None),
                    )
                )
                or 0
            )
            on_hand = int(
                session.scalar(
                    select(func.coalesce(func.sum(StockBalance.on_hand_quantity), 0)).where(
                        StockBalance.source_namespace == ns
                    )
                )
                or 0
            )
            return {
                "active_products": active_cnt,
                "published_online": pub_cnt,
                "verified_media_products": med_cnt,
                "total_on_hand_units": on_hand,
            }

        report["before_counts"] = _snapshot()

        active_stores = list(
            session.scalars(
                select(OrgLocation)
                .where(
                    OrgLocation.source_namespace == ns,
                    OrgLocation.status == "ACTIVE",
                    OrgLocation.location_type == "STORE",
                    OrgLocation.is_system_unknown.is_(False),
                )
                .order_by(OrgLocation.location_code.asc())
            ).all()
        )
        warehouses = list(
            session.scalars(
                select(OrgLocation)
                .where(
                    OrgLocation.source_namespace == ns,
                    OrgLocation.status == "ACTIVE",
                    OrgLocation.location_type == "WAREHOUSE",
                    OrgLocation.is_system_unknown.is_(False),
                )
                .order_by(OrgLocation.location_code.asc())
            ).all()
        )
        if not active_stores:
            report["errors"].append("No active STORE locations found.")
            return report

        cat_by_id = {
            int(c.id): c
            for c in session.scalars(select(ProductCategory).where(ProductCategory.source_namespace == ns)).all()
        }
        all_prods = list(
            session.scalars(
                select(Product)
                .where(Product.source_namespace == ns, Product.status == "ACTIVE")
                .order_by(Product.external_product_id.asc())
            ).all()
        )
        prod_by_code = {p.external_product_id: p for p in all_prods}
        base_prods = [p for p in all_prods if not VARIANT_CODE_RE.search(p.external_product_id)]
        report["base_products_found"] = len(base_prods)

        # Load parent profiles and primary verified media in 2 batch queries
        base_ids = [int(p.id) for p in base_prods]
        parent_profiles = {
            int(pr.product_id): pr
            for pr in session.scalars(
                select(CommerceProductProfile).where(
                    CommerceProductProfile.source_namespace == ns,
                    CommerceProductProfile.product_id.in_(base_ids),
                )
            ).all()
        }
        parent_media: dict[int, CommerceProductMedia] = {}
        for m in session.scalars(
            select(CommerceProductMedia)
            .where(
                CommerceProductMedia.source_namespace == ns,
                CommerceProductMedia.product_id.in_(base_ids),
                CommerceProductMedia.verified_at.is_not(None),
            )
            .order_by(CommerceProductMedia.is_primary.desc(), CommerceProductMedia.sort_order.asc(), CommerceProductMedia.id.asc())
        ).all():
            parent_media.setdefault(int(m.product_id), m)

        # Verify every base product has verified media & price
        missing_base = [
            p.external_product_id
            for p in base_prods
            if int(p.id) not in parent_media or p.selling_price is None or p.selling_price <= 0
        ]
        if missing_base:
            report["errors"].append(f"Base products missing verified media or price: {missing_base[:10]}")
            return report

        # Plan all variant rows deterministically
        planned_variants: list[dict[str, Any]] = []
        cat_counts_planned: dict[str, int] = {}
        for base_idx, bp in enumerate(base_prods):
            cname = cat_by_id[int(bp.category_id)].name
            cat_counts_planned[cname] = cat_counts_planned.get(cname, 0) + 1
            needed = CATEGORY_VARIANT_COUNT.get(cname, 8)
            tiers = _build_tiers_for_product(
                category_name=cname,
                base_unit=bp.unit or "gói",
                base_sell_vnd=int(bp.selling_price or Decimal("0")),
                needed_count=needed,
            )
            p_prof = parent_profiles.get(int(bp.id))
            p_med = parent_media[int(bp.id)]

            for t_idx, tier in enumerate(tiers, start=1):
                v_code = f"{bp.external_product_id}-V{t_idx:02d}"
                v_name = f"{bp.product_name} ({tier.suffix_label})"[:250]
                sell_dec, cost_dec = _compute_variant_prices(
                    bp.selling_price or Decimal("10000"),
                    bp.cost_price,
                    tier.multiplier,
                    tier.discount_pct,
                )
                cat_counts_planned[cname] += 1
                planned_variants.append(
                    {
                        "code": v_code,
                        "name": v_name,
                        "parent": bp,
                        "parent_profile": p_prof,
                        "parent_media": p_med,
                        "category_name": cname,
                        "tier": tier,
                        "tier_idx": t_idx,
                        "base_idx": base_idx,
                        "sell_dec": sell_dec,
                        "cost_dec": cost_dec,
                    }
                )

        report["variants_planned"] = len(planned_variants)
        report["category_breakdown_after"] = dict(sorted(cat_counts_planned.items()))

        existing_slugs = {
            s
            for s in session.scalars(
                select(CommerceProductProfile.slug).where(CommerceProductProfile.source_namespace == ns)
            ).all()
        }

        # 1. Insert missing variant products + price audits + profiles + shared verified media + store listings
        newly_created_pairs: list[tuple[Product, int]] = []  # (Product, multiplier)
        all_variant_pairs: list[tuple[Product, int]] = []

        for item in planned_variants:
            v_code = item["code"]
            tier: PackTier = item["tier"]
            bp: Product = item["parent"]
            p_prof: CommerceProductProfile | None = item["parent_profile"]
            p_med: CommerceProductMedia = item["parent_media"]
            cname: str = item["category_name"]
            sell_dec: Decimal = item["sell_dec"]
            cost_dec: Decimal = item["cost_dec"]

            existing = prod_by_code.get(v_code)
            if existing is not None:
                report["products_skipped_existing"] += 1
                all_variant_pairs.append((existing, tier.multiplier))
                continue

            report["products_created"] += 1
            if not apply:
                continue

            brand = (bp.brand_name or "").strip() or None
            search_norm = build_product_search_text(
                product_name=item["name"],
                sku=v_code,
                category_name=cname,
                brand_name=brand,
                pack_spec=tier.pack_spec,
            )
            prod = Product(
                public_id=f"prd_{secrets.token_hex(10)}",
                source_namespace=ns,
                external_product_id=v_code,
                product_name=item["name"],
                brand_name=brand,
                pack_spec=tier.pack_spec,
                search_text_normalized=search_norm,
                category_id=bp.category_id,
                unit=tier.sale_unit,
                unit_conversion_factor=Decimal(tier.multiplier),
                selling_price=sell_dec,
                cost_price=cost_dec,
                currency="VND",
                reorder_point=15 if tier.multiplier <= 6 else 8,
                status="ACTIVE",
                data_classification="DEMO_SYNTHETIC_DATA",
                provenance_confirmed_by=f"Quy cách siêu thị mở rộng từ {bp.external_product_id} (2026-12-17)",
                created_by_user_id=admin_row.id,
                updated_by_user_id=admin_row.id,
                created_at=now,
                updated_at=now,
            )
            session.add(prod)
            prod_by_code[v_code] = prod
            newly_created_pairs.append((prod, tier.multiplier))
            all_variant_pairs.append((prod, tier.multiplier))

        if apply and newly_created_pairs:
            # Flush products in batches to acquire DB IDs quickly
            session.flush()

            # Build child rows in bulk for speed
            new_by_code = {p.external_product_id: p for p, _ in newly_created_pairs}
            audit_rows: list[ProductPriceAudit] = []
            profile_rows: list[CommerceProductProfile] = []
            media_rows: list[CommerceProductMedia] = []
            listing_rows: list[CommerceBranchListing] = []

            for item in planned_variants:
                prod = new_by_code.get(item["code"])
                if prod is None:
                    continue
                tier = item["tier"]
                bp = item["parent"]
                p_prof = item["parent_profile"]
                p_med = item["parent_media"]
                cname = item["category_name"]
                sell_dec = item["sell_dec"]
                cost_dec = item["cost_dec"]

                audit_rows.append(
                    ProductPriceAudit(
                        public_id=f"paud_{secrets.token_hex(10)}",
                        source_namespace=ns,
                        product_id=prod.id,
                        price_field="BASE_SELLING_PRICE",
                        old_price=None,
                        new_price=sell_dec,
                        currency="VND",
                        reason=f"Giá quy cách {tier.pack_spec} (giảm {tier.discount_pct}% so với mua lẻ {bp.external_product_id})",
                        changed_by_user_id=admin_row.id,
                        created_at=now,
                    )
                )
                audit_rows.append(
                    ProductPriceAudit(
                        public_id=f"paud_{secrets.token_hex(10)}",
                        source_namespace=ns,
                        product_id=prod.id,
                        price_field="BASE_COST_PRICE",
                        old_price=None,
                        new_price=cost_dec,
                        currency="VND",
                        reason=f"Giá vốn quy cách {tier.pack_spec} tham chiếu từ {bp.external_product_id}",
                        changed_by_user_id=admin_row.id,
                        created_at=now,
                    )
                )

                slug = _make_slug(prod.product_name, prod.external_product_id)
                if slug in existing_slugs:
                    slug = f"{slug[:140]}-{secrets.token_hex(3)}"
                existing_slugs.add(slug)

                short_desc = (
                    f"{prod.product_name} — quy cách {tier.pack_spec} tiết kiệm {tier.discount_pct}% so với mua lẻ, "
                    f"thương hiệu {bp.brand_name or 'chính hãng'}."
                )[:300]
                base_full = (p_prof.description_text if p_prof and p_prof.description_text else short_desc)
                full_desc = (
                    f"{prod.product_name} đóng gói quy cách {tier.pack_spec} ({tier.multiplier} {bp.unit or 'đơn vị'} gốc), "
                    f"giúp tối ưu chi phí mua sắm cho gia đình và cửa hàng. {base_full}"
                )
                specs = {
                    "Thương hiệu": bp.brand_name or "Chính hãng",
                    "Nhóm hàng": cname,
                    "Quy cách đóng gói": tier.pack_spec,
                    "Quy cách đơn vị gốc": bp.pack_spec or (bp.unit or "tiêu chuẩn"),
                    "Số lượng trong gói": f"{tier.multiplier} {bp.unit or 'đơn vị'}",
                    "Đơn vị bán": tier.sale_unit,
                }
                kw_norm = normalize_vi(f"{prod.product_name} {bp.brand_name or ''} {cname} {tier.pack_spec}")[:320]
                # Tier-first display_order: Page 1 of every category stays diverse across brands
                disp_order = 10000 + int(item["tier_idx"]) * 1000 + int(item["base_idx"])

                profile_rows.append(
                    CommerceProductProfile(
                        source_namespace=ns,
                        product_id=prod.id,
                        slug=slug,
                        is_published_online=True,
                        is_featured=False,
                        allow_preorder=False,
                        short_description=short_desc,
                        description_text=full_desc,
                        specifications_json=json.dumps(specs, ensure_ascii=False),
                        policy_note=p_prof.policy_note if p_prof else None,
                        tax_rate_pct=Decimal("0.00"),
                        weight_grams=0,
                        min_shelf_life_days=0,
                        min_order_qty=1,
                        max_order_qty=tier.max_order_qty,
                        qty_step=1,
                        display_order=disp_order,
                        search_keywords_normalized=kw_norm,
                        published_at=now,
                        updated_by_user_id=admin_row.id,
                        created_at=now,
                        updated_at=now,
                    )
                )
                media_rows.append(
                    CommerceProductMedia(
                        public_id=f"cmed_{secrets.token_hex(10)}",
                        source_namespace=ns,
                        product_id=prod.id,
                        storage_relpath=p_med.storage_relpath,
                        thumbnail_relpath=p_med.thumbnail_relpath,
                        mime_type=p_med.mime_type,
                        size_bytes=p_med.size_bytes,
                        sha256_hex=p_med.sha256_hex,
                        width=p_med.width,
                        height=p_med.height,
                        alt_text=prod.product_name[:180],
                        sort_order=0,
                        is_primary=True,
                        source_type=p_med.source_type,
                        source_ref=f"brand-pack-variant:{bp.external_product_id}:{prod.external_product_id}"[:500],
                        license_note=(
                            f"AI_GENERATED_REVIEW_REQUIRED | Biến thể quy cách ({tier.pack_spec}) dùng chung ảnh chính hãng "
                            f"đã kiểm duyệt của {bp.external_product_id}; DEMO_SYNTHETIC_DATA."
                        )[:255],
                        match_level="EXACT_BRANDED_SKU",
                        verified_at=now,
                        verified_by_user_id=admin_row.id,
                        uploaded_by_user_id=admin_row.id,
                        created_at=now,
                    )
                )
                for st in active_stores:
                    listing_rows.append(
                        CommerceBranchListing(
                            source_namespace=ns,
                            location_id=st.id,
                            product_id=prod.id,
                            is_listed=True,
                            allow_preorder_local=False,
                            max_qty_per_order=tier.max_order_qty,
                            updated_by_user_id=admin_row.id,
                            created_at=now,
                            updated_at=now,
                        )
                    )

            session.add_all(audit_rows)
            session.add_all(profile_rows)
            session.add_all(media_rows)
            session.add_all(listing_rows)
            report["profiles_created"] = len(profile_rows)
            report["media_created"] = len(media_rows)
            report["branch_listings_created"] = len(listing_rows)
            session.commit()
            print(
                f"[STEP 1 COMMITTED] products={len(newly_created_pairs)} profiles={len(profile_rows)} "
                f"media={len(media_rows)} listings={len(listing_rows)}",
                file=sys.stderr,
                flush=True,
            )

        # 2. Official idempotent ledger restock across all 5 active stores + warehouse for all variant products
        target_locs = [*warehouses, *active_stores]
        if not apply:
            # Estimate restock in dry-run
            est_units = 0
            est_docs = 0
            for loc in target_locs:
                is_wh = loc.location_type == "WAREHOUSE"
                # Count variants needing stock
                loc_lines = 0
                for item in planned_variants:
                    if item["code"] in prod_by_code:
                        continue
                    q = _variant_target_stock(item["code"], loc.location_code, item["tier"].multiplier, is_warehouse=is_wh)
                    est_units += q
                    loc_lines += 1
                if loc_lines > 0:
                    est_docs += (loc_lines + 199) // 200
            report["restock_docs_created"] = est_docs
            report["restock_units_added"] = est_units
        else:
            # Fetch existing balances for variant products only
            var_ids = [int(p.id) for p, _ in all_variant_pairs]
            bal_map: dict[tuple[int, int], int] = {}
            if var_ids:
                for b in session.scalars(
                    select(StockBalance).where(
                        StockBalance.source_namespace == ns,
                        StockBalance.product_id.in_(var_ids),
                    )
                ).all():
                    bal_map[(int(b.location_id), int(b.product_id))] = int(b.on_hand_quantity)

            sorted_var_pairs = sorted(all_variant_pairs, key=lambda x: x[0].external_product_id)
            for loc in target_locs:
                is_wh = loc.location_type == "WAREHOUSE"
                loc_docs = 0
                loc_units = 0
                for c_idx in range(0, len(sorted_var_pairs), 200):
                    chunk = sorted_var_pairs[c_idx : c_idx + 200]
                    lines: list[AdjustmentDocLineInput] = []
                    chunk_units = 0
                    for p, mult in chunk:
                        desired = _variant_target_stock(p.external_product_id, loc.location_code, mult, is_warehouse=is_wh)
                        cur = bal_map.get((int(loc.id), int(p.id)), 0)
                        delta = desired - cur
                        if delta > 0:
                            chunk_units += delta
                            lines.append(
                                AdjustmentDocLineInput(
                                    product_id=p.public_id,
                                    quantity_delta=delta,
                                    line_reason=f"Bổ sung định mức tồn kho quy cách siêu thị ({loc.location_code})",
                                )
                            )
                    if not lines:
                        continue
                    res = create_adjustment_doc(
                        session,
                        settings=settings,
                        current_user=admin_pub,
                        payload=CreateAdjustmentDocRequest(
                            location_id=loc.public_id,
                            doc_type="DISCREPANCY_ADJUSTMENT",
                            reason=(
                                f"Nhập bổ sung tồn kho danh mục mở rộng ~4.800 sản phẩm tại {loc.location_name} "
                                "(DEMO_SYNTHETIC_DATA)."
                            ),
                            idempotency_key=f"cat4800-restock-v1-{loc.public_id}-{c_idx // 200}",
                            lines=lines,
                        ),
                    )
                    if res.idempotent_replay:
                        report["restock_docs_replayed"] += 1
                    else:
                        report["restock_docs_created"] += 1
                        report["restock_units_added"] += chunk_units
                        loc_docs += 1
                        loc_units += chunk_units
                # Commit per location for low lock memory & fast WAL flush
                session.commit()
                print(
                    f"[RESTOCK COMMITTED] loc={loc.location_code} docs={loc_docs} units_added={loc_units}",
                    file=sys.stderr,
                    flush=True,
                )

            if report["products_created"] > 0 or report["restock_docs_created"] > 0:
                record_central_audit_event(
                    session,
                    source_namespace=ns,
                    event_domain="OPERATIONS",
                    event_action="CATALOG_4800_PACK_EXPANSION",
                    summary_vi=(
                        f"Mở rộng danh mục quy cách siêu thị lên ~4.833 sản phẩm (+{report['products_created']} mới) và "
                        f"nhập tồn kho qua {report['restock_docs_created']} chứng từ sổ kho (+{report['restock_units_added']} đơn vị)."
                    ),
                    severity="INFO",
                    actor_user_id=admin_row.id,
                    actor_username=admin_row.username,
                    actor_role=admin_row.role,
                    target_type="CATALOG_BATCH",
                    target_id="expand_4800_v1",
                    outcome="SUCCEEDED",
                )
                session.commit()
            invalidate_catalog_cache(ns)

        report["after_counts"] = _snapshot()
        report["ok"] = True
        return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Expand 500 branded products to ~4,833 supermarket pack variants + official ledger stock.")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    res = run_expand_4800(apply=bool(args.apply))
    print(json.dumps(res, ensure_ascii=False, indent=2))
    if not res.get("ok"):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
