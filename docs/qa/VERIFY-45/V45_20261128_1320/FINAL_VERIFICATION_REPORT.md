# Báo Cáo Kiểm Chứng Toàn Hệ Thống Sau 45 Bước — `VERIFY-45` (`V45_20261128_1320`)

> **Kết luận tổng thể:** **`VERIFICATION_COMPLETE_WITH_FINDINGS`** (Đã hoàn tất kiểm chứng thực nghiệm toàn hệ thống, phát hiện **`24` vấn đề** gồm **`1 P0`, `12 P1`, `8 P2`, `3 P3`** cần chuyển giao cho `QA-46A` / `QA-46B`).
> **Kỷ luật giai đoạn:**
> - **`VERIFY-45`:** ĐÃ THỰC THI XONG (`Run ID: V45_20261128_1320`).
> - **`QA-46A` (Audit sâu từng nút/control/trạng thái trực quan trên browser):** `NOT_STARTED` — chưa chạy theo đúng thứ tự người dùng yêu cầu.
> - **`QA-46B` (Khắc phục lỗi & kiểm thử hồi quy sau sửa):** `NOT_STARTED` — **không chỉnh sửa bất kỳ dòng mã ứng dụng nào trong lượt này** (`app_code_sha256 = a746db54ab655cda917912886e4032aa693e229016fdb412f13954b201697c2a` giữ nguyên 100% trước và sau kiểm thử).

---

## 1. Dấu Vân Tay Nguồn, Môi Trường & Trạng Thái Bảo Vệ Hạ Tầng

| Hạng mục | Giá trị xác thực đầu ca & cuối ca | Trạng thái |
|---|---|---|
| Workspace | `D:\luufilecode\DoAnTotNghiep` | Nguyên vẹn |
| Git revision | Nhánh `main` chưa có commit lịch sử (`UNBORN_MAIN_NO_COMMITS`) — dùng SHA-256 cây tệp tất định làm định danh bất biến | Đã ghi nhận trung thực |
| `app_code_sha256` (`763` tệp mã nguồn & cấu hình ngoài `docs/`) | `a746db54ab655cda917912886e4032aa693e229016fdb412f13954b201697c2a` | **Khớp 100% trước/sau (`0` dòng app bị sửa)** |
| Tiến trình bảo vệ tuyệt đối `9router` | `http://localhost:20128/` (`PID 11268`, `HTTP 307`) | **Nguyên trạng, không chạm/dừng/restart** |
| Giao diện Web chuẩn | `http://127.0.0.1:3000` (`PID 30700`, `HTTP 200`, giữ nguyên `apps/web/.next`) | **Hoạt động bình thường** |
| Backend FastAPI nội bộ | `http://127.0.0.1:8000` (`PID 35972`, `/health` `200`, `/health/ready` `200`, OpenAPI `420` paths / `462` operations) | **Hoạt động bình thường** |
| CSDL vận hành chính (`retail_decision_ai`, `:5433`) | `alembic_version = 20261128_0044`, `208` bảng `public`, `active_admins = ["admin"]` (`id=1`), `sales_orders`: `student_retail_v2_1=41.136`, `default_retail=1.800`; `stock_balances`: `student_retail_v2_1=360` (`4.039`), `default_retail=360` (`8.537`) | **Nguyên vẹn 100%, `0` schema rác** |
| CSDL kiểm thử cô lập (`retail_decision_ai_test`, `:5433`) | Mọi ca tích hợp/reproducer chạy trên schema tạm `sales_test_<hex>` / `audit_restore_<hex>` với `pg_test_guard.py` chặn ghi nhầm vào `retail_decision_ai` | **Đã dọn sạch `0` schema tạm còn sót** |
| Con trỏ Gold & ML Champion | `4/4` SHA-256 (`published_gold_manifest.json`, `suite_20261125_015345_081834_325dda`, `retail_student_pack_v2_1`) | **Nguyên vẹn 100%** |

---

## 2. Kết Quả Phủ Kiểm Chứng Trên 4 Trục (`45` Prompts · `206` Mục · `D01–D20` · `462` API Operations)

