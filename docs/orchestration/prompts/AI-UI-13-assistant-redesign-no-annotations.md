# AI-UI-13 — Thiết kế lại Trợ lý phân tích và xoá toàn bộ chú thích kỹ thuật khỏi UI

## A. Metadata

- Task **AI-UI-13**, priority **P1**, ngày **2026-11-23**, timezone `Asia/Saigon`.
- Giao cho **một agent duy nhất**, thực hiện tuần tự M0–M6. Sau mỗi mốc phải cập nhật chat tiếng Việt và `docs/orchestration/progress/AI-UI-13.md`.
- Workspace `D:/luufilecode/DoAnTotNghiep`; Web `apps/web`; Backend `services/api`. Cổng người dùng duy nhất `http://127.0.0.1:3000`, API nội bộ `127.0.0.1:8000`.
- Đây là task UI/UX + copy cleanup trên nền AI thật hiện có. Không viết lại Auth, Sales, provider Gemini hoặc pipeline dữ liệu nếu không có regression trực tiếp.
- Đọc ảnh người dùng cung cấp làm tham chiếu lỗi hiện tại: giao diện quá nhiều card, quá nhiều khoảng trắng và phô chi tiết kỹ thuật thay vì giúp người quản lý đặt câu hỏi.

## B. Vấn đề bắt buộc phải giải quyết

Trang `/assistant` hiện giống màn hình kiểm thử nội bộ. Người dùng nhìn thấy các nội dung như:

- `Grounded AI`.
- `Backend Python/DuckDB`.
- `Minh bạch dữ liệu gửi đi`.
- `Trạng thái dịch vụ Google Gemini`.
- `GET /api/v1/ai/status`.
- `Khóa & Model Backend`.
- `Kết nối SDK / Gateway`.
- `Công tắc sinh diễn giải`.
- `Gold Parquet (DuckDB)`.
- `Dữ liệu đầu vào từ Analytics API`.
- `Trợ lý không tự tính KPI...` và các đoạn giải thích giới hạn dài đặt trên màn hình.
- Ô hỏi có sẵn câu kiểm thử `20 + 67 x 24 bằng bao nhiêu`.

Những nội dung này phải biến mất khỏi UI sản phẩm. Người dùng cần một workspace phân tích đẹp, rõ, gọn và thực dụng.

## C. Quy tắc xoá chú thích/chữ kỹ thuật trên toàn UI

Rà **toàn bộ giao diện**, không chỉ `/assistant`: nội dung trong text, badge, tooltip, `title`, `placeholder`, `aria-label`, trạng thái loading/empty/error, footer và mobile drawer đều là UI và phải được kiểm tra.

### Cấm hiển thị cho người dùng cuối

- Mọi từ `demo`, `giả lập`, `dữ liệu mẫu`, `synthetic`, `mock`, tên phase/task, tên fixture, tên file nội bộ.
- `Grounded AI`, `Backend`, `FastAPI`, `Python`, `DuckDB`, `Parquet`, `Gold`, `Bronze`, `Silver`, `Analytics API`, `SDK`, `Gateway`, `JSON`, `schema`, `endpoint`, `API key`, `khóa API`, `công tắc`, `GET /api`, `POST /api`, đường dẫn `/api/v1/...`, tên biến môi trường và tên model.
- Các câu giải thích kiến trúc hoặc cách hệ thống được triển khai. Không biến UI thành tài liệu kỹ thuật.
- Không hiển thị raw error code như `AI_PROVIDER_ERROR`, `AI_CONTEXT_EMPTY`, `READY_WITH_API_KEY`, `UNVERIFIED_LLM_OUTPUT` hoặc `SOURCE_MISMATCH`.

### Copy được phép

Chỉ dùng copy nghiệp vụ, ngắn và tự nhiên:

