"""Reproducible synthetic research dataset generator for Market Basket & Personalized Recommendations (RECOMMEND-63).

Strictly labeled `DEMO_SYNTHETIC_DATA` (`is_demo = True`).
Refuses to overwrite non-empty directories and refuses protected canonical namespaces (`student_retail_v2_1`, `default_retail`).
"""

from __future__ import annotations

import argparse
import csv
from datetime import date, timedelta
import hashlib
import json
from pathlib import Path
import random
from typing import Any

PROTECTED_NAMESPACES = frozenset({"student_retail_v2_1", "default_retail"})

CATALOG_ITEMS: tuple[tuple[str, str, str, str, int], ...] = (
    ("REC-CF-01", "Cà phê rang mộc 500g", "Đồ uống", "Gói", 125000),
    ("REC-CF-02", "Cà phê đặc sản Cầu Đất 500g", "Đồ uống", "Hộp", 185000),
    ("REC-CF-03", "Sữa đặc pha chế 380g", "Đồ uống", "Lon", 32000),
    ("REC-CF-04", "Phin pha cà phê inox", "Đồ gia dụng nhỏ", "Chiếc", 65000),
    ("REC-TR-01", "Trà ô long túi lọc", "Đồ uống", "Hộp", 78000),
    ("REC-TR-02", "Trà sen Tây Hồ thượng hạng", "Đồ uống", "Hộp", 155000),
    ("REC-BK-01", "Bánh quy hạnh nhân giòn", "Bánh kẹo", "Hộp", 88000),
    ("REC-BK-02", "Bánh quy bơ hộp thiếc cao cấp", "Bánh kẹo", "Hộp", 168000),
    ("REC-BK-03", "Kẹo gừng mật ong ấm cổ", "Bánh kẹo", "Gói", 42000),
    ("REC-HD-01", "Hạt điều rang củi Bình Phước", "Thực phẩm khô", "Hộp", 145000),
    ("REC-HD-02", "Hạt mắc ca sấy nứt vỏ", "Thực phẩm khô", "Hộp", 220000),
    ("REC-MO-01", "Mật ong hoa nhãn nguyên chất", "Thực phẩm khô", "Chai", 135000),
)