### 2.1. Tổng hợp `45` Prompt phát triển (`PROMPT_01_45_MATRIX.csv`)
- **Tổng số task đã kiểm tra mã nguồn + hợp đồng API + bài kiểm thử thực tế:** `45/45` (`01 BASE-40` .. `45 OVERVIEW-73`).
- **Tình trạng triển khai thực tế (`implementation_status`):**
  - `IMPLEMENTED`: `37/45` task có đầy đủ mô hình dữ liệu, dịch vụ nghiệp vụ, router `/api/v1`, giao diện tiếng Việt và bài kiểm thử.
  - `PARTIAL`: `8/45` task đã triển khai phần cốt lõi nhưng còn lỗ hổng tích hợp hoặc lệch hợp đồng đáng kể (`05 ORG-45`, `09 JOBS-58`, `18 ANOMALY-49`, `19 ALERTS-36`, `26 STOCK-28`, `29 FINANCE-31`, `44 MOBILE-54`, `45 OVERVIEW-73`).
  - `STUB` / `MISSING`: `0/45` (không có phân hệ nào bị bỏ rỗng giả tạo).
- **Trạng thái kiểm chứng hiện hành (`current_verification_status`):**
  - `VERIFIED_PASS` (không phát hiện lỗi cục bộ trong phạm vi cục bộ): `8/45` (`14 DASH-47`, `15 FORECAST-33A`, `16 FORECAST-33B`, `27 PURCHASE-29`, `38 OPS-39`, `42 CONNECT-71` phần local/simulated, v.v. — chi tiết từng dòng trong [PROMPT_01_45_MATRIX.csv](PROMPT_01_45_MATRIX.csv)).
  - `VERIFIED_WITH_GAPS` / `FAILED`: `37/45` (có ít nhất một phát hiện trong `V45-0001..V45-0024` hoặc giới hạn tích hợp ngoài cần xử lý tại `QA-46B`).

### 2.2. Tổng hợp `206` Năng lực thuộc `30` Nhóm (`FEATURE_206_MATRIX.csv`)
- Giữ nguyên 100% mốc đối chiếu lịch sử ngày `2026-11-24` (`40 CODE_PRESENT`, `69 PARTIAL`, `97 NOT_FOUND_IN_REVIEW`) và gắn kết quả kiểm chứng mới cho cả `206` mục:
  - `FAILED`: `6` mục thuộc chuỗi kết chuyển giá vốn chuyển kho/kiểm kê – lợi nhuận gộp (`F5-06`, `F5-07`, `F5-08`, `F6-01`, `F6-02`, `F6-03` — do `V45-0001`).
  - `VERIFIED_WITH_GAPS`: `159` mục hoạt động được luồng chính nhưng gắn với một hoặc nhiều findings cần hoàn thiện ở `QA-46B`.
  - `VERIFIED_PASS`: `41` mục vượt qua toàn bộ kiểm thử tự động, Data Oracle và chuỗi tích hợp không có lỗi mở.
  - `9` mục phụ thuộc nhà cung cấp/hạ tầng ngoài hoặc thiết bị di động vật lý được tách minh bạch ở chế độ `SIMULATED_EXTERNAL` / `NOT_RUN_PHYSICAL_DEVICE` (xem [EXTERNAL_AND_NATIVE_LIMITATIONS.md](EXTERNAL_AND_NATIVE_LIMITATIONS.md)).

