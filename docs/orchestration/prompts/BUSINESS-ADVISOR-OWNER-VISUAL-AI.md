# BUSINESS-ADVISOR — Cố vấn kinh doanh trực quan cho chủ doanh nghiệp và quản lý

> **LỆNH THỰC THI:** Kiểm tra năng lực hiện có, tái sử dụng và nâng cấp giao diện/phân tích/AI để chủ doanh nghiệp biết mặt hàng nào đang bán tốt hoặc chậm, tồn kho và hạn dùng ra sao, mặt hàng/danh mục nào có lãi gộp hoặc đang lỗ gộp, xu hướng từng kỳ và việc nên làm tiếp. Trực tiếp sửa code, nối dữ liệu, thao tác trình duyệt, kiểm thử và bàn giao. Không chỉ lập kế hoạch, dựng mockup hoặc thêm một hộp chat chung chung.

## 1. Mục tiêu và phạm vi người dùng đã giao

Dự án **Bán Lẻ Thông Minh**, workspace `D:\luufilecode\DoAnTotNghiep`. Mục tiêu của đợt này là giúp chủ doanh nghiệp/quản lý trả lời bằng một màn hình dễ hiểu:

1. Mặt hàng/danh mục nào bán chạy, bán chậm, đang tăng/giảm và đóng góp bao nhiêu?
2. Người mua đang chọn nhóm hàng nào, vào giai đoạn nào; các tỷ lệ đó có nghĩa gì?
3. Hàng nào sắp thiếu, tồn nhiều, sắp hết hạn hoặc đã hết hạn?
4. Mặt hàng/danh mục nào tạo lãi gộp, biên mỏng hoặc lỗ gộp trong kỳ?
5. Nên tiếp tục bán, bổ sung hàng, điều chỉnh cách bán, tạm dừng nhập hoặc xem xét ngừng kinh doanh mặt hàng nào — vì sao, dựa trên dữ liệu nào?
6. So với kỳ trước/cùng kỳ, điều gì đã thay đổi và quản lý nên kiểm tra gì trước?

**Nếu đã có logic/chức năng thì ưu tiên nâng cách hiển thị và kết nối luồng. Chỉ bổ sung phần thực sự thiếu.** Không tạo thêm một hệ thống KPI, chấm điểm, forecasting hoặc recommendation trùng với các engine hiện có. Không mở lại CRM/marketing/ERP tổng hợp đã thu gọn.

Được chủ động sửa source/config/docs cần thiết, thêm migration an toàn khi nghiệp vụ hạn dùng thực sự thiếu, dùng dữ liệu thử cô lập và thao tác browser để kiểm. Không xin lại từng component/tab/check. Không tự đặt mua hàng, thay giá, ngừng bán sản phẩm hoặc thực hiện quyết định kinh doanh trên dữ liệu thật chỉ vì AI đề xuất; các hành động vận hành phải qua luồng xác nhận/phê duyệt và quyền đang có.

## 2. Đọc hiện trạng trước khi phát triển

Đọc `AGENTS.md`, `DESIGN.md`, `docs/DESIGN_SYSTEM.md`, `docs/BRAND_GUIDELINES.md`, `docs/UNCONFIRMED_REQUIREMENTS.md` và tài liệu phạm vi mới nhất.

Kiểm source/runtime và các lần bàn giao V5 thực có, đặc biệt:

- `docs/orchestration/MASTER_PLAN_MULTI_BRANCH_PROFIT_AI_V5.md` và `docs/orchestration/handovers/V5-P1.md` đến `V5-P5.md` nếu tồn tại; kiểm cả P6/P7 hoặc đợt mới hơn nếu đã được thực hiện. Plan/handover không tự chứng minh runtime hiện tại đã đúng.
- `services/api/app/modules/products/profitability.py`, products schemas/service/repository và giao diện `/products`: tính giá bán/giá gốc, lãi gộp, biên, phân nhóm và quyền `finance:view_cost`.
- `services/api/app/modules/analytics/`, metric registry/service, báo cáo đa chi nhánh/lợi nhuận; đối chiếu Gold với số liệu vận hành và cách tính giá vốn đang có.
- `services/api/app/modules/recommendations/`, replenishment, finance, inventory/purchasing: bán chậm, tồn thấp/cao, độ phủ tồn và luồng đề xuất/phê duyệt.
- `services/api/app/modules/health/`, `apps/web/src/components/health/`: điểm sức khỏe và AI diagnosis V5; hiện có nơi tích hợp `/analytics?tab=health` cần kiểm lại.
- `services/api/app/ai/tools.py`, `verifier.py`, `report_trend_service.py`, conversational/LLMOps; `apps/web/src/components/reports/embedded-report-ai-panel.tsx`: grounded context, dẫn chứng, kiểm số, cache, hạn mức, phân tích xu hướng có sẵn.
- `/analytics`, `/decisions`, `/dashboard`, `/assistant`, `/reports`, `/products`, navigation/AppShell, BFF allowlists/types/client và các tests/callers liên quan.

