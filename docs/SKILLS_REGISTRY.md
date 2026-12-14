# Sổ Đăng Ký Agent Skills & Công Cụ (Skills Registry)

> **whichllm trên PC Server — 2026-12-14:** Đã cài CLI `whichllm 0.6.10` tại `PAC-PC` (`server-pc`, `D:\AI-Tools\whichllm`), kiểm version/dependency/hardware và 6 lượt ranking JSON thành công. Upstream không có `SKILL.md`, không ghi nhận là agent skill đã nạp. Trạng thái `VERIFIED` chỉ áp dụng CLI nhận diện/xếp hạng từ xa; **chưa tải model, cài inference runtime hoặc benchmark LLM thực tế**. Xem [đánh giá AI local](LOCAL_AI_SERVER_ASSESSMENT.md) và giới hạn phép ước tính/bất thường catalog đã được loại khỏi shortlist; 9router giữ nguyên PID và HTTP200.

> **Cập nhật ML-FE-02 (2026-11-22):** Đã sửa các quy tắc sai (ngưỡng 30 ngày, nội suy Seasonal Naive, chọn bằng Test, residual trên Train) trong 3 skill ML (`retail-ml-engineering`, `retail-forecast-validation`, `retail-ml-evaluation`) và 4 workflow ML để khớp chuẩn `target-aware-h7-v1` (ngưỡng 93 ngày, target-aware embargo, chọn bằng Validation, calibration riêng). Chi tiết xem [bàn giao ML-FE-02](orchestration/handovers/ML-FE-02.md).

> **Phạm vi kiểm chứng bổ sung 2026-11-22:** [Audit hiện tại](orchestration/RULES_AND_SKILLS_AUDIT.md) kiểm kê 25 skill và 14 workflow. Các nhãn VERIFIED phía dưới lưu lịch sử sử dụng, không chứng minh toàn bộ phương pháp/feature đã đúng. Phiên này xác minh Graphify query/reflect0.9.101, Playwright CLI/browser0.1.23, uipro version2.15.0; các skill design khác chỉ kiểm kê. Ba skill ML có file đọc được nhưng gate split/baseline/metric còn CHANGES_REQUESTED theo [probe](orchestration/evidence/ML_PROBES.json); không coi VERIFIED là nghiệm thu Phase04. OmniRoute provider/global hooks và khả năng auto-load trên Claude/Antigravity vẫn NOT_VERIFIED/PENDING_USER_ACTION, không thay cấu hình trong audit.

Tài liệu này theo dõi chính xác nguồn gốc, phiên bản, phạm vi cài đặt, trạng thái kiểm chứng và hướng dẫn quản trị toàn bộ Agent Skills bên ngoài, công cụ hỗ trợ và skills nội bộ trong dự án **Retail Decision AI**.

> **Quy tắc trung thực:** Chỉ gắn trạng thái `VERIFIED` sau khi công cụ/skill đã được kiểm chứng hoạt động thực tế trong workspace. Nếu mới chỉ cài file mà chưa chạy thử nghiệm thực tế, giữ trạng thái `INSTALLED`. Nếu cần thao tác xác thực hoặc phê duyệt bảo mật của người dùng, giữ `PENDING_USER_ACTION`.

---

## 1. Bảng Tổng Hợp Trạng Thái

