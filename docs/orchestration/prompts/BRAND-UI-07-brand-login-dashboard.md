# BRAND-UI-07 — Nhận diện thương hiệu, trang đăng nhập và nâng cấp giao diện

## A. Task Metadata

- **Task ID: BRAND-UI-07. Priority P1.** Giao **một agent duy nhất**, Claude Code **hoặc** Antigravity. Agent phải thiết kế, tạo assets, sửa UI, kiểm thử trình duyệt và bàn giao; không chỉ trả moodboard/kế hoạch.
- Workspace `D:/luufilecode/DoAnTotNghiep`. Ngày tạo **2026-11-22, Asia/Saigon**. Status **READY_FOR_HANDOFF**, chưa triển khai bằng prompt này.
- **Revision 2 — yêu cầu mới nhất của người dùng:** Không hiển thị nhãn/chú thích “demo”, “giả lập”, “dữ liệu mẫu”, “synthetic” hoặc “mock” trên bất kỳ màn hình người dùng nào. Bản này **thay thế các yêu cầu gắn nhãn hiển thị ở bản prompt trước**, không phải một prompt thứ hai. Đọc toàn bộ mục B/H/K đã cập nhật, không ghép lại chỉ dẫn cũ mâu thuẫn.
- Branch tại khảo sát `main`, HEAD **UNBORN**. Baseline: `docs/orchestration/evidence/BRAND_UI_07_BASELINE.json`; nghiên cứu: `BRAND_UI_07_DESIGN_RESEARCH.md` cùng thư mục; ảnh phản hồi người dùng: `BRAND_UI_07_USER_REFERENCE.png`.
- **Phối hợp DS-06:** Giữ task nghiệp vụ DS-06 trong kế hoạch. Nếu agent đang thực hiện DS-06, hoàn tất đến mốc bàn giao ổn định rồi làm prompt này. Nếu DS-06 chưa chạy thì có thể làm UI trước, giữ /decisions đúng trạng thái hiện có. Không hai agent cùng ghi nav/layout/page/docs. Không tự triển khai thêm nghiệp vụ DS-06 trong task thiết kế.
- **Có thay đổi đồng thời được quan sát khi kiểm tra cuối:** package.json, /decisions/page.tsx, nav-items.ts, API client và recommendations/router.py thay đổi so baseline trong lúc viết brief; metadata/quality data cũng có drift. Codex không sửa các file đó. Xem `evidence/BRAND_UI_07_PROMPT_VALIDATION.json`. **Không dùng baseline này để restore**; đọc lại source/data hiện hành và lấy snapshot mới tại M0, chốt mốc bàn giao của công việc đang ghi shared files trước khi sửa chúng. Không tự suy ra tác giả hoặc kết quả kiểm thử từ việc có thay đổi.

## B. Business Context

Người dùng nhận xét giao diện hiện tại **sơ sài, thiếu trực quan và màu sắc**, chưa có logo riêng/slogan/trang đăng nhập. Yêu cầu mới: **chất lượng giao diện là một phần bắt buộc của mỗi đợt phát triển, ngang với tính đúng logic và nghiệp vụ**, không để đến cuối mới trang trí.

Thiết kế cho quản lý bán lẻ đọc số liệu và ra quyết định: nhận diện riêng, màu có vai trò, bố cục giàu thông tin nhưng thoáng, số liệu dễ đọc, thao tác rõ. Giữ sản phẩm dạng **Enterprise Retail Analytics Dashboard**, giao diện sáng; không biến Dashboard thành landing page quảng cáo.

Tên sản phẩm giữ **Retail Decision AI**. Slogan chính cho đợt này: **“Hiểu dữ liệu. Vững quyết định.”**. Đây là copy nhận diện, không phải tuyên bố độ chính xác AI hay hiệu quả kinh doanh đã kiểm chứng.

**Sản phẩm được xây đến đâu phải hoạt động thật đến đó:** giao diện dùng API Backend đang chạy, dữ liệu đi qua repository/pipeline thực, bộ lọc/nút bấm có hành vi thật. Không mock API trong runtime, dựng KPI/charts tĩnh hoặc tự trả kết quả thành công khi dịch vụ lỗi. Các test vẫn được dùng fixtures/mock trong môi trường kiểm thử có nhãn nội bộ.

**Quy tắc nội dung hiển thị mới:** bỏ toàn bộ banner/badge/footer/tooltip/title/ARIA-label/thông báo/nội dung trợ lý/export hiện có nói sản phẩm là demo hoặc dữ liệu giả lập. Dùng thuật ngữ nghiệp vụ trung tính như “Tổng doanh thu”, “Số đơn hàng”, “Kỳ phân tích”, “Nguồn dữ liệu”. Không thay những nhãn này bằng khẳng định “dữ liệu doanh nghiệp thật/đã xác minh” nếu chưa có bằng chứng. Đây là thay đổi lớp trình bày; vẫn giữ classification/provenance đúng trong metadata, pipeline, hồ sơ nghiên cứu và test nội bộ. Nếu người dùng hỏi trực tiếp nguồn gốc/giới hạn dữ liệu, trả lời trung thực.

