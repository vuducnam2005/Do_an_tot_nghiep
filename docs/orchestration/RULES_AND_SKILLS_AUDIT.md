# Audit rules, skills, workflows và công cụ

Ngày 2026-11-22, HEAD `UNBORN`. Kiểm kê cuối phiên; không cài thêm công cụ, hook, provider hoặc thay cấu hình global. Registry gốc: [SKILLS_REGISTRY](../SKILLS_REGISTRY.md); nguồn lock: [skills-lock.json](../../skills-lock.json).

## Quy tắc và cấu hình phát hiện

| Phạm vi | Kết quả |
|---|---|
| Trung tâm | [AGENTS.md](../../AGENTS.md) có thật, đã đọc; phần trạng thái phase lỗi thời, quy tắc FastAPI/data/security/testing vẫn áp dụng |
| Web lồng nhau | [apps/web/AGENTS.md](../../apps/web/AGENTS.md) yêu cầu đọc docs đi kèm Next.js trước viết code; audit chỉ đọc, prompt FE phải tuân thủ |
| Skill riêng | [Vercel AGENTS](../../.agents/skills/vercel-react-best-practices/AGENTS.md) nằm trong skill, không phải rule toàn ứng dụng |
| Override/Claude | Không tìm thấy root `AGENTS.override.md`, `CLAUDE.md`, `.claude/` trong workspace |
| Codex project | Không có `.codex/` hoặc `.mcp.json` tại project; không đọc cấu hình user/global hoặc secrets |
| Antigravity | `.agents/skills/` hiện diện; không có `.agents/rules/`, `.agent/workflows/`, `.agents/workflows/` hay `.shared/` tại cuối audit |
| Shared workflow | `.ai/workflows/` có 14 Markdown. Tài liệu vận hành thủ công; chưa xác minh tự ánh xạ slash commands ở IDE nào |
| Git hooks | Chỉ hook mẫu, không có hook hoạt động khác `.sample` |
| CI | `.github/workflows/ci.yml`: Python3.12, Node24, pytest/lint/typecheck/build. Không có job browser; remote CI chưa chạy trong audit |

## 25 skill hiện diện

`INSTALLED/READABLE` nghĩa là file đọc được, không bảo đảm mọi script/API bên trong hoạt động. Các skill được chọn đã được đọc đầy đủ; skill khác chỉ kiểm kê nội dung/metadata và chỉ dẫn khi liên quan, không thực thi đại trà.

| Nhóm | Skill / trạng thái audit hiện tại |
|---|---|
| Điều phối nhẹ | [ponytail](../../.agents/skills/ponytail/SKILL.md): đọc và áp dụng trong bootstrap |
| Knowledge graph | [graphify](../../.agents/skills/graphify/SKILL.md): VERIFIED CLI query/reflect; graph cũ 325 nodes/650 links, coverage code mới chưa xác minh |
| Browser | [playwright-cli](../../.agents/skills/playwright-cli/SKILL.md): VERIFIED 0.1.23 và local browser/fault injection |
| Domain/QA | [retail-domain-analysis](../../.agents/skills/retail-domain-analysis/SKILL.md), [retail-quality-assurance](../../.agents/skills/retail-quality-assurance/SKILL.md): đọc, áp dụng audit/probe; không phải toàn bộ chức năng đã pass |
| AI research | [retail-ai-research](../../.agents/skills/retail-ai-research/SKILL.md), [retail-forecast-validation](../../.agents/skills/retail-forecast-validation/SKILL.md): đọc, dùng để đối chiếu; gate phương pháp còn lỗi |
| Nội bộ Backend/data | [retail-api-development](../../.agents/skills/retail-api-development/SKILL.md), [retail-data-engineering](../../.agents/skills/retail-data-engineering/SKILL.md), [retail-lakehouse-architecture](../../.agents/skills/retail-lakehouse-architecture/SKILL.md), [retail-analytics-engineering](../../.agents/skills/retail-analytics-engineering/SKILL.md): INSTALLED/READABLE, kết quả triển khai tham chiếu test, không chứng minh mọi workflow |
| Nội bộ UI | [retail-frontend-design](../../.agents/skills/retail-frontend-design/SKILL.md), [retail-dashboard-builder](../../.agents/skills/retail-dashboard-builder/SKILL.md): INSTALLED/READABLE |
| ML mới xuất hiện trong phiên | [retail-ml-engineering](../../.agents/skills/retail-ml-engineering/SKILL.md), [retail-ml-evaluation](../../.agents/skills/retail-ml-evaluation/SKILL.md): đọc được; implementation/test có thật, tính đúng khoa học CHANGES_REQUESTED |
| Anthropic | [frontend-design](../../.agents/skills/frontend-design/SKILL.md): file/lock hiện diện; không chứng minh có Claude Code đang kết nối |
| Vercel | [vercel-react-best-practices](../../.agents/skills/vercel-react-best-practices/SKILL.md), [web-design-guidelines](../../.agents/skills/web-design-guidelines/SKILL.md): file/lock hiện diện; chưa chạy audit web guidelines từ nguồn URL mới trong phiên này |
| UI/UX Pro Max | [ui-ux-pro-max](../../.agents/skills/ui-ux-pro-max/SKILL.md): file/scripts/data hiện diện; `uipro --version` 2.15.0, chưa chạy lại toàn bộ search/tests |
| Design phụ trợ | [banner-design](../../.agents/skills/banner-design/SKILL.md), [brand](../../.agents/skills/brand/SKILL.md), [design](../../.agents/skills/design/SKILL.md), [design-system](../../.agents/skills/design-system/SKILL.md), [slides](../../.agents/skills/slides/SKILL.md), [ui-styling](../../.agents/skills/ui-styling/SKILL.md): INSTALLED/READABLE; không dùng tạo asset hoặc gọi Gemini trong audit |