### 2.3. Tổng hợp `20` Khối Dashboard Điều Hành (`DASHBOARD_D01_D20_MATRIX.csv`)
- **`9/20` khối `VERIFIED_PASS`:** `D03`, `D05`, `D09`, `D11`, `D12`, `D14`, `D16`, `D17`, `D19` (đúng RBAC 4 vai trò, `0` lượt gọi LLM trả phí thụ động, `0` từ cấm `demo`/`mock`/`synthetic`, báo trung thực `0,0%` ánh xạ chi nhánh vật lý trên `D09`, WAPE thực trên `D05`, xuất `.xlsx` nhị phân khớp 100% số tiền VND trên `D14`).
- **`11/20` khối `VERIFIED_WITH_GAPS`:**
  - `D04`, `D06`, `D07`, `D08`: Số liệu sau khi nạp khớp tuyệt đối Data Oracle (`4.618.756.400 ₫`, `41.136` đơn, `181.756` sản lượng, AOV `112.280 ₫`), **nhưng lần tải đầu tiên dưới React StrictMode bị kẹt ở Skeleton xám cho tới khi bấm thủ công `Tải lại` / `Áp dụng` (`V45-0024`)**, và `D08` thiếu `!appliedFilters.locationId` (`V45-0012`).
  - `D01`: `AppShell` 4 nhóm / 28 tuyến chuẩn trên `/dashboard`, nhưng 3 trang đích `/alerts`, `/inventory`, `/knowledge` thiếu `layout.tsx` làm mất Sidebar/Header khi điều hướng sang (`V45-0002`).
  - `D02`, `D10`, `D13`, `D15`, `D18`, `D20`: Gắn với các lỗi đồng bộ khi chuyển tenant (`V45-0019`), lộ danh sách `shareable_users` chéo tenant (`V45-0006`), cổng chặn batch lỗi fail-open (`V45-0007`), kết chuyển giá vốn chuyển kho (`V45-0001`), và ghim snapshot mô phỏng (`V45-0010`).

### 2.4. Hợp đồng API `/api/v1` & BFF (`API_CONTRACT_MATRIX.csv`)
- Đã kiểm kê đầy đủ **`420` paths / `462` operations** từ `/openapi.json` thực tế:
  - Mọi endpoint nghiệp vụ đều dưới `/api/v1/*` (ngoại trừ `/health` và `/health/ready`).
  - Các webhook máy-tới-máy ký HMAC (`sources/{id}/webhook`, `sources/{id}/cdc-events`, `billing/webhooks/...`) được chặn chủ đích `404` trên Web BFF để không lộ bề mặt trình duyệt.
  - BFF kiểm tra chặt `Origin`/`Referer` cho phương thức ghi (`403 ORIGIN_NOT_ALLOWED`), ẩn `access_token` khỏi JSON trình duyệt (`HttpOnly` cookie), và chặn giả mạo `X-Tenant-ID` (`403`).
  - Phát hiện **5 điểm lệch hợp đồng giữa `apps/mobile/src/api/client.ts` và Backend `/api/v1`** (`V45-0003`, đã tái hiện bằng `REPRO-05`).

---

## 3. Kết Quả Chạy Thực Tế Các Bộ Kiểm Thử & Lệnh Đo (`COMMAND_RESULTS.json`)

> Mọi lệnh dưới đây đều được chạy mới trực tiếp trong phiên `V45_20261128_1320` trên `app_code_sha256 = a746db54ab655cda917912886e4032aa693e229016fdb412f13954b201697c2a`.

