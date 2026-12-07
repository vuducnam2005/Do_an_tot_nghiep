# Tiến độ thực thi — Prompt 34 (`CAUSAL-64`)

- **Mã công việc:** `CAUSAL-64` (`34/45`, Đợt H — Khách hàng, chiến dịch, gợi ý và phương pháp nghiên cứu)
- **Mục ánh xạ:** `F7-04`, `F19-04`, `F19-06`, `F24-01`, `F24-02`, `F24-03`, `F24-04`, `F31-04`
- **Ranh giới bảo vệ:** Không giả mạo phân bổ ngẫu nhiên hoặc hiệu quả doanh nghiệp thực tế; không dùng dải dự báo chuỗi thời gian làm khoảng tin cậy tác động nhân quả (`uses_forecast_band_as_effect_ci = False`); tách rạch ròi A/B ngẫu nhiên với các phương pháp quan sát có giả định (`DiD`, `Propensity/AIPW`, độ co giãn giá); bảo vệ tuyệt đối `student_retail_v2_1` & `default_retail`; nối kết quả đo lường có khoảng bất định đúng phương pháp vào khối `D20` trên `/dashboard` (`0` lượt gọi AI trả phí thụ động, không bịa `% thành công`).
- **Trạng thái hiện tại:** `READY_FOR_REVIEW` (`M0–M6 DONE`, chưa tự gán `USER_APPROVED`, chưa `git commit`/`git push`)

## Nhật ký mốc thực thi (M0–M6)

| Mốc | Nội dung | Trạng thái | Ghi chú kiểm chứng |
|---|---|---|---|
| **M0** | Đọc đặc tả `34-CAUSAL-64`, `PROMPT_RULES`, `FEATURE_BACKLOG_V3` (§7, §15, §19, §24, §31), `DASHBOARD_OVERVIEW_SPEC_V4` (`D20`), `DESIGN.md` và xác minh 4 phụ thuộc (`25, 29, 31, 32`) | `DONE` | Xác nhận `DecisionOutcomeEvaluation` (`DEFERRED_TO_CAUSAL_64`), `FINANCE-31`, `CUSTOMER-38`, `MARKETING-62`, `TargetProgressCard` (`D20`). |
| **M1** | Ghi nhận giả định `UNCONFIRMED_REQUIREMENTS.md` (§3.16), thiết kế 5 bảng 3NF `causal_*`, migration `20261126_0034`, RBAC, mã lỗi & bảo vệ snapshot Lakehouse | `DONE` | Tạo `app/modules/experiments/models.py`, migration `20261126_0034` (`ck_causal_runs_never_forecast_band`), quyền `experiments:view`/`experiments:manage` và kiểm thử roundtrip downgrade/upgrade. |
| **M2** | Động cơ tính cỡ mẫu/lực thống kê, A/B Welch+CUPED, DiD kiểm xu hướng song song, Propensity+AIPW kiểm overlap & CATE đa kiểm định Holm-Bonferroni, độ nhạy E-value, đánh giá chính sách quyết định, gói dữ liệu nghiên cứu & pytest | `DONE` | `pytest` đạt `337/337 PASSED` (`0` fail, `0` skip, `525,29s`). |
| **M3** | Giao diện tiếng Việt `/experiments` (4 phân mục + ngăn kéo chi tiết giao thức/kiểm định giả định/biểu đồ Recharts khoảng ước lượng) + unit test Web | `DONE` | `npm run test:unit` đạt `119/119 PASSED`, ESLint `0`, TypeScript `0`, `next build` `34/34` routes. |
| **M4** | Nối kết quả đo lường & khoảng ước lượng đúng phương pháp vào khối `D20` (`TargetProgressCard`) trên `/dashboard`, liên kết hai chiều với `/decisions` & `/marketing` và công cụ đọc AI thứ `11` | `DONE` | Tích hợp `dashboard-d20-causal-linkage` vào `TargetProgressCard` (`VALID_DASHBOARD_WIDGET_IDS = 17`), liên kết từ `/decisions` & `/marketing`, đăng ký `query_causal_impact_overview` (`0` PII). |
| **M5** | Kiểm tra `next build`, kiểm thử trình duyệt cô lập Playwright đa khung hình + zoom 200% và `scripts/check.ps1` | `DONE` | Playwright Chrome cô lập đạt `18/18 PASSED` (`0px` tràn ngang qua 7 khung hình + zoom `200%`, `13` ảnh chụp); `scripts/check.ps1` đạt toàn bộ `5/5` bước. |
| **M6** | Nâng cấp PostgreSQL chính lên `20261126_0034`, khởi động lại `:3000`/`:8000` (bảo toàn `:20128`), cập nhật `ADR-044`, `ARCHITECTURE.md` §25 và hồ sơ bàn giao | `DONE` | DB chính ở `20261126_0034` (`148` bảng), `:3000/:8000/:20128` hoạt động bình thường, hoàn tất `handovers/CAUSAL-64.md` & `evidence/CAUSAL-64_RESULTS.json`. |
