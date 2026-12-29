# ODOO-W3-02: nhập tệp tồn sau khi đã bán, và lỗi truy vấn thì từ chối

- **Ngày:** 2026-12-24 (Asia/Ho_Chi_Minh)
- **Phạm vi:** RISK-01, RISK-02 trong [ODOO_GAP_AUDIT.md](../../audits/ODOO_GAP_AUDIT.md), mục W3-02 trong [ODOO_ADOPTION_PLAN.md](../../audits/ODOO_ADOPTION_PLAN.md).
- **Trạng thái:** `DEPLOYED_AND_PUBLIC_VERIFIED`, API `20261231-odoo-w3-02`, web giữ `20261230-odoo-w3-01`, chưa commit, chưa `git push`
- **Dữ liệu:** `DEMO_SYNTHETIC_DATA`. Lỗi chỉ được cài trên cơ sở dữ liệu cô lập.

## 1. RISK-01: nhập tệp chốt tồn

**Đã xác nhận là lỗi thật.** Tệp chỉ ghi ngày chốt. Đếm được 48, bán 3 rồi mới xác nhận tệp, hệ thống đặt tồn về 48, tức là cộng trả 3 món đã bán.

Quy tắc mới khi xác nhận tệp:

| Từ ngày chốt đến lúc xác nhận | Kết quả |
| --- | --- |
| Không có nhập, xuất, bán | Nhận như trước |
| Có, nhưng chưa cho biết giờ đếm | Từ chối `INVENTORY_IMPORT_STOCK_MOVED`, nêu tên hàng và cửa hàng |
| Có, và cho biết giờ đếm | Tồn mới = số đếm + nhập − xuất sau giờ đếm. Ví dụ trên ra 45 |
| Có kiểm kê hoặc điều chỉnh tay sau giờ đếm | Từ chối `INVENTORY_IMPORT_CORRECTED_LATER`, cần đếm lại |
| Số đếm ít hơn số đã xuất sau giờ đếm | Từ chối `INVENTORY_IMPORT_COUNT_TOO_LOW` |

- Bị từ chối thì tồn và sổ kho giữ nguyên, và xác nhận lại được cùng tệp đó.
- Bản ghi số chốt vẫn lưu đúng số đã đếm. Lý do trong sổ kho ghi thêm giờ đếm.
- Kiểm tra chạy sau khi khóa tồn, nên lượt bán xảy ra cùng lúc không lọt qua.

API: `POST /api/v1/inventory/imports/{import_id}/commit` nhận thêm trường tùy chọn `counted_at` (có múi giờ, thuộc ngày chốt, không ở tương lai). Nơi gọi cũ gửi `{}` vẫn dùng được. Không có migration.

**Giao diện:** có sẵn cửa sổ nhập tệp (`inventory-import-wizard.tsx`) nhưng không trang nào mở nó, nên chưa làm ô nhập giờ đếm. Muốn mở lại chức năng này thì cần thêm ô đó.

## 2. RISK-02: lỗi truy vấn thì từ chối

Hàm `_load_non_sellable_lot_qty_map` nêu trong audit đã được thay ở gói trước. Hàm hiện tại, `lot_stock_map`, không nuốt lỗi: test ép lỗi đọc bảng lô cho thấy đơn bị từ chối và tồn không đổi.

Quét toàn bộ mã máy chủ tìm chỗ bắt mọi lỗi rồi cho qua quanh các kiểm tra quyền và kho. Đã sửa bốn chỗ:

| Chỗ | Trước | Nay |
| --- | --- | --- |
| `organization/access.py`, lọc cửa hàng theo doanh nghiệp | Lỗi thì bỏ lọc | Lỗi thì dừng |
| `sales/profiles.py`, chọn vùng dữ liệu của doanh nghiệp | Lỗi thì dùng vùng mặc định, tức dữ liệu của doanh nghiệp khác | Lỗi thì dừng |
| `inventory/lot_service.py`, xuất kho theo lô | Không kiểm tra được bảng lô thì vẫn bán mà không trừ lô | Luôn trừ lô |
| `messaging/service.py`, tải tệp báo cáo trong tin nhắn | Thông tin kèm tệp bị hỏng thì cho tải | Từ chối 403 |

Hai chỗ đầu khó xảy ra trên máy chủ hiện tại: chỉ có một doanh nghiệp, và khi truy vấn lỗi thì cơ sở dữ liệu cũng chặn các câu lệnh sau. Vẫn sửa để không phụ thuộc vào điều đó.

**Chưa sửa:** ba màn giải thích bằng AI (cố vấn, xu hướng báo cáo, sức khỏe kinh doanh) vẫn chạy tiếp khi không kiểm tra được hạn mức dùng AI. Việc này chỉ ảnh hưởng số lượt gọi AI, không mở thêm dữ liệu.

## 3. Học từ Odoo

Đọc mã Odoo Community 20.0 tại commit `5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9`. Không chép mã hay giao diện.

- **Lấy:** khi tồn đã đổi sau lúc đếm thì [dừng lại và hỏi](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/stock/models/stock_quant.py#L473-L488), không ghi đè im lặng.
- **Khác:** Odoo cho chọn [giữ số đếm hoặc giữ chênh lệch](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/stock/wizard/stock_inventory_conflict.py#L16-L24). Tệp chốt tồn không có số sổ sách lúc đếm nên không tính được chênh lệch; ở đây hỏi giờ đếm rồi tự cộng trừ giao dịch sau đó.

Quyết định đầy đủ: ADR-V5-15 trong [DECISIONS.md](../../DECISIONS.md). Điểm chờ xác nhận: mục 49 trong [UNCONFIRMED_REQUIREMENTS.md](../../UNCONFIRMED_REQUIREMENTS.md).

## 4. Kiểm thử

Test được viết trước và chạy trên mã cũ để thấy lỗi, rồi mới sửa.

- `tests/inventory/test_snapshot_import_after_count.py`: 9 test.
- `tests/test_errors_close_the_door.py`: 5 test.

**Toàn bộ test máy chủ:** 970 đạt, 18 trượt. Trong 18 test trượt:

- 15 test là lỗi cũ đã ghi ở các gói trước.
- `test_postgres_integration_suite_fails_loudly…` vốn không ổn định.
- Hai test khởi động máy chủ (`tests/ai/test_launcher_env.py`) hết giờ chờ khi máy tải nặng. Chạy riêng lúc máy nhẹ tải thì cả tệp đạt 7/7.

## 5. Phát hành

- Phát hành 2026-12-24, bản API `20261231-odoo-w3-02`. Chỉ khởi động lại API. Web và cửa hàng giữ nguyên bản cũ.
- Sao lưu trước phát hành: `D:\RetailBackups\pre_20261231-odoo-w3-02\` trên PC Server. Đã chạy thử trên bản khôi phục từ sao lưu này.
- Số đơn, tiền, tồn, sổ kho trước và sau giống hệt. Các container khác không khởi động lại. Nhật ký API không có lỗi 5xx.
- Trang công khai mở được; trang quản trị chuyển về đăng nhập khi chưa đăng nhập. Chưa kiểm tra giao diện sau đăng nhập trên máy chủ thật.
- Lui bản: chạy lại image API `20261230-odoo-w3-01`. Không có migration nên không cần hạ cơ sở dữ liệu.