| Mã lệnh / Nhóm | Bề mặt | Kết quả thực tế | Thời gian | Bằng chứng |
|---|---|---|---|---|
| `CMD-PYTEST-FULL` | `services/api` (`retail_decision_ai_test`) | `370 passed, 2 failed, 0 skipped, 24 warnings` (2 ca subprocess `15s` trong `test_launcher_env.py` bị timeout cold-import khi CPU bận) | `1040,12s` | `evidence/cmd_pytest_full.txt`, `evidence/pytest_full_junit.xml` |
| `CMD-PYTEST-LAUNCHER-ISOLATED` | `services/api/tests/ai/test_launcher_env.py` | **`7 passed` (`0` failed)** -> xác nhận đủ **`372/372` bài pytest** hoạt động đúng logic (ghi nhận độ nhạy timeout `15s` tại `V45-0022`) | `40,35s` | `evidence/cmd_pytest_launcher_isolated.txt` |
| `CMD-WEB-UNIT` | `apps/web` | **`137/137 passed` (`0` failed)** | `2,69s` | `COMMAND_RESULTS.json` |
| `CMD-WEB-LINT` & `CMD-WEB-TYPECHECK` | `apps/web` | **`PASS` (`exit 0`, `0` lỗi ESLint/TS)** | `14,6s` | `COMMAND_RESULTS.json` |
| `CMD-WEB-BUILD-ISOLATED` | `apps/web` (`NEXT_DIST_DIR=.next-verify45`, không đụng `.next`) | **`PASS` (`36/36` routes biên dịch thành công, đã khôi phục `next-env.d.ts` và xóa `.next-verify45`)** | `74,2s` | `COMMAND_RESULTS.json` |
| `CMD-MOBILE-UNIT` & `TYPECHECK` | `apps/mobile` | **`8/8 passed` (`0` failed), `tsc --noEmit` `exit 0`** | `3,1s` | `COMMAND_RESULTS.json` |
| `CMD-MOBILE-EXPORT-WEB/ANDROID` | `apps/mobile` (`expo export` ra thư mục scratch) | **`PASS` (`271` modules Web; `728` modules / `2,12 MB` `.hbc` Android Hermes bundle)** | `41,8s` | `COMMAND_RESULTS.json` |
| `CMD-OPS-SECURITY-SCAN` | Toàn bộ kho mã & tài liệu | **`PASSED` (`0` rò rỉ bí mật, `0` lỗi AST bảo mật)** | `1,9s` | `COMMAND_RESULTS.json` |
| `CMD-OPS-LOAD-BASELINE` | FastAPI `:8000` | **`PASSED` (`30/30` `2xx`, `0` `5xx`, `P50=21,92ms`, `P95=36,82ms`)** | `2,4s` | `COMMAND_RESULTS.json` |
| `CMD-OPS-VERIFY-RELEASE` | Đóng gói sạch không chạm `dist/` | **`PASSED` (`0` tệp `.env`/bí mật/đuôi cấm)** | `3,2s` | `COMMAND_RESULTS.json` |
| `CMD-GEMINI-SDK-OFFLINE` | `scripts/verify-gemini-sdk-offline.py` | **`FAIL` (`exit 1`, `ModuleNotFoundError: No module named 'google'`)** -> ghi nhận `V45-0021` | `0,4s` | `COMMAND_RESULTS.json` |
| `WAVE-3-ORACLE-AND-NEG` | DuckDB Gold + PostgreSQL + BFF/API | **`11/11 PASS`** (`ORA-GOLD-001` khớp `4.618.756.400` VND / `41.136` đơn / `181.756` đơn vị; `ORA-PG-STOCK-002`; `ORA-ML-ART-003`; `8` ca âm CSRF/RBAC/Tenant/SQLi) | `3,8s` | `GOLDEN_EXPECTATIONS.md`, `TEST_EXECUTIONS.jsonl` |
| `WAVE-3-REPRODUCERS` | `REPRO-01` .. `REPRO-10` trên `retail_decision_ai_test` | **`10/10` kịch bản tái hiện lỗi runtime thành công (`100%` có số đo thực tế)** | `12,1s` | `evidence/reproducers_runtime.json` |
| `WAVE-4-TWELVE-CHAINS` | `CHAIN-01` .. `CHAIN-12` xuyên module trên `retail_decision_ai_test` | **`12/12 PASS`** (từ Ingest -> Gold -> METRIC-41 -> POS/WAVG/Return -> CDC -> Forecast -> Replenish -> AI/LLMOps -> RAG/Agent -> Marketing/Recommender/Causal -> ACL/XLSX -> MFA/Tenant/Billing -> Audit/Backup -> Mobile Parity) | `21,9s` | `evidence/twelve_chains_runtime.json` |
| `WAVE-5-BROWSER-CAPTAIN` | Playwright Chrome tuần tự tại `http://127.0.0.1:3000` | **`BROWSER-J01`, `J02`, `J04` `PASS` (sau khi kích hoạt làm mới qua `V45-0024`); `BROWSER-J03` tái hiện trực quan `V45-0002`** (`13` ảnh chụp màn hình sạch bí mật, `0px` tràn ngang trên `1920/1280/768/375/720x450`) | `71,2s` | `evidence/browser/browser_journeys_summary.json` |

---

## 4. Tóm Tắt `24` Phát Hiện Lỗi Theo Mức Độ Nghiêm Trọng (`FINDINGS.md` / `FINDINGS.json`)

