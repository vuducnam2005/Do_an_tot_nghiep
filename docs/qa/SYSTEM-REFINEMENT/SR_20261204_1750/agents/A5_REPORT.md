# BÁO CÁO NGHIỆM THU AGENT A5 — DATA & ADMINISTRATION UX LEAD (`SR_20261204_1750`)

- **Agent:** A5 — Data & Administration UX Lead (Giai đoạn III / M3)
- **Phạm vi sở hữu độc quyền (12 route):** `/login`, `/change-password`, `/assistant`, `/data-quality`, `/lakehouse`, `/sources`, `/jobs`, `/knowledge`, `/organization`, `/settings`, `/audit`, `/ops`
- **Tuân thủ hàng rào bất biến:**
  - Tuyệt đối không dừng/kill/restart `9router` (`:20128`) hay tiến trình đang chạy trên `:3000` / `:8000`.
  - Không chạy `npm run build` ghi đè `.next` đang phục vụ trực tiếp.
  - Không in bất kỳ khóa bí mật / token / mật khẩu nào ra màn hình hoặc báo cáo.
  - Chỉ chỉnh sửa đúng các file nằm trong danh sách quyền sở hữu độc quyền của A5.

---

## 1. Tổng hợp các lỗi giao diện đã xử lý triệt để

### 1.1. `/login` & `/change-password`
- **Triệt tiêu tràn chiều dọc cột thương hiệu Navy bên trái (`step_4_shot_1.png`, `final_step_66.png`):**
  - Thu gọn chiều cao tối đa của minh họa `LoginIllustration` (`max-h-[164px] xl:max-h-[188px]`, đệm `p-3.5 xl:p-4`).
  - Tinh chỉnh đệm dọc của cột thương hiệu `<aside>` (`lg:px-10 lg:py-6 xl:px-14 xl:py-8`, `gap-5`, `BrandLogo size="md"`, cỡ chữ tiêu đề `25px`/`30px`, gộp biểu tượng + tiêu đề 3 trụ cột tính năng nằm ngang trên 1 dòng). Chiều cao tự nhiên toàn cột còn ~`581px`, hiển thị **trọn vẹn 100% trên 1 màn hình không cuộn** ở cả `1280x800` và `1440x900`, không còn cắt chữ `Tổng quan doanh thu`, `Kiểm soát chất lượng`, `Dự báo & Quyết định`.
- **Hiển thị ngay vùng nhìn đầu tiên trên Mobile `375x812`:**
  - Rút gọn thanh nhận diện mobile (`py-3.5`) và khoảng cách dọc form đăng nhập để ô nhập tài khoản, mật khẩu và nút **"Đăng nhập"** nằm gọn trong màn hình đầu tiên (`y ~ 370px`).
  - Gom 2 trường trên form tự đăng ký thành hàng đôi `sm:grid-cols-2`, bảo toàn nguyên vẹn toàn bộ luồng đăng nhập, xác thực hai bước (MFA), khôi phục mật khẩu, tự đăng ký và đăng nhập liên kết (OIDC).
- **`/change-password`:** Đồng bộ kích thước khung thương hiệu 1 màn hình với `/login` và hiển thị đúng nhãn vai trò tiếng Việt qua `getRoleLabel(user.role)` thay vì nhị phân quản trị/thành viên.

### 1.2. `/assistant` (Trợ lý phân tích)
- **Chặn sạch lỗi `403` cho tài khoản không có quyền `assistant:use` (như `viewer` — `step_66_shot_2.png`):**
  - Truyền thông tin người dùng xác thực từ Server Component `apps/web/src/app/assistant/page.tsx` xuống `AssistantView`.
  - Tách cổng kiểm tra `userHasPermission(user, "assistant:use")` **ngay trước khi khởi chạy mọi hook / `useEffect`**, trả về thẻ thông báo lịch sự tiếng Việt *"Tài khoản của bạn chưa được cấp quyền sử dụng Trợ lý phân tích"* kèm nút quay về `Tổng quan kinh doanh` (`/dashboard`) — **0 lượt gọi** `/api/v1/ai/*` hay `/api/v1/analytics/*`, chấm dứt hoàn toàn banner lỗi đỏ `403`.
  - Bổ sung kiểm tra `userHasPermission(user, "org:view")` trước khi tải danh mục chi nhánh.