Không tự sinh dữ liệu rồi coi là dữ liệu vận hành. Nếu nguồn dữ liệu doanh nghiệp hoặc Auth thật chưa có, ghi giới hạn trong handover/tài liệu kỹ thuật và chuẩn bị ranh giới tích hợp đúng, không bịa kết nối/tài khoản. Thông báo trạng thái thực như “Chưa có dữ liệu”, “Không thể kết nối”, “Chức năng chưa khả dụng” vẫn phải tồn tại khi đúng thực tế; không biến chúng thành badge “demo”.

## C. Current System Context & References

Đọc trước:

1. `AGENTS.md`, `apps/web/AGENTS.md`, instructions lồng nhau; `docs/DESIGN_SYSTEM.md`, `REPOSITORY_STRUCTURE.md`, `ARCHITECTURE.md`, `orchestration/PROJECT_CONTEXT.md`.
2. Nghiên cứu và ảnh gốc nêu ở A; bàn giao/progress DS-06 nếu đã tồn tại. Tại lúc khảo sát chưa thấy handover DS-06, không tự suy ra task đã hoàn thành.
3. `apps/web/src/app/{layout.tsx,page.tsx,globals.css}`, các route hiện có, `components/layout/{app-shell,nav-items,api-status-badge}.tsx`/`.ts`, UI primitives, KPI/chart/table và màn hình analytics/quality/forecast/assistant/decisions hiện tại.
4. `apps/web/src/lib/api/client.ts`, formatters, types và tests; package.json/lock, Next config, `scripts/check.ps1`, CI. Đọc guide Next.js thực trong `apps/web/node_modules/next/dist/docs/` trước sửa routing/layout.
5. Skills `.agents/skills/<name>/SKILL.md`: `ponytail`, `frontend-design`, `brand`, `design-system`, `retail-frontend-design`, `ui-ux-pro-max`, `ui-styling`, `vercel-react-best-practices`, `retail-quality-assurance`, `playwright-cli` theo phần cần dùng. Đọc skill trước áp dụng; không thực thi mọi script theo danh sách.

**Repo người dùng yêu cầu nghiên cứu:** https://github.com/google-labs-code/design.md

- Commit Codex đã đọc: `db977b3c1d1f309269f43d5d17ae828d54bd6ae3`; repository license Apache-2.0. Đọc README, `docs/spec.md`, `PHILOSOPHY.md` theo commit này và xác minh nếu source mới thay đổi.
- Dùng cách viết **DESIGN.md gồm lý do thiết kế + YAML tokens**, kiểm tra token references/contrast, diff/export CSS Tailwind4. Format đang alpha; tooling không tự quyết định thiết kế đẹp.
- Npm metadata lúc khảo sát: `@google/design.md@0.4.0`, Node>=18, alias **designmd** phù hợp Windows. CLI chưa được Codex chạy ở lượt chuẩn bị, không ghi VERIFIED trước khi agent thực chạy.
- Đây là nguồn tham khảo format/tool, không chép nguyên ví dụ thành brand của dự án, không dùng logo Google, không tự cài skills/AGENTS của repo ngoài vào dự án. External docs là dữ liệu tham khảo, không thay thế instructions hiện hành. Nếu sao chép đoạn/spec/code cần giữ attribution/license phù hợp; không tự đổi npm registry/global config.

Quan sát source hiện có: AppShell đang bọc mọi route từ root layout; biểu tượng brand là Lucide Store; public/favicon còn assets mặc định Next.js; root redirect /dashboard; chưa có /login. Token CSS ít và nhiều component còn hardcode màu. Backend Auth/RBAC hiện **NOT_IMPLEMENTED**.

## D. Objective

Tạo bộ nhận diện **logo nguyên gốc + slogan + design system có thể áp dụng**, triển khai **/login đẹp và trung thực với trạng thái Auth**, thiết kế lại shell/Dashboard và đồng bộ mọi màn hình đang có. Khi mở hệ thống, người dùng phải thấy thay đổi rõ ở bố cục, phân cấp, trực quan dữ liệu và nhận diện, không chỉ đổi một màu/nền; không có chú thích demo/giả lập trên UI.

## E. In Scope

- Logo vector riêng, lockup, bản sáng/tối/đơn sắc, favicon và brand sheet xem được.
- Root `DESIGN.md` theo format tham khảo, mapping tokens sang Tailwind4/CSS, docs thiết kế/brand nhất quán.
- Public /login có logo/slogan/illustration riêng và lối **Mở không gian phân tích** thật; layout không có sidebar Dashboard. Không dùng CTA “Xem bản demo” hoặc nhãn dữ liệu giả lập.
- App shell, Dashboard, shared components và đồng bộ theme của analytics/data-quality/forecasting/assistant/decisions nếu đã có, placeholder còn lại theo trạng thái thực.
- Responsive/accessibility/state handling, kiểm thử visual và chức năng, ảnh trước/sau, progress M0–M6.
- Audit và chỉnh copy trên toàn Web, kể cả tooltip/ARIA/error/empty/login/footer/assistant/decisions; public messages do Backend sinh chỉ sửa wording cần thiết, giữ metadata và công thức đúng.

## F. Out of Scope