Áp dụng skills phù hợp: `retail-domain-analysis`, `retail-analytics-engineering`, `retail-frontend-design`, `ui-ux-pro-max`, `retail-quality-assurance`, kỹ năng ML khi sửa forecast và `ponytail`. Dùng Graphify hiện có để tìm quan hệ trước khi sửa; đối chiếu source hiện hành vì graph có thể chưa bao gồm các thay đổi V5.

**Workspace đang có thể chứa nhiều thay đổi V5 chưa commit.** Kiểm `git status`/`git diff`, đọc phần sửa liên quan và công việc đang chạy. Không ghi đè, reset hoặc viết lại migration/contract của người khác. Nếu có agent đang làm cùng vùng, thống nhất owner; mỗi shared file/schema/migration có một người sở hữu. Chỉ chia agent theo công cụ/slot thực có, không bịa review độc lập hoặc tự mở chat khác.

Lập một ma trận ngắn cho từng yêu cầu: `REUSE_AND_POLISH` / `EXTEND_EXISTING` / `ADD_MISSING_DATA_FLOW` / `UNAVAILABLE_FROM_CURRENT_DATA`, nguồn/công thức, UI hiện có, khoảng thiếu và ca kiểm. Mở browser thật để xem và chụp baseline trước sửa, không chỉ đọc source rồi kết luận UI đã đáp ứng.

## 3. Cấu trúc giao diện: một khu vực rõ, không thêm menu tràn lan

Ưu tiên thêm **một tab cấp cao “Cố vấn kinh doanh”** trong khu vực Phân tích hiện có, ví dụ `/analytics?tab=advisor`. Xác minh cấu trúc thực tế rồi dùng key/route nhất quán. Giữ các nhóm sidebar đã thu gọn, không tự tạo nhóm thứ7 hoặc một app song song.

Không chỉ nối thêm tab vào một dải đã quá dài: điều chỉnh chỗ hiển thị, gom các công cụ phân tích chuyên sâu vào mục phụ phù hợp nếu cần, giữ deep links/quyền và tác vụ cũ. Khu vực Cố vấn có **5 tab nội dung**:

| Tab | Câu hỏi trả lời và cách trình bày |
| --- | --- |
| **Tổng quan** | Tình hình kỳ đang chọn, cơ hội/rủi ro nổi bật và 3–5 việc ưu tiên. Tái dùng sức khỏe hiện có ở dạng tóm tắt, không thêm một điểm số tổng quát mới. |
| **Sức bán & xu hướng** | Bán tốt/chậm, tăng/giảm, cơ cấu mua theo mặt hàng/danh mục/thời gian/kênh/chi nhánh hợp lệ. Biểu đồ và bảng xếp hạng có giải thích tỷ lệ. |
| **Tồn kho & hạn dùng** | Sắp thiếu, tồn cao, lô cận hạn/quá hạn, phần chưa biết hạn dùng và cách cập nhật dữ liệu. |
| **Lãi gộp** | Lãi/lỗ gộp, biên lãi, giá vốn/độ phủ theo mặt hàng và danh mục; chỉ hiển thị theo quyền. |
| **Việc nên làm** | Đề xuất có căn cứ, mức ưu tiên, điều kiện, bước tiếp theo và liên kết tới luồng thực hiện/phê duyệt sẵn có. |

Một thanh phạm vi dùng chung: kỳ, so sánh, chi nhánh, danh mục/tìm sản phẩm khi phù hợp; nút làm mới và phân tích AI chủ động. Giữ filter/active tab trong URL, back/forward/reload/deep link đúng. Không có tầng tab thứ3; mobile dùng bố cục/selector dễ chạm, không hàng dài chữ cắt mất nhãn.

Dashboard chỉ thêm/tái dùng tóm tắt nhỏ và đường “Xem Cố vấn kinh doanh” giữ scope. `/decisions`, `/products`, `/reports` và `/assistant` mở được cùng mặt hàng/căn cứ; không chép lại toàn bộ workspace vào từng trang.

Mặc định chọn khoảng dữ liệu hợp lệ gần nhất, chẳng hạn 30 ngày nếu phù hợp source; hiển thị rõ kỳ thực tế. **“30 ngày dữ liệu gần nhất” khác “30 ngày tính đến hôm nay”.** Không gọi forecast lịch sử đã qua là “7 ngày tới”, không dịch ngày hoặc sinh thêm giao dịch để màn hình trông mới.

## 4. Sức bán và xu hướng: số đúng, tỷ lệ dễ hiểu

### 4.1 Danh sách mặt hàng phải phản ánh toàn bộ phạm vi