- `Trợ lý phân tích`.
- `Hỏi về doanh thu, đơn hàng và sản phẩm trong kỳ phân tích.`
- `Sẵn sàng`, `Đang xử lý`, `Tạm thời chưa sẵn sàng`, `Thử lại`.
- `Kỳ phân tích`, `Từ ngày`, `Đến ngày`, `Danh mục`, `Đơn vị tiền tệ`.
- `Gợi ý câu hỏi`, `Gửi câu hỏi`, `Xoá câu hỏi`.
- `Kết quả phân tích`, `Doanh thu`, `Đơn hàng`, `Sản lượng`, `Cập nhật lúc`.
- Một dòng nhỏ sau câu trả lời: `Kết quả AI mang tính tham khảo.`

Mã lỗi, provenance, classification, provider/model và chi tiết vận hành vẫn được giữ trong API structured metadata, log kỹ thuật đã lọc secret, test và tài liệu; chỉ không render lên UI.

## D. Mục tiêu trải nghiệm mới

Khi mở `/assistant`, người dùng phải hiểu ngay:

1. Đây là nơi đặt câu hỏi phân tích.
2. Hệ thống đang sẵn sàng hay cần thử lại.
3. Phạm vi ngày/danh mục đang được dùng.
4. Nút gửi câu hỏi ở đâu.
5. Câu trả lời và các chỉ số căn cứ nằm ở đâu.

Không cần giải thích kiến trúc, cách gửi dữ liệu, tên model, tên API hoặc nội bộ pipeline.

## E. Thiết kế giao diện bắt buộc

Đọc `DESIGN.md`, `docs/DESIGN_SYSTEM.md`, `docs/BRAND_GUIDELINES.md` trước khi code. Giữ Retail Signal: navy `#102A43`, cobalt `#2457D6`, teal `#0F766E`, amber tiết chế, nền `#F4F7FB`, surface trắng, Be Vietnam Pro, icon Lucide.

### Bố cục desktop 1440px

- Header trang gọn: breadcrumb `Retail Decision AI / Trợ lý phân tích`, tiêu đề `Trợ lý phân tích`, một subtitle ngắn. Không card giải thích dài.
- Một status chip nhỏ ở góc phải: `Sẵn sàng` hoặc `Tạm thời chưa sẵn sàng`; không nói provider/API/config.
- Bên dưới là lưới hai cột cân đối:
  - Cột trái khoảng 34%: card `Phạm vi phân tích`, chọn ngày/danh mục, hiển thị khoảng thời gian hiện tại, một nút `Đặt lại`.
  - Cột phải khoảng 66%: card `Đặt câu hỏi`, textarea lớn rỗng khi mới mở, bộ đếm ký tự tinh tế, nút `Gửi câu hỏi` nổi bật, các chip `Gợi ý câu hỏi` có hành vi điền vào textarea nhưng không tự gửi.
- Khi có kết quả, card kết quả trải hết lưới bên dưới: icon trợ lý, tiêu đề `Kết quả phân tích`, câu trả lời, một hàng metric compact và dòng tham khảo nhỏ. Không dùng card lồng card quá mức.
- Không tạo khối `Minh bạch dữ liệu gửi đi`, không tạo bảng 4 card kỹ thuật, không để khoảng trắng khổng lồ.

### Bố cục mobile 375px

- Một cột theo thứ tự: tiêu đề → trạng thái → phạm vi → câu hỏi → kết quả.
- Bộ lọc có thể là `details`/drawer thật, không chiếm toàn bộ màn hình khi không cần.
- Nút gửi full width, textarea tối thiểu 120px, chip gợi ý cuộn ngang có keyboard support.
- Không tràn ngang; không để card bị ép chữ hoặc icon rời nhãn.

### Thị giác và tương tác

- Card radius 16px, border nhẹ, shadow vừa phải; spacing 16/24/32 theo token.
- Typography phân cấp rõ: tiêu đề 28–32px, section 16–18px, body 14–15px, số liệu tabular.
- Một CTA chính màu cobalt; nút phụ outline; trạng thái dùng màu semantic.
- Hover/focus-visible/disabled rõ ràng; transition nhẹ, tôn trọng reduced motion.
- Không dùng gradient hoặc trang trí marketing; không lặp 4 card giống nhau chỉ để trình bày trạng thái kỹ thuật.

