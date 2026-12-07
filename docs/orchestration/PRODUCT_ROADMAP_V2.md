# Lộ trình bổ sung tính năng Retail Decision AI — phiên bản 2

> **Đã có bản kế hoạch mới hơn — 2026-11-24:** Sau khi người dùng gửi bản đồ chức năng toàn diện, [audit v3](FEATURE_AUDIT_V3.md) và [kế hoạch v3](PRODUCT_PLAN_V3.md) là ưu tiên hiện hành. Giữ bản v2 để tra các đề xuất kho/mua/bán; không tự hiểu STOCK-28 là bước tiếp theo đã chốt. Các tính năng ở v2 chưa được triển khai bởi việc viết kế hoạch.

> Ngày: **2026-11-24**, Asia/Saigon. Trạng thái: **PROPOSED_NOT_IMPLEMENTED**.
> Yêu cầu hiện tại: tiếp tục phát triển hệ thống với nhiều tính năng có ích; chưa chốt kết thúc sản phẩm để chuyển sang báo cáo bảo vệ.
> Đây là kế hoạch, không phải danh sách chức năng đã làm. Chỉ mục tiêu tiếp tục phát triển được người dùng xác nhận; phạm vi chi tiết và chính sách nghiệp vụ bên dưới là đề xuất.

## 1. Điều chỉnh mục tiêu

RELEASE-26 đã đóng gói và kiểm chứng một phiên bản của hệ thống, không có nghĩa hệ thống đã đáp ứng toàn bộ mong muốn của người dùng. THESIS-27 mới có prompt, chưa thực thi; không còn là bước ưu tiên hiện tại. Giữ nguyên các ZIP/evidence RELEASE-26 để đối chiếu phiên bản, không ghi đè khi phát triển tiếp.

Hướng đề xuất: phát triển nền tảng **phân tích và hỗ trợ ra quyết định bán lẻ có các luồng vận hành cần thiết để tạo dữ liệu nhất quán**. Bổ sung nghiệp vụ, AI và giao diện trong cùng các đợt, không làm màn hình rỗng rồi chờ nối dữ liệu ở một đợt không xác định. Chưa mặc định mở rộng thành hệ thống kế toán, sàn thương mại điện tử hoặc POS thanh toán đa nhà cung cấp.

## 2. Hiện trạng đối chiếu source

Lượt lập kế hoạch chỉ đọc source/docs và tra graph cũ; không chạy lại ứng dụng, DB hoặc test. Trạng thái vận hành trước đây lấy từ handover RELEASE-26/QA-25, không phải kiểm chứng runtime mới.

| Phân hệ | Đã có trong source/evidence | Phần cần bổ sung hoặc kiểm tra trước khi mở rộng |
|---|---|---|
| Đăng nhập/quản trị | Auth thật, RBAC 4 vai trò, tài khoản và phiên đăng nhập | Quyền theo cửa hàng, nhật ký nghiệp vụ tập trung và luồng công việc nhiều người |
| Bán hàng | Nhập CSV hai bước, chống trùng/xung đột, đơn và chi tiết bất biến, worker publish | Tạo đơn vận hành, cửa hàng gắn định danh, xuất kho, hoàn/trả, giảm giá và thanh toán thủ công |
| Danh mục/tồn kho | CRUD/import sản phẩm, giá bán/giá vốn hiện tại, tồn tổng, snapshot theo địa điểm, điều chỉnh và lịch sử | Danh mục địa điểm chuẩn; sổ biến động thống nhất theo địa điểm; chuyển kho/kiểm kê/nhận hàng; lịch sử giá vốn |
| Phân tích/báo cáo | Doanh thu, số đơn, sản lượng; bốn báo cáo CSV/in PDF | Doanh thu thuần, giá vốn/lợi nhuận gộp đúng thời điểm, so sánh cửa hàng, ABC/XYZ, mục tiêu và bộ lọc lưu |
| ML | Dự báo tổng doanh thu H=7, baseline, validation/calibration/test, checksum và source guard | Dự báo số lượng theo nhóm/SKU đủ dữ liệu, nhiều kỳ đánh giá, vòng đời và theo dõi sai số |
| LLM | Giải thích ngữ cảnh tổng hợp từ analytics/decisions/reports | Hội thoại có lịch sử/quyền, truy vấn có cấu trúc, nguồn căn cứ và tác vụ nháp được duyệt |
| Hỗ trợ quyết định | Cảnh báo thống kê/tồn, tốc độ bán, “Đã xem” và ghi chú | Đề xuất bổ sung hàng có tham số, xử lý công việc, người phụ trách và theo dõi kết quả |