- Có các chế độ đọc rõ: Bán tốt, Bán chậm, Đang tăng, Đang giảm; ranking theo doanh thu/sản lượng/số đơn có sản phẩm khi được hỗ trợ, không gán “tốt” chỉ vì giá bán cao.
- Mỗi dòng: sản phẩm/danh mục, doanh thu, lượng bán theo đơn vị, số đơn, biến động so kỳ, tỷ trọng tương ứng; tồn/lãi chỉ thêm khi có nguồn/quyền và cần cho quyết định. Cột phụ mở drawer, tránh bảng20 cột.
- Tổng hợp/ranking/sort/filter trên toàn tập dữ liệu thuộc quyền ở Backend, rồi phân trang. Không lấy Top5/25 của công cụ AI hoặc một trang bảng để kết luận sản phẩm ít bán nhất toàn hệ thống.
- Mặt hàng không có đơn bán phải được tìm qua catalog/tồn hợp lệ, không biến mất do inner join chỉ trên sales. Phân biệt “không phát sinh bán”, “hàng mới/chưa đủ thời gian”, “ngừng bán”, “thiếu dữ liệu” và “hết hàng nên không bán”.
- Không kết luận “ế” chỉ từ doanh thu thấp hay không bán khi không rõ lịch sử còn hàng. Nếu chỉ có tồn hiện tại, không suy rằng cả kỳ đều có hàng. Nhãn người dùng ưu tiên “Bán chậm”, “Cần theo dõi”; nêu căn cứ ngắn, phần ngưỡng ở chi tiết.
- Ngưỡng phân loại phải có định nghĩa/version rõ và tái dùng rule đang có nếu phù hợp. Khác biệt theo danh mục, số ngày quan sát, đơn vị bán và số mẫu được xử lý; không dựng ngưỡng cố định vô căn cứ để ép đủ các nhóm.

### 4.2 Tỷ lệ và so kỳ không gây hiểu nhầm

- Tỷ trọng doanh thu sản phẩm = doanh thu sản phẩm / tổng doanh thu cùng scope/kỳ; tỷ trọng danh mục tương tự. TopN + Khác đối soát tổng; tổng không dương/returns bất thường phải dùng biểu diễn phù hợp thay vì donut sai.
- Tỷ lệ đơn có sản phẩm = số đơn phân biệt chứa sản phẩm / tổng số đơn trong scope. Một đơn mua nhiều mặt hàng nên tỷ lệ các sản phẩm có thể cộng hơn100%; không ép thành cơ cấu100%.
- Sản lượng chỉ cộng/so trực tiếp khi đơn vị tương thích. Không cộng kg/lít/hộp thành một “tỷ trọng số lượng” rồi coi các nhóm tương đương; dùng doanh thu/số đơn hoặc chuẩn hóa đơn vị có căn cứ.
- Tỷ lệ tăng/giảm = (kỳ này − kỳ trước) / kỳ trước ×100 khi mẫu số hợp lệ; kỳ trước bằng0, thiếu hoặc có doanh thu âm phải có trạng thái/diễn giải đúng, không Infinity/NaN hay “tăng100%” tự chế. Biến động một tỷ lệ dùng **điểm phần trăm** khi là phép trừ trực tiếp.
- So các kỳ cùng độ dài/scope/điều kiện; kỳ chưa hoàn tất phải nhận diện, không so nửa tháng với nguyên tháng trong im lặng. Có previous period/cùng kỳ nếu nguồn hỗ trợ, ngày/tuần/tháng theo contract.
- Biểu đồ xu hướng: revenue/units/orders có đơn vị/kỳ/grain, actual/comparison/forecast khác kiểu nét và legend; ngày thiếu khác ngày bán0. Không nội suy hoặc làm mượt sinh biến động không có thật.
- Không suy tỷ lệ mua lại/chuyển đổi/chân dung khách hàng từ đơn ẩn danh hoặc thiếu lượt truy cập. Với dữ liệu hiện có, thể hiện đúng “xu hướng giao dịch/mua mặt hàng”; chỉ có phân tích khách khi có định danh/consent/quyền và thật sự thuộc scope.

Ưu tiên bar ngang Top/bottom, line so kỳ, cơ cấu danh mục rõ và bảng giá trị mở được. Heatmap theo thứ/ngày/giờ chỉ khi có timestamp/grain đủ; không tự bịa giờ từ cột chỉ có ngày. Không thêm biểu đồ chỉ để màn hình nhiều màu.

## 5. Tồn kho và hạn dùng: phải có nguồn theo lô

### 5.1 Tồn và nguy cơ thiếu/thừa

Tái dùng tồn khả dụng/sổ kho/đề xuất bổ sung đã có; ghi đúng mốc “Tồn hiện tại” hoặc snapshot thực tế, không giả tồn cuối kỳ lịch sử. Giữ reserved/in-transit/blocked/expired theo contract, tránh tính hai lần cùng một nguồn tồn.

Ngày đủ bán phải dùng nhịp bán có định nghĩa và dữ liệu hợp lệ; khi nhịp bằng0/thiếu thì không chia, không khẳng định đủ vô hạn. Ước lượng theo lịch sử không được gọi là dự báo ML. Nếu model hiện chỉ hỗ trợ tổng doanh thu, không chia tỷ trọng rồi nhận là forecast từng sản phẩm.

Đề xuất số lượng nhập chỉ khi đủ nhu cầu/horizon, lead time, tồn khả dụng, hàng đang về, quy cách/MOQ hoặc các giả định rõ ràng cần thiết. Thiếu thì đề xuất kiểm tra/cập nhật hoặc mức ưu tiên; không bịa con số đặt hàng và ngày hết hàng.

### 5.2 Kiểm tra hạn dùng hiện có; nếu thiếu thì xây phần tối thiểu thực sự dùng được

Tìm lot/batch, ngày sản xuất/hạn dùng, tồn còn lại theo lô/địa điểm và movement allocation trong schema/parser/UI. `session.expire_all()` của ORM hoặc hết hạn phiên đăng nhập **không phải tính năng hạn dùng hàng hóa**.