## F. Hành vi thật phải giữ nguyên

- Giữ `GET /api/v1/ai/status` và `POST /api/v1/ai/insights` ở Backend; status có thể được gọi âm thầm để quyết định nút gửi, nhưng không render chi tiết kỹ thuật.
- Không fake response, không hardcode KPI, không route-mock trong runtime.
- Textarea mặc định **rỗng**; không tự điền phép tính hoặc câu hỏi kiểm thử.
- Không gửi POST khi trang mới mở, khi thay filter, khi bấm chip gợi ý hoặc khi AI chưa sẵn sàng.
- Khi filter đổi, huỷ request AI cũ và xoá kết quả scope cũ.
- Loading dùng skeleton/indicator nhỏ; empty dùng lời mời đặt câu hỏi; error dùng câu ngắn + `Thử lại`. Chi tiết error code chỉ log kỹ thuật, không render.
- Câu trả lời model render text thuần, không HTML/Markdown nguy hiểm. Giữ dòng `Kết quả AI mang tính tham khảo.` nhưng không thêm bài giải thích kỹ thuật dài.
- Nếu dữ liệu không đủ cho câu hỏi, câu trả lời vẫn có thể nói ngắn gọn `Chưa có đủ dữ liệu để kết luận nội dung này.`; chỉ hiển thị khi liên quan đến câu hỏi, không đặt thành banner cố định ở đầu trang.

## G. Phạm vi file và cấu trúc

Được sửa khi cần:

```text
apps/web/src/components/assistant/assistant-view.tsx
apps/web/src/components/assistant/assistant-helpers.ts
apps/web/src/components/assistant/           component nhỏ nếu thật sự cần
apps/web/src/components/layout/app-shell.tsx  chỉ nếu status/header đang lộ chú thích kỹ thuật
apps/web/src/lib/api/client.ts                 chỉ khi hành vi hiện tại cần sửa
apps/web/src/types/ai.ts
apps/web/tests/unit/
apps/web/tests/e2e/
docs/DESIGN_SYSTEM.md                          chỉ cập nhật nếu thêm quy chuẩn dùng chung
docs/PROJECT_STATUS.md và docs/orchestration/   progress/handover/evidence
```

Không tạo root `frontend/`, không tạo backend mới, không đổi API/DB/AI provider nếu không có lỗi được test chứng minh. Không chuyển technical metadata ra UI để “ẩn” bằng cách đổi dữ liệu thành REAL_DATA.

## H. Kiểm tra copy bắt buộc

Tạo test hoặc assertion kiểm tra text UI sau render không chứa các từ/cụm cấm ở mục C, bao gồm cả `aria-label` và tooltip. Test phải cho phép các từ đó xuất hiện trong source kỹ thuật/docs/API metadata khi cần; chỉ cấm ở user-facing UI.

Các kiểm tra tối thiểu:

- `rg` audit các chuỗi cấm trong `apps/web/src` và giải thích từng kết quả còn lại nếu là code không render.
- `/assistant` body không chứa `Grounded`, `Backend`, `DuckDB`, `Parquet`, `SDK`, `Gateway`, `API`, `demo`, `giả lập`, `synthetic`, `mock`, tên endpoint hoặc tên biến môi trường.
- Textarea rỗng khi mới mở.
- Chip gợi ý chỉ điền câu hỏi, không tự gửi.
- Status lỗi hiển thị câu ngắn thân thiện, không raw code.
- Câu trả lời XSS được render như text.

## I. Kiểm thử bắt buộc

Sau lần sửa cuối:

```powershell
Push-Location apps/web
npm.cmd run test:unit
npm.cmd run lint
npm.cmd run typecheck
npm.cmd run build
Pop-Location

.\scripts\check.ps1 -EnvFile .env.auth.local
```

Chạy Playwright thật với Web `3000`, Backend `8000`, Gemini/gateway hiện có và account đã xác thực; không dùng mock để báo UI đã hoạt động. Kiểm tra:

