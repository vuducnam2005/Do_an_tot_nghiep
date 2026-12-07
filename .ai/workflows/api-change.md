# Workflow: API Change (Thay Đổi Hoặc Bổ Sung API Contract)

> Tài liệu quy trình thay đổi REST API `/api/v1` cho **Retail Decision AI**, bảo đảm tương thích giữa Backend FastAPI, Web App hiện tại và Mobile App tương lai.

## Mục tiêu & Phạm vi
Quản lý thay đổi endpoint và schema Pydantic có kiểm soát, không phá vỡ client đang dùng và giữ khả năng dùng chung API cho Mobile.

## Các bước thực hiện

1. **Kiểm tra API contract:** Xem các route hiện có trong `services/api/`, OpenAPI schema (`/openapi.json`) và quy tắc trong `AGENTS.md`.
2. **Xác định tác động lên Web App (và Mobile tương lai):** Tìm tất cả vị trí gọi endpoint trong `apps/web/src/lib/api/` và các component hiển thị dữ liệu; tránh breaking change âm thầm.
3. **Thay đổi schema:** Cập nhật hoặc thêm Pydantic request/response models với validation chặt chẽ, kiểu rõ ràng và metadata phân biệt nguồn dữ liệu (`DEMO_SYNTHETIC_DATA` vs dữ liệu thật/AI).
4. **Triển khai API:** Cài đặt logic trong service layer và nối router dưới `/api/v1/...`, bảo đảm error response chuẩn hóa không lộ stack trace hay đường dẫn hệ thống.
5. **Cập nhật client:** Đồng bộ TypeScript types và API client trong `apps/web/src/types/` và `apps/web/src/lib/api/`, sau đó cập nhật UI consumer nếu cần.
6. **Chạy test:** Chạy `pytest` cho Backend (bao gồm edge cases và schema) và `lint`, `typecheck`, `build` cho Web App, kiểm tra lại endpoint trực tiếp khi chạy server.
7. **Cập nhật tài liệu:** Cập nhật danh sách endpoint, hợp đồng dữ liệu và ghi chú tương thích trong `docs/ARCHITECTURE.md` / `README.md` / `docs/DECISIONS.md`.

## Điều kiện hoàn thành (Definition of Done)
- [ ] API tuân thủ prefix `/api/v1/...` (trừ `/health`) và không phụ thuộc cookie/HTML của Next.js.
- [ ] Pydantic schema và TypeScript client khớp 100% sau khi cập nhật.
- [ ] `pytest` và kiểm tra build/typecheck của Frontend đều đạt sau chỉnh sửa cuối cùng.
- [ ] Tài liệu API trong `README.md` / `docs/ARCHITECTURE.md` đã được đồng bộ.
