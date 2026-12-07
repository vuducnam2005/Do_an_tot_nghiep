# Chỉ mục quyết định kiến trúc

Audit 2026-11-22, HEAD `UNBORN`. Phiên này không thay nền tảng hoặc tạo ADR kỹ thuật mới.

| Quyết định đã có | Nguồn chuẩn | Trạng thái triển khai |
|---|---|---|
| ADR-001 — Một FastAPI Modular Monolith | [DECISIONS](../DECISIONS.md#adr-001-kiến-trúc-modular-monolith-với-một-backend-pythonfastapi-duy-nhất) | Hiện có analytics, ai và ml trong cùng app; không cần service Node riêng |
| ADR-002 — Next.js strict, Tailwind, Recharts | [DECISIONS](../DECISIONS.md) | Có code và static checks |
| ADR-003 — CSV demo, virtualenv | [DECISIONS](../DECISIONS.md) | Có nguồn demo và runtime cô lập |
| ADR-004 — Skills phạm vi dự án | [DECISIONS](../DECISIONS.md) | Có `.agents/skills`; không chứng minh IDE khác tự nạp |
| ADR-005 — Lightweight Medallion | [DATA_ARCHITECTURE](../DATA_ARCHITECTURE.md), [DECISIONS](../DECISIONS.md) | DuckDB/Parquet; PostgreSQL vẫn là mục tiêu riêng, không phải đã kết nối |
| ADR-006 — Python Predictive + Gemini Generative | [DECISIONS](../DECISIONS.md), [GEMINI_AI_ARCHITECTURE](../GEMINI_AI_ARCHITECTURE.md) | ML có code/artifact nhưng cần sửa kiểm định; Gemini chưa cấu hình/SDK chưa cài |

## Đề xuất cần quyết định sau audit

- Phát hành model chỉ sau gate target-aware split, baseline đúng, calibration và dữ liệu có provenance; không chỉ dựa flag RELEASED trong JSON.
- Publish Gold/model bằng một thế hệ dữ liệu có pointer nhất quán; trước mắt cần test lỗi giữa bước, chưa tự thay storage architecture.
- Bổ sung API contract status/unavailable/currency rõ ràng cho forecast nếu sửa khoa học đòi schema mới; review consumer trước khi đổi.
- Baseline Git được người dùng kiểm tra, loại artifact/secret rồi mới chia worktree. Đây là quy trình, không tự tạo commit trong bootstrap.

Các đề xuất trên là **PROPOSED**, không phải ADR đã được người dùng chấp nhận. Sửa nền tảng trong tương lai phải cập nhật tài liệu gốc; không duy trì hai bản kiến trúc mâu thuẫn.
