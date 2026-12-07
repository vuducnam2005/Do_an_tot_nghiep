# Kế Hoạch Đội Kiểm Thử & Cơ Chế Khóa Tài Nguyên — `QA-46A` (`QA46_20261128_1548`)

## 1. Kiến Trúc Đội Agent Thực Tế

Theo đúng quy tắc điều phối của `QA-46A` mục 3 & 4, đội kiểm thử được tổ chức thành các vai trò chuyên trách chạy theo đợt (wave), tuyệt đối không cho hai agent cùng điều khiển một phiên trình duyệt hoặc cùng ghi một bản ghi dữ liệu:

| Vai trò | Cơ chế Agent thực chạy | Trách nhiệm & Đầu ra | Khóa tài nguyên |
|---|---|---|---|
| **Lead QA / Integrator** | Coordinator chính (`Antigravity`) | Thiết lập baseline, quản lý tài khoản/dữ liệu QA có sổ cái khôi phục, hợp nhất `ROUTE_INVENTORY.csv`, `CONTROL_INVENTORY.csv`, `COVERAGE_MATRIX.csv`, `FEATURE_TRACEABILITY.csv`, `FINDINGS.json/md`, `PHASE1_REPORT.md` và `PHASE2_FIX_BRIEF.md`. | Chủ sở hữu duy nhất của các tệp tổng hợp tại gốc `docs/qa/QA-46/QA46_20261128_1548/`. |
| **Browser Captain (Antigravity Webview)** | Subagent `browser` (`Model: "flash"`, tái sử dụng tuần tự qua `send_message` / từng đợt rõ ràng) | Điều khiển trực tiếp trình duyệt tích hợp trong Antigravity tại `http://127.0.0.1:3000`: click, fill, select, hover điểm biểu đồ, mở modal/drawer/tab, kiểm Escape/outside-click, đổi viewport, upload/download tệp thử và chụp ảnh màn hình thực tế có `BROWSER_HOST_FACTS` xác thực. | **Single-Owner Browser Lock:** Chỉ duy nhất 1 `browser` subagent hoạt động tại mỗi thời điểm; không chạy song song hai phiên cùng cookie/tenant. |
| **Principal UI & Visual Reviewer** | Lead QA đọc trực tiếp toàn bộ ảnh chụp (`read_file` PNG) + Subagent `research` (`ui_visual_token_auditor`) | Chấm chi tiết từng trang/trạng thái theo `DESIGN.md` (`Retail Signal`: Navy `#102A43`, Cobalt `#2457D6`, Teal `#0F766E`, `Be Vietnam Pro`, `tabular-nums`, tương phản WCAG AA `>= 4.5:1`), đối chiếu `user-dashboard-reference.png` và xuất `agents/ui_visual_review_report.md` + `UI_REVIEW.md`. | Chỉ đọc mã nguồn & ảnh chụp; không chạm trình duyệt hay DB. |
| **Chart, Motion & Control Inventory Auditor** | Subagent `research` (`chart_control_inventory_auditor`) | Kiểm kê đầy đủ mọi route, nested tab, modal/drawer, form validation, biểu đồ Recharts/SVG, tooltip, legend, hover/focus-visible và `@media (prefers-reduced-motion: reduce)` trên toàn bộ 28 tuyến; xuất `agents/chart_motion_control_audit.md`. | Chỉ đọc mã nguồn; cung cấp danh mục đối chiếu cho Browser Captain. |
| **Business Flow, Data Oracle & Security/Reliability QA** | Kế thừa trực tiếp kết quả thực nghiệm từ `VERIFY-45` (`V45_20261128_1320`) + Lead QA đối chiếu persistence sau thao tác UI + Subagent `research` (`business_security_flow_auditor`) | Kiểm chứng expected values độc lập trước/sau các thao tác CRUD trên giao diện (`QA46-*` prefix), luồng xuyên module (Nhập CSV -> Gold -> Dashboard -> Báo cáo; Sản phẩm -> PO -> GRN -> Bán POS -> Trả hàng -> Chuyển kho; Dự báo -> Kịch bản -> Đề xuất -> Duyệt; Đổi vai trò/tổ chức/thu hồi phiên) và xuất `BUSINESS_FLOW_REPORT.md`. | Mọi bản ghi thử nghiệm trên UI đều gắn tiền tố `QA46` và ghi vào `TEST_DATA_LEDGER.csv` kèm bước dọn/hoàn nguyên. |

---

## 2. Kỷ Luật Bảo Vệ Hạ Tầng & Bí Mật

1. **Bảo vệ tuyệt đối `9router` tại `http://localhost:20128/` (`PID 11268`):** Không dừng, kill, restart hay thay đổi cấu hình. Kiểm thử lỗi mạng/AI chỉ dùng cơ chế cô lập trong phạm vi phiên test.
2. **Bảo vệ giao diện & API chuẩn:** Web `http://127.0.0.1:3000`, FastAPI `http://127.0.0.1:8000`; không sửa bất kỳ dòng mã nguồn ứng dụng, CSS, schema hay hằng số nghiệp vụ nào trong Giai đoạn 1 (`app_code_sha256` giữ nguyên `a746db54ab655cda917912886e4032aa693e229016fdb412f13954b201697c2a`).
3. **Bảo vệ bí mật & tài khoản gốc:** Không chạm mật khẩu/vai trò của `admin` gốc (`id=1`). Tài khoản QA riêng (`qa46_admin`, `qa46_manager`, `qa46_analyst`, `qa46_viewer`) dùng mật khẩu tạm chỉ đặt trong sandbox tham chiếu riêng tư của phiên, tuyệt đối không in ra chat, log, JSON hay ảnh chụp; cuối đợt thu hồi toàn bộ phiên và vô hiệu hóa sạch.