Căn cứ chính:

- [Models Products/Inventory](../../services/api/app/modules/products/models.py), [service](../../services/api/app/modules/products/service.py), [router](../../services/api/app/modules/products/router.py).
- [Models Sales](../../services/api/app/modules/sales/models.py), [service](../../services/api/app/modules/sales/service.py), [router](../../services/api/app/modules/sales/router.py).
- [DecisionAlertReview](../../services/api/app/modules/recommendations/models.py), [schemas AI](../../services/api/app/ai/schemas.py), [schemas ML](../../services/api/app/ml/schemas.py).
- [ReportType hiện tại](../../services/api/app/modules/analytics/reports_schemas.py), [giả định nghiệp vụ](../UNCONFIRMED_REQUIREMENTS.md), [handover RELEASE-26](handovers/RELEASE-26.md).

**Điểm phải kiểm tra trước:** `InventoryItem` đang lưu tồn tổng, `InventoryLocationStock` lưu snapshot theo địa điểm; `adjust_inventory` và import snapshot là các đường ghi khác nhau. Cần kiểm tra tính nhất quán bằng test và truy vấn trước khi kết luận có lỗi. Không suy rằng đã có sổ kho giao dịch thống nhất chỉ vì đã có bảng lịch sử điều chỉnh.

## 3. Thứ tự phát triển: 12 chặng

### Đợt A — Hoàn chỉnh vòng nghiệp vụ cốt lõi

### STOCK-28 — Địa điểm và sổ kho thống nhất (ưu tiên 1)

**Mục đích:** biết hàng nằm ở đâu, tăng/giảm vì chứng từ nào và tránh hai số tồn khác nhau giữa các màn hình.

Tính năng:

1. Danh mục cửa hàng/kho: mã ổn định, tên, loại, trạng thái, địa điểm mặc định theo quyền.
2. Sổ kho theo sản phẩm–địa điểm: tồn đầu, phát sinh tăng/giảm, tồn cuối, liên kết chứng từ, người và thời điểm xác nhận.
3. Điều chỉnh/kiểm kê có lý do, phiên bản kiểm tra xung đột, chống xác nhận lặp; ghi sai được xử lý bằng bút toán đảo có liên kết, không xóa lịch sử.
4. Màn hình Kho: số tồn từng nơi, tìm/lọc, lịch sử và đối chiếu tổng–chi tiết; thống nhất nguồn đọc ở Products/Reports/Decisions.
5. Phiếu chuyển kho: nơi gửi/nơi nhận, xác nhận xuất và nhận, số lượng thiếu/hỏng cùng lý do; hàng đang chuyển được theo dõi riêng, chưa cộng vào tồn khả dụng ở nơi nhận. Có lịch sử và chống xác nhận hai lần ở cả hai đầu.

**Điều kiện:** xác định mốc chốt tồn mở sổ và mapping địa điểm; dữ liệu chưa xác định địa điểm không được phân bổ đoán. Đề xuất không cho âm tồn; chính sách này là giả định cần ghi rõ.

**Nghiệm thu:** tồn cuối = tồn đầu + tổng phát sinh đã ghi sổ; tồn tổng tại các địa điểm bằng tổng tồn chi tiết, hàng đang chuyển có chỉ tiêu riêng; chuyển kho không làm tăng tổng hàng sở hữu và không làm hàng đang chuyển khả dụng cho bán; hai xác nhận đồng thời không làm mất cập nhật; lặp request không cộng/trừ hai lần; giữ nguyên snapshot/history trước mốc mở sổ. Báo cáo lịch sử ghi phạm vi có sổ, không tạo ngược 730 ngày từ một snapshot.

