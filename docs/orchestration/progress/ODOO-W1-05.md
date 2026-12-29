# ODOO-W1-05: giữ số lô, ngày sản xuất và hạn dùng trên đường đi của hàng

- **Ngày:** 2026-12-22 (Asia/Ho_Chi_Minh)
- **Phạm vi:** INV-01 trong [ODOO_GAP_AUDIT.md](../../audits/ODOO_GAP_AUDIT.md), mục W1-05 trong [ODOO_ADOPTION_PLAN.md](../../audits/ODOO_ADOPTION_PLAN.md).
- **Trạng thái:** đã triển khai, bản `20261222-odoo-w1-05`, cơ sở dữ liệu `20270102_0066`. Chưa commit, chưa `git push`.
- **Nguồn quy tắc:** Odoo Community 20.0, chỉ đọc mã. Không cài Odoo, không chép mã hay giao diện.
- **Dữ liệu:** `DEMO_SYNTHETIC_DATA`.

## 1. Lỗi đã sửa

| Trước | Sau |
| --- | --- |
| Chuyển kho xong, kho nhận không có lô. Hàng cận hạn được xem như hàng không có hạn và vẫn bán được | Lô, ngày sản xuất, hạn dùng và trạng thái cách ly đi theo hàng |
| Phiếu nhập không ghi được lô | Một dòng nhập ghi được nhiều lô |
| Trả nhà cung cấp trừ lô bất kỳ | Chỉ trừ lô của đúng phiếu nhập đó |
| Khách trả hàng hỏng thì lô không được ghi nhận | Hàng vào kho ở trạng thái cách ly, không bán được |
| Gợi ý nhập hàng và Cố vấn tính cả hàng hết hạn là hàng bán được | Đã loại hàng hết hạn và hàng cách ly |

Lỗi INV-01 được tái hiện trên mã cũ trước khi sửa: 28 test mới trượt trên mã cũ.

## 2. Quy tắc giữ lô

**Xuất chuyển**

- Mặc định lấy lô hết hạn trước (FEFO). Người xuất có thể tự chọn lô.
- Hàng hết hạn hoặc đang cách ly không được xuất.
- Phiếu ghi rõ từng lô đã xuất trong bảng `stock_transfer_line_lots`. Phần không rõ lô được ghi là không rõ lô.

**Nhận chuyển**

- Nhận đủ thì hệ thống tự ghi đúng các lô đã gửi. Nhận một phần mà phiếu có nhiều lô thì phải nhập số lượng từng lô.
- Hàng mất trên đường không xuất hiện ở kho nhận.
- Lô bị cách ly ở nơi gửi trong lúc đang vận chuyển thì đến nơi vẫn cách ly.
- Kho nhận đã có cùng mã lô nhưng khác hạn thì hệ thống từ chối. Mã lô một mình không phải là khóa.

**Trả hàng đang chuyển về nơi gửi**

- Chỉ chi nhánh gửi được làm. Hàng về đúng lô, đúng giá vốn. Phiếu nháp thì hủy thẳng.

**Nhập từ nhà cung cấp**

- Sản phẩm bật "Bắt buộc hạn dùng" thì mọi đơn vị nhận phải có lô và hạn. Thiếu thì không ghi dòng nào của phiếu.
- Công tắc này mặc định tắt cho toàn bộ sản phẩm đang có.

**Khách trả**

- Hàng tốt về lô cũ chỉ khi có bằng chứng xuất từ lô đó. Không rõ thì nhập kho không gắn lô và ghi "(chưa rõ lô)".
- Hàng hỏng vào lô cách ly. Không rõ lô gốc thì tạo lô riêng mã `TRA-…`, không có hạn.

## 3. Số lượng bán được

**Bán được = tồn − đã giữ − hết hạn − cách ly.** Hạn dùng so theo ngày Việt Nam. Hệ thống không tự hủy hàng hết hạn và không tự mở cách ly.

Giá trị tồn vẫn gồm hàng cách ly cho tới khi có chứng từ hủy.

## 4. Quy tắc học từ Odoo

