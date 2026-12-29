# CATALOG-EXPAND-50-NANOBANANA — Mở Rộng Đa Dạng Hóa 50+ Loại Sản Phẩm Mới, Tạo Ảnh Studio Chân Thực Bằng Nano Banana & Đồng Bộ Toàn Hệ Thống

> **CHẾ ĐỘ THỰC THI BẮT BUỘC (`THOROUGH & IDEMPOTENT CATALOG + NANO BANANA MEDIA EXECUTION`):**
> Bạn là Kỹ sư trưởng phụ trách Dữ liệu Thương mại, Hình ảnh Sản phẩm AI & Toàn vẹn Sổ kho cho hệ sinh thái **Bán Lẻ Thông Minh (`Retail Web` + `Storefront`)** tại workspace `D:\luufilecode\DoAnTotNghiep`.
>
> Nhiệm vụ của bạn là **mở rộng và đa dạng hóa mạnh mẽ danh mục hàng hóa** bằng cách bổ sung **tối thiểu `50–54` chủng loại sản phẩm thương hiệu hoàn toàn mới** (ngoài 500 sản phẩm gốc hiện có `DA22-P-0001..DA22-P-0506`), bao gồm cả các nhóm ngành hàng mới hấp dẫn của siêu thị hiện đại, **tạo 100% ảnh packshot sản phẩm (và icon danh mục mới) bằng `Nano Banana`**, kiểm duyệt trực quan từng tấm ảnh, chuẩn hóa WebP nền trắng studio `#FFFFFF`, nhập tồn kho & khai giá vốn bình quân (`WAC`) hợp lệ qua chứng từ sổ kho chính thức cho **Kho trung tâm + 5 cơ sở Hà Nội (`HN01..HN05`)**, cấu hình nhà cung cấp để sẵn sàng cho Engine Hỗ trợ Quyết định, kiểm thử toàn diện và triển khai đồng bộ lên cả Local lẫn máy chủ `https://shop.ducnamdev.site` & `https://retail.ducnamdev.site`.

---

## 0. Bối Cảnh Hiện Trạng & Các Bất Biến Bắt Buộc Bảo Toàn

### 0.1. Hiện trạng cần đọc kỹ trước khi thực hiện
Đọc các tệp chuẩn của dự án để nắm rõ kiến trúc danh mục, hình ảnh và sổ kho hiện hành:
- `AGENTS.md`, `DESIGN.md`, `docs/PROJECT_STATUS.md`, `docs/RETAIL_DOMAIN_SETUP.md`.
- Các script & manifest mở rộng danh mục chuẩn trước đó:
  - `scripts/expand_catalog_500_and_restock.py`
  - `scripts/expand_catalog_4800_variants.py`
  - `scripts/reconcile_inventory.py`
  - `scripts/audit_commerce_media.py`
  - `data/commerce/expansion_110_manifest.json`
- Tầng xử lý ảnh, mã sản phẩm, giá bán, giá vốn bình quân (`WAC`) và hiển thị danh mục:
  - `services/api/app/modules/commerce/media_utils.py` (`store_validated_commerce_image`)
  - `services/api/app/modules/commerce/models.py` (`CommerceProductProfile`, `CommerceProductMedia`, `CommerceBranchListing`)
  - `services/api/app/modules/products/models.py` (`Product`, `ProductCategory`, `ProductPriceAudit`, `ProductCodeCounter`, `ProductCodeMapping`)
  - `services/api/app/modules/inventory/service.py` (`create_adjustment_doc`, cơ chế cập nhật `StockBalance`, `StockLedgerEntry` và lớp giá vốn `WAC`)
  - `services/api/app/modules/purchasing/models.py` (`Supplier`, `SupplierProductTerm`)
  - `apps/storefront/src/components/category-illustrations.tsx` và `apps/storefront/public/images/categories/*.webp`

