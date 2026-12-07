"""Benchmark retail sales dataset generator for Retail Decision AI (Phase 04 ML).

Generates 120 days of daily sales transactions with realistic seasonality,
reproducible random seed, and exact product/category catalog.
Classification: DEMO_SYNTHETIC_DATA.
"""

from __future__ import annotations

import csv
from datetime import date, timedelta
from pathlib import Path
import random

from app.core.config import REPO_ROOT

OUTPUT_FILE = REPO_ROOT / "data" / "sources" / "benchmark_retail_120d.csv"

PRODUCTS = [
    {"product_id": "SKU-001", "product_name": "Cà phê rang xay Phin Truyền Thống 500g", "category": "Đồ uống", "unit_price": 135000, "weight": 1.2},
    {"product_id": "SKU-002", "product_name": "Gạo ST25 Túi 5kg", "category": "Lương thực", "unit_price": 185000, "weight": 1.0},
    {"product_id": "SKU-003", "product_name": "Dầu ăn thực vật Tinh Luyện 2L", "category": "Gia vị & Dầu ăn", "unit_price": 118000, "weight": 0.8},
    {"product_id": "SKU-004", "product_name": "Sữa tươi tiệt trùng Ít Đường (Lốc 4x180ml)", "category": "Sữa & Chế phẩm", "unit_price": 34000, "weight": 1.5},
    {"product_id": "SKU-005", "product_name": "Nước mắm Phú Quốc 40 Độ Đạm 500ml", "category": "Gia vị & Dầu ăn", "unit_price": 78000, "weight": 0.7},
    {"product_id": "SKU-006", "product_name": "Trà Ô Long Lá Nguyên Chất 200g", "category": "Đồ uống", "unit_price": 96000, "weight": 0.6},
    {"product_id": "SKU-007", "product_name": "Nước giặt Sinh Học Hương Hoa 3.2kg", "category": "Chăm sóc gia đình", "unit_price": 169000, "weight": 0.6},
    {"product_id": "SKU-008", "product_name": "Bánh quy Bơ Sữa Hộp Thiếc 400g", "category": "Bánh kẹo", "unit_price": 145000, "weight": 0.5},
    {"product_id": "SKU-009", "product_name": "Mì Ý Spaghetti Cao Cấp 500g", "category": "Lương thực", "unit_price": 48000, "weight": 0.7},
    {"product_id": "SKU-010", "product_name": "Mật ong Rừng Nguyên Chất 500ml", "category": "Gia vị & Dầu ăn", "unit_price": 210000, "weight": 0.4},
]

CHANNELS = ["Cửa hàng Q1", "Cửa hàng Q3", "Trực tuyến"]


def generate_benchmark_csv(
    start_date: date = date(2026, 8, 1),
    num_days: int = 120,
    seed: int = 42,
) -> Path:
    rng = random.Random(seed)
    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)

    order_counter = 10000
    rows: list[dict[str, str | int]] = []

    for d_idx in range(num_days):
        current_date = start_date + timedelta(days=d_idx)
        dow = current_date.weekday()  # 0=Monday, 5=Saturday, 6=Sunday

        # Seasonality: higher on weekends (Sat, Sun), slight mid-week dip
        weekend_mult = 1.35 if dow in (5, 6) else (1.15 if dow == 4 else 1.0)
        # Subtle growth trend: +0.1% per day
        trend_mult = 1.0 + (d_idx * 0.001)

        base_orders = int(5 * weekend_mult * trend_mult) + rng.randint(-1, 2)
        base_orders = max(3, base_orders)

        for _ in range(base_orders):
            order_counter += 1
            order_id = f"ORD-{order_counter}"
            channel = rng.choice(CHANNELS)

            # 1 to 3 items per order
            num_items = rng.choices([1, 2, 3], weights=[0.5, 0.35, 0.15])[0]
            sampled_prods = rng.sample(PRODUCTS, k=num_items)

            for prod in sampled_prods:
                # Quantity varies between 1 and 6
                qty = rng.randint(1, 4) if prod["unit_price"] > 100000 else rng.randint(2, 6)
                rows.append({
                    "order_id": order_id,
                    "order_date": current_date.isoformat(),
                    "product_id": prod["product_id"],
                    "product_name": prod["product_name"],
                    "category": prod["category"],
                    "quantity": qty,
                    "unit_price": prod["unit_price"],
                    "channel": channel,
                })

    with OUTPUT_FILE.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "order_id",
                "order_date",
                "product_id",
                "product_name",
                "category",
                "quantity",
                "unit_price",
                "channel",
            ],
        )
        writer.writeheader()
        writer.writerows(rows)

    print(f"Generated {len(rows)} lines across {num_days} days to {OUTPUT_FILE}")
    return OUTPUT_FILE


if __name__ == "__main__":
    generate_benchmark_csv()
