"""Generate a reproducible synthetic marketing campaign & attribution research pack (--seed 42, MARKETING-62).

Strictly isolated from canonical legacy namespaces (student_retail_v2_1, default_retail).
Refuses non-empty target directories unless --overwrite is explicitly set.
"""

from __future__ import annotations

import argparse
import csv
from datetime import date, timedelta
import hashlib
import json
from pathlib import Path
import random
import sys

PROTECTED_NAMESPACES = {"student_retail_v2_1", "default_retail"}


def generate_marketing_pack(
    output_dir: Path,
    *,
    seed: int = 42,
    source_namespace: str = "research_marketing_v1",
    overwrite: bool = False,
) -> dict[str, object]:
    if source_namespace.strip() in PROTECTED_NAMESPACES:
        raise ValueError(
            f"Refusing to generate synthetic marketing pack for protected namespace '{source_namespace}'."
        )
    if output_dir.exists() and any(output_dir.iterdir()) and not overwrite:
        raise FileExistsError(
            f"Target directory '{output_dir}' is not empty. Pass --overwrite or choose a clean folder."
        )
    output_dir.mkdir(parents=True, exist_ok=True)

    rng = random.Random(seed)
    base_start = date(2026, 2, 1)

    products = [
        ("MKT-SP01", "Cà phê rang xay đặc biệt", "Đồ uống", 120000, 72000),
        ("MKT-SP02", "Trà ô long thượng hạng", "Đồ uống", 95000, 55000),
        ("MKT-SP03", "Bánh quy bơ hộp thiếc", "Bánh kẹo", 150000, 90000),
        ("MKT-SP04", "Hạt điều rang muối", "Thực phẩm khô", 180000, 115000),
    ]
    channels = ["CH_QUAN_1", "CH_QUAN_7"]

    campaigns = [
        {
            "campaign_code": "KM-DOUONG-15",
            "campaign_name": "Ưu đãi đồ uống đầu xuân 15%",
            "campaign_type": "PERCENT_DISCOUNT",
            "discount_value": "15",
            "start_date": "2026-03-01",
            "end_date": "2026-03-14",
            "conflict_policy": "BEST_DISCOUNT_WINS",
            "fixed_campaign_cost_vnd": 1500000,
            "variable_cost_per_order_vnd": 3000,
            "target_category": "Đồ uống",
            "coupon_code": "UONG15",
        },
        {
            "campaign_code": "KM-GIOVANG-30K",
            "campaign_name": "Giảm 30.000 ₫ cho đơn từ 250.000 ₫",
            "campaign_type": "THRESHOLD_ORDER_DISCOUNT",
            "discount_value": "30000",
            "start_date": "2026-03-10",
            "end_date": "2026-03-20",
            "conflict_policy": "EXCLUSIVE_NO_STACK",
            "fixed_campaign_cost_vnd": 900000,
            "variable_cost_per_order_vnd": 2000,
            "target_category": "ALL",
            "coupon_code": "DON30K",
        },
    ]

    sales_rows: list[list[str]] = []
    attribution_rows: list[list[str]] = []
    order_seq = 1

    # 60 days covering Before (Feb), During (Mar 1-20), After (Mar 21 - Apr 1)
    for day_offset in range(60):
        cur_date = base_start + timedelta(days=day_offset)
        in_c1 = date(2026, 3, 1) <= cur_date <= date(2026, 3, 14)
        in_c2 = date(2026, 3, 10) <= cur_date <= date(2026, 3, 20)
        daily_orders = rng.randint(5, 9) + (3 if (in_c1 or in_c2) else 0)

        for _ in range(daily_orders):
            order_id = f"MKT-ORD-{order_seq:05d}"
            order_seq += 1
            channel = rng.choice(channels)
            chosen = rng.sample(products, k=rng.randint(1, 2))

            gross_total = 0
            line_items: list[tuple[str, str, str, int, int]] = []
            has_drink = False
            for pid, pname, pcat, price, _cost in chosen:
                qty = rng.randint(1, 3)
                if pcat == "Đồ uống":
                    has_drink = True
                gross_total += qty * price
                line_items.append((pid, pname, pcat, qty, price))

            applied_camp = ""
            applied_cpn = ""
            disc_vnd = 0
            if in_c1 and has_drink and rng.random() < 0.55:
                drink_gross = sum(q * pr for _, _, c, q, pr in line_items if c == "Đồ uống")
                cand_c1 = round(drink_gross * 0.15)
                cand_c2 = 30000 if (in_c2 and gross_total >= 250000) else 0
                if cand_c2 > cand_c1:
                    applied_camp = "KM-GIOVANG-30K"
                    applied_cpn = "DON30K"
                    disc_vnd = min(gross_total, cand_c2)
                else:
                    applied_camp = "KM-DOUONG-15"
                    applied_cpn = "UONG15"
                    disc_vnd = min(gross_total, cand_c1)
            elif in_c2 and gross_total >= 250000 and rng.random() < 0.45:
                applied_camp = "KM-GIOVANG-30K"
                applied_cpn = "DON30K"
                disc_vnd = min(gross_total, 30000)

            rem_disc = disc_vnd
            for idx, (pid, pname, pcat, qty, price) in enumerate(line_items):
                ln_gross = qty * price
                if idx == len(line_items) - 1:
                    ln_disc = min(ln_gross, rem_disc)
                else:
                    ln_disc = min(ln_gross, round(disc_vnd * ln_gross / gross_total)) if gross_total > 0 else 0
                rem_disc -= ln_disc
                ln_net = max(0, ln_gross - ln_disc)
                eff_unit = max(0, round(ln_net / qty))
                sales_rows.append(
                    [
                        order_id,
                        cur_date.isoformat(),
                        pid,
                        pname,
                        pcat,
                        str(qty),
                        str(eff_unit),
                        str(ln_net),
                        channel,
                        "VND",
                    ]
                )

            if applied_camp:
                attribution_rows.append([order_id, applied_camp, applied_cpn, str(disc_vnd)])

    sales_csv = output_dir / "sales_orders.csv"
    with sales_csv.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "order_id",
                "order_date",
                "product_id",
                "product_name",
                "category",
                "quantity",
                "unit_price",
                "line_revenue",
                "channel",
                "currency",
            ]
        )
        w.writerows(sales_rows)

    attr_csv = output_dir / "campaign_attributions.csv"
    with attr_csv.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["order_id", "campaign_code", "coupon_code", "attributed_discount_vnd"])
        w.writerows(attribution_rows)

    campaigns_json = output_dir / "campaigns_seed.json"
    campaigns_json.write_text(json.dumps(campaigns, ensure_ascii=False, indent=2), encoding="utf-8")

    checksums = {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in (sales_csv, attr_csv, campaigns_json)
    }
    manifest = {
        "generator": "scripts/datasets/generate_marketing_research_pack.py",
        "seed": seed,
        "source_namespace": source_namespace,
        "data_classification": "DEMO_SYNTHETIC_DATA",
        "is_demo": True,
        "attribution_mode": "OBSERVATIONAL_BEFORE_DURING_AFTER_ONLY",
        "is_causal_uplift": False,
        "delivery_execution_mode": "NO_AUTO_CUSTOMER_DELIVERY",
        "sales_line_count": len(sales_rows),
        "attributed_orders_count": len(attribution_rows),
        "campaigns_count": len(campaigns),
        "sha256": checksums,
    }
    (output_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate deterministic marketing research pack.")
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--namespace", type=str, default="research_marketing_v1")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args(argv)

    manifest = generate_marketing_pack(
        args.output_dir,
        seed=args.seed,
        source_namespace=args.namespace,
        overwrite=args.overwrite,
    )
    print(json.dumps(manifest, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