### Mức `P0` — Nghiêm trọng nhất (Sai lệch kế toán giá vốn & lợi nhuận gộp): `1` phát hiện
- **`V45-0001` (`REPRO-09`):** Xuất/nhận điều chuyển nội bộ (`TRANSFER_OUT`/`TRANSFER_IN`) và điều chỉnh kiểm kê dương (`STOCKTAKE_ADJUST`, `ADJUSTMENT`) trong `STOCK-28` chỉ ghi `StockLedgerEntry` mà **không cập nhật/kết chuyển `InventoryCostState` (`PURCHASE-29`)**. Hệ quả đã chứng minh bằng số trên runtime: nhập `100` sp @ `10.000 ₫` tại Kho Tổng (`1.000.000 ₫`), chuyển `60` sp sang Cửa hàng Q1 rồi bán `10` sp -> Kho Tổng còn `40` sp nhưng báo giá trị tồn **`1.000.000 ₫` (phóng đại `2,5` lần)**, còn Cửa hàng Q1 tồn `50` sp bị gắn `UNVERIFIED_OPENING_ONLY` (`verified_costed_qty=0`) làm đơn bán tại Q1 mất hoàn toàn giá vốn và `gross_profit_vnd = null`.

### Mức `P1` — Lỗi chức năng, bảo mật cô lập, hợp đồng đa nền tảng & hiển thị chính: `12` phát hiện
- **`V45-0002` (`BROWSER-J03`):** Thiếu tệp `layout.tsx` tại `apps/web/src/app/{alerts,inventory,knowledge}/` khiến cả 3 trang mất hoàn toàn khung `AppShell` (Sidebar, Header, chuông thông báo, bộ chuyển tổ chức) và thiếu cổng `redirect("/login")` phía máy chủ (`GET /knowledge` ẩn danh trả `HTTP 200`).
- **`V45-0024` (`BROWSER-J01`, `BROWSER-J04`):** Lỗi race `useEffect` + `window.setTimeout(..., 0)` dưới React StrictMode tại `dashboard-view.tsx:1951-2003` và `analytics-view.tsx:477-513` gán sớm `lastSeenSearchParamsRef` / `committedQueryRef` trước khi timer chạy; khi cleanup hủy timer và effect chạy lần 2 thì hàm thoát sớm, làm **lần mở đầu tiên của `/dashboard` và `/analytics` trên `:3000` bị kẹt vô hạn ở khung Skeleton xám** cho tới khi bấm `Tải lại`/`Áp dụng` (riêng `/analytics` ẩn cả thanh bộ lọc bên trong `<AnalyticsSkeleton />`).
- **`V45-0003` (`REPRO-05`):** `5` lỗi lệch hợp đồng API trong `apps/mobile/src/api/client.ts` (sai đường dẫn `/triage` thay vì `/reviews` `404`, sai đường dẫn `/approve` `404`, sai `POST` thay vì `PUT` trên `/alerts/channels/preferences` `405`/`404`, truyền `horizon=14` tới `/forecast/latest` chỉ nhận `7` `422`, và đọc sai trường `verifyLoginMfa` khiến MFA Mobile luôn thất bại).
- **`V45-0004` (`REPRO-03`):** Phê duyệt yêu cầu cấp quyền phạm vi chi nhánh (`LOCATION_SCOPE` -> `APPROVE`) tại `POST /api/v1/identity/access-requests/{id}/decide` crash **`HTTP 500`** do truyền thiếu cột `NOT NULL source_namespace` cho `UserLocationMembership`.
- **`V45-0005` (`REPRO-04`):** Lỗ hổng vượt kiểm soát thanh toán gói trả phí: `PATCH /api/v1/tenant/admin/tenants/{id}` cho phép đổi thẳng `tier="ENTERPRISE"` (`HTTP 200`, mở toàn bộ quyền lợi `SAAS-70`) trong khi `PUT /api/v1/saas/subscription` chặn `403` khi chưa cấu hình cổng thanh toán.
- **`V45-0006` (`REPRO-07`):** Rò rỉ danh sách người dùng (`shareable_users`) và xung đột tài nguyên nền giữa các tổ chức (Tenant B nhìn thấy tài khoản của Tenant A trong `/api/v1/dashboard/workspace`; một số bảng `analytics`, `reports`, `scenarios`, `jobs` lọc theo `source_namespace` dùng chung thay vì `tenant_id`).
- **`V45-0007` (`REPRO-01`, `REPRO-02`):** Cổng chặn chất lượng dữ liệu khi có lô bị dừng (`QUALITY_HALTED`) bị **fail-open** trong `anomalies/service.py` (không truyền `session` vào `get_quality_overview`) và `alerts/service.py` (đọc tên trường không khớp trên `QualityOverviewResponse`), khiến quét bất thường vẫn chạy `200` và quy tắc cảnh báo `DATA_QUALITY_DEGRADED` không bao giờ phát sự kiện.
- **`V45-0008` (`REPRO-06`):** Tài khoản giới hạn chi nhánh (`SCOPED`) khi được gán `>= 2` chi nhánh bị rơi về `effective_location_id = None` -> đọc số liệu `overall` toàn chuỗi trong công cụ AI giám sát dự báo, đồng thời một số endpoint `products`, `sales/imports`, `lakehouse`, `recommender`, `experiments` chưa lọc hết theo `UserLocationScope`.
- **`V45-0009` (`REPRO-06`):** Endpoint cũ `POST /api/v1/ai/insights` (vẫn gắn trên `/decisions` và `/reports`) đi vòng qua toàn bộ quản trị `LLMOPS-60` (quota, ngân sách, cache, `EvidenceLedger`), và danh sách từ khóa cấm cũ trong `verifier.py` chặn nhầm câu hỏi về chiến dịch khuyến mãi (`MARKETING-62`) dù công cụ đã triển khai.
- **`V45-0010` (`REPRO-10`):** Lỗi import sai tên module `app.data_pipeline.metadata` trong `simulation/service.py` khiến `_resolve_active_gold_snapshot_id` luôn trả `None` (tắt phát hiện phiên chụp cũ), cộng thêm lỗi không trừ tồn xuất điều chuyển tại kho cho trong Monte Carlo đa điểm, bỏ qua `window_days` khi tính kỳ nền `DecisionProposal`, và kiểm tra trần tồn dư đơn lẻ khi chỉnh tay `REPLENISH-34`.
- **`V45-0011`:** Lỗi nghiệp vụ khuyến mãi/thống kê/đồng thuận: xác nhận đơn POS bỏ qua kiểm tra sản phẩm/phân khúc/trần chiến dịch `MARKETING-62`, bộ ước lượng `DID_PANEL_CLUSTER` chưa tính sai số chuẩn cụm & lệch mảng `CUPED` khi có `null` (`CAUSAL-64`), và tắt `mask_pii_by_default=False` làm lộ PII hàng loạt không qua ABAC/nhật ký kiểm toán (`CUSTOMER-38`).
- **`V45-0012`:** Khối `D08` (`Cơ cấu theo danh mục`) trên `/dashboard` thiếu `!appliedFilters.locationId` tại `dashboard-view.tsx:3096`, làm hiển thị tổng toàn chuỗi khi lọc theo cửa hàng.

