# FE-01 — Dashboard hiển thị đúng tiền tệ của API

## A. Task Metadata

- Task ID: FE-01; Assigned Agent: **Antigravity**; Priority: P1.
- Created 2026-11-22 (Asia/Saigon); Status CONTRACT_REVIEWED, **chưa giao/chưa triển khai**.
- Dependencies GOV-01 phần baseline/ownership; không phụ thuộc BE-01 về code/contract.
- Workspace gốc `D:/luufilecode/DoAnTotNghiep`, main, HEAD UNBORN tại audit. Branch đề xuất sau baseline commit: `codex/fe-01-dashboard-currency`; chưa tạo worktree.
- Base snapshot `docs/orchestration/evidence/FINAL_SOURCE_SNAPSHOT.json`; nếu code drift phải đọc/tái hiện lại.

## B. Business Context

Người dùng phải đọc đúng đơn vị tiền tệ từ nguồn dữ liệu. Backend đã giữ GBP trong contract nhưng Dashboard hiện gắn ký hiệu đồng vào mọi số tiền. Đây là lỗi hiển thị có thể dẫn đến hiểu sai giá trị; task sửa đơn vị/format, không quy đổi ngoại tệ.

## C. Current System Context

Đọc root `AGENTS.md`, `apps/web/AGENTS.md`, `docs/DESIGN_SYSTEM.md`, `docs/orchestration/{CURRENT_STATE,API_CONTRACTS}.md`; Next.js guide liên quan trong `apps/web/node_modules/next/dist/docs/` theo rule Web trước sửa code.

Đọc các file `apps/web/src/components/dashboard/{dashboard-view,revenue-trend-chart,top-products-table}.tsx`, `src/lib/formatters/retail.ts`, `src/types/dashboard.ts`, `src/lib/api/client.ts`, caller formatter trong analytics và forecasting. Đọc schema Backend tương ứng để hiểu contract nhưng không sửa.

Skills tại `.agents/skills/`: `ponytail`, `retail-frontend-design`, `retail-dashboard-builder`, `retail-quality-assurance`, `vercel-react-best-practices`, `playwright-cli` (đọc SKILL.md đúng file). Dùng ui-ux-pro-max khi cần tham khảo; không redesign. Workflow `.ai/workflows/bug-fix.md`, `ui-design.md`, `code-review.md`.

Bằng chứng: Playwright intercept success responses dashboard, chỉ đổi `currency='GBP'`; Dashboard vẫn hiện `19.126.000 ₫`, không có GBP. Source gọi `formatCurrencyVnd` tại KPI/table/tooltip và chart không nhận prop currency.

## D. Objective

Dashboard biểu diễn đúng currency từ API trong KPI, tooltip, trục/chú thích và bảng sản phẩm; VND demo hiện tại giữ cách đọc phù hợp. Loading/Empty/Error/Retry và responsive vẫn hoạt động.

## E. In Scope

Truyền currency trong Dashboard → chart/table; tái sử dụng/mở rộng formatter hiện có tối thiểu; label tiền tệ trung thực, regression/browser evidence có fixture ghi rõ.

## F. Out of Scope

Không đổi API/types/client, không làm FX, không thay số liệu, không sửa pipeline/ML/Gemini/auth, không sửa forecasting view/analytics view hoặc redesign app shell. Không thêm dependency/test framework nếu công cụ hiện có đủ dùng. Precision Backend nguyên ngoại tệ là vấn đề riêng, không tự khôi phục số lẻ không có trong payload.

## G. Implementation Requirements

1. Tái hiện bằng fixture browser currency GBP, giữ nguyên số. Không đổi dữ liệu mặc định hoặc Gold để test.
2. Dùng `summary.currency` cho số tiền summary/table và `trend.currency` cho chart. Nếu hai response khác currency, không trình bày như cùng đơn vị; dùng trạng thái lỗi/giải thích trong scope hiện tại, không tự quy đổi hay gộp.
3. Tái sử dụng `formatCurrency` hoặc sửa helper có lý do rõ; không tạo hệ thống currency abstraction. Không ép mọi currency sang `formatCurrencyVnd`.
4. Ngoại tệ hiện rõ mã/ký hiệu đúng; số không âm/0 và đơn vị rút gọn phải dễ hiểu. Nếu formatter nhận phần lẻ, không làm tròn mất dữ liệu tùy tiện; VND vẫn format tiếng Việt nguyên đồng theo quy ước hiện tại. Không tự thay precision hợp đồng API.
5. Tooltip và bảng dùng currency tương ứng; trục rút gọn có chú thích đơn vị, không nhãn VND khi nguồn khác. Không thêm currency switcher giả.
6. Shared formatter có callers analytics/forecasting; giữ tương thích, kiểm tra regression callers, không chỉnh các view ngoài allowlist. Nhãn data_mode/source_label từ API, không biến dữ liệu nghiên cứu thành dữ liệu giả lập hoặc thực tế tự nhận.
7. Giữ Server/Client boundaries đúng, icons 16/20 khi liên quan, focus-visible, nội dung tiếng Việt và design tokens. Không viết lại layout chỉ để sửa formatter.