### 0.2. Các quy tắc bất biến không được vi phạm
1. **TUYỆT ĐỐI KHÔNG TẮT / KILL / RESTART / THAY ĐỔI CẤU HÌNH `9router` tại `http://localhost:20128/` trên máy phát triển hoặc `tp-9router :20128` trên `server-pc`.**
2. **Bảo toàn 100% sản phẩm, đơn hàng, ảnh và tồn kho đang có:** Không xóa, không ghi đè mã hay làm hỏng 500 sản phẩm gốc (`DA22-P-0001..DA22-P-0506`) cùng các biến thể quy cách (`-Vxx`) hiện hữu. Mọi script phải **chạy lặp an toàn (`Idempotent`)** với chế độ `--dry-run` kiểm tra trước và `--apply` áp dụng thật; chạy lại lần 2 phải ghi nhận `0` bản ghi trùng và `0` đơn vị tồn cộng thừa.
3. **Toàn vẹn sổ kho & giá vốn tuyệt đối:**
   - Tuyệt đối không sửa tay cột `StockBalance.on_hand_quantity`. Mọi lượng tồn khởi tạo của sản phẩm mới phải đi qua chứng từ điều chỉnh/nhập kho chính thức (`create_adjustment_doc` hoặc phiếu nhập kho chuẩn, chia lô `<= 180` dòng/phiếu) kèm khai báo giá vốn hợp lệ để lớp giá vốn bình quân gia quyền (`WAC` — `ODOO-W1-03`/`W3-03`) đầy đủ, không phát sinh mặt hàng thiếu giá vốn.
   - Sau khi chạy, `scripts/reconcile_inventory.py` và đối soát kho 4 phép kiểm (`ODOO-W3-01`) bắt buộc đạt **`ok = true` / `0` vi phạm**.
4. **Không hiển thị nhãn kỹ thuật lên UI người dùng cuối:** Không viết chữ `"demo"`, `"giả lập"`, `"dữ liệu mẫu"`, `"synthetic"`, `"mock"`, `"AI generated"`, `"SKU"` trên tên sản phẩm, mô tả khách xem hay giao diện Web/Storefront. Giữ đầy đủ provenance trung thực (`data_classification = "DEMO_SYNTHETIC_DATA"`, `review_state = "AI_GENERATED_REVIEW_REQUIRED"`, `source_type = "AI_GENERATED_STUDIO"`, tên model Nano Banana, `sha256_hex`) trong manifest JSON và các cột metadata quản trị của DB (`AGENTS.md` Mục 6.2).

---

## 1. Quy Hoạch Đa Dạng Hóa 54 Loại Sản Phẩm Mới Hoàn Toàn (`DA22-P-0507` .. `DA22-P-0560`)

### 1.1. Kiểm tra chống trùng trước khi chốt danh mục
Trước khi sinh ảnh và ghi dữ liệu, viết bước truy vấn toàn bộ `external_product_id` và `normalize_vi(product_name)` đang tồn tại trong PostgreSQL để:
- Xác định chính xác mã tiếp theo sau mã gốc cao nhất hiện có (dự kiến từ **`DA22-P-0507` đến `DA22-P-0560`** — tổng cộng **54 loại sản phẩm gốc hoàn toàn mới**, đảm bảo vượt mốc 50 loại sản phẩm mới người dùng yêu cầu).
- Nếu bất kỳ tên mặt hàng nào dưới đây vô tình trùng với sản phẩm đã có trong DB, thay thế ngay bằng một chủng loại sản phẩm thương hiệu thực tế khác trong cùng nhóm để bảo đảm **100% sản phẩm mới là chủng loại độc nhất, không lặp lại mặt hàng cũ**.

### 1.2. Mở thêm 3 Danh mục Ngành hàng mới + Làm giàu 10 Nhóm hàng siêu đa dạng
Bổ sung **3 danh mục ngành hàng mới** đầy sức hút cho siêu thị hiện đại (nâng tổng số danh mục từ `19 -> 22` danh mục) đồng thời bổ sung các chủng loại sản phẩm mới lạ vào các danh mục đang ít chủng loại:

#### A. Nhóm danh mục mới 1: `Trái cây sấy & Hạt dinh dưỡng` (8 loại sản phẩm mới)
1. `DA22-P-0507` — **Hạt Điều Vỏ Lụa Rang Muối Bình Phước Lafooco hộp 450g** (`Lafooco`, `Hộp 450g`, đơn vị `hộp`)
2. `DA22-P-0508` — **Hạnh Nhân Rang Bơ Mật Ong Blue Diamond lon 130g** (`Blue Diamond`, `Lon 130g`, đơn vị `lon`)
3. `DA22-P-0509` — **Hạt Macca Nứt Vỏ Đắk Lắk Đăk Nông túi zip 250g** (`Macca Đắk Lắk`, `Túi 250g`, đơn vị `túi`)
4. `DA22-P-0510` — **Hạt Dẻ Cười Mỹ Rang Muối Tự Nhiên Wonderful túi 200g** (`Wonderful`, `Túi 200g`, đơn vị `túi`)
5. `DA22-P-0511` — **Xoài Sấy Dẻo Nguyên Vị Vinamit túi 200g** (`Vinamit`, `Túi 200g`, đơn vị `túi`)
6. `DA22-P-0512` — **Mít Sấy Giòn Đặc Sản Vinamit túi 150g** (`Vinamit`, `Túi 150g`, đơn vị `túi`)
7. `DA22-P-0513` — **Nho Khô California Không Hạt Sun-Maid hộp 250g** (`Sun-Maid`, `Hộp 250g`, đơn vị `hộp`)
8. `DA22-P-0514` — **Ngũ Cốc Trái Cây Nướng Granola Calbee Nhật Bản túi 380g** (`Calbee`, `Túi 380g`, đơn vị `túi`)

