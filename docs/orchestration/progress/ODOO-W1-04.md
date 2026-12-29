# ODOO-W1-04: đơn online vào doanh thu và báo cáo đúng một lần

- **Ngày:** 2026-12-22 (Asia/Ho_Chi_Minh)
- **Phạm vi:** DATA-02 trong [ODOO_GAP_AUDIT.md](../../audits/ODOO_GAP_AUDIT.md), mục W1-04 và phần chính của W4-03 trong [ODOO_ADOPTION_PLAN.md](../../audits/ODOO_ADOPTION_PLAN.md).
- **Trạng thái:** đã triển khai, bản `20261222-odoo-w1-04b`, cơ sở dữ liệu `20270101_0065`. Chưa commit, chưa `git push`.
- **Nguồn quy tắc:** Odoo Community 20.0, chỉ đọc mã. Không cài Odoo, không chép mã hay giao diện.
- **Dữ liệu:** `DEMO_SYNTHETIC_DATA`.

## 1. Lỗi đã sửa

| Trước | Sau |
| --- | --- |
| Đơn online hoàn tất có tạo giao dịch bán nhưng báo cáo không bao giờ được cập nhật | Mỗi đơn tạo đúng một yêu cầu cập nhật báo cáo |
| Đơn hoàn tất từ 00:00 đến 06:59 bị tính vào ngày hôm trước | Tính theo ngày Việt Nam |
| Trả hàng online không giảm doanh thu | Có phiếu trả riêng, giảm doanh thu thuần đúng một lần |
| Giao dịch online gắn nhãn nguồn khác với nhãn tiến trình nền tìm, nên có xếp hàng cũng không được xử lý | Dùng chung một nhãn |
| Đơn đã chuyển sang hoàn tiền trước khi được ghi nhận thì mất khỏi doanh thu mà không báo; thiếu tài khoản nhân viên cũng bị coi là xong | Vẫn được ghi nhận, hoặc giữ lại để thử lại |

Hai lỗi cuối được tìm thấy khi viết test.

## 2. Luồng cập nhật và chống trùng

1. Đơn đủ điều kiện hoàn tất thì tạo giao dịch bán, tăng phiên bản dữ liệu và xếp một việc cập nhật. Cả ba nằm trong **cùng một lần ghi**.
2. Tiến trình nền có sẵn (`SalesImportWorker`) tạo bộ số liệu mới. Yêu cầu của người dùng không phải chờ bước này.
3. Bộ mới đạt kiểm tra thì mới thay bộ đang dùng. Nếu lỗi, bộ cũ giữ nguyên.
4. Bấm lại, gửi lại thông báo thanh toán, chạy lại hoặc khởi động lại tiến trình đều không tạo thêm giao dịch hay doanh thu.

Mã chính: `services/api/app/modules/sales/publication.py`.

| Trạng thái trên màn hình | Khi nào |
| --- | --- |
| Đã ghi nhận giao dịch | Đơn đã vào sổ bán, chờ cập nhật |
| Đang cập nhật báo cáo | Có việc đang chờ hoặc đang chạy |
| Báo cáo đã cập nhật | Phiên bản dữ liệu đã được công bố |
| Cập nhật chưa hoàn tất | Có thay đổi nhưng không có việc nào đang chạy |
| Cập nhật báo cáo bị lỗi | Lần gần nhất thất bại, có nút **Thử cập nhật lại** |

Nút cập nhật cần quyền `sales:import`. Nút chỉ xếp hàng một lần dựng lại, không thêm giao dịch.

## 3. Ngày Việt Nam

- `services/api/app/core/business_time.py` là nơi đổi sang `Asia/Ho_Chi_Minh`. Mốc giờ UTC đã lưu không bị sửa.
- Đã kiểm tra 00:30, 06:59, 07:00, 23:59 và 00:00 ngày hôm sau.
- Thanh trạng thái tách riêng thời điểm cập nhật, ngày bán mới nhất và ngày trả hàng mới nhất.
- **Chưa đổi:** một số chỗ không liên quan doanh thu vẫn dùng ngày UTC, gồm nhãn lô nhập sản phẩm, ngày tạo sản phẩm, và kỳ tính phí thuê bao.

## 4. Trả hàng và doanh thu thuần

- Dòng bán gốc không bị sửa. Phiếu trả dùng giá đã bán và giá vốn đã ghi ở W1-03.
- **Doanh thu thuần của kỳ = tổng bán trong kỳ − hàng trả có ngày trả trong kỳ.**
- Thẻ chính vẫn là **Tổng doanh thu**, bên dưới có "Hàng trả lại" và "Doanh thu thuần". Thẻ Tổng quan trước đây ghi nhầm số gộp là "Doanh thu thuần" nên đã đổi tên.
- Hàng nguyên vẹn, hàng hỏng và tiền hoàn giữ ba trạng thái riêng. Hàng hỏng không vào tồn bán được, giá vốn vẫn là khoản lỗ.
- Bộ số liệu cũ chưa có phần trả hàng thì hiển thị "chưa có", không hiển thị 0.
- Các giả định chờ xác nhận nằm ở mục 37 của [UNCONFIRMED_REQUIREMENTS.md](../../UNCONFIRMED_REQUIREMENTS.md).

