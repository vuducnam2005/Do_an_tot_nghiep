# ĐỀ XUẤT Ý TƯỞNG & CHỨC NĂNG ĐỒ ÁN TỐT NGHIỆP (BẢN NGẮN GỌN GỬI GVHD DUYỆT)

- **Đề tài:** Xây dựng hệ thống hỗ trợ phân tích dữ liệu và ra quyết định trong kinh doanh bán lẻ tích hợp trí tuệ nhân tạo (**Bán Lẻ Thông Minh**)
- **Sinh viên thực hiện:** Vũ Đức Nam · **Ngày lập:** 16/12/2026
- **Địa chỉ chạy thử:** `https://retail.ducnamdev.site` (Quản trị & Phân tích) · `https://shop.ducnamdev.site` (Website bán hàng)
- **Bản Word có kèm sơ đồ kiến trúc & 8 ảnh giao diện:** `docs/DE_CUONG_Y_TUONG_DO_AN_DUYET_GVHD.docx`

---

## 1. Ý tưởng chính

Các cửa hàng tạp hóa và chuỗi bán lẻ vừa và nhỏ thường gặp tình trạng dữ liệu bán hàng rời rạc, nhập hàng theo cảm tính, khó biết mặt hàng nào sắp hết hay cận hạn, còn kênh bán online lại tách rời tồn kho.

**Bán Lẻ Thông Minh** giải quyết bài toán này bằng một **hệ thống khép kín dùng chung một nguồn dữ liệu duy nhất**: kết nối xuyên suốt từ bán hàng tại quầy và website bán hàng → kiểm tra làm sạch dữ liệu → quản lý kho đa chi nhánh → phân tích và chấm điểm sức khỏe cửa hàng → dự báo nhu cầu → gợi ý nhập/chuyển hàng → trợ lý AI giải thích số liệu có kiểm tra chéo chống sai số. Mọi đề xuất đều để **người quản lý xem xét và duyệt cuối cùng**.

## 2. Kiến trúc tổng thể (3 tầng)

1. **Giao diện người dùng (3 đối tượng tách riêng):** Web Quản lý & Phân tích (`retail.ducnamdev.site`), Website Bán hàng cho khách (`shop.ducnamdev.site`) và khung Ứng dụng điện thoại nhân viên.
2. **Hệ thống xử lý trung tâm (dùng chung):** Kiểm soát đăng nhập, phân quyền theo vai trò và chi nhánh; gồm 4 khối: *Vận hành & Bán hàng*, *Phân tích & Báo cáo*, *Dự báo & Hỗ trợ quyết định*, *Trợ lý AI có kiểm chứng*.
3. **Lưu trữ & Dịch vụ kết nối:** Tách dữ liệu vận hành hằng ngày với kho dữ liệu phân tích 3 lớp (gốc → làm sạch tách lỗi → tổng hợp), kho mô hình dự báo/tệp đính kèm, dịch vụ AI ngôn ngữ, bản đồ mở miễn phí và thanh toán QR.

## 3. Tóm tắt các chức năng chính

| Nhóm chức năng | Nội dung chính | Trạng thái |
|---|---|---|
| **1. Tổng quan & Phân tích** | Bảng tổng quan tự thay đổi theo vai trò (Chủ / Quản lý / Nhân viên), Cố vấn kinh doanh 5 góc nhìn, chấm điểm sức khỏe cửa hàng, xem lãi gộp theo quyền. | Đã làm |
| **2. Bán hàng & Làm sạch dữ liệu** | Tạo đơn tại quầy, tra cứu lịch sử đơn, nhập tệp Excel/CSV theo 2 bước chống trùng, tự tách riêng dòng lỗi thay vì xóa âm thầm. | Đã làm |
| **3. Sản phẩm, Kho & Mua hàng** | 300 sản phẩm, 5 cơ sở Hà Nội + 1 kho trung tâm, sổ kho theo chứng từ (không âm kho), quản lý lô & hạn dùng, mua hàng, trả hàng, chốt doanh thu cuối ngày. | Đã làm |
| **4. Dự báo nhu cầu** | Dự báo doanh thu, sản lượng, số đơn cho 7/14/30 ngày tới kèm vùng dao động tham khảo và bảng so sánh sai số thực tế. | Đã làm |
| **5. Hỗ trợ quyết định & Kịch bản** | Cảnh báo hàng bán tốt sắp hết / tồn lâu / cận hạn, gợi ý điều chuyển & nhập hàng, thử trước kịch bản giá/ngân sách, quy trình phê duyệt. | Đã làm |
| **6. Trợ lý AI có kiểm chứng** | Hỏi đáp số liệu bằng tiếng Việt theo quyền người dùng, kèm dẫn chứng và tự đối chiếu lại con số để chặn câu trả lời lệch dữ liệu. | Đã làm |
| **7. Báo cáo & Xuất tệp** | Xem trước báo cáo theo ngày/sản phẩm/chi nhánh/tồn kho; xuất Excel nhiều trang có biểu đồ, xuất CSV và in PDF. | Đã làm |
| **8. Website bán hàng & CSKH** | Website `shop.ducnamdev.site` dùng chung tồn kho, giữ hàng 15 phút, nhận tại quầy hoặc giao tận nơi có bản đồ tự tính phí (miễn phí 5 km), QR chuyển khoản đối soát tay, nhắn tin CSKH và quản lý website. | Đã làm |
| **9. Trao đổi nội bộ & Bảo mật** | Chat giữa Chủ – Quản lý – Nhân viên (nhắn riêng, nhóm cửa hàng, thông báo), phân quyền theo chi nhánh, đăng nhập 2 lớp, ghi nhật ký thao tác và sao lưu. | Đã làm |
| **10. Phần mở rộng** | Khung ứng dụng điện thoại nhân viên (10 màn hình), khung cổng thanh toán tự động, thử nghiệm chạy AI trực tiếp trên máy chủ riêng. | Dựng khung / Nghiên cứu |

> **Ghi chú dữ liệu & giới hạn:** Hệ thống hiện chạy trên **bộ dữ liệu mô phỏng 2 năm** (`41.136` đơn hàng, `300` sản phẩm, `5` cơ sở Hà Nội + `1` kho trung tâm) để phát triển và kiểm thử; chưa có dữ liệu doanh nghiệp thật nhưng sẵn sàng nhập tệp thật khi có. Chủ động không làm sàn nhiều nhà bán, hóa đơn điện tử thuế hay kế toán tổng hợp.

## 4. Xin ý kiến Giảng viên hướng dẫn duyệt

1. **Phạm vi báo cáo:** `[ ]` Trọng tâm Phân tích – Dự báo – Quyết định – AI, lấy Vận hành & Website làm nguồn dữ liệu khép kín *(Đề xuất)* · `[ ]` Chỉ làm khối Web phân tích & AI · `[ ]` Trình bày cả 3 giao diện.
2. **Dữ liệu dự báo:** `[ ]` Dùng bộ mô phỏng hiện tại là phù hợp · `[ ]` Bổ sung thêm 1 bộ dữ liệu công khai để đối chứng.
3. **Thử nghiệm AI:** `[ ]` Làm thêm so sánh AI trực tuyến với AI chạy trên máy chủ riêng · `[ ]` Không bắt buộc, tập trung hoàn thiện luồng hiện có.
