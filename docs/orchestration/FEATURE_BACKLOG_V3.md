# Backlog đối chiếu bản đồ chức năng — v3

> Ngày: 2026-11-24. 206 mục đối chiếu được gom từ 30 nhóm (§2–§31) của tài liệu người dùng. Một mục có thể gộp nhiều tính năng liên quan; đây không phải phép đếm nguyên tử toàn bộ bullet hoặc tỷ lệ hoàn thành sản phẩm.

> Trạng thái **Có mã triển khai** xác nhận source và bề mặt chức năng đã tìm thấy; không đồng nghĩa mọi ca vừa được test. **Có một phần** nêu phần đã có và phần còn thiếu. **Chưa thấy triển khai** là kết luận trong phạm vi source/API/UI đã rà, không phải khẳng định về mã ở nhánh/máy khác.

Tham chiếu: [Báo cáo kiểm tra và evidence](FEATURE_AUDIT_V3.md), [kế hoạch giai đoạn/PRD](PRODUCT_PLAN_V3.md), [backlog JSON](FEATURE_BACKLOG_V3.json), [bản gốc người dùng](evidence/feature_map_20261124/SOURCE_FEATURE_MAP.txt).

Mỗi ID là một capability/work package; các ví dụ API trong kế hoạch là **đề xuất**, chưa tồn tại nếu bảng không chỉ rõ đã có. `BASELINE` nghĩa là giữ phần hiện hữu và chạy hồi quy khi thay đổi liên quan; không viết lại từ đầu.

## §2. Tài khoản, tổ chức và phân quyền

Bằng chứng: E01;E00. Nguồn dữ liệu cần: Users/sessions; cửa hàng và membership khi có. Tiêu chí nhóm: AUTH: kiểm quyền phía máy chủ, revoke phiên tức thời; tính năng mới có test 401/403/cross-scope.

| ID | Chức năng | Trạng thái | Giới hạn / việc còn thiếu | Ưu tiên | Giai đoạn |
|---|---|---|---|---|---|

| F2-01 | Đăng nhập/đăng xuất; đổi mật khẩu bắt buộc lần đầu | Có mã triển khai | Auth thật, token hash server-side và BFF cookie HttpOnly; không phải self-registration | P0 | BASELINE |

| F2-02 | Tự đăng ký và quên mật khẩu | Chưa thấy triển khai | Chỉ thấy admin tạo user và change-password; chưa có register/forgot/reset flow | P2 | G10 |

| F2-03 | Hồ sơ cá nhân tự chỉnh sửa | Có một phần | Có me/display_name, admin sửa user; chưa có endpoint tự sửa hồ sơ | P1 | G9 |

| F2-04 | Quản trị user, kích hoạt/khóa, 4 vai trò | Có mã triển khai | Có user directory/create/update, bảo vệ admin cuối cùng | P0 | BASELINE |

| F2-05 | RBAC và ABAC | Có một phần | Có ROLE_PERMISSIONS; chưa thấy policy dựa thuộc tính ABAC | P0 | G9 |

| F2-06 | Phiên/thiết bị và lịch sử đăng nhập | Có một phần | Có list/revoke session/IP/timestamps; chưa là device inventory hoặc đầy đủ login success/failure audit | P1 | G9 |

| F2-07 | Phân quyền cửa hàng/chi nhánh/row-level | Chưa thấy triển khai | User chưa có membership/location scope hoặc RLS policies | P0 | G9 |

| F2-08 | SSO Google/Microsoft và MFA | Chưa thấy triển khai | Chưa thấy OAuth/OIDC/MFA handlers hoặc enrollment | P3 | G10 |

| F2-09 | Multi-tenancy và vòng đời cấp/thu hồi quyền | Chưa thấy triển khai | Không có tenant/org membership/provisioning workflow | P3 | G10 |

| F2-10 | Audit append-only và phê duyệt cấp quyền | Chưa thấy triển khai | Có log cục bộ ở một số nghiệp vụ; chưa có audit trung tâm và approval quyền | P1 | G9 |

## §3. Doanh nghiệp và cửa hàng

Bằng chứng: E02;E00. Nguồn dữ liệu cần: Định danh doanh nghiệp/cửa hàng, lịch và nguồn mapping. Tiêu chí nhóm: Không gán channel/namespace thành tenant; dữ liệu cửa hàng không xác định phải được giữ là chưa xác định.

| ID | Chức năng | Trạng thái | Giới hạn / việc còn thiếu | Ưu tiên | Giai đoạn |
|---|---|---|---|---|---|

| F3-01 | Hồ sơ doanh nghiệp/cửa hàng/chi nhánh | Chưa thấy triển khai | Không có module organization/store; location hiện là chuỗi ở inventory snapshots | P1 | G9 |

| F3-02 | Địa chỉ, trạng thái, timezone/currency/reporting calendar theo đơn vị | Có một phần | Có currency VND và ngày; chưa có cấu hình theo doanh nghiệp/địa điểm | P1 | G1 |

| F3-03 | Phân cấp vùng/chi nhánh và quyền từng đơn vị | Chưa thấy triển khai | Không có hierarchy hay memberships | P1 | G9 |

| F3-04 | KPI theo đơn vị; so hiệu suất/benchmark khu vực | Chưa thấy triển khai | Chưa có Sales store_id chuẩn hóa hoặc nguồn benchmark theo vùng | P2 | G3 |

| F3-05 | Lịch kinh doanh/ngày nghỉ | Chưa thấy triển khai | Có calendar policy ML theo nguồn; chưa có business-calendar management | P1 | G1 |

| F3-06 | Tổng hợp xuyên tổ chức và phát hiện cửa hàng bất thường | Chưa thấy triển khai | Chưa có tenant/store model hoặc anomaly engine | P3 | G10 |

## §4. Sản phẩm và danh mục

Bằng chứng: E03;E13. Nguồn dữ liệu cần: Danh mục, giá theo thời điểm, thuộc tính sản phẩm. Tiêu chí nhóm: CRUD/import/export đúng quyền; thay giá không sửa đơn cũ; mỗi tính năng phân tích đối chiếu được dữ liệu.

| ID | Chức năng | Trạng thái | Giới hạn / việc còn thiếu | Ưu tiên | Giai đoạn |
|---|---|---|---|---|---|

| F4-01 | Danh sách/tạo/sửa/ngừng bán sản phẩm | Có mã triển khai | Có API/UI CRUD, soft-deactivate và lịch sử Sales bất biến | P0 | BASELINE |

| F4-02 | Mã sản phẩm, danh mục phẳng, đơn vị, giá và tìm/lọc | Có mã triển khai | Có Product/ProductCategory và form/list/detail | P0 | BASELINE |

| F4-03 | Import/Export sản phẩm | Có một phần | Có CSV import; CSV hiệu quả sản phẩm trong Reports không phải round-trip export đầy đủ catalog | P1 | G2 |