| Quy tắc | Nguồn |
| --- | --- |
| Lô nằm trên từng dòng dịch chuyển, không nằm trên phiếu | [`stock_move_line.py`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/stock/models/stock_move_line.py#L50) |
| Tồn tách theo lô ở mỗi vị trí | [`stock_quant.py`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/stock/models/stock_quant.py#L1078) |
| Hàng quá hạn bị loại khi giữ hàng | [`product_expiry/stock_quant.py`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/product_expiry/models/stock_quant.py#L30-L36) |

Khác Odoo: hệ thống này không tạo vị trí ảo cho hàng đang chuyển và cho phép tồn không rõ lô.

## 5. File chính và migration

| Nhóm | File |
| --- | --- |
| Migration | `20270102_0066_lots_travel_with_goods.py`: thêm một bảng và các cột tùy chọn. Phiếu đang vận chuyển chỉ được ghép lô khi sổ lô cũ có bằng chứng |
| API | `inventory/lot_flow.py` (mới), `inventory/{lot_models,lot_schemas,lot_service,models,schemas,service,router}.py`, `purchasing/*`, `products/*`, `commerce/fulfillment_service.py`, `finance/service.py`, `replenishment/service.py`, `advisor/service.py` |
| Web | `inventory/lot-parts.tsx`, `inventory-transfer-dispatch-panel.tsx`, `purchasing/receipt-lots-editor.tsx` (mới), cùng các màn kho, mua hàng, sản phẩm |
| Đối soát | `scripts/list_lot_reconciliation.py`, chỉ đọc |

Cửa hàng trực tuyến không đổi mã.

## 6. Kiểm thử

| Bộ | Kết quả |
| --- | --- |
| Test mới về lô | 30/30 đạt trên PostgreSQL thật |
| Toàn bộ API | 656/672 đạt, 16 trượt |
| Web | Kiểu dữ liệu và bản dựng đạt; lint 0 lỗi, 7 cảnh báo cũ; unit 161/162 |

- 15 ca API và 1 ca web trượt đều có từ trước, đúng danh sách ở mục 7 của [ODOO-W1-03.md](ODOO-W1-03.md).
- Ca API còn lại (`test_last_admin_invariant…`) trượt do máy quá tải và đạt khi chạy riêng.
- Vài kết quả mong đợi trong hai file test cũ đã đổi vì quy tắc hàng hỏng đổi: trước đây hàng hỏng không vào kho, nay vào kho ở trạng thái cách ly.

**Trình duyệt, dữ liệu cô lập, máy tính và điện thoại:** xuất theo lô, nhận từng phần theo lô, trả hàng về nơi gửi, nhập có lô và hạn, trả nhà cung cấp, công tắc hạn dùng. Không tràn ngang.

**Ảnh:** [xuất theo lô](../evidence/odoo_w1_05/xuat-chuyen-theo-lo.jpg) · [nhận từng phần, điện thoại](../evidence/odoo_w1_05/nhan-tung-phan-dien-thoai.jpg) · [trả về nơi gửi](../evidence/odoo_w1_05/tra-hang-ve-noi-gui.jpg) · [nhập có lô](../evidence/odoo_w1_05/nhap-hang-co-lo-han.jpg) · [trả nhà cung cấp](../evidence/odoo_w1_05/tra-nha-cung-cap.jpg) · [lô trong tồn kho](../evidence/odoo_w1_05/lo-trong-ton-kho.jpg)

## 7. Triển khai

- **Địa chỉ:** `https://retail.ducnamdev.site`. Cửa hàng giữ bản `20261222-odoo-w1-02`.
- **Sao lưu:** `D:\RetailBackups\pre_20261222-odoo-w1-05\retail_decision_ai.dump`, khớp mã băm, khôi phục thử được.
- **Diễn tập trên bản sao:** migration lên, xuống, lên đạt; bản cũ đọc được dữ liệu sau khi hạ.
- **Dữ liệu trước và sau không đổi:** 4.500 đơn, 20.806 dòng, 2.453.812.960 ₫ đã thu, 3.671.875 đơn vị tồn, 32.578 dòng sổ kho.
- **Truy cập:** 7 trang nội bộ khi chưa đăng nhập đều về `/login`; API chưa đăng nhập trả 401; cửa hàng trả 200.
- **Đọc thử trong API trên máy chủ, kết nối chỉ đọc:** tồn kho, lô, phiếu chuyển, bổ sung hàng, hạn dùng của Cố vấn và tệp Excel tồn kho đều trả 200. Trang tổng Cố vấn không kiểm tra được bằng cách này, vì trang có ghi nhật ký khi mở.
- **Nhật ký:** không có lỗi 500.
- **Chưa kiểm tra trên máy chủ:** thao tác ghi sau đăng nhập, vì sẽ tạo chứng từ kho thật.

### Dữ liệu cũ không rõ lô

Máy chủ hiện **không có lô nào** và **791 dòng phiếu chuyển cũ** đã gửi mà không ghi lô, nằm trong 7 phiếu từ kho trung tâm. Hệ thống không đoán lô cho chúng. Danh sách đầy đủ: `D:\RetailBackups\pre_20261222-odoo-w1-05\doi_soat_lo.json` trên máy chủ. Người phụ trách kho cần kiểm đếm và nhập lô bằng chức năng nhập lô sẵn có.

### Quay lui

W1-06 đã triển khai sau gói này nên phải quay lui W1-06 trước. Sau đó:

```powershell
docker exec retail_ai_api python -m alembic downgrade 20270101_0065
```

```powershell
docker compose -p infra --env-file C:\Deploy\retail-decision-ai\.env.deploy.local -f D:\RetailReleases\20261222-odoo-w1-04b\retail-decision-ai-source\infra\compose.deploy.yml -f D:\RetailReleases\20261222-odoo-w1-04b\retail-decision-ai-source\infra\compose.release.override.yml -f C:\ProgramData\RetailDecisionAI\performance\compose.performance.override.yml up -d --no-deps --no-build --force-recreate api web
```

Không khôi phục từ bản sao lưu, vì sẽ mất giao dịch mới.

## 8. Giới hạn còn lại

- Bán tại quầy và online chưa bắt buộc chọn lô; hệ thống tự lấy theo hạn dùng.
- Kiểm kê theo lô (INV-02) và khóa đồng bộ bảng tổng hợp (INV-03) chưa làm.
- Các quy tắc cần doanh nghiệp xác nhận nằm ở mục 38 của [UNCONFIRMED_REQUIREMENTS.md](../../UNCONFIRMED_REQUIREMENTS.md).

## 9. Chuẩn bị cho W1-06

Hoàn tiền tách khỏi nhập kho: hàng đã nhận lại theo quy tắc ở trên không được nhập thêm lần nữa khi gửi lại lệnh hoàn.