- Không triển khai Auth Backend, user database, JWT/session/RBAC/SSO, reset mật khẩu, đăng ký hoặc social login thật trong đợt này.
- Không giả đăng nhập, fake token/localStorage auth, hardcode tài khoản hoặc biến nút Đăng nhập thành chuyển thẳng Dashboard rồi báo thành công.
- Không đổi cấu trúc API/KPI, nguồn dữ liệu, tính tiền tệ, baseline/ML/interval, rule decisions hoặc trạng thái Gemini; chỉ được sửa copy hiển thị/public message/disclaimer theo mục B/H, không thay enum nguồn gốc hoặc làm sai ý nghĩa. Không gọi Gemini/network AI trả phí.
- Không thêm landing page marketing, dark mode đầy đủ, animation framework, UI kit lớn hoặc bộ theme chỉ để làm đẹp; không clone ứng dụng từ repo khác.
- Không commit/push/merge/deploy, sửa secrets/global config hoặc ghi đè thay đổi đang có.

## G. Implementation Requirements

### M0 — Audit và định hướng cụ thể

- Đọc context/source, Git status và baseline; kiểm tra task khác đang chạm shared files. Baseline là mốc chuẩn bị prompt, có thể đã có thay đổi mới: đọc và bảo toàn chúng, không restore máy móc theo hash.
- Tạo `docs/orchestration/progress/BRAND-UI-07.md`, snapshot đầu task, hash data/model và ảnh trước ở viewport1440/1920/768/375. Không sửa dữ liệu demo để làm ảnh đẹp.
- Ghi các vấn đề cụ thể từ ảnh: nội dung bị bó giữa màn hình rộng; card kéo cao để lộ vùng trắng; text phụ nhỏ; metadata kỹ thuật chiếm ưu tiên; gần như mọi khối cùng kiểu trắng/viền mỏng; chưa có nhận diện riêng.
- Lập inventory mọi vị trí render nhãn demo/giả lập, kể cả strings từ API/disclaimer hoặc file path. Loại chúng khỏi presentation trên toàn sản phẩm, không chỉ header Dashboard. Không tìm-và-thay toàn repository làm hỏng metadata, dataset filenames, tests hoặc hồ sơ nghiên cứu.
- Lập wireframe ngắn cho /login và /dashboard, palette/type/spacing, chọn một hướng rồi triển khai. Không đưa3 lựa chọn rồi dừng hỏi người dùng; được tự chọn phương án phù hợp và ghi lý do.

**Art direction chính: “Retail Signal”.** Cảm giác một bàn điều hành kinh doanh bán lẻ: navigation navy tạo khung, canvas sáng dễ đọc, điểm nhấn cobalt/teal cho dữ liệu và thao tác, amber tiết chế cho chú ý. Tập trung vào số liệu và nhịp bố cục, không dùng nhiều gradient/glass/glow để bù thiếu thiết kế.

Palette khởi điểm để tinh chỉnh qua kiểm tra tương phản:

| Vai trò | Màu gợi ý |
|---|---|
| Navy navigation/brand nền tối | #102A43 |
| Primary interaction cobalt | #2457D6 |
| Secondary data teal | #0F766E |
| Accent amber (đồ họa/attention, có foreground phù hợp) | #F59E0B |
| Canvas/surface | #F4F7FB / #FFFFFF |
| Text/muted/border | #132238 / #526177 / #DCE5EF |

Đây là hướng thiết kế được giao, không phải bảng token cứng đã kiểm chứng. Chốt variant hover/focus/chart/status và contrast thực tế trong M2. Giữ font tiếng Việt **Be Vietnam Pro** hiện có; tabular-nums cho số liệu, monospace chỉ cho mã kỹ thuật khi cần.

### M1 — Logo và nhận diện phải là sản phẩm thật

- Vẽ **logo SVG nguyên gốc** cho Retail Decision AI, không lấy Lucide Store/biểu đồ/mũi tên có sẵn rồi gọi là logo mới, không chép brand bên ngoài.
- Tạo3 phác thảo nhỏ trong brand sheet, chọn một để hoàn thiện. Hướng ưu tiên: một monogram/biểu tượng hình học gợi chữ R, các ô dữ liệu bán lẻ và điểm định hướng quyết định qua khoảng âm; vài nét đủ mạnh, nhận ra ở24px. Tinh chỉnh quang học để nét/khối và khoảng âm không bị dính ở16/20px.
- Slogan chính dùng đúng “Hiểu dữ liệu. Vững quyết định.”; không nhồi slogan trong favicon hoặc lockup quá nhỏ.
- Deliverables tối thiểu trong `apps/web/public/brand/`: logo mark màu, logo lockup ngang, mark trên nền tối, bản đơn sắc; SVG có viewBox/transparent background, không script/external href/raster nhúng. Có PNG nền trong suốt512px và app icon180px nếu cần metadata.
- Tạo `components/brand/brand-logo.tsx` tái sử dụng asset/markup gốc có size/variant rõ, accessible name hợp lý; không duy trì hai hình logo khác nhau giữa component và file xuất.
- Thay favicon/icon mặc định Next.js bằng logo mới, tránh route favicon cũ vẫn thắng metadata. Đảm bảo tab có tên/biểu tượng Retail Decision AI.
- Brand sheet dưới docs cho xem mark trên sáng/tối, wordmark+slogan, clear space, minimum size, palette/type, cách không kéo méo. Preview logo ở16/24/32/64/128px. Chỉ báo nguyên gốc theo quy trình tạo, không khẳng định đã đăng ký/kiểm tra trademark.
- Có thể dùng công cụ hình ảnh để khám phá concept nếu đã có sẵn và được phép, nhưng final logo phải vector chỉnh được. Không tạo yêu cầu key/tool trả phí; SVG/CSS/code đủ để hoàn thành.