- **Gom 2 thanh đầu trang thành 1 thanh điều hướng mảnh 1 dòng (`step_48_shot_1.png`, `step_50_shot_1.png`):**
  - Xóa thanh phạm vi cồng kềnh có nhãn kỹ thuật `Chỉ dẫn v1` và gom các tab (`Hội thoại phân tích`, `Tài liệu quy chuẩn`, `Quy trình tự động`, cùng nhóm quản trị AI `Vận hành & Hạn mức`, `Kiểm định chất lượng` cho `admin`/`manager`) vào **1 thanh ngang duy nhất** (`whitespace-nowrap`), kèm huy hiệu trạng thái trợ lý và tổng lượt hội thoại.
  - Ẩn hoàn toàn tên `model_name` (`gemini/gemini-3.5-flash-lite`), `provider_name` (`google_gemini`) và `Bộ chỉ dẫn: v1` khỏi giao diện hội thoại người dùng cuối; chỉ hiển thị cấu hình nhà cung cấp/mô hình trong bảng lịch sử quản trị vận hành AI của quản trị viên.
- **Khung hội thoại thống nhất trên 1 màn hình:**
  - Hợp nhất lịch sử tin nhắn và biểu mẫu đặt câu hỏi thành **một khung hội thoại duy nhất** (`lg:h-[calc(100vh-165px)] lg:min-h-[540px] flex flex-col`): luồng tin nhắn cuộn mượt phía trên, **ô nhập câu hỏi + nút Gửi gắn cố định ở đáy khung** để người dùng mở `/assistant` ở `1440x900` thấy ngay ô nhập câu hỏi mà không phải cuộn trang.
- **Sửa lỗi hiển thị chi tiết:**
  - Căn chuẩn mũi tên `ChevronDown` (`appearance-none pr-8`) cho toàn bộ thẻ `<select>` trên `/assistant` (không còn mũi tên `▼` lệch góc dưới trái).
  - Chuẩn hóa tên đơn vị qua `formatLocationDisplayName` & `formatScopeDisplayText` (`CỬA_HÀNG_AN_BÌNH` -> `Cửa hàng An Bình`).
  - Sửa lỗi cắt chữ `Doanh thu kỳ` (`4.618.75...`) trong cột ngữ cảnh và sửa lỗi cắt ngày/phạm vi trên thẻ dẫn chứng số liệu.

### 1.3. 10 trang Dữ liệu & Quản trị (`/data-quality`, `/lakehouse`, `/sources`, `/jobs`, `/knowledge`, `/organization`, `/settings`, `/audit`, `/ops`)
- **Xóa triệt để các Card tiêu đề lớn lặp lại `AppShell` Header & chống rớt tab 2 dòng:**
  - Loại bỏ toàn bộ card tiêu đề đầu trang trùng lặp trên `/data-quality`, `/lakehouse`, `/sources`, `/jobs`, `/knowledge`, `/organization`, `/audit`, `/ops`.
  - Thay bằng **thanh Tab 1 dòng duy nhất (`overflow-x-auto whitespace-nowrap`) kết hợp huy hiệu trạng thái cốt lõi & nút hành động chính** (`Làm mới`, điều hướng nhanh). Đặc biệt xử lý dứt điểm lỗi rớt tab thứ 5 sang dòng 2 trên `/data-quality` và `/organization`.
