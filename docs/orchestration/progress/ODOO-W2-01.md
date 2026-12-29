# ODOO-W2-01: mở lại nhận hàng qua điều chuyển và đặt trước

- **Ngày:** 2026-12-23 (Asia/Ho_Chi_Minh)
- **Phạm vi:** ON-03, ON-04 và RISK-05 trong [ODOO_GAP_AUDIT.md](../../audits/ODOO_GAP_AUDIT.md), mục W2-01 trong [ODOO_ADOPTION_PLAN.md](../../audits/ODOO_ADOPTION_PLAN.md).
- **Trạng thái:** `DEPLOYED_AND_PUBLIC_VERIFIED`, chưa commit, chưa `git push`
- **Dữ liệu:** `DEMO_SYNTHETIC_DATA`. Không tạo đơn, phiếu chuyển hay thanh toán nào trên máy chủ thật.

**Tiến độ:** 7/7 mốc xong: xác minh và máy trạng thái; lịch hẹn; giữ hàng, điều chuyển, nhận hàng; xuất bán và giá vốn; giao diện; kiểm thử; mở tính năng và phát hành.

## 1. Ba lỗi và cách xử lý

| Mã | Trước đây | Bây giờ |
| --- | --- | --- |
| ON-03 | Đơn điều chuyển, đặt trước hoàn tất mà kho không giảm | Hàng rời kho đúng một lần, lúc mã nhận hàng được xác nhận, cùng giao dịch với việc hoàn tất đơn |
| ON-04 | Khách không trả lời được lịch, không trả được tiền, phiếu chuyển bị kẹt | Đi hết từ gửi yêu cầu, chốt lịch, trả tiền, chuyển hàng tới bàn giao trên giao diện |
| RISK-05 | Lịch cũ vẫn được chấp nhận; từ chối lịch thì đơn đứng yên | Chỉ lịch đang mở được trả lời, lịch cũ trả 409; từ chối thì đơn quay về chờ lịch mới |

## 2. Máy trạng thái

Ba việc được tách riêng: đơn **cần** bao nhiêu, bao nhiêu đang **trên đường**, bao nhiêu đang **giữ** tại một cửa hàng. Chỉ hàng đang giữ tại cửa hàng nhận mới bàn giao được.

### Nhận tại quầy và giao hàng (không đổi)

| Bước | Ai làm | Điều kiện tiền | Hàng ở đâu | Giữ | Xuất kho, giá vốn |
| --- | --- | --- | --- | --- | --- |
| Đặt hàng | Khách | Chưa trả | Cửa hàng xử lý | Giữ 15 phút | Chưa |
| Thu tiền | Nhân viên đối soát hoặc cổng thanh toán | Đủ tiền | Cửa hàng xử lý | Kết thúc giữ | **Xuất và ghi giá vốn tại đây** |
| Chuẩn bị, bàn giao | Cửa hàng, đơn vị giao | Đã trả | Để riêng cho khách | Không cần | Đã ghi |

### Nhận qua điều chuyển (`TRANSFER_PICKUP`)