#### B. Nhóm danh mục mới 2: `Thực phẩm tươi & Sơ chế đóng khay` (8 loại sản phẩm mới)
9. `DA22-P-0515` — **Trứng Gà Tươi Sạch Diệt Khuẩn Ba Huân hộp 10 quả** (`Ba Huân`, `Hộp 10 quả`, đơn vị `hộp`)
10. `DA22-P-0516` — **Đậu Phụ Non Nhật Bản Mềm Mịn Ichiban hộp 300g** (`Ichiban`, `Hộp 300g`, đơn vị `hộp`)
11. `DA22-P-0517` — **Kim Chi Cải Thảo Cắt Lát Chuẩn Hàn Jongga hộp 300g** (`Jongga`, `Hộp 300g`, đơn vị `hộp`)
12. `DA22-P-0518` — **Nấm Kim Châm Trắng Sạch Đóng Gói Hút Chân Không gói 150g** (`Nấm Việt`, `Gói 150g`, đơn vị `gói`)
13. `DA22-P-0519` — **Cà Chua Bi Đỏ Ngọt Đà Lạt VietGAP hộp 500g** (`Dalat GAP`, `Hộp 500g`, đơn vị `hộp`)
14. `DA22-P-0520` — **Táo Đỏ Envy New Zealand Đóng Khay hộp 3 trái 800g** (`Envy`, `Khay 800g`, đơn vị `hộp`)
15. `DA22-P-0521` — **Bơ Lạt Tự Nhiên New Zealand Anchor thỏi 227g** (`Anchor`, `Thỏi 227g`, đơn vị `thỏi`)
16. `DA22-P-0522` — **Xúc Xích Tươi Xông Khói Gỗ Sồi Đức Việt gói 500g** (`Đức Việt`, `Gói 500g`, đơn vị `gói`)

#### C. Nhóm danh mục mới 3: `Đặc sản vùng miền Việt Nam` (7 loại sản phẩm mới)
17. `DA22-P-0523` — **Bánh Pía Đậu Xanh Sầu Riêng Sóc Trăng Tân Huê Viên gói 400g** (`Tân Huê Viên`, `Gói 400g`, đơn vị `gói`)
18. `DA22-P-0524` — **Kẹo Dừa Sầu Riêng Lá Dứa Bến Tre Thanh Long hộp 300g** (`Thanh Long`, `Hộp 300g`, đơn vị `hộp`)
19. `DA22-P-0525` — **Mè Xửng Dẻo Đậu Phộng Cố Đô Thiên Hương gói 250g** (`Thiên Hương`, `Gói 250g`, đơn vị `gói`)
20. `DA22-P-0526` — **Lạp Xưởng Tươi Mai Quế Lộ Thượng Hạng Vissan hộp 500g** (`Vissan`, `Hộp 500g`, đơn vị `hộp`)
21. `DA22-P-0527` — **Chà Bông Heo Sợi Vàng Thượng Hạng Vissan hộp 180g** (`Vissan`, `Hộp 180g`, đơn vị `hộp`)
22. `DA22-P-0528` — **Tôm Khô Đất Cà Mau Loại Đặc Biệt hộp 200g** (`Đặc Sản Cà Mau`, `Hộp 200g`, đơn vị `hộp`)
23. `DA22-P-0529` — **Mật Ong Hoa Rừng Nguyên Chất Tam Đảo Honeco chai 500ml** (`Honeco`, `Chai 500ml`, đơn vị `chai`)

#### D. Bánh tươi, Quét bánh & Bữa sáng hiện đại (`Sữa chua, Phô mai & Bánh tươi` / `Gạo và ngũ cốc đóng gói` — 5 loại sản phẩm mới)
24. `DA22-P-0530` — **Bánh Mì Hoa Cúc Pháp Harrys Brioche ổ 500g** (`Harrys`, `Ổ 500g`, đơn vị `gói`, nhóm `Sữa chua, Phô mai & Bánh tươi`)
25. `DA22-P-0531` — **Phô Mai Lát Cheddar Tiệt Trùng President gói 200g** (`President`, `Gói 12 lát 200g`, đơn vị `gói`, nhóm `Sữa chua, Phô mai & Bánh tươi`)
26. `DA22-P-0532` — **Bơ Đậu Phộng Mịn Giàu Đạm Skippy hũ 340g** (`Skippy`, `Hũ 340g`, đơn vị `hũ`, nhóm `Gạo và ngũ cốc đóng gói`)
27. `DA22-P-0533` — **Mứt Dâu Tây Nguyên Trái Pháp Bonne Maman hũ 370g** (`Bonne Maman`, `Hũ 370g`, đơn vị `hũ`, nhóm `Bánh kẹo`)
28. `DA22-P-0534` — **Hạt Chia Đen Hữu Cơ Úc Absolute Organic túi 300g** (`Absolute Organic`, `Túi 300g`, đơn vị `túi`, nhóm `Gạo và ngũ cốc đóng gói`)

