# DATA-GEN-22 — Một prompt tạo dữ liệu bán lẻ cho đồ án sinh viên

Sao chép toàn bộ nội dung trong khối dưới đây sang ChatGPT có công cụ chạy Python và tạo tệp. Đây là brief tạo dữ liệu mới, chưa phải bộ dữ liệu đã được tạo/kiểm chứng. Bộ cũ `retail_synthetic_test_pack` vẫn dùng để regression; không xóa hoặc nhập trộn hai bộ.

```text
Bạn là chuyên gia mô phỏng dữ liệu bán lẻ, kỹ sư dữ liệu và người kiểm định dữ liệu nghiên cứu. Tôi là sinh viên làm đồ án Retail Decision AI, chưa có dữ liệu của doanh nghiệp. Hãy dùng Python để TẠO VÀ KIỂM TRA bộ dữ liệu tổng hợp có quan hệ nghiệp vụ hợp lý, dùng được cho website và nghiên cứu dự báo doanh thu 7 ngày.

Tôi cần các tệp CSV, script tái tạo, hồ sơ nguồn gốc, báo cáo kiểm tra và một ZIP tải xuống. Không chỉ trả lời bằng kế hoạch hay vài dòng dữ liệu minh họa. Không truy cập cơ sở dữ liệu hoặc chỉnh website của tôi.

A. NGUYÊN TẮC VÀ PHẠM VI

1. Mọi tệp và mọi chỉ số của bộ này thuộc DEMO_SYNTHETIC_DATA. Dữ liệu sát nghiệp vụ vẫn là dữ liệu tổng hợp, không được gọi là dữ liệu doanh nghiệp thật, REAL_DATA hoặc nguồn đã được doanh nghiệp xác nhận. Không làm giả tên đơn vị cung cấp/chứng nhận.
2. Không dùng thông tin khách hàng, số điện thoại, email, địa chỉ cá nhân, mật khẩu, token hoặc API key. Sản phẩm dùng tên tiếng Việt mô tả thông dụng, không cần thương hiệu thật.
3. Đây là giả định phục vụ đồ án. Những tham số quy mô, mùa vụ, khuyến mãi, giá vốn, lead time, mức tồn đều phải được ghi vào business_assumptions.md; không khẳng định là thống kê thị trường Việt Nam đã được khảo sát.
4. Không điều chỉnh dữ liệu/seed sau khi xem sai số mô hình để làm đẹp kết quả; không cam kết accuracy hay cố làm ML thắng baseline. Không tạo số liệu doanh thu từ kết quả dự báo.
5. Không tuyên bố bao phủ mọi tình huống có thể xảy ra. Liệt kê rõ những nhóm đã tạo, giới hạn và những nghiệp vụ website chưa hỗ trợ.

B. BỐI CẢNH VÀ QUY MÔ

- Một chuỗi cửa hàng tiện lợi nhỏ, gồm hai điểm bán và một kho trung tâm. Ba địa điểm tồn kho: Kho trung tâm, Cửa hàng An Bình, Cửa hàng Bình Minh. Các tên này là bối cảnh hư cấu, không gắn địa chỉ thật.
- 120 sản phẩm thuộc 10 nhóm: Đồ uống, Sữa và sản phẩm sữa, Bánh kẹo, Mì và thực phẩm ăn liền, Gạo và ngũ cốc đóng gói, Gia vị, Đồ hộp, Chăm sóc cá nhân, Vệ sinh gia đình, Đồ gia dụng nhỏ.
- Chỉ dùng hàng đóng gói theo đơn vị nguyên: chai, lon, hộp, gói, túi, lốc, chiếc. Ví dụ gạo là túi 1 kg/5 kg, không bán theo số kg thập phân.
- Lịch sử chính: 2024-11-24 đến hết 2026-11-23, đủ 730 ngày lịch. Ngày chốt tồn: 2026-11-23. Mốc phiên bản dữ liệu cố định: 2026-11-24; không phụ thuộc đồng hồ lúc chạy script.
- Bản chính giả định chuỗi vẫn phục vụ khách mỗi ngày, kể cả ngày giảm giờ bán; lượng giao dịch đủ dày để có giao dịch trên cả 730 ngày. Không bỏ ngày rồi ép chương trình học máy coi các ngày còn lại là liên tục. Các ca đóng cửa/khuyết ngày ở bộ kiểm thử riêng.
- Quy mô mục tiêu khoảng 35–80 đơn/ngày cho toàn chuỗi, biến động có lý do; không ép mỗi ngày cùng số đơn. Tổng số đơn cuối phải được tính từ kết quả sinh, không viết trước một con số rồi bịa doanh thu cho khớp.
- Giỏ hàng thường 1–6 sản phẩm khác nhau, đa số 2–4; số lượng từng dòng thường 1–3, đôi khi mua nhiều hơn. Không lặp một product_id trong cùng đơn.
- Ba kênh: Tại cửa hàng, Trực tuyến, Giao hàng; tỷ trọng có biến động nhẹ theo thời gian, không ngẫu nhiên độc lập hoàn toàn với hành vi mua.
- Giá thông thường khoảng 3.000–350.000 VND tùy loại/quy cách; số tiền nguyên, giá bán lẻ hợp lý, không gán cùng giá cho mọi mặt hàng.
- 12 sản phẩm được ra mắt trong 90 ngày cuối; 6 sản phẩm ngừng bán trong lịch sử. Ghi ngày ra mắt/ngừng bán, không có sales trước ngày ra mắt hoặc từ ngày ngừng bán trở đi. Sản phẩm ngừng bán có lịch sử trước đó; master cuối kỳ is_active=false.

C. CÁCH SINH NHU CẦU CÓ CẤU TRÚC

Thiết kế mô hình sinh từ cơ chế kinh doanh, không rải độc lập order_date, product_id, quantity, price bằng random uniform:

1. Sinh cường độ nhu cầu theo ngày có mức nền, xu hướng chậm, mùa vụ tuần và năm; mức ảnh hưởng khác nhau giữa các danh mục. Có nhiễu ngẫu nhiên và tự tương quan nhẹ, không tạo chuỗi hình sin hoàn hảo hoặc tăng trưởng thẳng đều.
2. Tỷ trọng sản phẩm có phần đầu tập trung và phần đuôi dài. Có hàng bán đều, bán theo mùa, bán chậm, hàng mới và hàng giảm nhu cầu. Không bắt buộc tất cả 120 sản phẩm đều bán mỗi ngày.
3. Có tăng/giảm nhu cầu quanh cuối tuần, kỳ mua sắm cuối tháng, giai đoạn lễ và các đợt khuyến mãi được định lịch trước. Các event_date là lịch mô phỏng có giải thích; không tự nhận là lịch nghỉ lễ chính thức nếu chưa tra nguồn đáng tin.
4. Tạo khoảng 8–12 đợt khuyến mãi có thời gian bắt đầu/kết thúc, sản phẩm áp dụng, mức giảm thường 5–20%, ảnh hưởng vừa phải đến nhu cầu. Giá và sản lượng liên quan với nhau; không giảm giá mà giữ một lượng bán cố định vô lý.
5. Lưu price_history và promotions để giải thích vì sao unit_price ở sales khác selling_price cuối kỳ. unit_price trong sales là số tiền thu trên một đơn vị sau giảm giá, không cộng hoặc trừ chiết khấu lần thứ hai.
6. Có giỏ hàng liên quan, ví dụ mì + đồ uống hoặc đồ vệ sinh cùng nhóm. Không ràng buộc mọi giỏ hàng giống nhau.
7. Có vài biến động bất thường có nguyên nhân được định trước: đợt giảm giờ phục vụ, chậm giao hàng, tăng mua ngắn hạn. Mức và tần suất phải được công bố, không biến phần lớn lịch sử thành các cú sốc ngẫu nhiên.
8. Sinh nhu cầu tiềm ẩn trước, sau đó giới hạn bán theo hàng thực có tại điểm đáp ứng. Không bán hàng không tồn tại. Phần nhu cầu không đáp ứng là thông tin nghiên cứu riêng; không biến thành giao dịch đã bán và không đưa vào đặc trưng mô hình như một dữ liệu thật quan sát được.
9. Toàn bộ cấu hình cơ chế sinh được chốt trước và lưu trong generation_config.json. Không thử nhiều seed rồi chọn seed làm forecast đẹp nhất. Seed mặc định 42; cho phép tái tạo bằng seed khác để kiểm tra độ nhạy sau này.

D. HỢP ĐỒNG CSV NHẬP WEBSITE — PHẢI GIỮ ĐÚNG

Website có giới hạn 2 MiB và 10.000 dòng dữ liệu cho MỖI CSV; request còn bọc dữ liệu CSV trong JSON/base64. Vì vậy các file nhập hợp lệ của bộ này phải nhỏ hơn 1 MiB và tối đa 5.000 dòng, kể cả sau khi giữ nguyên một đơn đầy đủ. Không tăng giới hạn của website để nhập một file khổng lồ.

Mọi CSV hợp lệ: UTF-8-sig, dấu phẩy, quoting theo thư viện csv, header duy nhất, không cột thừa, không NUL/ký tự điều khiển. Mỗi giá trị không chứa dấu phân cách hàng nghìn hoặc ký hiệu tiền. ID chỉ dùng chữ Latin/số/dấu gạch nối, tối đa 128 ký tự; tên sản phẩm <=255, danh mục/kênh/địa điểm <=120, đơn vị <=32.

D1. Sales: sales/sales_part_001.csv, sales_part_002.csv, ...

Header chính xác:
order_id,order_date,product_id,product_name,category,quantity,unit_price,channel,currency

- order_id mới theo dạng DA22-O-YYYYMMDD-000001; product_id theo dạng DA22-P-0001. Không dùng ID của bộ dữ liệu cũ.
- order_date ISO YYYY-MM-DD, nằm trong kỳ lịch sử đã nêu; quantity là số nguyên >0; unit_price là số nguyên >=0; currency luôn VND.
- Bản chính dùng giá dương; tệp kiểm thử riêng có giá 0 hợp lệ. Không dùng số lượng âm để biểu diễn hoàn trả trong Sales V1.
- Các dòng của một order_id phải có cùng ngày/kênh/currency, mỗi product_id chỉ một dòng, tên và danh mục liên kết đúng master/lịch sử đã khai báo.
- Sắp xếp theo ngày, mã đơn, mã sản phẩm. Chia file theo ranh giới đơn hàng, không cắt nửa đơn sang file khác; không có order_id xuất hiện ở hai phần.
- Lưu import_order.json chỉ rõ thứ tự các phần. Mỗi phần tự đủ cấu trúc, không thêm hàng tổng hay bảng chú thích vào CSV.

D2. products_master.csv

Header chính xác:
product_id,product_name,category,unit,currency,selling_price,cost_price,initial_stock,reorder_point,is_active

- Đúng 120 dòng, mã sản phẩm duy nhất, liên kết được với toàn bộ sales và inventory.
- selling_price là giá niêm yết tại ngày chốt; cost_price là giả định giá vốn hiện tại theo nhóm hàng, thường 60–90% giá bán, không bắt mọi sản phẩm cùng một tỷ lệ. Đều là VND nguyên không âm.
- initial_stock=0 trong tệp import danh mục: đây là giá trị khởi tạo kỹ thuật trước khi nạp snapshot tồn cuối kỳ, không phải khai báo rằng tồn đầu lịch sử bằng 0. Tồn đầu thực của mô phỏng được lưu riêng trong research/opening_inventory.csv.
- reorder_point là giả định ngưỡng tồn cấp toàn chuỗi được công bố; is_active dùng true/false, có đúng 6 sản phẩm false ở ngày chốt.
- Không tính lợi nhuận lịch sử bằng cách nhân giá vốn cuối kỳ với toàn bộ doanh số hai năm; không tự thêm chỉ số lợi nhuận vào dữ liệu canonical.

D3. inventory_snapshot.csv

Header chính xác:
snapshot_date,product_id,location,quantity_on_hand,reorder_level,unit,currency

- Đúng 360 dòng = 120 sản phẩm × 3 địa điểm, snapshot_date=2026-11-23.
- quantity_on_hand là số nguyên >=0; reorder_level là số nguyên >=0 theo địa điểm; đơn vị/currency khớp master, không trùng khóa ngày/sản phẩm/địa điểm.
- Ghi rõ quy ước: reorder_point toàn chuỗi = tổng reorder_level của ba địa điểm trong bộ mô phỏng này. Đây là giả định dataset, không phải quy tắc doanh nghiệp đã xác nhận.
- Tồn cuối được suy từ sổ vận động trong E, không chọn số tồn ngẫu nhiên độc lập sau khi đã sinh sales.
- Báo số trường hợp tồn bằng 0 tại một địa điểm nhưng nơi khác còn hàng, tồn toàn chuỗi bằng 0, dưới ngưỡng, bình thường và tồn cao. Có cả sản phẩm vừa bán gần đây nhưng ít tồn và hàng chậm bán còn nhiều tồn nếu cơ chế mô phỏng sinh ra.
- Có thể định trước chậm bổ sung/đơn nhập theo lô cho một số nhóm sản phẩm để tạo tình huống nghiệp vụ. Không sửa số tồn cuối bằng tay để cố làm xuất hiện cảnh báo; tình huống còn thiếu đưa vào fixtures độc lập.

E. CHỨNG MINH QUAN HỆ SALES — TỒN KHO

Tạo thư mục research/ chứa tài liệu đối chiếu, KHÔNG nhập trực tiếp vào các màn hình import hiện tại:

1. opening_inventory.csv: tồn trước ngày đầu lịch sử, theo product_id/location; ghi đúng thời điểm chốt đầu.
2. order_locations.csv: mỗi order_id ứng với đúng một địa điểm đáp ứng; đơn online có thể xuất từ kho trung tâm, đơn tại quầy từ điểm bán. Không thêm location vào CSV Sales canonical.
3. inventory_movements.csv: movement_id,movement_date,product_id,location,movement_type,quantity,reference_id,paired_movement_id. quantity là số nguyên dương; loại RECEIPT,TRANSFER_IN,TRANSFER_OUT,SALE,WRITE_OFF. Các loại giảm tồn được trừ theo loại, không dùng quantity âm.
4. price_history.csv, promotions.csv và product_lifecycle.csv có schema/data dictionary riêng, giải thích thay đổi giá, chương trình bán hàng, ra mắt/ngừng bán.
5. observation_calendar.csv: date,coverage_status,reason,source_scope; đủ 730 ngày. Bản chính COMPLETE mỗi ngày. Khuyết ngày/đóng cửa chỉ thuộc fixture/kịch bản độc lập.
6. daily_revenue_reference.csv: date,revenue,order_count,quantity_sold,coverage_status; được tính từ sales vừa tạo, dùng đối chiếu, không nhập thay cho Sales.

Tồn kho phải tuân thủ theo từng sản phẩm/địa điểm và theo thứ tự nghiệp vụ:
tồn cuối = tồn đầu + nhập + chuyển đến - bán - chuyển đi - hủy/hỏng.

Không âm tại bất kỳ bước nào. Mỗi cặp chuyển kho có cùng sản phẩm/số lượng, một nơi xuất và một nơi nhận, ghép được reference_id. Tổng chuyển nội bộ toàn chuỗi bằng 0. Tổng SALE theo order_locations bằng tổng quantity của Sales tại từng ngày/sản phẩm/địa điểm. Nếu ledger gộp nhiều sales trong ngày, quy ước gộp và thứ tự nhập/chuyển trước bán phải minh bạch.

Sản phẩm mới không bán trước ngày ra mắt; hàng ngừng bán xử lý hàng còn lại bằng bán xả/chuyển/hủy có bút toán, không cho tồn tự biến mất. Các quy tắc tiếp hàng/lead time/MOQ chỉ là giả định mô phỏng; chưa phải các trường được website hiện tại hỗ trợ nhập.

F. TỆP KIỂM THỬ TÁCH RIÊNG

Tạo qa_fixtures/ và qa_cases.json. Không trộn dòng lỗi, duplicate, conflict hoặc tình huống cực đoan vào sales/ của bản chính.

Mỗi case có case_id, filename, row_number (tính cả header), prerequisites, expected_behavior, reason. Nếu chưa chạy với source website thì không gán mã lỗi/HTTP status là đã VERIFIED; chỉ ghi hành vi kỳ vọng và runtime_verification=NOT_RUN.

Ít nhất có các nhóm sau:

- sales_duplicate.csv: sao chép nguyên vẹn 30 đơn đầy đủ từ các phần đầu, kỳ vọng bỏ qua sau khi đơn nguồn đã nhập, không tăng doanh thu.
- sales_conflict.csv: 20 đơn đã tồn tại nhưng khác số lượng/giá/ngày/kênh/tên sản phẩm hoặc thiếu/thêm dòng; metadata nội bộ mỗi đơn vẫn nhất quán khi case đang kiểm conflict với đơn gốc.
- mixed_conflict_atomic.csv: một đơn conflict và một số đơn mới hợp lệ, kỳ vọng không commit một phần khi confirm file conflict.
- zero_price_promotion.csv: quantity dương, unit_price=0, VND; hợp lệ kèm cảnh báo, dùng ID riêng chưa có trong bản chính.
- missing_required_fields, sai định dạng ngày/ngày trước 2000, quantity 0/âm/thập phân, giá âm/NaN/Infinity/phần lẻ VND, currency rỗng khi có cột, USD/EUR, ID/tên quá dài, metadata ngày/kênh/currency không nhất quán trong một đơn, lặp order_id+product_id.
- Header thiếu/trùng, delimiter sai, UTF-8 hỏng, NUL/control character, thiếu/thừa cột, chỉ header, file trắng. Các lỗi schema ở những tệp riêng, không dùng một file hỏng để tuyên bố đã kiểm mọi lỗi.
- order_status cancelled/canceled/refund/returned trong tệp riêng có schema mở rộng: Sales V1 hiện không hỗ trợ nhập, không cộng vào doanh thu chính và không biểu diễn bằng quantity âm ở tệp hợp lệ.
- inventory âm, mã sản phẩm không có trong master, trùng khóa snapshot, ngày sai, snapshot cũ hơn một snapshot đã nhập (case có prerequisites).
- Catalog thiếu giá/giá vốn dùng để quan sát cảnh báo, không tự gọi là invalid nếu website cho nullable. Sales có mã chưa có danh mục là ca kiểm liên kết; không tự khẳng định Sales V1 phải reject.
- Một khoảng thời gian thật sự chưa quan sát khác với một khoảng đóng cửa không có sales. Tạo calendar bằng chứng tương ứng, không tự fill 0 ở ca chưa quan sát.
- Tệp >2 MiB và tệp >10.000 dòng dùng riêng cho kiểm giới hạn. Với path traversal, chỉ lưu submitted_filename='../../secret.csv' trong qa_cases.json và tạo file vật lý tên an toàn; tuyệt đối không tạo đường dẫn thoát thư mục.

Mỗi fixture có ID ngoài bản chính, trừ duplicate/conflict cố tình tham chiếu đơn nguồn. Không hứa import cả thư mục qa_fixtures vào app.

G. CÁC HỒ SƠ VÀ CẤU TRÚC BỘ TỆP

retail_student_pack_v2/
  sales/sales_part_001.csv ...
  products_master.csv
  inventory_snapshot.csv
  research/ (các tệp đối chiếu ở E)
  qa_fixtures/ (các tệp kiểm thử ở F)
  qa_cases.json
  generation_config.json
  import_order.json
  manifest.json
  expected_results.json
  dataset_profile.json
  validation_report.json
  business_assumptions.md
  data_dictionary.md
  README.md
  generate_dataset.py
  SHA256SUMS.txt

manifest.json ghi data_classification=DEMO_SYNTHETIC_DATA, source_namespace_suggestion=student_retail_v2, generator/version, seed, Python/library versions, period_start/end, observation policy, danh sách payload, kích thước, số dòng và SHA-256. Giá trị namespace chỉ là gợi ý cho agent thiết lập sau, không tự sửa cấu hình app.

expected_results.json được tính từ CSV đã ghi và đọc lại, gồm:
- Theo từng sales part và toàn bộ: số dòng, số đơn distinct, lượng bán, tổng doanh thu nguyên VND, ngày đầu/cuối, SHA-256, thứ tự nhập.
- Tổng theo ngày/tháng/kênh/danh mục/sản phẩm; số ngày quan sát và số ngày thiếu.
- 120 sản phẩm, active/inactive; 360 dòng tồn; tổng tồn theo sản phẩm/địa điểm và số trường hợp bằng 0/dưới ngưỡng.
- Kỳ vọng duplicate, conflict, atomicity, giá 0 và mỗi nhóm QA.
- Số tiền dùng int, không dùng float để cộng tiền. Tránh đếm đơn nhiều lần khi đối chiếu theo nhiều sản phẩm.

dataset_profile.json ghi các thống kê THỰC TẾ từ dữ liệu đã tạo: phân phối đơn/ngày, giỏ hàng, giá, doanh thu ngày, tốc độ tăng trưởng, tuần/tháng, ngày bất thường, mức tập trung hàng bán chạy, mức độ khan hàng và phân phối độ phủ tồn. Nếu đặc tính không giống giả định mục tiêu, báo trung thực, không sửa số báo cáo.

business_assumptions.md/data_dictionary.md nêu công thức doanh thu quantity*unit_price, giá đã giảm, không VAT/phí giao hàng riêng, hủy/hoàn chưa tích hợp V1; giới hạn của giả định tổng hợp. Không coi giá vốn hiện tại là lịch sử chi phí đã được kiểm chứng.

H. SCRIPT VÀ KIỂM TRA THẬT

- Viết generate_dataset.py hoàn chỉnh, chạy bằng Python 3.11+; ưu tiên standard library, ghi rõ nếu cần thư viện khác. Cho phép --output và --seed, không phụ thuộc đường dẫn máy cá nhân, không cần Internet/khóa/DB.
- Chỉ ghi trong thư mục đầu ra đã chọn; không xóa/ghi đè một thư mục có dữ liệu không thuộc bộ này. Không tự sửa .env, PostgreSQL, repo hoặc website.
- Cùng seed/config phải tái tạo cùng byte CSV/JSON/manifest/script. Dùng timestamp phiên bản cố định đã nêu, thứ tự ổn định, cách làm tròn công bố. Thời gian thực chạy kiểm tra đặt ngoài nội dung cần tái lập nếu cần.
- Chạy độc lập hai lần vào hai thư mục mới cùng seed=42 và so SHA-256 của từng payload; kiểm tra nội dung, không chỉ so tên tệp hoặc số dòng.
- validation_report.json chỉ ghi PASS cho kiểm tra Python đã chạy, và ghi rõ parser/import/runtime của website chưa chạy. Thất bại phải có assertion và báo cáo, không chỉ in PASS.

Các assertions tối thiểu (tính hợp lệ của dữ liệu áp dụng cho bản chính; fixtures cố ý lỗi được kiểm theo nguyên nhân/kỳ vọng riêng, không buộc chúng vượt validation canonical):
1. Đúng 3 header canonical ở D, encoding/kiểu/currency hợp lệ, ID và foreign key khớp.
2. Tất cả sales parts <1 MiB, <=5.000 dòng; không cắt đôi đơn, không trùng đơn giữa các phần.
3. Tiền nguyên VND và revenue=quantity*unit_price; tổng doanh thu từ sales bằng reference theo ngày, cộng tháng/kênh/danh mục và toàn kỳ. Không bịa tổng dự kiến trước khi tạo.
4. Đủ 730 ngày bản chính; không có ngày ngoài kỳ, không thiếu ngày quan sát, đúng lifecycle sản phẩm.
5. Stock conservation theo từng bước/ngày/sản phẩm/địa điểm, không âm; chuyển kho cân bằng, sales khớp SALE, snapshot cuối khớp ledger; total initial_stock trong master import bằng 0 theo quy ước khởi tạo riêng.
6. Duplicate giống toàn bộ đơn nguồn, conflict thật sự khác, fixture invalid đúng nguyên nhân thiết kế. Không chạy dữ liệu lỗi qua lối tạo canonical sạch rồi vô tình chuẩn hóa mất lỗi.
7. Không có trường PII/secret hoặc xác nhận doanh nghiệp bịa đặt; không bản ghi/manifest nào mang classification=REAL_DATA. Tài liệu vẫn được nhắc tên phân loại này để giải thích rằng bộ dữ liệu không thuộc loại đó. Ghi phạm vi phép kiểm tra PII, không khẳng định chứng minh tuyệt đối bằng vài regex.
8. Manifest hashes hợp lệ; tránh vòng lặp tự hash: manifest hash payload, không hash chính nó/SHA256SUMS/ZIP; SHA256SUMS hash payload và manifest, không hash chính nó hoặc ZIP. ZIP đặt cạnh thư mục, đường dẫn tương đối an toàn, danh sách tệp được kiểm tra sau giải nén.

Không chạy hay tinh chỉnh ML trong bước tạo dữ liệu. Việc đánh giá sau này phải giữ phân tách theo thời gian, có baseline, tránh leakage. Dữ liệu tổng hợp giúp kiểm thử và nghiên cứu trong điều kiện giả định; không chứng minh hiệu năng ngoài doanh nghiệp thực.

I. KẾT QUẢ TRẢ CHO TÔI

1. Tạo retail_student_pack_v2.zip để tải xuống, kèm script và các hồ sơ trên; không in hàng chục nghìn dòng CSV vào chat.
2. Tóm tắt số liệu thực đo: số ngày, đơn, dòng bán, sản phẩm, doanh thu, số file sales, tổng tồn, QA cases, kết quả kiểm ledger, checksum/tái lập.
3. Nói rõ đây là dữ liệu tổng hợp và những giới hạn quan trọng; không hứa sai số dự báo sẽ thấp.
4. README hướng dẫn agent nhập vào môi trường/nguồn cô lập, thứ tự Products → Inventory snapshot → các sales parts theo import_order.json; nhắc hệ thống hiện không tự trừ tồn khi nạp sales lịch sử, vì snapshot đã là tồn tại ngày chốt. Không nhập ledger phụ hoặc fixture lỗi bằng wizard Sales.
5. Không tự nhập trộn với retail_synthetic_test_pack hoặc dữ liệu đang có. Việc chọn namespace, kiểm tra preview, chuyển snapshot active và cập nhật dự báo do coding agent thực hiện sau khi người dùng chuyển bộ ZIP về máy và bộ dữ liệu được kiểm chứng.
6. Nếu không có công cụ tạo/tải tệp, trả generate_dataset.py đầy đủ để chạy local và nói rõ chưa chạy; không bịa link ZIP, checksum, số dòng hoặc trạng thái PASS. Không yêu cầu tôi có dữ liệu doanh nghiệp thật mới thực hiện được yêu cầu này.

Bắt đầu tạo bằng Python, tự kiểm tra, sửa lỗi phát sinh trong bộ sinh và xuất bộ tệp tải xuống.
```