| F4-04 | Biến thể SKU và danh mục nhiều tầng | Chưa thấy triển khai | Chưa có variant/parent category models | P2 | G9 |

| F4-05 | Lịch sử giá và giá theo kênh | Có một phần | Sales lưu giá bán tại giao dịch; chưa có price-list effective dates/channel pricing | P1 | G9 |

| F4-06 | Vòng đời, ABC/XYZ và hàng kinh doanh kém | Chưa thấy triển khai | Chưa có mô hình lifecycle/ABC/XYZ trong API | P1 | G3 |

| F4-07 | Hàng bán chậm và ưu tiên xem xét danh mục | Có một phần | Có SLOW_MOVING_HIGH_STOCK và gợi ý rule; chưa có lifecycle/assortment optimization | P1 | G3 |

| F4-08 | Mức tiêu thụ sản phẩm bất thường | Chưa thấy triển khai | Cảnh báo tồn hiện tại chưa là anomaly model theo mùa vụ | P2 | G5 |

## §5. Bán hàng và giao dịch

Bằng chứng: E04;E06. Nguồn dữ liệu cần: Đơn/line, trạng thái, nguồn, channel và late-arrival watermark. Tiêu chí nhóm: Không trùng đơn, không ghi một phần đơn; trả/hủy có liên kết và không tự thay giao dịch lịch sử.

| ID | Chức năng | Trạng thái | Giới hạn / việc còn thiếu | Ưu tiên | Giai đoạn |
|---|---|---|---|---|---|

| F5-01 | Danh sách/tìm đơn theo mã/sản phẩm/ngày; chi tiết | Có mã triển khai | Sales repository/filter/detail và UI có triển khai | P0 | BASELINE |

| F5-02 | Lọc trạng thái giao dịch; hoàn tất/hủy/hoàn trả | Có một phần | Import status/job status có; parser loại hủy/trả; chưa có lifecycle giao dịch hủy/return | P1 | G9 |

| F5-03 | Nhập giao dịch CSV/Excel | Có một phần | Có CSV; chưa thấy XLSX parser/UI | P1 | G2 |

| F5-04 | Thống kê sản lượng; chống trùng giao dịch | Có mã triển khai | Có totals, fingerprint/checksum và conflict full-order | P0 | BASELINE |

| F5-05 | Đồng bộ đa nguồn và đối soát liên hệ thống | Chưa thấy triển khai | Namespace/checksum không phải connector đa nguồn hoặc reconciliation hub | P1 | G2 |

| F5-06 | Doanh thu đa kênh và thay đổi theo kênh | Có một phần | Lưu/lọc channel ở sổ đơn; BI/Gold chưa có breakdown channel đầy đủ | P1 | G3 |

| F5-07 | Late-arriving data | Có một phần | Có thể nhập giao dịch có ngày quá khứ/publish mới; chưa có lateness/watermark/reopen-window policy tổng quát | P1 | G2 |

| F5-08 | Tỷ lệ hủy/hoàn trả và giao dịch giá trị bất thường | Chưa thấy triển khai | Không lưu lifecycle hủy/trả phục vụ các tỷ lệ; chưa có anomaly detector | P1 | G9 |

| F5-09 | Near-real-time analytics và streaming | Chưa thấy triển khai | Có batch worker; không có streaming source/SLA latency | P3 | G10 |

| F5-10 | Dự báo số đơn và hành vi đáng ngờ | Chưa thấy triển khai | ML target hiện là doanh thu tổng; không có fraud/behavior model | P2 | G4 |

## §6. Tồn kho và nhập hàng

Bằng chứng: E05;E13. Nguồn dữ liệu cần: Mốc mở sổ; vị trí; biến động; lead time/MOQ/cost khi dùng. Tiêu chí nhóm: Tồn đầu + phát sinh = tồn cuối; retry không cộng/trừ lặp; không đề nghị lượng nhập khi thiếu đầu vào.

| ID | Chức năng | Trạng thái | Giới hạn / việc còn thiếu | Ưu tiên | Giai đoạn |
|---|---|---|---|---|---|

| F6-01 | Tồn theo sản phẩm/địa điểm và báo cáo tồn | Có mã triển khai | Có InventoryItem/InventoryLocationStock, CSV/print report; theo snapshot | P1 | BASELINE |

| F6-02 | Nhập/xuất, lịch sử và sổ kho giao dịch | Có một phần | Có adjustment types/history và snapshot records; chưa có stock movement ledger/receipts/transfers hoàn chỉnh | P1 | G9 |

| F6-03 | Tồn tối thiểu/Reorder Point và cảnh báo thấp tồn | Có mã triển khai | Có reorder_point/reorder_level và alert từ nguồn thật cấu hình | P1 | BASELINE |

| F6-04 | Ngày đủ bán và hàng bán chậm/tồn dư | Có mã triển khai | Có tốc độ bán/cửa sổ và rule cảnh báo; là ước tính thống kê | P1 | BASELINE |

| F6-05 | Inventory turnover và stockout rate theo thời gian | Chưa thấy triển khai | Ảnh chụp hiện tại chưa đủ lịch sử để đo đúng hai chỉ số | P1 | G9 |

| F6-06 | Nhà cung cấp/lead time/Safety Stock | Chưa thấy triển khai | Chưa có supplier/purchase models; không được suy tham số từ doanh thu | P1 | G9 |

| F6-07 | SKU demand forecast, stockout risk và smart replenishment | Chưa thấy triển khai | ML chỉ doanh thu tổng; suggested_order_quantity luôn None | P2 | G4 |

| F6-08 | Tối ưu đa địa điểm, mô phỏng tồn, rủi ro giao hàng và chi phí | Chưa thấy triển khai | Chưa có optimization/simulation/supplier risk engine | P2 | G7 |

## §7. Khách hàng và hành vi

Bằng chứng: E00;E04. Nguồn dữ liệu cần: Customer ID hợp lệ, lịch sử đủ, chính sách PII/retention. Tiêu chí nhóm: Không suy danh tính; bán ẩn danh được phép; split theo thời gian cho dự báo hành vi.

| ID | Chức năng | Trạng thái | Giới hạn / việc còn thiếu | Ưu tiên | Giai đoạn |
|---|---|---|---|---|---|

| F7-01 | Danh sách/hồ sơ khách hàng và lịch sử mua | Chưa thấy triển khai | Sales schema chưa có customer_id; không có Customer module | P2 | G9 |

| F7-02 | Tổng chi tiêu/tần suất/mua lại và RFM | Chưa thấy triển khai | Thiếu định danh khách hàng đúng nguồn | P2 | G9 |

| F7-03 | CLV/Churn/repurchase probability | Chưa thấy triển khai | Chưa có target/labels/protocol hành vi khách hàng | P3 | G10 |

| F7-04 | K-Means/cohort và customer journey | Chưa thấy triển khai | Chưa có customer feature dataset hoặc module clustering/cohort | P2 | G9 |