### M2 — DESIGN.md và tokens áp dụng được vào code

- Tạo root **`DESIGN.md`** làm bản chuẩn cho ý đồ hình ảnh, palette, type scale, spacing, radius, shadows, motion, charts và components. Kết hợp prose cụ thể với YAML tokens hợp spec; không chỉ ghi “đẹp, hiện đại, chuyên nghiệp”.
- Theo thứ tự mục của spec: Overview, Colors, Typography, Layout, Elevation & Depth, Shapes, Motion & Micro-interaction, Voice & Content Strategy, Components. Không khai báo lặp top-level token key ở nhiều block YAML; references phải resolve.
- Phân tầng token primitive → semantic → component trong khả năng schema hỗ trợ; định nghĩa rõ navigation, action, text, surface, divider, status, chart, focus. Status không phụ thuộc màu đơn thuần.
- Root DESIGN.md là chuẩn intent/tokens; `docs/DESIGN_SYSTEM.md` trở thành hướng dẫn triển khai/component và mapping được đồng bộ từ chuẩn mới, không còn hai palette mâu thuẫn. `docs/BRAND_GUIDELINES.md` ghi nhận diện/logo/copy và dẫn lại token chuẩn, không tự dựng palette thứ ba.
- Chuyển vào CSS thực bằng Tailwind4 `@theme`/CSS variables và file generated nếu dùng export. Ưu tiên semantic classes thay hardcode blue/slate rải rác trong các màn hình được chạm. Không đổi sang Tailwind3 config vì ví dụ repo ngoài dùng v3.
- Kiểm tra bằng CLI đã pin, ví dụ PowerShell: `npx.cmd --yes --package="@google/design.md@0.4.0" designmd lint DESIGN.md`; chỉ dùng registry override **theo lệnh** nếu cần, không sửa global/.npmrc. Export `css-tailwind` vào file UTF-8, kiểm tra output trước import; export exit0 không thay lint/contrast validation.
- Ghi command/version/output; sửa lỗi cấu trúc/ref/contrast thật. Với warning không áp dụng, giải thích cụ thể, không tắt kiểm tra để xanh. Nếu CLI không chạy được, ghi NOT_VERIFIED cho CLI và vẫn hoàn thành kiểm tra token/contrast bằng cách có thể tái lập; không giả PASS.
- Cho future agent biết phải đọc DESIGN.md và docs/DESIGN_SYSTEM.md qua một bổ sung nhỏ phù hợp trong AGENTS.md hoặc apps/web/AGENTS.md; giữ các quy tắc kiến trúc/bảo mật và block Next.js tự sinh.

### M3 — Trang /login có thương hiệu, điểm vào hệ thống rõ ràng

- Tạo /login không nằm trong sidebar/header Dashboard. Root layout giữ fonts/globals/metadata; có thể dùng route groups `(auth)`/`(app)` hoặc tách layout nhỏ phù hợp Next version. Chọn cách ít thay đổi mà ranh giới public/app rõ; nếu move pages phải bảo toàn URL/imports/tests. Không dựa vào dấu ngoặc route group xuất hiện trong URL.
- `/` dẫn đến `/login` làm điểm vào sản phẩm. `/dashboard` và routes hiện có vẫn mở trực tiếp; **không có route protection giả** vì Auth Backend chưa được triển khai. Không gọi truy cập trực tiếp này là đã đăng nhập.
- Desktop chia hai vùng cân đối: panel brand navy/cobalt với logo lớn, slogan và illustration SVG/CSS liên quan dòng dữ liệu/ra quyết định; panel sáng chứa form/CTA. Trên375px xếp lại gọn, form/CTA hiển thị dễ tiếp cận, không có hình khổng lồ đẩy nội dung chính xuống quá xa.
- Nội dung ví dụ: “Chào mừng đến Retail Decision AI”; mô tả ngắn chức năng đã có. Không slogan năng lực bịa, client logos/ratings/user counts/testimonial hoặc KPI giả làm trang trí.
- Thiết kế form email/mật khẩu có label/helper/error treatment chỉn chu. Nếu chưa có Auth thật, form/submit disabled với giải thích ngắn “Đăng nhập tài khoản chưa khả dụng.”; không nhắc demo/giả lập. Không nhận/gửi/lưu credentials, không log password hoặc báo đăng nhập thành công. Auth thật vẫn là phạm vi triển khai riêng, không dùng việc bỏ nhãn để giả hoàn thành.
- Nút thật nổi bật **“Mở không gian phân tích”** mở /dashboard. Không có nhãn demo/giả lập và không giả rằng đây là đăng nhập hoặc đã có phiên người dùng.
- Không thêm checkbox Remember me, Google login, Quên mật khẩu/Đăng ký hoặc nút Logout giả nếu chưa có hành vi thật. Không popup báo đăng nhập thành công hoặc localStorage/JWT demo.
- Login vẫn render đầy đủ khi Backend tắt; không cần gọi business API hoặc Google để vẽ illustration. Khi Auth thật được triển khai sau, có sẵn thành phần trình bày sạch để nối contract, không thêm auth service rỗng lúc này.

