# Giao diện tối giản và bảng quyết định Nhập – Xuất – Điều phối

Trạng thái: `DEPLOYED_AND_PUBLIC_VERIFIED` ngày 2026-12-25, API và web `20270103-decision-core`, chưa commit, chưa `git push`. **Chưa xem giao diện sau đăng nhập trên máy chủ thật.**

## Người dùng thấy gì

1. **Hỗ trợ quyết định** mở ra danh sách việc cần làm. Mỗi thẻ ghi mặt hàng, chi nhánh, còn bao nhiêu, đủ bán mấy ngày và nên làm gì.
2. **Duyệt một chạm:** bấm duyệt, xem lại số lượng, xác nhận. Hệ thống tạo phiếu chuyển kho nháp, đơn mua nháp hoặc giao việc. Kho chưa thay đổi ở bước này.
3. **Chuông thông báo** xếp sắp hết hàng và nhu cầu tăng vọt lên trước. Bấm vào là mở đúng mặt hàng đó.
4. **Tổng quan và Dự báo** hiện cùng các việc này và duyệt được ngay tại chỗ.
5. Các màn Sản phẩm, Tồn kho, Đề xuất nhập hàng, Báo cáo, Phân tích, Cố vấn: bộ lọc gọn một hàng, tối đa bốn thẻ số. Công thức và giải thích nằm trong ngăn bên hoặc mục đóng sẵn.

Quy tắc, ngưỡng và quyền: [DECISION_SUPPORT.md](../../DECISION_SUPPORT.md) mục 7. Ảnh: `docs/screenshots/ui-decision-core/`.

## Lỗi tìm thấy khi làm

- **Người xem nhận được giá vốn, có từ trước.** API `/replenishment/preview` và `/org/branch-performance` trả tiền mua và lãi gộp cho tài khoản không có `finance:view_cost`. Đã che ở Backend.
- **Lưu kế hoạch toàn chuỗi quá giờ chờ.** Mỗi kế hoạch ghi 33.000 dòng. Nay giữ mọi dòng cần đặt và tối đa 300 + 300 dòng không đặt; lưu hết 7,4 giây trên dữ liệu kiểm thử.
- **Chuông bị ngập.** Trên bản sao dữ liệu thật, một lượt quét đầy đủ sinh 25 cảnh báo bất thường mức nghiêm trọng, chủ yếu là hàng bán chậm bỗng bán được 3–4 đơn vị. Lượt quét tự động nay chỉ xét sắp hết hàng và nhu cầu tăng vọt.
- **Biên lãi của quản lý chi nhánh ghi nhầm "Toàn chuỗi".** Số đúng, nhãn sai. Nay ghi tên chi nhánh.

## Giới hạn

- Trên máy chủ thật hiện chưa có mặt hàng nào sắp hết hoặc tăng vọt: tồn 3.671.875 đơn vị cho 4.500 đơn đã bán. Bảng chủ yếu hiện tồn cao và biên mỏng.
- Máy chủ chưa có nhà cung cấp và điều kiện mua, nên chưa thể tạo đơn mua nháp ở đó. 27.599 trên 28.998 dòng báo thiếu thông tin.
- "Làm mới dẫn chứng" của kế hoạch chỉ cập nhật những dòng đã lưu.
- Tên sản phẩm có chữ "Gold" hoặc "Model" bị hiện sai trong câu cảnh báo, ví dụ "Friso tổng hợp 4". Lỗi có từ trước, chưa sửa.
- `use-dashboard-controller.ts` còn khoảng 3.000 dòng.

## Tệp thay đổi

- API, mới: `recommendations/policy_{schemas,rows,cards,board,actions,router}.py`, `alerts/policy_signals.py`.
- API, sửa: `main.py`, `ml/scoped.py`, `advisor/rules.py`, `alerts/{schemas,service}.py`, `jobs/worker.py`, `organization/service.py`, `products/profitability.py`, `replenishment/{router,schemas,service}.py`. Không có migration.
- Web: khung dùng chung ở `components/ui/`, màn quyết định ở `components/decisions/`, và phần giao diện của các màn kể trên.
- Mã web trước khi làm lại: `tmp/ui-decision-core-backup/web-src/` (ngoài git).

## Kết quả kiểm tra

- **Toàn bộ test máy chủ:** 1.023 đạt, 16 trượt trên 1.039. Không có test mới nào trượt so với lần chạy trước (17 trượt). Đã chạy lại 17 test đó trên đúng mã đang phát hành trước gói này: 15 test cũng trượt, một test về quản trị viên cuối cùng lúc đạt lúc trượt ở cả hai bản, một test nay đạt ở cả hai bản.
- **Sau lần chạy đầy đủ có sửa thêm** thứ tự chuông, số dòng của kế hoạch lưu và phạm vi quét tự động. Phần bị ảnh hưởng đã chạy lại trên mã cuối: bảng quyết định 7/7; cảnh báo, tác vụ nền và các test dùng worker không test nào trượt; bổ sung hàng đạt.
- **Web:** 204/205 đạt, test trượt là lỗi cũ `validateProductFormValues`. ESLint 0 lỗi, TypeScript 0 lỗi, build đạt.
- **Trình duyệt, dữ liệu cô lập, bản build thật:** 16 màn × 4 cỡ (1440, 1280, 768, 375) × sáng và tối, tổng 128 lượt: không tràn ngang, không lỗi console, không HTTP từ 400. Hai ô chọn bị cắt chữ đã sửa và chụp lại.
- **Luồng đã bấm thử:** cảnh báo → mở đúng thẻ → duyệt → phiếu chuyển và đơn mua nháp; duyệt tại Tổng quan; quản lý chi nhánh gửi duyệt rồi quản trị duyệt; lưu kế hoạch toàn chuỗi; xuất báo cáo.
- **Tài khoản chỉ xem:** quét JSON của 24 màn, không còn giá vốn hay lãi gộp, không có nút duyệt, không có lượt gọi AI trả phí.
- **Bản sao dữ liệu máy chủ, giới hạn 1,25 CPU:** mở bảng lần đầu 9–10 giây, các lần sau 0,1 giây. Duyệt hai lần cùng khóa cho một hồ sơ, tồn giữ 3.671.875. Bản trước đọc được dữ liệu bản này ghi.

## Phát hành

- API và web `20270103-decision-core`; cửa hàng giữ `20261225-odoo-w2-02`; Alembic giữ `20270107_0071`.
- Sao lưu ngay trước khi chuyển: `D:\RetailBackups\pre_20270103-decision-core\`, đã đối chiếu mã băm.
- Số liệu trước và sau giống nhau: 4.500 đơn, tồn 3.671.875, doanh thu 2.430.692.960 ₫, 32.578 dòng sổ kho. Bản sao thử đã xóa.
- Kiểm tra công khai: đăng nhập và cửa hàng mở được, trang nội bộ chuyển về đăng nhập, API của bảng quyết định trả 401 khi chưa đăng nhập. Lượt quét tự động đầu tiên thành công, không sinh cảnh báo mới. Nhật ký không có lỗi 5xx. 9router không bị khởi động lại.
- Quay lại: dùng API và web `20270102-khai-gia-tep`, không cần hạ migration.
