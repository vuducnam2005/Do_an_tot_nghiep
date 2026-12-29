"""Controlled, deterministic, batch-checkpointed synthetic retail dataset generator & importer.

Generates realistic multi-customer, multi-item commerce & retail history strictly classified as
`DEMO_SYNTHETIC_DATA` (with `environment_mode='SANDBOX_TEST'` and `selected_payment_method='SYNTHETIC_THESIS_FIXTURE'`)
so all Retail Analytics, Customer RFM/Cohort/K-Means, Product Recommender, Marketing Attribution,
Bronze->Silver->Gold Lakehouse, ML Forecasting, and Grounded AI workflows operate on verified,
reconciled PostgreSQL data WITHOUT ever touching live inventory, real accounts, or real payment queues.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import json
import math
from pathlib import Path
import random
import secrets
from typing import Any

from argon2 import PasswordHasher
from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

from app.core.config import REPO_ROOT, Settings
from app.db.session import session_scope
from app.modules.audit.writer import record_central_audit_event
from app.modules.auth.models import AuthUser
from app.modules.commerce.models import (
    CommerceBranchListing,
    CommerceOrder,
    CommerceOrderEvent,
    CommerceOrderItem,
    CommerceProductProfile,
    CommerceStoreConfig,
    StorefrontCustomerAccount,
    StorefrontCustomerAddress,
)
from app.modules.commerce.pricing_engine import (
    LoadedCampaign,
    load_active_sale_campaigns,
    resolve_product_pricing,
    round_vnd,
)
from app.modules.commerce.search_utils import invalidate_catalog_cache
from app.modules.commerce.shipping_service import (
    calculate_delivery_fee_vnd,
    compute_geodesic_distance_m,
    effective_service_radius_m,
    get_or_create_active_shipping_policy,
)
from app.modules.customers.models import (
    CustomerOrderLink,
    CustomerPiiIdentity,
    CustomerProfile,
)
from app.modules.customers.service import mask_email_value
from app.modules.marketing.models import MarketingCampaign, MarketingOrderAttribution
from app.modules.organization.models import OrgLocation
from app.modules.products.models import Product, ProductCategory
from app.modules.sales.models import (
    SalesImportBatch,
    SalesImportJob,
    SalesOrder,
    SalesOrderItem,
    SalesPublishState,
)
from app.modules.sales.profiles import resolve_sales_source_profile
from app.modules.sales.worker import SalesImportWorker
from app.modules.tenant.models import Tenant

VIETNAM_TZ = timezone(timedelta(hours=7))
GENERATOR_VERSION = "1.0.0"
DEFAULT_DATASET_CODE = "THESIS150_4500_V1"
DEFAULT_RUN_ID = "synrun_20261219_v1"
DEFAULT_SEED = 20261219
SYNTHETIC_PAYMENT_METHOD = "SYNTHETIC_THESIS_FIXTURE"
SYNTHETIC_DATA_CLASSIFICATION = "DEMO_SYNTHETIC_DATA"

# Authentic diverse Vietnamese name pools (deterministic unique combinations; never real scraped PII)
_SURNAMES: tuple[str, ...] = (
    "Nguyễn", "Trần", "Lê", "Phạm", "Hoàng", "Huỳnh", "Phan", "Vũ", "Võ", "Đặng",
    "Bùi", "Đỗ", "Hồ", "Ngô", "Dương", "Lý", "Đinh", "Mai", "Trịnh", "Tạ", "Cao", "Lương",
)
_MALE_MIDDLES: tuple[str, ...] = (
    "Văn", "Minh", "Đức", "Quốc", "Anh", "Quang", "Hữu", "Xuân", "Thanh", "Tuấn", "Gia", "Trung", "Công", "Hoài",
)
_MALE_GIVENS: tuple[str, ...] = (
    "Hùng", "Nam", "Tuấn", "Dũng", "Hoàng", "Long", "Khánh", "Kiên", "Thành", "Đạt",
    "Hải", "Sơn", "Bình", "Cường", "Tùng", "Phong", "Thắng", "Hiếu", "Việt", "Khoa",
    "Lâm", "Tài", "Nghĩa", "Phúc", "Quân", "Huy", "Trọng", "Chính", "Toàn", "Thịnh",
)
_FEMALE_MIDDLES: tuple[str, ...] = (
    "Thị", "Ngọc", "Minh", "Thu", "Thanh", "Hồng", "Phương", "Khánh", "Bích", "Kim", "Thùy", "Lan", "Hoàng", "Mai",
)
_FEMALE_GIVENS: tuple[str, ...] = (
    "Linh", "Anh", "Trang", "Hương", "Thảo", "Ngọc", "Hà", "Mai", "Lan", "Yến",
    "Huyền", "Quỳnh", "Vy", "Nhi", "Tâm", "Phương", "Nhung", "Dung", "Hiền", "Loan",
    "Oanh", "Thúy", "Chi", "Vân", "Hạnh", "Nga", "Tuyết", "Diễm", "Kiều", "Ánh",
)

# Hanoi district/ward anchors mapped to existing 5 active Hanoi store codes (HN01..HN05)
# Coordinates are synthetic offsets within each store's service radius (strictly marked UNVERIFIED, never VietMap)
_HANOI_DISTRICT_ANCHORS: dict[str, list[tuple[str, str, str]]] = {
    "HN01": [
        ("Quận Hà Đông", "Phường Phú Lãm", "Phố Xốm"),
        ("Quận Hà Đông", "Phường Phú Lương", "Đường Quang Trung"),
        ("Quận Hà Đông", "Phường Kiến Hưng", "Đường Phúc La"),
        ("Quận Hà Đông", "Phường Văn Quán", "Đường Nguyễn Khuyến"),
        ("Huyện Thanh Oai", "Xã Cự Khê", "KĐT Thanh Hà"),
    ],
    "HN02": [
        ("Quận Cầu Giấy", "Phường Trung Hòa", "Đường Trần Duy Hưng"),
        ("Quận Thanh Xuân", "Phường Nhân Chính", "Đường Lê Văn Lương"),
        ("Quận Đống Đa", "Phường Láng Hạ", "Đường Nguyễn Chí Thanh"),
        ("Quận Nam Từ Liêm", "Phường Mễ Trì", "Đường Đỗ Đức Dục"),
        ("Quận Thanh Xuân", "Phường Thanh Xuân Trung", "Đường Nguyễn Trãi"),
    ],
    "HN03": [
        ("Quận Đống Đa", "Phường Láng Hạ", "Phố Huỳnh Thúc Kháng"),
        ("Quận Ba Đình", "Phường Thành Công", "Đường Nguyên Hồng"),
        ("Quận Đống Đa", "Phường Ô Chợ Dừa", "Đường Xã Đàn"),
        ("Quận Ba Đình", "Phường Giảng Võ", "Phố Kim Mã"),
        ("Quận Đống Đa", "Phường Trung Liệt", "Phố Thái Hà"),
    ],
    "HN04": [
        ("Quận Cầu Giấy", "Phường Quan Hoa", "Đường Cầu Giấy"),
        ("Quận Cầu Giấy", "Phường Dịch Vọng", "Đường Xuân Thủy"),
        ("Quận Cầu Giấy", "Phường Nghĩa Tân", "Đường Hoàng Quốc Việt"),
        ("Quận Bắc Từ Liêm", "Phường Cổ Nhuế 1", "Đường Phạm Văn Đồng"),
        ("Quận Ba Đình", "Phường Cống Vị", "Đường Đào Tấn"),
    ],
    "HN05": [
        ("Quận Hai Bà Trưng", "Phường Minh Khai", "Phố Minh Khai"),
        ("Quận Hai Bà Trưng", "Phường Vĩnh Tuy", "Đường Lạc Trung"),
        ("Quận Hoàng Mai", "Phường Mai Động", "Đường Tam Trinh"),
        ("Quận Hai Bà Trưng", "Phường Bạch Mai", "Phố Bạch Mai"),
        ("Quận Hoàng Mai", "Phường Tân Mai", "Đường Trương Định"),
    ],
}

# Unequal realistic branch weights (HN02 > HN04 > HN03 > HN05 > HN01)
_BRANCH_TARGET_WEIGHTS: dict[str, float] = {
    "HN02": 0.26,
    "HN04": 0.23,
    "HN03": 0.20,
    "HN05": 0.18,
    "HN01": 0.13,
}

# Co-purchase category affinities (drives authentic Market Basket lift in Product Recommender)
_BASKET_TEMPLATES: tuple[dict[str, Any], ...] = (
    {
        "name": "breakfast_dairy",
        "weight": 0.20,
        "core_categories": ("Sữa và sản phẩm sữa", "Sữa chua, Phô mai & Bánh tươi", "Trà và cà phê"),
        "companion_categories": ("Bánh kẹo", "Đồ uống", "Mì và thực phẩm ăn liền"),
    },
    {
        "name": "family_pantry",
        "weight": 0.25,
        "core_categories": ("Gạo và ngũ cốc đóng gói", "Gia vị", "Thực phẩm khô"),
        "companion_categories": ("Đồ hộp", "Xốt nấu ăn & Gia vị lẩu", "Mì và thực phẩm ăn liền"),
    },
    {
        "name": "hotpot_dinner",
        "weight": 0.18,
        "core_categories": ("Xốt nấu ăn & Gia vị lẩu", "Thực phẩm đông lạnh & Chế biến", "Đồ uống"),
        "companion_categories": ("Mì và thực phẩm ăn liền", "Gia vị", "Bia & Đồ uống tiệc"),
    },
    {
        "name": "weekend_party",
        "weight": 0.14,
        "core_categories": ("Bia & Đồ uống tiệc", "Bánh kẹo", "Đồ uống"),
        "companion_categories": ("Thực phẩm đông lạnh & Chế biến", "Đồ hộp"),
    },
    {
        "name": "household_care",
        "weight": 0.13,
        "core_categories": ("Vệ sinh gia đình", "Chăm sóc cá nhân"),
        "companion_categories": ("Đồ gia dụng nhỏ", "Mẹ và Bé"),
    },
    {
        "name": "specialty_wellness",
        "weight": 0.10,
        "core_categories": ("Sức khỏe & Thực phẩm bổ sung", "Mẹ và Bé", "Thú cưng & Văn phòng phẩm"),
        "companion_categories": ("Sữa và sản phẩm sữa", "Chăm sóc cá nhân", "Đồ gia dụng nhỏ"),
    },
)

# Internal simulation personas (used ONLY for realistic synthetic generation, never stored as real demographics)
@dataclass(frozen=True)
class PersonaSpec:
    code: str
    label_vi: str
    customer_share: float
    min_orders: int
    max_orders: int
    min_items: int
    max_items: int
    multipack_bias: float
    delivery_prob: float
    preferred_templates: tuple[str, ...]
    qty_max_single: int
    qty_max_multipack: int


_PERSONA_SPECS: tuple[PersonaSpec, ...] = (
    PersonaSpec(
        code="OCCASIONAL_LIGHT",
        label_vi="Khách mua không thường xuyên (giỏ nhỏ)",
        customer_share=0.20,  # 30 customers
        min_orders=1,
        max_orders=4,
        min_items=1,
        max_items=3,
        multipack_bias=0.18,
        delivery_prob=0.52,
        preferred_templates=("breakfast_dairy", "weekend_party", "specialty_wellness"),
        qty_max_single=2,
        qty_max_multipack=1,
    ),
    PersonaSpec(
        code="PERIODIC_CONVENIENCE",
        label_vi="Khách quay lại định kỳ (sữa, ăn sáng, đồ uống)",
        customer_share=0.20,  # 30 customers
        min_orders=10,
        max_orders=22,
        min_items=2,
        max_items=5,
        multipack_bias=0.30,
        delivery_prob=0.58,
        preferred_templates=("breakfast_dairy", "weekend_party", "hotpot_dinner"),
        qty_max_single=3,
        qty_max_multipack=1,
    ),
    PersonaSpec(
        code="FAMILY_GROCERY",
        label_vi="Khách mua giỏ gia đình (thực phẩm thiết yếu & gia vị)",
        customer_share=0.24,  # 36 customers
        min_orders=22,
        max_orders=46,
        min_items=4,
        max_items=9,
        multipack_bias=0.45,
        delivery_prob=0.68,
        preferred_templates=("family_pantry", "hotpot_dinner", "household_care", "breakfast_dairy"),
        qty_max_single=4,
        qty_max_multipack=2,
    ),
    PersonaSpec(
        code="HIGH_FREQ_MINI",
        label_vi="Khách trung thành mua thường xuyên (giỏ vừa/nhỏ — dẫn đầu số đơn)",
        customer_share=0.14,  # 21 customers
        min_orders=54,
        max_orders=96,
        min_items=1,
        max_items=4,
        multipack_bias=0.20,
        delivery_prob=0.50,
        preferred_templates=("breakfast_dairy", "hotpot_dinner", "weekend_party"),
        qty_max_single=2,
        qty_max_multipack=1,
    ),
    PersonaSpec(
        code="BULK_HIGH_TICKET",
        label_vi="Khách mua giỏ lớn & đa quy cách (dẫn đầu tổng chi tiêu)",
        customer_share=0.10,  # 15 customers
        min_orders=24,
        max_orders=44,
        min_items=6,
        max_items=10,
        multipack_bias=0.82,
        delivery_prob=0.78,
        preferred_templates=("weekend_party", "family_pantry", "household_care", "hotpot_dinner"),
        qty_max_single=5,
        qty_max_multipack=4,
    ),
    PersonaSpec(
        code="NICHE_SPECIALTY",
        label_vi="Khách chuyên nhóm hàng (mẹ & bé, chăm sóc, sức khỏe, gia dụng)",
        customer_share=0.12,  # 18 customers
        min_orders=16,
        max_orders=42,
        min_items=2,
        max_items=7,
        multipack_bias=0.38,
        delivery_prob=0.65,
        preferred_templates=("specialty_wellness", "household_care", "breakfast_dairy", "family_pantry"),
        qty_max_single=3,
        qty_max_multipack=2,
    ),
)


@dataclass(frozen=True)
class GeneratorConfig:
    source_namespace: str = "student_retail_v2_1"
    dataset_code: str = DEFAULT_DATASET_CODE
    run_id: str = DEFAULT_RUN_ID
    customer_count: int = 150
    order_count: int = 4500
    window_days: int = 180
    end_date: date | None = None  # defaults to yesterday in Asia/Ho_Chi_Minh
    seed: int = DEFAULT_SEED
    batch_size: int = 200
    actor_label: str = "admin_generator"
    checkpoint_path: Path | None = None
    manifest_path: Path | None = None

    def resolved_end_date(self) -> date:
        if self.end_date is not None:
            return self.end_date
        return datetime.now(VIETNAM_TZ).date() - timedelta(days=1)

    def resolved_start_date(self) -> date:
        return self.resolved_end_date() - timedelta(days=self.window_days - 1)


@dataclass
class CatalogSkuInfo:
    product_id: int
    sku: str
    product_name: str
    category: str
    unit: str
    pack_spec: str
    selling_price_vnd: Decimal
    cost_price_vnd: Decimal | None
    tax_rate_pct: Decimal
    min_order_qty: int
    max_order_qty: int
    is_multipack: bool
    popularity_weight: float = 1.0


@dataclass
class StoreInfo:
    id: int
    public_id: str
    location_code: str
    location_name: str
    address: str
    latitude: float
    longitude: float
    service_radius_m: int
    delivery_enabled: bool
    pickup_enabled: bool
    weight: float


@dataclass
class PlannedCustomer:
    seq: int
    external_customer_ref: str
    customer_code: str
    email: str
    full_name: str
    persona_code: str
    home_store_code: str
    target_order_count: int
    registered_at: datetime
    favorite_skus: list[str]
    address_district: str
    address_ward: str
    address_street: str
    address_lat: float
    address_lng: float
    recipient_phone_test: str


@dataclass
class PlannedOrderLine:
    product_id: int
    sku: str
    product_name: str
    category: str
    unit: str
    quantity: int
    original_unit_price_vnd: Decimal
    unit_price_vnd: Decimal
    promo_discount_pct: Decimal
    promo_discount_vnd: Decimal
    applied_campaign_id: int | None
    applied_campaign_code: str | None
    line_subtotal_vnd: Decimal
    line_discount_vnd: Decimal
    line_tax_vnd: Decimal
    line_net_vnd: Decimal
    unit_cost_snapshot: Decimal | None
    line_cogs: Decimal | None
    line_gross_profit: Decimal | None
    cost_basis_source: str


@dataclass
class PlannedOrder:
    seq: int
    order_code: str
    idempotency_key: str
    payment_record_id: str
    customer_seq: int
    location_id: int
    location_code: str
    fulfillment_mode: str
    fulfillment_status: str
    checkout_source: str
    order_date: date
    created_at: datetime
    paid_at: datetime
    completed_at: datetime
    distance_m: int
    chargeable_extra_km: int
    shipping_fee_vnd: Decimal
    shipping_policy_version: int
    subtotal_vnd: Decimal
    discount_vnd: Decimal
    tax_vnd: Decimal
    total_payable_vnd: Decimal
    merchandise_net_revenue_vnd: Decimal
    lines: list[PlannedOrderLine]


@dataclass
class DatasetPlan:
    config: GeneratorConfig
    start_date: date
    end_date: date
    stores: list[StoreInfo]
    catalog_size: int
    customers: list[PlannedCustomer]
    orders: list[PlannedOrder]
    assumptions: list[str] = field(default_factory=list)
    summary: dict[str, Any] = field(default_factory=dict)


def _is_multipack_sku(sku: str, unit: str, pack_spec: str) -> bool:
    u = (unit or "").strip().lower()
    p = (pack_spec or "").strip().lower()
    if u in ("lốc", "thùng", "combo", "bộ"):
        return True
    if any(tok in p for tok in ("lốc ", "thùng ", "combo ", "bộ ")):
        return True
    if "-V" in sku.upper():
        return True
    return False


def _generate_unique_vietnamese_names(rng: random.Random, count: int) -> list[str]:
    names: list[str] = []
    seen: set[str] = set()
    attempts = 0
    while len(names) < count and attempts < count * 50:
        attempts += 1
        surname = rng.choice(_SURNAMES)
        is_female = rng.random() < 0.54
        if is_female:
            mid = rng.choice(_FEMALE_MIDDLES)
            giv = rng.choice(_FEMALE_GIVENS)
        else:
            mid = rng.choice(_MALE_MIDDLES)
            giv = rng.choice(_MALE_GIVENS)
        if mid == giv or surname == giv:
            continue
        full = f"{surname} {mid} {giv}"
        if full not in seen:
            seen.add(full)
            names.append(full)
    if len(names) < count:
        raise RuntimeError(f"Could only generate {len(names)} unique Vietnamese names (needed {count}).")
    return names


def _allocate_persona_customer_counts(total_customers: int) -> list[tuple[PersonaSpec, int]]:
    raw = [(spec, spec.customer_share * total_customers) for spec in _PERSONA_SPECS]
    counts = [(spec, max(1, int(math.floor(val)))) for spec, val in raw]
    diff = total_customers - sum(c for _, c in counts)
    # Distribute remainder by largest fractional part
    remainders = sorted(
        range(len(_PERSONA_SPECS)),
        key=lambda i: (raw[i][1] - math.floor(raw[i][1])),
        reverse=True,
    )
    out = list(counts)
    idx = 0
    while diff != 0:
        i = remainders[idx % len(remainders)]
        spec, cur = out[i]
        if diff > 0:
            out[i] = (spec, cur + 1)
            diff -= 1
        elif cur > 1:
            out[i] = (spec, cur - 1)
            diff += 1
        idx += 1
    return out


def _allocate_exact_order_counts(
    rng: random.Random,
    personas: list[PersonaSpec],
    target_total: int,
) -> list[int]:
    """Allocate non-uniform order counts across customers summing to EXACTLY target_total."""
    n = len(personas)
    if target_total < n:
        raise ValueError(f"order_count ({target_total}) must be >= customer_count ({n}).")

    # Initial skewed draw within persona bounds
    counts: list[int] = []
    min_bounds: list[int] = []
    max_bounds: list[int] = []
    scale = target_total / 4500.0

    for spec in personas:
        lo = max(1, int(round(spec.min_orders * scale))) if target_total < 1500 else spec.min_orders
        hi = max(lo + 1, int(round(spec.max_orders * scale))) if target_total < 1500 else spec.max_orders
        if spec.code == "OCCASIONAL_LIGHT":
            lo = 1
            hi = max(2, min(4, hi))
        min_bounds.append(lo)
        max_bounds.append(hi)
        # Beta-like skew so customers within each persona are diverse
        u = rng.betavariate(1.4, 2.2)
        c = lo + int(round(u * (hi - lo)))
        counts.append(max(lo, min(hi, c)))

    # Pin ~half of OCCASIONAL_LIGHT customers to EXACTLY 1 order so one-time buyers are guaranteed (~10%)
    occ_indices = [i for i, p in enumerate(personas) if p.code == "OCCASIONAL_LIGHT"]
    pinned_one_time: set[int] = set(occ_indices[: max(1, len(occ_indices) // 2)])
    for i in pinned_one_time:
        counts[i] = 1
        min_bounds[i] = 1
        max_bounds[i] = 1

    # Guarantee distinct Top-Order-Count champion in HIGH_FREQ_MINI (well above BULK_HIGH_TICKET max)
    hf_indices = [i for i, p in enumerate(personas) if p.code == "HIGH_FREQ_MINI"]
    if hf_indices and target_total >= 500:
        top_hf = hf_indices[0]
        counts[top_hf] = max_bounds[top_hf]

    # Adjust iteratively to hit target_total exactly while respecting bounds (never touching pinned 1-time buyers)
    safety = 0
    while sum(counts) != target_total and safety < 200_000:
        safety += 1
        diff = target_total - sum(counts)
        if diff > 0:
            cands = [i for i in range(n) if i not in pinned_one_time and counts[i] < max_bounds[i]]
            if not cands:
                # Gently lift upper bounds on loyal/family cohorts if small/large custom target
                for i in range(n):
                    if i not in pinned_one_time and personas[i].code != "OCCASIONAL_LIGHT":
                        max_bounds[i] += 5
                cands = [i for i in range(n) if i not in pinned_one_time and counts[i] < max_bounds[i]]
            pick = rng.choice(cands)
            counts[pick] += 1
        else:
            cands = [i for i in range(n) if i not in pinned_one_time and counts[i] > min_bounds[i]]
            if not cands:
                for i in range(n):
                    if i not in pinned_one_time:
                        min_bounds[i] = max(1, min_bounds[i] - 1)
                cands = [i for i in range(n) if i not in pinned_one_time and counts[i] > min_bounds[i]]
            pick = rng.choice(cands)
            counts[pick] -= 1

    assert sum(counts) == target_total, f"Failed to allocate exact {target_total} orders (got {sum(counts)})"
    return counts


def _seasonal_category_multiplier(cat_name: str, month: int) -> float:
    c = cat_name.lower()
    if month in (6, 7, 8):  # Summer peak for drinks, beer, yogurt
        if "bia" in c or "đồ uống" in c or "sữa chua" in c:
            return 1.32
        if "xốt" in c or "lẩu" in c:
            return 0.85
    elif month == 9:  # Back to school
        if "sữa" in c or "bánh kẹo" in c or "mì" in c or "văn phòng" in c:
            return 1.24
    elif month in (10, 11):  # Cooler autumn home cooking
        if "xốt" in c or "lẩu" in c or "gia vị" in c or "thực phẩm khô" in c or "đông lạnh" in c:
            return 1.26
    elif month == 12:  # Festive year-end & active Sale window
        if "bia" in c or "bánh kẹo" in c or "gạo" in c or "sữa" in c or "đồ uống" in c:
            return 1.30
    return 1.0


def _build_daily_weights(rng: random.Random, start_date: date, end_date: date) -> list[tuple[date, float]]:
    days: list[tuple[date, float]] = []
    cur = start_date
    idx = 0
    total_days = (end_date - start_date).days + 1
    while cur <= end_date:
        wd = cur.weekday()  # 0=Mon .. 6=Sun
        dow_mult = (0.87, 0.89, 0.93, 0.95, 1.12, 1.28, 1.24)[wd]
        dom = cur.day
        payday_mult = 1.13 if (dom <= 5 or 15 <= dom <= 18) else 0.97
        # Mild organic seasonal wave + late-period retail momentum (not robotic linear growth)
        progress = idx / max(1, total_days - 1)
        macro_mult = 0.92 + 0.16 * progress + 0.08 * math.sin(2.0 * math.pi * idx / 29.0)
        # Active Dec 17-18 promo window natural lift
        promo_mult = 1.22 if cur >= date(2026, 12, 17) else 1.0
        noise = math.exp(rng.gauss(0.0, 0.16))
        noise = max(0.62, min(1.55, noise))
        days.append((cur, dow_mult * payday_mult * macro_mult * promo_mult * noise))
        cur += timedelta(days=1)
        idx += 1
    return days


def _sample_intraday_time_vn(rng: random.Random, order_date: date) -> datetime:
    """Sample realistic intraday time inside Hanoi store operating hours (07:40–20:35 VN) with morning/evening peaks."""
    r = rng.random()
    if r < 0.34:
        # Morning grocery rush 08:15–11:30
        minute_of_day = int(rng.triangular(495, 690, 575))
    elif r < 0.56:
        # Midday / afternoon 11:31–16:30
        minute_of_day = int(rng.triangular(691, 990, 840))
    else:
        # Evening after-work peak 16:31–20:25
        minute_of_day = int(rng.triangular(991, 1225, 1110))
    sec = rng.randint(0, 59)
    h, m = divmod(max(460, min(1225, minute_of_day)), 60)
    return datetime(order_date.year, order_date.month, order_date.day, h, m, sec, tzinfo=VIETNAM_TZ)


def _offset_lat_lng(store_lat: float, store_lng: float, dist_km: float, bearing_rad: float) -> tuple[float, float]:
    # 1 deg lat ~ 111.32 km; 1 deg lng ~ 111.32 * cos(lat) km
    d_lat = (dist_km * math.cos(bearing_rad)) / 111.32
    d_lng = (dist_km * math.sin(bearing_rad)) / (111.32 * math.cos(math.radians(store_lat)))
    return round(store_lat + d_lat, 6), round(store_lng + d_lng, 6)


def load_active_stores_and_catalog(
    session: Session,
    *,
    source_namespace: str,
) -> tuple[list[StoreInfo], list[CatalogSkuInfo], dict[int, set[int]], Any]:
    """Inventory real active Hanoi online stores, published SKUs, branch listings, and active shipping policy."""
    policy = get_or_create_active_shipping_policy(session, source_namespace=source_namespace)
    loc_rows = list(
        session.scalars(
            select(OrgLocation)
            .where(
                OrgLocation.source_namespace == source_namespace,
                OrgLocation.status == "ACTIVE",
                OrgLocation.location_type == "STORE",
                OrgLocation.is_system_unknown.is_(False),
            )
            .order_by(OrgLocation.location_code.asc())
        ).all()
    )
    cfg_map = {
        int(c.location_id): c
        for c in session.scalars(
            select(CommerceStoreConfig).where(CommerceStoreConfig.source_namespace == source_namespace)
        ).all()
    }
    stores: list[StoreInfo] = []
    for loc in loc_rows:
        cfg = cfg_map.get(int(loc.id))
        if cfg is not None and not cfg.is_online_enabled:
            continue
        eff_rad = effective_service_radius_m(policy, cfg)
        lat = float(loc.latitude) if loc.latitude is not None else 21.0142
        lng = float(loc.longitude) if loc.longitude is not None else 105.8042
        stores.append(
            StoreInfo(
                id=int(loc.id),
                public_id=loc.public_id,
                location_code=loc.location_code,
                location_name=loc.location_name,
                address=loc.normalized_address or loc.address or f"{loc.location_name}, Hà Nội",
                latitude=lat,
                longitude=lng,
                service_radius_m=eff_rad,
                delivery_enabled=bool(cfg.delivery_enabled) if cfg is not None else True,
                pickup_enabled=bool(cfg.pickup_enabled) if cfg is not None else True,
                weight=_BRANCH_TARGET_WEIGHTS.get(loc.location_code, 0.20),
            )
        )
    if not stores:
        raise RuntimeError(f"No active online STORE locations found in namespace '{source_namespace}'.")

    # Normalize weights across actual active stores
    w_sum = sum(s.weight for s in stores)
    for s in stores:
        s.weight = s.weight / w_sum

    # Load published online active catalog with categories and profiles
    cat_map = {
        int(c.id): c.name
        for c in session.scalars(
            select(ProductCategory).where(ProductCategory.source_namespace == source_namespace)
        ).all()
    }
    prod_rows = session.execute(
        select(Product, CommerceProductProfile)
        .join(
            CommerceProductProfile,
            (CommerceProductProfile.product_id == Product.id)
            & (CommerceProductProfile.source_namespace == Product.source_namespace),
        )
        .where(
            Product.source_namespace == source_namespace,
            Product.status == "ACTIVE",
            CommerceProductProfile.is_published_online.is_(True),
        )
        .order_by(Product.id.asc())
    ).all()

    catalog: list[CatalogSkuInfo] = []
    for prod, prof in prod_rows:
        cat_name = cat_map.get(int(prod.category_id), "Khác") if prod.category_id else "Khác"
        sell = round_vnd(Decimal(str(prod.selling_price or 0)))
        if sell <= 0:
            continue
        cost = (
            Decimal(str(prod.cost_price)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            if prod.cost_price is not None and Decimal(str(prod.cost_price)) > 0
            else None
        )
        catalog.append(
            CatalogSkuInfo(
                product_id=int(prod.id),
                sku=prod.external_product_id,
                product_name=prod.product_name,
                category=cat_name,
                unit=prod.unit or "chiếc",
                pack_spec=prod.pack_spec or prod.unit or "chiếc",
                selling_price_vnd=sell,
                cost_price_vnd=cost,
                tax_rate_pct=Decimal(str(prof.tax_rate_pct or 0)),
                min_order_qty=max(1, int(prof.min_order_qty or 1)),
                max_order_qty=max(1, int(prof.max_order_qty or 50)),
                is_multipack=_is_multipack_sku(prod.external_product_id, prod.unit or "", prod.pack_spec or ""),
            )
        )
    if not catalog:
        raise RuntimeError(f"No published ACTIVE products found in namespace '{source_namespace}'.")

    # Map listed product_ids per store (respecting CommerceBranchListing.is_listed)
    store_ids = {s.id for s in stores}
    listed_by_store: dict[int, set[int]] = defaultdict(set)
    for bl in session.scalars(
        select(CommerceBranchListing).where(
            CommerceBranchListing.source_namespace == source_namespace,
            CommerceBranchListing.location_id.in_(store_ids),
            CommerceBranchListing.is_listed.is_(True),
        )
    ).all():
        listed_by_store[int(bl.location_id)].add(int(bl.product_id))

    # Fallback if a store has no explicit listing rows yet (e.g., minimal test fixtures)
    all_cat_pids = {c.product_id for c in catalog}
    for s in stores:
        if not listed_by_store[s.id]:
            listed_by_store[s.id] = set(all_cat_pids)

    return stores, catalog, listed_by_store, policy


def build_synthetic_dataset_plan(
    session: Session,
    *,
    config: GeneratorConfig,
) -> DatasetPlan:
    """Deterministically plan 150 customers and N (default 4,500) orders with full Pricing Engine & Shipping Policy math."""
    rng = random.Random(config.seed)
    start_date = config.resolved_start_date()
    end_date = config.resolved_end_date()
    today_vn = datetime.now(VIETNAM_TZ).date()
    if end_date >= today_vn:
        raise ValueError(f"end_date ({end_date}) must be strictly before today ({today_vn}) in Asia/Ho_Chi_Minh.")

    stores, catalog, listed_by_store, policy = load_active_stores_and_catalog(
        session, source_namespace=config.source_namespace
    )
    store_by_code = {s.location_code: s for s in stores}
    sku_by_code = {c.sku: c for c in catalog}

    # Assign power-law SKU popularity weights within each category (creates distinct fast-movers & slow-movers)
    cat_to_skus: dict[str, list[CatalogSkuInfo]] = defaultdict(list)
    for item in catalog:
        cat_to_skus[item.category].append(item)

    for cat_name, items in cat_to_skus.items():
        shuffled = list(items)
        rng.shuffle(shuffled)
        for rank_idx, sku_item in enumerate(shuffled, start=1):
            # Zipf-like decay: top items ~12-18x more frequent than tail items
            base_w = 1.0 / ((rank_idx + 1.5) ** 0.85)
            # Single-unit affordable staples get a volume lift so top-units != top-revenue
            if not sku_item.is_multipack and sku_item.selling_price_vnd <= Decimal("45000"):
                base_w *= 1.35
            sku_item.popularity_weight = round(base_w, 6)

    # 1. Build 150 diverse Vietnamese customers with persona assignments & exact order counts
    persona_alloc = _allocate_persona_customer_counts(config.customer_count)
    personas_list: list[PersonaSpec] = []
    for spec, cnt in persona_alloc:
        personas_list.extend([spec] * cnt)
    rng.shuffle(personas_list)

    order_counts = _allocate_exact_order_counts(rng, personas_list, config.order_count)
    full_names = _generate_unique_vietnamese_names(rng, config.customer_count)
    store_codes = [s.location_code for s in stores]
    store_weights = [s.weight for s in stores]
    template_by_name = {t["name"]: t for t in _BASKET_TEMPLATES}

    planned_customers: list[PlannedCustomer] = []
    for idx in range(1, config.customer_count + 1):
        spec = personas_list[idx - 1]
        home_code = rng.choices(store_codes, weights=store_weights, k=1)[0]
        home_store = store_by_code[home_code]

        # Pick 5-9 favorite SKUs aligned to persona templates
        fav_pool: list[CatalogSkuInfo] = []
        for tname in spec.preferred_templates:
            tpl = template_by_name[tname]
            for cname in tpl["core_categories"]:
                fav_pool.extend(cat_to_skus.get(cname, []))
        if not fav_pool:
            fav_pool = list(catalog)
        fav_weights = [
            it.popularity_weight * (2.2 if (it.is_multipack and spec.multipack_bias > 0.6) else 1.0)
            for it in fav_pool
        ]
        fav_count = min(len(fav_pool), rng.randint(5, 9))
        fav_skus: list[str] = []
        seen_fav: set[str] = set()
        for _ in range(fav_count * 6):
            if len(fav_skus) >= fav_count:
                break
            pick = rng.choices(fav_pool, weights=fav_weights, k=1)[0]
            if pick.sku not in seen_fav:
                seen_fav.add(pick.sku)
                fav_skus.append(pick.sku)

        # Synthetic Hanoi address within 0.8–11.5 km of home store (mix of free <=5km and paid >5km deliveries)
        anchors = _HANOI_DISTRICT_ANCHORS.get(home_code) or [
            ("Quận Cầu Giấy", "Phường Dịch Vọng", "Đường Xuân Thủy")
        ]
        dist_name, ward_name, street_base = rng.choice(anchors)
        house_no = rng.randint(12, 268)
        alley = f"Ngõ {rng.randint(2, 95)} " if rng.random() < 0.45 else ""
        street_addr = f"Số {house_no}, {alley}{street_base}"
        # ~58% within free 5km radius (0.8-4.7 km), ~42% in paid 5.3-11.8 km band (strictly inside 25km max radius)
        max_km = max(3.0, min(11.8, (home_store.service_radius_m - 1000) / 1000.0))
        if rng.random() < 0.58:
            dist_km = rng.uniform(0.8, min(4.7, max_km))
        else:
            dist_km = rng.uniform(min(5.2, max_km), max_km)
        bearing = rng.uniform(0.0, 2.0 * math.pi)
        addr_lat, addr_lng = _offset_lat_lng(home_store.latitude, home_store.longitude, dist_km, bearing)

        # Placeholder registration timestamp (refined strictly before customer's earliest order below)
        reg_dt = datetime.combine(start_date - timedelta(days=rng.randint(2, 35)), time(9, 15, 0), tzinfo=VIETNAM_TZ)

        planned_customers.append(
            PlannedCustomer(
                seq=idx,
                external_customer_ref=f"{config.dataset_code}:CUST-{idx:03d}",
                customer_code=f"TH{idx:04d}",
                email=f"kh{idx:03d}.{config.dataset_code.lower()}@example.test",
                full_name=full_names[idx - 1],
                persona_code=spec.code,
                home_store_code=home_code,
                target_order_count=order_counts[idx - 1],
                registered_at=reg_dt,
                favorite_skus=fav_skus,
                address_district=dist_name,
                address_ward=ward_name,
                address_street=street_addr,
                address_lat=addr_lat,
                address_lng=addr_lng,
                recipient_phone_test=f"TEST-{config.dataset_code[:6]}-{idx:04d}",
            )
        )

    # 2. Sample order dates for all orders with realistic daily/weekly/seasonal patterns
    # Ensure every single day in the 180-day window gets orders (smooth continuous series for ML forecasting)
    daily_weights = _build_daily_weights(rng, start_date, end_date)
    all_dates = [d for d, _ in daily_weights]
    day_w = [w for _, w in daily_weights]

    # Assign cohort entry windows so customers join across the 180 days (creates rich monthly Cohort Retention!)
    # ~55% active from start (Month 1), ~45% acquired progressively across Months 2..6
    cust_active_start: dict[int, date] = {}
    cust_active_end: dict[int, date] = {}
    for cust in planned_customers:
        if cust.persona_code in ("HIGH_FREQ_MINI", "BULK_HIGH_TICKET"):
            entry_offset = rng.randint(0, 20)
            leave_offset = 0  # loyal stay active through end
        elif cust.persona_code == "FAMILY_GROCERY":
            entry_offset = rng.randint(0, 45)
            leave_offset = rng.randint(0, 15) if rng.random() < 0.2 else 0
        elif cust.persona_code == "OCCASIONAL_LIGHT":
            # Mix of early-lapsed (hibernating/at-risk) and recent first-time/new-promising
            if rng.random() < 0.45:
                entry_offset = rng.randint(0, 40)
                leave_offset = rng.randint(65, 125)
            elif rng.random() < 0.70:
                entry_offset = rng.randint(120, max(125, config.window_days - 10))
                leave_offset = 0
            else:
                entry_offset = rng.randint(45, 110)
                leave_offset = rng.randint(15, 50)
        else:
            entry_offset = rng.randint(0, 85)
            leave_offset = rng.randint(0, 40) if rng.random() < 0.25 else 0

        s_d = min(end_date, start_date + timedelta(days=entry_offset))
        e_d = max(s_d, end_date - timedelta(days=leave_offset))
        cust_active_start[cust.seq] = s_d
        cust_active_end[cust.seq] = e_d

    # Draw exact dates per customer inside their active lifecycle window weighted by global daily_weights
    customer_order_dates: dict[int, list[date]] = {}
    date_to_weight = dict(daily_weights)
    for cust in planned_customers:
        s_d = cust_active_start[cust.seq]
        e_d = cust_active_end[cust.seq]
        elig_dates = [d for d in all_dates if s_d <= d <= e_d]
        if not elig_dates:
            elig_dates = [s_d]
        elig_w = [date_to_weight[d] for d in elig_dates]
        drawn = sorted(rng.choices(elig_dates, weights=elig_w, k=cust.target_order_count))
        customer_order_dates[cust.seq] = drawn

        # Guarantee customer registration strictly precedes their first order by 1..28 days
        first_ord_date = drawn[0]
        reg_days_before = rng.randint(1, 28)
        reg_date = first_ord_date - timedelta(days=reg_days_before)
        reg_h = rng.randint(8, 20)
        reg_m = rng.randint(0, 59)
        cust.registered_at = datetime(
            reg_date.year, reg_date.month, reg_date.day, reg_h, reg_m, rng.randint(0, 59), tzinfo=VIETNAM_TZ
        )

    # Guarantee 100% day coverage across all 180 days (reassign a few orders from highest-count days if any day has 0)
    day_counts = Counter(d for ds in customer_order_dates.values() for d in ds)
    missing_days = [d for d in all_dates if day_counts[d] == 0]
    if missing_days:
        loyal_seqs = [c.seq for c in planned_customers if c.target_order_count >= 10]
        if not loyal_seqs:
            loyal_seqs = [c.seq for c in planned_customers]
        for md in missing_days:
            donor_seq = rng.choice(loyal_seqs)
            donor_dates = customer_order_dates[donor_seq]
            # Replace an order from the busiest day in donor_dates (keeping registration strictly before min date)
            best_i = max(range(len(donor_dates)), key=lambda i: day_counts[donor_dates[i]])
            old_d = donor_dates[best_i]
            day_counts[old_d] -= 1
            donor_dates[best_i] = md
            donor_dates.sort()
            day_counts[md] += 1
            if planned_customers[donor_seq - 1].registered_at.astimezone(VIETNAM_TZ).date() >= donor_dates[0]:
                new_reg_d = donor_dates[0] - timedelta(days=rng.randint(2, 14))
                planned_customers[donor_seq - 1].registered_at = datetime(
                    new_reg_d.year, new_reg_d.month, new_reg_d.day, 9, 0, 0, tzinfo=VIETNAM_TZ
                )

    # Pre-load active campaigns per unique (date, location_id) using real Pricing Engine!
    # Campaigns only apply strictly within their real start_date..end_date!
    campaigns_cache: dict[tuple[date, int], list[LoadedCampaign]] = {}

    def get_campaigns(order_d: date, loc_id: int) -> list[LoadedCampaign]:
        key = (order_d, loc_id)
        if key not in campaigns_cache:
            campaigns_cache[key] = load_active_sale_campaigns(
                session,
                source_namespace=config.source_namespace,
                location_db_id=loc_id,
                as_of_date=order_d,
            )
        return campaigns_cache[key]

    # Pre-cache persona lookup
    persona_by_code = {p.code: p for p in _PERSONA_SPECS}

    # Build chronological list of (order_date, customer_seq)
    order_slots: list[tuple[date, int]] = []
    for cust in planned_customers:
        for d in customer_order_dates[cust.seq]:
            order_slots.append((d, cust.seq))
    order_slots.sort(key=lambda x: (x[0], x[1]))

    # Track per-customer timestamps so same-day orders never collide
    last_cust_dt: dict[int, datetime] = {}

    planned_orders: list[PlannedOrder] = []
    for seq_idx, (ord_date, cust_seq) in enumerate(order_slots, start=1):
        cust = planned_customers[cust_seq - 1]
        spec = persona_by_code[cust.persona_code]

        # Store selection: 86% home store, 14% another Hanoi store
        if len(stores) > 1 and rng.random() < 0.14:
            other_stores = [s for s in stores if s.location_code != cust.home_store_code]
            chosen_store = rng.choices(other_stores, weights=[s.weight for s in other_stores], k=1)[0]
        else:
            chosen_store = store_by_code[cust.home_store_code]

        listed_pids = listed_by_store[chosen_store.id]

        # Fulfillment mode: delivery vs pickup
        use_delivery = chosen_store.delivery_enabled and (rng.random() < spec.delivery_prob)
        if use_delivery:
            dist_m = compute_geodesic_distance_m(
                chosen_store.latitude,
                chosen_store.longitude,
                cust.address_lat,
                cust.address_lng,
                require_vietnam_bounds=False,
            )
            if dist_m > chosen_store.service_radius_m:
                # Customer ordered from a distant non-home branch -> switch cleanly to pickup at that branch
                use_delivery = False
                dist_m = 0
        else:
            dist_m = 0

        if use_delivery:
            fulfillment_mode = "DELIVERY"
            fulfillment_status = "DELIVERED"
            extra_km, ship_fee_int = calculate_delivery_fee_vnd(
                distance_m=dist_m,
                fulfillment_mode="DELIVERY",
                free_radius_m=int(policy.free_radius_m),
                step_distance_m=int(policy.step_distance_m),
                fee_per_step_vnd=int(policy.fee_per_step_vnd),
                pickup_fee_vnd=int(policy.pickup_fee_vnd),
            )
            shipping_fee_vnd = Decimal(ship_fee_int)
        else:
            fulfillment_mode = "PICKUP_IN_STOCK"
            fulfillment_status = "PICKED_UP"
            extra_km = 0
            shipping_fee_vnd = Decimal(int(policy.pickup_fee_vnd))

        # Order timestamp strictly after registration & strictly non-overlapping for same customer
        created_vn = _sample_intraday_time_vn(rng, ord_date)
        min_allowed = max(
            cust.registered_at + timedelta(minutes=30),
            last_cust_dt.get(cust.seq, cust.registered_at) + timedelta(minutes=25),
        )
        if created_vn < min_allowed and min_allowed.astimezone(VIETNAM_TZ).date() == ord_date:
            created_vn = min_allowed
        # Cap created_vn before 21:00 VN so completed_at stays on same VN date and never in future
        latest_created_vn = datetime(ord_date.year, ord_date.month, ord_date.day, 21, 0, 0, tzinfo=VIETNAM_TZ)
        if created_vn > latest_created_vn:
            created_vn = latest_created_vn - timedelta(minutes=rng.randint(5, 40))

        paid_vn = created_vn + timedelta(minutes=rng.randint(2, 14), seconds=rng.randint(5, 55))
        if fulfillment_mode == "DELIVERY":
            comp_delta_min = rng.randint(42, 135)
        else:
            comp_delta_min = rng.randint(22, 80)
        completed_vn = paid_vn + timedelta(minutes=comp_delta_min)
        day_cap_vn = datetime(ord_date.year, ord_date.month, ord_date.day, 23, 45, 0, tzinfo=VIETNAM_TZ)
        if completed_vn > day_cap_vn:
            completed_vn = day_cap_vn
            if paid_vn >= completed_vn:
                paid_vn = completed_vn - timedelta(minutes=5)
            if created_vn >= paid_vn:
                created_vn = paid_vn - timedelta(minutes=3)
        last_cust_dt[cust.seq] = completed_vn

        # Select 1..10 distinct SKUs using coherent basket template + customer favorites + seasonal weights
        target_line_cnt = rng.randint(spec.min_items, spec.max_items)
        target_line_cnt = max(1, min(10, target_line_cnt))

        # Pick basket template (weekend boosts party template)
        tpl_names = list(spec.preferred_templates)
        if ord_date.weekday() in (4, 5, 6) and "weekend_party" not in tpl_names and rng.random() < 0.35:
            tpl_names.append("weekend_party")
        chosen_tpl = template_by_name[rng.choice(tpl_names)]

        selected_skus: list[CatalogSkuInfo] = []
        selected_pids: set[int] = set()

        # Seed 1-3 items from customer's favorite SKUs (~72% chance)
        if cust.favorite_skus and rng.random() < 0.72:
            fav_take = min(target_line_cnt, rng.randint(1, min(3, len(cust.favorite_skus))))
            fav_shuffled = list(cust.favorite_skus)
            rng.shuffle(fav_shuffled)
            for fsku in fav_shuffled:
                if len(selected_skus) >= fav_take:
                    break
                it = sku_by_code.get(fsku)
                if it is not None and it.product_id in listed_pids and it.product_id not in selected_pids:
                    selected_skus.append(it)
                    selected_pids.add(it.product_id)

        # Fill remaining lines from template core + companion categories, then full catalog fallback
        core_pool = [
            it
            for cname in chosen_tpl["core_categories"]
            for it in cat_to_skus.get(cname, [])
            if it.product_id in listed_pids
        ]
        comp_pool = [
            it
            for cname in chosen_tpl["companion_categories"]
            for it in cat_to_skus.get(cname, [])
            if it.product_id in listed_pids
        ]

        def pick_from_pool(pool: list[CatalogSkuInfo]) -> CatalogSkuInfo | None:
            avail = [it for it in pool if it.product_id not in selected_pids]
            if not avail:
                return None
            ws = []
            for it in avail:
                w = it.popularity_weight * _seasonal_category_multiplier(it.category, ord_date.month)
                if it.is_multipack:
                    w *= (0.4 + 2.6 * spec.multipack_bias)
                else:
                    w *= (1.4 - 0.8 * spec.multipack_bias)
                ws.append(max(0.0001, w))
            return rng.choices(avail, weights=ws, k=1)[0]

        while len(selected_skus) < target_line_cnt:
            r_pick = rng.random()
            if r_pick < 0.58 and core_pool:
                cand = pick_from_pool(core_pool)
            elif r_pick < 0.86 and comp_pool:
                cand = pick_from_pool(comp_pool)
            else:
                cand = pick_from_pool([it for it in catalog if it.product_id in listed_pids])
            if cand is None:
                cand = pick_from_pool([it for it in catalog if it.product_id in listed_pids])
            if cand is None:
                break
            selected_skus.append(cand)
            selected_pids.add(cand.product_id)

        # Price every line strictly via shared Decimal Pricing Engine
        active_camps = get_campaigns(ord_date, chosen_store.id)
        planned_lines: list[PlannedOrderLine] = []
        order_subtotal = Decimal("0")
        order_tax = Decimal("0")
        order_merch_net = Decimal("0")

        for sku_info in selected_skus:
            if sku_info.is_multipack:
                q_cap = min(sku_info.max_order_qty, spec.qty_max_multipack)
                qty = rng.randint(sku_info.min_order_qty, max(sku_info.min_order_qty, q_cap))
            else:
                q_cap = min(sku_info.max_order_qty, spec.qty_max_single)
                # Mostly 1-2 units, occasionally 3-5 for family/bulk
                qty = 1 if rng.random() < 0.55 else rng.randint(sku_info.min_order_qty, max(sku_info.min_order_qty, q_cap))

            pricing = resolve_product_pricing(
                product_id=sku_info.product_id,
                category_name=sku_info.category,
                original_price_vnd=sku_info.selling_price_vnd,
                active_campaigns=active_camps,
            )
            orig_u = Decimal(pricing.original_price_vnd)
            sale_u = Decimal(pricing.sale_price_vnd)
            promo_pct = pricing.discount_percent if pricing.is_discounted else Decimal("0")
            promo_disc_vnd = Decimal(pricing.discount_amount_vnd * qty) if pricing.is_discounted else Decimal("0")
            line_sub = sale_u * Decimal(qty)
            line_disc = Decimal("0")
            line_tax = (
                round_vnd((line_sub - line_disc) * sku_info.tax_rate_pct / Decimal("100"))
                if sku_info.tax_rate_pct > 0
                else Decimal("0")
            )
            line_net = line_sub - line_disc + line_tax

            if sku_info.cost_price_vnd is not None and sku_info.cost_price_vnd > 0:
                u_cost = sku_info.cost_price_vnd
                l_cogs = round_vnd(u_cost * Decimal(qty))
                l_gp = line_net - l_cogs
                cost_basis = "CATALOG_REFERENCE_COST"
            else:
                u_cost = None
                l_cogs = None
                l_gp = None
                cost_basis = "UNVERIFIED_MISSING_COST"

            order_subtotal += line_sub
            order_tax += line_tax
            order_merch_net += line_net
            planned_lines.append(
                PlannedOrderLine(
                    product_id=sku_info.product_id,
                    sku=sku_info.sku,
                    product_name=sku_info.product_name,
                    category=sku_info.category,
                    unit=sku_info.unit,
                    quantity=qty,
                    original_unit_price_vnd=orig_u,
                    unit_price_vnd=sale_u,
                    promo_discount_pct=promo_pct,
                    promo_discount_vnd=promo_disc_vnd,
                    applied_campaign_id=pricing.applied_campaign_id if pricing.is_discounted else None,
                    applied_campaign_code=pricing.applied_campaign_code if pricing.is_discounted else None,
                    line_subtotal_vnd=line_sub,
                    line_discount_vnd=line_disc,
                    line_tax_vnd=line_tax,
                    line_net_vnd=line_net,
                    unit_cost_snapshot=u_cost,
                    line_cogs=l_cogs,
                    line_gross_profit=l_gp,
                    cost_basis_source=cost_basis,
                )
            )

        total_payable = order_subtotal + order_tax + shipping_fee_vnd
        checkout_source = "BUY_NOW" if (len(planned_lines) == 1 and rng.random() < 0.45) else "CART"
        order_code = f"SYN-{ord_date.strftime('%y%m%d')}-{seq_idx:05d}"

        planned_orders.append(
            PlannedOrder(
                seq=seq_idx,
                order_code=order_code,
                idempotency_key=f"{config.dataset_code}:{order_code}",
                payment_record_id=f"synpay_{config.dataset_code.lower()}_{seq_idx:05d}",
                customer_seq=cust.seq,
                location_id=chosen_store.id,
                location_code=chosen_store.location_code,
                fulfillment_mode=fulfillment_mode,
                fulfillment_status=fulfillment_status,
                checkout_source=checkout_source,
                order_date=ord_date,
                created_at=created_vn.astimezone(timezone.utc),
                paid_at=paid_vn.astimezone(timezone.utc),
                completed_at=completed_vn.astimezone(timezone.utc),
                distance_m=dist_m,
                chargeable_extra_km=extra_km,
                shipping_fee_vnd=shipping_fee_vnd,
                shipping_policy_version=int(policy.version_number),
                subtotal_vnd=order_subtotal,
                discount_vnd=Decimal("0"),
                tax_vnd=order_tax,
                total_payable_vnd=total_payable,
                merchandise_net_revenue_vnd=order_merch_net,
                lines=planned_lines,
            )
        )

    # Compute summary & verify key behavioral invariants before returning plan
    total_lines = sum(len(o.lines) for o in planned_orders)
    total_units = sum(l.quantity for o in planned_orders for l in o.lines)
    total_merch_rev = sum((o.merchandise_net_revenue_vnd for o in planned_orders), Decimal("0"))
    total_ship_fee = sum((o.shipping_fee_vnd for o in planned_orders), Decimal("0"))
    total_paid = sum((o.total_payable_vnd for o in planned_orders), Decimal("0"))
    total_promo_disc = sum((l.promo_discount_vnd for o in planned_orders for l in o.lines), Decimal("0"))
    total_cogs = sum(((l.line_cogs or Decimal("0")) for o in planned_orders for l in o.lines), Decimal("0"))
    total_gp = sum(((l.line_gross_profit or Decimal("0")) for o in planned_orders for l in o.lines), Decimal("0"))

    cust_spend: dict[int, int] = defaultdict(int)
    cust_ords: dict[int, int] = defaultdict(int)
    branch_orders: Counter[str] = Counter()
    branch_rev: dict[str, int] = defaultdict(int)
    promo_orders = 0
    unique_skus_used: set[str] = set()
    unique_cats_used: set[str] = set()
    delivery_cnt = 0
    pickup_cnt = 0
    for o in planned_orders:
        cust_spend[o.customer_seq] += int(o.total_payable_vnd)
        cust_ords[o.customer_seq] += 1
        branch_orders[o.location_code] += 1
        branch_rev[o.location_code] += int(o.merchandise_net_revenue_vnd)
        if o.fulfillment_mode == "DELIVERY":
            delivery_cnt += 1
        else:
            pickup_cnt += 1
        if any(l.promo_discount_vnd > 0 for l in o.lines):
            promo_orders += 1
        for l in o.lines:
            unique_skus_used.add(l.sku)
            unique_cats_used.add(l.category)

    top_spender_seq = max(cust_spend, key=lambda c: (cust_spend[c], cust_ords[c]))
    top_freq_seq = max(cust_ords, key=lambda c: (cust_ords[c], cust_spend[c]))
    repeat_buyers = sum(1 for c in cust_ords.values() if c >= 2)

    assumptions = [
        "Toàn bộ 150 khách hàng và 4.500 đơn hàng thuộc phân loại DEMO_SYNTHETIC_DATA phục vụ kịch bản phân tích & dự báo đồ án, tuyệt đối không phải giao dịch tiền thật hay REAL_DATA.",
        "Giá bán và giá vốn lịch sử trong 180 ngày sử dụng bảng giá catalog 2026 đã kiểm duyệt hiện hành (do chưa có bảng giá lịch sử trước ngày 17/12/2026); không thay đổi giá hiện hành của sản phẩm.",
        "Chỉ áp dụng các chiến dịch khuyến mãi thực tế (SALE-GAO-10, SALE-SUA-12, SALE-TIEC-15) đúng trong khoảng hiệu lực bắt đầu từ 17/12/2026 theo Pricing Engine; không áp hồi tố trước ngày bắt đầu.",
        "Các đơn lịch sử tổng hợp ghi nhận thanh toán bằng cơ chế SYNTHETIC_THESIS_FIXTURE (environment_mode=SANDBOX_TEST) kèm sự kiện SYNTHETIC_PAYMENT_RECORDED; không tạo giao dịch VNPAY, SePay hay sao kê ngân hàng MB thật.",
        "Đơn lịch sử tổng hợp nhập tách biệt với tồn vận hành hiện tại (stock_deducted=False, không phát sinh SALE_ISSUE lùi) để bảo toàn nguyên vẹn sổ kho thực tế và vượt qua mọi bất biến đối soát tồn kho.",
        "Địa chỉ giao hàng và tọa độ Hà Nội là dữ liệu tổng hợp gắn geo_verification_status='UNVERIFIED' (không gọi VietMap và không gắn nhãn đã xác minh VietMap); phí giao hàng tính bằng công thức Haversine theo chính sách v1 hiện hành (0đ <= 5km, 5.000đ/km làm tròn lên phần vượt 5km).",
        "Số điện thoại tài khoản khách để NULL; trường recipient_phone bắt buộc của địa chỉ dùng mã kiểm thử TEST-* không thuộc số điện thoại thực.",
        "Các nhóm hành vi khách hàng (persona) chỉ là tham số mô phỏng nội bộ khi sinh dữ liệu, không phải dữ liệu nhân khẩu học thực tế.",
    ]

    summary = {
        "dataset_code": config.dataset_code,
        "run_id": config.run_id,
        "generator_version": GENERATOR_VERSION,
        "seed": config.seed,
        "data_classification": SYNTHETIC_DATA_CLASSIFICATION,
        "payment_source": SYNTHETIC_PAYMENT_METHOD,
        "source_namespace": config.source_namespace,
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "window_days": (end_date - start_date).days + 1,
        "distinct_order_days": len({o.order_date for o in planned_orders}),
        "customers_count": len(planned_customers),
        "repeat_customers_count": repeat_buyers,
        "one_time_customers_count": len(planned_customers) - repeat_buyers,
        "orders_count": len(planned_orders),
        "order_items_count": total_lines,
        "avg_lines_per_order": round(total_lines / max(1, len(planned_orders)), 2),
        "total_units_sold": total_units,
        "merchandise_net_revenue_vnd": int(total_merch_rev),
        "shipping_fee_total_vnd": int(total_ship_fee),
        "total_collected_paid_vnd": int(total_paid),
        "total_promo_discount_vnd": int(total_promo_disc),
        "promo_discounted_orders_count": promo_orders,
        "total_cogs_vnd": int(total_cogs),
        "total_gross_profit_vnd": int(total_gp),
        "gross_margin_pct": round(float(total_gp) * 100.0 / float(total_merch_rev), 2) if total_merch_rev > 0 else 0.0,
        "delivery_orders_count": delivery_cnt,
        "pickup_orders_count": pickup_cnt,
        "unique_skus_sold": len(unique_skus_used),
        "catalog_published_skus": len(catalog),
        "unique_categories_sold": len(unique_cats_used),
        "branch_distribution": {
            s.location_code: {
                "location_name": s.location_name,
                "orders": branch_orders[s.location_code],
                "share_pct": round(branch_orders[s.location_code] * 100.0 / max(1, len(planned_orders)), 2),
                "merchandise_revenue_vnd": branch_rev[s.location_code],
            }
            for s in stores
        },
        "top_spender": {
            "customer_code": planned_customers[top_spender_seq - 1].customer_code,
            "full_name": planned_customers[top_spender_seq - 1].full_name,
            "persona": planned_customers[top_spender_seq - 1].persona_code,
            "total_paid_vnd": cust_spend[top_spender_seq],
            "orders": cust_ords[top_spender_seq],
        },
        "top_order_count_customer": {
            "customer_code": planned_customers[top_freq_seq - 1].customer_code,
            "full_name": planned_customers[top_freq_seq - 1].full_name,
            "persona": planned_customers[top_freq_seq - 1].persona_code,
            "total_paid_vnd": cust_spend[top_freq_seq],
            "orders": cust_ords[top_freq_seq],
        },
        "distinct_top_spender_vs_top_orders": top_spender_seq != top_freq_seq,
    }

    return DatasetPlan(
        config=config,
        start_date=start_date,
        end_date=end_date,
        stores=stores,
        catalog_size=len(catalog),
        customers=planned_customers,
        orders=planned_orders,
        assumptions=assumptions,
        summary=summary,
    )


def validate_dataset_plan(plan: DatasetPlan) -> list[str]:
    """Run strict pre-commit validation checks on a generated DatasetPlan; return list of violations (empty = valid)."""
    errors: list[str] = []
    cfg = plan.config
    today_vn = datetime.now(VIETNAM_TZ).date()

    if len(plan.customers) != cfg.customer_count:
        errors.append(f"Customer count mismatch: {len(plan.customers)} != {cfg.customer_count}")
    if len(plan.orders) != cfg.order_count:
        errors.append(f"Order count mismatch: {len(plan.orders)} != {cfg.order_count}")

    emails = [c.email for c in plan.customers]
    if len(set(emails)) != len(emails):
        errors.append("Duplicate customer emails found.")
    if any(not e.endswith("@example.test") for e in emails):
        errors.append("Non-example.test email found in synthetic customer set.")

    names = [c.full_name for c in plan.customers]
    if len(set(names)) != len(names):
        errors.append("Duplicate customer full names found.")

    cust_by_seq = {c.seq: c for c in plan.customers}
    orders_per_cust: Counter[int] = Counter()
    order_codes: set[str] = set()

    for o in plan.orders:
        orders_per_cust[o.customer_seq] += 1
        if o.order_code in order_codes:
            errors.append(f"Duplicate order_code: {o.order_code}")
        order_codes.add(o.order_code)

        if not (1 <= len(o.lines) <= 10):
            errors.append(f"Order {o.order_code} line count {len(o.lines)} outside [1, 10].")
        skus = [l.sku for l in o.lines]
        if len(set(skus)) != len(skus):
            errors.append(f"Order {o.order_code} contains duplicate SKU lines.")

        if o.order_date < plan.start_date or o.order_date > plan.end_date or o.order_date >= today_vn:
            errors.append(f"Order {o.order_code} date {o.order_date} outside valid past window.")

        cust = cust_by_seq[o.customer_seq]
        if not (cust.registered_at < o.created_at < o.paid_at < o.completed_at):
            errors.append(f"Order {o.order_code} violates chronological ordering (reg < created < paid < completed).")

        # Money reconciliation per order
        sum_sub = sum((l.line_subtotal_vnd for l in o.lines), Decimal("0"))
        sum_tax = sum((l.line_tax_vnd for l in o.lines), Decimal("0"))
        sum_net = sum((l.line_net_vnd for l in o.lines), Decimal("0"))
        if sum_sub != o.subtotal_vnd or sum_tax != o.tax_vnd or sum_net != o.merchandise_net_revenue_vnd:
            errors.append(f"Order {o.order_code} line sums do not match order totals.")
        if o.subtotal_vnd - o.discount_vnd + o.tax_vnd + o.shipping_fee_vnd != o.total_payable_vnd:
            errors.append(f"Order {o.order_code} total_payable_vnd arithmetic mismatch.")

    zero_order_custs = [c.customer_code for c in plan.customers if orders_per_cust[c.seq] < 1]
    if zero_order_custs:
        errors.append(f"{len(zero_order_custs)} customers have 0 orders: {zero_order_custs[:5]}")

    return errors


def _read_checkpoint(path: Path | None) -> dict[str, Any]:
    if path is None or not path.is_file():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _write_checkpoint(path: Path | None, state: dict[str, Any]) -> None:
    if path is None:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def apply_synthetic_dataset(
    settings: Settings,
    *,
    plan: DatasetPlan,
    publish_gold: bool = True,
) -> dict[str, Any]:
    """Idempotently import planned customers & orders in small batches with checkpoints, then optionally publish Gold."""
    validation_errors = validate_dataset_plan(plan)
    if validation_errors:
        raise ValueError("Dataset plan validation failed: " + "; ".join(validation_errors[:5]))

    cfg = plan.config
    ns = cfg.source_namespace
    ph = PasswordHasher()
    now_utc = datetime.now(timezone.utc)
    ckpt = _read_checkpoint(cfg.checkpoint_path)

    stats: dict[str, Any] = {
        "dataset_code": cfg.dataset_code,
        "run_id": cfg.run_id,
        "source_namespace": ns,
        "customers_inserted": 0,
        "customers_skipped_existing": 0,
        "orders_inserted": 0,
        "orders_skipped_existing": 0,
        "order_items_inserted": 0,
        "sales_orders_inserted": 0,
        "sales_order_items_inserted": 0,
        "customer_links_inserted": 0,
        "marketing_attributions_inserted": 0,
        "batches_committed": 0,
        "sales_import_batch_public_id": None,
        "gold_published": False,
        "gold_snapshot_id": None,
        "gold_run_id": None,
    }

    # Transaction 1: Resolve tenant & actor, ensure 150 customers + addresses + SalesImportBatch idempotently
    cust_db_map: dict[int, tuple[int, int]] = {}  # seq -> (sf_account_id, customer_profile_id)
    store_meta_by_id = {s.id: s for s in plan.stores}

    with session_scope(settings) as session:
        tenant = session.scalar(select(Tenant).order_by(Tenant.id.asc()).limit(1))
        tenant_id = int(tenant.id) if tenant is not None else None
        admin_user = session.scalar(
            select(AuthUser).where(AuthUser.is_active.is_(True)).order_by(AuthUser.id.asc()).limit(1)
        )
        if admin_user is None:
            raise RuntimeError("No active auth_user found for sales_import_batches.created_by_user_id.")
        admin_uid = int(admin_user.id)

        # Idempotent customer upsert by (source_namespace, external_customer_ref) & (source_namespace, email_normalized)
        existing_profiles = {
            p.external_customer_ref: p
            for p in session.scalars(
                select(CustomerProfile).where(
                    CustomerProfile.source_namespace == ns,
                    CustomerProfile.external_customer_ref.like(f"{cfg.dataset_code}:%"),
                )
            ).all()
        }
        existing_sf = {
            a.email_normalized: a
            for a in session.scalars(
                select(StorefrontCustomerAccount).where(
                    StorefrontCustomerAccount.source_namespace == ns,
                    StorefrontCustomerAccount.email_normalized.like(f"%.{cfg.dataset_code.lower()}@example.test"),
                )
            ).all()
        }
        store_id_by_code = {s.location_code: s.id for s in plan.stores}

        for cust in plan.customers:
            cp = existing_profiles.get(cust.external_customer_ref)
            if cp is None:
                cp = CustomerProfile(
                    public_id=f"cus_{secrets.token_hex(10)}",
                    source_namespace=ns,
                    customer_code=cust.customer_code,
                    external_customer_ref=cust.external_customer_ref,
                    home_location_id=store_id_by_code[cust.home_store_code],
                    acquisition_channel="ONLINE_STOREFRONT",
                    privacy_status="ACTIVE",
                    consent_status="ANALYTICS_OPT_IN",
                    data_classification=SYNTHETIC_DATA_CLASSIFICATION,
                    profile_origin="CSV_RESEARCH_IMPORT",
                    note=f"dataset={cfg.dataset_code}; run_id={cfg.run_id}; seed={cfg.seed}",
                    created_by_user_id=admin_uid,
                    created_at=cust.registered_at.astimezone(timezone.utc),
                    updated_at=cust.registered_at.astimezone(timezone.utc),
                )
                session.add(cp)
                session.flush()
                session.add(
                    CustomerPiiIdentity(
                        customer_id=cp.id,
                        source_namespace=ns,
                        full_name=cust.full_name,
                        phone=None,
                        phone_masked=None,
                        email=cust.email,
                        email_masked=mask_email_value(cust.email),
                        address_region=f"{cust.address_district}, Hà Nội",
                        updated_by_user_id=admin_uid,
                        created_at=cust.registered_at.astimezone(timezone.utc),
                        updated_at=cust.registered_at.astimezone(timezone.utc),
                    )
                )
                existing_profiles[cust.external_customer_ref] = cp

            sf_acc = existing_sf.get(cust.email)
            if sf_acc is None:
                # Unique high-entropy random secret hashed with Argon2 (never shared, never printed)
                unique_secret = secrets.token_urlsafe(24)
                sf_acc = StorefrontCustomerAccount(
                    public_id=f"scus_{secrets.token_hex(10)}",
                    tenant_id=tenant_id,
                    source_namespace=ns,
                    customer_profile_id=cp.id,
                    email_normalized=cust.email,
                    phone_normalized=None,
                    full_name=cust.full_name,
                    password_hash=ph.hash(unique_secret),
                    email_verified=False,
                    phone_verified=False,
                    status="ACTIVE",
                    last_login_at=None,
                    created_at=cust.registered_at.astimezone(timezone.utc),
                    updated_at=cust.registered_at.astimezone(timezone.utc),
                )
                session.add(sf_acc)
                session.flush()
                session.add(
                    StorefrontCustomerAddress(
                        public_id=f"sadr_{secrets.token_hex(10)}",
                        tenant_id=tenant_id,
                        source_namespace=ns,
                        customer_account_id=sf_acc.id,
                        label="Nhà riêng",
                        recipient_name=cust.full_name,
                        recipient_phone=cust.recipient_phone_test,
                        city_name="Hà Nội",
                        district_name=cust.address_district,
                        ward_name=cust.address_ward,
                        street_address=cust.address_street,
                        normalized_address=f"{cust.address_street}, {cust.address_ward}, {cust.address_district}, Hà Nội",
                        latitude=Decimal(str(cust.address_lat)),
                        longitude=Decimal(str(cust.address_lng)),
                        vietmap_ref_id=None,
                        geo_verification_status="UNVERIFIED",
                        geo_verified_at=None,
                        address_detail_note=f"Địa chỉ tổng hợp {cfg.dataset_code} (DEMO_SYNTHETIC_DATA)",
                        delivery_note=None,
                        is_default=True,
                        created_at=cust.registered_at.astimezone(timezone.utc),
                        updated_at=cust.registered_at.astimezone(timezone.utc),
                    )
                )
                existing_sf[cust.email] = sf_acc
                stats["customers_inserted"] += 1
            else:
                if sf_acc.customer_profile_id != cp.id:
                    sf_acc.customer_profile_id = cp.id
                stats["customers_skipped_existing"] += 1

            cust_db_map[cust.seq] = (int(sf_acc.id), int(cp.id))

        # Ensure idempotent master SalesImportBatch for this dataset_code
        batch_relpath = f"synthetic_datasets/{cfg.dataset_code.lower()}/{cfg.run_id}.json"
        batch_checksum = hashlib.sha256(
            f"{cfg.dataset_code}:{cfg.run_id}:{cfg.seed}:{cfg.order_count}".encode("utf-8")
        ).hexdigest()
        sales_batch = session.scalar(
            select(SalesImportBatch).where(
                SalesImportBatch.source_namespace == ns,
                SalesImportBatch.raw_artifact_relpath == batch_relpath,
            )
        )
        total_lines_planned = sum(len(o.lines) for o in plan.orders)
        if sales_batch is None:
            sales_batch = SalesImportBatch(
                public_id=f"imp_{secrets.token_hex(8)}",
                source_namespace=ns,
                source_profile=resolve_sales_source_profile(settings).profile_id,
                data_classification=SYNTHETIC_DATA_CLASSIFICATION,
                provenance_confirmed_by=f"generator:{GENERATOR_VERSION}:{cfg.run_id}",
                currency="VND",
                original_filename=f"{cfg.dataset_code.lower()}_{cfg.run_id}.csv",
                file_checksum_sha256=batch_checksum,
                file_size_bytes=max(1, total_lines_planned * 80),
                raw_artifact_relpath=batch_relpath,
                import_status="COMMITTING",
                publish_status="NOT_STARTED",
                file_format="CSV",
                formula_policy="REJECT",
                batch_group_id=cfg.dataset_code[:32],
                total_rows=total_lines_planned,
                valid_rows=total_lines_planned,
                total_orders_in_file=len(plan.orders),
                new_orders_count=len(plan.orders),
                inserted_orders_count=0,
                inserted_items_count=0,
                created_by_user_id=admin_uid,
                created_at=now_utc,
                updated_at=now_utc,
            )
            session.add(sales_batch)
            session.flush()
        sales_batch_id = int(sales_batch.id)
        stats["sales_import_batch_public_id"] = sales_batch.public_id
        session.commit()

    _write_checkpoint(
        cfg.checkpoint_path,
        {
            **ckpt,
            "dataset_code": cfg.dataset_code,
            "run_id": cfg.run_id,
            "stage": "CUSTOMERS_COMMITTED",
            "customers_ready": len(cust_db_map),
            "sales_batch_id": sales_batch_id,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        },
    )

    # Transaction Loop: Commit orders in small batches (100-250 orders per transaction)
    batch_sz = max(50, min(250, int(cfg.batch_size)))
    cust_plan_by_seq = {c.seq: c for c in plan.customers}
    campaign_redemptions_delta: Counter[int] = Counter()

    for start_i in range(0, len(plan.orders), batch_sz):
        chunk = plan.orders[start_i : start_i + batch_sz]
        chunk_codes = [o.order_code for o in chunk]

        with session_scope(settings) as session:
            existing_com_orders = {
                co.order_code: co
                for co in session.scalars(
                    select(CommerceOrder).where(
                        CommerceOrder.source_namespace == ns,
                        CommerceOrder.order_code.in_(chunk_codes),
                    )
                ).all()
            }
            existing_sales_orders = {
                so.external_order_id: so
                for so in session.scalars(
                    select(SalesOrder).where(
                        SalesOrder.source_namespace == ns,
                        SalesOrder.external_order_id.in_(chunk_codes),
                    )
                ).all()
            }

            batch_new_orders = 0
            for o in chunk:
                sf_acc_id, cp_id = cust_db_map[o.customer_seq]
                cust = cust_plan_by_seq[o.customer_seq]
                st = store_meta_by_id[o.location_id]

                # 1. SalesOrder + SalesOrderItem + CustomerOrderLink (idempotent)
                so = existing_sales_orders.get(o.order_code)
                if so is None:
                    content_raw = "\n".join(
                        f"{o.order_code},{l.sku},{l.quantity},{int(l.line_net_vnd)}"
                        for l in sorted(o.lines, key=lambda x: x.sku)
                    ).encode("utf-8")
                    so = SalesOrder(
                        public_id=f"ord_{secrets.token_hex(10)}",
                        source_namespace=ns,
                        external_order_id=o.order_code,
                        order_date=o.order_date,
                        channel="ONLINE_STOREFRONT",
                        location_id=o.location_id,
                        branch_attribution_basis="EXPLICIT_ORDER",
                        currency="VND",
                        data_classification=SYNTHETIC_DATA_CLASSIFICATION,
                        item_count=len(o.lines),
                        total_quantity=sum(l.quantity for l in o.lines),
                        total_revenue=o.merchandise_net_revenue_vnd,
                        content_hash_sha256=hashlib.sha256(content_raw).hexdigest(),
                        import_batch_id=sales_batch_id,
                        created_at=o.created_at,
                    )
                    session.add(so)
                    session.flush()
                    existing_sales_orders[o.order_code] = so
                    stats["sales_orders_inserted"] += 1

                    for row_idx, ln in enumerate(o.lines, start=2):
                        unit_net = round_vnd(ln.line_net_vnd / Decimal(ln.quantity))
                        session.add(
                            SalesOrderItem(
                                order_id=so.id,
                                product_id=ln.sku,
                                product_name=ln.product_name,
                                category=ln.category,
                                quantity=ln.quantity,
                                unit_price=unit_net,
                                line_revenue=ln.line_net_vnd,
                                unit_cost_snapshot=ln.unit_cost_snapshot,
                                line_cogs=ln.line_cogs,
                                line_gross_profit=ln.line_gross_profit,
                                cost_basis_source=ln.cost_basis_source,
                                source_row_number=row_idx,
                            )
                        )
                        stats["sales_order_items_inserted"] += 1

                # Ensure CustomerOrderLink exists for SalesOrder
                link_exists = session.scalar(
                    select(CustomerOrderLink.id).where(CustomerOrderLink.sales_order_id == so.id)
                )
                if link_exists is None:
                    session.add(
                        CustomerOrderLink(
                            public_id=f"col_{secrets.token_hex(10)}",
                            source_namespace=ns,
                            customer_id=cp_id,
                            sales_order_id=so.id,
                            location_id=o.location_id,
                            link_source="EXPLICIT_CSV_IMPORT",
                            data_classification=SYNTHETIC_DATA_CLASSIFICATION,
                            created_by_user_id=admin_uid,
                            created_at=o.created_at,
                        )
                    )
                    stats["customer_links_inserted"] += 1

                # 2. CommerceOrder + CommerceOrderItem + CommerceOrderEvent (idempotent, stock_deducted=False!)
                co = existing_com_orders.get(o.order_code)
                if co is None:
                    ship_snap_obj: dict[str, Any] = {
                        "store_location_id": st.public_id,
                        "store_location_code": st.location_code,
                        "store_location_name": st.location_name,
                        "store_address": st.address,
                        "distance_m": o.distance_m,
                        "distance_km": round(o.distance_m / 1000.0, 2),
                        "distance_basis": "HAVERSINE_GEODESIC",
                        "chargeable_extra_km": o.chargeable_extra_km,
                        "shipping_fee_vnd": int(o.shipping_fee_vnd),
                        "policy_version": o.shipping_policy_version,
                        "synthetic_dataset_code": cfg.dataset_code,
                        "synthetic_run_id": cfg.run_id,
                    }
                    if o.fulfillment_mode == "DELIVERY":
                        ship_snap_obj.update(
                            {
                                "label": "Nhà riêng",
                                "recipient_name": cust.full_name,
                                "recipient_phone": cust.recipient_phone_test,
                                "city_name": "Hà Nội",
                                "district_name": cust.address_district,
                                "ward_name": cust.address_ward,
                                "street_address": cust.address_street,
                                "normalized_address": f"{cust.address_street}, {cust.address_ward}, {cust.address_district}, Hà Nội",
                                "latitude": cust.address_lat,
                                "longitude": cust.address_lng,
                                "vietmap_ref_id": None,
                                "geo_verification_status": "UNVERIFIED",
                            }
                        )

                    # Primary applied campaign (if any line discounted)
                    line_camps = [ln.applied_campaign_id for ln in o.lines if ln.applied_campaign_id is not None]
                    primary_camp_id = line_camps[0] if line_camps else None

                    co = CommerceOrder(
                        public_id=f"cord_{secrets.token_hex(10)}",
                        order_code=o.order_code,
                        tenant_id=tenant_id,
                        source_namespace=ns,
                        data_classification=SYNTHETIC_DATA_CLASSIFICATION,
                        environment_mode="SANDBOX_TEST",
                        channel="ONLINE_STOREFRONT",
                        checkout_source=o.checkout_source,
                        customer_account_id=sf_acc_id,
                        customer_profile_id=cp_id,
                        fulfilling_location_id=o.location_id,
                        synced_sales_order_id=so.id,
                        fulfillment_mode=o.fulfillment_mode,
                        selected_payment_method=SYNTHETIC_PAYMENT_METHOD,
                        order_status="COMPLETED",
                        payment_status="PAID",
                        fulfillment_status=o.fulfillment_status,
                        currency="VND",
                        subtotal_vnd=o.subtotal_vnd,
                        discount_vnd=o.discount_vnd,
                        shipping_fee_vnd=o.shipping_fee_vnd,
                        tax_vnd=o.tax_vnd,
                        total_payable_vnd=o.total_payable_vnd,
                        paid_amount_vnd=o.total_payable_vnd,
                        settled_amount_vnd=o.total_payable_vnd,
                        gateway_fee_vnd=Decimal("0"),
                        refunded_amount_vnd=Decimal("0"),
                        coupon_code=None,
                        campaign_id=primary_camp_id,
                        shipping_policy_version=o.shipping_policy_version,
                        shipping_distance_basis="HAVERSINE_GEODESIC",
                        shipping_distance_m=o.distance_m,
                        shipping_snapshot_json=json.dumps(ship_snap_obj, ensure_ascii=False),
                        customer_note=None,
                        stock_deducted=False,
                        completed_at=o.completed_at,
                        idempotency_key=o.idempotency_key,
                        version=1,
                        created_at=o.created_at,
                        updated_at=o.completed_at,
                    )
                    session.add(co)
                    session.flush()
                    existing_com_orders[o.order_code] = co
                    stats["orders_inserted"] += 1
                    batch_new_orders += 1

                    for ln in o.lines:
                        session.add(
                            CommerceOrderItem(
                                order_id=co.id,
                                product_id=ln.product_id,
                                variant_id=None,
                                sku_snapshot=ln.sku,
                                product_name_snapshot=ln.product_name,
                                category_snapshot=ln.category,
                                unit_label_snapshot=ln.unit,
                                unit_conversion_factor=Decimal("1.0000"),
                                quantity=ln.quantity,
                                base_quantity=ln.quantity,
                                unit_price_vnd=ln.unit_price_vnd,
                                original_unit_price_vnd=ln.original_unit_price_vnd,
                                promo_discount_pct=ln.promo_discount_pct,
                                promo_discount_vnd=ln.promo_discount_vnd,
                                applied_campaign_id=ln.applied_campaign_id,
                                applied_campaign_code_snapshot=ln.applied_campaign_code,
                                line_subtotal_vnd=ln.line_subtotal_vnd,
                                line_discount_vnd=ln.line_discount_vnd,
                                line_tax_vnd=ln.line_tax_vnd,
                                line_net_vnd=ln.line_net_vnd,
                                returned_quantity=0,
                            )
                        )
                        stats["order_items_inserted"] += 1

                    # Chronological order + synthetic payment provenance audit events
                    session.add_all(
                        [
                            CommerceOrderEvent(
                                order_id=co.id,
                                actor_type="CUSTOMER",
                                actor_ref_id=cust.customer_code,
                                event_type="ORDER_CREATED",
                                summary_vi=f"Đơn hàng {o.order_code} được tạo ({len(o.lines)} mặt hàng, {st.location_name}).",
                                details_json=json.dumps(
                                    {"dataset_code": cfg.dataset_code, "run_id": cfg.run_id, "checkout_source": o.checkout_source},
                                    ensure_ascii=False,
                                ),
                                created_at=o.created_at,
                            ),
                            CommerceOrderEvent(
                                order_id=co.id,
                                actor_type="SYSTEM",
                                actor_ref_id=cfg.run_id,
                                event_type="SYNTHETIC_PAYMENT_RECORDED",
                                summary_vi=(
                                    f"Ghi nhận thanh toán {int(o.total_payable_vnd):,} đ trong phạm vi dữ liệu tổng hợp đồ án "
                                    f"(không phải giao dịch ngân hàng/VNPAY/SePay thật)."
                                ).replace(",", "."),
                                details_json=json.dumps(
                                    {
                                        "payment_record_id": o.payment_record_id,
                                        "dataset_code": cfg.dataset_code,
                                        "run_id": cfg.run_id,
                                        "data_classification": SYNTHETIC_DATA_CLASSIFICATION,
                                        "payment_source": SYNTHETIC_PAYMENT_METHOD,
                                        "amount_vnd": int(o.total_payable_vnd),
                                        "currency": "VND",
                                        "is_real_bank_transaction": False,
                                    },
                                    ensure_ascii=False,
                                ),
                                created_at=o.paid_at,
                            ),
                            CommerceOrderEvent(
                                order_id=co.id,
                                actor_type="SYSTEM",
                                actor_ref_id=cfg.run_id,
                                event_type="ORDER_COMPLETED",
                                summary_vi=(
                                    "Đơn hàng hoàn tất giao nhận tại địa chỉ khách hàng."
                                    if o.fulfillment_mode == "DELIVERY"
                                    else "Đơn hàng hoàn tất nhận trực tiếp tại cửa hàng."
                                ),
                                details_json=json.dumps(
                                    {"fulfillment_status": o.fulfillment_status, "dataset_code": cfg.dataset_code},
                                    ensure_ascii=False,
                                ),
                                created_at=o.completed_at,
                            ),
                        ]
                    )
                else:
                    stats["orders_skipped_existing"] += 1

                # 3. MarketingOrderAttribution per campaign applied on this order (idempotent by (campaign_id, sales_order_id))
                camp_agg: dict[int, tuple[Decimal, Decimal, Decimal]] = {}
                for ln in o.lines:
                    if ln.applied_campaign_id is not None and ln.promo_discount_vnd > 0:
                        cid = int(ln.applied_campaign_id)
                        gross_ln = ln.original_unit_price_vnd * Decimal(ln.quantity)
                        prev = camp_agg.get(cid, (Decimal("0"), Decimal("0"), Decimal("0")))
                        camp_agg[cid] = (
                            prev[0] + gross_ln,
                            prev[1] + ln.promo_discount_vnd,
                            prev[2] + ln.line_net_vnd,
                        )
                for cid, (g_sub, a_disc, n_rev) in camp_agg.items():
                    dup_attr = session.scalar(
                        select(MarketingOrderAttribution.id).where(
                            MarketingOrderAttribution.campaign_id == cid,
                            MarketingOrderAttribution.sales_order_id == so.id,
                        )
                    )
                    if dup_attr is None:
                        session.add(
                            MarketingOrderAttribution(
                                public_id=f"mattr_{secrets.token_hex(9)}",
                                source_namespace=ns,
                                campaign_id=cid,
                                sales_order_id=so.id,
                                location_id=o.location_id,
                                order_date=o.order_date,
                                external_customer_ref=cust.external_customer_ref,
                                gross_subtotal_vnd=g_sub,
                                attributed_discount_vnd=a_disc,
                                net_revenue_vnd=n_rev,
                                attribution_source="EXPLICIT_RESEARCH_IMPORT",
                                idempotency_key=f"{cfg.dataset_code}:{o.order_code}:c{cid}"[:64],
                                provenance_note=f"dataset={cfg.dataset_code}; run_id={cfg.run_id}; pricing_engine_snapshot",
                                data_classification=SYNTHETIC_DATA_CLASSIFICATION,
                                created_by_user_id=admin_uid,
                                created_at=o.created_at,
                            )
                        )
                        stats["marketing_attributions_inserted"] += 1
                        campaign_redemptions_delta[cid] += 1

            session.commit()
            stats["batches_committed"] += 1

        _write_checkpoint(
            cfg.checkpoint_path,
            {
                "dataset_code": cfg.dataset_code,
                "run_id": cfg.run_id,
                "stage": "ORDERS_IN_PROGRESS",
                "orders_processed": min(len(plan.orders), start_i + len(chunk)),
                "orders_total": len(plan.orders),
                "orders_inserted_so_far": stats["orders_inserted"],
                "updated_at": datetime.now(timezone.utc).isoformat(),
            },
        )

    # Finalize SalesImportBatch counts, sync MarketingCampaign.redeemed_orders_count, bump data_version & central audit
    with session_scope(settings) as session:
        sales_batch = session.get(SalesImportBatch, sales_batch_id)
        if sales_batch is not None:
            actual_orders = int(
                session.scalar(
                    select(func.count(SalesOrder.id)).where(SalesOrder.import_batch_id == sales_batch_id)
                )
                or 0
            )
            actual_items = int(
                session.scalar(
                    select(func.count(SalesOrderItem.id))
                    .join(SalesOrder, SalesOrder.id == SalesOrderItem.order_id)
                    .where(SalesOrder.import_batch_id == sales_batch_id)
                )
                or 0
            )
            sales_batch.import_status = "COMMITTED"
            sales_batch.inserted_orders_count = actual_orders
            sales_batch.inserted_items_count = actual_items
            sales_batch.committed_at = sales_batch.committed_at or datetime.now(timezone.utc)
            sales_batch.updated_at = datetime.now(timezone.utc)
            if publish_gold and (stats["sales_orders_inserted"] > 0 or sales_batch.publish_status != "PUBLISHED"):
                sales_batch.publish_status = "PENDING"

        # Recompute redeemed_orders_count accurately from marketing_order_attributions (100% idempotent!)
        for cid in campaign_redemptions_delta:
            camp = session.get(MarketingCampaign, cid)
            if camp is not None:
                real_red = int(
                    session.scalar(
                        select(func.count(MarketingOrderAttribution.id)).where(
                            MarketingOrderAttribution.campaign_id == cid
                        )
                    )
                    or 0
                )
                camp.redeemed_orders_count = real_red
                camp.updated_at = datetime.now(timezone.utc)

        # Bump sales_publish_state.data_version when new orders were added
        if stats["sales_orders_inserted"] > 0:
            pub_state = session.scalar(
                select(SalesPublishState).where(
                    SalesPublishState.source_namespace == ns,
                    SalesPublishState.currency == "VND",
                    SalesPublishState.data_classification == SYNTHETIC_DATA_CLASSIFICATION,
                )
            )
            if pub_state is None:
                pub_state = SalesPublishState(
                    source_namespace=ns,
                    currency="VND",
                    data_classification=SYNTHETIC_DATA_CLASSIFICATION,
                    data_version=1,
                    published_version=0,
                )
                session.add(pub_state)
            else:
                pub_state.data_version = int(pub_state.data_version) + 1
                pub_state.updated_at = datetime.now(timezone.utc)

        if stats["customers_inserted"] > 0 or stats["orders_inserted"] > 0:
            record_central_audit_event(
                session,
                source_namespace=ns,
                event_domain="OPERATIONS",
                event_action="SYNTHETIC_DATASET_IMPORT",
                summary_vi=(
                    f"Nhập bộ dữ liệu tổng hợp {cfg.dataset_code} ({cfg.run_id}): "
                    f"+{stats['customers_inserted']} khách hàng, +{stats['orders_inserted']} đơn hàng "
                    f"({plan.start_date} – {plan.end_date}, DEMO_SYNTHETIC_DATA)."
                ),
                actor_user_id=admin_uid,
                actor_username=cfg.actor_label,
                actor_role="admin",
                target_type="SYNTHETIC_DATASET",
                target_id=cfg.dataset_code,
                details={**plan.summary, **stats},
            )
        session.commit()

    invalidate_catalog_cache(ns)

    # Publish through the real Bronze -> Silver -> Data Contract -> Gold pipeline via SalesImportWorker
    if publish_gold:
        with session_scope(settings) as session:
            # Ensure no duplicate active job for this batch
            existing_job = session.scalar(
                select(SalesImportJob).where(
                    SalesImportJob.batch_id == sales_batch_id,
                    SalesImportJob.status.in_(("QUEUED", "RUNNING")),
                )
            )
            if existing_job is None:
                now_j = datetime.now(timezone.utc)
                session.add(
                    SalesImportJob(
                        public_id=f"sjob_{secrets.token_hex(9)}",
                        batch_id=sales_batch_id,
                        job_type="PUBLISH_ONLY",
                        status="QUEUED",
                        checkpoint="DB_COMMITTED",
                        attempt_count=0,
                        max_attempts=3,
                        created_at=now_j,
                        db_committed_at=now_j,
                        updated_at=now_j,
                    )
                )
                session.commit()

        worker = SalesImportWorker(lambda: settings, worker_id=f"syn_pub_{cfg.run_id[:16]}")
        ran = worker.run_once(settings)
        with session_scope(settings) as session:
            b_after = session.get(SalesImportBatch, sales_batch_id)
            if b_after is not None and b_after.publish_status == "PUBLISHED":
                stats["gold_published"] = True
                stats["gold_snapshot_id"] = b_after.snapshot_id
                stats["gold_run_id"] = b_after.gold_run_id
            elif not ran:
                pub_row = session.scalar(
                    select(SalesPublishState).where(
                        SalesPublishState.source_namespace == ns,
                        SalesPublishState.currency == "VND",
                        SalesPublishState.data_classification == SYNTHETIC_DATA_CLASSIFICATION,
                    )
                )
                if pub_row is not None:
                    stats["gold_published"] = bool(pub_row.published_snapshot_id)
                    stats["gold_snapshot_id"] = pub_row.published_snapshot_id
                    stats["gold_run_id"] = pub_row.published_gold_run_id

    _write_checkpoint(
        cfg.checkpoint_path,
        {
            "dataset_code": cfg.dataset_code,
            "run_id": cfg.run_id,
            "stage": "COMPLETED",
            "stats": stats,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        },
    )

    if cfg.manifest_path is not None:
        manifest_payload = {
            "version": f"synthetic-dataset-{GENERATOR_VERSION}",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "dataset_code": cfg.dataset_code,
            "run_id": cfg.run_id,
            "generator_version": GENERATOR_VERSION,
            "seed": cfg.seed,
            "actor": cfg.actor_label,
            "data_classification": SYNTHETIC_DATA_CLASSIFICATION,
            "payment_source": SYNTHETIC_PAYMENT_METHOD,
            "source_namespace": ns,
            "date_range": {"start_date": plan.start_date.isoformat(), "end_date": plan.end_date.isoformat()},
            "personas": [asdict(p) for p in _PERSONA_SPECS],
            "basket_templates": list(_BASKET_TEMPLATES),
            "branch_target_weights": dict(_BRANCH_TARGET_WEIGHTS),
            "assumptions": plan.assumptions,
            "summary": plan.summary,
            "apply_stats": stats,
        }
        cfg.manifest_path.parent.mkdir(parents=True, exist_ok=True)
        cfg.manifest_path.write_text(json.dumps(manifest_payload, ensure_ascii=False, indent=2), encoding="utf-8")

    return stats


def reconcile_synthetic_dataset(
    session: Session,
    *,
    source_namespace: str,
    dataset_code: str,
    expected_customers: int | None = None,
    expected_orders: int | None = None,
) -> dict[str, Any]:
    """Strict post-import database reconciliation across Commerce, Sales, Customers, Marketing, and Inventory."""
    email_pat = f"%.{dataset_code.lower()}@example.test"
    ref_pat = f"{dataset_code}:%"
    idemp_pat = f"{dataset_code}:%"

    cust_sf_cnt = int(
        session.scalar(
            select(func.count(StorefrontCustomerAccount.id)).where(
                StorefrontCustomerAccount.source_namespace == source_namespace,
                StorefrontCustomerAccount.email_normalized.like(email_pat),
            )
        )
        or 0
    )
    cust_prof_cnt = int(
        session.scalar(
            select(func.count(CustomerProfile.id)).where(
                CustomerProfile.source_namespace == source_namespace,
                CustomerProfile.external_customer_ref.like(ref_pat),
            )
        )
        or 0
    )

    com_orders_agg = session.execute(
        text(
            """
            SELECT COUNT(*) AS cnt,
                   COUNT(DISTINCT customer_account_id) AS distinct_customers,
                   COALESCE(SUM(subtotal_vnd), 0)::BIGINT AS subtotal_vnd,
                   COALESCE(SUM(discount_vnd), 0)::BIGINT AS discount_vnd,
                   COALESCE(SUM(shipping_fee_vnd), 0)::BIGINT AS shipping_fee_vnd,
                   COALESCE(SUM(tax_vnd), 0)::BIGINT AS tax_vnd,
                   COALESCE(SUM(total_payable_vnd), 0)::BIGINT AS total_payable_vnd,
                   COALESCE(SUM(paid_amount_vnd), 0)::BIGINT AS paid_amount_vnd,
                   SUM(CASE WHEN stock_deducted IS TRUE THEN 1 ELSE 0 END)::INT AS stock_deducted_cnt,
                   SUM(CASE WHEN data_classification <> 'DEMO_SYNTHETIC_DATA' THEN 1 ELSE 0 END)::INT AS non_synth_cnt,
                   SUM(CASE WHEN environment_mode <> 'SANDBOX_TEST' THEN 1 ELSE 0 END)::INT AS non_sandbox_cnt
            FROM commerce_orders
            WHERE source_namespace = :ns AND idempotency_key LIKE :ipat
            """
        ),
        {"ns": source_namespace, "ipat": idemp_pat},
    ).mappings().one()

    com_items_agg = session.execute(
        text(
            """
            SELECT COUNT(*) AS line_cnt,
                   COALESCE(SUM(oi.quantity), 0)::BIGINT AS qty_sum,
                   COALESCE(SUM(oi.line_net_vnd), 0)::BIGINT AS line_net_sum,
                   COALESCE(SUM(oi.promo_discount_vnd), 0)::BIGINT AS promo_disc_sum
            FROM commerce_order_items oi
            JOIN commerce_orders o ON o.id = oi.order_id
            WHERE o.source_namespace = :ns AND o.idempotency_key LIKE :ipat
            """
        ),
        {"ns": source_namespace, "ipat": idemp_pat},
    ).mappings().one()

    sales_orders_agg = session.execute(
        text(
            """
            SELECT COUNT(*) AS cnt,
                   COUNT(DISTINCT order_date) AS distinct_days,
                   MIN(order_date)::TEXT AS min_date,
                   MAX(order_date)::TEXT AS max_date,
                   COALESCE(SUM(total_quantity), 0)::BIGINT AS qty_sum,
                   COALESCE(SUM(total_revenue), 0)::BIGINT AS rev_sum
            FROM sales_orders so
            WHERE so.source_namespace = :ns
              AND EXISTS (
                  SELECT 1 FROM commerce_orders co
                  WHERE co.synced_sales_order_id = so.id AND co.idempotency_key LIKE :ipat
              )
            """
        ),
        {"ns": source_namespace, "ipat": idemp_pat},
    ).mappings().one()

    sales_items_agg = session.execute(
        text(
            """
            SELECT COUNT(*) AS line_cnt,
                   COALESCE(SUM(si.quantity), 0)::BIGINT AS qty_sum,
                   COALESCE(SUM(si.line_revenue), 0)::BIGINT AS rev_sum,
                   COALESCE(SUM(si.line_cogs), 0)::BIGINT AS cogs_sum,
                   COALESCE(SUM(si.line_gross_profit), 0)::BIGINT AS gp_sum
            FROM sales_order_items si
            JOIN sales_orders so ON so.id = si.order_id
            WHERE so.source_namespace = :ns
              AND EXISTS (
                  SELECT 1 FROM commerce_orders co
                  WHERE co.synced_sales_order_id = so.id AND co.idempotency_key LIKE :ipat
              )
            """
        ),
        {"ns": source_namespace, "ipat": idemp_pat},
    ).mappings().one()

    links_cnt = int(
        session.execute(
            text(
                """
                SELECT COUNT(*) FROM customer_order_links col
                JOIN commerce_orders co ON co.synced_sales_order_id = col.sales_order_id
                WHERE col.source_namespace = :ns AND co.idempotency_key LIKE :ipat
                """
            ),
            {"ns": source_namespace, "ipat": idemp_pat},
        ).scalar()
        or 0
    )

    synth_pay_events_cnt = int(
        session.execute(
            text(
                """
                SELECT COUNT(*) FROM commerce_order_events e
                JOIN commerce_orders co ON co.id = e.order_id
                WHERE co.source_namespace = :ns AND co.idempotency_key LIKE :ipat
                  AND e.event_type = 'SYNTHETIC_PAYMENT_RECORDED'
                """
            ),
            {"ns": source_namespace, "ipat": idemp_pat},
        ).scalar()
        or 0
    )

    # Check chronological, line-bounds, duplicate SKU, and future date violations directly in SQL
    bad_line_bounds = int(
        session.execute(
            text(
                """
                SELECT COUNT(*) FROM (
                    SELECT o.id, COUNT(oi.id) AS lc, COUNT(DISTINCT oi.product_id) AS dc
                    FROM commerce_orders o
                    JOIN commerce_order_items oi ON oi.order_id = o.id
                    WHERE o.source_namespace = :ns AND o.idempotency_key LIKE :ipat
                    GROUP BY o.id
                    HAVING COUNT(oi.id) < 1 OR COUNT(oi.id) > 10 OR COUNT(oi.id) <> COUNT(DISTINCT oi.product_id)
                ) sub
                """
            ),
            {"ns": source_namespace, "ipat": idemp_pat},
        ).scalar()
        or 0
    )
    reg_after_order = int(
        session.execute(
            text(
                """
                SELECT COUNT(*) FROM commerce_orders o
                JOIN storefront_customer_accounts a ON a.id = o.customer_account_id
                WHERE o.source_namespace = :ns AND o.idempotency_key LIKE :ipat
                  AND a.created_at >= o.created_at
                """
            ),
            {"ns": source_namespace, "ipat": idemp_pat},
        ).scalar()
        or 0
    )

    # Sum by day == total, sum by branch == total
    daily_sum = int(
        session.execute(
            text(
                """
                SELECT COALESCE(SUM(day_rev), 0)::BIGINT FROM (
                    SELECT order_date, SUM(total_revenue) AS day_rev
                    FROM sales_orders so
                    WHERE so.source_namespace = :ns
                      AND EXISTS (SELECT 1 FROM commerce_orders co WHERE co.synced_sales_order_id = so.id AND co.idempotency_key LIKE :ipat)
                    GROUP BY order_date
                ) d
                """
            ),
            {"ns": source_namespace, "ipat": idemp_pat},
        ).scalar()
        or 0
    )
    branch_sum = int(
        session.execute(
            text(
                """
                SELECT COALESCE(SUM(b_rev), 0)::BIGINT FROM (
                    SELECT location_id, SUM(total_revenue) AS b_rev
                    FROM sales_orders so
                    WHERE so.source_namespace = :ns
                      AND EXISTS (SELECT 1 FROM commerce_orders co WHERE co.synced_sales_order_id = so.id AND co.idempotency_key LIKE :ipat)
                    GROUP BY location_id
                ) b
                """
            ),
            {"ns": source_namespace, "ipat": idemp_pat},
        ).scalar()
        or 0
    )

    fake_vnpay_cnt = int(
        session.execute(
            text(
                """
                SELECT COUNT(*) FROM commerce_payment_attempts pa
                JOIN commerce_orders co ON co.id = pa.order_id
                WHERE co.source_namespace = :ns AND co.idempotency_key LIKE :ipat
                """
            ),
            {"ns": source_namespace, "ipat": idemp_pat},
        ).scalar()
        or 0
    )
    fake_btr_cnt = int(
        session.execute(
            text(
                """
                SELECT COUNT(*) FROM commerce_bank_transfer_requests btr
                JOIN commerce_orders co ON co.id = btr.order_id
                WHERE co.source_namespace = :ns AND co.idempotency_key LIKE :ipat
                """
            ),
            {"ns": source_namespace, "ipat": idemp_pat},
        ).scalar()
        or 0
    )

    checks = {
        "customers_sf_eq_profiles": cust_sf_cnt == cust_prof_cnt,
        "every_customer_has_orders": int(com_orders_agg["distinct_customers"]) == cust_sf_cnt,
        "expected_customers_match": (expected_customers is None or cust_sf_cnt == expected_customers),
        "expected_orders_match": (expected_orders is None or int(com_orders_agg["cnt"]) == expected_orders),
        "commerce_eq_sales_orders_count": int(com_orders_agg["cnt"]) == int(sales_orders_agg["cnt"]) == links_cnt == synth_pay_events_cnt,
        "commerce_eq_sales_items_count": int(com_items_agg["line_cnt"]) == int(sales_items_agg["line_cnt"]),
        "commerce_eq_sales_qty": int(com_items_agg["qty_sum"]) == int(sales_orders_agg["qty_sum"]) == int(sales_items_agg["qty_sum"]),
        "merchandise_revenue_parity": int(com_items_agg["line_net_sum"]) == int(sales_orders_agg["rev_sum"]) == int(sales_items_agg["rev_sum"]),
        "collected_paid_eq_merch_plus_ship": (
            int(com_orders_agg["paid_amount_vnd"])
            == int(com_orders_agg["total_payable_vnd"])
            == int(com_items_agg["line_net_sum"]) + int(com_orders_agg["shipping_fee_vnd"])
        ),
        "daily_sum_eq_total": daily_sum == int(sales_orders_agg["rev_sum"]),
        "branch_sum_eq_total": branch_sum == int(sales_orders_agg["rev_sum"]),
        "gross_profit_equation_exact": int(sales_items_agg["rev_sum"]) - int(sales_items_agg["cogs_sum"]) == int(sales_items_agg["gp_sum"]),
        "zero_bad_line_bounds_or_dup_skus": bad_line_bounds == 0,
        "zero_reg_after_order": reg_after_order == 0,
        "zero_live_stock_deductions": int(com_orders_agg["stock_deducted_cnt"]) == 0,
        "strict_synthetic_classification": int(com_orders_agg["non_synth_cnt"]) == 0 and int(com_orders_agg["non_sandbox_cnt"]) == 0,
        "zero_fake_vnpay_or_bank_transfer_rows": fake_vnpay_cnt == 0 and fake_btr_cnt == 0,
    }

    return {
        "ok": all(checks.values()),
        "dataset_code": dataset_code,
        "source_namespace": source_namespace,
        "customers_storefront": cust_sf_cnt,
        "customers_profiles": cust_prof_cnt,
        "commerce_orders": dict(com_orders_agg),
        "commerce_items": dict(com_items_agg),
        "sales_orders": dict(sales_orders_agg),
        "sales_items": dict(sales_items_agg),
        "customer_order_links": links_cnt,
        "synthetic_payment_events": synth_pay_events_cnt,
        "checks": checks,
    }


def rollback_synthetic_dataset(
    settings: Settings,
    *,
    source_namespace: str,
    dataset_code: str,
    batch_size: int = 250,
    republish_gold: bool = False,
) -> dict[str, Any]:
    """Safely remove ONLY records tagged with `dataset_code` (never TRUNCATE CASCADE, never touches outside records)."""
    email_pat = f"%.{dataset_code.lower()}@example.test"
    ref_pat = f"{dataset_code}:%"
    idemp_pat = f"{dataset_code}:%"

    deleted = {
        "dataset_code": dataset_code,
        "commerce_orders_deleted": 0,
        "sales_orders_deleted": 0,
        "marketing_attributions_deleted": 0,
        "storefront_customers_deleted": 0,
        "customer_profiles_deleted": 0,
        "sales_batches_deleted": 0,
    }

    # Delete orders in batches to keep locks & transaction size small
    affected_campaign_ids: set[int] = set()
    while True:
        with session_scope(settings) as session:
            rows = session.execute(
                select(CommerceOrder.id, CommerceOrder.synced_sales_order_id)
                .where(
                    CommerceOrder.source_namespace == source_namespace,
                    CommerceOrder.idempotency_key.like(idemp_pat),
                )
                .limit(batch_size)
            ).all()
            if not rows:
                break
            co_ids = [int(r[0]) for r in rows]
            so_ids = [int(r[1]) for r in rows if r[1] is not None]

            if so_ids:
                cids = list(
                    session.scalars(
                        select(MarketingOrderAttribution.campaign_id)
                        .where(MarketingOrderAttribution.sales_order_id.in_(so_ids))
                        .distinct()
                    ).all()
                )
                affected_campaign_ids.update(int(c) for c in cids)
                res_m = session.execute(
                    delete(MarketingOrderAttribution).where(MarketingOrderAttribution.sales_order_id.in_(so_ids))
                )
                deleted["marketing_attributions_deleted"] += int(res_m.rowcount or 0)

            res_co = session.execute(delete(CommerceOrder).where(CommerceOrder.id.in_(co_ids)))
            deleted["commerce_orders_deleted"] += int(res_co.rowcount or 0)
            if so_ids:
                res_so = session.execute(delete(SalesOrder).where(SalesOrder.id.in_(so_ids)))
                deleted["sales_orders_deleted"] += int(res_so.rowcount or 0)
            session.commit()

    with session_scope(settings) as session:
        # Clean synthetic sales_import_batches belonging strictly to this dataset_code
        res_b = session.execute(
            delete(SalesImportBatch).where(
                SalesImportBatch.source_namespace == source_namespace,
                SalesImportBatch.batch_group_id == dataset_code[:32],
                SalesImportBatch.raw_artifact_relpath.like(f"synthetic_datasets/{dataset_code.lower()}/%"),
            )
        )
        deleted["sales_batches_deleted"] = int(res_b.rowcount or 0)

        res_sf = session.execute(
            delete(StorefrontCustomerAccount).where(
                StorefrontCustomerAccount.source_namespace == source_namespace,
                StorefrontCustomerAccount.email_normalized.like(email_pat),
            )
        )
        deleted["storefront_customers_deleted"] = int(res_sf.rowcount or 0)

        res_cp = session.execute(
            delete(CustomerProfile).where(
                CustomerProfile.source_namespace == source_namespace,
                CustomerProfile.external_customer_ref.like(ref_pat),
            )
        )
        deleted["customer_profiles_deleted"] = int(res_cp.rowcount or 0)

        for cid in affected_campaign_ids:
            camp = session.get(MarketingCampaign, cid)
            if camp is not None:
                camp.redeemed_orders_count = int(
                    session.scalar(
                        select(func.count(MarketingOrderAttribution.id)).where(
                            MarketingOrderAttribution.campaign_id == cid
                        )
                    )
                    or 0
                )

        session.commit()

    invalidate_catalog_cache(source_namespace)
    return deleted
