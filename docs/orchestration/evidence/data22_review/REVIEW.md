# Kiểm tra độc lập Retail Student Pack v2 — 2026-11-24

**Kết luận:** Đúng cấu trúc nhập hiện tại và cân bằng dữ liệu; cần hiệu chỉnh tính hợp lý của giá, cách so tháng và bổ sung một số kịch bản tồn kho trước khi dùng làm bộ chính cho đồ án. Chưa nhập vào DB, chưa chạy HTTP E2E hoặc huấn luyện dự báo trên bộ này.

## Đầu vào và giải nén

- ZIP gốc: `C:/Users/vuduc/Downloads/retail_student_pack_v2.zip`, 2.433.175 bytes.
- SHA-256: `58c3d5cb54ca7119c129d79c497d3175467fb637f70cf3177e7f7b11f629b97a`, khớp báo cáo người dùng cung cấp.
- Đã kiểm CRC, đường dẫn/symlink/trùng tên/kích thước trước khi giải nén bản riêng tại `D:/luufilecode/DoAnTotNghiep/tmp/data22-review-58c3d5cb54ca/retail_student_pack_v2`.
- 95 archive entries, 94 tệp được liệt kê trong SHA256SUMS khớp checksum; SHA256SUMS không tự hash chính nó. Script và validation report ngoài ZIP khớp byte với bản trong ZIP.
- Không thực thi script tải về trong lượt này. Đã đọc phần sinh/kiểm dữ liệu và kiểm AST imports/calls; không thấy lệnh mạng, eval/exec, shell hoặc xóa thư mục trong các kiểm tra đã thực hiện. Đây không phải chứng minh an toàn tuyệt đối.

## Kết quả tự kiểm, không dựa vào chữ PASS của báo cáo đính kèm

| Hạng mục | Kết quả đo lại |
|---|---:|
| Lịch sử | 730 ngày liên tục, 2024-11-24..2026-11-23 |
| Sales parts | 27, tất cả dưới 1 MiB và <=5.000 dòng |
| Đơn hàng | 40.730 |
| Dòng bán | 125.163 |
| Số lượng bán | 180.126 |
| Doanh thu | 5.796.427.300 VND |
| Sản phẩm | 120, gồm 114 active/6 inactive |
| Snapshot tồn | 360 dòng, tổng 4.011 |
| Sổ vận động | 125.558 dòng, 19.435 cặp chuyển kho |

- Gọi bộ đọc Python hiện hành `parse_and_validate_sales_csv` cho cả 27 phần: hợp lệ, không warning, không trùng đơn giữa các phần. Products và Inventory cũng qua parser thật của dự án bằng profile trong bộ nhớ, không kết nối DB.
- Nhóm/số lượng/doanh thu Sales khớp daily reference. Tự replay từng bước ledger, không âm, số bán theo địa điểm khớp order mapping và tồn cuối khớp snapshot; các cặp chuyển kho cân bằng.
- Parser QA thực đo: duplicate 30 đơn bỏ qua; conflict 20 đơn; file mixed có 1 conflict/2 đơn mới và không hợp lệ; giá 0 hợp lệ với 1 warning. Đây là kiểm parser, không chứng minh transaction DB atomicity.
- Chưa tự chạy lại hai lần generator tại máy này; tính tái lập hiện mới có báo cáo bên ngoài. Chưa chạy đủ 45 fixtures với HTTP/DB; không báo các bước này PASS.

## Những điểm cần sửa cho mục tiêu sát nghiệp vụ

1. **Giá sinh theo khoảng danh mục, chưa gắn quy cách cụ thể.** Quan sát trong master cuối kỳ:

   | Sản phẩm | Giá hiện có (VND) |
   |---|---:|
   | Nước tinh khiết 500ml | 13.500 |
   | Nước tinh khiết 1,5l | 7.500 |
   | Sữa tươi hộp 180ml | 29.000 |
   | Sữa tươi hộp 1l | 8.700 |
   | Gạo thơm túi 1kg | 168.400 |
   | Gạo thơm túi 5kg | 126.500 |

   Với tên hàng không mô tả phân hạng/brand khác nhau, các quan hệ quy cách này chưa hợp lý. Đây là đánh giá nhất quán nội bộ và giả định giá phục vụ mô phỏng, chưa phải khảo sát giá thị trường. Sửa cơ chế sinh theo từng sản phẩm/quy cách và tái tạo toàn bộ price history, sales, reference, expected results, manifest/checksums; không sửa vài ô CSV rồi giữ tổng cũ.

2. **Chưa phủ đầy đủ cảnh báo tồn:** 6 sản phẩm hết tồn toàn chuỗi đều inactive; không có active hết hàng và không có trường hợp tồn toàn chuỗi cao/không bán 30 ngày theo profile. Bổ sung scenario/fixture cô lập có ledger chứng minh để test; không sửa tồn cuối bản chính bằng tay nhằm ép UI có cảnh báo.
3. **So tháng thiếu ngày:** 2024-11 chỉ có 7/30 ngày, 2026-11 có 23/30 ngày. Profile đang đưa tỷ lệ tháng đầy đủ so với tháng thiếu vào phân phối tăng trưởng (cực đại khoảng 328%). Cần coverage metadata và loại so sánh không cùng mức bao phủ khỏi chỉ số MoM chuẩn, giữ nguyên doanh thu quan sát thực của từng tháng.
4. **Bẫy namespace khi tích hợp:** `SalesImportWorker._claim_next_job` hiện truy vấn hàng đợi toàn DB, chưa lọc source namespace. Không chạy hai worker chung DB nhưng khác namespace/thư mục dữ liệu mà chưa kiểm soát việc claim job. Task tích hợp phải dùng DB test cô lập, đồng thời xử lý/kiểm chứng giới hạn worker trước khi staging nguồn mới trong DB app.
5. Giới hạn nghiên cứu: demand mới và price đang dùng các giả định tổng hợp, không bảo đảm đại diện thị trường; không được diễn giải kết quả ML thành hiệu năng doanh nghiệp thật.

## Đã chạy và bước tiếp

- Đã chạy `git status --short`, đọc/tra source và báo cáo bằng PowerShell/rg; thực thi `services/api/.venv/Scripts/python.exe tmp/data22_review/audit_pack.py` với exit 0 ở lần cuối. Kết quả chi tiết: `INDEPENDENT_REVIEW.json`.
- Chỉ tạo bản giải nén, audit script trong `tmp/` và tài liệu/bằng chứng. Không sửa ZIP/script gốc, DB, env, tài khoản, Gold hay model active.
- Bước tiếp theo: một agent thực hiện DATA-23 để sửa bản sao generator, tạo v2.1, kiểm chứng, nhập vào nguồn riêng và cập nhật dự báo/UI theo các gate. Không yêu cầu người dùng tự giải nén hoặc tìm dữ liệu doanh nghiệp thật.