| F7-05 | Market basket/Apriori và association rules | Chưa thấy triển khai | Đơn nhiều dòng có thể làm đầu vào nhưng chưa có mining engine; không bắt buộc cần customer ID | P2 | G9 |

| F7-06 | Next best offer và cá nhân hóa | Chưa thấy triển khai | Operational recommendations hiện tại không phải recommender khách hàng | P3 | G10 |

## §8. Nhập và đồng bộ dữ liệu

Bằng chứng: E06;E08. Nguồn dữ liệu cần: Schema/mapping, cursor, secret server-side, data contract. Tiêu chí nhóm: Preview/commit nhất quán, idempotency, retry/checkpoint không mất/nhân đôi dữ liệu; không mở SSRF.

| ID | Chức năng | Trạng thái | Giới hạn / việc còn thiếu | Ưu tiên | Giai đoạn |
|---|---|---|---|---|---|

| F8-01 | Upload CSV/Excel | Có một phần | CSV có giới hạn dung lượng/số dòng; XLSX chưa có | P1 | G2 |

| F8-02 | Preview/validate type/lỗi/lịch sử import và chống trùng batch | Có mã triển khai | Đã có wizard/API/batch/job/checksum; file gốc và metadata được giữ | P0 | BASELINE |

| F8-03 | Nhận diện cột và mapping | Có một phần | Có CANONICAL_FIELD_ALIASES; chưa có UI mapping lưu theo nguồn hoặc AI mapping | P1 | G2 |

| F8-04 | Tải kết quả kiểm tra/bản ghi lỗi | Có một phần | Có errors API và preview; chưa thấy bộ export error/quarantine phổ quát | P1 | G2 |

| F8-05 | Đồng bộ PostgreSQL/MySQL/SQL Server/REST/POS/ERP | Chưa thấy triển khai | PostgreSQL operational DB không phải source connector framework | P1 | G2 |

| F8-06 | Import nhiều file cùng lúc và lịch đồng bộ | Chưa thấy triển khai | Chưa có multi-file wizard/source schedule; batch worker không tự đồng nghĩa lịch sync | P1 | G2 |

| F8-07 | Incremental/CDC/streaming/event-driven ingestion | Có một phần | Có versioned publication theo batch; chưa có generic incremental connector/CDC/event-stream source | P3 | G10 |

| F8-08 | Retry/checkpoint/recovery xác định và pipeline status | Có mã triển khai | Sales worker có durable job/lease/checkpoint/retry; phạm vi Sales | P1 | BASELINE |

| F8-09 | Độ trễ nguồn, schema drift/evolution và source discovery | Chưa thấy triển khai | Không có source registry/probe/schema drift policies | P1 | G2 |

| F8-10 | Smart mapping AI và độ tin cậy nguồn | Chưa thấy triển khai | Gemini đang diễn giải số liệu, chưa hỗ trợ mapping/governance có duyệt | P2 | G8 |

## §9. Lakehouse

Bằng chứng: E07;E06. Nguồn dữ liệu cần: Bronze/Silver/Gold, schema_version, snapshot/cutoff và retention. Tiêu chí nhóm: Publish atomic, checksum/provenance đúng; failure giữ active snapshot; retention không xóa artifact còn tham chiếu.

| ID | Chức năng | Trạng thái | Giới hạn / việc còn thiếu | Ưu tiên | Giai đoạn |
|---|---|---|---|---|---|

| F9-01 | Bronze/Silver/Gold, Parquet và DuckDB | Có mã triển khai | Lightweight local pipeline có ingestion/validation/aggregation thật | P0 | BASELINE |

| F9-02 | Metadata batch, quality và lineage | Có mã triển khai | Có Pydantic report/manifest/checksum và status API | P1 | BASELINE |

| F9-03 | Snapshot/Data versioning | Có mã triển khai | Gold versioned manifest và immutable snapshot directories có source identity | P1 | BASELINE |

| F9-04 | Incremental ETL và partitioning/compaction | Có một phần | Có worker/publish version nhưng không phải incremental lakehouse/table partition+compaction service | P2 | G2 |

| F9-05 | Time travel query và rollback dữ liệu | Có một phần | Giữ snapshot cũ; API người dùng chưa có as-of queries/promotion/rollback workflow | P2 | G2 |

| F9-06 | Schema evolution và metadata catalog/đa nguồn phân tích | Có một phần | Có schema_columns/namespace; chưa có catalog tìm kiếm, compatibility/evolution approval | P1 | G1 |

| F9-07 | Iceberg và retention policies | Chưa thấy triển khai | Không có table format/catalog/object storage hay retention lifecycle manager | P3 | G10 |

## §10. Data Quality và Governance

Bằng chứng: E08;E07. Nguồn dữ liệu cần: Rule version, source schema, metric freshness, lineage. Tiêu chí nhóm: Đo được rule pass/fail và freshness; cách ly lỗi; không tự sửa Bronze; score/SLA có công thức rõ.

| ID | Chức năng | Trạng thái | Giới hạn / việc còn thiếu | Ưu tiên | Giai đoạn |
|---|---|---|---|---|---|

| F10-01 | Missing/duplicate/type/date/quantity/price validation | Có mã triển khai | Có validation rules, reject/warning counts và quality gate | P0 | BASELINE |

| F10-02 | Quarantine/rejected records và Data Quality Dashboard | Có mã triển khai | Có Silver rejected Parquet, latest quality API và data-quality view | P1 | BASELINE |

| F10-03 | Data lineage và schema/business-rule validation | Có mã triển khai | Có batch→Silver→Gold lineage; schema/quy tắc cố định theo source profile | P1 | BASELINE |

| F10-04 | Quality score và data profiling | Có một phần | Có rejection rate/error breakdown; chưa có score nhiều chiều/histogram/profile theo cột | P1 | G1 |

| F10-05 | Freshness monitoring và quality SLA | Chưa thấy triển khai | updated_at không phải SLA/freshness monitor với ngưỡng/lịch báo | P1 | G1 |

| F10-06 | Data contracts, schema drift và impact analysis | Chưa thấy triển khai | Pydantic schema không thay contract registry/version/impact workflow | P1 | G1 |

| F10-07 | Data observability và root-cause pipeline | Có một phần | Có job errors/checkpoint; chưa có trace/lineage impact và chẩn đoán nguyên nhân tổng quát | P2 | G1 |

| F10-08 | AI Quality Assistant, sửa có duyệt và semantic catalog | Chưa thấy triển khai | Chưa có retrieval/catalog/quality tool; không tự sửa Bronze | P2 | G8 |

| F10-09 | Đo chất lượng dữ liệu ảnh hưởng sai số forecast | Có một phần | Có readiness/source guard; chưa có thí nghiệm sensitivity/DQ-vs-error chính thức | P2 | G4 |

## §11. Semantic KPI Layer

Bằng chứng: E09;E14. Nguồn dữ liệu cần: Metric ID/version, money/calendar/unit, filter scope và source fingerprint. Tiêu chí nhóm: Dashboard/Reports/AI cùng metric version/snapshot cho cùng scope; allowlist query không eval công thức tự do.