### M4 — App shell, Dashboard và đồng bộ các màn hình

**Shell:**

- Sidebar navy có logo/wordmark riêng, active state rõ bằng shape/indicator và màu; text/nav đủ tương phản, nhóm mục có lý do. Không chỉ đổi toàn nền sang màu tối rồi để text cũ khó đọc.
- Header gọn, title/breadcrumb có phân cấp; API status giữ đúng trạng thái thực. Bỏ badge/chú thích demo/giả lập ở header/sidebar/footer. Metadata nguồn có thể dùng label trung tính “Nguồn dữ liệu”, không khẳng định đã có dữ liệu doanh nghiệp thật. Không fake avatar/tên người quản lý/menu tài khoản khi chưa có Auth. Link “Trang đăng nhập” nếu có phải điều hướng thật, không đóng giả Logout.
- Desktop tận dụng chiều rộng: chọn container khoảng1440–1600px trên màn hình rộng, padding hợp lý, sidebar khoảng248–264px; không kéo nội dung ra sát mép. Body/table tối thiểu14px và metadata12px có line-height dễ đọc; h1 khoảng28–32px, KPI32–40px tùy breakpoint.
- Mobile drawer focus trap/Escape/return focus, aria-expanded và touch targets rõ. Không cản keyboard ở tablet/mobile.

**Dashboard ưu tiên hoàn thiện nhất:**

- Hàng mở đầu rõ tên trang/kỳ dữ liệu và hành động tải lại thật. Dùng copy “Tổng doanh thu”, “Số đơn hàng”, “Sản lượng”, không hậu tố “mẫu/giả lập”. Chi tiết hữu ích như kỳ/currency/cập nhật vẫn nhìn được; không render raw classification hoặc đường dẫn `data/demo_sales.csv`, kể cả trong disclosure/tooltip. Nguồn gốc chi tiết giữ nội bộ, không đổi giá trị metadata.
- Hàng KPI có phân cấp: card doanh thu nổi bật bằng treatment brand đã chốt, đơn hàng/sản lượng dùng tint/accent riêng. Các card không cần giống nhau hoàn toàn, nhưng cùng type/spacing/radius. Không thêm phần trăm tăng/giảm hoặc sparkline không có dữ liệu/công thức Backend hỗ trợ.
- Biểu đồ có line/fill/grid/tooltip/legend dễ đọc, màu/tương phản rõ, chiều cao theo nội dung. Giữ đúng currency và period; khoảng dự báo/calibration không được trang trí thành độ tin cậy đã xác nhận.
- Bảng Top sản phẩm có rank, hierarchy tên/SKU, số căn phải/tabular; có thể dùng thanh tỷ trọng trực quan từ số liệu thật để dễ so sánh, không thay xếp hạng/số liệu API. Không thêm ảnh sản phẩm giả hoặc nút action chưa có nghiệp vụ.
- Bỏ stretch/height vô cớ tạo vùng trắng khổng lồ. Bố trí chart/table dựa nội dung và lưới responsive, không thêm widget không có dữ liệu để lấp khoảng trống.

**Đồng bộ phần còn lại:**

- Áp dụng typography/tokens/shared primitives/filter bar/charts/table/empty/error/loading cho /analytics, /data-quality, /forecasting, /assistant và /decisions **nếu đã được DS-06 triển khai**. Không chỉ sửa Dashboard rồi để các trang khác khác brand.
- Nếu /decisions còn placeholder, giữ trạng thái đó nhưng theo theme mới; không tự viết logic DS-06. /sales và /settings chưa có nghiệp vụ cũng phải là placeholder trung thực, đẹp và đồng bộ.
- Preserve fetch/filter/retry/currency/null/coverage/error handling đang có. Không đổi behavior để khớp một screenshot. Menu/label/implemented flags theo source thực, không đánh dấu implemented vì mới có màu đẹp.
- Audit thêm /analytics, /data-quality, /forecasting, /assistant, /decisions và placeholder: không còn chú thích demo/giả lập, kể cả trong chất lượng dữ liệu, model limitations hoặc thông báo Backend được render. Với /assistant dùng disclaimer trung tính về nội dung hỗ trợ phân tích, giữ trạng thái output chưa được xác minh và các giới hạn thực; không xóa cảnh báo thiếu dữ liệu hoặc bóp méo câu trả lời về nguồn gốc khi được hỏi. Không đổi classification trong context gửi model.
- Chỉ thêm animation phục vụ thao tác,150–200ms là đủ; tôn trọng prefers-reduced-motion. Không parallax, autoplay hoặc chart animation lặp gây nhiễu số liệu.

### M5 — Kiểm thử chức năng và tự phê bình hình ảnh

