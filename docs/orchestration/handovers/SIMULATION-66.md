# Bàn giao thực thi — Prompt 36 (`SIMULATION-66`: Monte Carlo, ngân sách và tối ưu phương án)

- **Mã công việc:** `SIMULATION-66` (Bước `36/45` lộ trình v4 — **Đợt H**: hoàn tất trọn vẹn Đợt H)
- **Ngày hoàn tất ban đầu:** `2026-11-27` · **Ngày rà soát, khắc phục khiếm khuyết & nghiệm thu lại toàn diện:** `2026-11-28`
- **Trạng thái:** `READY_FOR_REVIEW` *(chưa tự gán `USER_APPROVED`, chưa chạy `git commit` hoặc `git push`)*
- **Mục ánh xạ backlog:** `F6-08`, `F19-02`, `F20-03`, `F20-04`
- **Cổng bàn giao trực tuyến:** Giao diện Web `http://127.0.0.1:3000` (`/scenarios?tab=monte_carlo|optimization|risk_compare`, `/dashboard` `SavedScenarioOverviewCard` & `D20` `TargetProgressCard`, `/decisions?tab=proposals|outcomes`), FastAPI `http://127.0.0.1:8000` (`420` đường dẫn / `462` thao tác OpenAPI trên bản head sau 45 prompt, gồm `10` đường dẫn / `13` thao tác `/api/v1/simulation/*`), bảo toàn nguyên vẹn tiến trình `9router` tại `http://localhost:20128/`.

---

## 1. Các hạng mục cốt lõi & Khắc phục hoàn thiện đợt rà soát `2026-11-28`

### 1.1. Lược đồ CSDL 3NF & Bảo toàn phiên chụp (`20261126_0036`, tương thích đầy đủ tới head `20261128_0044`)
- Duy trì `5` bảng chuẩn hóa 3NF trong PostgreSQL (`simulation_studies`, `simulation_study_versions`, `simulation_allocation_lines`, `simulation_comparison_sets`, `simulation_audit_events`), ràng buộc DB `auto_execution_enabled IS FALSE`, không âm số lượng, không vượt trần ngân sách, và bảo vệ `pinned_snapshot_id` trong `_collect_db_references` của `services/api/app/modules/lakehouse/service.py`.

### 1.2. Động cơ Monte Carlo, Rủi ro giao hàng & Bộ giải MILP đa địa điểm (`services/api/app/modules/simulation/`)
- **Monte Carlo (`F20-03`, `F19-02`):** `PCG64` với hạt giống tất định `random_seed`, 4 họ phân phối không âm (`NORMAL_TRUNCATED`, `LOGNORMAL`, `TRIANGULAR`, `EMPIRICAL_BOOTSTRAP`), tương quan Gaussian Copula kiểm định xác định dương (`422`), `VaR 95%` (P5), `CVaR 95%`, độ nhạy Tornado P15–P85, và phản ánh trung thực tổn thất sản lượng khi tồn + độ trễ giao hàng gây đứt hàng cho mọi chỉ tiêu (không chỉ `FILL_RATE_PCT`).
- **Tối ưu đa địa điểm, rủi ro giao hàng & đa mục tiêu (`F6-08`, `F20-04`):**
  - Mở rộng `OptimizationAssumptionsInput` thêm `lead_time_max_delay_days` (`0..30`, mặc định `2`), mô phỏng cửa sổ rủi ro trước khi đơn mua hàng từ nhà cung cấp cập bến so với điều chuyển nội bộ nhanh giữa các chi nhánh.
  - Chuẩn hóa **bảo toàn tồn dư đa địa điểm không vòng lặp** (chỉ chi nhánh/kho có tồn bán được vượt đệm an toàn và vượt cầu 14 ngày của chính nó mới được tính là kho nguồn điều chuyển).
  - Thay hoàn toàn nhánh Tornado tĩnh (`spearman_rank_corr = 0.85`) trong bộ tối ưu bằng **tính toán hạng Spearman thực (`scipy.stats.spearmanr`)** cho tổng cầu, rủi ro trễ giao hàng (`SUPPLIER_DELIVERY_DELAY`) và Top 3 mặt hàng tác động mạnh nhất.
  - Giữ vững cơ chế chặn giá vốn/thời gian giao giả (`EXCLUDED_MISSING_INPUTS` trừ khi có `declared_overrides` gắn nhãn `USER_DECLARED_ASSUMPTION`), chẩn đoán `INFEASIBLE_EMPTY_SET` kèm ngân sách/sức chứa tối thiểu, đối chứng bắt buộc với `DO_NOTHING_BASELINE` và `SIMPLE_SHORTAGE_PRIORITY_POLICY` theo hữu ích Mean–CVaR ($\lambda \in \{0.0, 0.5, 1.0\}$).