### PURCHASE-29 — Nhà cung cấp, đặt hàng và nhận hàng (ưu tiên 2)

1. Hồ sơ nhà cung cấp và sản phẩm cung ứng: giá chào, đơn vị mua, thời gian giao, lượng tối thiểu/bội số đặt hàng khi có thông tin.
2. Đơn mua nháp → gửi duyệt → duyệt/từ chối → đóng/hủy; quyền và lý do cho từng chuyển trạng thái.
3. Phiếu nhận hàng nhiều lần cho một đơn mua; số lượng thiếu/hỏng, đơn giá thực nhận, trạng thái còn chờ.
4. Tổng hợp hàng đang đặt, lịch sử nhận, hiệu suất giao và trả hàng nhà cung cấp có chứng từ liên kết.

**Phụ thuộc:** STOCK-28. **Nghiệm thu:** đơn được duyệt chưa tăng tồn; chỉ xác nhận nhận hàng mới ghi sổ; không nhận lặp/vượt chính sách; hủy phần chưa nhận không xóa phần đã nhận. Không tự coi một đơn mua là hóa đơn đã thanh toán.

### SALES-30 — Tạo và xử lý đơn bán vận hành (ưu tiên 3)

1. Tạo đơn bán tại cửa hàng: chọn hàng, số lượng, đơn giá, dự thảo → xác nhận/hủy, tìm bằng mã hàng; barcode là tùy chọn sau khi có dữ liệu mã đúng.
2. Trạng thái thanh toán thủ công và phương thức thu tiền; quy tắc giảm giá/thuế/tiền làm tròn được khai báo rõ, không tích hợp cổng thanh toán giả.
3. Xác nhận đơn mới và xuất kho tương ứng trong giao dịch an toàn; kiểm thiếu hàng/concurrency và không trừ tồn khi mới lưu nháp.
4. Phiếu bán/in chứng từ, tra cứu đơn và bộ lọc cửa hàng/kênh; đơn và giá đã xác nhận giữ lịch sử.

**Phụ thuộc:** STOCK-28; cần chốt hợp đồng số tiền trước khi code. **Nghiệm thu:** xác nhận lặp không xuất kho hai lần; rollback không để đơn/tồn lệch; nhập lại CSV lịch sử không tự trừ tồn đã chốt. Phân biệt rõ nhập lịch sử với giao dịch vận hành sau mốc mở sổ; không gán `channel` thành cửa hàng nếu chưa có mapping xác nhận.

### FINANCE-31 — Hoàn/trả và lợi nhuận gộp có căn cứ (ưu tiên 4)

1. Trả một phần/toàn đơn theo dòng bán gốc, số lượng còn được trả và lịch sử hoàn tiền thủ công.
2. Phân loại hàng trả: bán lại được thì nhập kho, hỏng thì tách trạng thái/luồng xử lý; không mặc định tất cả hàng trả thành hàng sẵn bán.
3. Giá vốn bình quân gia quyền liên hoàn cho nghiệp vụ mới là phương án đề xuất; lưu giá vốn tại thời điểm xuất kho và đảo đúng giá vốn gốc khi trả hàng. Giá vốn mở sổ thiếu thì để chưa xác định.
4. Báo cáo doanh thu thuần, giá vốn, lợi nhuận gộp và biên lợi nhuận, kèm tỷ lệ doanh thu có đủ giá vốn.

**Phụ thuộc:** STOCK-28/PURCHASE-29/SALES-30. **Nghiệm thu:** không trả vượt số đã bán sau trừ các lần trả trước; giá vốn hiện tại không viết lại lợi nhuận quá khứ; hàng thiếu giá vốn không tính giá vốn bằng 0. “Lợi nhuận gộp” chưa phải lợi nhuận ròng hoặc báo cáo kế toán đã được chứng nhận.

### Đợt B — Tăng chiều sâu phân tích và AI