| Tên Skill / Tool | Loại | Repository / Nguồn chính thức | Phiên bản / Commit | Phạm vi | Đường dẫn thực tế | Trạng thái |
|---|---|---|---|---|---|---|
| `whichllm` | External CLI, upstream không có agent skill | `https://github.com/Andyyyy64/whichllm` | `0.6.10`, commit `0ef6bb9b155d8f45f710b2cf670cff856c00639d` | PC Server `PAC-PC`, Python/venv riêng | Remote: `D:\AI-Tools\whichllm\.venv\Scripts\whichllm.exe` | `VERIFIED` — hardware/ranking CLI, không phải inference benchmark |
| `playwright-cli` | External CLI + Skill | `https://github.com/microsoft/playwright-cli` | `@playwright/cli@0.1.23` | Global CLI + Project Skill | `.agents/skills/playwright-cli/SKILL.md` | `VERIFIED` |
| `ponytail` | External Skill | `https://github.com/DietrichGebert/ponytail` | commit `96608e078b2d5ea607c5c3b8b5a54d1c1fba6846` | Project Skill | `.agents/skills/ponytail/SKILL.md` | `INSTALLED` |
| `ponytail` (Codex Plugin + Hooks) | External Plugin | `https://github.com/DietrichGebert/ponytail` | N/A | Global Codex (`~/.codex`) | N/A (chưa cài global plugin) | `PENDING_USER_ACTION` |
| `omniroute` | External Model Gateway | `https://github.com/diegosouzapw/OmniRoute` | `3.8.52` (MIT) | Global CLI (chưa nối provider) | `docs/tools/omniroute.md` | `PENDING_USER_ACTION` |
| `graphify` | External CLI + Skill | `https://github.com/Graphify-Labs/graphify` (`graphifyy`) | `0.9.101` | Global CLI + Project Skill | `.agents/skills/graphify/SKILL.md` | `VERIFIED` |
| `frontend-design` | External Skill | `https://github.com/anthropics/skills` | commit `e4bb5d960d87126ff3b3a8af1a104b7db67560ba` | Project Skill | `.agents/skills/frontend-design/SKILL.md` | `VERIFIED` |
| `vercel-react-best-practices` | External Skill | `https://github.com/vercel-labs/agent-skills` | commit `1a2c79d4e6c4a2283dc2c614b6538cbe1ed5ca62` | Project Skill | `.agents/skills/vercel-react-best-practices/SKILL.md` | `VERIFIED` |
| `web-design-guidelines` | External Skill | `https://github.com/vercel-labs/agent-skills` | commit `1a2c79d4e6c4a2283dc2c614b6538cbe1ed5ca62` | Project Skill | `.agents/skills/web-design-guidelines/SKILL.md` | `VERIFIED` |
| `ui-ux-pro-max` | External CLI + Skill | `https://github.com/nextlevelbuilder/ui-ux-pro-max-skill` | `ui-ux-pro-max-cli@2.15.0` (MIT) | Global CLI + Project Skill | `.agents/skills/ui-ux-pro-max/SKILL.md` | `VERIFIED` |
| `retail-domain-analysis` | Custom Project Skill | Nội bộ dự án | Phase 01 (`v1`) | Project Skill | `.agents/skills/retail-domain-analysis/SKILL.md` | `VERIFIED` |
| `retail-frontend-design` | Custom Project Skill | Nội bộ dự án | Phase 01 (`v1`) | Project Skill | `.agents/skills/retail-frontend-design/SKILL.md` | `VERIFIED` |
| `retail-dashboard-builder` | Custom Project Skill | Nội bộ dự án | Phase 01 (`v1`) | Project Skill | `.agents/skills/retail-dashboard-builder/SKILL.md` | `VERIFIED` |
| `retail-api-development` | Custom Project Skill | Nội bộ dự án | Phase 01 (`v1`) | Project Skill | `.agents/skills/retail-api-development/SKILL.md` | `VERIFIED` |
| `retail-quality-assurance` | Custom Project Skill | Nội bộ dự án | Phase 01 (`v1`) | Project Skill | `.agents/skills/retail-quality-assurance/SKILL.md` | `VERIFIED` |
| `retail-ai-research` | Custom Project Skill | Nội bộ dự án | Phase 01 (`v1`) | Project Skill | `.agents/skills/retail-ai-research/SKILL.md` | `VERIFIED` |
| `retail-data-engineering` | Custom Project Skill | Nội bộ dự án | Phase 02 (`v1`) | Project Skill | `.agents/skills/retail-data-engineering/SKILL.md` | `VERIFIED` |
| `retail-lakehouse-architecture` | Custom Project Skill | Nội bộ dự án | Phase 02 (`v1`) | Project Skill | `.agents/skills/retail-lakehouse-architecture/SKILL.md` | `VERIFIED` |
| `retail-analytics-engineering` | Custom Project Skill | Nội bộ dự án | Phase 02 (`v1`) | Project Skill | `.agents/skills/retail-analytics-engineering/SKILL.md` | `VERIFIED` |
| `retail-ml-engineering` | Custom Project Skill | Nội bộ dự án | Phase 04 (`v1`) | Project Skill | `.agents/skills/retail-ml-engineering/SKILL.md` | `VERIFIED` |
| `retail-forecast-validation` | Custom Project Skill | Nội bộ dự án | Phase 04 (`v1`) | Project Skill | `.agents/skills/retail-forecast-validation/SKILL.md` | `VERIFIED` |
| `retail-ml-evaluation` | Custom Project Skill | Nội bộ dự án | Phase 04 (`v1`) | Project Skill | `.agents/skills/retail-ml-evaluation/SKILL.md` | `VERIFIED` |

> **Ghi chú:** Lệnh `uipro init --ai antigravity` cũng đồng thời sinh các thư mục kỹ năng đi kèm của bộ UI/UX Pro Max (`banner-design`, `brand`, `design`, `design-system`, `slides`, `ui-styling`) và dữ liệu `.shared/ui-ux-pro-max` trong phạm vi dự án. Tất cả được giữ nguyên cấu trúc chuẩn của công cụ để tránh xung đột.