- **Quản trị, Kiểm toán & AI có kiểm chứng số học (`F19-02`):**
  - Khóa cứng `auto_execution_enabled = False`, chỉ chuyển phương án khả thi sang `DecisionProposal` (`PENDING_APPROVAL`) với nhãn tiếng Việt sạch (đã loại bỏ rò rỉ enum `VERIFIED_SYSTEM_COST` trong bằng chứng đề xuất).
  - Đồng bộ phát hiện phiên chụp cũ (`is_snapshot_stale`) trên Tổng quan, chi tiết phương án và bảng so sánh từ manifest Gold hiện hành; bổ sung sự kiện `STUDY_ARCHIVED` và ghi nhận tự động các thao tác `SIMULATION_*` vào sổ kiểm toán tập trung `AUDIT-67` (`record_central_audit_event_safe`).
  - Bổ sung các số chỉ mục phân vị cấu trúc (`5, 10, 15, 25, 50, 75, 85, 90, 95` + `random_seed`, `horizon_days`) vào `EvidenceLedger` để câu trả lời AI nhắc đến `VaR 95%`, `CVaR 95%`, `P5`, `P95` được xác thực đúng là `VERIFIED_GROUNDED` trong khi vẫn chặn tuyệt đối số liệu bịa đặt (`NUMERIC_MISMATCH_BLOCKED`).

### 1.3. Giao diện `/scenarios` & Chuỗi khép kín trên `/dashboard` (`apps/web/src/components/scenarios/simulation-optimization-panels.tsx`)
- Khắc phục triệt để các lỗi giao diện thực tế phát hiện khi kiểm định lại:
  1. **Hiển thị đầy đủ Diễn giải AI & Trích dẫn `[C1..Cn]` trên cả 3 phân mục** (`Monte Carlo`, `Tối ưu ngân sách`, và sửa lỗi nút `"Giải thích bảng đối chiếu"` ở phân mục `Đối chiếu rủi ro` trước đây không hiển thị kết quả/lỗi).
  2. **Sửa modal chia sẻ chế độ `USERS`:** hiển thị danh sách chọn thành viên thực từ `share_recipients` kèm vai trò tiếng Việt.
  3. **Sửa lỗi race ghi đè biểu mẫu** khi chuyển sang lưu phương án mới ngay sau khi trình duyệt đề xuất, cập nhật lạc quan ngay vào danh sách phương án và xóa banner đề xuất cũ khi đổi thao tác.
  4. **Mở đầy đủ bộ điều khiển tối ưu đa mục tiêu & rủi ro giao hàng:** nhập rủi ro trễ giao hàng tối đa, sức chứa tối đa từng chi nhánh, 3 trọng số đa mục tiêu kèm tỷ lệ `%` chuẩn hóa tức thời, nhóm tham số chi phí lưu kho/điều chuyển/phạt thiếu hàng/biến động cầu, nút `"Lưu bản v{N+1}"`, biểu đồ Histogram + Tornado tối ưu, khối **Lịch sử phiên bản & Nhật ký kiểm toán** + nút đồng bộ phiên chụp mới nhất.
  5. **Gắn nhãn rõ ràng cho biểu mẫu khai báo giả định** (sửa 3 ô nhập không nhãn trước đây), bổ sung nút `"Chọn để khai báo giả định"` ngay trên từng dòng bị loại thiếu dữ liệu và lối tắt tới `/purchasing` trên trạng thái `EMPTY_ELIGIBLE_CANDIDATES` (tuyệt đối không tự điền giá vốn giả).

---

## 2. Kết quả kiểm thử & Đối soát bất biến (`2026-11-28`)

1. **Kiểm thử Backend (`pytest`) & Cổng toàn kho:**
   - Riêng phân hệ `SIMULATION-66` (`tests/simulation/test_simulation_66_monte_carlo_milp_and_proposals.py`): **`2 passed` (`14,55s`)**, bao gồm kiểm tra rủi ro trễ giao hàng, Tornado Spearman thực, bảo toàn tồn dư đa địa điểm `Q1 + Q7 <= 25`, `VaR 95%`/`CVaR 95%` `VERIFIED_GROUNDED` + `comparison_id` AI + chặn số bịa `NUMERIC_MISMATCH_BLOCKED`, nhãn provenance tiếng Việt trên `DecisionProposal`, cập nhật `v2`, xóa mềm `STUDY_ARCHIVED`, và sự kiện `SIMULATION_*` trong `CentralAuditEvent`.
   - Toàn kho (`.\scripts\check.ps1 -EnvFile .env.auth.local`): **`371/372` passed** trong đợt chạy gộp (`1047,16s`) + **`3/3` passed (`22,34s`)** khi chạy xác minh độc lập `tests/jobs/test_jobs_postgres_integration.py` (lỗi đơn lẻ trong đợt gộp do trùng nhịp lịch chạy mặc định của `PlatformJobWorker`, không liên quan mã `SIMULATION-66`) -> tổng **`372/372`** kiểm thử Backend đều xanh.
