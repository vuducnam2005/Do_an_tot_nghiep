#!/usr/bin/env python3
"""DATA-23 / DATA-GEN-22 v2.1: reproducible synthetic retail CSV pack, Python 3.11+, stdlib only.

Usage:
    python scripts/datasets/generate_student_retail.py --output retail_student_pack_v2_1 --seed 42

No DB, network, or website access. Refuses nonempty output directories.
"""
from __future__ import annotations

import argparse
import calendar as calmod
import collections
import csv
import datetime as dt
import hashlib
import json
import math
import platform
import random
import re
import statistics
import sys
import zipfile
from pathlib import Path

VERSION = "2.1.0"
PARENT_DATASET_ID = "DATA-GEN-22"
PARENT_VERSION = "2.0.0"
PARENT_ZIP_SHA256 = "58c3d5cb54ca7119c129d79c497d3175467fb637f70cf3177e7f7b11f629b97a"
PARENT_GENERATOR_SHA256 = "d03ad93d67f43277640768a0a4bda13cfe7d61d04e753a70347de48b3fca18c2"

DATA_CLASS = "DEMO_SYNTHETIC_DATA"
D0 = dt.date(2024, 11, 24)
D1 = dt.date(2026, 11, 23)
VERSION_DATE = "2026-11-24"
DAYS = (D1 - D0).days + 1
assert DAYS == 730

SALES_H = [
    "order_id",
    "order_date",
    "product_id",
    "product_name",
    "category",
    "quantity",
    "unit_price",
    "channel",
    "currency",
]
PRODUCT_H = [
    "product_id",
    "product_name",
    "category",
    "unit",
    "currency",
    "selling_price",
    "cost_price",
    "initial_stock",
    "reorder_point",
    "is_active",
]
INV_H = [
    "snapshot_date",
    "product_id",
    "location",
    "quantity_on_hand",
    "reorder_level",
    "unit",
    "currency",
]
MOV_H = [
    "movement_id",
    "movement_date",
    "product_id",
    "location",
    "movement_type",
    "quantity",
    "reference_id",
    "paired_movement_id",
]

LOC = ["Kho trung tâm", "Cửa hàng An Bình", "Cửa hàng Bình Minh"]
CHANNEL = ["Tại cửa hàng", "Trực tuyến", "Giao hàng"]
CATS = [
    "Đồ uống",
    "Sữa và sản phẩm sữa",
    "Bánh kẹo",
    "Mì và thực phẩm ăn liền",
    "Gạo và ngũ cốc đóng gói",
    "Gia vị",
    "Đồ hộp",
    "Chăm sóc cá nhân",
    "Vệ sinh gia đình",
    "Đồ gia dụng nhỏ",
]

# Category metadata: 12 descriptive names, category bounds (reference only), units, base demand, season index
CAT_DATA = [
    (
        [
            "Nước tinh khiết 500ml",
            "Nước tinh khiết 1.5l",
            "Trà xanh đóng chai 450ml",
            "Trà chanh đóng chai 450ml",
            "Nước cam đóng hộp 250ml",
            "Nước táo đóng hộp 250ml",
            "Nước ngọt có ga 330ml",
            "Nước ngọt vị chanh 330ml",
            "Nước khoáng có ga 500ml",
            "Cà phê lon 240ml",
            "Nước điện giải 500ml",
            "Trà thảo mộc 350ml",
        ],
        [4500, 16000],
        ["chai", "lon", "hộp"],
        1.14,
        1.22,
    ),
    (
        [
            "Sữa tươi hộp 180ml",
            "Sữa tươi hộp 1l",
            "Sữa ít đường 180ml",
            "Sữa không đường 1l",
            "Sữa chua uống 180ml",
            "Sữa chua lốc 4 hộp",
            "Sữa đặc hộp 380g",
            "Sữa đậu nành hộp 200ml",
            "Sữa hạt hộp 1l",
            "Phô mai hộp 8 miếng",
            "Sữa bột hộp 400g",
            "Sữa uống lên men lốc 4 chai",
        ],
        [6000, 145000],
        ["hộp", "lốc", "chai"],
        1.08,
        1.03,
    ),
    (
        [
            "Bánh quy bơ 120g",
            "Bánh quy yến mạch 160g",
            "Bánh gạo 150g",
            "Kẹo mềm vị trái cây 100g",
            "Kẹo cứng bạc hà 90g",
            "Sô cô la thanh 45g",
            "Bánh xốp 150g",
            "Bánh bông lan gói 60g",
            "Snack khoai tây 60g",
            "Snack rong biển 35g",
            "Kẹo dẻo gói 80g",
            "Bánh quy hộp 350g",
        ],
        [7000, 75000],
        ["gói", "hộp"],
        1.08,
        1.06,
    ),
    (
        [
            "Mì ăn liền gói 75g",
            "Mì vị bò gói 80g",
            "Mì vị gà gói 75g",
            "Mì ly 65g",
            "Phở ăn liền gói 70g",
            "Bún ăn liền gói 70g",
            "Cháo ăn liền gói 50g",
            "Miến ăn liền gói 60g",
            "Mì xào khô gói 85g",
            "Mì tô 90g",
            "Mì lốc 5 gói",
            "Cháo ly 65g",
        ],
        [4000, 25000],
        ["gói", "lốc", "hộp"],
        1.20,
        1.00,
    ),
    (
        [
            "Gạo trắng túi 1kg",
            "Gạo trắng túi 5kg",
            "Gạo thơm túi 1kg",
            "Gạo thơm túi 5kg",
            "Gạo lứt túi 1kg",
            "Yến mạch gói 500g",
            "Ngũ cốc ăn sáng hộp 300g",
            "Bột ngũ cốc hộp 400g",
            "Gạo nếp túi 1kg",
            "Đậu xanh túi 500g",
            "Đậu đỏ túi 500g",
            "Hạt dinh dưỡng gói 250g",
        ],
        [18000, 145000],
        ["túi", "gói", "hộp"],
        0.79,
        1.02,
    ),
    (
        [
            "Nước mắm chai 500ml",
            "Nước tương chai 500ml",
            "Dầu ăn chai 1l",
            "Muối iốt gói 500g",
            "Đường trắng túi 1kg",
            "Hạt nêm gói 400g",
            "Bột ngọt gói 400g",
            "Tương ớt chai 250g",
            "Tương cà chai 250g",
            "Giấm chai 500ml",
            "Tiêu xay lọ 50g",
            "Bột canh gói 200g",
        ],
        [6000, 56000],
        ["chai", "gói", "túi", "hộp"],
        0.80,
        0.95,
    ),
    (
        [
            "Cá hộp 155g",
            "Thịt hộp 150g",
            "Đậu hộp 400g",
            "Ngô ngọt hộp 400g",
            "Nấm hộp 200g",
            "Pate hộp 170g",
            "Cá ngừ hộp 185g",
            "Súp đóng hộp 300g",
            "Dưa chuột muối hộp 250g",
            "Trái cây hộp 425g",
            "Đậu Hà Lan hộp 400g",
            "Cháo đóng hộp 300g",
        ],
        [18000, 48000],
        ["hộp"],
        0.75,
        0.99,
    ),
    (
        [
            "Dầu gội chai 180ml",
            "Dầu xả chai 180ml",
            "Sữa tắm chai 250ml",
            "Xà phòng bánh 90g",
            "Kem đánh răng tuýp 100g",
            "Bàn chải đánh răng chiếc",
            "Khăn giấy ướt gói 20 tờ",
            "Dao cạo râu gói 2 chiếc",
            "Bông tẩy trang gói 100 miếng",
            "Nước súc miệng chai 250ml",
            "Lăn khử mùi chai 50ml",
            "Tăm bông hộp 200 que",
        ],
        [12000, 78000],
        ["chai", "gói", "hộp", "chiếc"],
        0.85,
        1.01,
    ),
    (
        [
            "Nước rửa bát chai 750ml",
            "Bột giặt túi 800g",
            "Nước giặt túi 1l",
            "Nước lau sàn chai 1l",
            "Nước tẩy bồn cầu chai 600ml",
            "Nước xả vải túi 800ml",
            "Khăn lau đa năng gói 3 chiếc",
            "Miếng rửa bát gói 3 chiếc",
            "Túi rác cuộn 20 chiếc",
            "Giấy vệ sinh lốc 6 cuộn",
            "Giấy ăn hộp 180 tờ",
            "Găng tay vệ sinh đôi",
        ],
        [14000, 65000],
        ["chai", "túi", "gói", "lốc", "hộp"],
        0.91,
        0.98,
    ),
    (
        [
            "Pin tiểu AA vỉ 2 viên",
            "Pin tiểu AAA vỉ 2 viên",
            "Bóng đèn LED chiếc",
            "Băng keo cuộn 20m",
            "Kẹp quần áo gói 10 chiếc",
            "Móc áo gói 5 chiếc",
            "Bật lửa chiếc",
            "Khăn bếp gói 2 chiếc",
            "Bút bi gói 3 chiếc",
            "Túi đựng thực phẩm cuộn",
            "Hộp đựng đồ nhỏ chiếc",
            "Dây buộc đồ cuộn",
        ],
        [6000, 52000],
        ["gói", "chiếc", "hộp", "lốc"],
        0.65,
        0.96,
    ),
]

# Simulated per-product anchor price ranges (VND). These are internal synthetic simulation assumptions,
# NOT real market price survey data.
SKU_ANCHOR_RANGES: dict[str, tuple[int, int]] = {
    # Cat 0: Đồ uống
    "Nước tinh khiết 500ml": (4500, 6000),
    "Nước tinh khiết 1.5l": (9500, 12500),
    "Trà xanh đóng chai 450ml": (9000, 11500),
    "Trà chanh đóng chai 450ml": (9000, 11500),
    "Nước cam đóng hộp 250ml": (10000, 13000),
    "Nước táo đóng hộp 250ml": (10000, 13000),
    "Nước ngọt có ga 330ml": (8500, 11000),
    "Nước ngọt vị chanh 330ml": (8500, 11000),
    "Nước khoáng có ga 500ml": (9500, 12500),
    "Cà phê lon 240ml": (12000, 15500),
    "Nước điện giải 500ml": (11000, 14500),
    "Trà thảo mộc 350ml": (10000, 13000),
    # Cat 1: Sữa và sản phẩm sữa
    "Sữa tươi hộp 180ml": (7000, 8800),
    "Sữa tươi hộp 1l": (31000, 39000),
    "Sữa ít đường 180ml": (7200, 9000),
    "Sữa không đường 1l": (32000, 40000),
    "Sữa chua uống 180ml": (8000, 10500),
    "Sữa chua lốc 4 hộp": (24000, 30000),
    "Sữa đặc hộp 380g": (22000, 28000),
    "Sữa đậu nành hộp 200ml": (6000, 8000),
    "Sữa hạt hộp 1l": (42000, 56000),
    "Phô mai hộp 8 miếng": (32000, 42000),
    "Sữa bột hộp 400g": (115000, 145000),
    "Sữa uống lên men lốc 4 chai": (24000, 31000),
    # Cat 2: Bánh kẹo
    "Bánh quy bơ 120g": (22000, 29000),
    "Bánh quy yến mạch 160g": (26000, 34000),
    "Bánh gạo 150g": (18000, 24000),
    "Kẹo mềm vị trái cây 100g": (14000, 19000),
    "Kẹo cứng bạc hà 90g": (13000, 18000),
    "Sô cô la thanh 45g": (18000, 26000),
    "Bánh xốp 150g": (18000, 25000),
    "Bánh bông lan gói 60g": (7000, 10000),
    "Snack khoai tây 60g": (10000, 14000),
    "Snack rong biển 35g": (12000, 16500),
    "Kẹo dẻo gói 80g": (13000, 18000),
    "Bánh quy hộp 350g": (52000, 72000),
    # Cat 3: Mì và thực phẩm ăn liền
    "Mì ăn liền gói 75g": (4000, 5200),
    "Mì vị bò gói 80g": (4500, 5800),
    "Mì vị gà gói 75g": (4200, 5500),
    "Mì ly 65g": (9000, 12000),
    "Phở ăn liền gói 70g": (6500, 8800),
    "Bún ăn liền gói 70g": (6500, 8800),
    "Cháo ăn liền gói 50g": (5000, 7000),
    "Miến ăn liền gói 60g": (7500, 10000),
    "Mì xào khô gói 85g": (6500, 9000),
    "Mì tô 90g": (12500, 16500),
    "Mì lốc 5 gói": (18000, 24000),
    "Cháo ly 65g": (9000, 12500),
    # Cat 4: Gạo và ngũ cốc đóng gói
    "Gạo trắng túi 1kg": (18000, 23000),
    "Gạo trắng túi 5kg": (82000, 105000),
    "Gạo thơm túi 1kg": (25000, 32000),
    "Gạo thơm túi 5kg": (112000, 142000),
    "Gạo lứt túi 1kg": (28000, 36000),
    "Yến mạch gói 500g": (42000, 56000),
    "Ngũ cốc ăn sáng hộp 300g": (55000, 72000),
    "Bột ngũ cốc hộp 400g": (48000, 64000),
    "Gạo nếp túi 1kg": (28000, 36000),
    "Đậu xanh túi 500g": (24000, 32000),
    "Đậu đỏ túi 500g": (24000, 32000),
    "Hạt dinh dưỡng gói 250g": (75000, 105000),
    # Cat 5: Gia vị
    "Nước mắm chai 500ml": (26000, 38000),
    "Nước tương chai 500ml": (16000, 24000),
    "Dầu ăn chai 1l": (42000, 56000),
    "Muối iốt gói 500g": (6000, 9000),
    "Đường trắng túi 1kg": (24000, 31000),
    "Hạt nêm gói 400g": (28000, 38000),
    "Bột ngọt gói 400g": (26000, 35000),
    "Tương ớt chai 250g": (12000, 17000),
    "Tương cà chai 250g": (12000, 17000),
    "Giấm chai 500ml": (12000, 18000),
    "Tiêu xay lọ 50g": (22000, 32000),
    "Bột canh gói 200g": (6500, 9500),
    # Cat 6: Đồ hộp
    "Cá hộp 155g": (18000, 26000),
    "Thịt hộp 150g": (28000, 38000),
    "Đậu hộp 400g": (22000, 30000),
    "Ngô ngọt hộp 400g": (22000, 30000),
    "Nấm hộp 200g": (24000, 33000),
    "Pate hộp 170g": (24000, 34000),
    "Cá ngừ hộp 185g": (28000, 39000),
    "Súp đóng hộp 300g": (26000, 36000),
    "Dưa chuột muối hộp 250g": (25000, 35000),
    "Trái cây hộp 425g": (35000, 48000),
    "Đậu Hà Lan hộp 400g": (24000, 32000),
    "Cháo đóng hộp 300g": (18000, 26000),
    # Cat 7: Chăm sóc cá nhân
    "Dầu gội chai 180ml": (45000, 62000),
    "Dầu xả chai 180ml": (46000, 64000),
    "Sữa tắm chai 250ml": (55000, 78000),
    "Xà phòng bánh 90g": (12000, 17000),
    "Kem đánh răng tuýp 100g": (24000, 34000),
    "Bàn chải đánh răng chiếc": (16000, 24000),
    "Khăn giấy ướt gói 20 tờ": (12000, 18000),
    "Dao cạo râu gói 2 chiếc": (24000, 34000),
    "Bông tẩy trang gói 100 miếng": (26000, 36000),
    "Nước súc miệng chai 250ml": (42000, 58000),
    "Lăn khử mùi chai 50ml": (52000, 72000),
    "Tăm bông hộp 200 que": (16000, 24000),
    # Cat 8: Vệ sinh gia đình
    "Nước rửa bát chai 750ml": (28000, 38000),
    "Bột giặt túi 800g": (32000, 44000),
    "Nước giặt túi 1l": (48000, 65000),
    "Nước lau sàn chai 1l": (34000, 46000),
    "Nước tẩy bồn cầu chai 600ml": (26000, 36000),
    "Nước xả vải túi 800ml": (42000, 58000),
    "Khăn lau đa năng gói 3 chiếc": (24000, 34000),
    "Miếng rửa bát gói 3 chiếc": (14000, 20000),
    "Túi rác cuộn 20 chiếc": (18000, 26000),
    "Giấy vệ sinh lốc 6 cuộn": (36000, 50000),
    "Giấy ăn hộp 180 tờ": (18000, 26000),
    "Găng tay vệ sinh đôi": (20000, 29000),
    # Cat 9: Đồ gia dụng nhỏ
    "Pin tiểu AA vỉ 2 viên": (15000, 22000),
    "Pin tiểu AAA vỉ 2 viên": (15000, 22000),
    "Bóng đèn LED chiếc": (35000, 52000),
    "Băng keo cuộn 20m": (12000, 18000),
    "Kẹp quần áo gói 10 chiếc": (18000, 26000),
    "Móc áo gói 5 chiếc": (28000, 40000),
    "Bật lửa chiếc": (6000, 10000),
    "Khăn bếp gói 2 chiếc": (22000, 32000),
    "Bút bi gói 3 chiếc": (14000, 20000),
    "Túi đựng thực phẩm cuộn": (20000, 29000),
    "Hộp đựng đồ nhỏ chiếc": (32000, 48000),
    "Dây buộc đồ cuộn": (15000, 23000),
}