| Bước | Trạng thái đơn / thanh toán / chuẩn bị | Ai làm | Hàng ở đâu | Giữ cho đơn | Xuất bán | Hủy hoặc lỗi |
| --- | --- | --- | --- | --- | --- | --- |
| Gửi yêu cầu | `DRAFT_PREORDER` / `NOT_PAYABLE_YET` / `WAITING_STOCK_TRANSFER` | Khách | Nơi khác | Chưa | Chưa | Hủy ngay, không có tiền để hoàn |
| Gửi lịch hẹn | `AWAITING_CUSTOMER_ACCEPT` | Cửa hàng nhận | Nơi gửi còn đủ | Chưa | Chưa | Không nơi nào đủ hàng: 409 |
| Đồng ý lịch | `AWAITING_PAYMENT` / `UNPAID` | Khách | Nơi gửi | **Giữ tại nơi gửi** tới hết hạn thanh toán | Chưa | Hết hạn: nhả hàng, đơn `EXPIRED` |
| Thu tiền | `CONFIRMED` / `PAID` | Người đối soát | Nơi gửi | Giữ tiếp, không còn hạn 15 phút | Chưa | Tiền đến muộn: vào đối soát, không mở lại đơn |
| Lập phiếu chuyển | như trên, phiếu nháp | Người có quyền tại **nơi gửi** và nơi nhận | Nơi gửi | Giữ | Chưa | Hủy phiếu nháp, chọn nơi khác |
| Xuất phiếu | phiếu `IN_TRANSIT` | Nơi gửi | Trên đường | Phần giữ kết thúc cùng lúc hàng rời kho | Chưa, đây là chuyển kho | Gọi hàng về: giữ lại tại nơi gửi |
| Nhận hàng | `PREPARING` khi đủ | Nơi nhận | Cửa hàng nhận | **Giữ tại cửa hàng nhận** trong cùng giao dịch nhận | Chưa | Nhận thiếu: đơn vẫn chờ phần còn lại |
| Báo sẵn sàng | `READY_FOR_PICKUP` | Cửa hàng nhận | Cửa hàng nhận | Kiểm tra lại đủ và còn dùng được | Chưa | Hết hạn, cách ly: từ chối, quay về chờ bổ sung |
| Bàn giao | `COMPLETED` / `PAID` / `PICKED_UP` | Cửa hàng nhận, bằng mã của khách | Khách | Kết thúc | **Xuất, ghi giá vốn, lô và sự kiện báo cáo** | Mã sai quá 5 lần bị khóa; mã dùng lại bị từ chối |

### Đặt trước (`PREORDER_PICKUP`)

Giống bảng trên, khác ở nguồn hàng:

| Bước | Trạng thái | Giữ cho đơn |
| --- | --- | --- |
| Từ gửi yêu cầu tới thu tiền | `DRAFT_PREORDER` → `AWAITING_CUSTOMER_ACCEPT` → `AWAITING_PAYMENT` → `CONFIRMED` / `WAITING_PREORDER_SUPPLY` | Không giữ, vì chưa có hàng. Hàng dự kiến không được tính là bán được |
| Hàng về, từ phiếu nhập mua hoặc phiếu chuyển kho thường | Đủ hàng thì `PREPARING` | Giữ ngay trong giao dịch nhận hàng, đơn có trước được trước |
| Báo sẵn sàng, bàn giao | Như điều chuyển | Như điều chuyển |

### Quy tắc bất biến

1. Mỗi đơn xuất kho đúng một lần. Xuất phiếu chuyển và nhận phiếu chuyển không phải là bán.
2. Đơn không thể hoàn tất khi thiếu dù chỉ một đơn vị gốc đang giữ tại cửa hàng nhận.
3. Mỗi đơn có nhiều nhất một lịch đang chờ trả lời. Gửi lịch mới thì lịch cũ hết hiệu lực.
4. Đã trả tiền không có nghĩa là đã giao.
5. Đơn đã hủy hoặc hết hạn không tự mở lại khi tiền đến.
6. Hủy đơn khi hàng đang trên đường không cộng hàng vào kho nào. Hàng thành tồn thường khi có người nhận hoặc gọi về.
7. Thứ tự khóa: đơn theo mã tăng dần → phiếu → số tồn.

## 3. Lịch hẹn

- Mỗi lịch có mã, số lần gửi, giờ hẹn, hạn trả lời, người gửi và kết quả: đồng ý, chờ ngày khác, muốn hủy, bị thay thế, quá hạn.
- Khách có hai lựa chọn khác nhau: **Chờ ngày khác** (đơn giữ nguyên, cửa hàng gửi lịch mới) và **Hủy đơn** (đi theo luồng hủy đã có).
- Bấm lại cùng câu trả lời không tạo thêm gì. Hai câu trả lời cùng lúc chỉ một câu có hiệu lực.
- Hạn trả lời mặc định 48 giờ, không muộn hơn giờ hẹn. Đổi bằng `COMMERCE_SCHEDULE_RESPONSE_HOURS`.
- Đơn đã trả tiền vẫn đổi được lịch. Khách không đồng ý thì giữ lịch đã chốt.
- Giờ lưu theo UTC, hiển thị theo giờ Việt Nam.