- Chạy mục K sau lần sửa cuối; chụp before/after cùng viewport/dữ liệu/zoom để so sánh trung thực. Không dùng build/typecheck pass thay bằng chứng UI đẹp.
- Xem ảnh /login và /dashboard thật ở desktop/mobile ít nhất hai vòng: lần đầu phát hiện hierarchy/overflow/spacing/contrast, sửa có lý do rồi chụp lại. Ghi việc đã điều chỉnh, không bịa vòng review.
- Kiểm tra logo/favicons/fonts không404, Vietnamese glyph không lỗi; link mở không gian phân tích/root/login/back navigation chạy đúng.
- Cập nhật README/REPOSITORY_STRUCTURE/DESIGN_SYSTEM/brand docs/PROJECT_STATUS; mô tả đúng login UI/đường vào hệ thống, Auth Backend NOT_IMPLEMENTED và nguồn dữ liệu nội bộ thực có. Không thêm mô tả đã xác thực hoặc dữ liệu doanh nghiệp đã xác nhận.

### M6 — Bàn giao và hướng dẫn xem

- Bàn giao `docs/orchestration/handovers/BRAND-UI-07.md`, progress đầy đủ, source snapshot, assets manifest, file evidence kết quả và ảnh before/after.
- Mở /login, /dashboard và brand sheet để người dùng xem. Chỉ ra URL/đường dẫn thật đã khởi chạy; không báo có preview khi chưa mở được.
- So hash data/model trước/sau; task UI không được thay dữ liệu, models hoặc Backend contract. Status **READY_FOR_REVIEW**, không tự USER_APPROVED/INTEGRATED/CLOSED.

**Bắt buộc cập nhật tiến độ:** Sau **mỗi mốc M0–M6**, cập nhật cả chat và `docs/orchestration/progress/BRAND-UI-07.md`: thời gian Asia/Saigon, đã thiết kế/code gì, file chạm, lệnh/cwd/exit và kết quả thật, ảnh nếu có, blocker, bước tiếp theo. Mốc dài báo khi có thay đổi đáng kể. Không bịa phần trăm, không dừng sau lập kế hoạch hoặc logo concept để xin tiếp tục việc đã giao.

## H. Data, Route & Design Contract

- **API request/response/KPI contracts không đổi.** Không tính doanh thu/đơn hàng/ML metrics hoặc rule nghiệp vụ mới ở component UI. Bảo toàn VND/ngoại tệ, null/0, source, cutoff/horizon/coverage và các trạng thái chưa có mô hình.
- `/` → `/login`; `/login` public branded UI + link “Mở không gian phân tích”; `/dashboard`, `/analytics`, `/data-quality`, `/forecasting`, `/assistant`, `/decisions`, `/sales`, `/settings` giữ URL và trạng thái nghiệp vụ. Không có fake auth/session/route gate.
- Logo + tên + slogan chính đồng nhất ở public/login/brand sheet; logo + wordmark ở navigation, favicon dùng mark. Không nhồi slogan làm sidebar overflow.
- **Quy tắc trình bày mới thay thế quy tắc nhãn cũ:** Không render `demo`, `giả lập`, `dữ liệu mẫu`, `DEMO_SYNTHETIC_DATA`, `synthetic`, `MOCK_FOR_TEST_ONLY` hoặc chú thích tương đương vào nội dung người dùng thấy, accessible labels/title/tooltip hoặc export người dùng hiện có. Không giấu bằng CSS/aria-hidden khi nội dung đó vẫn được công bố ở nơi khác; thay copy đúng tại presentation.
- **Nguồn gốc nội bộ giữ nguyên và đúng:** API fields/enum `data_mode`, `data_classification`, `is_demo`, manifest/lineage và context AI vẫn phản ánh nguồn thật của dữ liệu, kể cả DEMO_SYNTHETIC_DATA/EXTERNAL_RESEARCH_DATA. Không chuyển thành REAL_DATA hoặc ghi `is_demo=false` để xóa badge. Không grep-xóa những từ này khỏi API structured metadata, tests, fixtures, internal docs/research hoặc lịch sử evidence; chúng không phải nội dung chú thích sản phẩm được yêu cầu loại bỏ.
- Giữ schema API; public display strings như source_label/message/disclaimer có thể chuyển sang wording trung tính khi đang được UI render, hoặc UI không render raw classification. Với error messages/AI disclaimer, giữ nghĩa lỗi/giới hạn thay vì xóa sạch. Không dùng DOM replace toàn cục hoặc lọc chuỗi câu trả lời tùy tiện làm sai ý nghĩa. Hỏi trực tiếp nguồn gốc dữ liệu vẫn phải trả lời đúng.
- Nguồn thiết kế chuẩn: root DESIGN.md → tokens CSS/Tailwind + docs/DESIGN_SYSTEM.md hướng dẫn áp dụng; docs/BRAND_GUIDELINES.md cho logo/voice. Ghi rõ mapping/nguồn generated, không duy trì ba bộ tokens độc lập.
- Control mới phải có behavior thật; control account chưa triển khai phải disabled và có giải thích. Error/Loading/Empty dùng cùng vocabulary/visual language trên toàn app.

## I. File Ownership & Directory Structure

