# Workflow: Release Check (Kiểm Tra Sẵn Sàng Chốt Giai Đoạn)

> Tài liệu quy trình kiểm chứng tổng thể trước khi chốt một phase hoặc tạo mốc phát hành nội bộ.

## Mục tiêu & Phạm vi
Xác minh toàn bộ codebase, cấu hình, bảo mật, build, test và tài liệu đáp ứng đầy đủ tiêu chí nghiệm thu của phase hiện tại.

## Các bước thực hiện

1. **Xác nhận phạm vi:** Đối chiếu các mục bắt buộc và ngoài phạm vi (ví dụ Phase 01 chưa triển khai Mobile App, Auth, Database thực tế, AI training).
2. **Kiểm tra dependencies:** Kiểm tra `apps/web/package.json` và `services/api/requirements.txt` không chứa công cụ ngoài phạm vi (như `omniroute`) hoặc dependency thừa.
3. **Chạy lint:** Thực thi `npm.cmd run lint` trong `apps/web` và xác nhận exit code `0`.
4. **Chạy typecheck:** Thực thi `npm.cmd run typecheck` (hoặc `npx tsc --noEmit`) trong `apps/web` và xác nhận exit code `0`.
5. **Chạy build:** Thực thi `npm.cmd run build` trong `apps/web` và xác nhận build production thành công.
6. **Chạy test:**
   - Chạy `pytest` trong môi trường Python của `services/api`.
   - Khởi chạy Backend + Web và kiểm tra endpoint + trình duyệt bằng Playwright (`playwright-cli` / Playwright).
7. **Kiểm tra secrets:** Chạy `git status` và kiểm tra không có `.env`, API key, token, password, `node_modules`, `.venv`, build output hay screenshot tạm trong danh sách theo dõi.
8. **Kiểm tra README & Docs:** Xác nhận `README.md`, `docs/PROJECT_STATUS.md`, `docs/SKILLS_REGISTRY.md`, `docs/ARCHITECTURE.md` khớp chính xác với code và lệnh chạy thực tế trên Windows.
9. **Báo cáo release readiness:** Tổng hợp trạng thái PASS/FAIL từng mục một cách trung thực; chỉ đánh dấu sẵn sàng khi không còn mục FAIL hoặc Blocker chưa giải quyết.

## Điều kiện hoàn thành (Definition of Done)
- [ ] Toàn bộ `lint`, `typecheck`, `build`, `pytest` và kiểm tra trình duyệt PASS sau lần sửa cuối.
- [ ] Không phát hiện secret hoặc file tạm rác chuẩn bị commit vào Git.
- [ ] Tài liệu `README.md` và `docs/PROJECT_STATUS.md` phản ánh trung thực 100% trạng thái thực tế.
