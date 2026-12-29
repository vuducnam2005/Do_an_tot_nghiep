# Khai giá vốn bằng tệp Excel

Trạng thái: `DEPLOYED_AND_PUBLIC_VERIFIED` ngày 2026-12-24, API và web `20270102-khai-gia-tep`, chưa commit, chưa `git push`.

Phần nối tiếp của [ODOO-W3-03](ODOO-W3-03.md). Gói đó chỉ khai được từng mặt hàng một, trong khi máy chủ có 4.833 mặt hàng và 28.998 dòng tồn chưa có giá vốn.

## Cách dùng

1. Vào **Trả hàng & Lợi nhuận gộp**, thẻ **Định giá tồn kho & mở sổ**, bấm **Khai giá bằng tệp**.
2. Tải tệp Excel. Mỗi mặt hàng còn hàng chưa có giá vốn là một dòng. Có thể tải riêng cho một cửa hàng.
3. Điền giá vốn, số chứng từ, ngày chứng từ. Dòng để trống giá vốn được bỏ qua.
4. Gửi tệp để kiểm tra. Màn hình báo số mặt hàng, số lượng, tổng tiền, dòng sai và dòng có giá vốn cao hơn giá bán. Bước này chưa ghi gì.
5. Bấm ghi. Tệp được ghi từng phần, mỗi phần tối đa 100 phiếu.

## Quy tắc

- Ai được khai từng mặt hàng thì được khai bằng tệp: cần quyền xem giá vốn và quyền điều chỉnh kho. Quản lý cửa hàng chỉ tải, đọc và ghi được hàng của cửa hàng mình.
- Hệ thống không gợi ý giá. Giá bán chỉ dùng để cảnh báo, không dùng để tính giá vốn.
- Ô cửa hàng để trống nghĩa là mọi nơi người dùng được xem. Ô số lượng để trống nghĩa là toàn bộ số chưa có giá. Đã nhập số lượng thì phải ghi rõ cửa hàng nếu hàng ở nhiều nơi.
- `12.500`, `12,500` và `12500` đều đọc là mười hai nghìn năm trăm. Giá có tối đa hai chữ số thập phân nên ba chữ số sau dấu phân cách luôn là hàng nghìn.
- Còn một dòng sai thì cả tệp chưa được ghi. Số dòng trong thông báo là số dòng trong Excel, kể cả khi tệp có dòng trống.
- Mỗi dòng tạo phiếu khai giá như khi khai tay: cùng sổ kho, cùng cách hủy. Lý do trên phiếu ghi kèm tên tệp và số dòng. Nhật ký ghi một dòng cho mỗi phần, gồm số lượng và mã các phiếu, không ghi giá.
- Hàng bán ra trong lúc đang ghi chỉ làm dòng đó bị từ chối. Gửi lại chính tệp đó sẽ khai phần còn thiếu, dòng đã đủ giá được bỏ qua.
- Mất mạng giữa chừng thì bấm **Ghi tiếp**. Phần đã ghi không bị ghi lần hai.

## Lỗi tự tìm thấy khi làm

- Một dòng sai vẫn trừ vào số tồn, làm dòng đúng phía sau bị báo đã khai hết. Đã sửa: chỉ lấy hàng khi dòng đã đúng hết.
- Đuôi mã phiếu dài 10 ký tự bị nhật ký che nhầm như số điện thoại. Đã rút còn 8 ký tự, đủ để hàng nghìn phiếu trong ngày gần như không trùng.
- Trình duyệt bỏ qua khi chọn lại tệp cùng tên, nên sửa tệp rồi chọn lại không có tác dụng. Đã sửa và thử lại trên trình duyệt.

## Giới hạn

- Chưa hủy được cả tệp trong một lần. Khai nhầm phải hủy từng mặt hàng, và chỉ khi hàng đó chưa bán, nhập hoặc chuyển.
- Chỉ nhận `.xlsx`, tối đa 10.000 dòng và 1,5 MB.
- Phải giữ trang mở cho tới khi ghi xong. Đóng giữa chừng thì phần đã ghi vẫn còn; gửi lại tệp để ghi tiếp.

## Tệp thay đổi

- API: `finance/cost_declaration_file.py` (mới), `finance/cost_declarations.py`, `finance/router.py`, `finance/schemas.py`, `sales/xlsx_parser.py` (thêm số dòng gốc trong Excel). Không có migration.
- Web: `cost-declaration-file-drawer.tsx` (mới), `cost-declaration-helpers.ts`, `finance-view.tsx`, `lib/api/client.ts`, `lib/auth/bff.ts`, `types/finance.ts`.
- Test: `tests/commerce/test_cost_declaration_file.py` (mới), `cost-declaration-helpers.test.mjs`.
- Ảnh: `docs/screenshots/khai-gia-bang-tep/`.

## Kết quả kiểm tra

- **Test riêng của phần này:** 38/38 đạt trên mã cuối (khai bằng tệp, khai từng mặt hàng, bộ đọc Excel).
- **Toàn bộ test máy chủ:** 1.015 đạt, 17 trượt trên 1.032. Cả 17 đã trượt ở lần chạy của W3-03: 15 lỗi cũ và 2 test vốn không ổn định. Không có test mới nào trượt.
- **Web:** 195/196 đạt, test trượt là lỗi cũ `validateProductFormValues`. TypeScript, ESLint và build không lỗi.
- **Trình duyệt, dữ liệu cô lập:** tải tệp, tệp sai, tệp đúng, mất mạng giữa chừng rồi ghi tiếp, sửa tệp và chọn lại cùng tên, hủy phiếu, điện thoại 390px. Quản lý chỉ thấy hàng của cửa hàng mình. Nhân viên và người xem không thấy nút.
- **Bản sao dữ liệu máy chủ, đủ 4.833 mặt hàng:** tải tệp 0,5 giây, kiểm tra 1 giây, ghi 49 phần hết 32 giây (trung bình 0,65 giây, lâu nhất 3,1 giây mỗi phần). Tồn giữ 3.671.875, đối soát kho 0 sai lệch, gửi lại không ghi thêm. Bản trước đọc và hủy được phiếu do bản này tạo.

## Phát hành

- API và web `20270102-khai-gia-tep`; cửa hàng giữ `20261225-odoo-w2-02`; Alembic giữ `20270107_0071`.
- Sao lưu ngay trước khi chuyển: `D:\RetailBackups\pre_20270102-khai-gia-tep\`, đã đối chiếu mã băm.
- Số liệu trước và sau giống nhau: 4.500 đơn, tồn 3.671.875, doanh thu 2.430.692.960 ₫, 32.578 dòng sổ kho. Không tạo phiếu khai giá nào trên máy chủ thật. Bản sao thử đã xóa.
- Kiểm tra công khai: trang đăng nhập và cửa hàng mở được, trang nội bộ chuyển về đăng nhập, ba đường dẫn mới từ chối khi chưa đăng nhập. **Chưa xem giao diện sau đăng nhập trên máy chủ thật.**
- Quay lại: dùng API và web `20270101-odoo-w3-03`. Không cần hạ migration, phiếu đã khai vẫn dùng được.