| ID | Chức năng | Trạng thái | Giới hạn / việc còn thiếu | Ưu tiên | Giai đoạn |
|---|---|---|---|---|---|

| F11-01 | Công thức KPI, đơn vị/tiền tệ và metric dùng chung | Có một phần | Có schemas/repository/Python aggregates; chưa có registry KPI tập trung và Metric API | P0 | G1 |

| F11-02 | Version KPI, owner và ngày hiệu lực | Chưa thấy triển khai | Chưa có metric_version/definition lifecycle hoặc change notice | P1 | G1 |

| F11-03 | Calendar/kỳ báo cáo và metric lineage | Có một phần | Có date filters/currency/source fingerprint; chưa có semantic time grain/business calendar chuẩn | P1 | G1 |

| F11-04 | Kiểm nhất quán Dashboard/Reports/AI | Có một phần | Có handover đối chiếu; chưa có contract suite theo mọi metric/filter/version | P0 | G1 |

| F11-05 | Quyền theo metric và API truy vấn semantic | Chưa thấy triển khai | Có quyền module; chưa có metric allowlist/grant và query contract riêng | P1 | G1 |

| F11-06 | NL-to-metric và AI giải thích/kiểm đúng định nghĩa | Chưa thấy triển khai | Câu hỏi hiện không lập metric query; LLM nhận context đã xây sẵn | P2 | G8 |

## §12. Dashboard

Bằng chứng: E10;E11. Nguồn dữ liệu cần: Metric API, role/scope, các dimension đã mapping. Tiêu chí nhóm: Drill-down tổng–chi tiết khớp; lưu cấu hình theo người/quyền; loading/empty/error; không widget giả.

| ID | Chức năng | Trạng thái | Giới hạn / việc còn thiếu | Ưu tiên | Giai đoạn |
|---|---|---|---|---|---|

| F12-01 | Doanh thu/số đơn/sản lượng, xu hướng và Top sản phẩm | Có mã triển khai | Dashboard và Analytics nối Backend hiện hữu | P0 | BASELINE |

| F12-02 | Ngày/tháng/năm, date/category filters và compare kỳ trước | Có một phần | Có daily series/date/category ở Analytics; chưa có grain API tháng/năm và compare toàn diện trên dashboard | P1 | G3 |

| F12-03 | CSV/Excel và trạng thái Loading/Empty/Error | Có một phần | States có; CSV qua Reports; chưa có XLSX trực tiếp và export cho mọi widget | P1 | G3 |

| F12-04 | Dashboard Builder kéo thả/widget/layout lưu | Chưa thấy triển khai | Chưa thấy dashboard config persistence hoặc drag/drop builder | P2 | G3 |

| F12-05 | Saved filters/role dashboard/sharing/snapshots | Chưa thấy triển khai | RBAC route không đồng nghĩa dashboard per role hoặc shared snapshot config | P1 | G3 |

| F12-06 | Drill-down và cross-filtering | Chưa thấy triển khai | Chưa có contract điều phối chart selections→transaction drilldown | P1 | G3 |

| F12-07 | Dashboard cửa hàng/sản phẩm/chiến dịch | Chưa thấy triển khai | Không có store/campaign dimensions chuẩn; product breakdown chưa là dashboard riêng | P2 | G3 |

| F12-08 | KPI alerts trên dashboard và real-time | Có một phần | Có route Decisions; chưa có in-dashboard alert subscription/stream refresh | P2 | G5 |

## §13. Phân tích chuyên sâu

Bằng chứng: E10;E09. Nguồn dữ liệu cần: Giá/lượng/thời gian, cửa hàng/khách hàng khi có dữ liệu. Tiêu chí nhóm: So kỳ tương đương, định nghĩa đóng góp rõ; không gọi tương quan/đóng góp là nhân quả.

| ID | Chức năng | Trạng thái | Giới hạn / việc còn thiếu | Ưu tiên | Giai đoạn |
|---|---|---|---|---|---|

| F13-01 | Descriptive/trend/contribution analytics | Có mã triển khai | Có overview/daily trend/category shares/product ranking | P1 | BASELINE |

| F13-02 | Diagnostic/comparative/Pareto/benchmark | Có một phần | Có so kỳ rule/Top share; chưa có decomposition contribution/Pareto và benchmark workspace đầy đủ | P1 | G3 |

| F13-03 | Cohort và basket analysis | Chưa thấy triển khai | Chưa có engine/dataset phân tích nhóm khách hoặc baskets | P2 | G9 |

| F13-04 | Seasonality và decomposition | Có một phần | ML có lag/calendar features; chưa có UI/API decomposition hay seasonal analytics report | P2 | G3 |

| F13-05 | Price-Volume và revenue waterfall | Chưa thấy triển khai | Chưa có decomposition theo giá/lượng và chart waterfall | P2 | G3 |

## §14. Báo cáo thông minh

Bằng chứng: E11;E14. Nguồn dữ liệu cần: Metric/snapshot, template, job và delivery policy. Tiêu chí nhóm: Xuất đủ dòng đúng filter/snapshot; Excel/PDF là định dạng thật; quyền delivery kiểm lại khi chạy.

| ID | Chức năng | Trạng thái | Giới hạn / việc còn thiếu | Ưu tiên | Giai đoạn |
|---|---|---|---|---|---|

| F14-01 | Báo cáo doanh thu ngày và sản phẩm | Có mã triển khai | Hai report_type có preview/filter/export đầy dòng | P1 | BASELINE |

| F14-02 | Báo cáo tuần/tháng, cửa hàng, DQ và AI chuyên biệt | Có một phần | Có date filter, DQ API và forecast report; chưa có full bộ template/grain/branch reports | P1 | G3 |

| F14-03 | PDF/Excel export | Có một phần | Có browser print/save PDF và CSV BOM; chưa có native XLSX hoặc PDF job phía server | P1 | G3 |

| F14-04 | Bộ lọc và tóm tắt Gemini theo yêu cầu | Có mã triển khai | Có Reports scope, snapshot pinning và AI summary button | P1 | BASELINE |

| F14-05 | Lưu template/lịch sử/version và schedule | Chưa thấy triển khai | Snapshot token hiện không thay saved report/history/scheduler | P1 | G3 |

| F14-06 | Email delivery và báo cáo so sánh tự động | Chưa thấy triển khai | Không có mail delivery/provider/schedule; không tự gửi người khác | P3 | G10 |

| F14-07 | Báo cáo tương tác bằng câu hỏi/AI insight discovery | Có một phần | Có free-text câu hỏi diễn giải; chưa có query-planner/tạo biểu đồ/report từ NL | P2 | G8 |

## §15. Marketing và khuyến mãi

Bằng chứng: E00;E04. Nguồn dữ liệu cần: Campaign/discount IDs, chi phí, đối chứng/giả định nhân quả. Tiêu chí nhóm: Không suy campaign từ giảm giá 0đ; đo margin/return đúng; không tuyên bố uplift causal từ before-after.