### ANALYTICS-32 — Trung tâm phân tích quản trị

1. So kỳ ngày/tuần/tháng với phạm vi ngày tương đương, drill-down doanh thu → đơn → sản phẩm, so cửa hàng/kênh khi có định danh hợp lệ.
2. Bảng sản phẩm/doanh mục theo doanh thu, sản lượng, lợi nhuận; ABC theo tiêu chí công khai và XYZ theo biến động có ngưỡng cấu hình.
3. Phân tích vòng quay, giá trị tồn, tồn chậm và tỷ lệ hết hàng trong giai đoạn có lịch sử tồn đủ; không suy ngược thiếu hàng từ ngày không bán.
4. Mục tiêu kinh doanh theo kỳ/cửa hàng, tiến độ đạt mục tiêu, bộ lọc và báo cáo cá nhân lưu được.
5. Dashboard cá nhân chọn/sắp xếp các khối số liệu có sẵn, lưu bố cục và mở chi tiết từ từng khối; không tạo số liệu mới chỉ để lấp một widget chưa có nguồn.

**Phụ thuộc:** thông tin đã có có thể làm sớm sau STOCK-28; phần lợi nhuận/giá trị tồn sau FINANCE-31. **Nghiệm thu:** mọi drill-down đối chiếu đúng tổng, không đếm đơn lặp; kỳ thiếu ngày và dữ liệu không đủ có chính sách rõ; phân nhóm ABC/XYZ là phân tích thống kê, không tự gọi AI.

### FORECAST-33 — Dự báo số lượng và quản lý chất lượng mô hình

1. Bổ sung target số lượng bán theo danh mục trước; SKU/địa điểm chỉ mở cho chuỗi có đủ dữ liệu và mapping.
2. H=7 trước, H=14 sau khi có protocol riêng và đủ tập train/validation/calibration/test; fallback baseline được hiển thị đúng năng lực.
3. Backtest nhiều cửa sổ thời gian, sai số theo horizon/nhóm hàng, khoảng dự báo và so sánh công bằng với baseline.
4. Lịch sử phiên bản, xem dự báo–thực tế, theo dõi sai số sau phát hành; train nền và duyệt phiên bản trước chuyển pointer.

**Phụ thuộc:** nguồn bán theo địa điểm/ngày có chất lượng; không nhất thiết chờ tất cả chức năng lợi nhuận. **Nghiệm thu:** chống leakage và chọn trên Validation; không hứa model mới luôn tốt hơn; phân biệt không bán/thiếu dữ liệu/ngừng bán/hết hàng. Số lượng bán quan sát chưa tự đồng nghĩa nhu cầu không bị giới hạn bởi tồn kho.

### REPLENISH-34 — Gợi ý bổ sung hàng và phê duyệt

1. Cấu hình lead time, tồn an toàn, chu kỳ xem xét, MOQ/bội số mua theo nhà cung cấp/sản phẩm/địa điểm.
2. Tính vị thế tồn từ tồn khả dụng, hàng về đã cam kết và đơn đang giữ hàng nếu có nghiệp vụ đó; kết hợp nhu cầu dự báo đủ điều kiện.
3. Bảng gợi ý ưu tiên, lượng đề nghị và lý do bằng số; cho người quản lý điều chỉnh, duyệt/từ chối và lưu phiên bản căn cứ.
4. Tạo đơn mua nháp từ gợi ý đã duyệt; theo dõi việc xử lý và đối chiếu sau khi có dữ liệu mới.

**Phụ thuộc:** STOCK-28/PURCHASE-29/FORECAST-33. **Nghiệm thu:** thiếu tham số thì chưa đưa lượng mua; không đặt hàng tự động; người dùng bấm lại không tạo hai đơn; tổng mua tôn trọng đơn đang mở và ràng buộc. Công thức phải đặc tả đơn vị, phạm vi ngày, làm tròn/bội số và dữ liệu thiếu trước khi code; không sử dụng dự báo doanh thu tổng thể để đoán số lượng SKU.

### ASSISTANT-35 — Trợ lý phân tích có hội thoại và dẫn chứng

