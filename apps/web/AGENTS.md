<!-- BEGIN:nextjs-agent-rules -->

## This is NOT the Next.js you know

This version has breaking changes — APIs, conventions, and file structure may all differ from your training data. Read the relevant guide in `node_modules/next/dist/docs/` (resolved from this file's directory; in monorepos the `next` package may not be visible from the repo root) before writing any code. Heed deprecation notices.

This block is written and re-added by `next dev` — verify at `node_modules/next/dist/server/lib/generate-agent-files.js`. Removing it from a diff only re-creates the uncommitted change; committing it with your work keeps the tree clean.

<!-- END:nextjs-agent-rules -->

## Retail Signal Design System (BRAND-UI-07)

Trước khi chỉnh sửa giao diện trong `apps/web`, hãy đọc root `DESIGN.md`, `docs/DESIGN_SYSTEM.md` và `docs/BRAND_GUIDELINES.md`:
- Sử dụng semantic tokens từ `DESIGN.md` (`apps/web/src/styles/design-tokens.generated.css` qua `src/app/globals.css`) và component logo chuẩn `src/components/brand/brand-logo.tsx`.
- Không hiển thị nhãn `demo`, `giả lập`, `dữ liệu mẫu`, `synthetic` hoặc `mock` trên giao diện người dùng cuối (`AGENTS.md` mục 6.2).

