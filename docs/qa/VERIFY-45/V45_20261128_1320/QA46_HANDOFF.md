# Hồ Sơ Bàn Giao Chính Thức Sang `QA-46A` & `QA-46B` — Từ `VERIFY-45` (`V45_20261128_1320`)

> **Trạng thái chuyển giao:**
> - **`VERIFY-45`:** `VERIFICATION_COMPLETE_WITH_FINDINGS` (`24` findings: `1 P0`, `12 P1`, `8 P2`, `3 P3`).
> - **`QA-46A`:** `NOT_STARTED` (Chạy bước tiếp theo — điều khiển trình duyệt kiểm tra sâu từng trang/tab/control/biểu đồ/trạng thái giao diện, kế thừa `origin_issue_refs` từ `V45-0001..V45-0024`, **chưa sửa code**).
> - **`QA-46B`:** `NOT_STARTED` (Chạy sau khi hoàn tất `QA-46A` — sửa toàn bộ lỗi backend/frontend/mobile/UI từ gói findings hợp nhất và kiểm thử hồi quy before–after).
> - **Bảo vệ cứng bắt buộc giữ xuyên suốt `QA-46A` & `QA-46B`:** **TUYỆT ĐỐI KHÔNG DỪNG/KILL/RESTART/CẤU HÌNH LẠI `9router` tại `http://localhost:20128/` (`PID 11268`).** Giữ giao diện chuẩn `http://127.0.0.1:3000` và FastAPI nội bộ `http://127.0.0.1:8000`.

---

## 1. Đường Dẫn Hồ Sơ Gốc & Dấu Vân Tay Đối Chiếu

- **Con trỏ lượt chạy mới nhất của `VERIFY-45`:** `docs/qa/VERIFY-45/LATEST_RUN.json` (Tuyệt đối không nhầm với `docs/qa/QA-46/LATEST_RUN.json` — tệp đó hiện chưa tạo vì `QA-46A` chưa chạy).
- **Thư mục hồ sơ đầy đủ:** `docs/qa/VERIFY-45/V45_20261128_1320/`
  - Báo cáo tổng kết: [FINAL_VERIFICATION_REPORT.md](FINAL_VERIFICATION_REPORT.md)
  - Danh sách lỗi máy đọc & người đọc: [FINDINGS.json](FINDINGS.json), [FINDINGS.md](FINDINGS.md)
  - Bốn ma trận truy vết: [PROMPT_01_45_MATRIX.csv](PROMPT_01_45_MATRIX.csv), [FEATURE_206_MATRIX.csv](FEATURE_206_MATRIX.csv), [DASHBOARD_D01_D20_MATRIX.csv](DASHBOARD_D01_D20_MATRIX.csv), [API_CONTRACT_MATRIX.csv](API_CONTRACT_MATRIX.csv)
  - Kỳ vọng chuẩn & bất biến nghiệp vụ: [GOLDEN_EXPECTATIONS.md](GOLDEN_EXPECTATIONS.md), [BUSINESS_INVARIANTS.md](BUSINESS_INVARIANTS.md)
  - Nhật ký lệnh, ca chạy & dữ liệu thử: [COMMAND_RESULTS.json](COMMAND_RESULTS.json), [TEST_EXECUTIONS.jsonl](TEST_EXECUTIONS.jsonl), [TEST_DATA_LEDGER.csv](TEST_DATA_LEDGER.csv)
  - Giới hạn dịch vụ ngoài & thiết bị thật: [EXTERNAL_AND_NATIVE_LIMITATIONS.md](EXTERNAL_AND_NATIVE_LIMITATIONS.md)
  - Bằng chứng runtime & ảnh chụp trình duyệt: `evidence/reproducers_runtime.json`, `evidence/twelve_chains_runtime.json`, `evidence/browser/browser_journeys_summary.json`, `evidence/final_safety_postcheck.json`
- **Dấu vân tay mã ứng dụng bàn giao (`app_code_sha256`):** `a746db54ab655cda917912886e4032aa693e229016fdb412f13954b201697c2a` (`763` tệp ngoài `docs/`).

---

## 2. Quy Tắc Kế Thừa Mã Lỗi (`origin_issue_refs`) Cho `QA-46A` & `QA-46B`

Khi `QA-46A` kiểm tra trực tiếp từng trang/nút và tạo hồ sơ findings của `QA-46`:
1. **Không làm rơi hoặc ghi đè mất 24 phát hiện của `VERIFY-45` (`V45-0001` .. `V45-0024`)**, kể cả những lỗi tầng sâu (kế toán bình quân gia quyền, multi-tenant SQL, Mobile SDK, backup FK) không nhìn thấy ngay bằng mắt thường trên một màn hình tĩnh.
2. Mọi finding của `QA-46` trùng hoặc mở rộng từ phát hiện đã có phải gắn trường `origin_issue_refs: ["V45-XXXX"]` để `QA-46B` truy vết khép kín.