1. Lịch sử hội thoại theo người dùng, đặt tên/xóa, câu hỏi tiếp nối với phạm vi kỳ/cửa hàng được thể hiện rõ.
2. Nhận câu hỏi nghiệp vụ và chuyển sang truy vấn có cấu trúc từ danh sách công cụ được cho phép; tính toán bằng Python/SQL đã kiểm, LLM diễn giải kết quả.
3. Câu trả lời kèm thẻ số liệu, phạm vi, thời gian cập nhật và liên kết mở báo cáo/sản phẩm liên quan; nêu khi chưa có đủ dữ liệu.
4. Lưu phân tích hoặc tạo công việc/đơn mua nháp từ hành động có cấu trúc, chỉ thực hiện sau người dùng xem và xác nhận đúng quyền; quota/timeout và phản hồi đánh giá.

**Phụ thuộc:** dùng được sớm với báo cáo hiện tại; công cụ mua hàng/lợi nhuận chỉ bật sau module tương ứng. **Nghiệm thu:** không cho chạy SQL tùy ý từ LLM; xác minh quyền mỗi công cụ/mỗi lượt, chống prompt injection; không gửi raw giao dịch/PII/secrets; lịch sử có retention và xóa; không cam kết LLM không bao giờ sai.

### ALERTS-36 — Thông báo và xử lý công việc

1. Hộp thông báo trong ứng dụng: thấp tồn, đơn mua chậm, nguồn dữ liệu lỗi/cũ và mục tiêu trễ.
2. Ngưỡng/cấp độ/người nhận theo quyền, chống spam và gộp sự kiện trùng; chưa có mail service thì dùng in-app trước.
3. Giao người phụ trách, hạn xử lý, trạng thái mở/đang làm/hoàn thành, ghi chú và nhật ký chuyển trạng thái.
4. Phát hiện bất thường doanh thu/tồn có baseline, ngưỡng và đánh giá false positive; phân biệt thay đổi có thật với dữ liệu chưa publish.

**Phụ thuộc:** STOCK-28 và module phát sinh sự kiện. **Nghiệm thu:** không lộ dữ liệu khác cửa hàng, không gửi lặp khi retry; “đã đọc” khác “đã giải quyết”; bất thường không đồng nghĩa nguyên nhân đã xác minh. Email/SMS cần cấu hình và ủy quyền dịch vụ riêng, không tự gửi ra ngoài trong bước lập kế hoạch.

### Đợt C — Mở rộng có điều kiện

### SCENARIO-37 — Thử phương án kinh doanh

1. Workspace so phương án cơ sở với thay đổi giá bán, chi phí nhập, thời gian giao và mức tồn an toàn.
2. Tính ảnh hưởng số học tới doanh thu/biên lợi nhuận/vốn tồn trong phạm vi công thức được khai báo.
3. Tham số co giãn cầu chỉ do người dùng cung cấp hoặc có nghiên cứu riêng; phân tích độ nhạy thay vì khẳng định quan hệ nhân quả.
4. Lưu phương án, ghi chú, so sánh và xuất báo cáo; AI giải thích giả định/rủi ro bằng ngôn ngữ dễ hiểu.

**Phụ thuộc:** FINANCE-31/REPLENISH-34. **Nghiệm thu:** tách số thực tế/dự báo/kịch bản trong model dữ liệu; không viết phương án vào sổ vận hành; không gọi kịch bản tăng giá là doanh thu chắc chắn đạt được.

### CUSTOMER-38 — Khách hàng và khuyến mãi (tùy chọn)

1. Hồ sơ khách hàng tối thiểu/tùy chọn, cho phép bán ẩn danh, liên kết lịch sử bằng định danh đúng nguồn.
2. Phân nhóm RFM/mua lại và giá trị giỏ hàng khi có đủ lịch sử; chỉ dùng khách có liên kết thật trong dataset nghiên cứu tương ứng.
3. Chương trình giảm giá có phạm vi/thời gian/điều kiện, preview tác động và kiểm xung đột trước áp dụng.
4. Báo cáo trước–trong–sau khuyến mãi có giới hạn diễn giải; đo doanh thu/biên lợi nhuận và hoàn trả, không tuyên bố tác động nhân quả khi thiếu đối chứng.