Nếu chưa có, mở rộng module inventory/purchasing hiện có bằng dữ liệu lô tối thiểu, không dựng phân hệ kho mới:

- Lot identity theo namespace/tenant + sản phẩm + thông tin lô hợp lệ, địa điểm/quantity tracked theo chuẩn tồn; ngày sản xuất nếu có, expiry/best-before/date semantics đúng nguồn, ngày nhận và trạng thái có truy vết. SKU không mặc nhiên chỉ có một hạn dùng.
- Có luồng nhập/cập nhật thông tin lô thực tế từ form và/hoặc CSV theo pattern hiện có, preview/validate/idempotency/audit/quyền. Kiểm quan hệ ngày, số lượng, sản phẩm/chi nhánh, trùng lô; không thêm mỗi cột UI trống mà không có cách cung cấp dữ liệu.
- Số còn lại của lô phải phản ánh nhập/xuất/điều chuyển/điều chỉnh/hoàn trả liên quan. Ưu tiên liên kết movement và tái dùng transaction hiện có; không tạo một sổ tồn độc lập lệch tổng. Lot allocation không được làm trừ tồn hoặc hạch toán giá vốn hai lần. Nếu áp dụng FEFO thì định nghĩa và kiểm rõ, không khẳng định đã biết lô xuất lịch sử khi nguồn chưa ghi.
- Dữ liệu tồn cũ không có lô/hạn dùng nằm ở phần **chưa xác định**, có đường bổ sung theo số lượng tồn được đối soát; không tự gán hạn từ tên hàng/ngày nhập hoặc tạo lô hết hạn giả. Tổng lượng gắn lô không vượt lượng có thể đối soát và không nhân đôi tồn cũ.
- Migration additive dựa trên **Alembic head thực đang có**, không mặc định0044 hoặc0047, không tạo revision trùng/branch head với công việc V5; kiểm upgrade/compatibility trên môi trường cô lập, sao lưu trước tác động DB chính. Không sửa/xóa migration đã áp dụng hoặc backfill expiry đoán mò.

Hỗ trợ phân nhóm Quá hạn / Hạn hôm nay / Trong7ngày / Trong30ngày / Chưa có hạn dùng với ngưỡng có thể cấu hình hợp lý. Quy định biên ngày, timezone cửa hàng và khoảng lọc loại trừ nhau để tổng không đếm trùng; SKU có thể có nhiều lô thuộc nhóm khác nhau nên đếm **lô, sản phẩm và số lượng** phải phân biệt.

Ngày đánh giá hạn dùng ưu tiên ngày nghiệp vụ hiện tại. Nếu đang xem dữ liệu lịch sử, chỉ đánh giá tồn theo ngày đó khi có snapshot/movements đủ; không dùng tồn hôm nay giả là tồn lịch sử. Cho người dùng thấy rõ mốc tồn/hạn khác kỳ bán, không silently đổi sang ngày cuối dữ liệu cũ để mọi thứ trông chưa hết hạn.

UI: số lô/đơn vị cần chú ý, ngày còn lại, sản phẩm, chi nhánh, tồn lô, hạn dùng, giá trị tồn nếu đủ cost/quyền, hành động mở lô/ghi nhận kiểm tra. Có tìm/lọc/sort theo độ khẩn cấp, không chỉ một badge đỏ ở tổng quan.

**Không có dữ liệu hạn dùng khác không có hàng cận hạn.** Hiển thị “Chưa có thông tin hạn dùng” kèm thao tác thật theo quyền và coverage; phần khác vẫn hoạt động. Không dừng cả đợt vì người dùng chưa có dữ liệu lô. Kiểm feature bằng fixtures QA cô lập có provenance, không nạp số giả vào dashboard canonical.

Không đề xuất bán hàng đã quá hạn hoặc đổi nhãn/hạn dùng. Với hàng quá hạn, ưu tiên công việc kiểm tra/cách ly/xử lý theo quy trình đang có; không tự xóa tồn, hủy hàng hoặc ghi chi phí chưa xác nhận. Hàng cận hạn có thể gợi ý kiểm tra phương án xử lý hợp lệ, không hứa giảm giá là chắc bán hết.

## 6. Lãi gộp và biên theo mặt hàng/danh mục

Tái sử dụng profitability/finance/metric V5 làm nguồn chung. Phân biệt rõ:

- **Biên tham chiếu theo giá hiện tại:** giá bán danh mục − giá gốc tham chiếu; không đồng nghĩa lợi nhuận đã thực hiện.
- **Lãi gộp trong kỳ:** doanh thu thuần theo contract − giá vốn gắn giao dịch/nguồn chi phí đã xác định, xử lý chiết khấu/hoàn trả nhất quán.
- **Lợi nhuận ròng:** chưa được kết luận nếu không có đủ chi phí vận hành/thuế/phân bổ; không đặt tên thẻ là “lãi ròng” để đáp ứng từ “lỗ lãi” của người dùng.

Biên lãi gộp của nhóm = **tổng lãi gộp / doanh thu tương ứng ×100**, không trung bình cộng các biên sản phẩm. Mẫu số không hợp lệ thì null/trạng thái đúng; số âm giữ đúng. So kỳ biên cần thể hiện điểm phần trăm, khác tăng trưởng giá trị tiền.