---

## 3. Các Điểm Nóng Giao Diện Cần `QA-46A` Bấm & Quan Sát Kỹ Trên Trình Duyệt

1. **Tác động trực tiếp của `V45-0024` trên `/dashboard` và `/analytics` (RẤT QUAN TRỌNG CHO `QA-46A`):**
   - Dưới máy chủ `next dev` (`:3000`, React StrictMode), lần tải đầu tiên của `/dashboard` và `/analytics` sẽ kẹt ở khung xương xám (`Skeleton`) do lỗi gán sớm `lastSeenSearchParamsRef` / `committedQueryRef` trước `setTimeout(..., 0)`.
   - Trên **`/dashboard`**: `QA-46A` ghi nhận trạng thái kẹt lần đầu (`origin_issue_refs: ["V45-0024"]`), sau đó **bấm nút `Tải lại` hoặc `Áp dụng`** để nạp đầy đủ 17 khối và tiếp tục kiểm tra sâu từng biểu đồ, tooltip, drawer cá nhân hóa (`D15`), modal bản chụp chia sẻ (`V45-0019`: mới vẽ 11/17 khối), bộ lọc chi nhánh (`V45-0012` trên `D08`, `V45-0019` khi chuyển tenant).
   - Trên **`/analytics`**: Do `<AnalyticsSkeleton />` che luôn cả thanh bộ lọc lúc `status === "loading"`, hãy kiểm tra hành vi khi điều hướng có tham số truy vấn (ví dụ `/analytics?compare_mode=previous_period` vs `/analytics`) và drill-down danh mục sang `/sales?q=` (`V45-0018`).
2. **Ba trang thiếu `layout.tsx` (`V45-0002`):**
   - Kiểm tra trực tiếp `/alerts`, `/inventory`, `/knowledge`: xác nhận mất `AppShell` (không có Sidebar/Header để quay về `/dashboard`), kiểm tra hiển thị 3 thẻ KPI đầu trang `/inventory` khi có hàng đang điều chuyển (`V45-0017`), và kiểm tra truy cập ẩn danh `/knowledge`.
3. **Các trang nghiệp vụ phức tạp cần đi sâu từng tab, form, modal & trạng thái Empty/Error:**
   - `/sales` (2 tab: Lịch sử đơn & Nhập CSV/XLSX 2 bước + Đơn bán vận hành POS, chọn mã khuyến mãi `V45-0011`, gợi ý mua kèm).
   - `/purchasing` & `/finance` (Tạo PO -> GRN -> Trả hàng khách -> Đối chiếu giá vốn & lợi nhuận sau chuyển kho `V45-0001`).
   - `/replenishment`, `/decisions` & `/scenarios` (6 phân mục What-if + Monte Carlo + Tối ưu MILP, nút `Diễn giải AI` trên `/decisions` & `/reports` đang gọi `/api/v1/ai/insights` `V45-0009`, modal chia sẻ thành viên `V45-0006`).
   - `/forecasting` (5 phân mục gồm `Đối chiếu & thực nghiệm` `FORECAST-65`, dải tin cậy Recharts, bảng phân tầng DQ `V45-0015`).
   - `/assistant` (3 phân mục: Hội thoại có dẫn chứng, Quy trình tự động `AGENT-61` `V45-0014`, Vận hành `LLMOPS-60`).
   - `/customers`, `/marketing`, `/product-recommendations`, `/experiments` (Mở khóa PII & công tắc `mask_pii_by_default` `V45-0011`, sửa chiến dịch PATCH `V45-0020`, giao thức thí nghiệm).
   - `/organization`, `/sources`, `/jobs`, `/lakehouse`, `/data-quality`, `/anomalies`, `/audit`, `/ops`, `/settings` (Thử phê duyệt yêu cầu `LOCATION_SCOPE` trên `/settings` sẽ tái hiện lỗi `HTTP 500` `V45-0004`; thử nâng gói thuê bao ở tab Quản trị tổ chức vs tab Gói thuê bao tái hiện `V45-0005`; thử `verify-restore` bản sao lưu không kèm phân vùng xác thực trên `/audit` tái hiện `V45-0013`).

---

## 4. Thứ Tự Ưu Tiên Sửa Lỗi Đề Xuất Cho `QA-46B` (Sau Khi Có Kết Quả `QA-46A`)