**Phụ thuộc:** SALES-30/FINANCE-31 và đầu vào khách hàng/khuyến mãi có provenance. **Nghiệm thu:** không suy danh tính từ tên/tệp thiếu ID, không gửi PII sang LLM; quyền/retention/ẩn danh rõ; không tạo khách hàng giả trong nguồn cũ. Đây là nhánh bổ sung, không chặn AI/kho khi chưa có data phù hợp.

### OPS-39 — Vận hành và quản trị mở rộng

1. Quyền theo địa điểm và nhật ký nghiệp vụ tập trung: ai làm gì, đối tượng nào, trước/sau ở mức không chứa secret.
2. Trung tâm tác vụ nhập/xử lý/huấn luyện: tiến độ, checkpoint, retry có kiểm soát, lịch chạy nội bộ khi đã thiết kế đúng cơ chế.
3. Sao lưu và khôi phục có kiểm thử trên môi trường riêng, bảo đảm phiên bản DB/Gold/model phù hợp; thông tin xác thực ở cấu hình riêng, bản backup có dữ liệu xác thực phải được mã hóa và kiểm soát truy cập.
4. Trạng thái vận hành cho quản trị: dữ liệu cập nhật cuối, công việc lỗi, dung lượng, AI quota/chi phí khi nhà cung cấp trả dữ liệu đủ; hướng dẫn xử lý bằng tiếng Việt.

**Phụ thuộc:** quyền theo địa điểm nên làm trước khi mở hệ thống cho nhiều cửa hàng; còn lại triển khai theo module. **Nghiệm thu:** lọc quyền ở Backend với deny-by-default, không chỉ ẩn nút; restore thật trong môi trường thử; không ghi credential vào report/ZIP; không giả số chi phí hoặc thiết lập lịch ứng dụng bằng automation của chat.

## 4. Giao diện phải hoàn thiện cùng mỗi chặng

Không coi UI là một màn cuối sau khi code Backend xong. Mỗi chặng phải có:

- Sơ đồ hành trình và màn hình theo tác vụ: danh sách → chi tiết → tạo/chỉnh → xác nhận → xem kết quả/lịch sử.
- Giữ logo, màu, typography/tokens hiện hành; đọc `DESIGN.md`, `docs/DESIGN_SYSTEM.md`, `docs/BRAND_GUIDELINES.md` và áp dụng skill UI phù hợp trước khi sửa.
- Bảng có tìm/lọc/phân trang thật; form có validate và lỗi đặt đúng trường; trạng thái loading/empty/error/success; ngăn gửi lặp; cảnh báo khi rời bản nháp chưa lưu nếu cần.
- Tóm tắt số liệu có xu hướng và drill-down đúng ngữ cảnh; biểu đồ có trục/đơn vị/chú giải, không dùng màu làm cách phân biệt duy nhất.
- Bộ lọc kỳ/cửa hàng nhất quán, lưu vào URL khi phù hợp; breadcrumb và liên kết qua lại đơn mua–nhận hàng–sổ kho–báo cáo.
- Desktop/tablet/mobile browser, keyboard/focus-visible, thông báo dễ hiểu, kiểm ảnh thực tế trên trình duyệt sau lần sửa cuối.
- Không đưa nhãn demo/giả lập, mã lỗi thô hoặc chú thích API/model/lakehouse lên UI. Copy nghiệp vụ trung tính; provenance vẫn chính xác trong API/manifest/context AI/tài liệu.

## 5. Dữ liệu, kiến trúc và migration