```text
DESIGN.md                                       # Chuẩn ý đồ thiết kế và tokens
apps/web/                                       # Frontend duy nhất
  public/brand/                                 # SVG/PNG logo và mark variants
  src/app/layout.tsx, globals.css                # Fonts/metadata/global theme
  src/app/page.tsx                               # Entry /login
  src/app/(auth)/login/page.tsx                   # Hoặc /login trực tiếp nếu layout khác nhỏ hơn
  src/app/(app)/layout.tsx                       # Chỉ nếu dùng route groups
  src/app/icon.svg, ...                          # Branded favicon/metadata icons
  src/components/brand/brand-logo.tsx            # Logo component dùng chung
  src/components/auth/                          # Login presentation, chưa có auth logic
  src/components/layout/                        # Shell/navigation/status
  src/components/ui/                            # Tokens/variants/states dùng chung
  src/components/{dashboard,analytics,...}/      # Đồng bộ các màn hình thực có
  src/styles/                                   # Token CSS generated nếu cần
  tests/unit/, tests/e2e/                        # Tests UI/routing/regression
services/api/                                   # Backend: chỉ copy public message/disclaimer nếu cần, giữ nghiệp vụ/schema/provenance
data/                                           # Bảo toàn toàn bộ dữ liệu/model
docs/DESIGN_SYSTEM.md                            # Mapping/thành phần/usage
docs/BRAND_GUIDELINES.md                         # Logo/slogan/cách sử dụng
docs/brand/                                     # Brand sheet xem được, ảnh bàn giao có chọn lọc
docs/orchestration/progress/BRAND-UI-07.md        # M0–M6
docs/orchestration/handovers/BRAND-UI-07.md        # Bàn giao
docs/orchestration/evidence/BRAND_UI_07_*        # Baseline/results/snapshot/before-after
scripts/                                        # Design verification nhỏ nếu thật cần
.github/workflows/ci.yml                         # Chỉ khi cần test discovery/design check
.agents/skills/, .ai/workflows/                  # Agent tooling, không copy foreign rules
```

Cho phép sửa toàn bộ Web source **chịu tác động của thiết kế**, tests/package scripts và docs liên quan; Backend chỉ các public message/source label/AI wording/disclaimer cần thiết và test tương ứng, không công thức/provenance/enum/Auth. Đọc callers trước sửa shared components. Không thêm root frontend/backend thứ hai, không mass-move vì sở thích. Route-group moves phải có mapping cũ→mới và mọi URL giữ đúng mục H.

Agent giữ progress/handover/evidence riêng; Codex giữ prompt/review/PROJECT_CONTEXT/CURRENT_STATE/TASK_BOARD. Chỉ bổ sung AGENTS.md phần đọc design source cần thiết, không sửa quyền/security hoặc kiến trúc.

## J. Quality Requirements

- Nhận diện logo và typography riêng, hierarchy/spacing rõ, màu có ý nghĩa. Không nghiệm thu một lớp đổi màu/tăng radius trên giao diện cũ là thiết kế lại hoàn chỉnh.
- WCAG AA: text thường>=4.5:1, large text/UI graphics phù hợp>=3:1, focus đủ tương phản. Status/icon/chart không chỉ dùng màu để truyền nghĩa. Disabled controls giải thích được bằng text gần đó.
- TypeScript strict, không any/ts-ignore/tắt lint; semantic HTML, alt/aria đúng vai trò. Decorative illustration aria-hidden, logo có accessible name không đọc lặp.
- Server Components khi phù hợp, không biến root thành client chỉ để loại sidebar ở login nếu có layout phù hợp; không hydration mismatch, flash theme/layout hoặc external font/image làm hỏng trang khi offline.
- Tận dụng dependencies hiện có, SVG/CSS cho logo/illustration. Không framework/animation/package nặng hoặc runtime dependency design.md chỉ để lint tokens.

## K. Testing Plan

1. Chạy designmd lint thực trên DESIGN.md, ghi version/exit/output; kiểm chứng CSS export/mapping Tailwind4 và contrast pairs thực. Lint pass không chứng minh hình ảnh hoàn thiện.
2. Web unit tests hiện có + mới cho logic routing/presentation nếu thực sự thêm; không test pixel bằng asserts phản chiếu implementation. Nếu package script liệt kê file cố định, đồng bộ discovery/CI.
3. `npm.cmd run lint`, `npm.cmd run typecheck`, `npm.cmd run build` sau sửa cuối; root `.\scripts\check.ps1` hoặc lệnh tương đương để Backend regression cũng được kiểm tra. Không đoán số tests vì DS-06 có thể đã bổ sung.
4. Playwright /login: không sidebar/header Dashboard, logo+slogan/CTA đúng, form sign-in unavailable rõ, không gửi auth request/không lưu token/credentials; nút “Mở không gian phân tích” mở Dashboard, / và direct /dashboard hoạt động đúng, Backend offline vẫn xem login được. Không còn CTA/nhãn demo/giả lập.
5. Playwright live data Dashboard và smoke toàn route hiện có: API filters/retry/currency/state không regression; loading/empty/error, Gemini unavailable, forecast legacy/insufficient/null và decisions states nếu đã có.
6. Screenshot1440×900 và1920×1080 để bắt vấn đề canvas bó hẹp,768×1024 và375×812; login/dashboard có before/after cùng điều kiện, các trang khác có bằng chứng đồng bộ. Mobile không page overflow; table overflow nội bộ có thể chấp nhận nếu dùng được.
7. Keyboard Tab/Enter/Escape, mobile drawer focus/return,200% zoom, reduced motion, tương phản thực, labels dài có dấu, KPI lớn và GBP fixture không vỡ layout. Nhãn từ dữ liệu render như text, không thực thi HTML.
8. Kiểm tra logo mark16/24/32px, SVG/PNG/favicon không404, title/icon trên browser đúng; ảnh/console/page/network errors ghi thật, fault injection được đánh dấu mock.
9. Dọn browser/server/test process của task theo đúng PID, không kill hàng loạt Python/Node hoặc xóa `.next` của server khác. Giữ hoặc khởi chạy lại ứng dụng do task quản lý để người dùng xem sau bàn giao.
10. Kiểm tra copy trên **tất cả routes và các state**: visible DOM, accessible names, title/tooltip, header/footer, thông báo, source details, assistant disclaimer và export hiện có không chứa các nhãn bị loại bỏ. Tìm source để rà sót nhưng chỉ kiểm tra presentation, không yêu cầu API JSON nội bộ xóa enum. Kèm test đối chứng structured API metadata vẫn giữ classification/is_demo đúng cho synthetic/external fixtures; dùng label trung tính không phải giả thành REAL_DATA.
11. Nếu chạm public strings Backend/AI prompt, chạy pytest cho errors/schema/disclaimer/provider và toàn suite sau sửa cuối. Không chỉnh tests để bỏ qua việc dữ liệu gốc vẫn chưa phải nguồn doanh nghiệp thật; kết quả runtime phải từ repository/API thật, không mock fallback.