- **Việt hóa nhãn nghiệp vụ & cất thông số kỹ thuật sâu vào chi tiết/tooltip quản trị:**
  - `/lakehouse`: Chuyển `source_namespace`, `metric_registry_version`, mã băm `snapshot_id` dài vào `title` tooltip quản trị; Việt hóa tên tập dữ liệu (`daily_revenue` -> `Doanh thu theo ngày`, `ZSTD`/`SNAPPY` -> `Nén tối ưu dung lượng` / `Nén tốc độ cao`).
  - `/sources`: Thay thuật ngữ `CDC` ở mặt tiền bằng tiếng Việt nghiệp vụ (`Biến động & Khôi phục`, `Luồng biến động dữ liệu trực tiếp`).
  - `/jobs`: Bỏ mã kỹ thuật thô `({source_id})`, `({location_code})` trong danh sách chọn.
  - `/organization` & `/settings`: Đổi mã múi giờ thô `Asia/Ho_Chi_Minh` trên thẻ đơn vị và biểu mẫu hồ sơ sang `Giờ Việt Nam (GMT+7)`; ẩn mã nội bộ `tenant_code`, `workspace_code`, `manifest_sha256`, `provider_event_id` vào `title` quản trị.
  - `/audit`: Bổ sung `getAuditActionLabelVi` chuyển toàn bộ mã sự kiện in hoa (`LOGIN_SUCCEEDED`, `BACKUP_CREATED`, `ACCESS_REVIEW_DECIDED`...) trên bảng chính sang tiếng Việt dễ đọc (`Đăng nhập thành công`, `Khởi tạo gói sao lưu đồng bộ`...), giữ mã gốc trong `title` đối chiếu; ẩn mã `review_id` và `module_code` thô.
  - `/ops`: Sửa bố cục 4 thẻ sức khỏe thành phần (`items-start justify-between` + `shrink-0 whitespace-nowrap` trên `<Badge>`) để nhãn `Ổn định` không bị rớt dòng lệch; đổi nhãn `P50`/`P95`/`P99` và `staging_isolated` sang tiếng Việt rõ nghĩa.
- **Tối ưu `/settings` theo vai trò & bảo mật trường nhạy cảm:**
  - Bổ sung thanh ngữ cảnh vai trò ngay cạnh thanh tab 1 dòng để tài khoản không phải quản trị (`viewer`) thấy rõ phạm vi *"Hồ sơ cá nhân, phiên đăng nhập & đề xuất cấp quyền"* cùng tiêu đề bảng *"Lịch sử yêu cầu quyền của bạn"*.
  - Gom gọn thẻ tóm tắt vai trò & quyền gói dịch vụ, bố trí biểu mẫu đổi mật khẩu thành lưới 3 cột gọn gàng; giữ toàn bộ trường mật khẩu/khóa bí mật ở trạng thái `type="password"` che kín (kể cả khi bấm *"Tạo ngẫu nhiên"* mật khẩu tạm, chỉ mở khi quản trị viên chủ động bấm biểu tượng con mắt).
- **Cấu trúc ngữ nghĩa HTML & `<select>` đồng nhất:**
  - Xác minh **0 thẻ `<main>` lồng nhau** bên trong toàn bộ 10 thư mục component con của `AppShell`.
  - Đồng bộ `appearance-none` + biểu tượng `ChevronDown` căn giữa bên phải cho các thẻ `<select>` trên cả 10 trang.

---

## 2. Bảng quyết định `KEEP / COMBINE / MOVE / REMOVE` trên 12 route