- Giữ FastAPI Modular Monolith và `/api/v1`, Next.js `apps/web`, Python Backend `services/api`. Chỉ thêm module khi chặng đó thực hiện; không tạo sẵn 12 thư mục rỗng hoặc chuyển sang microservices.
- Mọi schema/API mới phải độc lập giao diện Web, có contract Pydantic để tái sử dụng cho Mobile sau này. Mobile hiện chỉ là hướng tương lai, chưa triển khai.
- Dữ liệu mới cho nhà cung cấp/đơn mua/sổ kho/trả hàng/khách hàng phải có generator và expected results riêng, khóa ngoại hợp lệ, thời gian/đơn vị/tiền tệ nhất quán; nguồn giữ `DEMO_SYNTHETIC_DATA`. Không yêu cầu sinh viên có dữ liệu doanh nghiệp mới cho phép tiếp tục.
- Giữ snapshot `student_retail_v2_1` làm mốc lịch sử. Không sửa lại 730 ngày cũ để tạo cảm giác các nghiệp vụ mới đã xảy ra thật. Dùng namespace/bộ dữ liệu nghiên cứu tiếp theo hoặc mốc cutover được ghi rõ.
- Phiếu đã ghi sổ không sửa/xóa trực tiếp. Cần idempotency, transaction và kiểm xung đột phiên bản/row lock cho luồng tiền/tồn; dùng worker hiện có cho công việc nặng, không train/publish batch nặng trong HTTP request.
- Chính sách giảm giá/thuế/làm tròn, cách giá vốn, mở sổ, hàng giữ chỗ và hạn mức quyền phải đặc tả trước chặng liên quan. Dùng giả định rõ ràng để phát triển, không tự nhận là quy định đã được doanh nghiệp phê duyệt.
- Khi mở rộng Gold/KPI phải version schema và kiểm caller/UI/ML; công thức cũ không bị đổi lặng lẽ. Dự báo snapshot cũ tiếp tục fail-closed khi nguồn không khớp.

## 6. Phụ thuộc và cách chia việc

```mermaid
flowchart TD
  S[STOCK-28: sổ kho theo địa điểm] --> P[PURCHASE-29: mua và nhận hàng]
  S --> O[SALES-30: đơn bán vận hành]
  P --> F[FINANCE-31: hoàn trả và giá vốn]
  O --> F
  F --> A[ANALYTICS-32: lợi nhuận và tồn]
  O --> M[FORECAST-33: số lượng theo nhóm đủ dữ liệu]
  P --> R[REPLENISH-34: gợi ý bổ sung]
  M --> R
  A --> C[ASSISTANT-35: công cụ phân tích sâu]
  R --> C
  S --> N[ALERTS-36: thông báo và công việc]
  R --> W[SCENARIO-37: so phương án]
  F --> W
  O --> K[CUSTOMER-38: khách hàng và khuyến mãi tùy chọn]
  F --> K
  S --> X[OPS-39: quản trị và vận hành theo module]
```

Đây là quan hệ phụ thuộc, không cam kết mọi chặng phải chờ số thứ tự trước hoàn tất: Analytics doanh thu hiện có và Assistant có thể nâng sớm, nhưng chưa dùng dữ liệu/lợi nhuận/mua hàng chưa tồn tại. Thời gian chưa ước tính ngày cố định vì còn phụ thuộc phạm vi chính sách và kết quả mỗi chặng.

Một agent chịu trách nhiệm một chặng tích hợp; nếu chia hai agent thì sau khi chốt contract mới tách Backend và Frontend theo file ownership. Migrations, imports, shared schema, model pointer và tài liệu trạng thái chỉ có một người ghi tại một thời điểm. Mỗi chặng xuất một prompt triển khai rõ ràng, không giao cả 12 chặng trong một prompt khổng lồ.

## 7. Tiêu chí hoàn thành mỗi chặng

Mỗi prompt tiếp theo dùng M0–M6:

