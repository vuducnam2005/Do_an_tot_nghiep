# Bộ Prompt Thực Thi Theo Từng Giai Đoạn — Kế Hoạch V5

> **Tài liệu kế hoạch tổng thể:** [MASTER_PLAN_MULTI_BRANCH_PROFIT_AI_V5.md](../../MASTER_PLAN_MULTI_BRANCH_PROFIT_AI_V5.md)\
> **Quy tắc bất biến xuyên suốt cả 9 prompt:** Tuân thủ `AGENTS.md`, **tuyệt đối không tắt/kill/restart `9router :20128`**, giữ cổng bàn giao duy nhất `http://127.0.0.1:3000` (API `127.0.0.1:8000`), `0` lượt LLM thụ động, chạy đủ Gate kiểm thử và chỉ chuyển giai đoạn khi Gate đạt `PASS`.

---

## Danh Sách 9 Prompt Thực Thi Tuần Tự (GĐ 0 → GĐ 8)

| Thứ tự | Mã Prompt | Tệp Prompt (Bấm để mở & copy nguyên văn) | Phạm vi & Đầu ra chính | Migration / Bàn giao |
|---|---|---|---|---|
| **0** | **`V5-P0`** | [V5-P0-baseline-backup-and-adr.md](V5-P0-baseline-backup-and-adr.md) | Đóng băng baseline, sao lưu `pg_dump`, chốt `ADR-V5-01..03` | `handovers/V5-P0.md` |
| **1** | **`V5-P1`** | [V5-P1-branch-first-data-and-gold-lakehouse.md](V5-P1-branch-first-data-and-gold-lakehouse.md) | Gắn `location_id` + giá vốn/lợi nhuận lên đơn bán & Gold Parquet đa chi nhánh + `GET /api/v1/dashboard/branch-overview` | Migration `20261214_0045` + `V5-P1.md` |
| **2** | **`V5-P2`** | [V5-P2-product-cost-price-and-profitability.md](V5-P2-product-cost-price-and-profitability.md) | Sản phẩm **Giá gốc · Giá bán · Lãi gộp · Biên lãi % · Nhóm biên**, cảnh báo bán lỗ live, ẩn giá gốc theo `finance:view_cost` | `handovers/V5-P2.md` |
| **3** | **`V5-P3`** | [V5-P3-branch-rbac-and-operations.md](V5-P3-branch-rbac-and-operations.md) | Phân quyền `admin` ↔ `branch_manager` ↔ `branch_staff`, tạo tài khoản + gán chi nhánh 1 bước, 4 nghiệp vụ đặc thù chi nhánh, khóa `403` chéo chi nhánh | Migration `20261215_0046` + `V5-P3.md` |
| **4** | **`V5-P4`** | [V5-P4-multi-branch-reports-and-embedded-ai-trend.md](V5-P4-multi-branch-reports-and-embedded-ai-trend.md) | Báo cáo `multi_branch_consolidated` & `branch_profitability`, Excel đa sheet, **Nhúng AI phân tích xu hướng trực tiếp trong `/reports`** + in PDF | `handovers/V5-P4.md` |
| **5** | **`V5-P5`** | [V5-P5-business-health-engine-and-ai-diagnosis.md](V5-P5-business-health-engine-and-ai-diagnosis.md) | Động cơ **Sức khỏe Doanh nghiệp 6 trụ cột (`0–100`)** + Branch Health Scorecard + AI Chẩn đoán Sức khỏe + 2 AI Tools mới + Radar UI | Migration `20261216_0047` + `V5-P5.md` |
| **6** | **`V5-P6`** | [V5-P6-pervasive-contextual-embedded-ai.md](V5-P6-pervasive-contextual-embedded-ai.md) | **AI len lỏi 11 trang dữ liệu** (`POST /api/v1/ai/contextual-insight`, 11 Server Collectors, `PageAiInsightBar`, `ContextualAiDrawer` `Alt+A`, `InlineEntityAiButton`) | `handovers/V5-P6.md` |
| **7** | **`V5-P7`** | [V5-P7-dashboard-redesign-and-smart-filters.md](V5-P7-dashboard-redesign-and-smart-filters.md) | **Thiết kế lại toàn diện `/dashboard`**: Dual-Mode `Toàn chuỗi ↔ 1 Chi nhánh`, Smart Filter Bar, 6 KPI, So sánh chi nhánh, Xu hướng DT–Lợi nhuận–Dự báo | `handovers/V5-P7.md` |
| **8** | **`V5-P8`** | [V5-P8-full-qa-redteam-ai-live-and-deploy.md](V5-P8-full-qa-redteam-ai-live-and-deploy.md) | Kiểm thử toàn hệ thống, Data Oracle `0 ₫`, Red-Team bảo mật 5 vai trò, AI Live `9router :20128`, Deploy Production `http://127.0.0.1:3000` | `docs/qa/V5_MULTI_BRANCH_PROFIT_AI/` + `V5-P8.md` |

---

## Cách Sử Dụng Nhanh

1. **Chạy từng giai đoạn độc lập (khuyến nghị kiểm soát chặt từng mốc):**
   - Gửi trực tiếp nội dung tệp prompt tương ứng (hoặc nhắn ngắn gọn: *"Thực thi đầy đủ prompt `docs/orchestration/prompts/v5/V5-P0-baseline-backup-and-adr.md`"*).
   - Chờ hoàn thành và kiểm tra kết quả Gate `PASS` + tệp `docs/orchestration/handovers/V5-P<N>.md` trước khi chạy giai đoạn kế tiếp.
2. **Chạy ghép cặp hợp lý (tối ưu tốc độ):**
   - Đợt 1: `V5-P0` + `V5-P1` (Nền tảng dữ liệu & Gold đa chi nhánh)
   - Đợt 2: `V5-P2` + `V5-P3` (Giá gốc/Lợi nhuận & Phân quyền + Nghiệp vụ chi nhánh)
   - Đợt 3: `V5-P4` + `V5-P5` (Báo cáo đa chi nhánh + AI xu hướng + Sức khỏe Doanh nghiệp)
   - Đợt 4: `V5-P6` + `V5-P7` (AI len lỏi 11 trang + Thiết kế lại Dashboard)
   - Đợt 5: `V5-P8` (QA toàn diện + Red-Team 5 vai trò + AI Live + Deploy Production)