| ID | Chức năng | Trạng thái | Giới hạn / việc còn thiếu | Ưu tiên | Giai đoạn |
|---|---|---|---|---|---|

| F15-01 | Campaign/coupon/khuyến mãi và before-after sales | Chưa thấy triển khai | Không có campaign/coupon models hay references trong Sales | P2 | G9 |

| F15-02 | Hiệu quả chiến dịch/phân khúc/cross-sell/mua lại | Chưa thấy triển khai | Thiếu campaign/customer datasets; chưa có marketing analytics | P2 | G9 |

| F15-03 | Campaign forecast, elasticity và uplift | Chưa thấy triển khai | ML hiện không có exposure/treatment/price elasticity protocol | P3 | G10 |

| F15-04 | CLV/Next Best Offer/personalized promotion | Chưa thấy triển khai | Chưa có customer recommendation models | P3 | G10 |

| F15-05 | Budget optimization và cannibalization | Chưa thấy triển khai | Thiếu chi phí/campaign constraints và causal evidence | P3 | G10 |

## §16. Cảnh báo và giám sát

Bằng chứng: E13;E06. Nguồn dữ liệu cần: Rule/baseline, scope, dedupe key, người phụ trách. Tiêu chí nhóm: Đã đọc khác đã xử lý; debounce/dedupe; không rò scope; offline/failed-data không gọi bất thường kinh doanh.

| ID | Chức năng | Trạng thái | Giới hạn / việc còn thiếu | Ưu tiên | Giai đoạn |
|---|---|---|---|---|---|

| F16-01 | Revenue decline và hàng bán chậm/low stock | Có mã triển khai | Có rule R1 và các alert inventory/sales thống kê | P1 | BASELINE |

| F16-02 | Đơn/sản phẩm tăng đột biến hoặc theo mùa vụ | Chưa thấy triển khai | Chưa có seasonal anomaly engine cho các series | P2 | G5 |

| F16-03 | DQ/pipeline lỗi và model degradation alert | Có một phần | Có trạng thái lỗi/readiness; chưa có event alert lifecycle/notification/mô hình drift | P1 | G5 |

| F16-04 | Cấu hình threshold/severity/dedupe | Có một phần | Có severity và target_key cho review; thresholds chủ yếu cố định; chưa có rule config+dòng sự kiện dedupe | P1 | G5 |

| F16-05 | Lịch sử/phân công/xử lý/notification Web-email-mobile | Có một phần | Chỉ có latest ACKNOWLEDGED/note; không tương đương workflow và notification inbox | P1 | G5 |

| F16-06 | AI giải thích căn cứ cảnh báo | Có mã triển khai | Có decisions context với evidence tổng hợp; không hứa xác định nguyên nhân | P1 | BASELINE |

## §17. Dự báo nâng cao

Bằng chứng: E12. Nguồn dữ liệu cần: Calendar/cutoff, target/horizon/segment, split và enough-history policy. Tiêu chí nhóm: Chronological backtest; chọn bằng Validation; Holdout không dùng tuning; baseline và leakage guards bắt buộc.

| ID | Chức năng | Trạng thái | Giới hạn / việc còn thiếu | Ưu tiên | Giai đoạn |
|---|---|---|---|---|---|

| F17-01 | Dự báo tổng doanh thu H=7 và multi-step | Có mã triển khai | Direct multi-step có artifact/latest API/UI thật | P1 | BASELINE |

| F17-02 | H=14/30 và ngày/tuần/tháng | Chưa thấy triển khai | Một vài schema cho phép <=14 không chứng minh protocol/train/UI H14/30 đã hoạt động | P2 | G4 |

| F17-03 | Naive/Seasonal Naive/Moving Average/Ridge/HGB | Có mã triển khai | Có candidates, train, compare MAE/RMSE/WAPE và validation champion | P1 | BASELINE |

| F17-04 | Thực tế-vs-dự báo; sai số từng horizon | Có mã triển khai | Có evaluation/forecast responses, historical context và UI; metrics có protocol | P1 | BASELINE |

| F17-05 | Rolling-origin backtest và time-series CV | Có một phần | Đánh giá nhiều origins gối đầu ở một split; chưa có nhiều fold refit/expanding-window CV | P2 | G4 |

| F17-06 | Lưu run/version/history và model registry | Có một phần | Artifact runs/checksum/pointer có; API/UI lịch sử registry đầy đủ chưa có | P1 | G4 |

| F17-07 | Dự báo theo product/category/store | Chưa thấy triển khai | Forecast response chỉ scope overall_revenue | P2 | G4 |

| F17-08 | Feature engineering/covariates tự động có kiểm soát | Có một phần | Có lag/calendar features và train-only scaling; chưa có feature registry/search với availability time | P2 | G4 |

| F17-09 | Drift/bias/performance monitoring và lịch retrain | Chưa thấy triển khai | Có residual summary/bias của batch; chưa có monitor actuals-online/schedule | P2 | G4 |

| F17-10 | Prediction intervals/probabilistic/quantile | Có một phần | Có split-conformal intervals, calibration riêng/holdout coverage; chưa là quantile/distribution forecasting suite | P2 | G4 |

| F17-11 | Hierarchical reconciliation/ensembles/intermittent/cold-start | Chưa thấy triển khai | Chưa có các strategy này; cần series và nghiên cứu riêng | P3 | G10 |

| F17-12 | SHAP/explainability/segment accuracy/demand sensing | Chưa thấy triển khai | Có metric explanation dạng text; chưa có feature-attribution model hoặc segment monitoring | P2 | G4 |

| F17-13 | Champion/Challenger và tác động sai số lên quyết định | Có một phần | Có validation-selected champion và bảng đối chứng offline; chưa có online challenger/decision-loss experiment | P2 | G7 |

## §18. Phát hiện bất thường

Bằng chứng: E00;E13;E08. Nguồn dữ liệu cần: Baseline theo lịch, đủ history, nhãn/kịch bản kiểm thử. Tiêu chí nhóm: Ngưỡng/score reproducible; có precision/false-alert evidence; bất thường không đồng nghĩa gian lận.

| ID | Chức năng | Trạng thái | Giới hạn / việc còn thiếu | Ưu tiên | Giai đoạn |
|---|---|---|---|---|---|

| F18-01 | Robust/seasonal revenue-order-product anomaly | Chưa thấy triển khai | Rule doanh thu giảm/ngưỡng tồn không là statistical/ML anomaly detector | P2 | G5 |

| F18-02 | Change points/multivariate/contextual anomaly | Chưa thấy triển khai | Không thấy anomaly model/service/features/protocol | P3 | G10 |

| F18-03 | Data error/outlier detection | Có một phần | Có deterministic schema/value validation; chưa có learned quality/outlier detector | P2 | G5 |

| F18-04 | Severity/impact/grouping và root-cause suggestions | Chưa thấy triển khai | Chưa có anomaly event engine; nguyên nhân chỉ gợi ý kiểm tra | P2 | G5 |