### Mức `P2` (`8` phát hiện: `V45-0013` .. `V45-0020`) & Mức `P3` (`3` phát hiện: `V45-0021` .. `V45-0023`)
- Gồm: lỗi `verify-restore` `503` khi `include_auth_partition=False` thiếu 46 cột FK (`V45-0013`, `REPRO-08`); `AGENT-61` thiếu kiểm tra lại ACL trích dẫn khi mở lại phiên cũ (`V45-0014`); lặp đường dẫn `source_namespace` trong `anomalies` & gán cứng `0.80` median coverage tầng DQ (`V45-0015`); `require_mfa_for_roles` chưa chặn lúc đăng nhập & `enforce_abac_access` mới gắn trên 2 router (`V45-0016`); hoàn trả `FINANCE-31` chưa phản ánh ngược về Gold Parquet doanh thu gộp & lệch quy ước `in_transit` trên 3 thẻ kho (`V45-0017`); thiếu chặn tiền tố `+, -, @` khi nhập CSV/XLSX & lỗi drill-down danh mục sang `/sales?q=` (`V45-0018`); chuyển tenant khóa cứng ô chọn chi nhánh trên `/dashboard` & Snapshot Modal mới vẽ `11/17` khối (`V45-0019`); lệch mã HTTP `200` vs `503` trên `mobile/push/test-dispatch` và chồng lấn bảng giá (`V45-0020`); lỗi `verify-gemini-sdk-offline.py` & thiếu Mobile trong `check.ps1`/`ci.yml` (`V45-0021`); độ nhạy timeout `15s` `test_launcher_env.py` (`V45-0022`); và các chi tiết hoàn thiện BFF/UI nhỏ (`V45-0023`).