| Route | KEEP (Giữ nguyên) | COMBINE (Hợp nhất) | MOVE (Di chuyển hợp lý) | REMOVE (Loại bỏ) |
|---|---|---|---|---|
| **`/login`** | Luồng đăng nhập mật khẩu, MFA 6 số/mã dự phòng, khôi phục mật khẩu, tự đăng ký, OIDC | Gộp biểu tượng + tiêu đề 3 trụ cột giá trị trên cùng 1 hàng ngang; gộp 2 trường form đăng ký thành hàng đôi | Đưa form đăng nhập và nút **"Đăng nhập"** lên ngay vùng nhìn đầu tiên trên cả desktop (`1280x800`, `1440x900`) và mobile (`375x812`) | Loại bỏ khoảng đệm dọc dư thừa và chiều cao SVG quá khổ gây tràn cuộn cột Navy bên trái |
| **`/change-password`** | Quy tắc kiểm tra mật khẩu mới >= 12 ký tự và luồng thu hồi phiên cũ | Đồng bộ khung thương hiệu gọn 1 màn hình với `/login`; dùng `getRoleLabel(user.role)` | Giữ form đổi mật khẩu bắt buộc ở trung tâm vùng nhìn đầu tiên | Bỏ khoảng đệm lớn gây lệch chiều cao cột trái |
| **`/assistant`** | Hỏi đáp có dẫn chứng, bộ lọc ngày/đơn vị, tài liệu quy chuẩn, quy trình tự động và bảng quản trị AI cho `admin`/`manager` | Hợp nhất 2 thanh đầu trang thành **1 thanh tab + trạng thái 1 dòng**; hợp nhất lịch sử chat + ô nhập thành **1 khung hội thoại cố định chiều cao** | Chuyển cấu hình `provider_name` / `model_name` vào riêng bảng lịch sử cấu hình quản trị AI; gắn cố định ô nhập câu hỏi + nút Gửi ở đáy khung chat; chặn sớm `viewer` bằng thẻ thông báo lịch sự | Xóa nhãn kỹ thuật `Chỉ dẫn v1`, xóa `model_name`/`provider_name` thô trên khung chat người dùng, xóa toàn bộ lệnh gọi API gây lỗi `403` ở `viewer` |
| **`/data-quality`** | 4 thẻ KPI chất lượng, giải trình công thức 4 chiều, bảng dòng cách ly, phân phối cột, hợp đồng cấu trúc, độ mới & gợi ý nháp | Hợp nhất Card trạng thái đầu trang và thanh 5 tab rời thành **1 thanh Tab 1 dòng + huy hiệu SLA/Hợp đồng + nút `Làm mới`** | Chuyển mã đề xuất hợp đồng `reviewingContractId` vào `title` tooltip | Xóa Card tiêu đề đầu trang lặp lại `AppShell` Header và xóa tình trạng rớt tab thứ 5 xuống dòng 2 |
| **`/lakehouse`** | Sơ đồ luồng dữ liệu, danh mục bảng chuẩn, tra cứu dòng chảy chỉ số, lịch sử phiên chụp & khôi phục an toàn | Hợp nhất Card kiến trúc đầu trang và thanh tab thành **1 thanh Tab 1 dòng + huy hiệu phiên bản hoạt động + nút hành động** | Chuyển `source_namespace`, `metric_registry_version` và mã `snapshot_id` đầy đủ vào `title` tooltip quản trị | Xóa Card giới thiệu lớn đầu trang lặp lại tiêu đề Header và xóa import thừa `Layers` |
| **`/sources`** | Danh mục kết nối POS/ERP/Tệp, kiểm tra kết nối, đối soát biến động và lịch sử gói nhập | Hợp nhất Card tổng quan đầu trang và thanh tab viền dưới thành **1 thanh Tab 1 dòng + dải 4 chỉ số gọn + nút `Làm mới`** | Đổi nhãn `CDC` sang thuật ngữ tiếng Việt nghiệp vụ (`Biến động & Khôi phục`, `Luồng biến động dữ liệu trực tiếp`) | Xóa Card tiêu đề lặp lại và thuật ngữ viết tắt kỹ thuật `CDC` trên mặt tiền |
| **`/jobs`** | Theo dõi tác vụ nền, lịch chạy định kỳ, nhật ký thực thi và khởi chạy tác vụ thủ công | Hợp nhất Card trạng thái đầu trang và thanh tab thành **1 thanh Tab 1 dòng + dải 4 chỉ số độ mới + nút hành động** | Giữ tên hiển thị nguồn & đơn vị sạch đẹp trong bộ lọc | Xóa Card đầu trang lặp lại và xóa mã kỹ thuật `({source_id})`, `({location_code})` khỏi nhãn `<option>` |
| **`/knowledge`** | Kho tài liệu quy chuẩn, tìm kiếm từ khóa/phân loại, xem chi tiết đoạn trích dẫn và thêm tài liệu mới | Gom khối tiêu đề + ô tìm kiếm + bộ lọc danh mục + nút tạo tài liệu thành **1 thanh công cụ tìm kiếm & hành động gọn** | Giữ nội dung danh sách tài liệu & khung xem chi tiết xuất hiện ngay đầu trang | Xóa khối tiêu đề và mô tả lặp lại y hệt `AppShell` Header |
| **`/organization`** | Quản lý đơn vị/kho, lịch kinh doanh, ánh xạ kênh, quản trị đa tổ chức và gói thuê bao/thương hiệu | Hợp nhất Card tên hệ thống đầu trang và thanh 5 tab (từng bị rớt 2 dòng) thành **1 thanh Tab 1 dòng + huy hiệu phạm vi đơn vị + nút `Làm mới`** | Chuyển `tenant_code`, `workspace_code`, `manifest_sha256`, `provider_event_id` vào `title` tooltip; đổi `Asia/Ho_Chi_Minh` thành `Giờ Việt Nam (GMT+7)` | Xóa Card tiêu đề lặp lại đầu trang và xóa mã nội bộ/hash thô hiển thị trực tiếp trên thẻ |
| **`/settings`** | Hồ sơ cá nhân, xác thực 2 bước (MFA), đổi mật khẩu, quản lý phiên, yêu cầu quyền, quản lý thành viên & OIDC/ABAC | Gom thanh tab 1 dòng kèm huy hiệu vai trò & mô tả ngữ cảnh phù hợp cho cả `viewer` và `admin`; bố trí lại thẻ tóm tắt vai trò + lưới 3 cột cho form đổi mật khẩu | Chuyển ô nhập múi giờ thô thành `<select>` tiếng Việt (`Giờ Việt Nam (GMT+7)`); giữ mật khẩu tạm mới sinh ở chế độ ẩn mặc định (`type="password"`) | Xóa chuỗi `Asia/Ho_Chi_Minh` và trạng thái tiếng Anh `PENDING`/`APPROVED` thô trên danh sách đơn đăng ký |
| **`/audit`** | Nhật ký kiểm toán chỉ thêm mới, kiểm tra chuỗi toàn vẹn, chính sách riêng tư, rà soát quyền, ma trận rủi ro & sao lưu khôi phục cô lập | Hợp nhất Card tiêu đề lớn đầu trang và thanh tab thành **1 thanh Tab 1 dòng + huy hiệu toàn vẹn/lưu giữ + nút `Làm mới`** | Ánh xạ mã thao tác sang tiếng Việt qua `getAuditActionLabelVi` và cất mã gốc (`LOGIN_SUCCEEDED`, `review_id`, `module_code`) vào `title` tooltip | Xóa Card tiêu đề dài đầu trang lặp lại Header và xóa mã `SCREAMING_SNAKE_CASE` phơi trực tiếp trên bảng |
| **`/ops`** | Giám sát sức khỏe thành phần, độ trễ theo nhóm nghiệp vụ, hàng đợi & tài nguyên, quét an toàn/đo tải và sổ phát hành | Hợp nhất Card tiêu đề lớn đầu trang và thanh tab thành **1 thanh Tab 1 dòng + huy hiệu sẵn sàng/độ trễ + nút `Làm mới`** | Cố định huy hiệu trạng thái (`shrink-0 whitespace-nowrap`) ở góc phải trên của 4 thẻ sức khỏe; đổi nhãn `P50`/`P95`/`P99` và `staging_isolated` sang tiếng Việt | Xóa Card tiêu đề lặp lại đầu trang và khắc phục triệt để lỗi rớt dòng huy hiệu `Ổn định` |