| F18-05 | Feedback đúng/sai và đánh giá false positives | Chưa thấy triển khai | ACKNOWLEDGED chưa phải labelled anomaly feedback/evaluation | P2 | G5 |

## §19. Hỗ trợ quyết định

Bằng chứng: E13;E12;E14. Nguồn dữ liệu cần: Snapshot/model/metric IDs, rule constraints, actor và time horizon. Tiêu chí nhóm: Duyệt/từ chối có version và idempotency; outcome khác causal impact; không tự đặt hàng.

| ID | Chức năng | Trạng thái | Giới hạn / việc còn thiếu | Ưu tiên | Giai đoạn |
|---|---|---|---|---|---|

| F19-01 | Gợi ý từ dữ liệu, evidence và thứ tự ưu tiên | Có mã triển khai | Có suggested_actions/evidence/severity ở rules/product alerts | P1 | BASELINE |

| F19-02 | Uncertainty/risk-aware decision explanations | Có một phần | Có limitations/missing-data/source guard và forecast intervals; chưa có decision risk model | P2 | G7 |

| F19-03 | Human approval/history/feedback/audit trail | Có một phần | Có ACK review/note/người-thời điểm; chưa có proposal version, approve/reject hoặc outcome ledger | P1 | G7 |

| F19-04 | Impact estimation, comparison và effectiveness | Chưa thấy triển khai | Chưa có counterfactual/scenario/outcome measurement | P2 | G7 |

| F19-05 | Business constraints và optimization/ranking theo tác động | Có một phần | Có ngưỡng cố định/guard thiếu đầu vào; chưa có budget/supply constraint solver | P2 | G7 |

| F19-06 | Closed-loop quyết định và kết quả sau thực hiện | Chưa thấy triển khai | Chưa có action execution/measurement windows/counterfactual design | P2 | G7 |

## §20. What-if và simulation

Bằng chứng: E00;E09. Nguồn dữ liệu cần: Baseline snapshot, parameter bounds, unit và assumptions. Tiêu chí nhóm: Đổi tham số không ghi dữ liệu vận hành; sensitivity reproducible; kết quả không là doanh thu cam kết.

| ID | Chức năng | Trạng thái | Giới hạn / việc còn thiếu | Ưu tiên | Giai đoạn |
|---|---|---|---|---|---|

| F20-01 | What-if giá/lượng/doanh thu/khuyến mãi/tồn kho | Chưa thấy triển khai | Thư mục scenarios trong dataset là fixtures; không phải scenario UI/service | P2 | G6 |

| F20-02 | Best/worst case và sensitivity analysis | Chưa thấy triển khai | Chưa có scenario parameter schema/baseline pinning | P2 | G6 |

| F20-03 | Monte Carlo và risk-adjusted outcomes | Chưa thấy triển khai | Chưa có distribution/correlation assumptions hoặc simulation engine | P3 | G10 |

| F20-04 | Budget/inventory/multi-objective optimization | Chưa thấy triển khai | Chưa có objective/constraints/cost inputs hoặc solver | P3 | G10 |

| F20-05 | Lưu/chia sẻ/so phương án và AI giải thích | Chưa thấy triển khai | Chưa có Scenario entity/access control hoặc scenario AI scope | P2 | G6 |

## §21. Gemini Business Analyst

Bằng chứng: E14;E09. Nguồn dữ liệu cần: Metric references, scope, conversation owner, tool allowlist. Tiêu chí nhóm: Quyền ở mỗi lượt/tool; số tính từ backend; ngữ cảnh giới hạn; có abstain và không bịa fallback.

| ID | Chức năng | Trạng thái | Giới hạn / việc còn thiếu | Ưu tiên | Giai đoạn |
|---|---|---|---|---|---|

| F21-01 | Trợ lý tiếng Việt, hỏi KPI/tóm tắt dữ liệu-báo cáo | Có mã triển khai | Có AiInsightService, context analytics/decisions/reports và provider Gemini | P1 | BASELINE |

| F21-02 | Giải thích chart/forecast và nhiều KPI | Có một phần | Có forecast summary và aggregate context; chưa có metric-query/chart identity extraction tổng quát | P1 | G8 |

| F21-03 | Hỏi đáp từ Gold và insufficient-data guard | Có mã triển khai | Context được xây server-side từ nguồn hiện hành; scope mismatch/empty có guard | P1 | BASELINE |

| F21-04 | Hội thoại lịch sử/follow-up/context memory | Chưa thấy triển khai | Request hiện chỉ question/scope/filters; chưa có conversation/message storage | P1 | G8 |

| F21-05 | NL-to-analytics/function calling/query planner | Chưa thấy triển khai | Prompt hiện cấm tool/SQL, không có tool executor | P2 | G8 |

| F21-06 | Structured output và dẫn nguồn trong câu trả lời | Có một phần | Có Pydantic response envelope/source summary; phần provider answer là plain text, chưa claim-level citations | P2 | G8 |

| F21-07 | Tạo report/chart từ câu hỏi và so kỳ tự nhiên | Chưa thấy triển khai | Chưa có structured metric-query planner/chart schema/report draft tools | P2 | G8 |

| F21-08 | Answer verification/groundedness/self-checking | Có một phần | validate_provider_answer chỉ kiểm rỗng/độ dài; prompt bám context không tương đương numeric verifier | P0 | G8 |

| F21-09 | Multi-step narrative/action approval và feedback | Chưa thấy triển khai | Chưa có multi-tool run/approval/eval/feedback persistence | P2 | G8 |

## §22. RAG và AI Agent

Bằng chứng: E00;E14. Nguồn dữ liệu cần: Document ACL/version, chunk/citation, tool scopes và budget. Tiêu chí nhóm: ACL trước retrieval/cache; eval retrieval/answers; tool có timeout/cancel; ghi dữ liệu cần user approval.

| ID | Chức năng | Trạng thái | Giới hạn / việc còn thiếu | Ưu tiên | Giai đoạn |
|---|---|---|---|---|---|

| F22-01 | RAG tài liệu/báo cáo; vector/semantic/hybrid search | Chưa thấy triển khai | Gold context injection không phải retrieval documents/chunks/embeddings | P2 | G8 |

| F22-02 | Citation/ACL/retrieval relevance/answer evaluation | Chưa thấy triển khai | Không có document index/citation grounding pipeline | P2 | G8 |

| F22-03 | Analytics/Forecast/DQ/Recommendation/Report/Monitoring Agents | Chưa thấy triển khai | Provider abstraction không phải product agent có công cụ; không tính coding agents | P3 | G10 |

| F22-04 | Planning/tool selection/multi-step/handoff/workflows | Chưa thấy triển khai | Chưa có agent run state/tool executor/orchestration | P3 | G10 |

| F22-05 | Tool permission, approval, audit, cancel/timeout/budget | Có một phần | Có timeout/output cap/local limiter cho một AI request; chưa có per-tool/action run controls | P2 | G8 |

