# Hướng Dẫn Sử Dụng: Không Gian Quản Lý Cửa Hàng & Kênh Trao Đổi Nội Bộ

Tài liệu hướng dẫn ngắn gọn bằng tiếng Việt phổ thông dành cho **Chủ doanh nghiệp / Quản lý điều hành**, **Quản lý cửa hàng** và **Nhân viên cửa hàng** trên hệ thống **Bán Lẻ Thông Minh** (`https://retail.ducnamdev.site`).

---

## 1. Bàn điều hành theo đúng vai trò (`/dashboard`)

### Dành cho Chủ doanh nghiệp / Người điều phối chuỗi
- Xem đầy đủ chỉ số toàn chuỗi (Doanh thu thuần, Số đơn, Sản lượng, AOV, Lãi gộp, Biên lãi gộp), xu hướng, cơ cấu nhóm hàng/kênh bán và xuất **Báo cáo tổng quan Excel**.
- Ngay trên Dashboard có khối **Tình hình vận hành từng cửa hàng hôm nay**:
  - Nhận diện nhanh cửa hàng nào **chưa gửi chốt sổ**, có **đề xuất chờ duyệt**, **hàng sắp thiếu** hoặc **lô cận hạn/quá hạn**.
  - Bấm **Nhắn quản lý** trên từng thẻ cửa hàng để mở thẳng hội thoại 1:1 với quản lý cửa hàng đó.
  - Bấm **Xem vận hành** để mở trực tiếp màn hình đối soát chốt sổ và duyệt đề xuất (`/branch-ops`).

### Dành cho Quản lý cửa hàng (`branch_manager`)
- Ngay sau khi đăng nhập, màn hình tự động khóa vào đúng cửa hàng bạn phụ trách (nếu quản lý nhiều cửa hàng, có thể chuyển cửa hàng ở bộ lọc; nếu chưa được phân công cửa hàng, hệ thống báo rõ cần liên hệ quản trị cấp quyền và không tự mở số liệu toàn chuỗi).
- Thanh thao tác nhanh ngay đầu không gian cửa hàng:
  1. **Chốt sổ** — mở phiếu chốt doanh thu cuối ngày (`/branch-ops?tab=closings`).
  2. **Tạo đề xuất** — lập đề xuất nhập hàng, điều chuyển, đổi giá hoặc xử lý hàng cận hạn/hư hỏng (`/branch-ops?tab=requests`).
  3. **Nhắn chủ doanh nghiệp** — mở nhanh hội thoại trực tiếp với chủ doanh nghiệp (`/messages`).
  4. **Xuất báo cáo** — tải báo cáo tổng quan Excel đúng phạm vi cửa hàng.
- Ba khối tổng hợp ngắn gọn ngay trên màn hình:
  - **Việc cần làm hôm nay:** gom theo mức ưu tiên (chưa chốt sổ, chốt sổ cần giải trình, đề xuất đang chờ/bị trả lại, hàng sắp thiếu, lô cận hạn/quá hạn, việc được giao và tin nhắn/thông báo chưa phản hồi). Bấm từng mục để đi thẳng tới nơi xử lý.
  - **Tồn kho & Hạn dùng:** tách rõ **ngày đánh giá tồn thực tế** với **kỳ doanh thu**. Nếu còn tồn kho chưa gắn lô/hạn dùng, hệ thống hiển thị rõ số lượng chưa gắn lô và không suy diễn là không có hàng cận hạn.
  - **Đề xuất & Trao đổi gần đây:** theo dõi nhanh phản hồi phê duyệt và các cuộc trò chuyện mới nhất.

### Dành cho Nhân viên cửa hàng (`branch_staff`)
- Chỉ hiển thị tác vụ vận hành tại đúng cửa hàng được gán (tình trạng tồn kho, lô cận hạn, thông báo và trao đổi nội bộ).
- Tự động ẩn giá vốn, lãi gộp, cấu hình hệ thống và chức năng quản trị/duyệt của quản lý.

---

## 2. Chốt sổ cuối ngày & Đề xuất vận hành (`/branch-ops`)