Cost NULL không biến thành0. Giữ nguồn `VERIFIED_LEDGER_WAC`/`CATALOG_REFERENCE_COST` hoặc metadata hiện có, ngày hiệu lực và coverage; không áp giá gốc danh mục hôm nay cho lịch sử rồi nhận là giá vốn xác nhận. Nhãn nghiệp vụ ngắn như “Theo giá gốc tham chiếu” hoặc “Theo giá vốn ghi nhận” giúp quyết định; mã kỹ thuật ở metadata/chi tiết quản trị.

Khi chỉ một phần giao dịch có cost: tổng GP và margin phải xác định trên tập được phủ cost tương ứng, hiển thị phần “Chưa đủ giá vốn”; không dùng lợi nhuận của một phần chia doanh thu toàn bộ mà gọi là biên đầy đủ. Không áp cost/mark-up của0đồng cho hàng chưa biết giá vốn.

UI trong tab: tổng revenue/GP/biên và độ phủ; bar có dấu lãi/lỗ theo sản phẩm/danh mục; bảng xếp hạng/biên mỏng/thiếu giá vốn; chọn một mặt hàng mở drawer xem diễn biến sức bán, giá vốn, biên và đề xuất cùng nguồn. Scatter sức bán–biên chỉ thêm nếu giúp quyết định, có nhãn/quadrant đúng và bảng thay thế; không mặc định cần cho đủ biểu đồ.

Lỗ gộp không tự chứng minh toàn bộ doanh nghiệp lỗ. Tỷ trọng lợi nhuận khi tổng GP bằng0/âm hoặc có nhiều dấu không được ép donut100%; dùng waterfall/bar hoặc bảng có dấu thích hợp. Không tiết lộ giá vốn/GP/nhãn “bán lỗ” suy ra dữ liệu cấm cho người không có quyền.

## 7. Đề xuất quyết định: cụ thể, có căn cứ, người quản lý kiểm soát

Tái dùng decision/proposal/workflow hiện có và bổ sung read model/rule còn thiếu, tránh có hai nơi tạo hành động trùng. Với mỗi mặt hàng có thể có một hành động chính và các điều kiện bổ sung:

| Hành động gợi ý | Căn cứ cần xét |
| --- | --- |
| **Tiếp tục bán / Theo dõi** | Sức bán, xu hướng, giá vốn/biên và độ phủ hợp lệ; không suy từ doanh thu cao một mình. |
| **Cân nhắc bổ sung hàng** | Bán tốt/nhu cầu phù hợp, tồn thấp, lead time/hàng đang về/lô cận hạn và hiệu quả biên đủ căn cứ. |
| **Điều chỉnh cách bán / Kiểm tra giá** | Bán chậm hoặc biên thấp, số mẫu đủ và có hàng; nhận định nguyên nhân chỉ là giả thuyết khi chưa chứng minh. |
| **Tạm dừng nhập / Giảm ưu tiên nhập** | Tồn cao, sức bán thấp/kéo dài, xu hướng và nguy cơ hạn dùng; không tự ngừng bán hàng còn tồn hợp lệ. |
| **Xem xét ngừng kinh doanh** | Tín hiệu nhiều kỳ/đủ quan sát, trạng thái sản phẩm, kinh tế mặt hàng và ràng buộc tồn; phải có căn cứ, không là nút AI tự xóa/ngừng bán. |
| **Kiểm tra lô quá hạn / Bổ sung dữ liệu** | Rủi ro hạn dùng hoặc thiếu dữ liệu quan trọng khiến chưa thể khuyến nghị an toàn. |

Không khuyên nhập thêm chỉ vì sản phẩm bán tốt khi đang còn nhiều lô cận hạn, không khuyên dừng vì không bán nếu đã hết hàng, không suy “lãi tốt” khi chỉ có giá tham chiếu thiếu coverage. Conflict giữa đề xuất tồn, biên và hạn phải được giải thích rõ, ưu tiên an toàn/điều kiện dữ liệu. Không cần ép mọi sản phẩm có khuyến nghị mạnh; “Chưa đủ căn cứ” là kết quả hợp lệ.

Mỗi đề xuất có: đối tượng, scope/kỳ, việc nên làm, lý do ngắn, các chỉ số/căn cứ được bấm xem, rule/version/as-of trong metadata, dữ liệu còn thiếu, bước tiếp theo, mức ưu tiên và trạng thái. **Ưu tiên không phải xác suất đúng**; không bịa confidence97%.

Có thể chuyển đề xuất sang công việc/phê duyệt thật theo quyền, idempotency và snapshot hiện hành; click lặp không tạo trùng, dữ liệu đổi phải refresh/revalidate. AI không tự mua, đổi giá, hủy, thanh lý, ngừng bán hoặc cập nhật DB từ câu trả lời. Mọi hành động có tác động phải rõ đối tượng, có xác nhận/cancel và dấu vết theo workflow đang có.

## 8. Vai trò AI: trợ lý chủ động theo thao tác, dựa trên số liệu kiểm được