## §23. Recommendation và personalization

Bằng chứng: E00;E04. Nguồn dữ liệu cần: Order baskets hoặc customer/item interactions đúng nguồn. Tiêu chí nhóm: Basket không nhất thiết cần customer ID; personalization cần ID; time split/top-k metrics và cold-start rõ.

| ID | Chức năng | Trạng thái | Giới hạn / việc còn thiếu | Ưu tiên | Giai đoạn |
|---|---|---|---|---|---|

| F23-01 | Frequently bought together/cross-sell/up-sell/association rules | Chưa thấy triển khai | Có order-line đầu vào nhưng chưa có recommender/basket mining | P2 | G9 |

| F23-02 | Collaborative/content-based/hybrid ranking | Chưa thấy triển khai | Module recommendations hiện là business alerts, không phải recommender system | P3 | G10 |

| F23-03 | Next product/personalized ranking/customer segments | Chưa thấy triển khai | Thiếu customer interaction dataset/model evaluation | P3 | G10 |

| F23-04 | Feedback/diversity/cold-start/evaluation/explanation | Chưa thấy triển khai | Chưa có top-k metrics, novelty/diversity hoặc recommender feedback | P3 | G10 |

## §24. Causal analytics và experimentation

Bằng chứng: E00;E04. Nguồn dữ liệu cần: Assignment/exposure, outcome, control và assumptions. Tiêu chí nhóm: Phân biệt mô tả với causal; kiểm thiết kế/overlap/power; không bịa thử nghiệm hoặc tác động.

| ID | Chức năng | Trạng thái | Giới hạn / việc còn thiếu | Ưu tiên | Giai đoạn |
|---|---|---|---|---|---|

| F24-01 | A/B experiment design/assignment/exposure dashboard | Chưa thấy triển khai | Không có experiment entities hoặc traffic assignment | P3 | G10 |

| F24-02 | Significance/CI/impact/DiD/propensity methods | Chưa thấy triển khai | Forecast interval hiện không là causal effect confidence interval | P3 | G10 |

| F24-03 | Promotion uplift/price/heterogeneous treatment effects | Chưa thấy triển khai | Thiếu treatment/control/covariate assumptions và analysis module | P3 | G10 |

| F24-04 | Policy/decision impact evaluation | Chưa thấy triển khai | Chưa có outcome/counterfactual evaluation design | P2 | G7 |

## §25. API và tích hợp

Bằng chứng: E00;E06;E01. Nguồn dữ liệu cần: Contract version, credential scopes, event IDs, webhooks/cursors. Tiêu chí nhóm: Validate/auth từng request; signed webhook/idempotency; compatibility tests và no secret leakage.

| ID | Chức năng | Trạng thái | Giới hạn / việc còn thiếu | Ưu tiên | Giai đoạn |
|---|---|---|---|---|---|

| F25-01 | REST /api/v1, OpenAPI, schemas và validation | Có mã triển khai | Runtime OpenAPI có 46 paths/49 operations; source routers/Pydantic | P0 | BASELINE |

| F25-02 | Errors/pagination/filtering | Có mã triển khai | Core errors/BFF contracts và query bounds hiện hữu | P0 | BASELINE |

| F25-03 | Rate limiting | Có một phần | Có login limiter/AI limiter process-local; chưa có distributed/per-tenant quotas | P1 | G10 |

| F25-04 | Idempotency/retry/background jobs/import-export API | Có mã triển khai | Có trong Sales/Product/Inventory và Reports; không phải mọi resource đều support | P1 | BASELINE |

| F25-05 | API integration keys/webhooks/signing/audit | Chưa thấy triển khai | Session Bearer nội bộ không phải machine API key lifecycle hoặc signed webhooks | P2 | G2 |

| F25-06 | Caching/compatibility contracts | Có một phần | Có schema/test và no-store ở dữ liệu nhạy cảm; chưa có version compatibility suite/cache policy tổng quát | P1 | G1 |

| F25-07 | Event-driven/connector SDK/marketplace/gateway/tracing | Chưa thấy triển khai | Batch thread/worker chưa là event bus/integration platform | P3 | G10 |

## §26. Security Privacy Audit

Bằng chứng: E01;E14;E15. Nguồn dữ liệu cần: Access scope, secret config, retention, threat boundaries. Tiêu chí nhóm: Deny-by-default; check cross-scope; không xem guardrails là bảo đảm tuyệt đối; backup restore thật.

| ID | Chức năng | Trạng thái | Giới hạn / việc còn thiếu | Ưu tiên | Giai đoạn |
|---|---|---|---|---|---|

| F26-01 | Password/session/RBAC/validation/CORS | Có mã triển khai | Có Argon2id, hashed sessions, permissions, controlled CORS/BFF | P0 | BASELINE |

| F26-02 | MFA/ABAC/SSO/RLS/data-scope access reviews | Chưa thấy triển khai | Chưa có enterprise identity/data-scope governance modules | P3 | G10 |

| F26-03 | Secrets/transport/at-rest encryption/privacy | Có một phần | Key server-side/PII-free context có; local HTTP không chứng minh TLS/at-rest encryption hoặc full privacy program | P0 | G10 |

| F26-04 | Login/change/query/approval audit | Có một phần | Có session/import/adjustment/review metadata; chưa có append-only centralized audit/retention | P0 | G9 |

| F26-05 | AI prompt-injection defense và tool authorization | Có một phần | Có context boundaries/tests/limits; chưa có tools để kiểm quyền từng tool và không bảo đảm chống mọi injection | P0 | G8 |

| F26-06 | Backup/restore/retention/incident response | Chưa thấy triển khai | Clean-copy reproduction không tương đương backup/restore/DR test | P0 | G10 |

## §27. MLOps và LLMOps

Bằng chứng: E12;E14. Nguồn dữ liệu cần: Run/dataset/prompt version, metrics, usage/quota. Tiêu chí nhóm: Drift có baseline/window; cost chỉ từ usage/pricing thật; registry/rollback có approval/audit.

| ID | Chức năng | Trạng thái | Giới hạn / việc còn thiếu | Ưu tiên | Giai đoạn |
|---|---|---|---|---|---|

| F27-01 | Run/dataset/model versions, reproducible train và lineage | Có mã triển khai | Gold/model manifests, seeds, runs/checksums và source guards | P1 | BASELINE |

| F27-02 | Experiment tracker/registry/deployment status/rollback | Có một phần | File artifacts/status/previous_pointer có; chưa có full UI registry/experiment manager/manual rollback service | P1 | G4 |

| F27-03 | Automated eval và champion/challenger | Có một phần | Train pipeline tự compare offline; chưa scheduled eval/challenger traffic workflow | P2 | G4 |

| F27-04 | Model/data drift, live performance và retraining schedule | Chưa thấy triển khai | Chưa có actuals joining/monitoring jobs/threshold lifecycle | P2 | G4 |