## 4. Học từ Odoo

Đọc mã Odoo Community 20.0 tại commit `5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9`. Không chép mã hay giao diện.

| Quy tắc của Odoo | Nguồn | Áp dụng |
| --- | --- | --- |
| Bước sau chỉ lấy được hàng mà bước trước đã đưa tới | [`stock_move.py` `_action_assign`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/stock/models/stock_move.py#L2141) | Đơn chỉ bàn giao hàng đã nhận và giữ tại cửa hàng nhận |
| Có một phần hàng thì ghi là có một phần, không coi là đủ | cùng hàm trên | Nhận thiếu thì đơn vẫn chờ |
| Hàng về thì gán ngay cho nhu cầu đang chờ | [`_trigger_assign`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/stock/models/stock_move.py#L2768) | Nhập mua và nhận chuyển kho giữ hàng cho đơn chờ trong cùng giao dịch |
| Phiếu đã hoàn tất không hủy được, phải làm phiếu trả | [`_action_cancel`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/stock/models/stock_move.py#L2280) | Hủy đơn khi hàng đã rời kho không hoàn tác phiếu chuyển |
| Ngày cam kết với khách tách khỏi ngày dự kiến | [`sale_order.py` `commitment_date`](https://github.com/odoo/odoo/blob/5bfc0abd80aaeb2bc1b2c6639da3fbc22db927b9/addons/sale_stock/models/sale_order.py) | Lịch đề xuất tách khỏi lịch đã chốt |

Khác Odoo: khách phải đồng ý lịch thì mới mở thanh toán, và nơi gửi giữ hàng ngay lúc đó.

## 5. File

- **Migration:** `20270104_0068_scheduled_pickup_orders.py`: thêm cột cho lịch hẹn, phiếu chuyển và phần giữ hàng; mỗi đơn chỉ một lịch đang mở. Không sửa dữ liệu cũ. Hạ migration bị từ chối khi còn đơn đang dở.
- **API:** `commerce/scheduled_pickup.py` (mới) và các dịch vụ đơn, thanh toán, kho, mua hàng gọi vào nó. Phiếu chuyển vẫn được ghi bằng `create_transfer_in_tx` của W1-11.
- **Quản trị:** `order-fulfillment-panel.tsx`, `fulfillment-helpers.ts` (mới), `orders-panel.tsx`, màn chuyển kho mở thẳng tới phiếu.
- **Cửa hàng:** `scheduled-pickup-card.tsx`, `scheduled-pickup.ts` (mới), trang thanh toán, đơn hàng, sản phẩm.
- **Đối soát:** `scripts/list_commerce_reconciliation.py` thêm ba mục: đơn hoàn tất nhưng số xuất kho không khớp, hàng còn trên đường của đơn đã đóng, đơn đã trả tiền quá ngày hẹn.
- **Test:** `test_scheduled_pickup_reproduction.py`, `test_scheduled_pickup_flows.py` và hai file test giao diện (mới).

## 6. Kiểm thử

**API:** 868 test, 853 đạt, 15 trượt. Cả 15 đều nằm trong danh sách lỗi cũ đã ghi từ các gói trước; không có test nào trượt thêm. Không test nào bị bỏ qua hay hạ điều kiện để qua.

Test cũ `test_new_preorder_and_transfer_orders_are_refused` trước đây dựa vào việc hai hình thức đang đóng sẵn. Nay test tự đóng công tắc rồi kiểm tra như cũ, các điều kiện giữ nguyên.

| Yêu cầu | Kết quả |
| --- | --- |
| Hai luồng đi trọn từ yêu cầu tới bàn giao | Đạt |
| Bấm lặp và bấm cùng lúc: đồng ý lịch, lập, xuất, nhận phiếu, bàn giao | Đạt, mỗi việc xảy ra một lần |
| Lịch cũ, bị thay, quá hạn; từ chối có bước tiếp theo | Đạt |
| Hủy khi chưa trả tiền; hủy khi hàng đang trên đường | Đạt, không sinh hoàn tiền giả hay tồn ảo |
| Khách khác hoặc quầy không lấy được hàng đang giữ | Đạt |
| Nhận thiếu, hết hạn, cách ly thì không hoàn tất được | Đạt |
| Quy cách thùng trừ đúng đơn vị gốc; giá vốn, lô, báo cáo đúng | Đạt |
| Mã nhận hàng dùng một lần, đúng chi nhánh; thiếu quyền bị từ chối ở API | Đạt |
| Tiền đến muộn không mở lại đơn đã hủy | Đạt |
| Nhận tại quầy và giao hàng không đổi | Đạt |
| Đối soát tìm ra đơn hoàn tất mà không xuất kho | Đạt |

**Lỗi sản phẩm phát hiện khi kiểm thử, có từ trước:** tài khoản mới gửi hai yêu cầu đầu tiên cùng lúc thì một yêu cầu bị 503. Đã sửa ở `tenant/context.py`, kèm test `test_first_requests_together.py` (mã cũ trượt, mã mới đạt).

**Giao diện:** kiểm tra kiểu, lint và dựng bản chạy đều đạt cho cả hai ứng dụng. Test cửa hàng 31/31. Test quản trị 172/173; test trượt là `validateProductFormValues`, đã trượt từ W1-01.

**Trình duyệt, trên dữ liệu cô lập:** luồng điều chuyển ở khổ máy tính, luồng đặt trước ở khổ điện thoại, cả hai từ gửi yêu cầu tới bàn giao. Không tràn ngang. Lỗi duy nhất ghi nhận là 503 của dự báo, vì môi trường thử chưa có mô hình.

| Bước | Điều chuyển | Đặt trước |
| --- | --- | --- |
| Khách chọn hình thức | [ảnh](../../screenshots/odoo-w2-01/transfer-03-chon.png) | [ảnh](../../screenshots/odoo-w2-01/preorder-03-chon.png) |
| Khách trả lời lịch | [ảnh](../../screenshots/odoo-w2-01/transfer-08-traloi.png) | [ảnh](../../screenshots/odoo-w2-01/preorder-08-traloi.png) |
| Chờ hàng | [ảnh](../../screenshots/odoo-w2-01/transfer-14-phieu.png) | [ảnh](../../screenshots/odoo-w2-01/preorder-13-cho.png) |
| Nhân viên xử lý | [ảnh](../../screenshots/odoo-w2-01/transfer-11-nv-datra.png) | [ảnh](../../screenshots/odoo-w2-01/preorder-16-nv-ma.png) |
| Đã bàn giao | [ảnh](../../screenshots/odoo-w2-01/transfer-17-nv-xong.png) | [ảnh](../../screenshots/odoo-w2-01/preorder-18-nv-mobile.png) |

**Trên bản sao dữ liệu máy chủ:** migration lên, xuống rồi lên lại đều đạt. Hai đơn thử đi trọn luồng: lịch cũ trả 409, mã dùng lại trả 409, mỗi đơn xuất kho đúng một lần 2 đơn vị và có một dòng giá vốn.

## 7. Triển khai

- **Địa chỉ:** `https://retail.ducnamdev.site` và `https://shop.ducnamdev.site`. API, web và cửa hàng đều là bản `20261224-odoo-w2-01`, Alembic `20270104_0068`.
- **Hai hình thức đã mở** tại công tắc duy nhất `OPEN_FULFILLMENT_MODES`. Danh mục, giỏ hàng và trang thanh toán đều đọc theo đó.
- **Hiện khách chưa gặp hai lựa chọn này,** do dữ liệu:
  - Điều chuyển chỉ hiện khi cửa hàng thiếu hàng. Mọi cửa hàng đang còn nhiều hơn mức mua tối đa của một đơn.
  - Đặt trước chỉ hiện với sản phẩm được bật cho đặt trước. Hiện chưa sản phẩm nào bật; bật ở phần nội dung sản phẩm trong Quản trị Website.
- **Trước khi phát hành:** máy chủ không có đơn nào thuộc hai hình thức và không có phiếu chuyển nào gắn với đơn, nên không cần chuyển đổi dữ liệu cũ.
- **Sao lưu:** `D:\RetailBackups\pre_20261224-odoo-w2-01\retail_decision_ai.dump`, khớp mã băm, khôi phục thử được. Bản sao dùng để thử đã xóa.
- **Dữ liệu trước và sau không đổi:** 4.500 đơn, 20.806 dòng, 2.453.812.960 ₫ đã thu, 3.671.875 đơn vị tồn, 32.578 dòng sổ kho.
- **Trên máy chủ thật, chỉ đọc:** trang đăng nhập, danh mục, đơn hàng trả 200; vào `/dashboard` khi chưa đăng nhập bị chuyển về đăng nhập; các API đơn, phiếu chuyển và lịch hẹn trả 401 khi chưa đăng nhập. Đối soát không có mục nào cần xử lý.
- **Sức khỏe:** không có lỗi 5xx, nhật ký không có khóa bí mật, không dịch vụ nào khác bị khởi động lại, 9router vẫn chạy, VNPAY vẫn tắt.
- **Chỉ nghiệm thu trên dữ liệu cô lập và bản sao:** đặt đơn, chốt lịch, trả tiền, chuyển hàng, bàn giao. Không làm các bước này trên máy chủ thật.

### Quay lui

Muốn dừng nhận đơn mới mà vẫn xử lý đơn đang có: bỏ hình thức đó khỏi `OPEN_FULFILLMENT_MODES` và phát hành lại API. Đây là cách nên dùng khi đã có đơn thật.

Muốn về bản trước, hạ migration trước. Lệnh này giữ giao dịch mới và từ chối chạy nếu còn đơn đang giữ hàng, kèm mã đơn cần xử lý:

```powershell
docker exec retail_ai_api python -m alembic downgrade 20270103_0067
```

```powershell
docker compose -p infra --env-file C:\Deploy\retail-decision-ai\.env.deploy.local -f D:\RetailReleases\20261223-odoo-w1-11b\retail-decision-ai-source\infra\compose.deploy.yml -f D:\RetailReleases\20261223-odoo-w1-11b\retail-decision-ai-source\infra\compose.release.override.yml -f C:\ProgramData\RetailDecisionAI\performance\compose.performance.override.yml up -d --no-deps --no-build --force-recreate api web storefront
```

Sau đó chép `current-release.pre.json` trong thư mục sao lưu về `C:\Deploy\retail-decision-ai\current-release.json`. Không khôi phục bản sao lưu đè lên giao dịch mới.

## 8. Còn lại

- Nhân viên chưa hủy thay được đơn đã trả tiền. Khách gửi yêu cầu hủy, cửa hàng duyệt theo luồng W1-01.
- Hệ thống không tự hủy đơn đã trả tiền khi khách không đến lấy. Đơn chuyển sang "quá hạn nhận", hàng vẫn giữ cho tới khi có người xử lý.
- Hàng mất trên đường xử lý bằng chức năng chênh lệch của phiếu chuyển. Phần còn thiếu của đơn lập phiếu chuyển bổ sung được.
- Hàng nhập về chia cho đơn đặt trước theo thứ tự đơn, chưa có cách ưu tiên một đơn cụ thể.
- Quy tắc chưa được doanh nghiệp xác nhận: mục 43 trong [UNCONFIRMED_REQUIREMENTS.md](../../UNCONFIRMED_REQUIREMENTS.md).

**Chuẩn bị cho W2-02** (tiền thừa, thiếu, hoàn một phần): đơn trả thiếu hoặc thừa hiện dừng ở trạng thái cần xem xét. Cần chốt mức chênh được bỏ qua, ai duyệt, và cách hoàn phần thừa mà không hủy đơn. Với hai hình thức này còn phải quyết định có giữ hàng trong lúc chờ khách trả nốt hay không.