ARCHETYPE_BASKETS: dict[str, tuple[tuple[str, ...], ...]] = {
    "COFFEE_LOVER": (
        ("REC-CF-01", "REC-CF-03", "REC-BK-01"),
        ("REC-CF-01", "REC-CF-03", "REC-CF-04"),
        ("REC-CF-02", "REC-CF-03", "REC-BK-02"),
        ("REC-CF-01", "REC-BK-01"),
    ),
    "TEA_WELLNESS": (
        ("REC-TR-01", "REC-MO-01", "REC-BK-03"),
        ("REC-TR-02", "REC-MO-01", "REC-HD-01"),
        ("REC-TR-01", "REC-BK-03"),
        ("REC-TR-02", "REC-HD-02"),
    ),
    "SNACK_GIFT": (
        ("REC-HD-01", "REC-BK-01", "REC-TR-01"),
        ("REC-HD-02", "REC-BK-02", "REC-CF-02"),
        ("REC-HD-01", "REC-BK-02"),
    ),
}


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def generate_recommender_pack(
    output_dir: Path,
    *,
    seed: int = 42,
    source_namespace: str = "research_recommender_v1",
    days: int = 90,
    customers_count: int = 24,
) -> dict[str, Any]:
    clean_ns = source_namespace.strip()
    if not clean_ns or clean_ns in PROTECTED_NAMESPACES:
        raise ValueError(
            f"Forbidden source_namespace '{source_namespace}': canonical namespaces cannot be backfilled."
        )

    output_dir = output_dir.resolve()
    if output_dir.exists() and any(output_dir.iterdir()):
        raise FileExistsError(f"Output directory '{output_dir}' must be empty or not yet created.")
    output_dir.mkdir(parents=True, exist_ok=True)

    rng = random.Random(seed)
    catalog_map = {pid: (name, cat, unit, price) for pid, name, cat, unit, price in CATALOG_ITEMS}
    channels = ("CH_QUAN_1", "CH_QUAN_7")
    archetypes = ("COFFEE_LOVER", "TEA_WELLNESS", "SNACK_GIFT")

    customers: list[dict[str, str]] = []
    for idx in range(1, customers_count + 1):
        ext_ref = f"CUST-REC-{idx:03d}"
        arch = archetypes[(idx - 1) % len(archetypes)]
        home_ch = channels[(idx - 1) % len(channels)]
        consent = "OPTED_OUT" if idx == customers_count else "ANALYTICS_OPT_IN"
        customers.append(
            {
                "external_customer_ref": ext_ref,
                "customer_code": f"KH-REC-{idx:03d}",
                "archetype": arch,
                "home_channel": home_ch,
                "consent_status": consent,
            }
        )

    start_d = date(2026, 1, 1)
    sales_rows: list[dict[str, Any]] = []
    link_rows: list[dict[str, str]] = []
    order_seq = 1

    for day_offset in range(days):
        cur_d = start_d + timedelta(days=day_offset)
        # Identified customer baskets across both early and late windows
        daily_custs = rng.sample(customers, k=min(6, len(customers)))
        for cust in daily_custs:
            if rng.random() > 0.55:
                continue
            oid = f"ORD-REC-{order_seq:05d}"
            order_seq += 1
            basket = list(rng.choice(ARCHETYPE_BASKETS[cust["archetype"]]))
            # Inject occasional cross-archetype exploration
            if rng.random() < 0.20:
                extra = rng.choice(CATALOG_ITEMS)[0]
                if extra not in basket:
                    basket.append(extra)
            for pid in basket:
                pname, pcat, _unit, uprice = catalog_map[pid]
                qty = rng.randint(1, 3)
                sales_rows.append(
                    {
                        "order_id": oid,
                        "order_date": cur_d.isoformat(),
                        "channel": cust["home_channel"],
                        "product_id": pid,
                        "product_name": pname,
                        "category": pcat,
                        "quantity": qty,
                        "unit_price": uprice,
                        "line_revenue": qty * uprice,
                        "currency": "VND",
                    }
                )
            link_rows.append(
                {
                    "order_id": oid,
                    "external_customer_ref": cust["external_customer_ref"],
                    "consent_status": cust["consent_status"],
                }
            )

        # Anonymous walk-in multi-item and single-item baskets (proving anonymous co-existence)
        for _ in range(4):
            oid = f"ORD-REC-{order_seq:05d}"
            order_seq += 1
            ch = rng.choice(channels)
            arch_key = rng.choice(archetypes)
            basket = list(rng.choice(ARCHETYPE_BASKETS[arch_key]))
            if rng.random() < 0.15:
                basket = [basket[0]]
            for pid in basket:
                pname, pcat, _unit, uprice = catalog_map[pid]
                qty = rng.randint(1, 2)
                sales_rows.append(
                    {
                        "order_id": oid,
                        "order_date": cur_d.isoformat(),
                        "channel": ch,
                        "product_id": pid,
                        "product_name": pname,
                        "category": pcat,
                        "quantity": qty,
                        "unit_price": uprice,
                        "line_revenue": qty * uprice,
                        "currency": "VND",
                    }
                )

    catalog_csv = output_dir / "catalog_products.csv"
    with catalog_csv.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(
            fh,
            fieldnames=["product_id", "product_name", "category", "unit", "selling_price_vnd"],
        )
        writer.writeheader()
        for pid, pname, pcat, unit, price in CATALOG_ITEMS:
            writer.writerow(
                {
                    "product_id": pid,
                    "product_name": pname,
                    "category": pcat,
                    "unit": unit,
                    "selling_price_vnd": price,
                }
            )

    sales_csv = output_dir / "sales_orders.csv"
    with sales_csv.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(
            fh,
            fieldnames=[
                "order_id",
                "order_date",
                "channel",
                "product_id",
                "product_name",
                "category",
                "quantity",
                "unit_price",
                "line_revenue",
                "currency",
            ],
        )
        writer.writeheader()
        writer.writerows(sales_rows)

    links_csv = output_dir / "customer_order_links.csv"
    with links_csv.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(
            fh,
            fieldnames=["order_id", "external_customer_ref", "consent_status"],
        )
        writer.writeheader()
        writer.writerows(link_rows)

    manifest = {
        "pack_type": "RECOMMEND_63_RESEARCH_PACK",
        "generator_version": "recommender-pack-v1.0",
        "seed": seed,
        "source_namespace": clean_ns,
        "data_classification": "DEMO_SYNTHETIC_DATA",
        "is_demo": True,
        "execution_mode": "SUGGESTION_ONLY_NO_AUTO_TRANSACTION",
        "is_causal_lift": False,
        "online_ctr_status": "NOT_TRACKED_NO_STOREFRONT_TELEMETRY",
        "period_start": start_d.isoformat(),
        "period_end": (start_d + timedelta(days=days - 1)).isoformat(),
        "catalog_products_count": len(CATALOG_ITEMS),
        "customers_count": len(customers),
        "total_orders_count": order_seq - 1,
        "identified_orders_count": len(link_rows),
        "anonymous_orders_count": (order_seq - 1) - len(link_rows),
        "sales_line_rows_count": len(sales_rows),
        "files": {
            "catalog_products.csv": _sha256_file(catalog_csv),
            "sales_orders.csv": _sha256_file(sales_csv),
            "customer_order_links.csv": _sha256_file(links_csv),
        },
    }
    (output_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate reproducible RECOMMEND-63 research dataset pack.")
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--namespace", type=str, default="research_recommender_v1")
    parser.add_argument("--days", type=int, default=90)
    args = parser.parse_args()
    manifest = generate_recommender_pack(
        args.output_dir,
        seed=args.seed,
        source_namespace=args.namespace,
        days=args.days,
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