#### E. Đồ uống tốt cho sức khỏe & Trà – Cà phê đặc sản (`Đồ uống` / `Trà và cà phê` — 6 loại sản phẩm mới)
29. `DA22-P-0535` — **Trà Lên Men Star Kombucha Vị Lựu Đỏ lon 250ml** (`Star Kombucha`, `Lon 250ml`, đơn vị `lon`, nhóm `Đồ uống`)
30. `DA22-P-0536` — **Nước Dừa Tươi Xiêm Xanh Nguyên Chất Cocoxim hộp 1L** (`Cocoxim`, `Hộp 1L`, đơn vị `hộp`, nhóm `Đồ uống`)
31. `DA22-P-0537` — **Nước Ép Táo Đỏ Nguyên Chất 100% Malee hộp 1L** (`Malee`, `Hộp 1L`, đơn vị `hộp`, nhóm `Đồ uống`)
32. `DA22-P-0538` — **Trà Ô Long Thượng Hạng Phúc Long hộp thiếc 150g** (`Phúc Long`, `Hộp thiếc 150g`, đơn vị `hộp`, nhóm `Trà và cà phê`)
33. `DA22-P-0539` — **Cà Phê Phin Giấy Đặc Sản Arabica Cầu Đất Trung Nguyên hộp 10 gói** (`Trung Nguyên Legend`, `Hộp 10 phin giấy`, đơn vị `hộp`, nhóm `Trà và cà phê`)
34. `DA22-P-0540` — **Bột Ca Cao Nguyên Chất Đắk Lắk Namas hộp 250g** (`Namas`, `Hộp 250g`, đơn vị `hộp`, nhóm `Trà và cà phê`)