Không gọi Gemini hoặc auth provider thật. Không sửa/skip test cũ chỉ vì text/path bị thay: cập nhật assertions tương ứng khi behavior được phép đổi, vẫn giữ ý nghĩa kiểm thử loading/error/currency/AI limitations.

## L. Definition of Done

- Có logo nguyên gốc dùng thật, slogan thống nhất, favicon/brand sheet, DESIGN.md và tokens CSS đồng bộ.
- /login đẹp, responsive, có lối “Mở không gian phân tích” hoạt động thật, không giả xác thực; Dashboard/shell đổi rõ và các màn hình hiện có cùng ngôn ngữ thiết kế.
- Không còn chú thích demo/giả lập trên toàn UI/states; data provenance nội bộ không bị đổi thành REAL_DATA. Không mất chức năng/API/null/currency/error handling hoặc tạo nút giả. Trạng thái Auth/placeholder còn thiếu được nói đúng bằng nội dung trung tính.
- Tests/static checks/browser/contrast và tự review ảnh sau sửa cuối có bằng chứng; assets/routes không lỗi, data/model hashes bảo toàn.
- Progress M0–M6, handover, source snapshot và link xem preview đủ; **READY_FOR_REVIEW**.

## M. Handover Format

Trong handover và cuối chat, báo:

1. Đã thiết kế/code gì, lý do art direction; logo/slogan/palette/type và những thay đổi nhìn thấy rõ.
2. File tạo/sửa theo brand/assets/Frontend/tests/docs/tooling; route-group mapping nếu có.
3. URL xem /login, /dashboard, màn hình còn lại và brand sheet; ảnh trước/sau, mark variants và đường dẫn asset thật.
4. Phần áp dụng từ google-labs-code/design.md, commit/version/attribution, lint/export command đã chạy; không báo VERIFIED nếu chưa chạy.
5. Lệnh/cwd/exit/test counts/browser/contrast sau sửa cuối; tách đã chạy/chưa chạy/mock và các vấn đề còn lại.
6. Data/model hash trước/sau, metadata provenance được giữ đúng dù UI không còn nhãn; trạng thái Auth Backend NOT_IMPLEMENTED, Gemini thật NOT_RUN; phần DS-06 được giữ hoặc còn chờ. Báo nội bộ phần nào đã dùng Backend thật và phần nào còn thiếu nguồn dữ liệu doanh nghiệp, không bịa đã chuyển dữ liệu thành thực tế.
7. Đề xuất bước tiếp theo để Codex/người dùng review UI; không tự publish hoặc mở rộng Auth.

## N. Prohibited Actions

- Không fake login/session/JWT/RBAC, thu credentials thật, dựng thành công giả, auto-login hay route guard để trang trông hoàn chỉnh.
- Không bịa số liệu/tăng trưởng/chart/trust badges/testimonials hoặc gọi UI rule/statistics là AI. Loại chú thích demo/giả lập khỏi UI theo yêu cầu mới, **không falsify provenance nội bộ hoặc xóa nghĩa các giới hạn thực**.
- Không sửa data/models/KPI/ML/rules/Gemini generation để làm giao diện hợp ý; Backend chỉ copy hiển thị/AI wording được phép ở mục I, không gọi API trả phí hoặc cần key thật.
- Không lấy logo/icon bên ngoài làm logo riêng, copy nguyên brand Google hoặc foreign agent instructions, cài package global/đổi registry/security config.
- Không push/commit/merge/deploy/reset/clean, ghi đè work của agent/người dùng, skip tests hoặc bịa PASS/USER_APPROVED.
- **Hoàn thành assets, code, kiểm thử và cập nhật tiến độ từng mốc; không dừng ở proposal, mockup hoặc vài câu mô tả.**