- 1440×900, 768×1024, 375×812.
- Không overflow ngang.
- Không console/page error ngoài lỗi được chủ ý kiểm tra.
- Load status, filter, chip, submit, loading, success, empty, timeout/error, retry, logout.
- Không có câu hỏi mặc định.
- Không có bất kỳ chú thích kỹ thuật nào trong screenshot/body/accessibility tree.

Giữ các suite mock/offline hiện có cho regression, nhưng không dùng chúng làm bằng chứng Gemini live. Không ghi API key, token, password, raw response nhạy cảm vào screenshot/log/evidence.

## J. M0–M6 và cập nhật tiến độ

### M0 — Đọc source, ảnh và baseline

Đọc rules/design, kiểm tra git status/diff, rà `assistant-view.tsx` và toàn bộ user-facing copy. Lưu baseline/screenshot nếu cần vào `tmp/ai-ui-13`; không sửa data/backend. Cập nhật progress.

### M1 — Lập bản đồ chú thích cần xoá

Liệt kê các chuỗi technical/demo trong UI, phân biệt string render với metadata kỹ thuật. Chốt copy mới bằng tiếng Việt, không tự thêm chú thích thay thế.

### M2 — Thiết kế lại layout và visual hierarchy

Triển khai bố cục hai cột/one-column responsive theo mục E, giảm khoảng trắng, gom trạng thái thành chip, xoá card kỹ thuật, làm textarea và kết quả thành điểm tập trung.

### M3 — Kết nối hành vi thật

Giữ API hiện tại, textarea rỗng, filter cancellation, loading/empty/error/retry, text-only output và status thân thiện. Không fake data.

### M4 — Audit toàn UI

Rà AppShell/header/footer/login/assistant/sales/analytics/forecasting/decisions/settings và mobile. Xoá mọi chú thích/technical copy còn sót trong user-facing surface, kể cả ARIA/title.

### M5 — Test và visual QA

Chạy full gate, Playwright thật, chụp ảnh 3 viewport và kiểm tra screenshot bằng mắt. Sửa tiếp cho đến khi layout đạt.

### M6 — Bàn giao

Cập nhật `docs/orchestration/progress/AI-UI-13.md`, `handovers/AI-UI-13.md`, `evidence/AI_UI_13_RESULTS.json`, `PROJECT_STATUS.md`, `CURRENT_STATE.md`, `TASK_BOARD.md`, `PROGRESS_SUMMARY.md`. Báo đúng file, lệnh, test counts, screenshot, lỗi còn lại. Không tự gán USER_APPROVED/INTEGRATED/CLOSED.

## K. Definition of Done

1. `/assistant` trông như sản phẩm hoàn chỉnh, không như màn hình debug.
2. Không còn chú thích kỹ thuật, tên công nghệ, endpoint, provider, API key, demo/mock hoặc giải thích kiến trúc trên UI ở mọi viewport.
3. Bố cục hai cột desktop, một cột mobile; khoảng trắng hợp lý; hierarchy và CTA rõ.
4. Ô hỏi rỗng ban đầu; hỏi thật, lọc thật, kết quả thật, error/retry thật.
5. Full gate và Playwright đã chạy sau lần sửa cuối; body/accessibility/screenshot sạch chuỗi cấm.
6. Provenance và security metadata vẫn đúng ở Backend/API/docs; không đổi dữ liệu để làm đẹp giao diện.

## L. Cấm

Không giữ lại các đoạn chú thích trong ảnh chỉ vì “trung thực kỹ thuật”; tính trung thực được giữ ở Backend/API/docs, còn UI chỉ trình bày điều người dùng cần để làm việc. Không render raw status/error code. Không tạo thêm card trạng thái kỹ thuật. Không dùng câu hỏi mặc định/fixture làm nội dung ban đầu. Không tắt test, không mock runtime, không thêm dependency UI không cần thiết, không push/commit/deploy.

**Bắt đầu M0 ngay, triển khai đến M6 và cập nhật tiến độ sau từng mốc.**