### Chốt sổ cuối ngày (`Chốt sổ cuối ngày`)
1. Chọn cửa hàng và ngày kinh doanh, bấm **Xem trước số liệu hệ thống** để chụp doanh thu thuần và số đơn hợp lệ trong ngày.
2. Khai báo **Tiền mặt**, **Chuyển khoản** (và ghi chú chênh lệch nếu có) rồi gửi phiếu (`Nháp -> Đã gửi -> Đã xác nhận` hoặc `Cần giải trình`).
3. **Lưu ý nghiệp vụ:** Khi chưa bật sổ quỹ tiền mặt đầy đủ (tồn đầu ca, thu/chi lẻ, nộp tiền ngân hàng), phiếu chốt sổ thuộc phạm vi **Chốt doanh thu & khai báo thực thu cuối ngày** (có tách tham chiếu doanh thu tiền mặt/phi tiền mặt từ đơn POS nếu phát sinh), không thay thế biên bản kiểm quỹ kế toán đầy đủ.
4. Phiếu đã **Xác nhận** không thể bị sửa ngầm; mọi lượt gửi/giải trình/xác nhận đều lưu lại lịch sử người thực hiện và thời gian. Người gửi phiếu không thể tự xác nhận phiếu của chính mình.
5. Bấm **Trao đổi** trên bất kỳ phiếu chốt sổ nào để mở ngay luồng trao đổi gắn với phiếu đó.

### Đề xuất vận hành (`Đề xuất chi nhánh`)
- Hỗ trợ 4 loại đề xuất: **Nhập thêm hàng**, **Điều chuyển kho**, **Điều chỉnh giá** và **Xử lý hàng cận hạn/hư hỏng**, có mức ưu tiên (`Thấp` / `Trung bình` / `Cao` / `Khẩn cấp`) và lý do rõ ràng.
- **Tách bạch Phê duyệt và Thực hiện:**
  - Người lập đề xuất không thể tự phê duyệt đề xuất của mình.
  - Khi chủ doanh nghiệp bấm **Phê duyệt**, hệ thống ghi nhận `Đã phê duyệt` (`Chờ thực hiện`) và **không tự cộng/trừ tồn kho**.
  - Bộ phận cửa hàng/kho thực hiện chứng từ thực tế (nhập kho, xuất điều chuyển, hủy/giảm giá lô) rồi cập nhật tiến độ: **Bắt đầu thực hiện -> Đánh dấu hoàn tất -> Đối chiếu hoàn tất** kèm mã chứng từ.
- Khi trạng thái đề xuất hoặc chốt sổ thay đổi, hệ thống tự động gửi **1 thông báo cập nhật** vào luồng trao đổi công việc liên quan (chỉ gửi sau khi dữ liệu đã lưu thành công).

---

## 3. Kênh Trao Đổi Nội Bộ (`/messages`)

Kênh **Trao đổi nội bộ** nằm cố định ở **cuối thanh điều hướng bên trái** (nhóm *Kết nối nội bộ*, ngay trên thẻ tài khoản) và nút **Trao đổi** trên thanh tiêu đề. Đây là kênh nhắn tin **giữa người với người**, tách biệt hoàn toàn với **Trợ lý AI** (`/assistant`).

### Các loại hội thoại
- **Nhắn riêng (1:1):** Trao đổi bảo mật trực tiếp giữa chủ doanh nghiệp/điều phối và quản lý cửa hàng. Chỉ đúng 2 người tham gia mới đọc được nội dung và tải tệp (kể cả tài khoản quản trị không tham gia cũng không đọc được).
- **Nhóm cửa hàng:** Dành cho thành viên thuộc đúng cửa hàng và người điều phối. Quản lý cửa hàng A không xem được nhóm của cửa hàng B.
- **Nhóm điều hành:** Dành cho chủ doanh nghiệp và các quản lý được mời.
- **Luồng công việc:** Mở trực tiếp từ một phiếu chốt sổ, đề xuất, sản phẩm hoặc báo cáo để trao đổi tập trung đúng đầu việc.
- **Thông báo nội bộ:** Ban điều hành đăng thông báo chính thức; người nhận bấm **Xác nhận đã đọc** để hệ thống thống kê ai đã xem/xác nhận.