# Explicit pack-size bulk relations:
# (smaller_sku, larger_sku, physical_ratio, bulk_factor_range)
# Guarantees larger pack costs strictly more in total AND strictly less per physical unit.
PACK_SIZE_PAIRS = [
    ("Nước tinh khiết 500ml", "Nước tinh khiết 1.5l", 3.0, (1.85, 2.25)),
    ("Sữa tươi hộp 180ml", "Sữa tươi hộp 1l", 1000.0 / 180.0, (4.20, 4.75)),
    ("Sữa ít đường 180ml", "Sữa không đường 1l", 1000.0 / 180.0, (4.20, 4.75)),
    ("Bánh quy bơ 120g", "Bánh quy hộp 350g", 350.0 / 120.0, (2.35, 2.65)),
    ("Mì ăn liền gói 75g", "Mì lốc 5 gói", 5.0, (4.35, 4.65)),
    ("Gạo trắng túi 1kg", "Gạo trắng túi 5kg", 5.0, (4.30, 4.65)),
    ("Gạo thơm túi 1kg", "Gạo thơm túi 5kg", 5.0, (4.30, 4.65)),
]

# Quality/tier ordering constraints within the same line: (lower_tier_sku, higher_tier_sku)
TIER_ORDER_PAIRS = [
    ("Gạo trắng túi 1kg", "Gạo thơm túi 1kg"),
    ("Gạo trắng túi 5kg", "Gạo thơm túi 5kg"),
    ("Cháo ăn liền gói 50g", "Cháo ly 65g"),
]

PROMO_SPECS = [
    ("KM01", "2024-12-18", "2024-12-24", 8, [0, 2, 3]),
    ("KM02", "2025-02-10", "2025-02-17", 12, [0, 1, 2]),
    ("KM03", "2025-04-23", "2025-05-01", 10, [4, 5, 6]),
    ("KM04", "2025-06-14", "2025-06-22", 15, [0, 2, 3]),
    ("KM05", "2025-08-20", "2025-08-28", 8, [7, 8, 9]),
    ("KM06", "2025-11-20", "2025-11-28", 10, [0, 1, 2, 3]),
    ("KM07", "2025-12-19", "2025-12-27", 15, [0, 2, 6]),
    ("KM08", "2026-02-06", "2026-02-14", 12, [0, 1, 3]),
    ("KM09", "2026-04-25", "2026-05-03", 8, [4, 5, 8]),
    ("KM10", "2026-06-15", "2026-06-23", 15, [0, 2, 3]),
    ("KM11", "2026-09-09", "2026-09-17", 10, [7, 8, 9]),
]

EVENTS = [
    {
        "event_id": "EV01",
        "start": "2025-01-22",
        "end": "2025-01-29",
        "kind": "SIMULATED_HOLIDAY_SHOPPING",
        "daily_orders_multiplier": 1.13,
        "notes": "Mô phỏng kỳ mua sắm; không xác nhận lịch nghỉ lễ chính thức",
    },
    {
        "event_id": "EV02",
        "start": "2025-07-07",
        "end": "2025-07-09",
        "kind": "REDUCED_HOURS",
        "daily_orders_multiplier": 0.67,
        "notes": "Giảm giờ phục vụ giả định; vẫn có giao dịch",
    },
    {
        "event_id": "EV03",
        "start": "2025-10-12",
        "end": "2025-10-17",
        "kind": "SUPPLIER_DELAY",
        "daily_orders_multiplier": 1.00,
        "notes": "Nhập kho chậm thêm 3 ngày cho một số ngành",
    },
    {
        "event_id": "EV04",
        "start": "2026-02-12",
        "end": "2026-02-19",
        "kind": "SIMULATED_HOLIDAY_SHOPPING",
        "daily_orders_multiplier": 1.16,
        "notes": "Đợt mua sắm mô phỏng; không viện dẫn khảo sát thị trường",
    },
    {
        "event_id": "EV05",
        "start": "2026-05-12",
        "end": "2026-05-14",
        "kind": "SHORT_DEMAND_SURGE",
        "daily_orders_multiplier": 1.29,
        "notes": "Mua tăng ngắn hạn giả định",
    },
    {
        "event_id": "EV06",
        "start": "2026-08-04",
        "end": "2026-08-06",
        "kind": "REDUCED_HOURS",
        "daily_orders_multiplier": 0.72,
        "notes": "Giảm giờ phục vụ giả định",
    },
]


def date(s: str) -> dt.date:
    return dt.date.fromisoformat(s)


def iso(d: dt.date) -> str:
    return d.isoformat()


def ds(n: int) -> dt.date:
    return D0 + dt.timedelta(days=n)


def json_write(p: Path, obj: object) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(
        json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )


def csv_write(p: Path, headers: list[str], rows: list[dict | list]) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, lineterminator="\n", quoting=csv.QUOTE_MINIMAL)
        w.writerow(headers)
        for row in rows:
            w.writerow([row[k] for k in headers] if isinstance(row, dict) else row)


def csv_read(p: Path, expected: list[str] | None = None) -> list[dict[str, str]]:
    with p.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, strict=True)
        assert reader.fieldnames and len(reader.fieldnames) == len(set(reader.fieldnames)), p
        if expected is not None:
            assert reader.fieldnames == expected, (p, reader.fieldnames)
        rows = list(reader)
    assert all(None not in r and all(v is not None for v in r.values()) for r in rows), p
    return rows


def sha(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(1024 * 1024), b""):
            h.update(b)
    return h.hexdigest()


def clamp(a: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, a))


