"""Idempotent catalog expansion to 390 active online SKUs + safe cleanup of old INACTIVE SKUs and orphan media files.

Safety & unified-inventory guarantees:
1. Validates all 90 expansion SKUs from the manifest (`status == VALIDATED`, real image verified via Pillow, unique SHA-256).
2. Creates the 7 new categories and 90 new ACTIVE SKUs at 0 stock first via ORM, with `ProductPriceAudit`,
   `CommerceProductProfile` (`is_published_online=True`), validated `CommerceProductMedia` via
   `store_validated_commerce_image`, and `CommerceBranchListing` on all ACTIVE `STORE` locations.
3. Seeds opening stock for the 90 new SKUs strictly via official idempotent `create_adjustment_doc`
   (`DISCREPANCY_ADJUSTMENT`), never mutating `StockBalance` directly.
4. Publishes any remaining ACTIVE Retail-only SKUs online (`is_published_online=True` + active store listings)
   so all 390/390 active SKUs are consistently available on both Retail and Storefront.
5. Safely deletes the 6 old INACTIVE no-image SKUs (`DA22-P-0007`, `0022`, `0044`, `0062`, `0085`, `0101`):
   - Strictly guards: `status == INACTIVE`, total stock/reserved/in-transit == 0, and 0 operational/commerce order lines.
   - Remaps their historical `sales_order_items` to matching same-category ACTIVE SKUs (safely merging lines when
     an order already contains the target SKU so `uq_sales_order_items_order_product` is preserved), recalculates
     `sales_orders` (`item_count`, `total_quantity`, `total_revenue`, `content_hash_sha256`), and deletes the 6 old rows.
6. Optionally purges ONLY unreferenced orphan files inside `<COMMERCE_STORAGE_DIR>/products/` (never touching `cms/`,
   payment QR, backups, or any file referenced by ANY `commerce_product_media` row across all namespaces), recording
   a full JSON audit manifest.
7. Optionally republishes Bronze -> Silver -> Gold via the official `SalesImportWorker` (`PUBLISH_ONLY`) pipeline.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import json
from pathlib import Path
import secrets
import sys
from typing import Any

from PIL import Image
from sqlalchemy import delete, func, select
from sqlalchemy.orm import selectinload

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
from app.modules.commerce.media_utils import store_validated_commerce_image  # noqa: E402
from app.modules.commerce.models import (  # noqa: E402
    CommerceBranchListing,
    CommerceCartItem,
    CommerceOrderItem,
    CommerceProductMedia,
    CommerceProductProfile,
    CommerceReview,
    CommerceStockReservation,
)
from app.modules.commerce.search_utils import (  # noqa: E402
    build_product_search_text,
    extract_pack_spec_from_name,
    invalidate_catalog_cache,
    normalize_vi,
)
from app.modules.inventory.models import (  # noqa: E402
    StockBalance,
    StockTransferLine,
    StockTransferReceiptLine,
    StocktakeLine,
)
from app.modules.inventory.schemas import AdjustmentDocLineInput, CreateAdjustmentDocRequest  # noqa: E402
from app.modules.inventory.service import create_adjustment_doc  # noqa: E402
from app.modules.organization.models import OrgLocation  # noqa: E402
from app.modules.products.models import (  # noqa: E402
    InventoryAdjustment,
    Product,
    ProductCategory,
    ProductPriceAudit,
)
from app.modules.products.repository import get_or_create_category  # noqa: E402
from app.modules.purchasing.models import GoodsReceiptLine, PurchaseOrderLine, PurchaseVendorReturnLine  # noqa: E402
from app.modules.sales.models import (  # noqa: E402
    OperationalSaleLine,
    SalesImportBatch,
    SalesImportJob,
    SalesOrder,
    SalesOrderItem,
    SalesPublishState,
)
from app.modules.sales.parser import compute_order_content_hash  # noqa: E402
from app.modules.sales.profiles import resolve_sales_source_profile  # noqa: E402
from app.modules.sales.worker import SalesImportWorker  # noqa: E402

import app.modules.audit.models  # noqa: E401,E402,F401
import app.modules.customers.models  # noqa: E401,E402,F401
import app.modules.finance.models  # noqa: E401,E402,F401
import app.modules.inventory.models  # noqa: E401,E402,F401
import app.modules.marketing.models  # noqa: E401,E402,F401
import app.modules.product_recommender.models  # noqa: E401,E402,F401
import app.modules.replenishment.models  # noqa: E401,E402,F401
import app.modules.simulation.models  # noqa: E401,E402,F401
import app.modules.tenant.models  # noqa: E401,E402,F401

POLICY_NOTE_DEFAULT = (
    "Hỗ trợ kiểm tra sản phẩm khi nhận tại quầy hoặc khi giao hàng. "
    "Vui lòng gửi yêu cầu hỗ trợ trong mục Đơn hàng của tôi nếu sản phẩm bị hư hỏng, rách bao bì hoặc giao nhầm."
)

POLICY_NOTE_ALCOHOL = (
    "Sản phẩm đồ uống có cồn chỉ dành cho khách hàng từ đủ 18 tuổi trở lên. "
    "Vui lòng thưởng thức có trách nhiệm và không điều khiển phương tiện sau khi sử dụng. "
    "Hỗ trợ kiểm tra nguyên vẹn bao bì khi nhận hàng."
)

CATEGORY_USAGE_NOTE = {
    "Thực phẩm đông lạnh & Chế biến": "Bảo quản lạnh/đông theo hướng dẫn trên bao bì; rã đông tự nhiên và chế biến chín kỹ trước khi thưởng thức.",
    "Sữa chua, Phô mai & Bánh tươi": "Bảo quản ngăn mát 2–8°C đối với sản phẩm lạnh và nơi khô thoáng với bánh tươi; dùng ngon nhất trước hạn sử dụng.",
    "Mẹ và Bé": "Kiểm tra kỹ thông tin độ tuổi, liều lượng và hướng dẫn sử dụng trên bao bì trước khi dùng cho bé.",
    "Xốt nấu ăn & Gia vị lẩu": "Giúp chế biến món ăn chuẩn vị nhanh chóng; đậy kín nắp và bảo quản mát sau khi mở bao bì.",
    "Bia & Đồ uống tiệc": "Ngon hơn khi ướp lạnh 4–8°C. Sản phẩm dành cho người từ đủ 18 tuổi trở lên; thưởng thức có trách nhiệm, không lái xe khi đã uống.",
    "Sức khỏe & Thực phẩm bổ sung": "Sử dụng đúng liều lượng khuyến nghị trên bao bì; sản phẩm hỗ trợ dinh dưỡng và sinh hoạt hằng ngày, bảo quản nơi khô ráo thoáng mát.",
    "Thú cưng & Văn phòng phẩm": "Bảo quản nơi khô thoáng, đậy kín túi thức ăn thú cưng sau khi mở để giữ độ giòn và hương vị.",
}

# Semantic same-category remap targets for the 6 legacy INACTIVE no-image SKUs before safe deletion
INACTIVE_SKU_REMAP: dict[str, str] = {
    "DA22-P-0007": "DA22-P-0008",  # Pepsi 330ml -> Fanta Cam 330ml (Đồ uống)
    "DA22-P-0022": "DA22-P-0327",  # Phô mai Con Bò Cười 8 miếng -> Phô mai Con Bò Cười vị truyền thống hộp 8 miếng 112g
    "DA22-P-0044": "DA22-P-0169",  # Miến Phú Hương 55g -> Miến sườn heo ăn liền Acecook Phú Hương gói 62g
    "DA22-P-0062": "DA22-P-0189",  # Nước tương Maggi 500ml -> Dầu hào Maggi chai thủy tinh 255g (Gia vị)
    "DA22-P-0085": "DA22-P-0226",  # Dầu gội Head & Shoulders 170ml -> Dầu gội sạch gàu Clear Mát Lạnh Bạc Hà chai 330ml
    "DA22-P-0101": "DA22-P-0233",  # Nước tẩy bồn cầu Vim 600ml -> Viên treo bồn cầu Vim Power 5 vỉ 2 viên
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _make_slug(product_name: str, sku: str) -> str:
    name_part = normalize_vi(product_name).replace(" ", "-")[:100].strip("-")
    sku_part = normalize_vi(sku).replace(" ", "-")[:32].strip("-")
    slug = f"{name_part}-{sku_part}".strip("-")
    return slug[:140] or sku_part or "san-pham"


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


def _build_branded_copy(
    product_name: str,
    brand_name: str,
    category_name: str,
    pack_spec: str | None,
    unit: str | None,
) -> tuple[str, str, dict[str, str], str]:
    spec_text = pack_spec or unit or "tiêu chuẩn"
    short_desc = f"{product_name} ({spec_text}) — thương hiệu {brand_name}, nhóm {category_name.lower()}."[:300]
    usage = CATEGORY_USAGE_NOTE.get(
        category_name,
        "Bảo quản nơi khô ráo, thoáng mát và kiểm tra kỹ bao bì trước khi sử dụng.",
    )
    full_desc = (
        f"{product_name} thuộc thương hiệu {brand_name}, nhóm hàng {category_name}, đóng gói quy cách {spec_text}. "
        f"{usage} Kiểm tra tồn khả dụng theo từng chi nhánh trước khi đặt nhận tại quầy hoặc giao tận nơi."
    )
    specs: dict[str, str] = {"Thương hiệu": brand_name, "Nhóm hàng": category_name}
    if pack_spec:
        specs["Quy cách"] = pack_spec
    if unit:
        specs["Đơn vị bán"] = unit
    policy = POLICY_NOTE_ALCOHOL if category_name == "Bia & Đồ uống tiệc" else POLICY_NOTE_DEFAULT
    return short_desc, full_desc, specs, policy


def _deterministic_qty(sku: str, loc_code: str, *, is_warehouse: bool) -> int:
    digest = hashlib.sha256(f"exp390:{sku}:{loc_code}".encode("utf-8")).digest()
    val = int.from_bytes(digest[:2], "big")
    if is_warehouse:
        return 20 + (val % 16)  # 20..35 in central warehouse
    return 7 + (val % 9)  # 7..15 per retail branch


def _verify_image_file(path: Path) -> tuple[bytes, int, int, str]:
    raw = path.read_bytes()
    if not raw:
        raise ValueError(f"Empty image file: {path}")
    with Image.open(path) as im:
        fmt = (im.format or "").upper()
        if fmt not in ("WEBP", "PNG", "JPEG"):
            raise ValueError(f"Unsupported format {fmt} for {path}")
        w, h = im.size
        im.verify()
    return raw, int(w), int(h), hashlib.sha256(raw).hexdigest()


def _validate_expansion_manifest(
    *,
    manifest_path: Path,
    images_dir: Path,
) -> tuple[list[dict[str, Any]], list[str]]:
    errors: list[str] = []
    if not manifest_path.is_file():
        return [], [f"Missing manifest JSON: {manifest_path}"]
    if not images_dir.is_dir():
        return [], [f"Missing images directory: {images_dir}"]

    raw_doc = json.loads(manifest_path.read_text(encoding="utf-8"))
    items = list(raw_doc.get("items") or [])
    if not items:
        return [], ["Expansion manifest has 0 items."]

    seen_skus: set[str] = set()
    seen_sha: dict[str, str] = {}
    validated: list[dict[str, Any]] = []

    for idx, row in enumerate(items, start=1):
        sku = str(row.get("sku") or "").strip()
        status = str(row.get("status") or "").strip().upper()
        if not sku:
            errors.append(f"Row {idx}: missing sku")
            continue
        if sku in seen_skus:
            errors.append(f"Duplicate SKU in manifest: {sku}")
            continue
        seen_skus.add(sku)
        if status != "VALIDATED":
            errors.append(f"SKU {sku} status is '{status}' (must be VALIDATED)")
            continue

        img_path = (images_dir / f"{sku}.webp").resolve()
        try:
            img_path.relative_to(images_dir.resolve())
        except ValueError:
            errors.append(f"Path traversal blocked for {sku}")
            continue
        if not img_path.is_file():
            errors.append(f"Missing validated WebP image for {sku}: {img_path}")
            continue
        try:
            img_bytes, w, h, sha = _verify_image_file(img_path)
        except Exception as exc:
            errors.append(f"Image verification failed for {sku}: {exc}")
            continue

        if sha in seen_sha:
            errors.append(f"Duplicate image SHA-256 between {seen_sha[sha]} and {sku}")
            continue
        seen_sha[sha] = sku

        sell = Decimal(str(row["new_selling_price_vnd"])).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        cost = Decimal(str(row["new_cost_price_vnd"])).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if sell <= 0 or cost <= 0 or cost >= sell:
            errors.append(f"Invalid price/cost for {sku}: sell={sell}, cost={cost}")
            continue

        validated.append(
            {
                **row,
                "_img_path": img_path,
                "_img_bytes": img_bytes,
                "_img_w": w,
                "_img_h": h,
                "_img_sha": sha,
                "_sell_dec": sell,
                "_cost_dec": cost,
            }
        )

    return validated, errors


def _remap_and_delete_inactive_skus(
    session,
    *,
    ns: str,
    existing_prods: dict[str, Product],
    apply: bool,
) -> dict[str, Any]:
    stats: dict[str, Any] = {
        "inactive_skus_found": [],
        "inactive_skus_deleted": [],
        "inactive_skus_blocked": [],
        "sales_items_remapped": 0,
        "sales_items_merged": 0,
        "sales_orders_recalculated": 0,
        "sales_publish_version_bumped": False,
    }
    inactive_rows = [
        p for p in existing_prods.values() if p.status == "INACTIVE" and p.external_product_id in INACTIVE_SKU_REMAP
    ]
    inactive_rows.sort(key=lambda p: p.external_product_id)
    if not inactive_rows:
        return stats

    stats["inactive_skus_found"] = [p.external_product_id for p in inactive_rows]

    # Guard every candidate INACTIVE product strictly before mutating anything
    safe_map: dict[str, tuple[Product, Product]] = {}
    for old_prod in inactive_rows:
        old_sku = old_prod.external_product_id
        target_sku = INACTIVE_SKU_REMAP[old_sku]
        target_prod = existing_prods.get(target_sku)
        if target_prod is None or target_prod.status != "ACTIVE":
            stats["inactive_skus_blocked"].append({"sku": old_sku, "reason": f"Target active SKU {target_sku} not found"})
            continue

        # Check zero stock & zero operational/commerce dependencies
        stock_totals = session.execute(
            select(
                func.coalesce(func.sum(func.abs(StockBalance.on_hand_quantity)), 0),
                func.coalesce(func.sum(func.abs(StockBalance.reserved_quantity)), 0),
                func.coalesce(func.sum(func.abs(StockBalance.inbound_in_transit_quantity)), 0),
                func.coalesce(func.sum(func.abs(StockBalance.outbound_in_transit_quantity)), 0),
            ).where(StockBalance.source_namespace == ns, StockBalance.product_id == old_prod.id)
        ).one()
        if any(int(x or 0) != 0 for x in stock_totals):
            stats["inactive_skus_blocked"].append({"sku": old_sku, "reason": f"Non-zero stock balances: {tuple(stock_totals)}"})
            continue

        dep_checks = [
            ("commerce_order_items", CommerceOrderItem),
            ("commerce_stock_reservations", CommerceStockReservation),
            ("commerce_reviews", CommerceReview),
            ("operational_sale_lines", OperationalSaleLine),
            ("purchase_order_lines", PurchaseOrderLine),
            ("goods_receipt_lines", GoodsReceiptLine),
            ("purchase_vendor_return_lines", PurchaseVendorReturnLine),
            ("stock_transfer_lines", StockTransferLine),
            ("stock_transfer_receipt_lines", StockTransferReceiptLine),
            ("stocktake_lines", StocktakeLine),
        ]
        blocked_dep = None
        for tbl_name, model_cls in dep_checks:
            cnt = int(
                session.scalar(select(func.count()).select_from(model_cls).where(model_cls.product_id == old_prod.id))
                or 0
            )
            if cnt > 0:
                blocked_dep = f"{tbl_name}={cnt}"
                break
        if blocked_dep:
            stats["inactive_skus_blocked"].append({"sku": old_sku, "reason": f"Protected dependency {blocked_dep}"})
            continue

        safe_map[old_sku] = (old_prod, target_prod)

    if not safe_map:
        return stats

    old_sku_set = set(safe_map.keys())
    # Find all SalesOrders containing any of the old INACTIVE SKUs
    affected_order_ids = list(
        session.scalars(
            select(func.distinct(SalesOrderItem.order_id))
            .join(SalesOrder, SalesOrder.id == SalesOrderItem.order_id)
            .where(
                SalesOrder.source_namespace == ns,
                SalesOrderItem.product_id.in_(old_sku_set),
            )
        ).all()
    )

    if affected_order_ids:
        # Process in chunks of 2000 orders to keep memory bounded
        for start in range(0, len(affected_order_ids), 2000):
            chunk_ids = affected_order_ids[start : start + 2000]
            orders = list(
                session.scalars(
                    select(SalesOrder)
                    .options(selectinload(SalesOrder.items))
                    .where(SalesOrder.id.in_(chunk_ids))
                    .order_by(SalesOrder.id.asc())
                ).all()
            )
            for order in orders:
                by_pid: dict[str, SalesOrderItem] = {it.product_id: it for it in order.items}
                items_to_delete: list[SalesOrderItem] = []
                changed = False

                for item in list(order.items):
                    pair = safe_map.get(item.product_id)
                    if pair is None:
                        continue
                    _, target_prod = pair
                    target_sku = target_prod.external_product_id
                    target_unit_int = Decimal(target_prod.selling_price).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
                    target_cost_dec = Decimal(target_prod.cost_price) if target_prod.cost_price is not None else None
                    changed = True

                    existing_target = by_pid.get(target_sku)
                    if existing_target is not None and existing_target.id != item.id:
                        # Merge into existing target line inside this order to keep (order_id, product_id) unique
                        stats["sales_items_merged"] += 1
                        if apply:
                            new_qty = int(existing_target.quantity) + int(item.quantity)
                            new_rev = (target_unit_int * Decimal(new_qty)).quantize(Decimal("1"))
                            existing_target.product_name = target_prod.product_name
                            existing_target.quantity = new_qty
                            existing_target.unit_price = target_unit_int
                            existing_target.line_revenue = new_rev
                            if existing_target.unit_cost_snapshot is not None and target_cost_dec is not None:
                                existing_target.unit_cost_snapshot = target_cost_dec
                                cogs = (target_cost_dec * Decimal(new_qty)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
                                existing_target.line_cogs = cogs
                                existing_target.line_gross_profit = new_rev - cogs
                            items_to_delete.append(item)
                    else:
                        stats["sales_items_remapped"] += 1
                        if apply:
                            new_qty = int(item.quantity)
                            new_rev = (target_unit_int * Decimal(new_qty)).quantize(Decimal("1"))
                            item.product_id = target_sku
                            item.product_name = target_prod.product_name
                            item.unit_price = target_unit_int
                            item.line_revenue = new_rev
                            if item.unit_cost_snapshot is not None and target_cost_dec is not None:
                                item.unit_cost_snapshot = target_cost_dec
                                cogs = (target_cost_dec * Decimal(new_qty)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
                                item.line_cogs = cogs
                                item.line_gross_profit = new_rev - cogs
                            by_pid.pop(pair[0].external_product_id, None)
                            by_pid[target_sku] = item

                if changed:
                    stats["sales_orders_recalculated"] += 1
                    if apply:
                        for dead_item in items_to_delete:
                            order.items.remove(dead_item)
                            session.delete(dead_item)
                        session.flush()
                        remaining = list(order.items)
                        order.item_count = len(remaining)
                        order.total_quantity = sum(int(x.quantity) for x in remaining)
                        order.total_revenue = sum((Decimal(x.line_revenue) for x in remaining), Decimal(0)).quantize(Decimal("1"))
                        order.content_hash_sha256 = compute_order_content_hash(
                            source_namespace=order.source_namespace,
                            external_order_id=order.external_order_id,
                            order_date=order.order_date,
                            channel=order.channel,
                            currency=order.currency,
                            items=remaining,
                        )
            if apply:
                session.flush()

    if apply:
        # Delete non-transactional catalog rows + zero-impact adjustments, then delete the 6 INACTIVE Product rows
        for old_sku, (old_prod, _) in sorted(safe_map.items()):
            for dep_model in (
                CommerceCartItem,
                CommerceBranchListing,
                CommerceProductMedia,
                CommerceProductProfile,
                InventoryAdjustment,
            ):
                session.execute(delete(dep_model).where(dep_model.product_id == old_prod.id))
            session.flush()
            session.delete(old_prod)
            existing_prods.pop(old_sku, None)
            stats["inactive_skus_deleted"].append(old_sku)
        session.flush()

        if stats["sales_orders_recalculated"] > 0:
            now = _now()
            pub_states = list(
                session.scalars(select(SalesPublishState).where(SalesPublishState.source_namespace == ns)).all()
            )
            for ps in pub_states:
                ps.data_version = int(ps.data_version) + 1
                ps.updated_at = now
                stats["sales_publish_version_bumped"] = True
    else:
        stats["inactive_skus_deleted"] = sorted(safe_map.keys())

    return stats


def _purge_orphan_product_media(
    *,
    settings,
    apply: bool,
    audit_out: Path | None,
) -> dict[str, Any]:
    """Delete ONLY unreferenced files inside <COMMERCE_STORAGE_DIR>/products/, preserving cms/ and all active media."""
    storage_root = settings.commerce_storage_dir.resolve()
    products_dir = (storage_root / "products").resolve()
    if not products_dir.is_dir():
        return {"ok": True, "products_dir": str(products_dir), "orphan_files_found": 0, "orphan_files_deleted": 0, "freed_bytes": 0}

    with session_scope(settings) as session:
        rows = session.execute(
            select(CommerceProductMedia.storage_relpath, CommerceProductMedia.thumbnail_relpath)
        ).all()

    referenced: set[Path] = set()
    for main_rel, thumb_rel in rows:
        for rel in (main_rel, thumb_rel):
            if rel:
                p = (storage_root / str(rel).replace("\\", "/")).resolve()
                referenced.add(p)

    orphans: list[dict[str, Any]] = []
    active_count = 0
    for fpath in sorted(products_dir.rglob("*")):
        if not fpath.is_file():
            continue
        rf = fpath.resolve()
        # Extra containment check: strictly inside products_dir, never cms/ or parent
        try:
            rf.relative_to(products_dir)
        except ValueError:
            continue
        if rf in referenced:
            active_count += 1
            continue
        data = rf.read_bytes()
        orphans.append(
            {
                "relpath": rf.relative_to(storage_root).as_posix(),
                "size_bytes": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
            }
        )
        if apply:
            rf.unlink()

    freed_bytes = sum(int(x["size_bytes"]) for x in orphans)
    result = {
        "ok": True,
        "mode": "APPLY" if apply else "DRY_RUN",
        "products_dir": str(products_dir),
        "active_files_kept": active_count,
        "orphan_files_found": len(orphans),
        "orphan_files_deleted": len(orphans) if apply else 0,
        "freed_bytes": freed_bytes,
        "audited_at": _now().isoformat(),
    }
    if audit_out is not None and apply:
        audit_out.parent.mkdir(parents=True, exist_ok=True)
        audit_out.write_text(
            json.dumps({**result, "deleted_files": orphans}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        result["audit_out"] = str(audit_out)
    return result


def _trigger_gold_republish(*, settings, ns: str) -> dict[str, Any]:
    """Enqueue and execute a synchronous PUBLISH_ONLY job via SalesImportWorker to rebuild Bronze -> Silver -> Gold."""
    now = _now()
    profile = resolve_sales_source_profile(settings)
    with session_scope(settings) as session:
        latest_batch = session.scalar(
            select(SalesImportBatch)
            .where(
                SalesImportBatch.source_namespace == ns,
                SalesImportBatch.source_profile == profile.profile_id,
                SalesImportBatch.currency == profile.currency,
                SalesImportBatch.data_classification == profile.data_classification,
                SalesImportBatch.import_status == "COMMITTED",
            )
            .order_by(SalesImportBatch.id.desc())
            .limit(1)
        )
        if latest_batch is None:
            return {"published": False, "reason": "No COMMITTED SalesImportBatch found"}

        active_job = session.scalar(
            select(SalesImportJob).where(
                SalesImportJob.batch_id == latest_batch.id,
                SalesImportJob.status.in_(("QUEUED", "RUNNING")),
            )
        )
        if active_job is None:
            job = SalesImportJob(
                public_id=f"job_{secrets.token_hex(10)}",
                batch_id=latest_batch.id,
                job_type="PUBLISH_ONLY",
                status="QUEUED",
                checkpoint="DB_COMMITTED",
                max_attempts=3,
                attempt_count=0,
                created_at=now,
                updated_at=now,
            )
            latest_batch.publish_status = "PENDING"
            latest_batch.updated_at = now
            session.add(job)
            session.commit()
            job_public_id = job.public_id
        else:
            job_public_id = active_job.public_id

    worker = SalesImportWorker(lambda: settings, worker_id=f"expand390_{secrets.token_hex(4)}")
    processed = worker.run_once(settings)
    with session_scope(settings) as session:
        job_row = session.scalar(select(SalesImportJob).where(SalesImportJob.public_id == job_public_id))
        pub_state = session.scalar(
            select(SalesPublishState).where(SalesPublishState.source_namespace == ns).limit(1)
        )
        return {
            "published": bool(job_row and job_row.status == "SUCCEEDED"),
            "worker_processed": bool(processed),
            "job_public_id": job_public_id,
            "job_status": job_row.status if job_row else None,
            "job_error": job_row.error_message if job_row else None,
            "published_version": int(pub_state.published_version) if pub_state else None,
            "data_version": int(pub_state.data_version) if pub_state else None,
        }


def run_expansion_and_cleanup(
    *,
    manifest_path: Path,
    images_dir: Path,
    namespace_override: str | None,
    apply: bool,
    seed_opening_stock: bool,
    delete_inactive_old: bool,
    publish_all_active_online: bool,
    purge_orphan_media: bool,
    purge_audit_out: Path | None,
    publish_gold: bool,
) -> dict[str, Any]:
    settings = get_settings()
    ns = (namespace_override or resolve_sales_source_profile(settings).source_namespace).strip()

    validated_items, errors = _validate_expansion_manifest(
        manifest_path=manifest_path,
        images_dir=images_dir,
    )
    report: dict[str, Any] = {
        "ok": len(errors) == 0,
        "mode": "APPLY" if apply else "DRY_RUN",
        "source_namespace": ns,
        "expansion_items_validated": len(validated_items),
        "errors": errors,
        "categories_ensured": [],
        "products_created": 0,
        "products_skipped_existing": 0,
        "profiles_created": 0,
        "profiles_updated": 0,
        "media_inserted": 0,
        "media_skipped_existing": 0,
        "existing_retail_only_published": 0,
        "branch_listings_upserted": 0,
        "opening_stock_docs_created": 0,
        "opening_stock_docs_replayed": 0,
    }
    if errors:
        return report

    with session_scope(settings) as session:
        def _snapshot_counts() -> dict[str, int]:
            total_p = int(session.scalar(select(func.count(Product.id)).where(Product.source_namespace == ns)) or 0)
            active_p = int(
                session.scalar(
                    select(func.count(Product.id)).where(Product.source_namespace == ns, Product.status == "ACTIVE")
                )
                or 0
            )
            published_p = int(
                session.scalar(
                    select(func.count(CommerceProductProfile.id))
                    .join(Product, Product.id == CommerceProductProfile.product_id)
                    .where(
                        CommerceProductProfile.source_namespace == ns,
                        CommerceProductProfile.is_published_online.is_(True),
                        Product.status == "ACTIVE",
                    )
                )
                or 0
            )
            with_media_p = int(
                session.scalar(
                    select(func.count(func.distinct(CommerceProductMedia.product_id))).where(
                        CommerceProductMedia.source_namespace == ns,
                    )
                )
                or 0
            )
            active_cats = int(
                session.scalar(
                    select(func.count(func.distinct(Product.category_id))).where(
                        Product.source_namespace == ns, Product.status == "ACTIVE"
                    )
                )
                or 0
            )
            return {
                "total_skus": total_p,
                "active_skus": active_p,
                "inactive_skus": total_p - active_p,
                "published_online_active_skus": published_p,
                "retail_only_active_skus": active_p - published_p,
                "skus_with_media": with_media_p,
                "active_categories": active_cats,
            }

        report["before_counts"] = _snapshot_counts()

        admin_row = session.scalar(
            select(AuthUser)
            .where(AuthUser.is_admin.is_(True), AuthUser.is_active.is_(True))
            .order_by(AuthUser.id.asc())
            .limit(1)
        )
        if admin_row is None:
            report["ok"] = False
            report["errors"].append("No active admin AuthUser found.")
            return report
        admin_pub = _build_admin_public(admin_row)
        now = _now()

        existing_prods: dict[str, Product] = {
            p.external_product_id: p
            for p in session.scalars(select(Product).where(Product.source_namespace == ns)).all()
        }
        active_stores = list(
            session.scalars(
                select(OrgLocation)
                .where(
                    OrgLocation.source_namespace == ns,
                    OrgLocation.location_type == "STORE",
                    OrgLocation.status == "ACTIVE",
                )
                .order_by(OrgLocation.location_code.asc())
            ).all()
        )
        warehouse_locs = list(
            session.scalars(
                select(OrgLocation)
                .where(
                    OrgLocation.source_namespace == ns,
                    OrgLocation.location_type == "WAREHOUSE",
                    OrgLocation.status == "ACTIVE",
                )
                .order_by(OrgLocation.id.asc())
            ).all()
        )

        # 1. Ensure 7 new categories + create 90 new ACTIVE products (at 0 stock) + profiles + media + listings
        cat_by_name: dict[str, ProductCategory] = {}
        seen_cats: set[str] = set()
        for item in validated_items:
            cname = str(item["category"]).strip()
            if cname not in seen_cats:
                seen_cats.add(cname)
                if apply:
                    cat = get_or_create_category(session, source_namespace=ns, category_name=cname)
                    cat.is_active = True
                    cat_by_name[cname] = cat
                report["categories_ensured"].append(cname)
        if apply:
            session.flush()

        for idx, item in enumerate(validated_items):
            sku = str(item["sku"]).strip()
            cname = str(item["category"]).strip()
            brand_name = str(item["brand_name"]).strip()
            prod_name = str(item["new_product_name"]).strip()
            unit = str(item["unit"]).strip()
            pack_spec = str(item.get("pack_spec") or "").strip() or extract_pack_spec_from_name(prod_name, unit)
            sell_dec: Decimal = item["_sell_dec"]
            cost_dec: Decimal = item["_cost_dec"]

            prod = existing_prods.get(sku)
            if prod is None:
                report["products_created"] += 1
                if apply:
                    cat = cat_by_name[cname]
                    search_norm = build_product_search_text(
                        product_name=prod_name,
                        sku=sku,
                        category_name=cat.name,
                        brand_name=brand_name,
                        pack_spec=pack_spec,
                    )
                    prod = Product(
                        public_id=f"prd_{secrets.token_hex(10)}",
                        source_namespace=ns,
                        external_product_id=sku,
                        product_name=prod_name,
                        brand_name=brand_name,
                        pack_spec=pack_spec,
                        search_text_normalized=search_norm,
                        category_id=cat.id,
                        unit=unit,
                        unit_conversion_factor=Decimal("1"),
                        selling_price=sell_dec,
                        cost_price=cost_dec,
                        currency="VND",
                        reorder_point=10,
                        status="ACTIVE",
                        data_classification="DEMO_SYNTHETIC_DATA",
                        provenance_confirmed_by="Danh mục mở rộng 90 SKU thương hiệu Việt Nam + ảnh AI Studio kiểm duyệt (2026-12-17)",
                        created_by_user_id=admin_row.id,
                        updated_by_user_id=admin_row.id,
                        created_at=now,
                        updated_at=now,
                    )
                    session.add(prod)
                    session.flush()
                    session.add(
                        ProductPriceAudit(
                            public_id=f"paud_{secrets.token_hex(10)}",
                            source_namespace=ns,
                            product_id=prod.id,
                            price_field="BASE_SELLING_PRICE",
                            old_price=None,
                            new_price=sell_dec,
                            currency="VND",
                            reason=f"Khởi tạo giá bán thị trường VN 2026 ({brand_name})",
                            changed_by_user_id=admin_row.id,
                            created_at=now,
                        )
                    )
                    session.add(
                        ProductPriceAudit(
                            public_id=f"paud_{secrets.token_hex(10)}",
                            source_namespace=ns,
                            product_id=prod.id,
                            price_field="BASE_COST_PRICE",
                            old_price=None,
                            new_price=cost_dec,
                            currency="VND",
                            reason=f"Khởi tạo giá vốn tham chiếu ({brand_name})",
                            changed_by_user_id=admin_row.id,
                            created_at=now,
                        )
                    )
                    existing_prods[sku] = prod
            else:
                report["products_skipped_existing"] += 1

            if not apply:
                continue

            assert prod is not None
            short_desc, full_desc, specs, policy = _build_branded_copy(prod.product_name, brand_name, cname, pack_spec, unit)
            desired_slug = _make_slug(prod.product_name, sku)
            kw_norm = normalize_vi(f"{prod.product_name} {brand_name} {cname} {pack_spec or ''}")[:320]

            prof = session.scalar(
                select(CommerceProductProfile).where(
                    CommerceProductProfile.source_namespace == ns,
                    CommerceProductProfile.product_id == prod.id,
                )
            )
            if prof is None:
                prof = CommerceProductProfile(
                    source_namespace=ns,
                    product_id=prod.id,
                    slug=desired_slug,
                    is_published_online=True,
                    is_featured=False,
                    allow_preorder=False,
                    short_description=short_desc,
                    description_text=full_desc,
                    specifications_json=json.dumps(specs, ensure_ascii=False),
                    policy_note=policy,
                    tax_rate_pct=Decimal("0.00"),
                    weight_grams=0,
                    min_shelf_life_days=0,
                    min_order_qty=1,
                    max_order_qty=20,
                    qty_step=1,
                    display_order=3000 + idx * 10,
                    search_keywords_normalized=kw_norm,
                    published_at=now,
                    updated_by_user_id=admin_row.id,
                    created_at=now,
                    updated_at=now,
                )
                session.add(prof)
                report["profiles_created"] += 1
            else:
                prof.is_published_online = True
                prof.short_description = short_desc
                prof.description_text = full_desc
                prof.specifications_json = json.dumps(specs, ensure_ascii=False)
                prof.policy_note = policy
                prof.search_keywords_normalized = kw_norm
                if prof.published_at is None:
                    prof.published_at = now
                prof.updated_by_user_id = admin_row.id
                prof.updated_at = now
                report["profiles_updated"] += 1

            # Media: idempotent check via input sha256 tag in source_ref or stored sha256_hex
            existing_media = list(
                session.scalars(
                    select(CommerceProductMedia).where(
                        CommerceProductMedia.source_namespace == ns,
                        CommerceProductMedia.product_id == prod.id,
                    )
                ).all()
            )
            input_sha_tag = f":sha256:{item['_img_sha'][:16]}"
            if any(
                m.is_primary
                and (m.sha256_hex == item["_img_sha"] or (m.source_ref and input_sha_tag in m.source_ref))
                for m in existing_media
            ):
                report["media_skipped_existing"] += 1
            else:
                # Replace any old media records on this SKU cleanly
                for old_m in existing_media:
                    session.delete(old_m)
                session.flush()
                main_rel, thumb_rel, mime_type, size_bytes, sha256_hex, width, height = store_validated_commerce_image(
                    settings=settings,
                    raw_bytes=item["_img_bytes"],
                    subdir="products",
                )
                model_id = str(item.get("model_id") or "google-ai-studio-image")
                session.add(
                    CommerceProductMedia(
                        public_id=f"cmed_{secrets.token_hex(10)}",
                        source_namespace=ns,
                        product_id=prod.id,
                        storage_relpath=main_rel,
                        thumbnail_relpath=thumb_rel,
                        mime_type=mime_type,
                        size_bytes=size_bytes,
                        sha256_hex=sha256_hex,
                        width=width,
                        height=height,
                        alt_text=str(item.get("alt_text_vi") or prod.product_name)[:180],
                        sort_order=0,
                        is_primary=True,
                        source_type="AI_GENERATED_STUDIO",
                        source_ref=f"google-ai-studio:{model_id}:expand90:{sku}{input_sha_tag}"[:500],
                        license_note=(
                            f"AI_GENERATED_REVIEW_REQUIRED | Google AI Studio ({model_id}) đã kiểm duyệt trực quan cho {brand_name} ({sku}); "
                            "DEMO_SYNTHETIC_DATA."
                        )[:255],
                        match_level="EXACT_BRANDED_SKU",
                        verified_at=now,
                        verified_by_user_id=admin_row.id,
                        uploaded_by_user_id=admin_row.id,
                        created_at=now,
                    )
                )
                report["media_inserted"] += 1

            # Upsert branch listings on all ACTIVE stores
            for store in active_stores:
                bl = session.scalar(
                    select(CommerceBranchListing).where(
                        CommerceBranchListing.source_namespace == ns,
                        CommerceBranchListing.location_id == store.id,
                        CommerceBranchListing.product_id == prod.id,
                    )
                )
                if bl is None:
                    session.add(
                        CommerceBranchListing(
                            source_namespace=ns,
                            location_id=store.id,
                            product_id=prod.id,
                            is_listed=True,
                            allow_preorder_local=False,
                            max_qty_per_order=20,
                            updated_by_user_id=admin_row.id,
                            created_at=now,
                            updated_at=now,
                        )
                    )
                else:
                    bl.is_listed = True
                    bl.updated_by_user_id = admin_row.id
                    bl.updated_at = now
                report["branch_listings_upserted"] += 1

        if apply:
            session.flush()

        # 2. Seed opening stock ONLY for the 90 new SKUs via official idempotent StockAdjustmentDoc
        if seed_opening_stock and apply:
            new_sku_prods = [existing_prods[str(item["sku"]).strip()] for item in validated_items if str(item["sku"]).strip() in existing_prods]
            target_locs = [*warehouse_locs, *active_stores]
            for loc in target_locs:
                is_wh = loc.location_type == "WAREHOUSE"
                for c_idx in range(0, len(new_sku_prods), 150):
                    chunk = new_sku_prods[c_idx : c_idx + 150]
                    lines = [
                        AdjustmentDocLineInput(
                            product_id=p.public_id,
                            quantity_delta=_deterministic_qty(p.external_product_id, loc.location_code, is_warehouse=is_wh),
                            line_reason=f"Định mức mở bán mở rộng 90 SKU thương hiệu VN ({loc.location_code})",
                        )
                        for p in chunk
                    ]
                    doc_res = create_adjustment_doc(
                        session,
                        settings=settings,
                        current_user=admin_pub,
                        payload=CreateAdjustmentDocRequest(
                            location_id=loc.public_id,
                            doc_type="DISCREPANCY_ADJUSTMENT",
                            reason=f"Nạp định mức mở bán 90 SKU mở rộng danh mục 390 SKU tại {loc.location_name} (DEMO_SYNTHETIC_DATA).",
                            idempotency_key=f"cat390-open-{loc.public_id}-{c_idx // 150}",
                            lines=lines,
                        ),
                    )
                    if doc_res.idempotent_replay:
                        report["opening_stock_docs_replayed"] += 1
                    else:
                        report["opening_stock_docs_created"] += 1

        # 3. Publish any remaining ACTIVE Retail-only SKUs online (the 20 existing big-pack SKUs)
        if publish_all_active_online:
            active_without_online = list(
                session.scalars(
                    select(Product)
                    .outerjoin(
                        CommerceProductProfile,
                        (CommerceProductProfile.product_id == Product.id)
                        & (CommerceProductProfile.source_namespace == ns),
                    )
                    .where(
                        Product.source_namespace == ns,
                        Product.status == "ACTIVE",
                        (CommerceProductProfile.id.is_(None))
                        | (CommerceProductProfile.is_published_online.is_(False)),
                    )
                ).all()
            )
            report["existing_retail_only_published"] = len(active_without_online)
            if apply:
                for prod in active_without_online:
                    prof = session.scalar(
                        select(CommerceProductProfile).where(
                            CommerceProductProfile.source_namespace == ns,
                            CommerceProductProfile.product_id == prod.id,
                        )
                    )
                    if prof is None:
                        cat_row = session.get(ProductCategory, prod.category_id)
                        cname = cat_row.name if cat_row else "Tổng hợp"
                        short_desc, full_desc, specs, policy = _build_branded_copy(
                            prod.product_name, "Thương hiệu chính hãng", cname, prod.pack_spec, prod.unit
                        )
                        prof = CommerceProductProfile(
                            source_namespace=ns,
                            product_id=prod.id,
                            slug=_make_slug(prod.product_name, prod.external_product_id),
                            is_published_online=True,
                            is_featured=False,
                            allow_preorder=False,
                            short_description=short_desc,
                            description_text=full_desc,
                            specifications_json=json.dumps(specs, ensure_ascii=False),
                            policy_note=policy,
                            tax_rate_pct=Decimal("0.00"),
                            weight_grams=0,
                            min_shelf_life_days=0,
                            min_order_qty=1,
                            max_order_qty=20,
                            qty_step=1,
                            display_order=2500,
                            search_keywords_normalized=normalize_vi(f"{prod.product_name} {cname}")[:320],
                            published_at=now,
                            updated_by_user_id=admin_row.id,
                            created_at=now,
                            updated_at=now,
                        )
                        session.add(prof)
                    else:
                        prof.is_published_online = True
                        if prof.published_at is None:
                            prof.published_at = now
                        prof.updated_by_user_id = admin_row.id
                        prof.updated_at = now

                    for store in active_stores:
                        bl = session.scalar(
                            select(CommerceBranchListing).where(
                                CommerceBranchListing.source_namespace == ns,
                                CommerceBranchListing.location_id == store.id,
                                CommerceBranchListing.product_id == prod.id,
                            )
                        )
                        if bl is None:
                            session.add(
                                CommerceBranchListing(
                                    source_namespace=ns,
                                    location_id=store.id,
                                    product_id=prod.id,
                                    is_listed=True,
                                    allow_preorder_local=False,
                                    max_qty_per_order=20,
                                    updated_by_user_id=admin_row.id,
                                    created_at=now,
                                    updated_at=now,
                                )
                            )
                        else:
                            bl.is_listed = True
                            bl.updated_by_user_id = admin_row.id
                            bl.updated_at = now
                        report["branch_listings_upserted"] += 1
                session.flush()

        # 4. Safely remap historical sales & delete the 6 old INACTIVE no-image SKUs
        if delete_inactive_old:
            report["inactive_cleanup"] = _remap_and_delete_inactive_skus(
                session,
                ns=ns,
                existing_prods=existing_prods,
                apply=apply,
            )

        if apply:
            record_central_audit_event(
                session,
                source_namespace=ns,
                event_domain="OPERATIONS",
                event_action="CATALOG_390_EXPANSION_AND_CLEANUP",
                summary_vi=(
                    f"Mở rộng 90 SKU mới (tạo mới {report['products_created']}, ảnh mới {report['media_inserted']}), "
                    f"xuất bản online thêm {report['existing_retail_only_published']} SKU, "
                    f"gỡ bỏ {len(report.get('inactive_cleanup', {}).get('inactive_skus_deleted', []))} SKU cũ ngừng kinh doanh."
                ),
                severity="INFO",
                actor_user_id=admin_pub.id,
                actor_username=admin_pub.username,
                actor_role=admin_pub.role,
                target_type="CATALOG_BATCH",
                target_id="catalog_390_expansion_cleanup",
                outcome="SUCCEEDED",
            )
            session.flush()
            report["after_counts"] = _snapshot_counts()
            session.commit()
        else:
            report["after_counts"] = report["before_counts"]

    if apply:
        invalidate_catalog_cache(ns)

    # 5. Optional safe purge of unreferenced orphan files in <COMMERCE_STORAGE_DIR>/products/
    if purge_orphan_media:
        report["orphan_media_purge"] = _purge_orphan_product_media(
            settings=settings,
            apply=apply,
            audit_out=purge_audit_out,
        )

    # 6. Optional Gold Lakehouse republish via official SalesImportWorker
    if apply and publish_gold:
        report["gold_republish"] = _trigger_gold_republish(settings=settings, ns=ns)

    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Expand catalog to 390 active online SKUs & clean up legacy INACTIVE SKUs / orphan media.")
    mode_grp = parser.add_mutually_exclusive_group(required=True)
    mode_grp.add_argument("--dry-run", action="store_true")
    mode_grp.add_argument("--apply", action="store_true")
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--images-dir", type=Path, required=True)
    parser.add_argument("--namespace", type=str, default=None)
    parser.add_argument("--seed-opening-stock", action="store_true")
    parser.add_argument("--delete-inactive-old", action="store_true")
    parser.add_argument("--publish-all-active-online", action="store_true")
    parser.add_argument("--purge-orphan-media", action="store_true")
    parser.add_argument("--purge-audit-out", type=Path, default=None)
    parser.add_argument("--publish-gold", action="store_true")
    args = parser.parse_args()

    res = run_expansion_and_cleanup(
        manifest_path=args.manifest,
        images_dir=args.images_dir,
        namespace_override=args.namespace,
        apply=bool(args.apply),
        seed_opening_stock=bool(args.seed_opening_stock),
        delete_inactive_old=bool(args.delete_inactive_old),
        publish_all_active_online=bool(args.publish_all_active_online),
        purge_orphan_media=bool(args.purge_orphan_media),
        purge_audit_out=args.purge_audit_out,
        publish_gold=bool(args.publish_gold),
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