| F27-05 | Prompt version/template/config | Có một phần | Có prompt trong source và model config; chưa có prompt_version registry/history | P1 | G8 |

| F27-06 | Token usage/cost/usage analytics và request tracing | Có một phần | Có max_output_tokens/timeouts; chưa có persisted usage/cost/trace accounting | P2 | G8 |

| F27-07 | LLM eval/hallucination/groundedness/feedback | Có một phần | Có safety/contract tests; chưa có scored business eval dataset, semantic grounding/numeric consistency eval | P1 | G8 |

| F27-08 | Output schema/cache/fallback | Có một phần | Có response envelope, provider text validation và typed errors; chưa structured provider schema/cache; không fake fallback | P2 | G8 |

## §28. DevOps Observability Reliability

Bằng chứng: E15;E06;E16. Nguồn dữ liệu cần: Runtime/dependency states, resource metrics, backup manifest. Tiêu chí nhóm: Local CI config không thành CI live PASS; đo latency/load và restore thật trong môi trường riêng.

| ID | Chức năng | Trạng thái | Giới hạn / việc còn thiếu | Ưu tiên | Giai đoạn |
|---|---|---|---|---|---|

| F28-01 | Unit/integration/lint/typecheck/build/migrations | Có mã triển khai | Có scripts/tests/Alembic; kết quả full suite gần nhất là evidence RELEASE-26, chưa chạy lại lượt này | P0 | BASELINE |

| F28-02 | Browser E2E và coverage/performance reports | Có một phần | Có browser harness/evidence; .playwright.txt không phải toàn bộ executable suite; chưa performance/load/coverage reports đầy đủ | P1 | G10 |

| F28-03 | CI/CD và Docker deployment | Có một phần | Có ci.yml và compose PostgreSQL; chưa xác minh remote CI, CD hoặc full app image release | P1 | G10 |

| F28-04 | Health/environment management/reproducible release | Có mã triển khai | health/login/openapi 200 mới kiểm; env launcher/release package có | P0 | BASELINE |

| F28-05 | Structured logs/error tracking/latency/infrastructure tracing | Có một phần | Có logger/errors/job states; chưa có telemetry/metrics/traces/error tracking platform | P1 | G10 |

| F28-06 | Scheduled jobs/pipeline/queue monitoring | Có một phần | Có Sales job checkpoint/status; chưa có general scheduler/queue dashboard | P1 | G2 |

| F28-07 | Backups/restore/DR và deployment rollback | Chưa thấy triển khai | Chưa thấy backup coordinator/restore proof/DR exercise | P0 | G10 |

| F28-08 | Security/dependency vulnerability/load testing | Có một phần | Có security-oriented tests; chưa có full automated scanning/load baseline ở CI | P1 | G10 |

## §29. Enterprise SaaS Multi-tenant

Bằng chứng: E00;E01. Nguồn dữ liệu cần: Tenant ownership/isolation và quotas; billing provider nếu chọn. Tiêu chí nhóm: Test cross-tenant mọi read/write/export/AI; namespace không thay tenant; chưa billing provider thì không giả trả tiền.

| ID | Chức năng | Trạng thái | Giới hạn / việc còn thiếu | Ưu tiên | Giai đoạn |
|---|---|---|---|---|---|

| F29-01 | Tenant/org/workspace isolation và configuration | Chưa thấy triển khai | source_namespace là provenance, chưa là tenant/security boundary | P3 | G10 |

| F29-02 | Subscription/billing/usage pricing/quota | Chưa thấy triển khai | Không có plan/billing entitlements/payment provider | P3 | G10 |

| F29-03 | Custom domain/white-label/enterprise SSO | Chưa thấy triển khai | Chưa có hosting/domain/brand-per-tenant configs | P3 | G10 |

| F29-04 | Service levels/export portability/retention/org audit | Có một phần | Có CSV/reproducible package; chưa có tenant lifecycle/SLA/portability bundle | P3 | G10 |

| F29-05 | Multi-region deployment và feature flags theo tenant | Chưa thấy triển khai | Runtime local, chưa có tenant config hoặc multi-region data strategy | P3 | G10 |

## §30. Mobile App

Bằng chứng: E00;E15. Nguồn dữ liệu cần: API/schema ổn định, session/device model, notification scope. Tiêu chí nhóm: React Native/Expo dùng cùng FastAPI; test thiết bị/network/cache riêng; responsive Web không tính là app native.

| ID | Chức năng | Trạng thái | Giới hạn / việc còn thiếu | Ưu tiên | Giai đoạn |
|---|---|---|---|---|---|

| F30-01 | Native mobile auth/dashboard/reports/forecast/assistant | Chưa thấy triển khai | apps/mobile chưa khởi tạo; responsive Web không phải Mobile App | P3 | G10 |

| F30-02 | Push/deep links/decision workflows | Chưa thấy triển khai | Không có device push tokens/native navigation | P3 | G10 |

| F30-03 | Biometric/device management/offline cache | Chưa thấy triển khai | Chưa có native secure storage, biometrics hoặc offline sync policy | P3 | G10 |

| F30-04 | Dùng chung FastAPI contract | Có một phần | API /api/v1 độc lập và Pydantic có; chưa có mobile client compatibility/device tests | P3 | G10 |

## §31. Nghiên cứu và nghiệm thu

Bằng chứng: E16;E12;E08. Nguồn dữ liệu cần: Dataset/protocol versions, seeds, licenses và evidence. Tiêu chí nhóm: Kết quả mới/cũ phân biệt; không suy synthetic thành real performance; tính năng/eval chưa chạy ghi NOT_RUN.

| ID | Chức năng | Trạng thái | Giới hạn / việc còn thiếu | Ưu tiên | Giai đoạn |
|---|---|---|---|---|---|

| F31-01 | Dataset management/provenance/dictionary | Có mã triển khai | Có generator, source namespace/classification, dictionary/manifests/checksums | P1 | BASELINE |

| F31-02 | Experiment history/metrics/baseline/backtest/reproducibility | Có mã triển khai | Có model artifacts, comparison/eval, immutable run và release clean-copy evidence | P1 | BASELINE |

| F31-03 | Leakage checks/error analysis/model limitations | Có mã triển khai | Có target-aware embargo/features/tests và docs limitations; không cam kết hiệu quả doanh nghiệp | P1 | BASELINE |

| F31-04 | AI explanation và decision effectiveness evaluation | Có một phần | Có safety tests/review notes; chưa có benchmark chấm câu trả lời/outcome causal evaluation | P2 | G7 |

| F31-05 | Performance benchmark/test coverage/audit trail | Có một phần | Có suite results và scoped audit; chưa có load benchmark/coverage report/full audit | P1 | G10 |

| F31-06 | Tables/charts/architecture/ADRs/defense walkthrough | Có mã triển khai | Có docs/acceptance và hình/bảng nghiên cứu; không đồng nghĩa báo cáo/slide trường đã hoàn tất | P1 | BASELINE |

