---
name: retail-quality-assurance
description: >
  Kiểm thử toàn diện cho Retail Decision AI: lập checklist nghiệm thu, chạy lint,
  typecheck, build Next.js, pytest Backend và kiểm tra giao diện/responsive/lỗi API
  trên trình duyệt thật bằng Playwright CLI hoặc Playwright Test.
---

# Retail Quality Assurance

## 1. Khi nào được kích hoạt

Kích hoạt skill này khi:
- Hoàn tất một tính năng mới, sửa lỗi hoặc thay đổi UI/API quan trọng.
- Chuẩn bị chốt giai đoạn (`release-check`) hoặc kiểm tra trước khi báo hoàn thành.
- Cần thu thập bằng chứng kiểm thử thực tế (command exit codes, screenshots, console errors).

### Ví dụ kích hoạt
- *"Chạy toàn bộ kiểm thử lint, typecheck, build, pytest và Playwright cho Phase 01."*
- *"Kiểm tra trạng thái lỗi khi tắt Backend FastAPI trên trình duyệt."*
- *"Xác nhận giao diện /dashboard không bị tràn layout ở 375px và 1280px."*

## 2. Input cần thiết

- Phạm vi thay đổi hoặc danh sách chức năng cần nghiệm thu.
- Quy tắc kiểm thử trong `AGENTS.md` và `docs/SKILLS_REGISTRY.md`.
- Môi trường chạy thực tế (`apps/web`, `services/api`).

## 3. Các bước xử lý

1. **Lập danh sách kiểm tra theo phạm vi:** Xác định đủ 4 lớp: Backend unit/API tests, Frontend static checks (`lint`, `typecheck`, `build`), API runtime smoke checks, và Browser E2E/visual checks.
2. **Chạy kiểm thử Backend (`pytest`):**
   - Thực thi `pytest` trong virtual environment của `services/api`.
   - Ghi nhận chính xác số lượng test pass/fail/skipped.
3. **Chạy kiểm tra tĩnh Frontend:**
   - `npm.cmd run lint`
   - `npm.cmd run typecheck` (hoặc `npx tsc --noEmit`)
   - `npm.cmd run build`
4. **Kiểm tra runtime API:** Khởi chạy FastAPI và xác minh `/health`, `/api/v1/dashboard/summary`, `/api/v1/dashboard/revenue-trend` trả HTTP 200 và schema hợp lệ.
5. **Kiểm tra trình duyệt bằng Playwright CLI / Playwright:**
   - Mở `http://127.0.0.1:3000/dashboard` (và các route điều hướng phụ).
   - Kiểm tra `console` errors và failed network requests.
   - Kiểm tra responsive tại desktop (`1440x900` hoặc `1280x800`), tablet (`768x1024`), mobile (`375x812`).
   - Kiểm tra error state khi Backend không chạy hoặc API trả lỗi.
   - Chụp ảnh màn hình phục vụ đối chiếu khi cần (không commit file tạm vào Git).
6. **Tổng hợp báo cáo trung thực:** Chỉ báo PASS cho những lệnh thực sự đã chạy sau lần sửa cuối và đạt exit code `0`.

## 4. Quy tắc bắt buộc

- **Không bao giờ báo PASS nếu chưa chạy lại sau lần sửa code cuối cùng.**
- Không tắt ESLint rule, bỏ `@ts-ignore`, hoặc skip/xóa test chỉ để ép kết quả xanh.
- Nếu phát hiện lỗi tái hiện được, phải báo rõ mức độ nghiêm trọng, bước tái hiện và nguyên nhân gốc.

## 5. Output mong đợi

- Kết quả chạy thực tế từng lệnh (lệnh chính xác + kết quả pass/fail + số lượng test).
- Bằng chứng kiểm thử trình duyệt (routes đã mở, console errors = 0, responsive check, error state check).
- Danh sách vấn đề còn tồn tại hoặc chưa chạy được (nếu có).

## 6. Checklist nghiệm thu

- [ ] `pytest` chạy sau lần sửa cuối và pass 100%.
- [ ] `lint`, `typecheck`, `build` của Next.js chạy sau lần sửa cuối và pass 100%.
- [ ] Đã kiểm tra `/health` và `/api/v1/dashboard/*` trực tiếp trên server đang chạy.
- [ ] Đã kiểm tra UI bằng Playwright ở desktop, tablet và mobile; không có console error.
- [ ] Đã xác minh trạng thái lỗi khi Backend ngừng hoạt động.

## 7. Những hành động không được thực hiện

- Không bịa kết quả test hoặc suy diễn từ bộ nhớ khi chưa chạy lệnh.
- Không để lại tiến trình server zombie hoặc ảnh screenshot rác trong thư mục Git tracked sau khi hoàn tất.
- Không hạ chuẩn assertion trong test để che giấu lỗi logic.