### Thao tác nhắn tin & Gửi ảnh / tài liệu
- **Soạn tin:** Nhấn `Enter` để gửi, `Shift + Enter` để xuống dòng (an toàn với bộ gõ tiếng Việt, không gửi nhầm khi đang gõ dấu). Tin nháp được tự lưu tạm riêng cho từng hội thoại và tài khoản.
- **Tương tác tin nhắn:** Trả lời (Reply & bấm trích dẫn để nhảy về tin gốc), thả biểu cảm, nhắc tên bằng `@`, ghim tin nhắn quan trọng lên đầu khung chat, sao chép, tìm kiếm trong hội thoại, chỉnh sửa tin của mình (trong `15` phút, có dấu `Đã chỉnh sửa`), thu hồi tin của mình (trong `24` giờ), ẩn tin khỏi phía mình hoặc chuyển tiếp sang hội thoại được phép.
- **Gửi ảnh & tệp:** Hỗ trợ chọn nhiều tệp, kéo thả hoặc dán ảnh trực tiếp từ clipboard (`Ctrl+V`).
  - Định dạng hỗ trợ: **JPG, PNG, WebP, PDF, XLSX, CSV, DOCX**.
  - Giới hạn: tối đa **10 MB/tệp**, **5 tệp** và tổng **25 MB/lượt gửi**.
  - Bấm ảnh để mở chế độ xem phóng to/thu nhỏ và chuyển qua lại giữa các ảnh trong album; xem toàn bộ ảnh, tệp và thẻ công việc đã gửi trong bảng **Thông tin** (góc trên phải).
- **Trạng thái tin nhắn & Trực tuyến:** Phân biệt rõ `Đang gửi`, `Đã lưu`, `Đã nhận`, `Đã xem` (chỉ cập nhật khi người nhận thực sự mở xem) và `Gửi lỗi` kèm nút `Thử lại`. Trạng thái `Đang trực tuyến` và `Đang nhập...` tự động hết hạn khi người dùng rời khỏi ứng dụng.

### Gắn kết công việc & Trợ lý AI tùy chọn
- **Chia sẻ thẻ công việc / Báo cáo Excel:** Bấm biểu tượng cặp tài liệu ở thanh soạn tin để gửi thẻ **Sản phẩm**, **Đề xuất**, **Phiếu chốt sổ** hoặc **Báo cáo Excel/CSV** đã xuất. Khi người nhận bấm mở hoặc nhận tin chuyển tiếp, hệ thống luôn kiểm tra lại quyền truy cập hiện tại (không làm lộ giá vốn hoặc số liệu cửa hàng khác).
- **Tạo việc / Đề xuất từ tin nhắn:** Trong menu `Thêm` của từng tin nhắn, có thể chọn tạo nhanh **Công việc vận hành** hoặc **Đề xuất chi nhánh** liên kết trực tiếp về tin nhắn gốc.
- **Hỗ trợ AI theo yêu cầu (tùy chọn):** Mở bảng **Thông tin -> tab AI** để yêu cầu **Tóm tắt trao đổi**, **Trích việc cần làm**, **Soạn nháp phản hồi** hoặc **Giải thích thẻ số liệu**. AI chỉ chạy khi bạn bấm nút, chỉ đọc nội dung bạn được phép xem, luôn hiển thị rõ nhãn gợi ý từ AI và không tự gửi tin hay tự phê duyệt thay người dùng.

---

## 4. Chính sách quyền riêng tư & giới hạn cần lưu ý
- Thành viên mới được thêm vào nhóm chỉ nhìn thấy tin nhắn kể từ thời điểm tham gia (không tự mở toàn bộ lịch sử cũ).
- Khi một thành viên bị gỡ khỏi nhóm, quyền đọc hội thoại và tải các tệp đính kèm cũ của nhóm đó bị thu hồi ngay lập tức.
- Hệ thống bảo vệ dữ liệu trao đổi bằng kết nối HTTPS, phiên đăng nhập bảo mật và kiểm quyền máy chủ trên từng yêu cầu; **chưa** bật mã hóa đầu cuối (E2EE) và **chưa** tích hợp dịch vụ quét virus bên thứ ba cho tệp đính kèm.