#### F. Nguyên liệu nấu ăn Á – Âu đa dạng (`Thực phẩm khô` / `Gia vị` / `Xốt nấu ăn & Gia vị lẩu` — 5 loại sản phẩm mới)
35. `DA22-P-0541` — **Mì Ý Spaghetti Sợi Tròn Số 5 Barilla hộp 500g** (`Barilla`, `Hộp 500g`, đơn vị `hộp`, nhóm `Thực phẩm khô`)
36. `DA22-P-0542` — **Xốt Cà Chua Thịt Bằm Nấu Mì Ý Bolognese Barilla hũ 400g** (`Barilla`, `Hũ thủy tinh 400g`, đơn vị `hũ`, nhóm `Xốt nấu ăn & Gia vị lẩu`)
37. `DA22-P-0543` — **Dầu Ô Liu Nguyên Chất Extra Virgin Borges chai 500ml** (`Borges`, `Chai thủy tinh 500ml`, đơn vị `chai`, nhóm `Gia vị`)
38. `DA22-P-0544` — **Rong Biển Trộn Cơm Vị Truyền Thống Hàn Quốc O'Food gói 50g** (`O'Food`, `Gói zip 50g`, đơn vị `gói`, nhóm `Thực phẩm khô`)
39. `DA22-P-0545` — **Bún Gạo Lứt Huyết Rồng Bích Chi gói 400g** (`Bích Chi`, `Gói 400g`, đơn vị `gói`, nhóm `Thực phẩm khô`)

#### G. Đồ gia dụng thông minh & Tiện ích bếp (`Đồ gia dụng nhỏ` — 5 loại sản phẩm mới)
40. `DA22-P-0546` — **Ấm Đun Nước Siêu Tốc Inox 2 Lớp Chống Bỏng Sunhouse 1.8L** (`Sunhouse`, `Dung tích 1.8L`, đơn vị `chiếc`, nhóm `Đồ gia dụng nhỏ`)
41. `DA22-P-0547` — **Bộ Hộp Thủy Tinh Bảo Quản Thực Phẩm Chịu Nhiệt LocknLock bộ 3 hộp** (`LocknLock`, `Bộ 3 hộp thủy tinh`, đơn vị `bộ`, nhóm `Đồ gia dụng nhỏ`)
42. `DA22-P-0548` — **Bình Lọc Nước Để Bàn Công Nghệ Đức Brita Marella 2.4L** (`Brita`, `Bình 2.4L kèm lõi`, đơn vị `chiếc`, nhóm `Đồ gia dụng nhỏ`)
43. `DA22-P-0549` — **Đèn Bàn Học LED Chống Cận Cảm Ứng Rạng Đông 6W** (`Rạng Đông`, `Công suất 6W`, đơn vị `chiếc`, nhóm `Đồ gia dụng nhỏ`)
44. `DA22-P-0550` — **Máy Sấy Tóc Gấp Gọn Chăm Sóc Tóc Ion Âm Panasonic 1200W** (`Panasonic`, `Công suất 1200W`, đơn vị `chiếc`, nhóm `Đồ gia dụng nhỏ`)

#### H. Chăm sóc cá nhân, Vệ sinh gia đình, Mẹ & Bé, Sức khỏe, Thú cưng & Văn phòng phẩm (10 loại sản phẩm mới)
45. `DA22-P-0551` — **Nước Súc Miệng Diệt Khuẩn Hương Bạc Hà Listerine Cool Mint chai 750ml** (`Listerine`, `Chai 750ml`, đơn vị `chai`, nhóm `Chăm sóc cá nhân`)
46. `DA22-P-0552` — **Sữa Chống Nắng Dưỡng Ẩm Hàng Ngày Sunplay Skin Aqua SPF50+ lọ 50g** (`Sunplay`, `Lọ 50g`, đơn vị `lọ`, nhóm `Chăm sóc cá nhân`)
47. `DA22-P-0553` — **Bàn Chải Đánh Răng Lông Tơ Siêu Mềm Colgate SlimSoft vỉ 2 cây** (`Colgate`, `Vỉ 2 cây`, đơn vị `vỉ`, nhóm `Chăm sóc cá nhân`)
48. `DA22-P-0554` — **Viên Giặt Xả Quần Áo 3 Trong 1 Ariel Matic túi 26 viên** (`Ariel`, `Túi 26 viên`, đơn vị `túi`, nhóm `Vệ sinh gia đình`)
49. `DA22-P-0555` — **Hộp Hút Ẩm Khử Mùi Tủ Quần Áo Hương Hoa Hando hộp 400ml** (`Hando`, `Hộp 400ml`, đơn vị `hộp`, nhóm `Vệ sinh gia đình`)
50. `DA22-P-0556` — **Bình Sữa Cổ Rộng Nhựa PPSU Cao Cấp Pigeon 240ml** (`Pigeon`, `Bình 240ml`, đơn vị `chiếc`, nhóm `Mẹ và Bé`)
51. `DA22-P-0557` — **Phấn Rôm Dưỡng Da Ngừa Hăm Cho Bé Johnson's Baby chai 200g** (`Johnson's Baby`, `Chai 200g`, đơn vị `chai`, nhóm `Mẹ và Bé`)
52. `DA22-P-0558` — **Viên Sủi Bổ Sung Vitamin C & Kẽm Vị Cam Berocca tuýp 10 viên** (`Berocca`, `Tuýp 10 viên`, đơn vị `tuýp`, nhóm `Sức khỏe & Thực phẩm bổ sung`)
53. `DA22-P-0559` — **Cát Vệ Sinh Đất Sét Khử Mùi Hương Táo Cho Mèo Me-O túi 5L** (`Me-O`, `Túi 5L`, đơn vị `túi`, nhóm `Thú cưng & Văn phòng phẩm`)
54. `DA22-P-0560` — **Bộ Sổ Tay Lò Xo Bìa Cứng A5 Kèm 3 Bút Gel Thiên Long FlexOffice** (`Thiên Long`, `Bộ sổ A5 + 3 bút`, đơn vị `bộ`, nhóm `Thú cưng & Văn phòng phẩm`)

---

## 2. Quy Trình Tạo Ảnh Chân Thực Bằng **Nano Banana** & Kiểm Duyệt Thị Giác Nghiêm Ngặt

### 2.1. Sử dụng Nano Banana để tạo 100% ảnh sản phẩm mới + 3 icon danh mục mới
Sử dụng trực tiếp công cụ tạo ảnh **Nano Banana** (subagent `image-generator` tích hợp sẵn của Antigravity chạy Nano Banana hoặc mô hình Nano Banana trên Google AI Studio):
1. **Tạo `54` ảnh packshot thương mại cho 54 sản phẩm mới (`DA22-P-0507.webp` .. `DA22-P-0560.webp`)** lưu tại thư mục staging sạch `data/commerce/nanobanana_54_images/`.
2. **Tạo `3` ảnh icon danh mục mới** cho 3 danh mục mới mở (`trai-cay-say-hat-dinh-duong.webp`, `thuc-pham-tuoi-so-che.webp`, `dac-san-vung-mien.webp`), chuẩn hóa `256×256` WebP nền trắng tinh `#FFFFFF` không viền, đặt vào `apps/storefront/public/images/categories/` và cập nhật ánh xạ trong `apps/storefront/src/components/category-illustrations.tsx` để đồng bộ thẩm mỹ 100% với 19 icon danh mục hiện có!

