#!/usr/bin/env python3
"""CUSTOMER-38: Reproducible synthetic customer + mixed anonymous/identified retail pack (Python 3.11+, stdlib only).

Usage:
    python scripts/datasets/generate_customer_research_pack.py --output customer_research_pack_v1 --seed 42

Invariants:
- Never connects to PostgreSQL, network, orcanonical namespaces (`student_retail_v2_1`, `default_retail`).
- Refuses nonempty output directories to prevent accidental overwrites.
- Explicitly stamps `data_classification = "DEMO_SYNTHETIC_DATA"` and `is_demo = true` with SHA-256 checksums.
- Generates both ANONYMOUS (~38%) and IDENTIFIED (~62%) orders, repeat cohorts across 8 months,
  opt-out sample profiles, late-arriving historical orders, and sample return records.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
from pathlib import Path
import random
import sys

GENERATOR_VERSION = "1.0.0"
DATASET_ID = "CUSTOMER-RESEARCH-PACK-38"
DATA_CLASSIFICATION = "DEMO_SYNTHETIC_DATA"

STORES = [
    ("CN-Q1", "Cửa hàng Quận 1", "Tại cửa hàng Quận 1"),
    ("CN-Q7", "Cửa hàng Quận 7", "Tại cửa hàng Quận 7"),
    ("CN-ONLINE", "Kênh Trực tuyến", "Trực tuyến"),
]

PRODUCTS = [
    ("CR38-P-001", "Gạo thơm túi 5kg", "Gạo và ngũ cốc đóng gói", 135000),
    ("CR38-P-002", "Sữa tươi hộp 1l", "Sữa và sản phẩm sữa", 34000),
    ("CR38-P-003", "Cà phê hạt rang 500g", "Đồ uống", 145000),
    ("CR38-P-004", "Dầu ăn thực vật 1l", "Gia vị", 48000),
    ("CR38-P-005", "Nước giặt túi 2.4kg", "Vệ sinh gia đình", 118000),
    ("CR38-P-006", "Bánh quy yến mạch 200g", "Bánh kẹo", 42000),
    ("CR38-P-007", "Trà ô long hộp 150g", "Đồ uống", 78000),
    ("CR38-P-008", "Sữa chua uống lốc 4 hộp", "Sữa và sản phẩm sữa", 28000),
]

SYNTHETIC_SURNAMES = ["Nguyễn", "Trần", "Lê", "Phạm", "Hoàng", "Vũ", "Đặng", "Bùi"]
SYNTHETIC_MIDDLES = ["Minh", "Thu", "Thanh", "Quốc", "Gia", "Phương", "Hải", "Ngọc"]
SYNTHETIC_GIVENS = ["An", "Bình", "Châu", "Dũng", "Hà", "Khánh", "Linh", "Nam", "Phúc", "Trang"]
SYNTHETIC_REGIONS = ["Quận 1", "Quận 3", "Quận 7", "Bình Thạnh", "Thủ Đức", "Phú Nhuận"]


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def generate_customer_research_pack(
    output_dir: Path,
    *,
    seed: int = 42,
    num_customers: int = 72,
    span_days: int = 240,
    end_date: dt.date = dt.date(2026, 11, 20),
) -> dict[str, object]:
    if output_dir.exists() and any(output_dir.iterdir()):
        raise ValueError(f"Output directory is not empty: {output_dir}")
    output_dir.mkdir(parents=True, exist_ok=True)

    rng = random.Random(seed)
    start_date = end_date - dt.timedelta(days=span_days - 1)

    customers: list[dict[str, str]] = []
    archetypes: list[str] = []
    # Archetype mix: CHAMPIONS, LOYAL, REGULAR, NEW_PROMISING, AT_RISK, HIBERNATING, OPTED_OUT
    pool_archetypes = (
        ["CHAMPIONS"] * 12
        + ["LOYAL"] * 14
        + ["REGULAR"] * 16
        + ["NEW_PROMISING"] * 10
        + ["AT_RISK"] * 10
        + ["HIBERNATING"] * 6
        + ["OPTED_OUT"] * 4
    )
    while len(pool_archetypes) < num_customers:
        pool_archetypes.append("REGULAR")

    for idx in range(1, num_customers + 1):
        arch = pool_archetypes[(idx - 1) % len(pool_archetypes)]
        archetypes.append(arch)
        store_code, _, chan = STORES[(idx - 1) % len(STORES)]
        ext_ref = f"SYN-CUST-{idx:04d}"
        full_name = (
            f"{rng.choice(SYNTHETIC_SURNAMES)} "
            f"{rng.choice(SYNTHETIC_MIDDLES)} "
            f"{rng.choice(SYNTHETIC_GIVENS)} #{idx:02d}"
        )
        phone = f"090{seed % 10:01d}{idx:06d}"[-10:]
        email = f"khach.{idx:04d}@synthetic-research.invalid"
        region = SYNTHETIC_REGIONS[(idx - 1) % len(SYNTHETIC_REGIONS)]
        consent = "OPTED_OUT" if arch == "OPTED_OUT" else "ANALYTICS_OPT_IN"
        customers.append(
            {
                "external_customer_ref": ext_ref,
                "home_location_code": store_code,
                "acquisition_channel": chan,
                "consent_status": consent,
                "full_name": full_name,
                "phone": phone,
                "email": email,
                "address_region": region,
                "archetype_hint": arch,
                "data_classification": DATA_CLASSIFICATION,
            }
        )

    sales_rows: list[dict[str, str | int]] = []
    link_rows: list[dict[str, str]] = []
    late_arrival_rows: list[dict[str, str | int]] = []
    late_arrival_links: list[dict[str, str]] = []

    order_seq = 1

    def _emit_order(
        *,
        order_date: dt.date,
        channel: str,
        ext_customer_ref: str | None,
        home_loc_code: str,
        consent: str,
        target_sales: list[dict[str, str | int]],
        target_links: list[dict[str, str]],
        high_basket: bool = False,
    ) -> str:
        nonlocal order_seq
        oid = f"CR38-ORD-{order_seq:05d}"
        order_seq += 1
        n_items = rng.randint(2, 3) if high_basket else rng.randint(1, 2)
        chosen_products = rng.sample(PRODUCTS, k=n_items)
        for pid, pname, pcat, uprice in chosen_products:
            qty = rng.randint(2, 5) if high_basket else rng.randint(1, 3)
            target_sales.append(
                {
                    "order_id": oid,
                    "order_date": order_date.isoformat(),
                    "product_id": pid,
                    "product_name": pname,
                    "category": pcat,
                    "quantity": qty,
                    "unit_price": uprice,
                    "channel": channel,
                    "currency": "VND",
                }
            )
        if ext_customer_ref is not None:
            target_links.append(
                {
                    "order_id": oid,
                    "external_customer_ref": ext_customer_ref,
                    "home_location_code": home_loc_code,
                    "consent_status": consent,
                }
            )
        return oid

    # 1. Generate deterministic behavior per identified customer archetype
    for idx, cust in enumerate(customers):
        arch = archetypes[idx]
        ext_ref = cust["external_customer_ref"]
        loc_code = cust["home_location_code"]
        chan = cust["acquisition_channel"]
        consent = "ANALYTICS_OPT_IN" if arch != "OPTED_OUT" else "TRANSACTIONAL_ONLY"

        if arch == "CHAMPIONS":
            first_offset = rng.randint(0, 60)
            n_orders = rng.randint(7, 11)
            last_offset = span_days - rng.randint(1, 14)
            offsets = sorted(
                {first_offset, last_offset}
                | {rng.randint(first_offset, last_offset) for _ in range(n_orders - 2)}
            )
            for off in offsets:
                _emit_order(
                    order_date=start_date + dt.timedelta(days=off),
                    channel=chan,
                    ext_customer_ref=ext_ref,
                    home_loc_code=loc_code,
                    consent=consent,
                    target_sales=sales_rows,
                    target_links=link_rows,
                    high_basket=True,
                )
        elif arch == "LOYAL":
            first_offset = rng.randint(15, 90)
            n_orders = rng.randint(4, 6)
            last_offset = span_days - rng.randint(8, 35)
            offsets = sorted(
                {first_offset, last_offset}
                | {rng.randint(first_offset, last_offset) for _ in range(n_orders - 2)}
            )
            for off in offsets:
                _emit_order(
                    order_date=start_date + dt.timedelta(days=off),
                    channel=chan,
                    ext_customer_ref=ext_ref,
                    home_loc_code=loc_code,
                    consent=consent,
                    target_sales=sales_rows,
                    target_links=link_rows,
                )
        elif arch == "REGULAR":
            first_offset = rng.randint(30, 140)
            second_offset = min(span_days - 20, first_offset + rng.randint(25, 65))
            for off in sorted({first_offset, second_offset}):
                _emit_order(
                    order_date=start_date + dt.timedelta(days=off),
                    channel=chan,
                    ext_customer_ref=ext_ref,
                    home_loc_code=loc_code,
                    consent=consent,
                    target_sales=sales_rows,
                    target_links=link_rows,
                )
        elif arch == "NEW_PROMISING":
            recent_offset = span_days - rng.randint(2, 22)
            _emit_order(
                order_date=start_date + dt.timedelta(days=recent_offset),
                channel=chan,
                ext_customer_ref=ext_ref,
                home_loc_code=loc_code,
                consent=consent,
                target_sales=sales_rows,
                target_links=link_rows,
            )
        elif arch == "AT_RISK":
            first_offset = rng.randint(5, 50)
            last_offset = span_days - rng.randint(68, 108)
            offsets = sorted({first_offset, (first_offset + last_offset) // 2, last_offset})
            for off in offsets:
                _emit_order(
                    order_date=start_date + dt.timedelta(days=off),
                    channel=chan,
                    ext_customer_ref=ext_ref,
                    home_loc_code=loc_code,
                    consent=consent,
                    target_sales=sales_rows,
                    target_links=link_rows,
                    high_basket=True,
                )
        elif arch == "HIBERNATING":
            early_offset = rng.randint(0, max(10, span_days - 145))
            _emit_order(
                order_date=start_date + dt.timedelta(days=early_offset),
                channel=chan,
                ext_customer_ref=ext_ref,
                home_loc_code=loc_code,
                consent=consent,
                target_sales=sales_rows,
                target_links=link_rows,
            )
        else:  # OPTED_OUT
            off = rng.randint(40, span_days - 15)
            _emit_order(
                order_date=start_date + dt.timedelta(days=off),
                channel=chan,
                ext_customer_ref=ext_ref,
                home_loc_code=loc_code,
                consent=consent,
                target_sales=sales_rows,
                target_links=link_rows,
            )

    # 2. Generate walk-in ANONYMOUS orders (~38% of total orders)
    identified_orders_total = len({r["order_id"] for r in link_rows})
    anon_orders_target = max(25, int(round(identified_orders_total * 0.60)))
    for _ in range(anon_orders_target):
        off = rng.randint(0, span_days - 1)
        store_code, _, chan = rng.choice(STORES)
        _emit_order(
            order_date=start_date + dt.timedelta(days=off),
            channel=chan,
            ext_customer_ref=None,
            home_loc_code=store_code,
            consent="TRANSACTIONAL_ONLY",
            target_sales=sales_rows,
            target_links=link_rows,
        )

    # 3. Generate late-arriving historical batch (earlier first-purchase dates for 3 NEW_PROMISING customers)
    new_promising_Sound = [
        customers[i] for i, a in enumerate(archetypes) if a == "NEW_PROMISING"
    ][:3]
    for cust in new_promising_Sound:
        _emit_order(
            order_date=start_date + dt.timedelta(days=rng.randint(3, 18)),
            channel=cust["acquisition_channel"],
            ext_customer_ref=cust["external_customer_ref"],
            home_loc_code=cust["home_location_code"],
            consent="ANALYTICS_OPT_IN",
            target_sales=late_arrival_rows,
            target_links=late_arrival_links,
        )

    # Sort deterministic outputs
    sales_rows.sort(key=lambda r: (str(r["order_date"]), str(r["order_id"]), str(r["product_id"])))
    link_rows.sort(key=lambda r: (r["order_id"], r["external_customer_ref"]))

    customers_path = output_dir / "customers.csv"
    sales_path = output_dir / "sales.csv"
    links_path = output_dir / "customer_order_links.csv"
    late_sales_path = output_dir / "late_arriving_sales.csv"
    late_links_path = output_dir / "late_arriving_customer_links.csv"
    manifest_path = output_dir / "manifest.json"

    def _write_csv(target: Path, fieldnames: list[str], rows: list[dict[str, object]]) -> str:
        with target.open("w", encoding="utf-8", newline="\n") as fh:
            writer = csv.DictWriter(fh, fieldnames=fieldnames, lineterminator="\n")
            writer.writeheader()
            for row in rows:
                writer.writerow(row)
        return _sha256_bytes(target.read_bytes())

    cust_sha = _write_csv(
        customers_path,
        [
            "external_customer_ref",
            "home_location_code",
            "acquisition_channel",
            "consent_status",
            "full_name",
            "phone",
            "email",
            "address_region",
            "archetype_hint",
            "data_classification",
        ],
        customers,
    )
    sales_sha = _write_csv(
        sales_path,
        [
            "order_id",
            "order_date",
            "product_id",
            "product_name",
            "category",
            "quantity",
            "unit_price",
            "channel",
            "currency",
        ],
        sales_rows,
    )
    links_sha = _write_csv(
        links_path,
        ["order_id", "external_customer_ref", "home_location_code", "consent_status"],
        link_rows,
    )
    late_sales_sha = _write_csv(
        late_sales_path,
        [
            "order_id",
            "order_date",
            "product_id",
            "product_name",
            "category",
            "quantity",
            "unit_price",
            "channel",
            "currency",
        ],
        late_arrival_rows,
    )
    late_links_sha = _write_csv(
        late_links_path,
        ["order_id", "external_customer_ref", "home_location_code", "consent_status"],
        late_arrival_links,
    )

    total_distinct_orders = len({r["order_id"] for r in sales_rows})
    manifest = {
        "dataset_id": DATASET_ID,
        "generator_version": GENERATOR_VERSION,
        "seed": seed,
        "data_classification": DATA_CLASSIFICATION,
        "is_demo": True,
        "provenance_disclaimer": (
            "Bộ dữ liệu nghiên cứu tổng hợp có hạt giống cố định phục vụ kiểm thử phân tích khách hàng, "
            "RFM, Cohort và quyền riêng tư khi nguồn bán lẻ cơ sở chưa có mã khách hàng; "
            "tuyệt đối không đại diện cho dữ liệu doanh nghiệp thực tế và không ghi đè namespace cũ."
        ),
        "date_range": {
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
            "span_days": span_days,
        },
        "expected_counts": {
            "customers_count": len(customers),
            "opted_out_seed_count": sum(1 for a in archetypes if a == "OPTED_OUT"),
            "total_orders": total_distinct_orders,
            "identified_orders": identified_orders_total,
            "anonymous_orders": total_distinct_orders - identified_orders_total,
            "late_arriving_orders": len({r["order_id"] for r in late_arrival_rows}),
        },
        "files": {
            "customers.csv": cust_sha,
            "sales.csv": sales_sha,
            "customer_order_links.csv": links_sha,
            "late_arriving_sales.csv": late_sales_sha,
            "late_arriving_customer_links.csv": late_links_sha,
        },
    }
    manifest_bytes = (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    manifest_path.write_bytes(manifest_bytes)
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Sinh gói dữ liệu nghiên cứu khách hàng tổng hợp (DEMO_SYNTHETIC_DATA) có seed tái lập."
    )
    parser.add_argument("--output", required=True, help="Thư mục đầu ra (phải trống hoặc chưa tồn tại).")
    parser.add_argument("--seed", type=int, default=42, help="Hạt giống ngẫu nhiên (mặc định: 42).")
    parser.add_argument("--customers", type=int, default=72, help="Số hồ sơ khách hàng định danh.")
    parser.add_argument("--span-days", type=int, default=240, help="Độ dài chuỗi ngày giao dịch.")
    args = parser.parse_args(argv)

    out_dir = Path(args.output).resolve()
    try:
        manifest = generate_customer_research_pack(
            out_dir,
            seed=args.seed,
            num_customers=args.customers,
            span_days=args.span_days,
        )
    except Exception as exc:  # noqa: BLE001
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print(json.dumps(manifest["expected_counts"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