## 5. Các màn hình dùng chung một bộ số liệu

- Tổng quan, Phân tích, Báo cáo, Dự báo, Cố vấn và Hỗ trợ quyết định cùng đọc bộ đang công bố. Ngữ cảnh của trợ lý AI cũng vậy.
- Tệp Excel và CSV có cùng ba số tổng bán, trả lại, thuần như bản xem trước.
- Từ Tổng doanh thu mở được danh sách đơn với cùng bộ lọc. Từ đơn online xem được trạng thái báo cáo và mở phiếu trả.

### Sự cố phát hiện sau khi triển khai

Lần công bố đầu tiên trên máy chủ làm **dự báo tổng doanh thu tạm ngừng khoảng 7 phút** (17:41 đến 17:48).

- **Nguyên nhân:** mô hình tổng so cả mã lần công bố, nên coi bộ mới là "khác nguồn" dù số bán y hệt. Các phần dự báo khác chỉ so nội dung nên không bị.
- **Đã sửa** ở bản `w1-04b`: mô hình tổng cũng so theo nội dung bán hàng. Số bán đổi thì dự báo cũ vẫn bị chặn như trước.
- **Ba test cũ** mô phỏng "nguồn đã đổi" bằng cách chỉ đổi mã. Nay chúng đổi cả nội dung, kết quả mong đợi giữ nguyên. Có thêm một test cho trường hợp công bố lại.

## 6. File chính và migration

| Nhóm | File |
| --- | --- |
| Migration | `20270101_0065_online_returns_in_revenue.py`: chỉ thêm, không sửa dữ liệu cũ; hạ xuống vẫn giữ dữ liệu |
| Mới ở API | `sales/publication.py`, `finance/online_returns.py`, `analytics/returns.py`, `core/business_time.py` |
| Sửa ở API | `commerce/fulfillment_service.py`, `sales/worker.py`, `data_pipeline/aggregation/gold.py`, `analytics/*`, `metrics/*`, `advisor/*`, `finance/*`, `ml/{source,repository}.py`, `ops/telemetry.py` |
| Mới ở web | `report-data-status-bar.tsx`, `revenue-after-returns.tsx`, `order-report-status.tsx` |
| Đối soát | `scripts/list_commerce_reconciliation.py` có thêm các danh mục về doanh thu và trả hàng online; chỉ đọc |

Cửa hàng trực tuyến (`apps/storefront`) không đổi mã.

## 7. Kiểm thử

| Bộ | Kết quả |
| --- | --- |
| Test mới cho gói này | 20/20 đạt, cùng 1 test mới cho dự báo |
| Toàn bộ API | Lần chạy đầy đủ: 619/642 đạt, 23 trượt. Sau khi sửa và chạy lại từng ca: **còn 15 trượt, đều có từ trước W1-04** |
| Dự báo, đề xuất, AI sau lần sửa cuối | 121/121 đạt |
| Web | Kiểu dữ liệu và bản dựng đạt; lint 0 lỗi, 7 cảnh báo cũ; unit 159/160, 1 trượt có từ trước |
| Cửa hàng trực tuyến | Không chạy vì không đổi mã |

Toàn bộ API **không** được chạy lại một lượt sau lần sửa dự báo; chỉ chạy lại các nhóm liên quan.

**Tám ca trượt đã xử lý:**

| Ca | Nguyên nhân |
| --- | --- |
| 3 ca kiểm tra sức khỏe hệ thống | Lỗi của gói này: quên cập nhật mốc phiên bản dữ liệu, hệ thống sẽ báo "suy giảm". Đã sửa trước khi triển khai |
| 1 ca danh sách đối soát | Test so theo vị trí trong khi danh sách có thêm mục trống. Nay so theo tên, vẫn đòi mọi mục khác phải trống |
| 4 ca (`test_launcher_env` 2, `test_last_admin…`, `test_postgres_integration_suite…`) | Máy quá tải khi chạy song song; đạt khi chạy riêng |

15 lỗi cũ là đúng danh sách ở mục 7 của [ODOO-W1-03.md](ODOO-W1-03.md) (không tính ca web). Không ca nào làm sai tiền, kho hoặc cho vượt quyền.

**Trình duyệt, dữ liệu cô lập, máy tính và điện thoại:**

- Đủ chu trình: đang cập nhật → lỗi → bấm thử lại → xong. Trong lúc lỗi số cũ giữ nguyên, xong thì trang tự đổi từ 840.000 ₫ sang 1.080.000 ₫, trả lại 120.000 ₫, thuần 960.000 ₫.
- Các màn hiện khối doanh thu cho cùng một số. Không tràn ngang, không có từ kỹ thuật.
- Tài khoản xem và nhân viên chi nhánh không thấy nút cập nhật; API chặn phần ngoài quyền.
- Một lần `/api/v1/reports/workspace` trả 503 khi mở nhiều trang cùng lúc; gọi lại 24 lần không lặp lại. Chưa rõ nguyên nhân.