| Mốc | Kết quả phải có |
|---|---|
| M0 | Đọc source/evidence, kiểm git, baseline/snapshot và phạm vi; ghi rủi ro và bảo vệ dữ liệu |
| M1 | Chốt policy, schema, API contract, quyền và UI flow; ghi giả định nghiệp vụ |
| M2 | Migrations/Backend/service/transaction/idempotency và pytest nghiệp vụ thật |
| M3 | Frontend hoàn chỉnh nối dữ liệu thật, không nút/bộ lọc giả; mọi trạng thái dữ liệu |
| M4 | Tích hợp Analytics/AI phù hợp phạm vi và kiểm dữ liệu/provenance; chưa đủ điều kiện thì nói rõ |
| M5 | Pytest cần thiết, lint/typecheck/build và browser desktop/tablet/mobile; kiểm concurrency/rollback nếu chạm tiền/tồn |
| M6 | Handover/results, ảnh, lệnh và test thật sau sửa cuối, tài liệu trạng thái; không tự gán USER_APPROVED |

Không báo PASS từ một handover cũ; không xóa/skip test để đạt gate. Duy trì Web `http://127.0.0.1:3000`, API nội bộ `127.0.0.1:8000`; không reset admin hoặc cấu hình secret, không push/deploy mặc định.

## 8. Hành động kế tiếp

**Bắt đầu bằng STOCK-28.** Phạm vi bàn giao đầu tiên là danh mục địa điểm + sổ kho theo địa điểm + điều chỉnh/kiểm kê + màn hình Kho đối chiếu được với Products/Reports/Decisions. Khi có đặc tả mở sổ và migration an toàn mới code, không trừ tồn từ Sales lịch sử để lấp khoảng trống.

Sau STOCK-28, triển khai PURCHASE-29 rồi SALES-30/FINANCE-31. Bốn chặng này tạo vòng nghiệp vụ đủ căn cứ để các chặng AI đưa ra khuyến nghị hữu ích. Báo cáo đồ án/slide trở lại ưu tiên khi người dùng muốn chuẩn bị bảo vệ, không được dùng trạng thái đóng gói RELEASE-26 làm kết luận sản phẩm đã hoàn thành.

## 9. Nhật ký lượt lập kế hoạch

Tệp tạo/sửa trong lượt này:

- `D:/luufilecode/DoAnTotNghiep/docs/orchestration/PRODUCT_ROADMAP_V2.md`: kế hoạch mới.
- `D:/luufilecode/DoAnTotNghiep/docs/PROJECT_STATUS.md`: ghi ưu tiên tiếp tục phát triển.
- `D:/luufilecode/DoAnTotNghiep/docs/orchestration/TASK_BOARD.md`: cập nhật bước đề xuất STOCK-28.
- `D:/luufilecode/DoAnTotNghiep/docs/orchestration/PROGRESS_SUMMARY.md`: phân biệt kế hoạch với triển khai.
- `D:/luufilecode/DoAnTotNghiep/docs/orchestration/ROADMAP.md`: dẫn tới lộ trình v2, giữ audit cũ làm lịch sử.
- `D:/luufilecode/DoAnTotNghiep/docs/orchestration/prompts/THESIS-27-report-and-defense-materials.md`: ghi chưa thực thi và không còn là bước ưu tiên hiện tại.
- `D:/luufilecode/DoAnTotNghiep/docs/UNCONFIRMED_REQUIREMENTS.md`: ghi các chính sách còn phải đặc tả trước khi code.

Lệnh kiểm tra đã dùng: `git status --short`, `git diff --stat`, `Get-Content`, `rg`/`rg --files`, `graphify query 'sales products inventory forecasting recommendations authentication reports' --budget 1000`; graph cũ chỉ có 325 nodes nên đã đối chiếu source hiện tại. Kiểm tra tài liệu bằng PowerShell đếm 12 đề mục chặng và `Test-Path` các liên kết tương đối: không có liên kết thiếu. Cơ chế tạo subagent trả lỗi model nên lượt rà soát thực hiện trực tiếp, không có kết quả review độc lập của agent thứ hai.

Không chạy pytest/lint/typecheck/build/browser hoặc DB/runtime trong lượt lập kế hoạch. Không có blocker cho việc lập kế hoạch; trước triển khai STOCK-28 còn phải đặc tả mốc mở sổ, quy tắc chuyển/kiểm kê và chính sách dữ liệu cũ. Chưa thay mã ứng dụng, dữ liệu, credential hoặc bản phát hành.
