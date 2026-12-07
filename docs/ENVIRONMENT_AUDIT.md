# Báo Cáo Kiểm Tra Môi Trường (Environment Audit Report)

- **Thời điểm kiểm tra:** 2026-11-17
- **Đường dẫn workspace:** `D:\luufilecode\DoAnTotNghiep`
- **Hệ điều hành / Shell:** Windows + PowerShell

## 1. Trạng thái Workspace Ban Đầu

- Thư mục gốc `D:\luufilecode\DoAnTotNghiep` ban đầu **hoàn toàn trống** (`0` file).
- Chưa có repository Git (`.git` chưa tồn tại); đã khởi tạo `git init -b main`.
- Không có mã nguồn `retail-ai-starter`, `apps/web`, `apps/mobile`, `services/api`, `data/`, hoặc `setup.ps1` tồn tại trước đó.
- Do đó, dự án được khởi tạo mới hoàn toàn từ đầu cho Web App + Backend API theo đúng quy định Phase 01 (không tạo `apps/mobile`).

## 2. Công Cụ & Runtime Hệ Thống

| Công cụ / Runtime | Phiên bản / Trạng thái | Ghi chú |
|---|---|---|
| Git | `2.47.1.windows.1` | Đã cấu hình sẵn `user.name` (`vuducnam2005`) |
| Node.js | `v24.15.0` | Tương thích Next.js LTS & Playwright CLI |
| npm / npx | `12.2.0` | Hoạt động bình thường |
| Python (mặc định trong PATH) | `3.12.6` | `C:\Users\vuduc\AppData\Local\Programs\Python\Python312\python.exe` |
| Python (bổ sung qua `py`) | `3.13.0` | Có mặt nhưng không phải mặc định |
| `uv` | **Không có** | `uv` chưa được cài đặt trong môi trường; sử dụng `python -m venv` + `pip` cho `.venv` nội bộ |

## 3. Thư Viện & CLI Có Sẵn Trước Khi Triển Khai

### Python 3.12 Global Packages (tham chiếu)
- Có sẵn `fastapi==0.110.0`, `pydantic==2.6.4`, `uvicorn==0.28.0`, `httpx==0.28.1`, `pandas==2.3.3`, `scikit-learn==1.8.0`, `graphifyy==0.9.101`.
- **Thiếu trong môi trường global:** `pytest` chưa được cài đặt.
- **Hướng xử lý:** Tạo virtual environment cô lập tại `services/api/.venv` và khai báo đầy đủ dependencies trong `services/api/requirements.txt` (bao gồm `pytest`, `httpx`, `fastapi`, `uvicorn`, `pydantic`).

### Global Node / AI CLIs
- `@playwright/cli@0.1.23` (`playwright-cli`) — đã cài sẵn global.
- `omniroute@3.8.52` (`omniroute`) — đã cài sẵn global.
- `graphifyy@0.9.101` (`graphify.exe`) — đã cài sẵn global trong Python 3.12 Scripts.
- `@openai/codex@0.131.0` (`codex-cli 0.131.0`) — đã cài sẵn global.
- `ui-ux-pro-max-cli` (`uipro`) — **chưa cài đặt** ban đầu (kiểm tra registry thấy bản `2.15.0`, license `MIT`).

## 4. Vấn Đề Phát Hiện & Lưu Ý Bảo Mật

1. **`uv` không khả dụng:** Các hướng dẫn dự án trên Windows không nên phụ thuộc cứng vào `uv`; cần hỗ trợ `python -m venv` chuẩn.
2. **Cô lập môi trường Python:** Tránh phụ thuộc vào Python global có nhiều thư viện lẫn lộn (Flask, torch, streamlit, v.v.); tạo `.venv` riêng cho `services/api/`.
3. **Tên skill chính xác từ `vercel-labs/agent-skills`:** Qua kiểm tra `--list`, skill tối ưu React của Vercel có tên là `vercel-react-best-practices` (không phải `react-best-practices`).
4. **An toàn cấu hình global:** Không tự động chạy `omniroute` để nối provider, không ghi đè cấu hình `~/.codex` với plugin hooks khi chưa có phê duyệt trực tiếp từ người dùng; ưu tiên cài skills ở phạm vi project (`.agents/skills/`).