def round100(a: float) -> int:
    return max(100, int((a + 50) // 100) * 100)


def weighted(rng: random.Random, items: list, weights: list[float]):
    return rng.choices(items, weights=weights, k=1)[0]


def stats(vals: list[float | int]) -> dict:
    v = sorted(vals)
    if not v:
        return {}

    def pct(p: float):
        return v[int((len(v) - 1) * p)]

    return {
        "min": v[0],
        "p05": pct(0.05),
        "p25": pct(0.25),
        "median": pct(0.5),
        "p75": pct(0.75),
        "p95": pct(0.95),
        "max": v[-1],
        "mean": round(sum(v) / len(v), 3),
    }


def ensure_safe_output(p: Path) -> None:
    if p.exists() and any(p.iterdir()):
        raise SystemExit(f"Output is not empty; refusing to alter existing data: {p}")
    p.mkdir(parents=True, exist_ok=True)


def configuration(seed: int) -> dict:
    return {
        "dataset_id": "DATA-GEN-22",
        "version": VERSION,
        "parent_dataset_id": PARENT_DATASET_ID,
        "parent_version": PARENT_VERSION,
        "parent_zip_sha256": PARENT_ZIP_SHA256,
        "parent_generator_sha256": PARENT_GENERATOR_SHA256,
        "pricing_model": "per_sku_anchor_ranges_with_pack_size_bulk_consistency_simulated",
        "pricing_assumption_note": "Các khoảng giá theo mặt hàng và tỷ lệ quy cách là giả định mô phỏng nội bộ, không phải khảo sát giá thị trường.",
        "data_classification": DATA_CLASS,
        "seed": seed,
        "period_start": iso(D0),
        "period_end": iso(D1),
        "version_date": VERSION_DATE,
        "sites": LOC,
        "channels": CHANNEL,
        "categories": CATS,
        "quantity_integer_units_only": True,
        "target_daily_order_range_typical": [35, 80],
        "baseline_daily_attempted_orders": 50,
        "ar1_noise_coefficient": 0.56,
        "ar1_daily_sigma": 0.07,
        "growth_annual_assumption": 0.075,
        "weekend_effect": 0.105,
        "month_end_effect": 0.065,
        "annual_season_amplitude": 0.060,
        "sku_popularity_alpha": 0.86,
        "basket_size_probabilities": {"1": 0.08, "2": 0.26, "3": 0.31, "4": 0.22, "5": 0.10, "6": 0.03},
        "unit_quantity_probabilities": {"1": 0.70, "2": 0.20, "3": 0.07, "4": 0.025, "6": 0.005},
        "channel_base_probabilities": {"Tại cửa hàng": 0.77, "Trực tuyến": 0.14, "Giao hàng": 0.09},
        "category_weekend_multipliers": [1.16, 1.00, 1.18, 1.06, 0.91, 0.91, 0.94, 1.00, 1.02, 0.97],
        "sku_reorder_days_central": 12,
        "sku_target_days_central": 23,
        "sku_reorder_days_store": 7,
        "sku_target_days_store": 13,
        "lead_time_days_range": [2, 5],
        "moq_multiples_of": 5,
        "price_list_rounding_vnd": 100,
        "promotion_price_rounding_vnd": 100,
        "price_change_dates": ["2025-09-01", "2026-06-01"],
        "promotions": [
            {"promo_id": p, "start": s, "end": e, "discount_percent": dc, "category_indices": cs}
            for p, s, e, dc, cs in PROMO_SPECS
        ],
        "events": EVENTS,
        "product_new_count": 12,
        "product_discontinued_count": 6,
        "ordering_rule": "RECEIPT before paired TRANSFER_OUT/IN before aggregated SALE before WRITE_OFF; within day file order defines order",
        "internal_transfers_never_create_chain_level_stock": True,
        "zero_price_only_in_qa": True,
        "no_model_training_or_website_access": True,
    }


def make_products(rng: random.Random) -> list[dict]:
    products: list[dict] = []
    for ci, (names, _pr, units, base, season) in enumerate(CAT_DATA):
        for j, name in enumerate(names):
            i = 12 * ci + j
            lo, hi = SKU_ANCHOR_RANGES[name]
            price = round100(math.exp(rng.uniform(math.log(lo), math.log(hi))))
            unit = next((u for u in units if u in name.lower()), units[0])
            if "túi " in name.lower() and "túi" in units:
                unit = "túi"
            if "lốc " in name.lower() and "lốc" in units:
                unit = "lốc"
            launch = D0
            if i >= 108:
                launch = date("2026-08-27") + dt.timedelta(days=(j * 7 + ci * 5) % 87)
            stop = None
            if i in [6, 21, 43, 61, 84, 100]:
                stop = date("2025-10-15") + dt.timedelta(days=((i * 43) % 335))
            active = stop is None
            popularity = ((i % 12) + 1) ** (-0.47) * rng.uniform(0.7, 1.4)
            poptype = ["stable", "stable", "stable", "seasonal", "slow", "declining"][i % 6]
            products.append(
                {
                    "product_id": f"DA22-P-{i+1:04d}",
                    "product_name": name,
                    "category": CATS[ci],
                    "cat_i": ci,
                    "unit": unit,
                    "currency": "VND",
                    "price_initial": price,
                    "cost_ratio_basis_points": rng.randint(6000, 9000),
                    "launched_at": iso(launch),
                    "discontinued_at": iso(stop) if stop else None,
                    "is_active": active,
                    "popularity": popularity,
                    "demand_type": poptype,
                    "base_demand": base,
                    "season_index": season,
                    "global_rank": i,
                }
            )

    by_name = {p["product_name"]: p for p in products}
    assert len(by_name) == 120

    # Enforce pack-size bulk relations cleanly from the smaller anchor SKU
    for small_name, large_name, ratio, factor_range in PACK_SIZE_PAIRS:
        small = by_name[small_name]
        large = by_name[large_name]
        factor = rng.uniform(factor_range[0], factor_range[1])
        candidate = round100(small["price_initial"] * factor)
        lo, hi = SKU_ANCHOR_RANGES[large_name]
        candidate = clamp(candidate, lo, hi)
        # Ensure strict bulk consistency: candidate > small and candidate/ratio < small
        min_ok = small["price_initial"] + 500
        max_ok = int(math.floor(small["price_initial"] * ratio)) - 100
        if max_ok >= min_ok:
            candidate = round100(clamp(candidate, min_ok, max_ok))
        large["price_initial"] = int(candidate)

    # Enforce tier ordering (e.g. gạo thơm > gạo trắng, cháo ly > cháo gói)
    for low_name, high_name in TIER_ORDER_PAIRS:
        low_p = by_name[low_name]
        high_p = by_name[high_name]
        if high_p["price_initial"] <= low_p["price_initial"]:
            high_p["price_initial"] = round100(low_p["price_initial"] * 1.25)

    # Re-verify pack-size monotonicity after tier adjustments
    for small_name, large_name, ratio, _ in PACK_SIZE_PAIRS:
        small = by_name[small_name]
        large = by_name[large_name]
        if large["price_initial"] <= small["price_initial"]:
            large["price_initial"] = round100(small["price_initial"] * (ratio * 0.85))
        if large["price_initial"] / ratio >= small["price_initial"]:
            large["price_initial"] = round100(small["price_initial"] * ratio * 0.88)

    return products


def make_price_history(products: list[dict], rng: random.Random) -> tuple[list[dict], dict]:
    by_name = {p["product_name"]: p for p in products}
    partner_of: dict[str, str] = {}
    for small_name, large_name, _, _ in PACK_SIZE_PAIRS:
        partner_of[large_name] = small_name

    # Pre-decide revision factors per SKU (partners share the small SKU's factor sequence to preserve relative pricing)
    sku_factors: dict[str, list[tuple[dt.date, float]]] = {}
    for p in products:
        if p["product_name"] in partner_of:
            continue
        launch = date(p["launched_at"])
        revs: list[tuple[dt.date, float]] = []
        for x in [date("2025-09-01"), date("2026-06-01")]:
            if (
                x > launch
                and (not p["discontinued_at"] or x < date(p["discontinued_at"]))
                and (p["global_rank"] + x.year) % 3 != 0
            ):
                factor = weighted(rng, [0.94, 0.97, 1.03, 1.05, 1.07], [1, 2, 4, 3, 1])
                revs.append((x, factor))
        sku_factors[p["product_name"]] = revs

    for small_name, large_name, _, _ in PACK_SIZE_PAIRS:
        large_p = by_name[large_name]
        launch = date(large_p["launched_at"])
        sku_factors[large_name] = [
            (x, f)
            for (x, f) in sku_factors[small_name]
            if x > launch and (not large_p["discontinued_at"] or x < date(large_p["discontinued_at"]))
        ]

    hist: list[dict] = []
    idx: dict[str, list[tuple[dt.date, int]]] = {}
    for p in products:
        launch = date(p["launched_at"])
        v = p["price_initial"]
        periods: list[tuple[dt.date, int]] = [(launch, v)]
        for x, factor in sku_factors[p["product_name"]]:
            v = round100(v * factor)
            periods.append((x, v))
        for k, (start, price) in enumerate(periods):
            next_start = (
                periods[k + 1][0]
                if k + 1 < len(periods)
                else (date(p["discontinued_at"]) if p["discontinued_at"] else D1 + dt.timedelta(days=1))
            )
            end = next_start - dt.timedelta(days=1)
            if end >= start:
                hist.append(
                    {
                        "product_id": p["product_id"],
                        "effective_from": iso(start),
                        "effective_to": iso(end),
                        "list_price_vnd": price,
                        "reason": "INITIAL_LIST_PRICE" if k == 0 else "SIMULATED_PRICE_REVISION",
                    }
                )
        p["selling_price"] = periods[-1][1]
        p["cost_price"] = round100(p["selling_price"] * p["cost_ratio_basis_points"] / 10000)
        idx[p["product_id"]] = list(periods)

    # Final safety assertion: pack-size monotonicity holds at initial AND snapshot prices
    for small_name, large_name, ratio, _ in PACK_SIZE_PAIRS:
        s_p = by_name[small_name]
        l_p = by_name[large_name]
        assert l_p["selling_price"] > s_p["selling_price"], (small_name, large_name, s_p["selling_price"], l_p["selling_price"])
        assert l_p["selling_price"] / ratio < s_p["selling_price"], (small_name, large_name, s_p["selling_price"], l_p["selling_price"])

    return hist, idx


def price_at(index: dict[str, list[tuple[dt.date, int]]], pid: str, t: dt.date) -> int:
    for d, x in reversed(index[pid]):
        if t >= d:
            return x
    raise AssertionError(("No price yet", pid, t))


def make_promos(products: list[dict]) -> tuple[list[dict], dict]:
    rows: list[dict] = []
    active_by_day = collections.defaultdict(list)
    for promo_id, start, end, discount, catids in PROMO_SPECS:
        for p in products:
            if p["cat_i"] not in catids or p["global_rank"] % 4 != int(promo_id[-2:]) % 4:
                continue
            left = max(date(start), date(p["launched_at"]))
            right = min(
                date(end),
                date(p["discontinued_at"]) - dt.timedelta(days=1) if p["discontinued_at"] else D1,
            )
            if left > right:
                continue
            rows.append(
                {
                    "promotion_id": promo_id,
                    "start_date": start,
                    "end_date": end,
                    "product_id": p["product_id"],
                    "discount_percent": discount,
                    "demand_multiplier": round(1 + discount / 100 * 1.15, 3),
                    "event_type": "SIMULATED_RETAIL_PROMOTION",
                }
            )
            t = left
            while t <= right:
                active_by_day[(t, p["product_id"])].append((discount, 1 + discount / 100 * 1.15, promo_id))
                t += dt.timedelta(days=1)
    return rows, active_by_day


def build_data(root: Path, seed: int) -> dict:
    rng = random.Random(seed)
    cfg = configuration(seed)
    json_write(root / "generation_config.json", cfg)
    products = make_products(rng)
    price_hist, price_idx = make_price_history(products, rng)
    promotions, promo_at = make_promos(products)

    for p in products:
        rank = p["global_rank"]
        base = p["base_demand"] * p["popularity"]
        daily = clamp(3.0 * base * (1 + (rank % 12 == 0) * 0.5), 0.3, 6.6)
        p["exp_daily_units"] = daily
        store_r = max(2, int(math.ceil(daily * cfg["sku_reorder_days_store"] * 0.5)))
        central_r = max(3, int(math.ceil(daily * cfg["sku_reorder_days_central"])))
        p["reorder_by_loc"] = [central_r, store_r, store_r]
        p["reorder_point"] = sum(p["reorder_by_loc"])
        p["opening"] = (
            [int(math.ceil(daily * 22)), int(math.ceil(daily * 11)), int(math.ceil(daily * 11))]
            if date(p["launched_at"]) == D0
            else [0, 0, 0]
        )

    by_id = {p["product_id"]: p for p in products}
    lifecycle = [
        {
            "product_id": p["product_id"],
            "launch_date": p["launched_at"],
            "discontinue_date": p["discontinued_at"] or "",
            "status_as_of_snapshot": "ACTIVE" if p["is_active"] else "INACTIVE",
            "demand_type": p["demand_type"],
        }
        for p in products
    ]
    csv_write(
        root / "research" / "product_lifecycle.csv",
        ["product_id", "launch_date", "discontinue_date", "status_as_of_snapshot", "demand_type"],
        lifecycle,
    )
    csv_write(
        root / "research" / "price_history.csv",
        ["product_id", "effective_from", "effective_to", "list_price_vnd", "reason"],
        price_hist,
    )
    csv_write(
        root / "research" / "promotions.csv",
        ["promotion_id", "start_date", "end_date", "product_id", "discount_percent", "demand_multiplier", "event_type"],
        promotions,
    )
    opening = [
        {
            "opening_as_of": "2024-11-23T23:59:59",
            "product_id": p["product_id"],
            "location": loc,
            "quantity_on_hand": q,
            "unit": p["unit"],
            "currency": "VND",
        }
        for p in products
        for loc, q in zip(LOC, p["opening"])
    ]
    csv_write(
        root / "research" / "opening_inventory.csv",
        ["opening_as_of", "product_id", "location", "quantity_on_hand", "unit", "currency"],
        opening,
    )

    stock = {(p["product_id"], loc): p["opening"][j] for p in products for j, loc in enumerate(LOC)}
    ledger: list[dict] = []
    sales: list[dict] = []
    orderloc: list[dict] = []
    unmet: list[dict] = []
    calendar: list[dict] = []
    movement_id = 0
    trans_seq = 0
    pending = collections.defaultdict(list)
    outstanding: set[str] = set()
    daily_orders = collections.Counter()
    daily_rev = collections.Counter()
    daily_qty = collections.Counter()
    lost_reasons = collections.Counter()
    daily_lost = collections.Counter()

    def move(t: dt.date, pid: str, loc: str, kind: str, qty: int, ref: str, paired: str = "") -> None:
        nonlocal movement_id
        assert isinstance(qty, int) and qty > 0, (kind, qty)
        movement_id += 1
        if kind in ("SALE", "TRANSFER_OUT", "WRITE_OFF"):
            assert stock[(pid, loc)] >= qty, ("NEGATIVE_STOCK", t, pid, loc, kind, stock[(pid, loc)], qty)
            stock[(pid, loc)] -= qty
        else:
            stock[(pid, loc)] += qty
        ledger.append(
            {
                "movement_id": f"DA22-M-{movement_id:08d}",
                "movement_date": iso(t),
                "product_id": pid,
                "location": loc,
                "movement_type": kind,
                "quantity": qty,
                "reference_id": ref,
                "paired_movement_id": paired,
            }
        )

    ar = 0.0
    for day in range(DAYS):
        t = ds(day)
        daystring = iso(t)
        for pid, qty, reference in pending[t]:
            if date(by_id[pid]["launched_at"]) <= t and (
                not by_id[pid]["discontinued_at"] or t < date(by_id[pid]["discontinued_at"])
            ):
                move(t, pid, LOC[0], "RECEIPT", qty, reference)
            outstanding.discard(pid)

        for p in products:
            if t == date(p["launched_at"]) and t != D0:
                qty = max(15, int(math.ceil(p["exp_daily_units"] * 21 / 5)) * 5)
                move(t, p["product_id"], LOC[0], "RECEIPT", qty, f'LAUNCH-{p["product_id"]}')

        for p in products:
            pid = p["product_id"]
            if t < date(p["launched_at"]) or (p["discontinued_at"] and t >= date(p["discontinued_at"])):
                continue
            if stock[(pid, LOC[0])] < p["reorder_by_loc"][0] and pid not in outstanding:
                target = int(math.ceil(p["exp_daily_units"] * cfg["sku_target_days_central"]))
                qty = max(5, math.ceil(max(0, target - stock[(pid, LOC[0])]) / 5) * 5)
                lead = rng.randint(2, 5)
                if date("2025-10-12") <= t <= date("2025-10-17") and p["cat_i"] in [0, 3, 4]:
                    lead += 3
                arrive = t + dt.timedelta(days=lead)
                if arrive <= D1 and (not p["discontinued_at"] or arrive < date(p["discontinued_at"])):
                    pending[arrive].append((pid, qty, f"SUPPLY-{pid}-{daystring}"))
                    outstanding.add(pid)

        for p in products:
            pid = p["product_id"]
            if t < date(p["launched_at"]) or (p["discontinued_at"] and t >= date(p["discontinued_at"])):
                continue
            for li in [1, 2]:
                dest = LOC[li]
                if stock[(pid, dest)] < p["reorder_by_loc"][li]:
                    target = int(math.ceil(p["exp_daily_units"] * cfg["sku_target_days_store"] * 0.5))
                    need = max(0, target - stock[(pid, dest)])
                    avail = max(0, stock[(pid, LOC[0])] - max(2, int(p["reorder_by_loc"][0] * 0.1)))
                    qty = min(need, avail)
                    if qty:
                        trans_seq += 1
                        pair = f"DA22-T-{trans_seq:08d}"
                        move(t, pid, LOC[0], "TRANSFER_OUT", qty, pair, pair)
                        move(t, pid, dest, "TRANSFER_IN", qty, pair, pair)

        ar = clamp(cfg["ar1_noise_coefficient"] * ar + rng.gauss(0, cfg["ar1_daily_sigma"]), -0.23, 0.23)
        annual = 1 + cfg["annual_season_amplitude"] * math.sin(2 * math.pi * (day / 365.25 + 0.15))
        trend = 1 + cfg["growth_annual_assumption"] * day / 365.25
        weekday = 1 + (0.105 if t.weekday() >= 5 else -0.026 if t.weekday() == 1 else 0)
        monthend = 1.065 if t.day >= 26 else 1.0
        event_mult = 1.0
        event_tags = []
        for ev in EVENTS:
            if date(ev["start"]) <= t <= date(ev["end"]):
                event_mult *= ev["daily_orders_multiplier"]
                event_tags.append(ev["event_id"])
        pcount = sum(1 for spec in PROMO_SPECS if date(spec[1]) <= t <= date(spec[2]))
        promo_mult = 1 + 0.035 * pcount
        intensity = cfg["baseline_daily_attempted_orders"] * annual * trend * weekday * monthend * event_mult * promo_mult * (1 + ar)
        attempt_count = max(1, int(round(rng.gauss(intensity, math.sqrt(intensity) * 0.65))))

        remote_share = clamp(0.14 + 0.028 * day / DAYS + (0.02 if t.weekday() >= 5 else 0), 0.1, 0.24)
        delivery_share = clamp(0.09 + 0.017 * day / DAYS + (0.013 if t.weekday() >= 5 else 0), 0.05, 0.16)
        on_sales = collections.Counter()
        available = stock.copy()

        for attempt in range(attempt_count):
            ch = weighted(rng, CHANNEL, [1 - remote_share - delivery_share, remote_share, delivery_share])
            location = (
                weighted(rng, [LOC[1], LOC[2]], [0.55, 0.45])
                if ch == "Tại cửa hàng"
                else LOC[0]
                if ch == "Trực tuyến"
                else weighted(rng, LOC, [0.13, 0.50, 0.37])
            )
            wanted_size = weighted(rng, [1, 2, 3, 4, 5, 6], [0.08, 0.26, 0.31, 0.22, 0.10, 0.03])
            drawn = []
            desired = []
            prev_cat = None
            for _k in range(wanted_size):
                eligible = []
                weights = []
                for p in products:
                    pid = p["product_id"]
                    if pid in drawn or t < date(p["launched_at"]) or (p["discontinued_at"] and t >= date(p["discontinued_at"])):
                        continue
                    c = p["cat_i"]
                    w = p["popularity"] * (1 / (1 + (p["global_rank"] % 12) * 0.22)) * p["base_demand"]
                    if p["demand_type"] == "seasonal":
                        w *= 1 + 0.45 * math.sin(2 * math.pi * (day / 365.25 + c * 0.17))
                    if p["demand_type"] == "declining":
                        w *= max(0.28, 1 - 0.5 * day / DAYS)
                    if p["demand_type"] == "slow":
                        w *= 0.46
                    if t.weekday() >= 5:
                        w *= cfg["category_weekend_multipliers"][c]
                    promos = promo_at.get((t, pid))
                    if promos:
                        w *= math.prod(q[1] for q in promos)
                    if prev_cat is not None:
                        if (prev_cat == 3 and c in [0, 2]) or (prev_cat == 0 and c == 3):
                            w *= 2.3
                        elif prev_cat in [7, 8] and c in [7, 8]:
                            w *= 2.0
                        elif prev_cat == c:
                            w *= 1.25
                    eligible.append(p)
                    weights.append(w)
                if not eligible:
                    break
                p = weighted(rng, eligible, weights)
                pid = p["product_id"]
                drawn.append(pid)
                prev_cat = p["cat_i"]
                qty = weighted(rng, [1, 2, 3, 4, 6], [0.70, 0.20, 0.07, 0.025, 0.005])
                desired.append((p, qty))

            fulfilled = []
            for p, wanted in desired:
                pid = p["product_id"]
                have = available[(pid, location)]
                qty = min(wanted, have)
                if qty < wanted:
                    delta = wanted - qty
                    lost_reasons["OUT_OF_STOCK_AT_FULFILLMENT_SITE"] += delta
                    daily_lost[daystring] += delta
                    unmet.append(
                        {
                            "date": daystring,
                            "attempt_id": f'DA22-A-{daystring.replace("-", "")}-{attempt+1:06d}',
                            "product_id": pid,
                            "location": location,
                            "requested_qty": wanted,
                            "fulfilled_qty": qty,
                            "unmet_qty": delta,
                            "research_only_not_observed": "true",
                        }
                    )
                if qty > 0:
                    available[(pid, location)] -= qty
                    promos = promo_at.get((t, pid), [])
                    discount = min(30, sum(q[0] for q in promos))
                    normal = price_at(price_idx, pid, t)
                    net = round100(normal * (100 - discount) / 100)
                    assert net > 0
                    fulfilled.append((p, qty, net))

            if not fulfilled:
                continue
            nextno = daily_orders[daystring] + 1
            orderid = f"DA22-O-{t:%Y%m%d}-{nextno:06d}"
            daily_orders[daystring] += 1
            orderloc.append(
                {
                    "order_id": orderid,
                    "order_date": daystring,
                    "channel": ch,
                    "fulfillment_location": location,
                }
            )
            for p, qty, net in fulfilled:
                pid = p["product_id"]
                sales.append(
                    {
                        "order_id": orderid,
                        "order_date": daystring,
                        "product_id": pid,
                        "product_name": p["product_name"],
                        "category": p["category"],
                        "quantity": qty,
                        "unit_price": net,
                        "channel": ch,
                        "currency": "VND",
                    }
                )
                on_sales[(pid, location)] += qty
                daily_rev[daystring] += qty * net
                daily_qty[daystring] += qty

        for (pid, location), qty in sorted(on_sales.items()):
            move(t, pid, location, "SALE", qty, f'SALES-{daystring}-{location.replace(" ", "_")}-{pid}')

        for p in products:
            if p["discontinued_at"] and t == date(p["discontinued_at"]):
                for location in LOC:
                    rem = stock[(p["product_id"], location)]
                    if rem:
                        move(t, p["product_id"], location, "WRITE_OFF", rem, f'DISCONTINUE-{p["product_id"]}')

        calendar.append(
            {
                "date": daystring,
                "coverage_status": "COMPLETE",
                "reason": ",".join(event_tags) if event_tags else "NORMAL_SIMULATED_OPERATIONS",
                "source_scope": DATA_CLASS,
            }
        )

    assert len(calendar) == 730
    sales.sort(key=lambda x: (x["order_date"], x["order_id"], x["product_id"]))
    groups = collections.defaultdict(list)
    for r in sales:
        groups[r["order_id"]].append(r)

    parts: list[dict] = []
    current: list[dict] = []

    def flush() -> None:
        if not current:
            return
        name = f"sales/sales_part_{len(parts)+1:03d}.csv"
        path = root / name
        csv_write(path, SALES_H, current)
        assert path.stat().st_size < 1024 * 1024 and len(current) <= 5000
        parts.append(
            {
                "file": name,
                "order_count": len({r["order_id"] for r in current}),
                "sales_line_count": len(current),
            }
        )

    for _order, rows in groups.items():
        if current and len(current) + len(rows) > 4800:
            flush()
            current = []
        current.extend(rows)
    flush()

    product_master = [
        {
            "product_id": p["product_id"],
            "product_name": p["product_name"],
            "category": p["category"],
            "unit": p["unit"],
            "currency": "VND",
            "selling_price": p["selling_price"],
            "cost_price": p["cost_price"],
            "initial_stock": 0,
            "reorder_point": p["reorder_point"],
            "is_active": str(p["is_active"]).lower(),
        }
        for p in products
    ]
    csv_write(root / "products_master.csv", PRODUCT_H, product_master)

    inv = [
        {
            "snapshot_date": iso(D1),
            "product_id": p["product_id"],
            "location": loc,
            "quantity_on_hand": stock[(p["product_id"], loc)],
            "reorder_level": p["reorder_by_loc"][i],
            "unit": p["unit"],
            "currency": "VND",
        }
        for p in products
        for i, loc in enumerate(LOC)
    ]
    csv_write(root / "inventory_snapshot.csv", INV_H, inv)

    csv_write(root / "research" / "order_locations.csv", ["order_id", "order_date", "channel", "fulfillment_location"], orderloc)
    csv_write(root / "research" / "inventory_movements.csv", MOV_H, ledger)
    csv_write(root / "research" / "observation_calendar.csv", ["date", "coverage_status", "reason", "source_scope"], calendar)
    daily = [
        {
            "date": iso(ds(d)),
            "revenue": daily_rev[iso(ds(d))],
            "order_count": daily_orders[iso(ds(d))],
            "quantity_sold": daily_qty[iso(ds(d))],
            "coverage_status": "COMPLETE",
        }
        for d in range(DAYS)
    ]
    csv_write(root / "research" / "daily_revenue_reference.csv", ["date", "revenue", "order_count", "quantity_sold", "coverage_status"], daily)
    csv_write(
        root / "research" / "unmet_demand.csv",
        ["date", "attempt_id", "product_id", "location", "requested_qty", "fulfilled_qty", "unmet_qty", "research_only_not_observed"],
        unmet,
    )
    json_write(
        root / "import_order.json",
        {
            "data_classification": DATA_CLASS,
            "version": VERSION,
            "version_date": VERSION_DATE,
            "import_sequence": ["products_master.csv", "inventory_snapshot.csv"] + [p["file"] for p in parts],
            "sales_parts": parts,
            "important": "Snapshot at 2026-11-23 is end-stock. Sales historical import does not auto-decrement snapshot.",
        },
    )
    return {
        "products": products,
        "parts": parts,
        "ledger": ledger,
        "orders": orderloc,
        "sales": sales,
        "stock": stock,
        "calendar": calendar,
        "unmet": unmet,
        "promotions": promotions,
        "price_history": price_hist,
        "daily_lost": daily_lost,
        "lost_reasons": lost_reasons,
    }


def create_inventory_scenarios(root: Path) -> dict:
    """Create an isolated, ledger-backed inventory alert test scenario (never merged into main canonical data)."""
    scen_dir = root / "scenarios" / "inventory_alerts"
    scen_dir.mkdir(parents=True, exist_ok=True)

    scen_products = [
        {
            "product_id": "SCEN-INV-001",
            "product_name": "Nước uống kịch bản hết hàng",
            "category": "Đồ uống",
            "unit": "chai",
            "currency": "VND",
            "selling_price": "10000",
            "cost_price": "7000",
            "initial_stock": "0",
            "reorder_point": "15",
            "is_active": "true",
        },
        {
            "product_id": "SCEN-INV-002",
            "product_name": "Đồ hộp kịch bản tồn cao bán chậm",
            "category": "Đồ hộp",
            "unit": "hộp",
            "currency": "VND",
            "selling_price": "32000",
            "cost_price": "22000",
            "initial_stock": "0",
            "reorder_point": "12",
            "is_active": "true",
        },
        {
            "product_id": "SCEN-INV-003",
            "product_name": "Bánh kẹo kịch bản hết một điểm",
            "category": "Bánh kẹo",
            "unit": "gói",
            "currency": "VND",
            "selling_price": "20000",
            "cost_price": "14000",
            "initial_stock": "0",
            "reorder_point": "18",
            "is_active": "true",
        },
        {
            "product_id": "SCEN-INV-004",
            "product_name": "Gia vị kịch bản thiếu ngưỡng",
            "category": "Gia vị",
            "unit": "chai",
            "currency": "VND",
            "selling_price": "28000",
            "cost_price": "19000",
            "initial_stock": "0",
            "reorder_point": "",
            "is_active": "true",
        },
        {
            "product_id": "SCEN-INV-005",
            "product_name": "Mì kịch bản tồn ổn định",
            "category": "Mì và thực phẩm ăn liền",
            "unit": "gói",
            "currency": "VND",
            "selling_price": "5000",
            "cost_price": "3500",
            "initial_stock": "0",
            "reorder_point": "20",
            "is_active": "true",
        },
    ]

    # Opening inventory as of 2026-10-24 (30-day evaluation window: 2026-10-25..2026-11-23)
    opening_map = {
        ("SCEN-INV-001", LOC[0]): 10,
        ("SCEN-INV-001", LOC[1]): 4,
        ("SCEN-INV-001", LOC[2]): 4,
        ("SCEN-INV-002", LOC[0]): 30,
        ("SCEN-INV-002", LOC[1]): 15,
        ("SCEN-INV-002", LOC[2]): 15,
        ("SCEN-INV-003", LOC[0]): 20,
        ("SCEN-INV-003", LOC[1]): 5,
        ("SCEN-INV-003", LOC[2]): 8,
        ("SCEN-INV-004", LOC[0]): 15,
        ("SCEN-INV-004", LOC[1]): 3,
        ("SCEN-INV-004", LOC[2]): 2,
        ("SCEN-INV-005", LOC[0]): 25,
        ("SCEN-INV-005", LOC[1]): 11,
        ("SCEN-INV-005", LOC[2]): 11,
    }
    opening_rows = [
        {
            "opening_as_of": "2026-10-24T23:59:59",
            "product_id": pid,
            "location": loc,
            "quantity_on_hand": q,
            "unit": next(p["unit"] for p in scen_products if p["product_id"] == pid),
            "currency": "VND",
        }
        for (pid, loc), q in sorted(opening_map.items())
    ]

    movements: list[dict] = []
    sales_rows: list[dict] = []
    stock = dict(opening_map)
    mov_idx = 0

    def add_mov(mdate: str, pid: str, loc: str, mtype: str, qty: int, ref: str) -> None:
        nonlocal mov_idx
        mov_idx += 1
        if mtype in ("SALE", "TRANSFER_OUT", "WRITE_OFF"):
            assert stock[(pid, loc)] >= qty
            stock[(pid, loc)] -= qty
        else:
            stock[(pid, loc)] += qty
        movements.append(
            {
                "movement_id": f"SCEN-M-{mov_idx:06d}",
                "movement_date": mdate,
                "product_id": pid,
                "location": loc,
                "movement_type": mtype,
                "quantity": qty,
                "reference_id": ref,
                "paired_movement_id": "",
            }
        )

    def add_sale(oid: str, sdate: str, pid: str, loc: str, qty: int, ch: str) -> None:
        prod = next(p for p in scen_products if p["product_id"] == pid)
        sales_rows.append(
            {
                "order_id": oid,
                "order_date": sdate,
                "product_id": pid,
                "product_name": prod["product_name"],
                "category": prod["category"],
                "quantity": qty,
                "unit_price": int(prod["selling_price"]),
                "channel": ch,
                "currency": "VND",
            }
        )
        add_mov(sdate, pid, loc, "SALE", qty, oid)

    # Scenario 1: SCEN-INV-001 active sells out completely across all 3 sites -> 0 chain stock with recent demand
    add_sale("SCEN-O-20261112-000001", "2026-11-12", "SCEN-INV-001", LOC[0], 10, "Trực tuyến")
    add_sale("SCEN-O-20261115-000002", "2026-11-15", "SCEN-INV-001", LOC[1], 4, "Tại cửa hàng")
    add_sale("SCEN-O-20261118-000003", "2026-11-18", "SCEN-INV-001", LOC[2], 4, "Tại cửa hàng")

    # Scenario 2: SCEN-INV-002 receives +20 at central warehouse on 2026-10-26 and has 0 sales -> 80 units (>3*12)
    add_mov("2026-10-26", "SCEN-INV-002", LOC[0], "RECEIPT", 20, "SCEN-SUP-002")

    # Scenario 3: SCEN-INV-003 sells out 5 units at Store An Bình (0 remaining there), chain still has 20 + 8 = 28 (>18)
    add_sale("SCEN-O-20261119-000004", "2026-11-19", "SCEN-INV-003", LOC[1], 5, "Tại cửa hàng")

    # Scenario 4: SCEN-INV-004 has missing reorder_point/reorder_level, sells 10 units -> stock 10 (est_days=30 < 60) -> MISSING_PRODUCT_DATA
    add_sale("SCEN-O-20261120-000005", "2026-11-20", "SCEN-INV-004", LOC[0], 10, "Giao hàng")

    # Scenario 5: SCEN-INV-005 sells 12 units -> stock 35 (<= 3*20 and > 20), est_days ~ 87.5 -> HEALTHY
    add_sale("SCEN-O-20261121-000006", "2026-11-21", "SCEN-INV-005", LOC[0], 12, "Trực tuyến")

    reorder_levels = {
        "SCEN-INV-001": ["7", "4", "4"],
        "SCEN-INV-002": ["6", "3", "3"],
        "SCEN-INV-003": ["10", "4", "4"],
        "SCEN-INV-004": ["", "", ""],
        "SCEN-INV-005": ["10", "5", "5"],
    }
    inv_rows = []
    for p in scen_products:
        pid = p["product_id"]
        for i, loc in enumerate(LOC):
            inv_rows.append(
                {
                    "snapshot_date": iso(D1),
                    "product_id": pid,
                    "location": loc,
                    "quantity_on_hand": stock[(pid, loc)],
                    "reorder_level": reorder_levels[pid][i],
                    "unit": p["unit"],
                    "currency": "VND",
                }
            )

    csv_write(scen_dir / "products_master.csv", PRODUCT_H, scen_products)
    csv_write(scen_dir / "inventory_snapshot.csv", INV_H, inv_rows)
    csv_write(scen_dir / "sales_scenario.csv", SALES_H, sales_rows)
    csv_write(
        scen_dir / "opening_inventory.csv",
        ["opening_as_of", "product_id", "location", "quantity_on_hand", "unit", "currency"],
        opening_rows,
    )
    csv_write(scen_dir / "inventory_movements.csv", MOV_H, movements)

    manifest = {
        "scenario_id": "INVENTORY-ALERTS-V2-1",
        "data_classification": DATA_CLASS,
        "source_scope": "ISOLATED_SCENARIO_DO_NOT_IMPORT_TO_MAIN",
        "snapshot_date": iso(D1),
        "window_days": 30,
        "cases": [
            {
                "product_id": "SCEN-INV-001",
                "scenario": "active_chain_zero_with_recent_demand",
                "expected_alert_type": "OUT_OF_STOCK_WITH_DEMAND",
                "expected_chain_stock": 0,
                "expected_recent_units_sold": 18,
            },
            {
                "product_id": "SCEN-INV-002",
                "scenario": "slow_moving_high_chain_stock",
                "expected_alert_type": "SLOW_MOVING_HIGH_STOCK",
                "expected_chain_stock": 80,
                "expected_recent_units_sold": 0,
            },
            {
                "product_id": "SCEN-INV-003",
                "scenario": "single_site_zero_chain_positive",
                "zero_locations": [LOC[1]],
                "positive_locations": [LOC[0], LOC[2]],
                "expected_chain_stock": 28,
                "expected_alert_type": "HEALTHY",
            },
            {
                "product_id": "SCEN-INV-004",
                "scenario": "missing_reorder_threshold",
                "expected_alert_type": "MISSING_PRODUCT_DATA",
                "expected_chain_stock": 10,
                "expected_recent_units_sold": 10,
            },
            {
                "product_id": "SCEN-INV-005",
                "scenario": "healthy_control",
                "expected_alert_type": "HEALTHY",
                "expected_chain_stock": 35,
                "expected_recent_units_sold": 12,
            },
        ],
    }
    json_write(scen_dir / "scenario_manifest.json", manifest)
    return manifest


def create_qa(root: Path, generated: dict) -> list[dict]:
    """Deliberately unclean, isolated fixtures. Declared behavior is hypothetical until app execution."""
    qa = root / "qa_fixtures"
    qa.mkdir(exist_ok=True)
    sales = generated["sales"]
    by_order = collections.defaultdict(list)
    for r in sales:
        by_order[r["order_id"]].append(r)
    source = list(by_order)
    assert len(source) >= 60
    cases: list[dict] = []

    def add(
        name: str,
        rows: list,
        head: list[str] = SALES_H,
        behavior: str = "Reject or flag invalid CSV during preview; do not commit.",
        reason: str = "",
        prereq: list[str] | None = None,
        raw: bytes | None = None,
        kind: str = "INVALID",
        extras: dict | None = None,
    ) -> None:
        fp = qa / name
        if raw is not None:
            fp.write_bytes(raw)
        else:
            csv_write(fp, head, rows)
        cid = f"QA-{len(cases)+1:03d}"
        c = {
            "case_id": cid,
            "filename": "qa_fixtures/" + name,
            "row_number": 2 if rows or raw else 1,
            "prerequisites": prereq or [],
            "expected_behavior": behavior,
            "reason": reason or name,
            "runtime_verification": "NOT_RUN",
            "fixture_type": kind,
        }
        if extras:
            c.update(extras)
        cases.append(c)

    first30 = [dict(r) for oid in source[:30] for r in by_order[oid]]
    add(
        "sales_duplicate.csv",
        first30,
        behavior="After importing referenced canonical parts, ignore these 30 exact existing orders; no revenue increase.",
        reason="Exact copy of each complete order; no overlap with new order IDs.",
        prereq=["Import canonical products, snapshot and containing sales parts"],
        kind="DUPLICATE",
        extras={"referenced_order_count": 30},
    )

    conflict_rows = []
    ways = ["quantity", "unit_price", "order_date", "channel", "product_name", "remove_line", "add_line"]
    for ci, order in enumerate(source[30:50]):
        rr = [dict(r) for r in by_order[order]]
        way = ways[ci % len(ways)]
        if way == "quantity":
            rr[0]["quantity"] = int(rr[0]["quantity"]) + 1
        if way == "unit_price":
            rr[0]["unit_price"] = int(rr[0]["unit_price"]) + 100
        if way == "order_date":
            new_date = iso(date(rr[0]["order_date"]) + dt.timedelta(days=1))
            for r in rr:
                r["order_date"] = new_date
        if way == "channel":
            new_ch = next(x for x in CHANNEL if x != rr[0]["channel"])
            for r in rr:
                r["channel"] = new_ch
        if way == "product_name":
            rr[0]["product_name"] = rr[0]["product_name"] + " phiên bản QA"
        if way == "remove_line":
            if len(rr) > 1:
                rr.pop()
            else:
                rr[0]["quantity"] = int(rr[0]["quantity"]) + 1
        if way == "add_line":
            addpid = next(
                p
                for p in generated["products"]
                if p["product_id"] not in {r["product_id"] for r in rr} and p["launched_at"] <= rr[0]["order_date"]
            )
            new = dict(
                rr[0],
                product_id=addpid["product_id"],
                product_name=addpid["product_name"],
                category=addpid["category"],
                quantity=1,
                unit_price=addpid["price_initial"],
            )
            rr.append(new)
        assert [r for r in rr] != by_order[order]
        assert len({(r["order_date"], r["channel"], r["currency"]) for r in rr}) == 1
        assert len({r["product_id"] for r in rr}) == len(rr)
        conflict_rows.extend(rr)

    conflict_rows.sort(key=lambda r: (r["order_id"], r["product_id"]))
    add(
        "sales_conflict.csv",
        conflict_rows,
        behavior="After original orders exist, detect 20 content conflicts; do not silently overwrite original data.",
        reason="Existing order IDs have altered line/metadata; changed date/channel consistently across each altered order.",
        prereq=["Import source canonical sales parts containing those 20 orders"],
        kind="CONFLICT",
        extras={"referenced_order_count": 20},
    )

    new0 = dict(sales[-1])
    new0.update(order_id="DA22-O-20261123-900001", order_date=iso(D1), quantity=1, channel="Trực tuyến")
    new1 = dict(sales[-2])
    new1.update(order_id="DA22-O-20261123-900002", order_date=iso(D1), quantity=2, channel="Tại cửa hàng")
    add(
        "mixed_conflict_atomic.csv",
        [dict(conflict_rows[0]), new0, new1],
        behavior="If conflict confirmation rejects file, atomically commit NONE of its rows, including two otherwise valid new orders.",
        reason="File mixes existing conflicted order with new valid order IDs.",
        prereq=["Source canonical sales parts imported", "App supports file-level atomic import validation"],
        kind="ATOMICITY",
    )

    z = dict(new0, order_id="DA22-O-20261123-900003", unit_price=0)
    add(
        "zero_price_promotion.csv",
        [z],
        behavior="Accept with warning when Sales V1 permits zero unit_price; revenue contribution = 0.",
        reason="Quantity positive, integer unit_price=0 and VND.",
        prereq=["Product master imported"],
        kind="VALID_EDGE",
    )

    def base(tag: int, **changes) -> dict:
        b = dict(new0, order_id=f"DA22-Q-{tag:03d}")
        return dict(b, **changes)

    spec = [
        ("missing_required_fields.csv", [base(1, quantity="")], SALES_H, "Empty required quantity"),
        ("invalid_date_format.csv", [base(2, order_date="23/11/2026")], SALES_H, "Date does not match YYYY-MM-DD"),
        ("date_before_2000.csv", [base(3, order_date="1999-12-31")], SALES_H, "Date predates supported 2000 lower bound"),
        ("quantity_zero.csv", [base(4, quantity=0)], SALES_H, "Quantity zero"),
        ("quantity_negative.csv", [base(5, quantity=-2)], SALES_H, "Quantity negative"),
        ("quantity_fraction.csv", [base(6, quantity="1.5")], SALES_H, "Quantity is fractional"),
        ("price_negative.csv", [base(7, unit_price=-100)], SALES_H, "Negative unit price"),
        ("price_nan.csv", [base(8, unit_price="NaN")], SALES_H, "NaN is not valid integer VND"),
        ("price_infinity.csv", [base(9, unit_price="Infinity")], SALES_H, "Infinity is not integer VND"),
        ("price_fraction.csv", [base(10, unit_price="4500.5")], SALES_H, "Fractional VND price"),
        ("currency_empty.csv", [base(11, currency="")], SALES_H, "Currency field present but empty"),
        ("currency_usd.csv", [base(12, currency="USD")], SALES_H, "USD not canonical VND"),
        ("currency_eur.csv", [base(13, currency="EUR")], SALES_H, "EUR not canonical VND"),
        ("id_too_long.csv", [base(14, order_id="Q" + "X" * 129)], SALES_H, "Order ID exceeds 128 characters"),
        ("name_too_long.csv", [base(15, product_name="T" * 256)], SALES_H, "Product name exceeds 255 characters"),
        (
            "metadata_date_mismatch.csv",
            [
                base(16),
                dict(
                    base(16),
                    product_id="DA22-P-0002",
                    product_name=generated["products"][1]["product_name"],
                    category=generated["products"][1]["category"],
                    order_date="2026-11-22",
                ),
            ],
            SALES_H,
            "One order two dates",
        ),
        (
            "metadata_channel_mismatch.csv",
            [
                base(17),
                dict(
                    base(17),
                    product_id="DA22-P-0002",
                    product_name=generated["products"][1]["product_name"],
                    category=generated["products"][1]["category"],
                    channel="Giao hàng",
                ),
            ],
            SALES_H,
            "One order two channels",
        ),
        (
            "metadata_currency_mismatch.csv",
            [
                base(18),
                dict(
                    base(18),
                    product_id="DA22-P-0002",
                    product_name=generated["products"][1]["product_name"],
                    category=generated["products"][1]["category"],
                    currency="USD",
                ),
            ],
            SALES_H,
            "One order two currencies",
        ),
        ("duplicate_order_product.csv", [base(19), base(19)], SALES_H, "Same order and SKU twice"),
        ("header_missing.csv", [base(20)], SALES_H[:-1], "Missing currency header"),
        ("header_duplicate.csv", [base(21)], SALES_H + ["quantity"], "Duplicated quantity header"),
        ("delimiter_semicolon.csv", [base(22)], SALES_H, "CSV is semicolon-delimited rather than comma"),
        ("nul_character.csv", [base(23, product_name="NUL\x00HERE")], SALES_H, "NUL control character"),
        ("tab_control_character.csv", [base(24, product_name="TAB\tHERE")], SALES_H, "Disallowed tab control character"),
        ("row_missing_column.csv", [[base(25)[k] for k in SALES_H[:-1]]], SALES_H, "Row has fewer fields than header"),
        ("row_extra_column.csv", [[base(26)[k] for k in SALES_H] + ["extra"]], SALES_H, "Row has extra field"),
        ("header_only.csv", [], SALES_H, "Header only with no data"),
        ("blank_file.csv", [], SALES_H, "File contains no bytes"),
        ("utf8_invalid.csv", [], SALES_H, "Invalid UTF-8 bytes"),
        ("sales_unknown_product.csv", [base(27, product_id="DA22-P-9999", product_name="Mặt hàng QA không có master")], SALES_H, "Unknown product foreign key; app behavior to discover"),
    ]
    for name, rr, hd, why in spec:
        if name == "header_missing.csv":
            rr = [[r[k] for k in hd] for r in rr]
        if name == "header_duplicate.csv":
            rr = [[r[k] for k in SALES_H] + [r["quantity"]] for r in rr]
        if name == "delimiter_semicolon.csv":
            payload = (";".join(SALES_H) + "\n" + ";".join(str(rr[0][k]) for k in SALES_H) + "\n").encode("utf-8-sig")
            add(name, rr, head=hd, reason=why, raw=payload)
            continue
        if name == "blank_file.csv":
            add(name, rr, head=hd, reason=why, raw=b"")
            continue
        if name == "utf8_invalid.csv":
            add(name, rr, head=hd, reason=why, raw=(",".join(SALES_H) + "\n").encode("utf-8") + b"bad,\xff,\xfe\n")
            continue
        behavior = (
            "Check import/preview handling and link resolution; do not assume rejection by Sales V1."
            if name == "sales_unknown_product.csv"
            else "Reject/flag intended invalid input without committing it."
        )
        if name == "header_only.csv":
            behavior = "Reject or classify as empty; do not change totals."
        add(name, rr, head=hd, behavior=behavior, reason=why, kind="LINK_CHECK" if name == "sales_unknown_product.csv" else "INVALID")

    status = [dict(base(40 + i), order_status=s) for i, s in enumerate(["cancelled", "canceled", "refund", "returned"])]
    add(
        "unsupported_order_status.csv",
        status,
        head=SALES_H + ["order_status"],
        reason="Sales V1 does not support cancellation/refund/return schema or signed quantities.",
        behavior="Do not import into canonical Sales V1 and do not count in revenue.",
        kind="UNSUPPORTED_SCHEMA",
    )

    inv0 = csv_read(root / "inventory_snapshot.csv", INV_H)[0]
    for name, rows, why in [
        ("inventory_negative.csv", [dict(inv0, quantity_on_hand="-1")], "Negative stock"),
        ("inventory_unknown_product.csv", [dict(inv0, product_id="DA22-P-9999")], "Unknown inventory product"),
        ("inventory_duplicate_key.csv", [inv0, inv0], "Duplicate snapshot product/location/date"),
        ("inventory_bad_date.csv", [dict(inv0, snapshot_date="2026/11/23")], "Malformed date"),
        ("inventory_stale_snapshot.csv", [dict(inv0, snapshot_date="2026-11-22")], "Older than a previously imported 2026-11-23 snapshot"),
    ]:
        add(
            name,
            rows,
            head=INV_H,
            reason=why,
            behavior="Check inventory import preview and enforce corresponding schema/snapshot policy.",
            prereq=["Import canonical products", "Import 2026-11-23 snapshot first"] if "stale" in name else ["Import canonical products"],
            kind="INVENTORY",
        )

    m = csv_read(root / "products_master.csv", PRODUCT_H)[0]
    add(
        "catalog_nullable_prices.csv",
        [dict(m, selling_price=""), dict(m, product_id="DA22-Q-CATALOG-002", cost_price="")],
        head=PRODUCT_H,
        behavior="Inspect actual nullable/warning policy; do not label INVALID merely because price or cost is absent.",
        reason="Potential nullable catalog fields",
        kind="CATALOG_WARNING",
    )

    window = []
    for i in range(10):
        d = dt.date(2026, 7, 1) + dt.timedelta(days=i)
        st = "MISSING" if 3 <= i <= 5 else "CLOSED" if 7 <= i <= 8 else "COMPLETE"
        window.append(
            {
                "date": iso(d),
                "coverage_status": st,
                "reason": "Unobserved ingestion gap: no zero inferred"
                if st == "MISSING"
                else "Simulated full closure: known zero sales"
                if st == "CLOSED"
                else "Observed fixture day",
                "source_scope": "QA_FIXTURE_NOT_CANONICAL",
            }
        )
    add(
        "observation_missing_vs_closed.csv",
        window,
        head=["date", "coverage_status", "reason", "source_scope"],
        behavior="Treat MISSING as unobserved, not zero; CLOSED as known zero only with independent closure evidence.",
        reason="Three unknown dates vs two documented closure dates",
        kind="CALENDAR",
    )

    bigrow = base(50)
    big_rows = [dict(bigrow, order_id=f"DA22-Q-LIMIT-{j:06d}") for j in range(10020)]
    add(
        "limit_over_10000_rows.csv",
        big_rows,
        reason="More than 10,000 data rows; must fail configured website row limit.",
        behavior="Refuse oversized file before import.",
        kind="SIZE_LIMIT",
    )

    large_rows = [
        dict(bigrow, order_id=f"DA22-Q-BIG-{j:06d}", product_name="Mô phỏng kích thước " + ("A" * 130))
        for j in range(14200)
    ]
    add(
        "limit_over_2mib.csv",
        large_rows,
        reason="File bytes exceed 2 MiB; separate byte-limit test.",
        behavior="Refuse oversized file before import.",
        kind="SIZE_LIMIT",
    )
    assert (qa / "limit_over_10000_rows.csv").stat().st_size < 2 * 1024 * 1024
    assert (qa / "limit_over_2mib.csv").stat().st_size > 2 * 1024 * 1024

    add(
        "path_traversal_safe_payload.csv",
        [base(51)],
        reason="Path traversal check via submitted_filename metadata only; physical file remains safe.",
        behavior="Sanitize/reject submitted filename, never write outside designated import folder.",
        kind="FILENAME",
        extras={"submitted_filename": "../../secret.csv"},
    )

    json_write(
        root / "qa_cases.json",
        {
            "data_classification": DATA_CLASS,
            "runtime_verification": "NOT_RUN",
            "warning": "These fixtures are not canonical imports; actual website HTTP codes/errors NOT VERIFIED.",
            "cases": cases,
        },
    )
    return cases


def make_expected_and_profile(root: Path, generated: dict) -> tuple[dict, dict]:
    """Independently parse the on-disk canonical CSVs, never trust in-memory forecast/target totals."""
    prod = csv_read(root / "products_master.csv", PRODUCT_H)
    inv = csv_read(root / "inventory_snapshot.csv", INV_H)
    imp = json.loads((root / "import_order.json").read_text(encoding="utf-8"))
    sales: list[dict[str, str]] = []
    partdata: list[dict] = []
    for ix, p in enumerate(imp["sales_parts"], start=1):
        fp = root / p["file"]
        s = csv_read(fp, SALES_H)
        ps = {
            "import_position": ix,
            "file": p["file"],
            "sales_line_count": len(s),
            "distinct_order_count": len({r["order_id"] for r in s}),
            "quantity_sold": sum(int(r["quantity"]) for r in s),
            "revenue_vnd": sum(int(r["quantity"]) * int(r["unit_price"]) for r in s),
            "first_date": min(r["order_date"] for r in s),
            "last_date": max(r["order_date"] for r in s),
            "sha256": sha(fp),
            "size_bytes": fp.stat().st_size,
        }
        partdata.append(ps)
        sales.extend(s)

    gdate = collections.defaultdict(lambda: dict(revenue=0, quantity_sold=0, orders=set(), lines=0))

    def group_records(keyfun) -> dict:
        a = collections.defaultdict(lambda: dict(revenue_vnd=0, quantity_sold=0, orders=set(), sales_lines=0))
        for r in sales:
            d = a[keyfun(r)]
            d["revenue_vnd"] += int(r["quantity"]) * int(r["unit_price"])
            d["quantity_sold"] += int(r["quantity"])
            d["orders"].add(r["order_id"])
            d["sales_lines"] += 1
        return {
            key: {
                "revenue_vnd": v["revenue_vnd"],
                "quantity_sold": v["quantity_sold"],
                "distinct_orders": len(v["orders"]),
                "sales_lines": v["sales_lines"],
            }
            for key, v in sorted(a.items())
        }

    for r in sales:
        g = gdate[r["order_date"]]
        g["revenue"] += int(r["quantity"]) * int(r["unit_price"])
        g["quantity_sold"] += int(r["quantity"])
        g["orders"].add(r["order_id"])
        g["lines"] += 1

    bydate = {
        day: {
            "revenue_vnd": v["revenue"],
            "distinct_orders": len(v["orders"]),
            "quantity_sold": v["quantity_sold"],
            "sales_lines": v["lines"],
        }
        for day, v in sorted(gdate.items())
    }

    months_raw = group_records(lambda r: r["order_date"][:7])
    days_by_month = collections.Counter(d[:7] for d in bydate)
    months: dict[str, dict] = {}
    for ym, mv in months_raw.items():
        y_i, m_i = (int(x) for x in ym.split("-"))
        cal_days = calmod.monthrange(y_i, m_i)[1]
        obs_days = days_by_month[ym]
        months[ym] = {
            **mv,
            "observed_days": obs_days,
            "calendar_days": cal_days,
            "coverage_ratio": round(obs_days / cal_days, 4),
            "is_complete": obs_days == cal_days,
        }

    channels = group_records(lambda r: r["channel"])
    cats = group_records(lambda r: r["category"])
    skus = group_records(lambda r: r["product_id"])

    bysite = collections.Counter()
    byprod = collections.Counter()
    counts = {
        "zero_at_site": 0,
        "below_site_reorder": 0,
        "normal_at_site": 0,
        "high_at_site": 0,
        "chain_zero_products": 0,
        "below_chain_reorder_products": 0,
        "normal_chain_products": 0,
        "high_chain_products": 0,
        "at_least_one_site_zero_other_site_positive_products": 0,
    }
    for r in inv:
        q = int(r["quantity_on_hand"])
        threshold = int(r["reorder_level"])
        bysite[r["location"]] += q
        byprod[r["product_id"]] += q
        if q == 0:
            counts["zero_at_site"] += 1
        elif q < threshold:
            counts["below_site_reorder"] += 1
        elif q >= 2 * max(1, threshold):
            counts["high_at_site"] += 1
        else:
            counts["normal_at_site"] += 1

    byprod_reorder = {r["product_id"]: int(r["reorder_point"]) for r in prod}
    for pid, q in byprod.items():
        if q == 0:
            counts["chain_zero_products"] += 1
        elif q < byprod_reorder[pid]:
            counts["below_chain_reorder_products"] += 1
        elif q >= 2 * max(1, byprod_reorder[pid]):
            counts["high_chain_products"] += 1
        else:
            counts["normal_chain_products"] += 1
        vals = [int(v["quantity_on_hand"]) for v in inv if v["product_id"] == pid]
        if 0 in vals and max(vals) > 0:
            counts["at_least_one_site_zero_other_site_positive_products"] += 1

    orders = {r["order_id"] for r in sales}
    amount = sum(int(r["quantity"]) * int(r["unit_price"]) for r in sales)
    _reference = csv_read(root / "research" / "daily_revenue_reference.csv", ["date", "revenue", "order_count", "quantity_sold", "coverage_status"])
    calendar = csv_read(root / "research" / "observation_calendar.csv", ["date", "coverage_status", "reason", "source_scope"])
    qa = json.loads((root / "qa_cases.json").read_text(encoding="utf-8"))
    scen = json.loads((root / "scenarios" / "inventory_alerts" / "scenario_manifest.json").read_text(encoding="utf-8"))

    expected = {
        "data_classification": DATA_CLASS,
        "version": VERSION,
        "parent_version": PARENT_VERSION,
        "parent_zip_sha256": PARENT_ZIP_SHA256,
        "calculation_source": "CSV files reread from disk (not generator target figures)",
        "version_date": VERSION_DATE,
        "period_start": iso(D0),
        "period_end": iso(D1),
        "sales_parts": partdata,
        "whole_period": {
            "sales_lines": len(sales),
            "distinct_orders": len(orders),
            "quantity_sold": sum(int(r["quantity"]) for r in sales),
            "revenue_vnd": amount,
            "first_date": min(bydate),
            "last_date": max(bydate),
        },
        "aggregations": {
            "by_day": bydate,
            "by_month": months,
            "by_channel": channels,
            "by_category": cats,
            "by_product": skus,
        },
        "observation": {
            "calendar_days": len(calendar),
            "observed_complete_days": sum(r["coverage_status"] == "COMPLETE" for r in calendar),
            "missing_days": sum(r["coverage_status"] == "MISSING" for r in calendar),
            "days_with_actual_orders": len(bydate),
        },
        "catalog": {
            "products": len(prod),
            "active": sum(r["is_active"] == "true" for r in prod),
            "inactive": sum(r["is_active"] == "false" for r in prod),
        },
        "inventory": {
            "snapshot_rows": len(inv),
            "snapshot_date": iso(D1),
            "total_units": sum(bysite.values()),
            "units_by_location": dict(sorted(bysite.items())),
            "units_by_product": dict(sorted(byprod.items())),
            "stock_status_counts": counts,
            "reorder_rule": "sum(location reorder_level)=master reorder_point",
        },
        "isolated_scenarios": {
            "inventory_alerts_manifest": "scenarios/inventory_alerts/scenario_manifest.json",
            "case_count": len(scen["cases"]),
        },
        "qa_expectations": {
            "case_count": len(qa["cases"]),
            "by_type": dict(sorted(collections.Counter(c["fixture_type"] for c in qa["cases"]).items())),
            "duplicate_full_orders": 30,
            "conflicting_existing_orders": 20,
            "mixed_conflict_atomic_new_orders": 2,
            "zero_unit_price_valid_if_site_accepts": True,
            "runtime_verification": "NOT_RUN",
            "note": "Website import/HTTP behavior cannot be verified without website source/runtime.",
        },
    }
    json_write(root / "expected_results.json", expected)

    ord_date = collections.Counter(
        r["order_date"]
        for r in csv_read(root / "research" / "order_locations.csv", ["order_id", "order_date", "channel", "fulfillment_location"])
    )
    basket = collections.Counter(r["order_id"] for r in sales)
    prices = [int(r["unit_price"]) for r in sales]
    revenues = [v["revenue_vnd"] for v in bydate.values()]
    per_day = [ord_date[iso(ds(i))] for i in range(DAYS)]
    lines_per_order = collections.Counter(basket.values())
    q_by_line = [int(r["quantity"]) for r in sales]
    qty_by_cat = {k: v["quantity_sold"] for k, v in cats.items()}
    top10 = sorted(skus.items(), key=lambda x: -x[1]["revenue_vnd"])[:10]
    total_revenue = amount
    daily_by_weekday = collections.defaultdict(list)
    for d, v in bydate.items():
        daily_by_weekday[date(d).strftime("%A")].append(v["revenue_vnd"])

    slow_surplus = []
    recent_scarce = []
    for p in prod:
        pid = p["product_id"]
        q = byprod[pid]
        sale_last_30 = sum(int(r["quantity"]) for r in sales if r["product_id"] == pid and r["order_date"] >= "2026-10-25")
        if sale_last_30 == 0 and q > int(p["reorder_point"]):
            slow_surplus.append(pid)
        if sale_last_30 > 0 and q < int(p["reorder_point"]):
            recent_scarce.append(pid)

    # Complete-month-only MoM revenue growth (never compare partial 7/30 or 23/30 months against full months)
    sorted_months = sorted(months.items())
    monthly_growth: list[float] = []
    excluded_partial_months = [ym for ym, mv in sorted_months if not mv["is_complete"]]
    for i in range(1, len(sorted_months)):
        prev_ym, prev_m = sorted_months[i - 1]
        _curr_ym, curr_m = sorted_months[i]
        if prev_m["is_complete"] and curr_m["is_complete"] and prev_m["revenue_vnd"] > 0:
            monthly_growth.append(round((curr_m["revenue_vnd"] / prev_m["revenue_vnd"] - 1) * 100, 3))

    daily_lost = [
        int(r["unmet_qty"])
        for r in csv_read(
            root / "research" / "unmet_demand.csv",
            ["date", "attempt_id", "product_id", "location", "requested_qty", "fulfilled_qty", "unmet_qty", "research_only_not_observed"],
        )
    ]

    profile = {
        "data_classification": DATA_CLASS,
        "version": VERSION,
        "parent_version": PARENT_VERSION,
        "calculated_from": "Persisted CSVs (non-leaking research labels excluded from forecast features)",
        "observed_daily_orders": stats(per_day),
        "days_outside_target_35_to_80": sum(not 35 <= n <= 80 for n in per_day),
        "daily_revenue_vnd": stats(revenues),
        "unit_price_vnd": stats(prices),
        "quantity_per_sales_line": stats(q_by_line),
        "distinct_products_per_order": stats(list(basket.values())),
        "basket_size_histogram": dict(sorted(lines_per_order.items())),
        "weekday_revenue_mean_vnd": {k: int(round(statistics.mean(v))) for k, v in sorted(daily_by_weekday.items())},
        "monthly_revenue_vnd": {k: v["revenue_vnd"] for k, v in sorted_months},
        "monthly_coverage": {
            k: {
                "observed_days": v["observed_days"],
                "calendar_days": v["calendar_days"],
                "coverage_ratio": v["coverage_ratio"],
                "is_complete": v["is_complete"],
                "revenue_vnd": v["revenue_vnd"],
            }
            for k, v in sorted_months
        },
        "month_over_month_revenue_growth_percent": stats(monthly_growth),
        "month_over_month_complete_pair_count": len(monthly_growth),
        "month_over_month_excluded_partial_months": excluded_partial_months,
        "month_over_month_policy": "Only consecutive months with is_complete=true (100% calendar coverage) are compared; raw partial monthly revenue is preserved without extrapolation.",
        "first_30_days_revenue_vnd": sum(bydate[iso(ds(i))]["revenue_vnd"] for i in range(30)),
        "last_30_days_revenue_vnd": sum(bydate[iso(ds(i))]["revenue_vnd"] for i in range(DAYS - 30, DAYS)),
        "category_quantity_sold": qty_by_cat,
        "top_10_sku_revenue_share_percent": round(100 * sum(v["revenue_vnd"] for _, v in top10) / total_revenue, 3),
        "top_10_sku_ids": [k for k, _v in top10],
        "stockout_unmet_units_research_only": sum(daily_lost),
        "stockout_events_research_only": len(daily_lost),
        "stockout_unmet_units_per_event": stats(daily_lost),
        "stock_status_counts": counts,
        "stock_total_by_location": dict(sorted(bysite.items())),
        "inventory_units_per_product": stats(list(byprod.values())),
        "recent_sales_but_below_chain_reorder_count": len(recent_scarce),
        "recent_sales_but_below_chain_reorder_ids": recent_scarce,
        "zero_sales_last_30_days_and_high_inventory_count": len(slow_surplus),
        "zero_sales_last_30_days_and_high_inventory_ids": slow_surplus,
        "isolated_inventory_alert_scenarios": "scenarios/inventory_alerts/scenario_manifest.json",
        "simulated_abnormal_events": EVENTS,
        "limitations": "All numbers and per-SKU prices describe synthetic simulation samples; no proof of market representativeness, forecast accuracy or real-world profitability.",
    }
    json_write(root / "dataset_profile.json", profile)
    return expected, profile


def validate_canonical(root: Path, expected: dict, generated: dict) -> list[dict]:
    checks: list[dict] = []

    def ok(code: str, desc: str, details: str = "") -> None:
        checks.append({"check_id": code, "status": "PASS", "description": desc, "details": details})

    master = csv_read(root / "products_master.csv", PRODUCT_H)
    inv = csv_read(root / "inventory_snapshot.csv", INV_H)
    imp = json.loads((root / "import_order.json").read_text(encoding="utf-8"))
    assert len(master) == 120 and len(inv) == 360
    pm = {r["product_id"]: r for r in master}
    pm_by_name = {r["product_name"]: r for r in master}
    assert len(pm) == 120 and len(pm_by_name) == 120
    assert all(r["currency"] == "VND" and r["is_active"] in ("true", "false") and int(r["initial_stock"]) == 0 for r in master)
    assert sum(r["is_active"] == "false" for r in master) == 6
    assert all(int(r["selling_price"]) > 0 and 0 < int(r["cost_price"]) <= int(r["selling_price"]) for r in master)
    assert len({(r["snapshot_date"], r["product_id"], r["location"]) for r in inv}) == 360
    assert all(
        r["snapshot_date"] == iso(D1)
        and r["location"] in LOC
        and r["product_id"] in pm
        and int(r["quantity_on_hand"]) >= 0
        and int(r["reorder_level"]) >= 0
        and r["currency"] == "VND"
        and r["unit"] == pm[r["product_id"]]["unit"]
        for r in inv
    )
    assert all(int(pm[pid]["reorder_point"]) == sum(int(x["reorder_level"]) for x in inv if x["product_id"] == pid) for pid in pm)
    ok("CANONICAL_MASTER_INVENTORY", "120 master SKUs, exact header, 360 end-date inventory records, reorder and FK consistency")

    # Pack-size & tier price consistency across master & entire price history
    prices_by_pid = collections.defaultdict(list)
    for r in csv_read(root / "research" / "price_history.csv"):
        prices_by_pid[r["product_id"]].append((r["effective_from"], r["effective_to"], int(r["list_price_vnd"])))

    for small_name, large_name, ratio, _ in PACK_SIZE_PAIRS:
        sp = int(pm_by_name[small_name]["selling_price"])
        lp = int(pm_by_name[large_name]["selling_price"])
        assert lp > sp and (lp / ratio) < sp, (small_name, sp, large_name, lp)
        s_hist = prices_by_pid[pm_by_name[small_name]["product_id"]]
        l_hist = prices_by_pid[pm_by_name[large_name]["product_id"]]
        assert len(s_hist) == len(l_hist)
        for (_sf, _st, s_val), (_lf, _lt, l_val) in zip(s_hist, l_hist):
            assert l_val > s_val and (l_val / ratio) < s_val, (small_name, s_val, large_name, l_val)
    for low_name, high_name in TIER_ORDER_PAIRS:
        assert int(pm_by_name[high_name]["selling_price"]) > int(pm_by_name[low_name]["selling_price"])
    ok("PACK_SIZE_AND_TIER_PRICING", "Per-SKU anchor pricing preserves pack-size bulk discount and tier order across snapshot and history")

    lifecycle = {r["product_id"]: r for r in csv_read(root / "research" / "product_lifecycle.csv")}
    promos = collections.defaultdict(list)
    for r in csv_read(root / "research" / "promotions.csv"):
        promos[r["product_id"]].append(r)

    sale_rows = []
    all_orders = set()
    ordered_orders = []
    for part in imp["sales_parts"]:
        filename = part["file"]
        path = root / filename
        data = csv_read(path, SALES_H)
        assert path.read_bytes().startswith(b"\xef\xbb\xbf")
        assert path.stat().st_size < 1024 * 1024 and len(data) <= 5000
        ids = {r["order_id"] for r in data}
        assert not ids & all_orders
        assert len(ids) == part["order_count"] and len(data) == part["sales_line_count"]
        assert data == sorted(data, key=lambda r: (r["order_date"], r["order_id"], r["product_id"]))
        for rid in sorted(ids):
            assert rid not in all_orders
            ordered_orders.append(rid)
        all_orders.update(ids)
        sale_rows += data
    assert ordered_orders == sorted(ordered_orders)
    assert imp["import_sequence"] == ["products_master.csv", "inventory_snapshot.csv"] + [p["file"] for p in imp["sales_parts"]]
    ok("FILE_LIMITS_ORDER_PARTITION", "All parts UTF-8 BOM, under 1MiB and <=5000 rows, whole orders, ordered, no cross-part duplicates", f'{len(imp["sales_parts"])} sales files')

    assert all((root / f).read_bytes().startswith(b"\xef\xbb\xbf") for f in ["products_master.csv", "inventory_snapshot.csv"])
    raw_ids = re.compile(r"^[A-Za-z0-9-]{1,128}$")
    orderids = re.compile(r"^DA22-O-\d{8}-\d{6}$")
    pid_fmt = re.compile(r"^DA22-P-\d{4}$")
    assert all(pid_fmt.fullmatch(pid) for pid in pm)
    for p in master:
        assert all(len(p[c]) <= n for c, n in [("product_name", 255), ("category", 120), ("unit", 32)])

    seen_order = collections.defaultdict(list)
    price_diffs = 0
    day_group = collections.defaultdict(lambda: dict(q=0, rev=0, orders=set()))
    for r in sale_rows:
        assert r["product_id"] in pm and r["currency"] == "VND" and orderids.fullmatch(r["order_id"]) and raw_ids.fullmatch(r["product_id"])
        assert iso(D0) <= r["order_date"] <= iso(D1)
        assert r["order_id"].split("-")[2] == r["order_date"].replace("-", "")
        assert r["product_name"] == pm[r["product_id"]]["product_name"] and r["category"] == pm[r["product_id"]]["category"]
        assert r["channel"] in CHANNEL and all(len(r[k]) <= 120 for k in ["channel", "category"])
        assert re.fullmatch(r"\d+", r["quantity"]) and re.fullmatch(r"\d+", r["unit_price"])
        q = int(r["quantity"])
        v = int(r["unit_price"])
        assert q > 0 and v > 0
        life = lifecycle[r["product_id"]]
        assert life["launch_date"] <= r["order_date"] and (not life["discontinue_date"] or r["order_date"] < life["discontinue_date"])
        applicable = [x[2] for x in prices_by_pid[r["product_id"]] if x[0] <= r["order_date"] <= x[1]]
        assert len(applicable) == 1
        discount = sum(int(p["discount_percent"]) for p in promos[r["product_id"]] if p["start_date"] <= r["order_date"] <= p["end_date"])
        assert v == round100(applicable[0] * (100 - min(30, discount)) / 100), (r, applicable, discount)
        if v != int(pm[r["product_id"]]["selling_price"]):
            price_diffs += 1
        seen_order[r["order_id"]].append(r)
        g = day_group[r["order_date"]]
        g["q"] += q
        g["rev"] += q * v
        g["orders"].add(r["order_id"])

    assert len(seen_order) == len(all_orders) and len(day_group) == 730
    for _order, rr in seen_order.items():
        assert len({r["product_id"] for r in rr}) == len(rr)
        assert len({(r["order_date"], r["channel"], r["currency"]) for r in rr}) == 1
    assert not any(
        b"\x00" in (root / x).read_bytes()
        for x in ["products_master.csv", "inventory_snapshot.csv"] + [p["file"] for p in imp["sales_parts"]]
    )
    ok("SALES_SCHEMA_PRICE_LIFECYCLE", "Valid IDs, money integer, same-order metadata, launch/discontinue boundaries, price history and promotions", f"{price_diffs} lines differ from end-period list price")

    daily = csv_read(root / "research" / "daily_revenue_reference.csv")
    calendar = csv_read(root / "research" / "observation_calendar.csv")
    assert len(daily) == len(calendar) == 730
    for i in range(DAYS):
        d = iso(ds(i))
        g = day_group[d]
        ref = daily[i]
        assert ref["date"] == d and ref["coverage_status"] == "COMPLETE"
        assert int(ref["revenue"]) == g["rev"] and int(ref["quantity_sold"]) == g["q"] and int(ref["order_count"]) == len(g["orders"])
        assert calendar[i]["date"] == d and calendar[i]["coverage_status"] == "COMPLETE"
    amount = sum(g["rev"] for g in day_group.values())
    assert amount == expected["whole_period"]["revenue_vnd"]
    assert len(seen_order) == expected["whole_period"]["distinct_orders"]
    assert len(sale_rows) == expected["whole_period"]["sales_lines"]
    for dimension in ("by_month", "by_channel", "by_category", "by_product"):
        assert sum(v["revenue_vnd"] for v in expected["aggregations"][dimension].values()) == amount
    assert sum(x["revenue_vnd"] for x in expected["sales_parts"]) == amount
    ok("REVENUE_REFERENCE", "730/730 observed days, exact quantity*net price matches day/month/channel/category/SKU/parts reference", f"revenue={amount} VND")

    # Verify monthly coverage metadata & MoM partial exclusion
    by_month = expected["aggregations"]["by_month"]
    assert by_month["2024-11"]["observed_days"] == 7 and by_month["2024-11"]["is_complete"] is False
    assert by_month["2026-11"]["observed_days"] == 23 and by_month["2026-11"]["is_complete"] is False
    assert sum(1 for v in by_month.values() if v["is_complete"]) == 23
    ok("MONTHLY_COVERAGE_MOM_POLICY", "Partial boundary months 2024-11 (7/30) and 2026-11 (23/30) flagged incomplete and excluded from standard MoM growth")

    opening = csv_read(root / "research" / "opening_inventory.csv")
    rec = {(r["product_id"], r["location"]): int(r["quantity_on_hand"]) for r in opening}
    assert len(rec) == 360 and all(q >= 0 for q in rec.values())
    ledger = csv_read(root / "research" / "inventory_movements.csv", MOV_H)
    sales_loc = csv_read(root / "research" / "order_locations.csv", ["order_id", "order_date", "channel", "fulfillment_location"])
    sites = {x["order_id"]: x for x in sales_loc}
    assert len(sites) == len(sales_loc) == len(seen_order)
    for order, rows in seen_order.items():
        l = sites[order]
        assert rows[0]["order_date"] == l["order_date"] and rows[0]["channel"] == l["channel"]
        if l["channel"] == "Tại cửa hàng":
            assert l["fulfillment_location"] in LOC[1:]
    sale_loc_expected = collections.Counter()
    for r in sale_rows:
        sale_loc_expected[(r["order_date"], r["product_id"], sites[r["order_id"]]["fulfillment_location"])] += int(r["quantity"])
    sale_loc_actual = collections.Counter()
    pairs = collections.defaultdict(list)
    lastday = ""
    types = {"RECEIPT", "TRANSFER_IN", "TRANSFER_OUT", "SALE", "WRITE_OFF"}
    for i, m in enumerate(ledger):
        d = m["movement_date"]
        pid = m["product_id"]
        location = m["location"]
        kind = m["movement_type"]
        q = int(m["quantity"])
        assert m["movement_id"] == f"DA22-M-{i+1:08d}"
        assert d >= lastday and iso(D0) <= d <= iso(D1) and pid in pm and location in LOC and kind in types and q > 0
        lastday = d
        if kind in ("SALE", "TRANSFER_OUT", "WRITE_OFF"):
            assert rec[(pid, location)] >= q, ("ledger intermediate negative", i, m, rec[(pid, location)])
            rec[(pid, location)] -= q
        else:
            rec[(pid, location)] += q
        if kind == "SALE":
            sale_loc_actual[(d, pid, location)] += q
        if kind.startswith("TRANSFER_"):
            assert m["paired_movement_id"] and m["reference_id"] == m["paired_movement_id"]
            pairs[m["paired_movement_id"]].append(m)
    assert rec == {(r["product_id"], r["location"]): int(r["quantity_on_hand"]) for r in inv}
    assert sale_loc_actual == sale_loc_expected
    for _pair, rr in pairs.items():
        assert len(rr) == 2 and {x["movement_type"] for x in rr} == {"TRANSFER_OUT", "TRANSFER_IN"}
        assert rr[0]["product_id"] == rr[1]["product_id"] and rr[0]["quantity"] == rr[1]["quantity"] and rr[0]["location"] != rr[1]["location"]
    assert sum(int(x["quantity"]) for x in ledger if x["movement_type"] == "TRANSFER_OUT") == sum(
        int(x["quantity"]) for x in ledger if x["movement_type"] == "TRANSFER_IN"
    )
    ok("FULL_LEDGER_REPLAY", "Stepwise no-negative stock, paired transfers balanced, SALE matches location order assignments, end snapshot exactly equals opening + movements", f"{len(ledger)} movements and {len(pairs)} transfer pairs")

    # Verify isolated inventory alert scenarios ledger & snapshot consistency
    scen_dir = root / "scenarios" / "inventory_alerts"
    scen_open = {(r["product_id"], r["location"]): int(r["quantity_on_hand"]) for r in csv_read(scen_dir / "opening_inventory.csv")}
    scen_inv = {(r["product_id"], r["location"]): int(r["quantity_on_hand"]) for r in csv_read(scen_dir / "inventory_snapshot.csv", INV_H)}
    scen_mov = csv_read(scen_dir / "inventory_movements.csv", MOV_H)
    for m in scen_mov:
        q = int(m["quantity"])
        key = (m["product_id"], m["location"])
        if m["movement_type"] in ("SALE", "TRANSFER_OUT", "WRITE_OFF"):
            assert scen_open[key] >= q
            scen_open[key] -= q
        else:
            scen_open[key] += q
    assert scen_open == scen_inv
    scen_prod = {r["product_id"]: r for r in csv_read(scen_dir / "products_master.csv", PRODUCT_H)}
    assert scen_prod["SCEN-INV-001"]["is_active"] == "true" and sum(scen_inv[("SCEN-INV-001", loc)] for loc in LOC) == 0
    assert sum(scen_inv[("SCEN-INV-002", loc)] for loc in LOC) == 80
    assert scen_inv[("SCEN-INV-003", LOC[1])] == 0 and sum(scen_inv[("SCEN-INV-003", loc)] for loc in LOC) == 28
    assert scen_prod["SCEN-INV-004"]["reorder_point"] == ""
    ok("ISOLATED_INVENTORY_SCENARIOS", "Isolated scenario ledger replays exactly to end snapshot covering active chain-zero, slow-high, site-zero, missing-threshold, and healthy control")

    qa = json.loads((root / "qa_cases.json").read_text(encoding="utf-8"))["cases"]
    dup = csv_read(root / "qa_fixtures" / "sales_duplicate.csv", SALES_H)
    dups = collections.defaultdict(list)
    for r in dup:
        dups[r["order_id"]].append(r)
    assert len(dups) == 30 and all(v == seen_order[k] for k, v in dups.items())
    conflict = csv_read(root / "qa_fixtures" / "sales_conflict.csv", SALES_H)
    confs = collections.defaultdict(list)
    for r in conflict:
        confs[r["order_id"]].append(r)
    assert len(confs) == 20 and all(k in seen_order and v != seen_order[k] for k, v in confs.items())
    assert all(len({(r["order_date"], r["channel"], r["currency"]) for r in v}) == 1 for v in confs.values())
    assert len({r["order_id"] for r in csv_read(root / "qa_fixtures" / "mixed_conflict_atomic.csv", SALES_H)}) == 3
    assert int(csv_read(root / "qa_fixtures" / "zero_price_promotion.csv", SALES_H)[0]["unit_price"]) == 0
    assert (root / "qa_fixtures" / "limit_over_2mib.csv").stat().st_size > 2 * 1024 * 1024
    assert len(csv_read(root / "qa_fixtures" / "limit_over_10000_rows.csv", SALES_H)) > 10000
    assert len(qa) >= 35 and all(x["runtime_verification"] == "NOT_RUN" for x in qa)
    assert any(x.get("submitted_filename") == "../../secret.csv" and Path(x["filename"]).name != "../../secret.csv" for x in qa)
    assert (root / "qa_fixtures" / "blank_file.csv").stat().st_size == 0
    assert b"\xff" in (root / "qa_fixtures" / "utf8_invalid.csv").read_bytes()
    assert b"\x00" in (root / "qa_fixtures" / "nul_character.csv").read_bytes()
    assert b"\t" in (root / "qa_fixtures" / "tab_control_character.csv").read_bytes()
    assert csv_read(root / "qa_fixtures" / "inventory_negative.csv", INV_H)[0]["quantity_on_hand"] == "-1"
    assert len(csv_read(root / "qa_fixtures" / "inventory_duplicate_key.csv", INV_H)) == 2
    assert len(csv_read(root / "qa_fixtures" / "header_only.csv", SALES_H)) == 0
    assert len({r["coverage_status"] for r in csv_read(root / "qa_fixtures" / "observation_missing_vs_closed.csv")}) == 3

    for name, col, val in [
        ("missing_required_fields.csv", "quantity", ""),
        ("invalid_date_format.csv", "order_date", "23/11/2026"),
        ("date_before_2000.csv", "order_date", "1999-12-31"),
        ("quantity_zero.csv", "quantity", "0"),
        ("quantity_negative.csv", "quantity", "-2"),
        ("quantity_fraction.csv", "quantity", "1.5"),
        ("price_negative.csv", "unit_price", "-100"),
        ("price_nan.csv", "unit_price", "NaN"),
        ("price_infinity.csv", "unit_price", "Infinity"),
        ("price_fraction.csv", "unit_price", "4500.5"),
        ("currency_empty.csv", "currency", ""),
        ("currency_usd.csv", "currency", "USD"),
        ("currency_eur.csv", "currency", "EUR"),
    ]:
        assert csv_read(root / "qa_fixtures" / name, SALES_H)[0][col] == val, name
    assert len(csv_read(root / "qa_fixtures" / "id_too_long.csv", SALES_H)[0]["order_id"]) > 128
    assert len(csv_read(root / "qa_fixtures" / "name_too_long.csv", SALES_H)[0]["product_name"]) > 255
    for name, key in [
        ("metadata_date_mismatch.csv", "order_date"),
        ("metadata_channel_mismatch.csv", "channel"),
        ("metadata_currency_mismatch.csv", "currency"),
    ]:
        rows = csv_read(root / "qa_fixtures" / name, SALES_H)
        assert len({r["order_id"] for r in rows}) == 1 and len({r[key] for r in rows}) == 2, name
    rr = csv_read(root / "qa_fixtures" / "duplicate_order_product.csv", SALES_H)
    assert len(rr) == 2 and rr[0]["order_id"] == rr[1]["order_id"] and rr[0]["product_id"] == rr[1]["product_id"]
    try:
        csv_read(root / "qa_fixtures" / "header_missing.csv", SALES_H)
        raise AssertionError("Missing header not detected")
    except AssertionError as e:
        if str(e) == "Missing header not detected":
            raise
    try:
        csv_read(root / "qa_fixtures" / "header_duplicate.csv")
        raise AssertionError("Duplicate header not detected")
    except AssertionError as e:
        if str(e) == "Duplicate header not detected":
            raise
    assert (root / "qa_fixtures" / "delimiter_semicolon.csv").read_bytes().count(b";") >= 8
    for badrow in ["row_missing_column.csv", "row_extra_column.csv"]:
        try:
            csv_read(root / "qa_fixtures" / badrow, SALES_H)
            raise AssertionError("Expected malformed column count not detected: " + badrow)
        except AssertionError as e:
            if str(e).startswith("Expected malformed"):
                raise
    for name in ["utf8_invalid.csv", "blank_file.csv"]:
        try:
            csv_read(root / "qa_fixtures" / name, SALES_H)
            raise AssertionError("Expected invalid encoding/empty not detected: " + name)
        except (UnicodeDecodeError, AssertionError) as e:
            if str(e).startswith("Expected invalid"):
                raise
    ext = csv_read(root / "qa_fixtures" / "unsupported_order_status.csv")
    assert "order_status" in ext[0] and {r["order_status"] for r in ext} == {"cancelled", "canceled", "refund", "returned"}
    assert csv_read(root / "qa_fixtures" / "sales_unknown_product.csv", SALES_H)[0]["product_id"] not in pm
    assert csv_read(root / "qa_fixtures" / "inventory_unknown_product.csv", INV_H)[0]["product_id"] not in pm
    assert csv_read(root / "qa_fixtures" / "inventory_bad_date.csv", INV_H)[0]["snapshot_date"] == "2026/11/23"
    assert csv_read(root / "qa_fixtures" / "inventory_stale_snapshot.csv", INV_H)[0]["snapshot_date"] < iso(D1)
    assert any(row["selling_price"] == "" for row in csv_read(root / "qa_fixtures" / "catalog_nullable_prices.csv", PRODUCT_H))
    assert any(row["cost_price"] == "" for row in csv_read(root / "qa_fixtures" / "catalog_nullable_prices.csv", PRODUCT_H))
    assert len({x["filename"] for x in qa}) == len(qa)
    ok("QA_FIXTURE_CAUSE_ASSERTIONS", "Per-file assertions verify deliberate source defect of all 45 independent QA cases, preserving invalid bytes")
    ok("QA_FIXTURE_DESIGN", "Duplicate fidelity, 20 true conflicts, atomicity, zero price and independently malformed bytes/limits/calendar verified", f"{len(qa)} QA files; no website runtime exercised")

    for path in [root / "products_master.csv", root / "inventory_snapshot.csv"] + [root / x["file"] for x in imp["sales_parts"]]:
        data = path.read_bytes()
        assert b"@" not in data and b"\x00" not in data
    assert all(
        x["data_classification"] == DATA_CLASS
        for x in [
            json.loads((root / "generation_config.json").read_text(encoding="utf-8")),
            json.loads((root / "expected_results.json").read_text(encoding="utf-8")),
        ]
    )
    assert not any(k in SALES_H + PRODUCT_H + INV_H for k in ["email", "phone", "password", "token", "api_key", "customer_name"])
    ok("PRIVACY_CLASSIFICATION", "Main canonical schema contains no PII/secret fields, basic bytes/field screening, DEMO classification", "Limited structural check: does not mathematically prove absence of any imaginable sensitive content")
    return checks


def write_documentation(root: Path, expected: dict, profile: dict) -> None:
    root.joinpath("business_assumptions.md").write_text(
        f"""# Giả định nghiệp vụ — DATA-GEN-22 v2.1 ({VERSION})

**Classification: {DATA_CLASS}.** Một chuỗi bán lẻ giả định, không phải dữ liệu doanh nghiệp, không phải khảo sát thống kê Việt Nam, không có nguồn cung cấp đã chứng nhận. Mốc cố định: {VERSION_DATE}; giai đoạn {D0} đến {D1}; 730 ngày đầy đủ. Nguồn gốc kế thừa từ bản v2 (`parent_zip_sha256={PARENT_ZIP_SHA256}`).

## Các hiệu chỉnh ở phiên bản v2.1

1. **Giá gắn theo từng sản phẩm và quy cách:** Mỗi mặt hàng có khoảng giá neo mô phỏng riêng (`SKU_ANCHOR_RANGES`) và ràng buộc nhất quán cho cùng dòng sản phẩm khác quy cách (ví dụ nước 500ml < 1.5l, sữa 180ml < 1l, gạo 1kg < 5kg, mì gói < lốc 5 gói kèm chiết khấu theo đơn vị đo). **Lưu ý:** đây là giả định mô phỏng nội bộ để dữ liệu hợp lý về mặt nội tại, **không** phải kết quả khảo sát giá thị trường.
2. **Kiểm soát so tháng thiếu ngày:** Hai tháng biên `2024-11` (7/30 ngày) và `2026-11` (23/30 ngày) giữ nguyên doanh thu quan sát thực (không ngoại suy/bù ngày ngoài phạm vi) nhưng được gắn `is_complete=false` trong `monthly_coverage` và loại khỏi thống kê tăng trưởng MoM chuẩn.
3. **Kịch bản tồn kho cô lập:** Thư mục `scenarios/inventory_alerts/` chứa bộ dữ liệu kịch bản riêng có đối chiếu ledger để kiểm thử cảnh báo: active hết hàng có bán gần đây, bán chậm tồn cao, một điểm hết hàng nhưng toàn chuỗi còn, thiếu ngưỡng tối thiểu và đối chứng ổn định. **Không** gộp vào bộ chính.

## Đơn vị, phạm vi, doanh thu

- Hai điểm bán **Cửa hàng An Bình**, **Cửa hàng Bình Minh**, và **Kho trung tâm** đều là tên hư cấu; 120 SKU, 10 nhóm, đơn vị nguyên.
- **Doanh thu = SUM(quantity × unit_price)** bằng số nguyên VND. Không hạch toán riêng VAT, tiền vận chuyển, hoàn trả, hủy đơn.
- Tồn cuối là snapshot **{D1}** suy từ ledger; mọi bước nhập/chuyển/bán/hủy không âm.
""",
        encoding="utf-8",
    )

    root.joinpath("data_dictionary.md").write_text(
        f"""# Từ điển dữ liệu — DATA-GEN-22 v2.1 ({VERSION})

Tất cả nội dung thuộc **{DATA_CLASS}**. Các CSV chuẩn dùng header cố định của importer (`UTF-8-sig`, phẩy, `\\n`).

- `products_master.csv`: 120 SKU (`initial_stock=0` kỹ thuật, `is_active` `true`/`false`).
- `inventory_snapshot.csv`: 360 dòng (`{D1}`, 120×3 địa điểm), tồn cuối từ ledger.
- `sales/sales_part_NNN.csv`: các phần bán hàng, mỗi phần `< 1 MiB` và `<= 5.000` dòng, không chia đôi đơn.
- `research/`: dữ liệu đối chiếu nội bộ (`opening_inventory.csv`, `order_locations.csv`, `inventory_movements.csv`, `price_history.csv`, `promotions.csv`, `product_lifecycle.csv`, `observation_calendar.csv`, `daily_revenue_reference.csv`, `unmet_demand.csv`) — **không nhập vào wizard Sales**.
- `scenarios/inventory_alerts/`: kịch bản tồn kho độc lập kèm ledger đối chiếu — **không nhập vào nguồn chính**.
- `qa_fixtures/` + `qa_cases.json`: 45 bộ test lỗi/biên — **không nhập hàng loạt vào DB chính**.
""",
        encoding="utf-8",
    )

    root.joinpath("README.md").write_text(
        f"""# Retail Student Pack v2.1 — DATA-GEN-22

**{DATA_CLASS} — dữ liệu tổng hợp hư cấu phục vụ đồ án Retail Decision AI.** Kế thừa từ v2 (`{PARENT_ZIP_SHA256}`), hiệu chỉnh giá theo quy cách, thống kê độ phủ tháng và bổ sung kịch bản tồn kho cô lập.

- Giai đoạn: {D0} đến {D1}, **730 ngày COMPLETE**, chốt tồn {D1}, phiên bản **{VERSION}** ({VERSION_DATE}).
- 120 SKU, 10 danh mục, 2 cửa hàng + 1 kho.
- Doanh thu thực tính từ CSV: **{expected['whole_period']['revenue_vnd']:,} VND**; **{expected['whole_period']['distinct_orders']:,}** đơn; **{expected['whole_period']['sales_lines']:,}** dòng; {len(expected['sales_parts'])} file sales; tổng tồn cuối **{expected['inventory']['total_units']:,}** đơn vị.
- Tháng thiếu ngày: {profile['month_over_month_excluded_partial_months']} được loại khỏi tính MoM chuẩn (`{profile['month_over_month_complete_pair_count']}` cặp tháng đủ ngày).
""",
        encoding="utf-8",
    )


def make_manifest_sums_zip(root: Path, seed: int) -> tuple[Path, dict]:
    """Avoid circular hashes; deterministic zip metadata and archive traversal checks."""
    files = sorted(x for x in root.rglob("*") if x.is_file() and x.name not in ("manifest.json", "SHA256SUMS.txt"))
    payload = []
    for p in files:
        rel = p.relative_to(root).as_posix()
        assert rel and not rel.startswith("/") and ".." not in Path(rel).parts
        count = None
        if rel.endswith(".csv"):
            try:
                with p.open("r", encoding="utf-8-sig", newline="") as f:
                    count = sum(1 for _ in csv.reader(f, strict=True))
            except (UnicodeError, csv.Error):
                count = None
        payload.append({"path": rel, "bytes": p.stat().st_size, "sha256": sha(p), "csv_records_including_header": count})

    zip_name = root.name + ".zip"
    manifest = {
        "data_classification": DATA_CLASS,
        "source_namespace_suggestion": "student_retail_v2_1",
        "dataset_id": "DATA-GEN-22",
        "version": VERSION,
        "parent_dataset_id": PARENT_DATASET_ID,
        "parent_version": PARENT_VERSION,
        "parent_zip_sha256": PARENT_ZIP_SHA256,
        "parent_generator_sha256": PARENT_GENERATOR_SHA256,
        "change_reasons": [
            "Per-SKU anchor pricing with pack-size bulk consistency and tier ordering (simulated)",
            "Monthly coverage metadata flagging incomplete boundary months 2024-11 and 2026-11 out of standard MoM growth",
            "Isolated ledger-backed inventory alert scenarios under scenarios/inventory_alerts/",
        ],
        "generator": "scripts/datasets/generate_student_retail.py",
        "generator_version": VERSION,
        "seed": seed,
        "python_min_version": "3.11",
        "python_runtime_version": platform.python_version(),
        "libraries": {"csv": "Python stdlib", "json": "Python stdlib", "random": "Python stdlib", "zipfile": "Python stdlib"},
        "version_date": VERSION_DATE,
        "period_start": iso(D0),
        "period_end": iso(D1),
        "observation_policy": "730 COMPLETE calendar days; no gaps or silent zero fill in canonical series",
        "payload_count": len(payload),
        "payload": payload,
        "excluded_from_manifest_hashes": ["manifest.json", "SHA256SUMS.txt", zip_name],
        "warning": "Dataset not imported into any web app or DB until explicitly verified and imported to isolated namespace.",
    }
    json_write(root / "manifest.json", manifest)
    with (root / "SHA256SUMS.txt").open("w", encoding="ascii", newline="\n") as f:
        for item in payload:
            f.write(f'{item["sha256"]}  {item["path"]}\n')
        f.write(f'{sha(root / "manifest.json")}  manifest.json\n')

    for item in payload:
        assert sha(root / item["path"]) == item["sha256"]
    expected_lines = [f'{item["sha256"]}  {item["path"]}' for item in payload] + [
        f'{sha(root / "manifest.json")}  manifest.json'
    ]
    assert (root / "SHA256SUMS.txt").read_text(encoding="ascii").splitlines() == expected_lines

    zipfile_path = root.parent / zip_name
    if zipfile_path.exists():
        raise SystemExit(f"Refusing to overwrite existing ZIP: {zipfile_path}")
    allfiles = sorted(p for p in root.rglob("*") if p.is_file())
    with zipfile.ZipFile(zipfile_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=7, strict_timestamps=True) as z:
        for p in allfiles:
            member = f"{root.name}/{p.relative_to(root).as_posix()}"
            info = zipfile.ZipInfo(member, date_time=(2026, 11, 24, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            z.writestr(info, p.read_bytes(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=7)

    with zipfile.ZipFile(zipfile_path) as z:
        assert z.testzip() is None
        assert len(z.namelist()) == len(allfiles)
        for p in allfiles:
            member = f"{root.name}/{p.relative_to(root).as_posix()}"
            assert member in z.namelist()
            assert not Path(member).is_absolute() and ".." not in Path(member).parts
            assert z.read(member) == p.read_bytes()
    return zipfile_path, manifest


def run(output: Path, seed: int) -> None:
    assert sys.version_info >= (3, 11), "Python 3.11+ is required"
    root = output.resolve()
    ensure_safe_output(root)
    generated = build_data(root, seed)
    _scen = create_inventory_scenarios(root)
    qa = create_qa(root, generated)
    expected, profile = make_expected_and_profile(root, generated)
    write_documentation(root, expected, profile)
    (root / "generate_dataset.py").write_bytes(Path(__file__).read_bytes())
    checks = validate_canonical(root, expected, generated)
    report = {
        "data_classification": DATA_CLASS,
        "generator_version": VERSION,
        "parent_version": PARENT_VERSION,
        "parent_zip_sha256": PARENT_ZIP_SHA256,
        "version_date": VERSION_DATE,
        "overall_python_assertion_result": "PASS",
        "checks": checks,
        "python_checks_executed": len(checks),
        "python_checks_passed": len(checks),
        "website_csv_parser": "NOT_RUN",
        "website_database_import": "NOT_RUN",
        "website_runtime_qa": "NOT_RUN",
        "web_http_status_codes": "NOT_VERIFIED",
        "two_independent_run_comparison": "PERFORM_EXTERNALLY_ON_TWO_FRESH_OUTPUTS",
        "notes": "Python assertions tested real emitted bytes/rows. No web/DB execution; does not prove no unknown PII.",
    }
    json_write(root / "validation_report.json", report)
    bundle, manifest = make_manifest_sums_zip(root, seed)
    print(
        json.dumps(
            {
                "data_classification": DATA_CLASS,
                "version": VERSION,
                "output_dir": str(root),
                "zip": str(bundle),
                "days": 730,
                "orders": expected["whole_period"]["distinct_orders"],
                "sales_lines": expected["whole_period"]["sales_lines"],
                "revenue_vnd": expected["whole_period"]["revenue_vnd"],
                "sales_parts": len(expected["sales_parts"]),
                "products": 120,
                "inventory_rows": 360,
                "inventory_units": expected["inventory"]["total_units"],
                "qa_cases": len(qa),
                "ledger_movements": len(generated["ledger"]),
                "checks_passed": len(checks),
                "payload_count": manifest["payload_count"],
                "zip_sha256": sha(bundle),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


def main() -> None:
    ap = argparse.ArgumentParser(description="DATA-GEN-22 v2.1 synthetic retail pack generator")
    ap.add_argument("--output", type=Path, default=Path("retail_student_pack_v2_1"))
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    run(args.output, args.seed)


if __name__ == "__main__":
    main()