### 2.2. Chuẩn thiết kế Prompt Nano Banana cho từng loại sản phẩm
Mỗi sản phẩm phải có một prompt tiếng Anh mô tả chính xác **hình dáng vật lý, chất liệu bao bì, màu sắc đặc trưng của thương hiệu và quy cách thực tế**:
- **Khung chuẩn bắt buộc:**
  - Tỷ lệ khung hình vuông `1:1`.
  - Chủ thể duy nhất đặt chính giữa, chiếm `75%–82%` diện tích ảnh, không bị cắt mất nắp/đỉnh/đáy/quai cầm.
  - Phông nền: **Trắng tinh khiết liền mạch tuyệt đối (`pure seamless solid white #FFFFFF studio background`)** cùng bóng tiếp xúc nhẹ tự nhiên ngay dưới đáy vật thể (`subtle natural contact shadow beneath base`) để hiển thị hoàn hảo trên lớp `.product-media-stage` ở cả Light Mode và Dark Mode.
  - Đúng quy cách thực tế của sản phẩm: *hộp nhựa trong đựng 10 quả trứng gà sạch*, *hũ thủy tinh mứt dâu nắp caro đỏ trắng*, *ổ bánh mì hoa cúc thắt bím vàng óng trong túi bóng đỏ*, *ấm siêu tốc inox sáng bóng*, *bình lọc nước trong suốt có phễu xanh*, *túi zip giấy kraft cửa sổ trong thấy hạt điều/macca*, *tuýp viên sủi cam*, *bình sữa PPSU màu mật ong trong suốt*...
  - **Cấm tuyệt đối:** Không có tay người cầm, không có bàn gỗ/bối cảnh bếp rối mắt, không gắn nhãn giá/sale đè lên ảnh, không watermark, không ghép nhiều món lộn xộn khi quy cách chỉ là 1 đơn vị lẻ.

### 2.3. Kiểm duyệt trực quan (Visual QA) & Chuẩn hóa hậu kỳ bằng Pillow
1. **Kiểm tra chất lượng từng ảnh sau khi Nano Banana tạo ra:**
   - Mở xem trực tiếp (hoặc ghép bảng contact-sheet 9–12 ảnh/tấm và đọc bằng `read_file`) để kiểm duyệt mắt thật 100% cả 54 ảnh sản phẩm + 3 icon danh mục.
   - Bất kỳ ảnh nào bị nền xám/vàng bẩn, bị cắt viền sản phẩm, sai chủng loại hàng hóa (ví dụ kem chống nắng lại ra lọ nước mắm, hạt macca lại ra kẹo) hoặc chữ bị biến dạng nặng -> **tạo lại ngay bằng Nano Banana với prompt tinh chỉnh cho đến khi đạt chuẩn thương mại sắc nét**.
2. **Chuẩn hóa tệp ảnh & Manifest:**
   - Chuẩn hóa kích thước ảnh gốc `800×800` WebP chất lượng cao, kiểm tra 4 góc ảnh đạt độ sáng trắng sạch (`RGB >= 248`), đảm bảo **54/54 tệp ảnh có mã băm `SHA-256` hoàn toàn duy nhất (`0` ảnh trùng lặp)**.
   - Lưu đầy đủ thông tin từng sản phẩm, giá bán, giá vốn, biên lãi `%`, prompt Nano Banana, `sha256_hex`, kích thước và trạng thái `VALIDATED` vào manifest chính thức: **`data/commerce/expansion_54_nanobanana_manifest.json`**.

---

## 3. Tích Hợp Trọn Vẹn Vào Cơ Sở Dữ Liệu, Sổ Kho, Giá Vốn WAC, Nhà Cung Cấp & Storefront

Viết script chuẩn hóa chạy lặp an toàn **`scripts/expand_catalog_nanobanana_54.py`** (hỗ trợ `--dry-run` và `--apply`) thực hiện đầy đủ các bước nghiệp vụ sau trong transaction có kiểm soát:

