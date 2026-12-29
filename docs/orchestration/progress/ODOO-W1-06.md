# ODOO-W1-06: lưu bền yêu cầu hoàn tiền trước khi gọi VNPAY

- **Ngày:** 2026-12-22 (Asia/Ho_Chi_Minh)
- **Phạm vi:** ON-06 trong [ODOO_GAP_AUDIT.md](../../audits/ODOO_GAP_AUDIT.md), mục W1-06 trong [ODOO_ADOPTION_PLAN.md](../../audits/ODOO_ADOPTION_PLAN.md).
- **Trạng thái:** đã triển khai, bản `20261222-odoo-w1-06`, cơ sở dữ liệu `20270103_0067`. Chưa commit, chưa `git push`.
- **Nguồn quy tắc:** Odoo Community 20.0 [`_refund`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/payment/models/payment_transaction.py#L828-L850): tạo bản ghi hoàn trước, giữ lại khi gọi cổng lỗi. Không cài Odoo, không chép mã hay giao diện.
- **Dữ liệu:** `DEMO_SYNTHETIC_DATA`. Không có khoản hoàn thật nào được gửi trong lúc làm.

## 1. Lỗi đã sửa

Trước đây hệ thống gọi VNPAY rồi mới lưu. Khi VNPAY không trả lời, lệnh hoàn biến mất khỏi hệ thống dù tiền có thể đã đi. Bấm lại sẽ gửi lệnh thứ hai với mã khác.

Tái hiện trên mã cũ: hai lần bấm cùng khóa, cả hai mất phản hồi, để lại **0 bản ghi, 2 mã yêu cầu, 2 lần gọi cổng**.

Lỗi tìm thêm khi viết test: tra cứu giao dịch gốc sau một lần hoàn trả về số tiền **hoàn**, và mã cũ hiểu nhầm đó là khách trả thiếu tiền. Đã sửa.

## 2. Ba bước xử lý

| Bước | Việc | Trạng thái được lưu |
| --- | --- | --- |
| A | Khóa đơn, kiểm hạn mức, lưu lệnh cùng mã yêu cầu, **commit** | Đã duyệt, chưa gửi |
| B | Đánh dấu "đã gửi, chưa rõ kết quả", **commit**, rồi mới gọi cổng khi không còn giao dịch cơ sở dữ liệu nào mở. Chờ tối đa 20 giây | Chưa xác định kết quả |
| C | Chỉ câu trả lời có chữ ký đúng và khớp số tiền, mã giao dịch mới đổi trạng thái | Đã hoàn, đang xử lý hoặc bị từ chối |

Test chứng minh thứ tự này: ngay lúc cổng giả nhận lệnh, một kết nối cơ sở dữ liệu **khác** đã đọc được bản ghi.

Bước đánh dấu là một lệnh cập nhật có điều kiện. Chỉ một tiến trình nhận được quyền gửi, nên mỗi lệnh rời hệ thống nhiều nhất một lần.

| Dừng ở đâu | Còn lại gì | Làm gì tiếp |
| --- | --- | --- |
| Trước khi lưu | Không có lệnh, không gọi cổng | Tạo lại bình thường |
| Sau khi lưu, trước khi gửi | "Đã duyệt, chưa gửi" | Bấm **Gửi lệnh đã lưu**, dùng lại đúng mã cũ; hoặc hủy lệnh |
| Trong hoặc sau khi gọi | "Chưa xác định kết quả" | Không gửi lại. Đối chiếu trên trang quản lý VNPAY rồi ghi nhận |

## 3. Chống hoàn trùng

- Cùng khóa, cùng nội dung: trả lại lệnh cũ, không gọi cổng lần hai. Cùng khóa, khác nội dung: báo lỗi.
- Còn một lệnh VNPAY chưa rõ kết quả thì không tạo được lệnh VNPAY mới trên cùng giao dịch gốc.
- Hạn mức đếm cả lệnh đã hoàn, chờ gửi, chưa rõ, đang xử lý và chờ chuyển tay. Trần áp ở đơn, ở yêu cầu trả hàng và ở giao dịch gốc.
- Màn hình lấy khóa từ dữ liệu máy chủ, nên bấm đúp, tải lại trang hay mở lại hộp thoại không sinh khóa mới.
- Gửi lại hay đối chiếu không đụng tới kho, doanh thu và giá vốn.

Không cam kết "đúng một lần" với VNPAY, vì giao thức không hỗ trợ. Cam kết ở đây là **gửi nhiều nhất một lần** và không mất dấu.

## 4. Đối chiếu bởi người có quyền

- **Tra cứu giao dịch gốc** chỉ ghi lại câu trả lời, không tự kết luận lệnh hoàn.
- **Ghi nhận kết quả đối chiếu** cần quyền `commerce_refunds:approve`, mật khẩu, mã hai lớp nếu có, và mã chứng từ. Mở sau khi gửi 60 giây.
- Chọn "chưa hoàn" thì hạn mức được trả lại. Hệ thống không tự làm việc này theo thời gian.
- Khoản chuyển khoản ngân hàng không bao giờ đi qua VNPAY. Phải có người xác nhận đã chuyển.

## 5. Khả năng của VNPAY theo tài liệu

Đọc từ [trang tra cứu và hoàn tiền chính thức](https://sandbox.vnpayment.vn/apis/docs/truy-van-hoan-tien/querydr&refund.html).

| Điểm | Tài liệu nói gì |
| --- | --- |
| Mã yêu cầu | Không được trùng trong ngày. Không nói gửi lại cùng mã sẽ được bỏ qua |
| Tra cứu | Theo giao dịch gốc. Không có tra cứu riêng một lệnh hoàn |
| Thông báo hoàn tiền | Không có webhook cho hoàn tiền |
| Trạng thái 05, 06 | Đang xử lý, đã gửi ngân hàng. Chưa phải đã hoàn |

Vì vậy hệ thống không tự gửi lại và không tự kết luận từ tra cứu.

## 6. File chính và migration

| Nhóm | File |
| --- | --- |
| Migration | `20270103_0067_durable_refund_requests.py`: 3 cột mới và một trạng thái mới, không đổi số tiền cũ. Hạ xuống vẫn giữ lệnh, đổi "chưa rõ" thành "đang xử lý" để bản cũ không gửi lại |
| API | `commerce/refund_service.py` (mới), `commerce/{payment_service,admin_router,bank_transfer_service,fulfillment_service,schemas,models}.py`, `ops/telemetry.py` |
| Web | `website-admin/{refunds-section.tsx,refund-helpers.ts}` (mới), `payments-returns-panel.tsx`, `website-admin-workspace.tsx`, `api.ts`, `labels.ts`, `lib/auth/bff.ts` |
| Đối soát | `scripts/list_commerce_reconciliation.py` có thêm 6 danh mục về hoàn tiền, chỉ đọc |

Đường dẫn API mới: `POST /api/v1/commerce/admin/refunds/{id}/send`, `/check`, `/reconcile`. Cửa hàng trực tuyến không đổi mã.

## 7. Kiểm thử

Mọi test dùng cổng thanh toán giả tại máy. Không test nào gọi VNPAY.

| Bộ | Kết quả |
| --- | --- |
| Test mới về lưu bền và chống hoàn trùng | 33/33 đạt trên PostgreSQL thật |
| Thương mại điện tử, VNPAY, chuyển khoản, giá vốn, tài chính | Đạt hết |
| Toàn bộ API | 690/705 đạt, 15 trượt |
| Web | Kiểu dữ liệu và bản dựng đạt; lint 0 lỗi, 7 cảnh báo cũ; unit 165/166 |
| Cửa hàng trực tuyến | Không chạy vì không đổi mã |

15 ca API và 1 ca web trượt đều có từ trước, đúng danh sách ở mục 7 của [ODOO-W1-03.md](ODOO-W1-03.md). Bộ API được chia thành nhiều nhóm chạy song song trên cùng một bản mã.

Các tình huống lỗi đã thử: hết giờ chờ, đứt kết nối, lỗi 500, nội dung không đọc được, sai chữ ký, sai số tiền, tiến trình dừng trước và trong lúc gọi, hai người bấm cùng lúc, hai khoản hoàn khác nhau cùng lúc, câu trả lời lặp lại hoặc đến muộn.

**Trình duyệt, dữ liệu và cổng thanh toán giả cô lập, máy tính và điện thoại:**

- Mất phản hồi: hiện "Chưa xác định kết quả, đang chờ kiểm tra". Bấm đúp, tải lại trang và tạo lại đều không sinh lệnh mới; cổng chỉ nhận **1** lệnh.
- Đối chiếu, gửi lệnh đã lưu, hủy lệnh chưa gửi và hoàn chuyển khoản đều chạy đúng.
- Mật khẩu không nằm trong bộ nhớ trình duyệt. Không tràn ngang.

**Ảnh:** [lệnh chưa gửi](../evidence/odoo_w1_06/lenh-hoan-chua-gui.jpg) · [chưa rõ kết quả](../evidence/odoo_w1_06/chua-xac-dinh-ket-qua.jpg) ([điện thoại](../evidence/odoo_w1_06/chua-xac-dinh-ket-qua-dien-thoai.jpg)) · [ghi nhận đối chiếu](../evidence/odoo_w1_06/ghi-nhan-doi-chieu.jpg) ([điện thoại](../evidence/odoo_w1_06/ghi-nhan-doi-chieu-dien-thoai.jpg)) · [sau khi xử lý](../evidence/odoo_w1_06/sau-khi-xu-ly.jpg)

## 8. Triển khai

- **Địa chỉ:** `https://retail.ducnamdev.site`. Cửa hàng `https://shop.ducnamdev.site` giữ bản `20261222-odoo-w1-02`.
- **Sao lưu:** `D:\RetailBackups\pre_20261222-odoo-w1-06\retail_decision_ai.dump`, khớp mã băm, khôi phục thử được.
- **Diễn tập trên bản sao:** thêm một lệnh hoàn "chưa rõ kết quả" rồi hạ migration, đọc bằng bản cũ, nâng lại. Lệnh và mã yêu cầu còn nguyên ở mọi bước.
- **Dữ liệu trước và sau không đổi:** 4.500 đơn, 20.806 dòng, 2.453.812.960 ₫ đã thu, 3.671.875 đơn vị tồn, 32.578 dòng sổ kho.
- **Truy cập:** các trang nội bộ khi chưa đăng nhập đều về `/login`; cửa hàng trả 200. Ba đường dẫn hoàn tiền mới trả 401 khi chưa đăng nhập; tài khoản xem bị chặn 403.
- **Sức khỏe:** `READY`, nhật ký không có lỗi 500, không có khóa bí mật hay mật khẩu. Không dịch vụ nào khác bị khởi động lại; 9router vẫn chạy.
- **Cấu hình thanh toán giữ nguyên:** VNPAY sandbox và thật đều đang tắt.
- **Dữ liệu cũ:** máy chủ chưa có lệnh hoàn nào; cả 14 danh mục đối soát đều bằng 0.
- **Chưa kiểm tra trên máy chủ:** thao tác hoàn tiền sau đăng nhập, vì sẽ tạo khoản hoàn thật.

### Quay lui

Hạ migration trước, rồi chạy lại bản cũ. Lệnh hoàn mới vẫn còn. Không khôi phục từ bản sao lưu, vì sẽ mất giao dịch và lệnh hoàn mới.

```powershell
docker exec retail_ai_api python -m alembic downgrade 20270102_0066
```

```powershell
docker compose -p infra --env-file C:\Deploy\retail-decision-ai\.env.deploy.local -f D:\RetailReleases\20261222-odoo-w1-05\retail-decision-ai-source\infra\compose.deploy.yml -f D:\RetailReleases\20261222-odoo-w1-05\retail-decision-ai-source\infra\compose.release.override.yml -f C:\ProgramData\RetailDecisionAI\performance\compose.performance.override.yml up -d --no-deps --no-build --force-recreate api web
```

Sau đó chép `current-release.pre.json` trong thư mục sao lưu về `C:\Deploy\retail-decision-ai\current-release.json`.

Nếu quay lui khi còn lệnh "chưa rõ kết quả", bản cũ hiện chúng là "đang xử lý" và không có nút đối chiếu. Hãy đối chiếu trước nếu có thể.

### Máy phát triển

Cơ sở dữ liệu local của người dùng chưa được nâng cấp. Trước khi chạy mã mới cần `python -m alembic upgrade head` trong `services/api`.

## 9. Giới hạn còn lại

- **Chưa thử với VNPAY thật**, kể cả sandbox: máy chủ chưa cấu hình cổng và gói này không bật cổng. Trước khi bật cần thử một lần hoàn trong sandbox.
- Tài liệu VNPAY không ghi đơn vị số tiền ở trang hoàn tiền. Hệ thống giữ cách nhân 100 như lúc thanh toán; cần xác nhận khi thử sandbox.
- Lệnh chưa rõ kết quả cần người xử lý. Hệ thống chỉ hiện số đếm và cảnh báo trong trang quản trị, chưa gửi email hay tin nhắn.
- Các ngưỡng 60 giây và 3 ngày là giả định, ghi ở mục 39 của [UNCONFIRMED_REQUIREMENTS.md](../../UNCONFIRMED_REQUIREMENTS.md).
