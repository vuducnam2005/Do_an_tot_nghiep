# Hướng Dẫn Công Cụ: OmniRoute (Model Gateway Hỗ Trợ Phát Triển)

- **Repository chính thức:** `https://github.com/diegosouzapw/OmniRoute`
- **Package npm:** `omniroute` (phiên bản ghi nhận trên máy: `3.8.52`, giấy phép `MIT`)
- **Trạng thái trong dự án:** `PENDING_USER_ACTION` (đã cài CLI global trên máy người dùng, **chưa kết nối provider** và **chưa cấu hình endpoint cho coding agent**).

## 1. Phạm Vi & Nguyên Tắc Bảo Mật Bắt Buộc

1. **Không phải runtime dependency của ứng dụng bán lẻ:** Tuyệt đối không đưa `omniroute` vào `apps/web/package.json` hoặc `services/api/requirements.txt`.
2. **Không tự động đọc hoặc trích xuất API key trên máy.**
3. **Không tự đăng nhập nhà cung cấp AI (OAuth/token) khi chưa có sự thao tác trực tiếp của người dùng.**
4. **Không tự đổi endpoint mặc định của coding agent** (như Codex CLI, Claude Code, OpenCode, Gemini CLI) nếu người dùng chưa yêu cầu rõ ràng.
5. **Không sử dụng gateway/proxy để né quota hoặc vi phạm điều khoản dịch vụ của nhà cung cấp.**
6. **Không bật provider không rõ nguồn gốc.**

## 2. Trạng Thái Hiện Tại

- Binary `omniroute` hiện diện tại `C:\Users\vuduc\AppData\Roaming\npm\omniroute.cmd`.
- Chỉ mới kiểm tra trợ giúp (`omniroute --help`) và metadata (`package.json`).
- Chưa khởi chạy daemon `omniroute serve` và chưa thiết lập bất kỳ kết nối nhà cung cấp AI nào.

## 3. Các Bước Người Dùng Tự Thực Hiện Nếu Muốn Kích Hoạt

Nếu bạn chủ động muốn sử dụng OmniRoute làm cổng định tuyến mô hình AI cho môi trường phát triển cá nhân:

1. Kiểm tra trạng thái bác sĩ hệ thống của OmniRoute:
   ```powershell
   omniroute doctor
   ```
2. Khởi chạy server cục bộ khi cần (chỉ bind localhost):
   ```powershell
   omniroute serve
   ```
3. Tự đăng nhập hoặc thêm API key hợp pháp của riêng bạn qua giao diện/CLI của OmniRoute:
   ```powershell
   omniroute providers
   ```
4. Chỉ gắn cấu hình cho từng công cụ CLI nếu bạn chủ động muốn điều hướng qua OmniRoute (ví dụ với Codex CLI sau khi kiểm tra file đích):
   ```powershell
   omniroute setup-codex --help
   ```

> **Lưu ý:** Mọi thay đổi với cấu hình toàn cục (`~/.codex`, `~/.claude`, v.v.) cần do người dùng tự phê duyệt và kiểm tra trước khi áp dụng.