1. **Danh mục, Sản phẩm, Mã chuẩn `SPxxxx` & Lịch sử Giá:**
   - Khởi tạo/kích hoạt 3 `ProductCategory` mới (`Trái cây sấy & Hạt dinh dưỡng`, `Thực phẩm tươi & Sơ chế đóng khay`, `Đặc sản vùng miền Việt Nam`) với `sort_order` hợp lý.
   - Khởi tạo 54 bản ghi `Product` (`status = "ACTIVE"`, `selling_price` và `cost_price` bằng `Decimal` làm tròn chuẩn tiền Việt `500 ₫` / `1.000 ₫`, biên lợi nhuận gộp thực tế `19%–32%`, `reorder_point` hợp lý theo tốc độ tiêu thụ).
   - Cấp phát đầy đủ mã hiển thị chuẩn **`SPxxxx`** qua `ProductCodeCounter` & `ProductCodeMapping` (để hiển thị đồng nhất trên bảng Sản phẩm, Đơn hàng và Báo cáo Excel, không lộ mã kỹ thuật `DA22-P-...`).
   - Ghi đầy đủ bản ghi `ProductPriceAudit` cho cả `BASE_SELLING_PRICE` và `BASE_COST_PRICE`.
2. **Hồ sơ Thương mại Điện tử, Hình ảnh WebP & Mở bán trên cả 5 Cơ sở Hà Nội:**
   - Lưu ảnh chính `800×800` + ảnh thu nhỏ `480×480` qua đúng hàm `store_validated_commerce_image` (`services/api/app/modules/commerce/media_utils.py`) và gắn `CommerceProductMedia` (`is_primary = True`, `verified_at` hợp lệ).
   - Tạo `CommerceProductProfile` (`is_published_online = True`, mô tả tiếng Việt tự nhiên, bảng thông số `Thương hiệu / Nhóm hàng / Quy cách / Đơn vị bán / Hướng dẫn bảo quản`, sắp xếp `display_order` thông minh để khách vào Trang chủ & Trang sản phẩm của Storefront nhìn thấy ngay sự phong phú của các mặt hàng mới xen kẽ tự nhiên cùng các thương hiệu lớn).
   - Tạo `CommerceBranchListing` (`is_listed = True`) cho toàn bộ **5 cơ sở Hà Nội** (`HN01 Cơ sở Phố Xốm`, `HN02 Cơ sở Trần Duy Hưng`, `HN03 Cơ sở Huỳnh Thúc Kháng`, `HN04 Cơ sở Cầu Giấy`, `HN05 Cơ sở Minh Khai`).
   - *(Tùy chọn mở rộng quy cách)*: Sinh thêm 2–3 quy cách đóng gói phổ biến thực tế (ví dụ *Combo 2 hộp/gói*, *Lốc/Hộp gia đình*, *Thùng tiết kiệm* với chiết khấu mua sỉ `4%–10%` theo đúng mẫu `expand_catalog_4800_variants.py`) nếu tương thích mượt với bộ tính giá `ODOO-W1-02`, dùng lại tệp WebP đã xác minh của sản phẩm gốc để không tốn dung lượng ổ đĩa thừa.
3. **Cấu hình Nhà cung cấp & Nhập tồn kho chính thức kèm Giá vốn bình quân (`WAC`):**
   - Gắn đầy đủ điều kiện mua hàng nhà cung cấp (`Supplier` & `SupplierProductTerm`: nhà cung cấp phù hợp từng ngành hàng, `lead_time_days`, `min_order_qty`, giá nhập) cho toàn bộ các sản phẩm mới để màn **Hỗ trợ quyết định (`/decisions`)** luôn ở trạng thái `READY` (duyệt 1 chạm ra đơn mua nháp được ngay, không báo thiếu thông tin nhà cung cấp!).
   - Ghi nhận tồn kho khởi tạo tại **Kho trung tâm** (`180–420` đơn vị/mặt hàng) và **5 cơ sở Hà Nội (`HN01..HN05`)** qua chứng từ sổ kho chính thức (`create_adjustment_doc` / nhập kho có đơn giá vốn hợp lệ để quỹ giá vốn `WAC` khớp 100% với số lượng tồn!).
   - Thiết kế phân bổ tồn kho thực tế có chiều sâu cho bài toán Ra quyết định: đa số cơ sở có tồn dồi dào (`60–160` đơn vị) để khách đặt mua online mượt mà, đồng thời chọn có chủ đích một vài mặt hàng mới hút khách tại từng cơ sở có mức tồn thấp (`4–9` đơn vị tại cơ sở nhưng Kho trung tâm còn `> 250` đơn vị) để chủ doanh nghiệp thấy ngay đề xuất **Điều chuyển từ Kho tổng / Nhập bổ sung** trên màn **Hỗ trợ quyết định**!
   - Xóa cache danh mục (`invalidate_catalog_cache()`) để API phản ánh tức thì.