---

## 2. Chi Tiết Từng Công Cụ & Skill Bên Ngoài

### 2.1. Playwright CLI (`playwright-cli`)
- **Repository:** `https://github.com/microsoft/playwright-cli`
- **Phiên bản:** `@playwright/cli@0.1.23`
- **Phạm vi & Đường dẫn:** CLI cài global; skill cài project-scoped tại `.agents/skills/playwright-cli/` bằng `playwright-cli install --skills=agents`.
- **Cách sử dụng:** Mở URL local, chụp snapshot/screenshot, kiểm tra console errors và tương tác DOM qua terminal.
- **Cập nhật:** `npm.cmd install -g @playwright/cli@latest` và chạy lại `playwright-cli install --skills=agents`.
- **Gỡ cài đặt:** Xóa `.agents/skills/playwright-cli/` (hoặc gỡ global bằng `npm.cmd uninstall -g @playwright/cli`).
- **Bảo mật & Giới hạn:** Chỉ chạy kiểm thử trên môi trường local (`127.0.0.1` / `localhost`); không dùng để vượt CAPTCHA hay thao tác tài khoản thật.
- **Kiểm chứng thực tế (`VERIFIED`):** Đã mở `http://127.0.0.1:3000/dashboard` và các trang phụ bằng `playwright-cli`, kiểm tra 0 lỗi console, responsive `1440x900` / `768x1024` / `375x812`, bộ lọc 7 ngày, mobile drawer và trạng thái lỗi khi tắt Backend.

### 2.2. Ponytail (`ponytail`)
- **Repository:** `https://github.com/DietrichGebert/ponytail`
- **Commit / Giấy phép:** `96608e078b2d5ea607c5c3b8b5a54d1c1fba6846` (MIT)
- **Phạm vi & Đường dẫn:** Đã cài `skills/ponytail/SKILL.md` vào `.agents/skills/ponytail/SKILL.md` qua `npx -y skills add DietrichGebert/ponytail --skill ponytail -a antigravity --copy -y`.
- **Trạng thái Codex Plugin (`PENDING_USER_ACTION`):** Theo quy tắc bảo mật không tự ý sửa cấu hình global và không tự cấp trust hooks tại `~/.codex/`, chưa chạy `codex plugin marketplace add DietrichGebert/ponytail` và `codex plugin add ponytail@ponytail`. Nếu người dùng muốn dùng kèm plugin hooks trong Codex CLI, tự chạy và xác nhận trust hooks thủ công.
- **Cách sử dụng:** Áp dụng nguyên tắc YAGNI, KISS, giữ kiểm thử cốt lõi, không thay thế `AGENTS.md` của dự án.
- **Cập nhật / Gỡ:** `npx.cmd skills update ponytail` hoặc `npx.cmd skills remove ponytail`.
- **Chưa kiểm chứng:** Chưa chạy chế độ Codex plugin hooks trên phiên Codex CLI.

### 2.3. OmniRoute (`omniroute`)
- **Repository:** `https://github.com/diegosouzapw/OmniRoute`
- **Phiên bản / Giấy phép:** `3.8.52` (MIT)
- **Trạng thái:** `PENDING_USER_ACTION` — CLI đã có sẵn trên máy nhưng **chưa khởi chạy server, chưa nối provider, chưa cấu hình endpoint coding agent**.
- **Tài liệu nội bộ:** [tools/omniroute.md](tools/omniroute.md)
- **Bảo mật:** Không đưa vào `package.json` hay `requirements.txt`, không đọc API key từ máy, không tự cấu hình proxy/gateway mặc định.
- **Gỡ cài đặt:** `npm.cmd uninstall -g omniroute` (nếu người dùng muốn gỡ).

### 2.4. Graphify (`graphify`)
- **Repository:** `https://github.com/Graphify-Labs/graphify`
- **Package PyPI / Phiên bản:** `graphifyy==0.9.101` (lệnh CLI: `graphify`)
- **Phạm vi & Đường dẫn:** Đã cài skill project-scoped tại `.agents/skills/graphify/` bằng `graphify install --project --platform agents` (không bật `--strict` hooks).
- **Cách sử dụng:** Lập chỉ mục mã nguồn bằng AST cục bộ (`graphify update . --code-only` hoặc `graphify extract . --code-only`), truy vấn kiến trúc bằng `graphify query "<question>"` và `graphify god-nodes`.
- **Cập nhật / Gỡ:** `pip install -U graphifyy` và `graphify install --project --platform agents` / `graphify uninstall`.
- **Bảo mật:** Chỉ dùng chế độ `--code-only` cục bộ khi chưa có sự cho phép gửi dữ liệu lên LLM API ngoài.
- **Kiểm chứng thực tế (`VERIFIED`):** Đã chạy thành công `graphify extract . --code-only --no-cluster` (`325 nodes, 650 edges` tại `graphify-out/graph.json`), kiểm chứng `graphify god-nodes` và `graphify query "dashboard summary"`.
- **Chưa kiểm chứng:** Chưa chạy chế độ semantic LLM (`graphify extract` không có `--code-only`) do chưa kết nối API key ngoài.