---

## 5. Sổ Cái Dữ Liệu Kiểm Thử, Dọn Dẹp & Các Giới Hạn Ngoài Phạm Vi Cục Bộ

1. **Dữ liệu kiểm thử & dọn dẹp (`TEST_DATA_LEDGER.csv`):**
   - Toàn bộ `REPRO-01..10` và `CHAIN-01..12` chạy trên schema tạm `sales_test_<hex>` của `retail_decision_ai_test` và đã `DROP SCHEMA ... CASCADE` sạch 100%.
   - Hai tài khoản QA trình duyệt tạm (`v45_admin_qa`, `v45_viewer_qa`) đã được thu hồi toàn bộ phiên, xoay mật khẩu ngẫu nhiên, hạ quyền `viewer` và khóa `is_active = False` ngay trong khối `finally` (giữ dòng không hoạt động để bảo toàn khóa ngoại lịch sử của bảng kiểm toán bất biến `central_audit_events`). Chỉ còn duy nhất `admin` gốc (`id=1`) đang hoạt động.
2. **Giới hạn trung thực chưa kiểm live ngoài máy cục bộ (`EXTERNAL_AND_NATIVE_LIMITATIONS.md`):**
   - Nguồn dữ liệu hiện hành là `DEMO_SYNTHETIC_DATA` (chưa có dữ liệu doanh nghiệp thật `REAL_DATA`).
   - Các tích hợp bên ngoài chưa cấp secret/sandbox thật (`OIDC Google/Microsoft`, cổng thanh toán `SAAS-70`, gửi email `SMTP`, đẩy `FCM/APNs/Expo Push`, driver tùy chọn `pymysql`/`pyodbc`, hạ tầng Docker `Iceberg REST + MinIO`, workflow `.github/workflows/ci.yml` trên GitHub Actions, và thiết bị vật lý `iOS/Android`) đều đã được kiểm chứng cơ chế **fail-closed trung thực** ở mức local/simulated và **không báo khống là đã chạy live**.
   - Lượt `VERIFY-45` thực hiện hành trình trình duyệt chức năng tiêu biểu (`BROWSER-J01..04`), **chưa thực hiện audit trực quan từng nút/tab/hover/chart/animation trên toàn bộ 28 trang** — phần đó thuộc nhiệm vụ chuyên biệt của **`QA-46A`**.

---

## 6. Đề Xuất Hành Động Tiếp Theo (Chuyển Giao Cho `QA-46A` Rồi `QA-46B`)

1. **Bước kế tiếp ngay sau lượt này — Chạy prompt `QA-46A`:**
   - Dùng [QA46_HANDOFF.md](QA46_HANDOFF.md) làm hồ sơ đầu vào chính thức.
   - Yêu cầu đội `QA-46A` dùng trình duyệt kiểm tra trực tiếp từng trang/tab/modal/drawer/chart/hover/trạng thái Loading–Empty–Error trên cả 28 tuyến (lưu ý bấm `Tải lại` khi gặp `V45-0024` trên `/dashboard` và lưu ý `/analytics` đang bị `V45-0024` che mất thanh lọc dưới React StrictMode), giữ nguyên liên kết `origin_issue_refs` trỏ về `V45-0001..V45-0024`.
2. **Bước cuối cùng — Chạy prompt `QA-46B`:**
   - Khắc phục triệt để theo thứ tự ưu tiên **`P0` (`V45-0001`) -> `P1` (`V45-0002`, `V45-0024`, `V45-0003`..`V45-0012`) -> `P2` -> `P3`** kết hợp các phát hiện giao diện chi tiết từ `QA-46A`, sau đó chạy lại trọn bộ `pytest`, Web/Mobile build, `v45_bug_reproducers.py`, `v45_twelve_chains.py` và Playwright trước khi đóng từng mã lỗi.
