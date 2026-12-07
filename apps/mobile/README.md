# Retail Decision AI — Mobile App (React Native + Expo)

Ứng dụng di động gốc (`React Native` + `Expo SDK 54` + `TypeScript strict`) dùng chung trực tiếp một Backend duy nhất **Python FastAPI `/api/v1`** với Web App (`apps/web`), không tạo Backend thứ hai và không phụ thuộc cookie trình duyệt.

## Tính năng đã triển khai (`MOBILE-54`)

- **Xác thực & bảo mật phiên (`src/auth/`):** Đăng nhập Argon2id (`/api/v1/auth/login`), xác thực hai bước MFA TOTP (`/api/v1/identity/mfa/verify-login`), đổi mật khẩu xoay vòng token (`/api/v1/auth/change-password`), lưu Bearer token trong `expo-secure-store` (`AFTER_FIRST_UNLOCK_THIS_DEVICE_ONLY`) trên iOS/Android (và bộ nhớ tiến trình RAM trên bản xem thử web, tuyệt đối không lưu `localStorage`/`AsyncStorage`).
- **Sinh trắc học không vượt qua thu hồi máy chủ:** Mở khóa Face ID / vân tay chỉ mở khóa token cục bộ và **bắt buộc kiểm chứng phiên trực tiếp với `GET /api/v1/mobile/bootstrap`**; mọi lệnh thu hồi phiên hoặc thu hồi thiết bị từ máy chủ trả `401` sẽ lập tức xóa trắng kho bảo mật và bộ nhớ đệm ngoại tuyến.
- **Tổng quan & biểu đồ gốc (`src/components/charts/NativeCharts.tsx`):** Dùng chung `METRIC-41` và `snapshot_id` với Web `/dashboard` thông qua `GET /api/v1/mobile/sync/read-bundle`; biểu đồ xu hướng doanh thu, dự báo kèm dải biến động và cơ cấu danh mục dựng trên `react-native-svg` tự co giãn theo kích thước thiết bị.
- **Đầy đủ luồng nghiệp vụ:** Tổng quan, Báo cáo (`/api/v1/reports/preview`), Dự báo, Cảnh báo (`/api/v1/alerts/*`), Phê duyệt quyết định (`/api/v1/decisions/*`), Trợ lý phân tích (`/api/v1/ai/*`), Thiết bị & Bảo mật (`/api/v1/mobile/*`).
- **Thông báo đẩy & liên kết sâu an toàn:** Hỗ trợ liên kết sâu `retaildecision://...` kiểm tra quyền trước khi mở màn hình; cổng thông báo đẩy ngoài chưa cấu hình luôn báo trung thực `BLOCKED_PROVIDER_UNCONFIGURED` (không giả lập đã gửi).
- **Ngoại tuyến chỉ đọc (`ReadFirstOfflineCache`):** Lưu bản tóm tắt theo `(user_id, tenant_scope_key)` không chứa trường mật, tự xóa khi đăng xuất/`401`/đổi tổ chức và chặn mọi thao tác ghi khi mất mạng.

## Lệnh kiểm tra và chạy phát triển

```bash
cd apps/mobile
npm install
npm run test:unit
npm run typecheck
npm run export:web
npm run export:android
```

- FastAPI dùng chung mặc định: `http://127.0.0.1:8000` (giữ nguyên địa chỉ bàn giao Web chuẩn `http://127.0.0.1:3000`).
- Trên máy phát triển chưa cài Android Emulator (`adb`) hoặc Xcode Simulator, có thể xuất bản Metro cho Android (`npm run export:android`) và xem thử bản Expo Web trên cổng tạm riêng (`npm run web`, cổng `19081`).