## H. Data & API Contract

`GET /api/v1/dashboard/summary?top_limit=5` và `GET /api/v1/dashboard/revenue-trend[?days=7]` success schemas trong `docs/orchestration/API_CONTRACTS.md`, `src/types/dashboard.ts` và OpenAPI snapshot.

Tiền tệ là `currency: string`, số tiền là number từ Backend; metadata data_mode/is_demo/source_label/source_name/source_layer không đổi. Không có tỷ giá trong contract. Không hardcode KPI. Error envelope `error_code/message/details`, Backend mất kết nối qua ApiClientError; không số giả fallback. Không gọi API forecast đang được Claude sửa.

## I. File Ownership

**Có thể sửa:** `apps/web/src/components/dashboard/dashboard-view.tsx`, `revenue-trend-chart.tsx`, `top-products-table.tsx`, `apps/web/src/lib/formatters/retail.ts`; regression script nhỏ nếu cần tại `apps/web/tests/dashboard-currency.spec.ts`; báo cáo `docs/orchestration/handovers/FE-01.md`.

**Chỉ đọc:** API client/types, analytics/forecasting, app shell, Backend, data, configs/manifests/lockfiles, AGENTS/skills, tài liệu trạng thái chung. Nếu cần sửa ngoài allowlist, gửi proposal để Codex điều phối trước.

Claude BE-01 sở hữu Backend forecast/test; hai prompt không có file ứng dụng ghi chung. Browser mocks chỉ ở session test, phải tháo route sau kiểm tra.

## J. Quality Requirements

Thay đổi ít nhất đủ sửa mọi nơi hiển thị tiền Dashboard. TypeScript strict, không any/ts-ignore, không debug logs/dead code; không dependency mới. Không làm tròn/nhân chia để giả FX. Accessibility/responsive không giảm, không nói PASS nếu chưa chạy sau lần sửa cuối.

## K. Testing

Tại `apps/web`: `npm.cmd run lint`, `npm.cmd run typecheck`, `npm.cmd run build`. Đọc docs Next16 thật trước sửa. Dùng Playwright CLI đã có sẵn và server local (không global install).

Kiểm tra với API thật VND: `/dashboard` 19.126.000 đồng, 24 đơn, 177 đơn vị chỉ khi source vẫn đúng snapshot; lọc 7 ngày hoạt động. Kiểm tra regression `/analytics` và `/forecasting` do formatter dùng chung.

Fixture browser ghi rõ **MOCK_FOR_TEST_ONLY**: GBP, VND, zero revenue, trường hợp currency summary/trend khác nhau; nếu test formatter fractional thì dùng giá trị nhỏ như 12.34 GBP và assert không thành 12. Không thêm số này vào UI production. Kiểm tra KPI/table/tooltip/chart label, không còn ký hiệu VND trên payload GBP; không yêu cầu quy đổi giá trị.

Desktop 1440x900, tablet 768x1024, mobile 375x812: no page overflow, mobile drawer/keyboard/focus, loading với response bị trì hoãn, empty fixture, API outage + retry. Expected network errors khi fault injection phải tách khỏi lỗi ngoài dự kiến. Chụp screenshot khi cần vào thư mục QA bị ignore; handover ghi đường dẫn, không commit artifact tạm.

## L. Definition of Done

- [ ] GBP từ payload hiển thị đúng mọi số tiền Dashboard; VND không regression; không FX.
- [ ] Currency mismatch không hiển thị gây hiểu nhầm; không đổi contract.
- [ ] Loading/Empty/Error/Retry và bộ lọc 7 ngày còn đúng.
- [ ] Lint/typecheck/build pass sau sửa cuối, browser đủ viewport/fixture, không lỗi ngoài dự kiến.
- [ ] Shared formatter callers đã kiểm tra; không sửa ngoài ownership, không thêm dependency.
- [ ] Có handover và diff/file list đủ review.

## M. Handover Format

Tạo `docs/orchestration/handovers/FE-01.md`: Summary, Files changed, base snapshot/commit, Commit/hash nếu có, Commands + cwd/exit code, Tests và screenshots (viewport/mock/real), Known issues, Breaking changes, Questions/blockers. Đưa cả diff file mới untracked nếu Git chưa có baseline. Không tự cập nhật PROJECT_STATUS chung hoặc báo toàn Phase04 hoàn tất.

## N. Prohibited Actions

Không push/merge/deploy/reset/clean, không xóa dữ liệu, không đổi Backend/schema/env/secret/global config, không Gemini/key/billing, không tự làm task BE-01/ML-01/FE-02, không số giả production hoặc đổi màu/layout hàng loạt. Dừng sau bàn giao để Codex review và người dùng quyết định tích hợp.