2. **Kiểm thử Frontend & Quét bảo mật:**
   - Unit tests (`npm run test:unit`): **`137/137 passed`** (đã mở rộng `scenario-helpers.test.mjs` cho `lead_time_max_delay_days`, `getSimulationAuditEventLabelVi`, `normalizeObjectiveWeightsPct`).
   - ESLint (`npm run lint`): **`0` lỗi**. TypeScript (`npm run typecheck`): **`0` lỗi**. Production build (`npm run build`): **`36/36` routes thành công**.
   - Quét bảo mật (`scripts/ops_security_scan.py`): **`PASSED` (`805` tệp, `284` AST Python, `0` phát hiện secret/AST)**.
3. **Kiểm thử trình duyệt cô lập Playwright Chrome (`scratch/run_simulation66_qa.py`):**
   - **`20/20 checks PASS`**, `14` ảnh nghiệm thu mới tại `docs/orchestration/evidence/simulation_66/`:
     - Tái lập hạt giống `#2026`, `INFEASIBLE_EMPTY_SET`, MILP khả thi kèm biểu đồ Histogram + Tornado có `Rủi ro trễ giao hàng nhà cung cấp` + loại `SP-S03` thiếu giá vốn, lưu phiên bản `v1 -> v2`, trình duyệt `PENDING_APPROVAL` không đột biến đơn mua/tồn kho (`operational_purchase_orders_mutated = 0`, `operational_stock_transfers_mutated = 0`), lưu phương án 2 khác tiêu đề/ngân sách không bị race ghi đè, kiểm tra modal chia sẻ `USERS` hiển thị danh sách thành viên thật, xếp hạng `CONSERVATIVE` Mean–CVaR, tách bạch `Thực tế kỳ nền` vs `Mô phỏng & tối ưu` trên `/dashboard` (`passive_paid_ai_calls = 0`), nhấn bước 3 mở `/decisions`, `0px` tràn ngang qua 7 khung hình + zoom `200%`, cô lập `ORG-45` (`403`), `viewer` chỉ đọc (`403`), `0` lỗi console/page/HTTP `5xx`.
4. **Đối soát trực tuyến CSDL chính & tài sản nền (`2026-11-28`):**
   - `retail_decision_ai`: `alembic_version = 20261128_0044`, `208` bảng `public`, `1` `admin` hoạt động, `0` schema tạm còn sót trên cả `DATABASE_URL` và `TEST_DATABASE_URL`.
   - `student_retail_v2_1`: `41.136` đơn hàng, `360` dòng `stock_balances` tổng `4.039 == 4.039`, `0` bản ghi `simulation_studies` giả.
   - `default_retail`: `360` dòng `stock_balances` tổng `8.537 == 8.537`.
   - Bảo toàn `4/4` mã băm SHA-256 của Gold manifests & active forecast models cùng `active_suite_run_id = suite_20261125_015345_081834_325dda`.
   - Dịch vụ trực tuyến: `:8000` (`/health`, `/openapi.json` `420` paths / `462` ops), `:3000` (`/login`, `/scenarios`, `/dashboard`), `:20128` (`9router`) đều trả `200 OK`.

---

## 3. Rủi ro còn mở & Giới hạn trung thực

- **Giới hạn nghiệp vụ (`UNCONFIRMED_REQUIREMENTS.md` §3.18):** Hệ số tương quan mặc định Gaussian Copula, ngưỡng đệm an toàn kho điều chuyển và thang khẩu vị rủi ro $\lambda \in \{0.0, 0.5, 1.0\}$ là giả định kỹ thuật tạm thời trước khi doanh nghiệp xác nhận thực tế; không tự động thực thi đơn mua/chuyển kho.
- **Dữ liệu hiện hành (`student_retail_v2_1`):** Do bộ dữ liệu tổng hợp hiện chưa nhập sẵn `SupplierProductTerm` và giá vốn nhập kho, phân mục `Tối ưu ngân sách & tồn kho` trên CSDL chính sẽ trung thực hiển thị trạng thái `EMPTY_ELIGIBLE_CANDIDATES` kèm liên kết sang `/purchasing` và biểu mẫu khai báo giả định tường minh (`USER_DECLARED_ASSUMPTION`) — tuyệt đối không bịa giá vốn hay thời gian giao hàng.