Không thiếu ba skill ML ở **cuối** audit; chúng chưa có khi bắt đầu. Không chép danh sách đầu phiên thành trạng thái hiện tại.

## Công cụ ngoài ứng dụng

- Node `v24.15.0`, npm `12.2.0`, Python venv `3.12.6` kiểm chứng bằng lệnh/test.
- Graphify `0.9.101`, Playwright CLI `0.1.23`, uipro `2.15.0` kiểm chứng version. Dùng graph query cục bộ, không semantic API trả phí.
- OmniRoute: `Get-Command` tìm thấy CLI; phiên bản `3.8.52` chỉ là ghi nhận registry cũ, không khởi chạy server/provider hay kiểm tra credentials. Runtime routing **NOT_VERIFIED**, không phải dependency ứng dụng.
- `claude`, `antigravity` không tìm thấy bằng `Get-Command`; không có connector điều khiển tương ứng trong tool catalog. Điều này không khẳng định máy chưa cài GUI. Chỉ bàn giao file prompt.
- Subagent nội bộ đã thử hai lần, đều lỗi `Unknown model cx/gpt-5.6-luna`; chưa có subagent thực sự chạy. Không thay model/provider/global config để vượt lỗi. Audit thực hiện trực tiếp, shell checks độc lập được chạy song song.
- Tools quản lý chat/worktree có mặt nhưng không được dùng thay cho giao việc tới Claude/Antigravity. Không tạo chat hay automation trong bootstrap.

## 14 workflow

Tại [thư mục workflow](../../.ai/workflows): `new-feature`, `bug-fix`, `ui-design`, `api-change`, `code-review`, `release-check`, `data-ingestion`, `data-quality-check`, `data-pipeline-development`, `analytics-dataset-development`, `ml-experiment`, `model-training`, `model-evaluation`, `model-release-check` (đuôi `.md`). Index gốc [WORKFLOWS](../WORKFLOWS.md) cần đồng bộ số lượng nếu vẫn ghi 10.

## Xung đột và tương thích

1. Skills ML chỉ kiểm tra cutoff ordering chưa đủ cho direct horizon; phải kiểm tra thời gian nhãn sau mỗi origin. Không đánh VERIFIED cho phương pháp chỉ từ shape test.
2. Skill ml-evaluation cho chọn Champion bằng validation/test không rõ ràng; contract review yêu cầu chọn trên validation, test giữ độc lập. Workflow không được ép kết quả ML thắng baseline.
3. Ngưỡng 30 ngày và tự fill ngày thiếu=0 chưa bảo đảm đủ mẫu/sự thật dữ liệu; cần quy tắc theo nguồn và split thật.
4. Các script design có ví dụ `~/.claude/skills`, Bash hoặc API Gemini. Khi giao việc phải dùng đường dẫn project, PowerShell, không tự cài/call API.
5. Host có skill cùng tên ở global/project. Handoff chỉ rõ file `.agents/skills/.../SKILL.md`; không giả định agent khác thừa hưởng catalog của Codex.

Không migrate/xóa cấu hình trong audit. Nếu cần migration: kiểm kê → xác minh version công cụ hỗ trợ → tạo mapping giữ nội dung → test manual invocation → người dùng duyệt việc có hook/quyền cao → mới chuyển. Không tự dựng `CLAUDE.md` hoặc workflow runtime chỉ để hợp thức hóa tương thích.