---

## 3. Danh sách file đã tạo / chỉnh sửa (thuộc phạm vi độc quyền của A5)

1. `apps/web/src/components/auth/login-illustration.tsx`
2. `apps/web/src/components/auth/login-view.tsx`
3. `apps/web/src/components/auth/change-password-view.tsx`
4. `apps/web/src/app/assistant/page.tsx`
5. `apps/web/src/components/assistant/assistant-helpers.ts`
6. `apps/web/src/components/assistant/assistant-view.tsx`
7. `apps/web/src/components/assistant/assistant-llmops-panels.tsx`
8. `apps/web/src/components/assistant/assistant-agent-workflows-panel.tsx`
9. `apps/web/tests/unit/assistant-helpers.test.mjs`
10. `apps/web/src/app/data-quality/page.tsx`
11. `apps/web/src/components/data-quality/data-quality-view.tsx` *(tạo trong phạm vi `components/data-quality/*` của A5 và nối từ `app/data-quality/page.tsx`, giữ nguyên file ngoài phạm vi)*
12. `apps/web/src/components/lakehouse/lakehouse-view.tsx`
13. `apps/web/src/components/lakehouse/lakehouse-lifecycle-panel.tsx`
14. `apps/web/src/components/sources/connect-helpers.ts`
15. `apps/web/src/components/sources/sources-view.tsx`
16. `apps/web/src/components/jobs/jobs-view.tsx`
17. `apps/web/src/components/knowledge/knowledge-view.tsx`
18. `apps/web/src/components/organization/organization-view.tsx`
19. `apps/web/src/components/organization/tenant-governance-panel.tsx`
20. `apps/web/src/components/organization/saas-governance-panel.tsx`
21. `apps/web/src/components/settings/settings-view.tsx`
22. `apps/web/src/components/settings/identity-security-panels.tsx`
23. `apps/web/src/components/audit/audit-helpers.ts`
24. `apps/web/src/components/audit/audit-security-view.tsx`
25. `apps/web/src/components/ops/ops-view.tsx`
26. `docs/qa/SYSTEM-REFINEMENT/SR_20261204_1750/agents/A5_REPORT.md`