Tầng tính số/ranking/rules chạy Backend có thể hiện tự động khi đủ dữ liệu, không cần LLM. AI giải thích/tổng hợp/câu hỏi tiếp nối theo yêu cầu người dùng; dashboard không cần chờ LLM mới có giá trị.

Tái dùng `EvidenceLedger`, tools/LLMOps/numeric verifier/cache và các diagnosis/trend capability đang có. Chỉ thêm tool/read endpoint khi nội dung mới chưa truy được từ nguồn đã chuẩn hóa. Không truyền toàn bộ database/raw orders/credentials vào prompt.

Các nút/câu hỏi ngữ cảnh thật:

- “Tóm tắt tình hình kỳ này”; “Vì sao mặt hàng này cần chú ý?”
- “Mặt hàng nào nên nhập thêm, dựa vào đâu?”; “Nhóm nào bán chậm và biên thấp?”
- “Ưu tiên xử lý lô nào?”; “So với kỳ trước, thay đổi nào đáng chú ý?”

Khi người dùng bấm, AI nhận đúng filter/tab/product/branch/date range, inventory/expiry as-of, snapshot/version, cost permission và dữ liệu đủ. Câu trả lời gồm tóm tắt2–3câu, phát hiện chính, hành động ưu tiên, căn cứ và điều kiện còn thiếu; không một bức tường chữ hay lặp toàn bộ KPI.

- Mỗi con số/so sánh trong phản hồi phải có evidence cùng phạm vi và được hậu kiểm theo khả năng thực. Chỉ numeric validity chưa đủ chứng minh quan hệ nhân quả hoặc khuyến nghị tối ưu; không tự gán tất cả `VERIFIED_GROUNDED`.
- Thiếu cost/hạn/lịch sử/scope forecast thì trả lời đúng phần biết, hỏi/đề xuất nguồn cần bổ sung, không suy số còn lại. Không gọi doanh thu là nhu cầu tiềm ẩn khi đã stockout, không giải thích nguyên nhân chắc chắn từ một tương quan.
- “Hỏi thêm” giữ hội thoại và scope rõ; đổi filter làm dấu kết quả cũ hoặc reset/invalidate đúng. Cache key gồm tenant/user hoặc quyền hiệu lực/chi nhánh/kỳ/snapshot/version lô tồn/cost visibility và rule; không tái dùng câu trả lời lộ tài chính hoặc dữ liệu cũ sau đổi tồn/hạn.
- **0 lượt LLM thụ động** khi mở trang, đổi tab, hover, polling, resize hoặc retry data. Có pending/cancel/timeout/retry hợp lý và không double-submit; cache hit không bịa một request provider mới.
- Key gộp 9router ở server, preserve gateway base URL/protocol/model alias; không đưa key lên client hoặc tắt URL/TLS/quyền để gọi được. Lỗi upstream không làm mất biểu đồ/bảng; hiện phản hồi tiếng Việt ngắn có retry đúng.
- Live test có giới hạn số lượt phù hợp; không stress trả phí. Không coi configured status hoặc offline transport test là AI live thành công.

## 9. Giao diện và quyền: đọc dễ, không rối, không rò dữ liệu

Giữ brand/tokens, Be Vietnam Pro, format VND/tabular numbers và dấu tiếng Việt. Nội dung chính là tiêu đề/câu hỏi kinh doanh, không mã kỹ thuật. Không thêm badge demo/mock hoặc panel API/model/snapshot raw cho người dùng; metadata kỹ thuật ở đúng hồ sơ quản trị. Các nhãn “chưa đủ giá vốn”, “chưa có hạn dùng” là thông tin cần thiết để quyết định, cần giữ ngắn và đúng chỗ.

Mỗi tab ưu tiên một biểu đồ chính + một bảng/list hành động rõ, vài KPI liên quan; thông tin sâu mở drawer/details. Không bốn hàng toolbar, nhiều card cùng màu/chiều cao trống hoặc bảng ngang quá nhiều cột. Tabs nạp lười và dữ liệu độc lập gọi song song hợp lý, tránh tải toàn hệ thống ở lần mở trang.

Hover/focus/selected rõ và animation nhẹ theo token; không remount chart khi hover, count-up giả hoặc replay liên tục, tôn trọng reduced motion. Chart có legend, trục/đơn vị/ticks/grain, tooltip không bị che/cắt, keyboard/touch hoặc bảng dữ liệu thay hover. Không chỉ dùng đỏ/xanh để diễn đạt tăng/giảm; tăng doanh thu và tăng hàng quá hạn có ý nghĩa khác nhau.

Kiểm1440/1280/1920, tablet768, mobile375, zoom200% thật: tab/toolbar không cắt chữ, chart đọc được, drawer không che hành động, không tràn page. Cả desktop lẫn mobile có empty/error/loading/partial/forbidden/stale đúng; null không là0. Keyboard/labels/focus trap/Escape/return focus/contrast đủ.

Backend enforce namespace/tenant/store/role, kể cả deep link/query/body giả mạo. Kiểm quyền thực tế hiện hành (có thể có `branch_manager`, `branch_staff` của V5), không chỉ4role cũ. `finance:view_cost` quyết định cost/profit và cả thông tin suy ra qua filter/sort/count/chart/AI/cache/export. User thiếu quyền không nhận hidden finance trong payload rồi chỉ CSS ẩn đi. Quyền hạn dùng, ghi lô và đề xuất/phê duyệt cũng được kiểm tại server.

