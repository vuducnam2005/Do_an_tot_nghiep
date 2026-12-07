# Workflow: New Feature (Phát Triển Tính Năng Mới)

> Tài liệu quy trình phát triển tính năng mới cho **Retail Decision AI**. Yêu cầu agent thực hiện bằng ngôn ngữ tự nhiên (ví dụ: *"Áp dụng quy trình `.ai/workflows/new-feature.md` để thêm tính năng..."*).

## Mục tiêu & Phạm vi
Triển khai một tính năng mới đúng phạm vi, ít code dư thừa nhất (KISS/YAGNI), đồng bộ giữa Backend FastAPI (`/api/v1`) và Web App Next.js, có test và tài liệu đi kèm.

## Các bước thực hiện

1. **Đọc yêu cầu:** Làm rõ bài toán nghiệp vụ, người dùng mục tiêu, ràng buộc Phase và các yêu cầu chưa xác nhận trong `docs/UNCONFIRMED_REQUIREMENTS.md`.
2. **Xác định phạm vi:** Tách rõ phần nằm trong scope lần này và phần thuộc tương lai (`NOT_IMPLEMENTED`), tránh tự thêm chức năng ngoài yêu cầu.
3. **Kiểm tra code liên quan:** Đọc kỹ các module, API client, schema và UI components liên quan trong `services/api/` và `apps/web/` (hoặc dùng `graphify query` nếu đã index).
4. **Xác định API/UI bị ảnh hưởng:** Liệt kê endpoint `/api/v1/...`, Pydantic schema, TypeScript type, route và component có thể bị tác động (bao gồm khả năng tái sử dụng cho Mobile App sau này).
5. **Lập kế hoạch thay đổi nhỏ nhất:** Chọn phương án cài đặt đơn giản, tái sử dụng helper/component sẵn có, không tạo abstraction sớm.
6. **Triển khai:**
   - Backend trước (Schema -> Service -> Router) nếu có thay đổi API.
   - Frontend sau (Types -> API client -> Components -> Page) với đủ trạng thái Loading/Empty/Error.
7. **Viết hoặc cập nhật test:** Thêm `pytest` cho logic/endpoint mới ở Backend và cập nhật kiểm tra UI/type khi cần.
8. **Chạy kiểm thử:** Chạy `pytest`, `npm.cmd run lint`, `npm.cmd run typecheck`, `npm.cmd run build` và kiểm tra trình duyệt (Playwright) nếu có thay đổi giao diện.
9. **Cập nhật docs:** Cập nhật `docs/ARCHITECTURE.md`, `docs/DECISIONS.md`, `docs/PROJECT_STATUS.md`, `docs/UNCONFIRMED_REQUIREMENTS.md` khi có thay đổi tương ứng.
10. **Tổng kết:** Báo cáo trung thực theo mẫu trong `AGENTS.md` (đã làm gì, file sửa, lệnh chạy, kết quả Pass/Fail, vấn đề tồn tại, bước tiếp theo).

## Điều kiện hoàn thành (Definition of Done)
- [ ] Tính năng chạy đúng yêu cầu trên môi trường local, không phá vỡ chức năng cũ.
- [ ] Toàn bộ test Backend và kiểm tra tĩnh Frontend (`lint`, `typecheck`, `build`) đạt sau lần sửa cuối cùng.
- [ ] Giao diện mới (nếu có) đã được kiểm tra trên trình duyệt ở desktop và mobile, không có console error.
- [ ] Tài liệu liên quan đã được cập nhật đúng thực tế.