**Ảnh:** [cập nhật lỗi](../evidence/odoo_w1_04/tong-quan-cap-nhat-loi.jpg) ([điện thoại](../evidence/odoo_w1_04/tong-quan-cap-nhat-loi-dien-thoai.jpg)) · [đã cập nhật](../evidence/odoo_w1_04/tong-quan-da-cap-nhat.jpg) · [báo cáo theo ngày](../evidence/odoo_w1_04/bao-cao-theo-ngay.jpg) · [theo sản phẩm](../evidence/odoo_w1_04/bao-cao-san-pham.jpg) · [đơn online](../evidence/odoo_w1_04/don-online-trang-thai-bao-cao.jpg) · [phiếu trả](../evidence/odoo_w1_04/phieu-tra-don-online.jpg)

## 8. Triển khai

- **Địa chỉ:** `https://retail.ducnamdev.site`. API `20261222-odoo-w1-04b`, web `20261222-odoo-w1-04`. Cửa hàng giữ bản `20261222-odoo-w1-02`.
- **Sao lưu:** `D:\RetailBackups\pre_20261222-odoo-w1-04\retail_decision_ai.dump`, khớp mã băm.
- **Diễn tập trên bản sao:** khôi phục được; migration lên, xuống, lên đạt; bấm cập nhật hai lần chỉ tạo một lần công bố, mất 2,3 giây; **bản cũ đọc được bộ số liệu mới**.
- **Dữ liệu trước và sau:** 4.500 đơn, 20.806 dòng, 2.453.812.960 ₫ đã thu, 3.671.875 đơn vị tồn, 32.578 dòng sổ kho không đổi.
- **Công bố trên máy chủ:** phiên bản 33 → 34, doanh thu giữ 2.430.692.960 ₫, trả lại 0 ₫.
- **Truy cập:** 8 trang nội bộ khi chưa đăng nhập đều về `/login`; API trạng thái trả 401. Đọc thử trong API: tài khoản xem bị chặn ở danh sách đơn.
- **Sức khỏe:** `READY`, lược đồ khớp, nhật ký không có lỗi 500. Không dịch vụ nào khác bị khởi động lại; 9router vẫn chạy.
- **Chưa kiểm tra trên máy chủ:** thao tác sau đăng nhập, và một đơn online thật đi hết luồng, vì sẽ tạo giao dịch thật.

### Quay lui

Hạ migration trước, rồi chạy lại bản cũ. Không khôi phục từ bản sao lưu, vì sẽ mất giao dịch mới.

```powershell
docker exec retail_ai_api python -m alembic downgrade 20261231_0064
```

```powershell
docker compose -p infra --env-file C:\Deploy\retail-decision-ai\.env.deploy.local -f D:\RetailReleases\20261222-odoo-w1-03b\retail-decision-ai-source\infra\compose.deploy.yml -f D:\RetailReleases\20261222-odoo-w1-03b\retail-decision-ai-source\infra\compose.release.override.yml -f C:\ProgramData\RetailDecisionAI\performance\compose.performance.override.yml up -d --no-deps --no-build --force-recreate api web
```

Sau đó chép `current-release.pre.json` trong thư mục sao lưu về `C:\Deploy\retail-decision-ai\current-release.json`.

### Máy phát triển

Cơ sở dữ liệu local của người dùng chưa được nâng cấp trong gói này. Trước khi chạy mã mới cần `alembic upgrade head` trong `services/api`.

## 9. Giới hạn còn lại

- **Dự báo không tự chạy lại.** Có đơn mới thì số bán đổi, dự báo cũ bị chặn và màn hình báo "cần chạy lại dự báo". Đây là quy tắc có từ trước, nay áp dụng cả cho đơn online. Máy chủ chưa đặt lịch huấn luyện; hai lần chạy gần nhất mất trung bình khoảng 2 giờ.
- Chi tiết khách hàng mới chỉ liệt kê phiếu trả tại quầy. Cảnh báo trả hàng tăng bất thường cũng chỉ tính tại quầy.
- Hoàn tiền không kèm yêu cầu trả hàng không làm giảm doanh thu thuần.
- Nhật ký che nhầm một số mã đơn; `/api/v1/anomalies/overview` trả 503 trước khi kiểm tra đăng nhập khi mất cơ sở dữ liệu. Cả hai có từ trước.

## 10. Chuẩn bị cho W1-05 (INV-01)

- Giữ số lô và hạn dùng khi chuyển kho và khi nhận hàng: một bảng nối và hai cột tùy chọn.
- Ngày so hạn dùng phải lấy từ `core/business_time.py`.
- Chuyển lô không được đổi giá vốn đã ghi ở W1-03 và không tạo doanh thu.
- Ngay sau đó: nhập hàng khách trả bị hỏng vào lô cách ly.