### 2.5. Anthropic Agent Skills (`frontend-design`)
- **Repository:** `https://github.com/anthropics/skills`
- **Commit:** `e4bb5d960d87126ff3b3a8af1a104b7db67560ba`
- **Phạm vi & Đường dẫn:** Project-scoped tại `.agents/skills/frontend-design/SKILL.md`, khóa phiên bản trong `skills-lock.json`.
- **Cài đặt:** `npx.cmd -y skills add anthropics/skills --skill frontend-design -a antigravity --copy -y`
- **Cập nhật / Gỡ:** `npx.cmd skills update frontend-design` / `npx.cmd skills remove frontend-design`.
- **Kiểm chứng thực tế (`VERIFIED`):** Đã đọc và áp dụng hướng dẫn bố cục, phân cấp typography và thông điệp lỗi rõ nghĩa khi xây dựng App Shell & Dashboard Phase 01.

### 2.6. Vercel Agent Skills (`vercel-react-best-practices`, `web-design-guidelines`)
- **Repository:** `https://github.com/vercel-labs/agent-skills`
- **Commit:** `1a2c79d4e6c4a2283dc2c614b6538cbe1ed5ca62`
- **Phạm vi & Đường dẫn:** Project-scoped tại `.agents/skills/vercel-react-best-practices/` và `.agents/skills/web-design-guidelines/`.
- **Lưu ý thực tế:** Tên skill chính thức trong repository là `vercel-react-best-practices` (không phải `react-best-practices`).
- **Cài đặt:** `npx.cmd -y skills add vercel-labs/agent-skills --skill vercel-react-best-practices --skill web-design-guidelines -a antigravity --copy -y`
- **Cập nhật / Gỡ:** `npx.cmd skills update` / `npx.cmd skills remove <skill>`.
- **Kiểm chứng thực tế (`VERIFIED`):** Đã áp dụng fetch song song (`Promise.all`), tối ưu ranh giới Server/Client Components và kiểm chứng thực tế qua Next.js build + audit giao diện trên Playwright.

### 2.7. UI/UX Pro Max (`ui-ux-pro-max`)
- **Repository:** `https://github.com/nextlevelbuilder/ui-ux-pro-max-skill`
- **Phiên bản / Giấy phép:** `ui-ux-pro-max-cli@2.15.0` (MIT)
- **Phạm vi & Đường dẫn:** CLI global `uipro` + project-scoped tại `.agents/skills/ui-ux-pro-max/` (khởi tạo bằng `uipro init --ai antigravity`).
- **Kiểm chứng thực tế (`VERIFIED`):** Đã chạy thành công `python .agents\skills\ui-ux-pro-max\scripts\search.py "retail analytics enterprise dashboard saas" --design-system -p "Retail Decision AI"` để tham chiếu phong cách Data-Dense Dashboard và bảng màu/tương phản.
- **Lưu ý phiên bản CLI:** Lệnh `uipro init` trên bản `2.15.0` không hỗ trợ cờ `--dry-run`; cần dùng `uipro init --help` trước khi chạy.
- **Cập nhật / Gỡ:** `uipro update` / `uipro uninstall`.


## Kiểm chứng theo task FORECAST-19 (2026-11-23)

- Đã đọc và áp dụng retail-ml-engineering, retail-ml-evaluation, retail-forecast-validation, retail-quality-assurance; run thực + 196 pytest/full gate chứng minh phạm vi snapshot/ML này. retail-frontend-design và vercel-react-best-practices áp dụng cho copy UI nhỏ, kiểm lint/typecheck/build + browser thật.
- Playwright CLI sẵn có và Playwright package của CLI đã dùng với Chrome cài trên máy; không cài dependency/browser mới. Kiểm 3 viewport/4 roles, screenshots và lỗi backend thực.
- Graphify hiện có thiếu symbol ML liên quan trong graph; chỉ đọc graph để đối chiếu, dùng rg/source hiện hành. Không gắn VERIFIED mới cho graph ML, không rebuild hoặc gửi source đi dịch vụ ngoài.
- Không thay nhãn VERIFIED của toàn bộ skill/tool chỉ dựa vào sự tồn tại của file; phạm vi và kết quả task được lưu tại [FORECAST_19_RESULTS](orchestration/evidence/FORECAST_19_RESULTS.json).