Toàn chuỗi không ngầm gồm chi nhánh không được phép; scope chip/tên chi nhánh trên màn hình khớp dữ liệu. Không lấy location trong kho giả làm doanh thu chi nhánh chưa mapped. Export của khu vực mới giữ filter/kỳ/snapshot/quyền và tải được file thật qua BFF.

## 10. Kiến trúc, cleanup và bảo vệ môi trường

- Tính toán/aggregation/rule trong Python/SQL đúng module; UI chỉ hiển thị/định dạng/state. API version `/api/v1` có schema Pydantic rõ, BFF allowlist tường minh và tương thích caller/Mobile liên quan; không dựng một Backend Node mới.
- Tái sử dụng module/product/health/recommendations/analytics và tách component theo trách nhiệm. Không làm `analytics-view.tsx` hoặc `client.ts` thêm hàng nghìn dòng orchestration khó kiểm; không tạo framework widget/plugin mới để phục vụ5tab.
- Làm từng lát: kiểm hiện trạng → nối/sửa → cập nhật callers/contracts → dọn code/import/CSS/config/API helper không còn dùng → test/browser → ghi progress. Không để lại `Old`, `.bak`, commented-out blocks hoặc code song song trùng chức năng.
- Trước xóa kiểm imports/dynamic registry/routes/jobs/ORM/migrations/tests/API callers; module không visible không mặc nhiên là chết. Không xóa dữ liệu/migration/evidence lịch sử. Windows recursive delete/move phải resolve absolute path trong đúng workspace và dùng `-LiteralPath`, không wildcard rộng hoặc `git clean`.
- Không tự train lại/rebuild toàn Lakehouse trong HTTP read request. Queries/index/caching theo tải thực; không N+1 cho từng sản phẩm/lô, không dùng list TopN đã cắt để tính summary toàn tập.
- **TUYỆT ĐỐI KHÔNG STOP/KILL/RESTART/THAY CẤU HÌNH 9ROUTER `http://localhost:20128/`.** Không kill node/python theo tên hoặc process tree rộng. Local Web **`http://127.0.0.1:3000`**, API **`127.0.0.1:8000`**; xác minh đúng process trước reuse/restart cần thiết, không đổi3001/3002.
- Giữ admin/mật khẩu, DB, Bronze/Silver/Gold/model/provenance/audit/backups. Không commit/push tự động, reset hoặc ghi đè user WIP; không phát tán secrets/env/DSN. Backup/rollback đúng phạm vi trước migration/runtime update.

## 11. Kiểm thử có oracle và browser thực tế

Bổ sung regression cần thiết cho phần sửa, chạy sau lần thay đổi cuối. Tối thiểu:

1. Ranking/slow sellers đủ toàn tập; mặt hàng không bán, hàng mới, discontinued, stockout và thiếu ngày không bị phân loại sai; đơn nhiều dòng/returns/discount được xử lý theo contract.
2. Tỷ trọng đúng mẫu số, TopN+Khác reconcile; tỷ lệ đơn có sản phẩm không bị ép tổng100%; đơn vị khác nhau; so kỳ0/null/âm, partial period và points-percentage đúng.
3. Lãi gộp/biên theo giao dịch và danh mục dùng tỷ số tổng đúng, không nhầm tham chiếu/realized/net; thiếu/partial cost, zero/negative revenue, rounding Decimal và phản hồi restricted không rò cost/GP.
4. Lô hôm nay/7ngày/30ngày/quá hạn/nhiều hạn cùng SKU, chưa có expiry, timezone/range boundary; receipt/sale/transfer/adjust/return allocations reconcile và không trừ tồn/giá vốn hai lần. Sửa dữ liệu/click/import lại idempotent, permission/cross-branch bị chặn.
5. Rule conflicts: bán tốt nhưng cận hạn nhiều; không bán vì hết hàng; bán chậm nhưng biên tốt/hàng mới; thiếu forecast/leadtime/cost; không gợi ý bán lô quá hạn, không đề xuất chắc chắn ngừng bán từ một kỳ đơn lẻ.
6. AI evidence đúng scope/kỳ/as-of; number verification và abstain, prompt injection/data text không đổi rule hay quyền; cache invalidation sau thay tồn/hạn/quyền/filter; không tự thực hiện quyết định và không có lượt LLM thụ động.
7. Nhiều tenant/chi nhánh/role, kể cả branch roles mới; direct API/BFF/export/AI/saved view không bypass. Không tạo tài khoản/quyền/chế độ owner mới chỉ để mở được màn hình.

Dùng fixtures/DB/schema/namespace QA cô lập có expected results, không sửa canonical để có đủ “hàng lỗ/hết hạn” trên ảnh. Thiếu dữ liệu thực không chặn việc kiểm pipeline mới, nhưng phải ghi đúng phần runtime chưa có data.

Đọc scripts thực tế và chạy tại `apps/web`:

```powershell
npm.cmd run test:unit
npm.cmd run lint
npm.cmd run typecheck
npm.cmd run build
```