| Đợt sửa tại `QA-46B` | Mã Finding từ `VERIFY-45` | Mục tiêu kỹ thuật cốt lõi |
|---|---|---|
| **Ưu tiên 1 (`P0` Kế toán kho – giá vốn)** | `V45-0001` (`+ V45-0017`) | Kết chuyển nguyên tử `InventoryCostState` khi xuất/nhận điều chuyển kho & điều chỉnh kiểm kê dương; thống nhất công thức `owned = on_hand + in_transit` và đối soát hoàn trả với tầng phân tích. |
| **Ưu tiên 2 (`P1` Khung giao diện & tải trang Web)** | `V45-0002`, `V45-0024`, `V45-0012`, `V45-0019` | Thêm `layout.tsx` bảo vệ cho `/alerts`, `/inventory`, `/knowledge`; sửa triệt để lỗi ref-guard `useEffect` dưới React StrictMode trên `/dashboard` & `/analytics`; đồng bộ `locationId` cho `D08`, nạp lại `orgLocations` khi đổi tenant và hiển thị đủ 17 khối trong Snapshot Modal. |
| **Ưu tiên 3 (`P1` Cô lập bảo mật RBAC / Chi nhánh / Đa tổ chức)** | `V45-0004`, `V45-0005`, `V45-0006`, `V45-0008`, `V45-0016` | Truyền `source_namespace` khi duyệt `LOCATION_SCOPE`; chặn nâng gói trả phí qua `PATCH /tenant`; lọc `shareable_users` và tài nguyên theo `tenant_id`; khóa chặt phạm vi `allowed_location_ids` cho tài khoản `SCOPED` `>=2` chi nhánh; thực thi `require_mfa_for_roles` lúc đăng nhập. |
| **Ưu tiên 4 (`P1` Hợp đồng Mobile `/api/v1` & Cổng chặn dữ liệu/AI)** | `V45-0003`, `V45-0007`, `V45-0009` | Đồng bộ cả 5 hàm gọi API trong `apps/mobile/src/api/client.ts` kèm integration test đối chiếu schema thật; sửa fail-open `QUALITY_HALTED` ở `anomalies` & `alerts`; đưa `/api/v1/ai/insights` qua cổng `LLMOPS-60` và gỡ từ khóa chặn nhầm Marketing trong `verifier.py`. |
| **Ưu tiên 5 (`P1/P2` Toán học mô phỏng, khuyến mãi, nhân quả & sao lưu)** | `V45-0010`, `V45-0011`, `V45-0013`, `V45-0014`, `V45-0015`, `V45-0018`, `V45-0020` | Sửa import `gold_manifest` & tồn kho cho trong `simulation`; kiểm tra điều kiện chiến dịch khi chốt đơn POS; sửa SE cụm DiD & mảng CUPED; tự động quét mọi FK `auth_users.id` trong `audit/backup.py`; kiểm tra lại ACL trích dẫn trong `AGENT-61`. |
| **Ưu tiên 6 (`P3` Công cụ kiểm định, CI & hoàn thiện nhỏ)** | `V45-0021`, `V45-0022`, `V45-0023` | Sửa `verify-gemini-sdk-offline.py`, đưa `apps/mobile` vào `scripts/check.ps1` & `.github/workflows/ci.yml`, nâng ngưỡng timeout `test_launcher_env.py` lên `45s` và hoàn thiện header BFF / `formatCompactVnd`. |

---

## 5. Tài Nguyên Kiểm Thử Có Thể Tái Sử Dụng An Toàn

- **Guard CSDL kiểm thử:** Luôn dùng `TEST_DATABASE_URL` trỏ vào `retail_decision_ai_test` (`:5433`) cùng `services/api/tests/auth/pg_test_guard.py` (`SalesPgTestContext` hoặc schema `sales_test_<hex>`). Tuyệt đối không chạy test phá hủy hay `verify-restore` trực tiếp lên `retail_decision_ai`.
- **Số chuẩn đối chiếu trên `student_retail_v2_1` (`GOLDEN_EXPECTATIONS.md`):**
  - Tổng doanh thu gộp Gold: `4.618.756.400` VND | Tổng đơn duy nhất: `41.136` | Tổng sản lượng: `181.756` | Giá trị đơn trung bình (AOV): `112.280` VND | Dòng giao dịch hợp lệ: `126.465`.
  - Tồn kho chuẩn `stock_balances`: `student_retail_v2_1` = `360` dòng (`SUM = 4.039`); `default_retail` = `360` dòng (`SUM = 8.537`).
- **Tài khoản trình duyệt QA:** Nếu tạo tài khoản tạm để điều khiển browser trên `:3000`, tuyệt đối không sửa/đổi mật khẩu `admin` gốc (`id=1`), ghi chép đầy đủ vào ledger và thu hồi phiên + khóa `is_active = False` khi kết thúc (không `DELETE` khỏi `auth_users` để bảo toàn FK của `central_audit_events`).