---

## 4. Kết quả tự kiểm tra (Verification Evidence)

1. **Unit tests chuyên biệt của A5 + Plain-Language Guard:**
   - Lệnh chạy:
     `node --test apps/web/tests/unit/assistant-helpers.test.mjs apps/web/tests/unit/user-role-helpers.test.mjs apps/web/tests/unit/identity-helpers.test.mjs apps/web/tests/unit/tenant-helpers.test.mjs apps/web/tests/unit/saas-helpers.test.mjs apps/web/tests/unit/connect-helpers.test.mjs apps/web/tests/unit/lakehouse-lifecycle-helpers.test.mjs apps/web/tests/unit/plain-language.test.mjs`
   - Kết quả: **PASS 24/24 tests (`0 fail`)** *(riêng bộ 7 file unit test A5 theo yêu cầu: **PASS 21/21**)*.
2. **TypeScript Typecheck:**
   - Lệnh chạy: `npm --prefix apps/web run typecheck`
   - Kết quả: **PASS (`exit code 0`, 0 lỗi kiểu dữ liệu)**.
3. **ESLint trên toàn bộ 12 route & 11 thư mục component của A5:**
   - Lệnh chạy: `npx eslint src/app/{assistant,data-quality,lakehouse,sources,jobs,knowledge,organization,settings,audit,ops,login,change-password}/page.tsx src/components/{assistant,data-quality,lakehouse,sources,jobs,knowledge,organization,settings,audit,ops,auth}`
   - Kết quả: **PASS (`0 errors, 0 warnings`)**.
4. **Kiểm tra thẻ `<main>` lồng nhau trong các view con của `AppShell`:**
   - Kết quả quét: **0 kết quả (`PASS`)**.