Backend pytest cho schema/metrics/lot/rules/AI/quyền thay đổi, full gate theo quy định dự án. Migration kiểm trên DB test trước; không để fixture chạm DB canonical. Build dùng output cô lập theo `NEXT_DIST_DIR` đã kiểm, không xóa `.next` đang phục vụ3000 hoặc nhiều agent ghi cùng generated types. Không skip/hạ chuẩn/xóa test bảo vệ nghiệp vụ để có PASS.

Browser trên bản source/artifact cuối: vào Cố vấn từ dashboard/analytics; mở từng tab và drawer, filter/so kỳ/sort/pagination, click chart, xem evidence, cập nhật lô thử, tạo/hủy đề xuất QA đúng flow, xuất và đọc file thật, back/reload/đổi user. Thử lỗi nguồn riêng, AI timeout/retry và response cũ sau đổi filter; fault injection ở test/browser, không tắt gateway/API canonical.

Chụp **trước–sau** cùng scope/role/viewport khi có thể, mở đọc trực tiếp toàn bộ trạng thái chính: desktop/mobile, tooltip/table/drawer/tab, null/empty/error/partial. Ghi console/page/network lỗi ngoài ý muốn và kiểm tính dễ hiểu của nhãn/mẫu số, không chỉ0px overflow.

AI live: từ UI hỏi “Mặt hàng nào cần ưu tiên xử lý và vì sao?”, tiếp câu về một mặt hàng/biên/tồn hoặc hạn; đối chiếu số với oracle/evidence, giữ phạm vi và quyền. Kiểm0lượt trả phí khi chỉ mở/đổi tab. Không nhận live PASS từ offline tests hoặc lời agent khác.

## 12. Mốc thực hiện, đầu ra và bàn giao

Thực hiện liên tục, cập nhật tiến độ khi xong lát/đổi hướng và khoảng tối đa60giây khi đang làm. Báo rõ đã reuse/giao diện hóa gì, phải bổ sung nguồn nào, phần vừa test và việc tiếp. Không yêu cầu người dùng gửi prompt kế tiếp để chuyển mốc.

| Mốc | Kết quả |
| --- | --- |
| M0 | Baseline, source/WIP/runtime, ma trận reuse/gap và định nghĩa metric/as-of/quyền; chọn entry point5tab gọn. |
| M1 | Workspace/tab/filters và sức bán/xu hướng hoạt động với nguồn hiện có; dọn và test lát đầu. |
| M2 | Lãi gộp và tồn/hạn dùng, data entry/lot reconciliation nếu thiếu; migration và coverage trung thực. |
| M3 | Hành động có căn cứ + AI giải thích/câu tiếp nối, cache/permission/verification tích hợp. |
| M4 | Oracle/pytest/web gate/browser/visual before–after, sửa–retest và cleanup cuối. |
| M5 | Bàn giao tính năng trên3000, hồ sơ và AI live; cập nhật deployment hiện có nếu đã được phép/cấu hình trong phiên. |

Không tự tạo cloud target/tunnel mới hoặc dùng URL cũ đã hết hạn. Nếu cập nhật deployment được phép, chốt source/artifact identity và backup/rollback, kiểm tại URL cuối login/workspace/filter/finance permissions/export/AI; không gọi build thành deploy. Runtime API từ container/remote phải có đường gateway hợp lệ, không sửa/dừng9router hay lộ key. Đích ngoài thiếu thông tin thì hoàn thành code/tests/artifact và nêu đúng input còn thiếu, không bịa URL/PASS.

Lưu run gọn, không ghi đè QA cũ:

```text
docs/qa/BUSINESS-ADVISOR/<run_id>/
  PLAN_AND_CAPABILITY_MATRIX.md
  METRIC_AND_DECISION_CONTRACTS.md
  UI_BEFORE_AFTER.md
  TEST_RESULTS.json
  FINAL_REPORT.md
  screenshots/
```

Ghi definitions/denominators/threshold version/as-of/coverage/permissions trong hồ sơ kỹ thuật. Cập nhật `docs/UNCONFIRMED_REQUIREMENTS.md` cho giả định mới, Data Dictionary/Architecture/Decisions khi thật sự thay đổi, `docs/PROJECT_STATUS.md`, `docs/orchestration/TASK_BOARD.md`, `docs/orchestration/PROGRESS_SUMMARY.md` bằng kết quả thực. Không rewrite báo cáo lịch sử hoặc tự gán USER_APPROVED.

Chỉ chốt khi5tab trả lời được các câu hỏi ở mục1, reuse đúng năng lực hiện có, dữ liệu thiếu có đường bổ sung thật, charts/bảng/hành động rõ và không rối, số liệu/quyền/AI được kiểm. Phần hạn dùng chưa có dữ liệu canonical vẫn phải nói đúng giới hạn; không coi ô trống hay nhãn0 là feature hoàn thành.

Trả lời cuối ngắn: chức năng đã có và được cải thiện; phần mới đã bổ sung; vị trí mở; ảnh/report; lệnh và kết quả test sau sửa; AI/deploy status thật; dữ liệu cần nhập thêm và giới hạn quan trọng. **Bắt đầu M0 ngay và tự tiến hành tới M5 trong quyền/công cụ thực có.**
