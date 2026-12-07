# Kiểm chứng dữ liệu Retail Student Pack v2.1 — DATA-23

- **Ngày:** 2026-11-24 (Asia/Saigon)
- **Phân loại nguồn:** `DEMO_SYNTHETIC_DATA` (dữ liệu tổng hợp có cấu trúc phục vụ đồ án sinh viên; không phải dữ liệu doanh nghiệp thật hay khảo sát giá thị trường)
- **Generator v2.1:** [generate_student_retail.py](file:///d:/luufilecode/DoAnTotNghiep/scripts/datasets/generate_student_retail.py) (`version = 2.1.0`, `seed = 42`)
- **Kế thừa từ v2 gốc (giữ nguyên không sửa):**
  - `C:\Users\vuduc\Downloads\retail_student_pack_v2.zip` (SHA-256: `58c3d5cb54ca7119c129d79c497d3175467fb637f70cf3177e7f7b11f629b97a`)
  - `C:\Users\vuduc\Downloads\generate_dataset.py` (SHA-256: `d03ad93d67f43277640768a0a4bda13cfe7d61d04e753a70347de48b3fca18c2`)
- **Đường dẫn bộ v2.1 đã sinh:** `data/sources/retail_student_pack_v2_1` (ZIP SHA-256: `40a4c19ceda603f66101c4134417bc942c218d57f2b40216eee9bb9acc7543e2`)

## 1. Các hiệu chỉnh từ v2 → v2.1

1. **Giá gắn với sản phẩm & quy cách (`SKU_ANCHOR_RANGES`, `PACK_SIZE_PAIRS`, `TIER_ORDER_PAIRS`):**
   - Khắc phục bất hợp lý của v2 (random khoảng rộng theo danh mục). Mọi cặp quy cách giữ đúng thứ tự giá tổng và chiết khấu theo đơn vị ở cả `products_master.csv` lẫn toàn bộ `research/price_history.csv`:
     - `Nước tinh khiết 500ml` (`5.200 đ`) < `Nước tinh khiết 1.5l` (`11.300 đ`)
     - `Sữa tươi hộp 180ml` (`8.000 đ`) < `Sữa tươi hộp 1l` (`37.800 đ`)
     - `Sữa ít đường 180ml` (`8.700 đ`) < `Sữa không đường 1l` (`37.700 đ`)
     - `Bánh quy bơ 120g` (`26.500 đ`) < `Bánh quy hộp 350g` (`63.400 đ`)
     - `Mì ăn liền gói 75g` (`4.400 đ`) < `Mì lốc 5 gói` (`20.300 đ`)
     - `Gạo trắng túi 1kg` (`17.600 đ`) < `Gạo trắng túi 5kg` (`79.500 đ`)
     - `Gạo thơm túi 1kg` (`33.200 đ`) < `Gạo thơm túi 5kg` (`147.400 đ`)
   - *Lưu ý:* Đây là giả định mô phỏng nội bộ để bảo đảm tính hợp lý tương đối giữa các quy cách, **không** phải khảo sát giá thị trường.
2. **Độ phủ tháng & loại tháng thiếu ngày khỏi tăng trưởng MoM chuẩn:**
   - Hai tháng biên `2024-11` (7/30 ngày) và `2026-11` (23/30 ngày) giữ nguyên doanh thu quan sát thực (không ngoại suy/bù ngày ngoài phạm vi) và gắn `is_complete: false`.
   - Tăng trưởng MoM chuẩn chỉ tính trên `22` cặp tháng đủ ngày liên tiếp (`min = -14,26%`, `median = +0,132%`, `max = +13,935%`).
3. **Kịch bản tồn kho cô lập (`scenarios/inventory_alerts/`):**
   - Giữ tách biệt khỏi bộ chính; có `opening_inventory.csv` + `inventory_movements.csv` đối chiếu ledger không âm đến `inventory_snapshot.csv` + `sales_scenario.csv`.
   - Phủ 5 ca: `SCEN-INV-001` (`OUT_OF_STOCK_WITH_DEMAND`, active tồn 0 có bán gần đây), `SCEN-INV-002` (`SLOW_MOVING_HIGH_STOCK`, tồn 80 không bán 30 ngày), `SCEN-INV-003` (0 tại `Cửa hàng An Bình`, còn 28 toàn chuỗi), `SCEN-INV-004` (`MISSING_PRODUCT_DATA`, thiếu `reorder_point`), `SCEN-INV-005` (`HEALTHY` đối chứng).

## 2. Kết quả tái tạo, kiểm chứng & nhập nguồn `student_retail_v2_1`

| Hạng mục | Kết quả thực đo v2.1 (namespace `student_retail_v2_1`) | Đối chiếu |
|---|---:|---|
| Lịch sử quan sát | 730 ngày liên tục (`2024-11-24..2026-11-23`) | Khớp `expected_results.json` & Gold |
| Sales parts | 27 tệp (mỗi tệp `< 1 MiB` và `<= 5.000` dòng) | Nhập tuần tự `29/29` tệp |
| Đơn hàng (`sales_orders`) | `41.136` | Khớp DB / Gold / `/dashboard` / `/sales` |
| Dòng bán (`sales_order_items`) | `126.465` | Khớp DB / Gold / `/data-quality` |
| Số lượng bán | `181.756` | Khớp DB / Gold / `/dashboard` |
| Doanh thu (`VND`) | `4.618.756.400 VND` | Khớp DB / Gold / `/dashboard` / `/analytics` |
| Danh mục sản phẩm | `120` (`114` `ACTIVE` / `6` `INACTIVE`) | Khớp `products_master.csv` & `/products` |
| Tồn kho chốt `2026-11-23` | `4.039` (`An Bình=873`, `Bình Minh=855`, `Kho=2.311`) | Khớp ledger & `/products` & `/decisions` |
| Tính tái lập 3 lần (seed 42) | `101/101` tệp trùng byte-for-byte | `zip_sha256` giống hệt 3/3 lần |

- Kiểm chứng parser thật & 15 nhóm QA fixtures đạt (`M2_OFFLINE_VERIFICATION.json`).
- Kiểm chứng trên schema test PostgreSQL riêng (`test_student_pack_v2_1_isolated.py`): `sales_duplicate` không tăng doanh thu, `mixed_conflict_atomic` không lưu một phần, và kịch bản `scenarios/inventory_alerts/` kích hoạt đúng 4 loại cảnh báo qua `build_recommendations_overview`.
- Nguồn cũ `default_retail` (`1.800` đơn / `667.340.000 đ` / `120` sản phẩm `115/5` / `8.537` tồn), `admin` và `72/72` tệp snapshot M0 giữ nguyên vẹn.