---

## 4. Kiểm Thử Nghiêm Ngặt & Đồng Bộ Lên Máy Chủ (`https://shop.ducnamdev.site` & `https://retail.ducnamdev.site`)

1. **Sao lưu & Thực thi Idempotent trên Local:**
   - Sao lưu PostgreSQL cục bộ trước khi chạy (`pg_dump`).
   - Chạy `python scripts/expand_catalog_nanobanana_54.py --dry-run` -> kiểm tra `0` lỗi -> chạy `--apply` -> chạy lại `--apply` lần 2 xác nhận idempotent tuyệt đối (`0` sản phẩm/ảnh/tồn tạo trùng).
2. **Đối soát Toàn vẹn Kho, Giá vốn & Media (`0` vi phạm):**
   - Chạy `python scripts/reconcile_inventory.py`: bắt buộc **`ok = true`** trên toàn bộ các bất biến.
   - Chạy `python scripts/audit_commerce_media.py` (hoặc kiểm tra SQL trực tiếp): xác nhận **`0` sản phẩm đang bán thiếu ảnh**, **`0` sản phẩm thiếu giá bán hoặc thiếu giá vốn**, **`0` tệp ảnh hỏng/rỗng**.
   - Viết và chạy bài test `pytest` `services/api/tests/commerce/test_expand_catalog_nanobanana_54.py` kiểm chứng danh mục mới, ảnh WebP + thumbnail trả `HTTP 200 image/webp`, tìm kiếm tiếng Việt có dấu & không dấu (ví dụ gõ `"banh mi hoa cuc"`, `"hat macca"`, `"kombucha"`, `"kim chi"`, `"banh pia"`, `"brita"`), giá vốn che đúng quyền và đối soát tồn kho.
   - Kiểm tra `tsc --noEmit`, `eslint`, `next build` trên cả `apps/storefront` và `apps/web` (`0` lỗi).
3. **Kiểm thử Trình duyệt Thật (Local & Production):**
   - Mở trình duyệt kiểm tra trực tiếp trên **Storefront (`http://127.0.0.1:3100`)** và **Retail Web (`http://127.0.0.1:3000/products`, `/decisions`, `/website-admin`)** ở cả chế độ Sáng & Tối, Desktop & Mobile:
     - 22 danh mục hiển thị đủ icon AI đẹp, nền trắng sạch không bị ám tối.
     - Toàn bộ 54 loại sản phẩm mới hiển thị ảnh Nano Banana sắc nét (`naturalWidth > 0`, `0` ảnh vỡ, `0` lỗi Console/CSP/HTTP `>= 400`), trang chi tiết sản phẩm hiện rõ tồn kho từng cơ sở Hà Nội và thêm vào giỏ / Mua ngay hoạt động trơn tru.
4. **Triển khai Đồng bộ lên Máy chủ `server-pc`:**
   - Sao lưu PostgreSQL & thư mục `commerce_media` trên `server-pc` trước khi áp dụng.
   - Đồng bộ bộ ảnh Nano Banana đã kiểm duyệt + mã nguồn mới lên `server-pc`, chạy script `--dry-run` -> `--apply` -> chạy lặp idempotent -> `reconcile_inventory.py` (`ok = true`), cập nhật container cần thiết theo đúng `docs/RETAIL_DOMAIN_SETUP.md` (giữ nguyên `tp-9router :20128`, PostgreSQL, Cloudflare tunnels).
   - Xác minh công khai trên **`https://shop.ducnamdev.site`** và **`https://retail.ducnamdev.site`** bằng trình duyệt thật.

---

## 5. Báo Cáo Bàn Giao Cuối Cùng

Báo cáo đầy đủ, trung thực:
1. Tổng số danh mục và tổng số sản phẩm trước -> sau mở rộng (chi tiết 54 loại sản phẩm mới theo từng nhóm hàng).
2. Kết quả tạo & kiểm duyệt 54 ảnh sản phẩm + 3 icon danh mục bằng **Nano Banana** (kèm đường dẫn manifest `data/commerce/expansion_54_nanobanana_manifest.json`).
3. Kết quả nhập tồn kho Kho tổng & 5 cơ sở Hà Nội, khai giá vốn `WAC`, cấu hình Nhà cung cấp và kết quả đối soát `reconcile_inventory.py`.
4. Danh sách file tạo/sửa, các lệnh đã chạy, kết quả `pytest` / `build` / trình duyệt thật trên cả Local và `https://shop.ducnamdev.site` & `https://retail.ducnamdev.site`.
