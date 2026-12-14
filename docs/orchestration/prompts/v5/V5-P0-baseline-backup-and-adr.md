# V5-P0 — Đóng Băng Baseline, Sao Lưu An Toàn & Chốt Quy Ước Nghiệp Vụ V5

> **LỆNH THỰC THI CHO ANTIGRAVITY:** Đây là **Giai đoạn 0 (bước mở đầu bắt buộc)** của kế hoạch [MASTER_PLAN_MULTI_BRANCH_PROFIT_AI_V5.md](../../MASTER_PLAN_MULTI_BRANCH_PROFIT_AI_V5.md). Thực thi trọn gói từ kiểm tra hiện trạng → sao lưu an toàn CSDL & mã nguồn → cập nhật tài liệu quyết định kiến trúc/giả định nghiệp vụ → xuất báo cáo bàn giao để sẵn sàng bước sang `V5-P1`. Không sửa mã nguồn ứng dụng hay chạy migration CSDL trong giai đoạn này.

---

## 1. Vai trò & Phạm vi

- **Workspace:** `D:\luufilecode\DoAnTotNghiep`.
- **Vai trò:** Release & Architecture Integrator cho **Bán Lẻ Thông Minh** (`retail-decision-ai`).
- **Mục tiêu GĐ 0:**
  1. Xác minh và ghi nhận chính xác baseline hiện hành (mã nguồn, CSDL PostgreSQL, Gold Lakehouse, `9router :20128`, Web `:3000`, API `:8000`).
  2. Tạo bản sao lưu PostgreSQL có kiểm chứng đọc lại được (`pg_restore --list`) và ghi checksum trạng thái trước V5 để đảm bảo hoàn nguyên 100%.
  3. Ghi nhận chính thức 3 quyết định kỹ thuật & giả định nghiệp vụ của chuỗi V5 (`ADR-V5-01`, `ADR-V5-02`, `ADR-V5-03`) vào `docs/DECISIONS.md` và `docs/UNCONFIRMED_REQUIREMENTS.md`.

---

## 2. Ràng buộc bất biến (Tuyệt đối tuân thủ)

1. Đọc và tuân thủ `AGENTS.md`. **TUYỆT ĐỐI KHÔNG DỪNG, KILL, RESTART HOẶC THAY ĐỔI CẤU HÌNH `9router` tại `http://localhost:20128/`.**
2. Không sửa mã nguồn `apps/` hay `services/`, không chạy migration mới, không sửa dữ liệu trong PostgreSQL hay `data/lake/`.
3. Không lộ secret, mật khẩu, DSN, token hoặc API key trong log, báo cáo, hoặc tài liệu.
4. Không chạy `git clean`, `git reset --hard`, `git commit` hay `git push`.

---

## 3. Tài liệu cần đọc trước khi thực hiện

- `AGENTS.md`
- `docs/orchestration/MASTER_PLAN_MULTI_BRANCH_PROFIT_AI_V5.md` (Phần 0 & Giai đoạn 0)
- `docs/PROJECT_STATUS.md`
- `docs/DECISIONS.md`
- `docs/UNCONFIRMED_REQUIREMENTS.md`
- `docs/DEPLOY_ROLLBACK_RUNBOOK.md`

Áp dụng skills phù hợp: `retail-domain-analysis`, `ponytail`.

---

## 4. Nhiệm vụ chi tiết cần thực hiện

### Bước 4.1 — Kiểm tra sức khỏe runtime & ghi Baseline Factual
1. Kiểm tra `git status --short` (ghi nhận trung thực mọi thay đổi sẵn có, tuyệt đối không ghi đè).
2. Kiểm tra chỉ đọc (read-only) các dịch vụ đang chạy:
   - `9router` tại `http://localhost:20128/` (ghi nhận HTTP status/số model mà không lộ key).
   - FastAPI `http://127.0.0.1:8000/health` và `/health/ready`.
   - Web `http://127.0.0.1:3000/login`.
3. Truy vấn chỉ đọc PostgreSQL (`retail_decision_ai`) ghi nhận snapshot số liệu đối chiếu gốc:
   - `alembic_version`, tổng số bảng `public`.
   - Với từng `source_namespace` (`student_retail_v2_1`, `default_retail`): số đơn `sales_orders`, tổng `total_revenue`, tổng `total_quantity`, số sản phẩm `products` (có `selling_price` và `cost_price`), danh sách `org_locations` và `org_channel_location_mappings`, danh sách `auth_users` hoạt động.
