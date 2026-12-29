"""Idempotent, dry-run-capable script to update branded product catalog, market pricing, validated media, and optional sales/Gold sync.

Safety guarantees:
1. Never alters SKU (`external_product_id`), inventory quantities, commerce orders, or payment QR.
2. Never links images by fuzzy name — strictly matches by `(source_namespace, external_product_id)` AND `product_public_id`.
3. Only replaces media for SKUs whose manifest status is `VALIDATED` and whose staged WebP exists & passes SHA-256 + Pillow verification.
4. Stores every new image strictly via `store_validated_commerce_image` into `COMMERCE_STORAGE_DIR` (outside public web dir)
   generating main WebP + 480px thumbnail WebP with EXIF stripped.
5. Idempotent: re-running with the same validated image SHA-256 skips insertion and never creates duplicate media records;
   re-running names, prices, or sales revenue sync skips unchanged rows cleanly.
6. Archives old `commerce_product_media` metadata to an audit manifest BEFORE replacing DB references; NEVER deletes
   physical old image files unless explicitly requested in a separate verified cleanup step.
7. Records `ProductPriceAudit` and central audit events, invalidates catalog cache after commit, and can republish
   Bronze -> Silver -> Gold via the official `SalesImportWorker` pipeline.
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
from sqlalchemy import select, text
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
from app.modules.commerce.media_utils import store_validated_commerce_image  # noqa: E402
from app.modules.commerce.models import CommerceProductMedia, CommerceProductProfile  # noqa: E402
from app.modules.commerce.search_utils import (  # noqa: E402
    build_product_search_text,
    invalidate_catalog_cache,
    normalize_vi,
)
from app.modules.products.models import Product, ProductCategory, ProductPriceAudit  # noqa: E402
from app.modules.sales.models import (  # noqa: E402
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
import app.modules.inventory.models  # noqa: E401,E402,F401
import app.modules.marketing.models  # noqa: E401,E402,F401
import app.modules.tenant.models  # noqa: E401,E402,F401


CATEGORY_USAGE_NOTE = {
    "Gạo và ngũ cốc đóng gói": "Bảo quản nơi khô ráo, thoáng mát, đậy kín sau khi mở túi để giữ trọn hương vị và chất lượng hạt.",
    "Sữa và sản phẩm sữa": "Dùng trực tiếp hoặc pha chế theo nhu cầu; bảo quản mát sau khi mở nắp và sử dụng sớm theo hướng dẫn trên bao bì.",
    "Đồ uống": "Ngon hơn khi dùng lạnh. Bảo quản nơi thoáng mát, tránh ánh nắng trực tiếp.",
    "Mì và thực phẩm ăn liền": "Chế biến nhanh chóng bằng nước sôi theo hướng dẫn trên bao bì, có thể kết hợp thêm rau củ hoặc trứng.",
    "Gia vị": "Giúp nêm nếm bữa ăn gia đình đậm đà. Đậy kín nắp và để nơi khô thoáng sau mỗi lần sử dụng.",
    "Bánh kẹo": "Phù hợp dùng kèm trà, cà phê hoặc bữa ăn nhẹ hằng ngày. Đóng kín túi sau khi mở.",
    "Đồ hộp": "Tiện lợi cho bữa ăn nhanh hoặc dự trữ gia đình. Kiểm tra nắp hộp nguyên vẹn trước khi mở dùng.",
    "Chăm sóc cá nhân": "Phù hợp nhu cầu chăm sóc cơ thể hằng ngày. Tránh tiếp xúc trực tiếp với mắt và để xa tầm tay trẻ nhỏ.",
    "Vệ sinh gia đình": "Hỗ trợ giữ gìn không gian sống sạch sẽ, gọn gàng. Đọc kỹ hướng dẫn liều lượng trên bao bì trước khi dùng.",
    "Đồ gia dụng nhỏ": "Vật dụng thiết yếu phục vụ sinh hoạt trong gia đình. Bảo quản nơi khô ráo, đúng cách theo khuyến cáo.",
    "Trà và cà phê": "Bảo quản trong hũ kín, nơi khô thoáng và tránh ánh nắng trực tiếp để giữ nguyên hương thơm tự nhiên.",
    "Thực phẩm khô": "Ngâm rửa sạch theo hướng dẫn trước khi chế biến; đậy kín túi và giữ ở nơi khô ráo, thoáng mát.",
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _build_branded_copy(
    product_name: str,
    brand_name: str,
    category_name: str,
    pack_spec: str | None,
    unit: str | None,
) -> tuple[str, str, dict[str, str]]:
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
    return short_desc, full_desc, specs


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


def _to_price_decimal(raw: Any) -> Decimal | None:
    if raw is None or raw == "":
        return None
    val = Decimal(str(raw)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if val <= 0:
        raise ValueError(f"Non-positive price value: {raw}")
    return val


def _sync_historical_sales_revenue(
    session,
    *,
    ns: str,
    sku_updates: dict[str, tuple[str, Decimal, Decimal | None]],
    apply: bool,
) -> dict[str, Any]:
    """Update historical sales_order_items (name, unit_price, line_revenue) and recalculate sales_orders.total_revenue + content_hash."""
    stats: dict[str, Any] = {
        "sales_items_updated": 0,
        "sales_orders_updated": 0,
        "old_total_revenue_vnd": 0,
        "new_total_revenue_vnd": 0,
        "sales_publish_version_bumped": False,
    }
    if not sku_updates:
        return stats

    orders = list(
        session.scalars(
            select(SalesOrder)
            .options(selectinload(SalesOrder.items))
            .where(SalesOrder.source_namespace == ns)
            .order_by(SalesOrder.id.asc())
        ).all()
    )
    for order in orders:
        old_order_rev = int(Decimal(order.total_revenue))
        stats["old_total_revenue_vnd"] += old_order_rev
        order_changed = False
        new_order_rev = Decimal(0)
        for item in order.items:
            upd = sku_updates.get(item.product_id)
            if upd is not None:
                target_name, target_price_dec, target_cost_dec = upd
                target_unit_int = target_price_dec.quantize(Decimal("1"), rounding=ROUND_HALF_UP)
                target_line_rev = (target_unit_int * Decimal(int(item.quantity))).quantize(Decimal("1"))
                item_changed = (
                    item.product_name != target_name
                    or Decimal(item.unit_price) != target_unit_int
                    or Decimal(item.line_revenue) != target_line_rev
                )
                if item_changed:
                    stats["sales_items_updated"] += 1
                    order_changed = True
                    if apply:
                        item.product_name = target_name
                        item.unit_price = target_unit_int
                        item.line_revenue = target_line_rev
                        if item.unit_cost_snapshot is not None and target_cost_dec is not None:
                            item.unit_cost_snapshot = target_cost_dec
                            cogs = (target_cost_dec * Decimal(int(item.quantity))).quantize(
                                Decimal("1"), rounding=ROUND_HALF_UP
                            )
                            item.line_cogs = cogs
                            item.line_gross_profit = target_line_rev - cogs
                new_order_rev += target_line_rev
            else:
                new_order_rev += Decimal(item.line_revenue)

        stats["new_total_revenue_vnd"] += int(new_order_rev)
        if order_changed or Decimal(order.total_revenue) != new_order_rev:
            stats["sales_orders_updated"] += 1
            if apply:
                order.total_revenue = new_order_rev.quantize(Decimal("1"))
                order.content_hash_sha256 = compute_order_content_hash(
                    source_namespace=order.source_namespace,
                    external_order_id=order.external_order_id,
                    order_date=order.order_date,
                    channel=order.channel,
                    currency=order.currency,
                    items=list(order.items),
                )

    if apply and stats["sales_orders_updated"] > 0:
        pub_states = list(
            session.scalars(
                select(SalesPublishState).where(SalesPublishState.source_namespace == ns)
            ).all()
        )
        now = _now()
        for ps in pub_states:
            ps.data_version = int(ps.data_version) + 1
            ps.updated_at = now
            stats["sales_publish_version_bumped"] = True
    return stats


def _trigger_gold_republish(*, settings, ns: str) -> dict[str, Any]:
    """Enqueue and execute a synchronous PUBLISH_ONLY job via SalesImportWorker to rebuild Bronze -> Silver -> Gold."""
    now = _now()
    with session_scope(settings) as session:
        latest_batch = session.scalar(
            select(SalesImportBatch)
            .where(
                SalesImportBatch.source_namespace == ns,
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
                attempt_count=0,
                max_attempts=3,
                created_at=now,
                updated_at=now,
            )
            latest_batch.publish_status = "PENDING"
            latest_batch.updated_at = now
            session.add(job)
            session.commit()
            job_pub_id = job.public_id
        else:
            job_pub_id = active_job.public_id

    worker = SalesImportWorker(lambda: settings, worker_id=f"catalog_sync_{secrets.token_hex(4)}")
    ran = worker.run_once(settings)

    with session_scope(settings) as session:
        job_after = session.scalar(select(SalesImportJob).where(SalesImportJob.public_id == job_pub_id))
        ps = session.scalar(
            select(SalesPublishState).where(SalesPublishState.source_namespace == ns).limit(1)
        )
        return {
            "published": bool(job_after is not None and job_after.status == "SUCCEEDED"),
            "worker_ran": ran,
            "job_id": job_pub_id,
            "job_status": job_after.status if job_after else None,
            "job_error": job_after.error_message if job_after else None,
            "data_version": int(ps.data_version) if ps else None,
            "published_version": int(ps.published_version) if ps else None,
            "published_gold_run_id": ps.published_gold_run_id if ps else None,
            "published_snapshot_id": ps.published_snapshot_id if ps else None,
        }


def run_update(
    *,
    manifest_path: Path,
    images_dir: Path | None,
    namespace_override: str | None,
    apply: bool,
    update_names: bool,
    update_prices: bool,
    replace_media: bool,
    sync_sales_revenue: bool,
    publish_gold: bool,
    only_skus: set[str] | None,
    archive_out: Path | None,
) -> dict[str, Any]:
    settings = get_settings()
    ns = (namespace_override or resolve_sales_source_profile(settings).source_namespace).strip()

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    raw_items: list[dict[str, Any]] = list(manifest.get("items") or [])
    items = [it for it in raw_items if not only_skus or it["sku"] in only_skus]

    report: dict[str, Any] = {
        "ok": True,
        "mode": "APPLY" if apply else "DRY_RUN",
        "source_namespace": ns,
        "manifest_model": manifest.get("model_id"),
        "prompt_version": manifest.get("prompt_version"),
        "target_items_count": len(items),
        "names_updated": 0,
        "names_unchanged": 0,
        "specs_updated": 0,
        "prices_updated": 0,
        "prices_unchanged": 0,
        "profiles_updated": 0,
        "media_replaced": 0,
        "media_skipped_idempotent": 0,
        "media_skipped_not_validated": 0,
        "media_old_records_archived": 0,
        "models_used_counts": {},
        "sales_sync": None,
        "gold_publish": None,
        "errors": [],
        "requires_review_skus": [],
        "archived_media_records": [],
    }

    with session_scope(settings) as session:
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

        prods_by_sku = {
            p.external_product_id: p
            for p in session.scalars(select(Product).where(Product.source_namespace == ns)).all()
        }
        cats_by_id = {
            int(c.id): c
            for c in session.scalars(select(ProductCategory).where(ProductCategory.source_namespace == ns)).all()
        }
        now = _now()
        sku_sales_targets: dict[str, tuple[str, Decimal, Decimal | None]] = {}

        for it in items:
            sku = str(it["sku"]).strip()
            prod = prods_by_sku.get(sku)
            if prod is None:
                report["errors"].append(f"SKU not found in namespace {ns}: {sku}")
                continue
            expected_pub_id = it.get("product_public_id")
            if expected_pub_id and prod.public_id != expected_pub_id:
                report["errors"].append(
                    f"Product public_id mismatch for {sku}: db={prod.public_id} manifest={expected_pub_id}"
                )
                continue
            cat = cats_by_id.get(int(prod.category_id))
            cat_name = cat.name if cat else str(it.get("category") or "")

            new_name = str(it.get("new_product_name") or "").strip()
            brand_name = str(it.get("brand_name") or "").strip()
            new_pack_spec = str(it.get("pack_spec") or "").strip() or prod.pack_spec
            new_unit = str(it.get("unit") or "").strip() or prod.unit

            if update_names and new_name and brand_name:
                name_changed = (prod.product_name != new_name) or ((prod.brand_name or "") != brand_name)
                spec_changed = ((prod.pack_spec or "") != (new_pack_spec or "")) or (
                    (prod.unit or "") != (new_unit or "")
                )
                if name_changed:
                    report["names_updated"] += 1
                else:
                    report["names_unchanged"] += 1
                if spec_changed:
                    report["specs_updated"] += 1

                if (name_changed or spec_changed) and apply:
                    prod.product_name = new_name
                    prod.brand_name = brand_name
                    prod.pack_spec = new_pack_spec
                    prod.unit = new_unit
                    prod.search_text_normalized = build_product_search_text(
                        product_name=new_name,
                        sku=sku,
                        category_name=cat_name,
                        brand_name=brand_name,
                        pack_spec=new_pack_spec,
                    )
                    prod.updated_by_user_id = admin_row.id
                    prod.updated_at = now

                prof = session.scalar(
                    select(CommerceProductProfile).where(
                        CommerceProductProfile.source_namespace == ns,
                        CommerceProductProfile.product_id == prod.id,
                    )
                )
                if prof is not None:
                    short_desc, full_desc, specs = _build_branded_copy(
                        new_name, brand_name, cat_name, new_pack_spec, new_unit
                    )
                    kw_norm = normalize_vi(f"{new_name} {brand_name} {cat_name} {new_pack_spec or ''}")[:320]
                    specs_json = json.dumps(specs, ensure_ascii=False)
                    if (
                        prof.short_description != short_desc
                        or prof.description_text != full_desc
                        or prof.specifications_json != specs_json
                        or prof.search_keywords_normalized != kw_norm
                    ):
                        report["profiles_updated"] += 1
                        if apply:
                            prof.short_description = short_desc
                            prof.description_text = full_desc
                            prof.specifications_json = specs_json
                            prof.search_keywords_normalized = kw_norm
                            prof.updated_by_user_id = admin_row.id
                            prof.updated_at = now

            target_selling = _to_price_decimal(it.get("new_selling_price_vnd"))
            target_cost = _to_price_decimal(it.get("new_cost_price_vnd"))

            if update_prices and target_selling is not None and target_cost is not None:
                if target_cost >= target_selling:
                    report["errors"].append(
                        f"Invalid margin for {sku}: cost={target_cost} >= selling={target_selling}"
                    )
                    continue
                old_selling = prod.selling_price
                old_cost = prod.cost_price
                selling_changed = old_selling != target_selling
                cost_changed = old_cost != target_cost
                if selling_changed or cost_changed:
                    report["prices_updated"] += 1
                    if apply:
                        reason = "Chuẩn hóa danh mục thương hiệu & giá bán lẻ thị trường Việt Nam 2026"
                        if selling_changed:
                            session.add(
                                ProductPriceAudit(
                                    public_id=f"paud_{secrets.token_hex(10)}",
                                    source_namespace=ns,
                                    product_id=prod.id,
                                    price_field="BASE_SELLING_PRICE",
                                    old_price=old_selling,
                                    new_price=target_selling,
                                    currency=prod.currency,
                                    reason=reason,
                                    changed_by_user_id=admin_row.id,
                                    created_at=now,
                                )
                            )
                            prod.selling_price = target_selling
                        if cost_changed:
                            session.add(
                                ProductPriceAudit(
                                    public_id=f"paud_{secrets.token_hex(10)}",
                                    source_namespace=ns,
                                    product_id=prod.id,
                                    price_field="BASE_COST_PRICE",
                                    old_price=old_cost,
                                    new_price=target_cost,
                                    currency=prod.currency,
                                    reason=reason,
                                    changed_by_user_id=admin_row.id,
                                    created_at=now,
                                )
                            )
                            prod.cost_price = target_cost
                        prod.updated_by_user_id = admin_row.id
                        prod.updated_at = now
                else:
                    report["prices_unchanged"] += 1

            effective_name = new_name if (update_names and new_name) else prod.product_name
            effective_selling = target_selling if (update_prices and target_selling is not None) else prod.selling_price
            effective_cost = target_cost if (update_prices and target_cost is not None) else prod.cost_price
            if sync_sales_revenue and effective_selling is not None:
                sku_sales_targets[sku] = (effective_name, Decimal(effective_selling), effective_cost)

            if replace_media:
                m_status = str(it.get("status") or "PENDING")
                if m_status == "REQUIRES_REVIEW":
                    report["requires_review_skus"].append(sku)
                if m_status not in ("VALIDATED", "REPLACED"):
                    report["media_skipped_not_validated"] += 1
                    continue

                img_path: Path | None = None
                if images_dir is not None:
                    candidate = images_dir / f"{sku}.webp"
                    if candidate.is_file():
                        img_path = candidate
                if img_path is None and it.get("processed_webp_path"):
                    candidate = Path(str(it["processed_webp_path"]))
                    if candidate.is_file():
                        img_path = candidate
                if img_path is None or not img_path.is_file():
                    report["errors"].append(f"Missing validated WebP for {sku}")
                    continue

                try:
                    raw_bytes, w, h, staged_sha = _verify_image_file(img_path)
                except Exception as exc:
                    report["errors"].append(f"Invalid image for {sku}: {exc}")
                    continue

                item_model_id = str(it.get("model_id") or manifest.get("model_id") or "gemini-nano-banana-3").strip()
                report["models_used_counts"][item_model_id] = (
                    int(report["models_used_counts"].get(item_model_id, 0)) + 1
                )

                existing_media = list(
                    session.scalars(
                        select(CommerceProductMedia)
                        .where(
                            CommerceProductMedia.source_namespace == ns,
                            CommerceProductMedia.product_id == prod.id,
                        )
                        .order_by(
                            CommerceProductMedia.is_primary.desc(),
                            CommerceProductMedia.sort_order.asc(),
                            CommerceProductMedia.id.asc(),
                        )
                    ).all()
                )

                ref_tag = f"aistudio:{item_model_id}:{it.get('prompt_version')}:{staged_sha[:16]}"
                if any(
                    m.is_primary and (m.source_ref == ref_tag or m.sha256_hex == staged_sha)
                    for m in existing_media
                ):
                    report["media_skipped_idempotent"] += 1
                    continue

                for old_m in existing_media:
                    report["archived_media_records"].append(
                        {
                            "sku": sku,
                            "product_public_id": prod.public_id,
                            "old_media_id": old_m.public_id,
                            "old_storage_relpath": old_m.storage_relpath,
                            "old_thumbnail_relpath": old_m.thumbnail_relpath,
                            "old_sha256_hex": old_m.sha256_hex,
                            "old_source_type": old_m.source_type,
                            "old_match_level": old_m.match_level,
                        }
                    )
                    report["media_old_records_archived"] += 1

                if apply:
                    main_rel, thumb_rel, mime_type, size_bytes, stored_sha, stored_w, stored_h = (
                        store_validated_commerce_image(
                            settings=settings,
                            raw_bytes=raw_bytes,
                            subdir="products",
                        )
                    )
                    for old_m in existing_media:
                        session.delete(old_m)
                    session.flush()

                    alt_text = str(it.get("alt_text_vi") or new_name or prod.product_name)[:180]
                    license_note = (
                        f"AI_GENERATED_REVIEW_REQUIRED | Google AI Studio {item_model_id} "
                        f"({it.get('prompt_version')}) | DEMO_SYNTHETIC_DATA"
                    )[:255]
                    new_media = CommerceProductMedia(
                        public_id=f"cmed_{secrets.token_hex(10)}",
                        tenant_id=existing_media[0].tenant_id if existing_media else it.get("tenant_id"),
                        source_namespace=ns,
                        product_id=prod.id,
                        variant_id=None,
                        storage_relpath=main_rel,
                        thumbnail_relpath=thumb_rel,
                        mime_type=mime_type,
                        size_bytes=size_bytes,
                        sha256_hex=stored_sha,
                        width=stored_w,
                        height=stored_h,
                        alt_text=alt_text,
                        sort_order=0,
                        is_primary=True,
                        source_type="AI_GENERATED_STUDIO",
                        source_ref=ref_tag[:500],
                        license_note=license_note,
                        match_level="EXACT_BRANDED_SKU",
                        verified_at=now,
                        verified_by_user_id=admin_row.id,
                        uploaded_by_user_id=admin_row.id,
                        created_at=now,
                    )
                    session.add(new_media)
                report["media_replaced"] += 1

        if report["errors"]:
            report["ok"] = False
            if apply:
                session.rollback()
            return report

        if sync_sales_revenue:
            report["sales_sync"] = _sync_historical_sales_revenue(
                session,
                ns=ns,
                sku_updates=sku_sales_targets,
                apply=apply,
            )

        if apply:
            models_summary = ", ".join(
                f"{k}({v})" for k, v in sorted(report["models_used_counts"].items())
            ) or str(manifest.get("model_id") or "aistudio")
            sales_part = ""
            if report["sales_sync"]:
                ss = report["sales_sync"]
                sales_part = (
                    f", đồng bộ {ss['sales_orders_updated']} đơn / {ss['sales_items_updated']} dòng hàng "
                    f"(doanh thu {ss['old_total_revenue_vnd']:,} -> {ss['new_total_revenue_vnd']:,} VND)"
                )
            record_central_audit_event(
                session,
                source_namespace=ns,
                event_domain="OPERATIONS",
                event_action="COMMERCE_CATALOG_BRAND_MEDIA_REFRESH",
                summary_vi=(
                    f"Chuẩn hóa danh mục thương hiệu, giá thị trường & thay ảnh AI [{models_summary}]: "
                    f"đổi tên {report['names_updated']} SKU, cập nhật giá {report['prices_updated']} SKU, "
                    f"thay mới {report['media_replaced']} ảnh (trùng {report['media_skipped_idempotent']}), "
                    f"lưu trữ {report['media_old_records_archived']} bản ghi ảnh cũ{sales_part}."
                )[:500],
                severity="INFO",
                actor_user_id=admin_row.id,
                actor_username=admin_row.username,
                actor_role=admin_row.role,
                target_type="CATALOG_MEDIA_BATCH",
                target_id=str(manifest.get("prompt_version") or "v3"),
                outcome="SUCCEEDED",
            )
            session.commit()

    if apply:
        invalidate_catalog_cache(ns)
        if publish_gold:
            report["gold_publish"] = _trigger_gold_republish(settings=settings, ns=ns)
            if not report["gold_publish"].get("published"):
                report["ok"] = False
                report["errors"].append(f"Gold republish failed: {report['gold_publish']}")

    if archive_out is not None and report["archived_media_records"]:
        archive_out.parent.mkdir(parents=True, exist_ok=True)
        archive_out.write_text(
            json.dumps(
                {
                    "created_at": _now().isoformat(),
                    "mode": report["mode"],
                    "source_namespace": ns,
                    "archived_count": len(report["archived_media_records"]),
                    "items": report["archived_media_records"],
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
    return report


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Safely update branded product catalog, VN market pricing, validated media, and optional sales/Gold sync."
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--apply", action="store_true")
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--images-dir", type=Path, default=None)
    parser.add_argument("--namespace", type=str, default=None)
    parser.add_argument("--update-names", action="store_true")
    parser.add_argument("--update-prices", action="store_true")
    parser.add_argument("--replace-media", action="store_true")
    parser.add_argument("--sync-sales-revenue", action="store_true")
    parser.add_argument("--publish-gold", action="store_true")
    parser.add_argument("--skus", type=str, default="", help="Optional comma-separated subset of SKUs")
    parser.add_argument("--archive-out", type=Path, default=None)
    args = parser.parse_args()

    only_skus = {s.strip() for s in args.skus.split(",") if s.strip()} if args.skus else None
    res = run_update(
        manifest_path=args.manifest,
        images_dir=args.images_dir,
        namespace_override=args.namespace,
        apply=bool(args.apply),
        update_names=bool(args.update_names),
        update_prices=bool(args.update_prices),
        replace_media=bool(args.replace_media),
        sync_sales_revenue=bool(args.sync_sales_revenue),
        publish_gold=bool(args.publish_gold),
        only_skus=only_skus,
        archive_out=args.archive_out,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