4. Kiểm tra Gold manifest hiện hành (`data/lake/gold/published_gold_manifest.json`) và ghi nhận `snapshot_id`, `gold_run_id`, tổng doanh thu/đơn/sản lượng để đối chiếu ở `V5-P1`.

### Bước 4.2 — Sao lưu an toàn PostgreSQL & Mã nguồn
1. Tạo thư mục `tmp/backups/` (đã nằm trong `.gitignore`, kiểm tra lại để đảm bảo không bị track).
2. Chạy `pg_dump -Fc` xuất CSDL `retail_decision_ai` ra `tmp/backups/retail_decision_ai_pre_v5_<YYYYMMDD>.dump`.
3. Chạy `pg_restore --list` trên tệp `.dump` vừa tạo để xác minh tệp sao lưu toàn vẹn, không rỗng và đọc được đầy đủ.
4. Tính SHA-256 tổng hợp của `apps/web/src` và `services/api/app` làm dấu vết `pre_v5_source_sha256`.

### Bước 4.3 — Ghi nhận 3 ADR & Giả định Nghiệp vụ V5
1. Bổ sung vào `docs/DECISIONS.md`:
   - **`ADR-V5-01` — Phân bổ chi nhánh xác định cho dữ liệu lịch sử tổng hợp (`branch_attribution_basis`):** Quy ước rõ nguồn gắn chi nhánh (`EXPLICIT_ORDER`, `OPERATIONAL_POS`, `CHANNEL_MAPPING`, `HISTORICAL_SYNTHETIC_SPLIT`, `UNMAPPED`), bảo đảm tổng doanh thu & số đơn lệch `0 ₫` và giữ nguyên `data_classification = 'DEMO_SYNTHETIC_DATA'`.
   - **`ADR-V5-02` — Nguồn giá vốn & Minh bạch lợi nhuận gộp (`cost_basis_source`):** Thứ tự ưu tiên `VERIFIED_LEDGER_WAC` → `CATALOG_REFERENCE_COST` → `UNVERIFIED_MISSING_COST` (không gán `NULL -> 0`); luôn công bố là lợi nhuận gộp trước chi phí vận hành kèm `% độ phủ giá gốc`.
   - **`ADR-V5-03` — Khung chấm điểm Sức khỏe Doanh nghiệp `health-v1.0` & Kiến trúc AI Ngữ cảnh 0-LLM thụ động:** Trọng số 6 trụ cột (`20% / 25% / 20% / 15% / 10% / 10%`), ranh giới rõ giữa tầng chấm điểm tất định và tầng diễn giải Gemini grounded qua `EvidenceLedger`.
2. Bổ sung các giả định chưa được doanh nghiệp thật phê duyệt tương ứng vào `docs/UNCONFIRMED_REQUIREMENTS.md`.

### Bước 4.4 — Ghi hồ sơ bàn giao cho Giai đoạn 1
- Tạo tệp `docs/orchestration/handovers/V5-P0.md` chứa bảng số liệu baseline gốc (`0 ₫` reference), đường dẫn tệp `.dump`, `pre_v5_source_sha256`, trạng thái `9router :20128`, và xác nhận sẵn sàng chạy `V5-P1`.

---

## 5. Cổng Kiểm Chứng Bắt Buộc (Gate 0)

- [ ] Tệp `tmp/backups/retail_decision_ai_pre_v5_<YYYYMMDD>.dump` tồn tại, kích thước > 0 và `pg_restore --list` trả `exit code 0`.
- [ ] `9router :20128` còn sống nguyên trạng (cùng PID trước và sau thực thi).
- [ ] `docs/DECISIONS.md`, `docs/UNCONFIRMED_REQUIREMENTS.md`, và `docs/orchestration/handovers/V5-P0.md` đã được cập nhật chính xác, không lộ bất kỳ secret/DSN/password nào.
- [ ] Không có thay đổi nào ngoài các file tài liệu/handover/backup nêu trên (`git status --short` xác minh).

---

## 6. Định dạng Báo cáo Kết thúc

Trình bày trung thực đủ 6 mục chuẩn `AGENTS.md` §10: (1) Đã làm gì, (2) File đã tạo/sửa, (3) Lệnh đã chạy, (4) Kết quả kiểm chứng Gate 0, (5) Vấn đề còn tồn tại/Blocker (nếu có), (6) Xác nhận sẵn sàng chạy prompt **`V5-P1`**.
