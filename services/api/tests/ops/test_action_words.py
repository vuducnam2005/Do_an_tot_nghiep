"""The action log is read by store and head-office managers, so no code may reach it."""

import pytest

from app.modules.ops.key_data import _in_words, _topic


@pytest.mark.parametrize(
    ("written", "shown"),
    [
        (
            "Cập nhật tài khoản admin (vai trò branch_manager, hoạt động=True, phạm vi=SCOPED).",
            "Cập nhật tài khoản admin (vai trò quản lý cơ sở, đang hoạt động, theo cơ sở).",
        ),
        ("Chuyển trạng thái chương trình SALE-ACTIVE: PAUSED -> ACTIVE.", "Chuyển trạng thái chương trình SALE-ACTIVE: tạm dừng → đang chạy."),
        ("Đối soát phiếu chốt sổ ngày 2026-12-24: VERIFIED.", "Đối soát phiếu chốt sổ ngày 24/12/2026: khớp."),
        ("Chênh lệch -20000.00 ₫.", "Chênh lệch -20.000 ₫."),
        ("Chênh lệch 1250000 ₫, đã thu 1.250.000 ₫.", "Chênh lệch 1.250.000 ₫, đã thu 1.250.000 ₫."),
        ("Ban hành CS-20261225-089636: Giữ nề nếp.", "Ban hành CS-20261225-089636: Giữ nề nếp."),
        (
            "Tổng công ty xử lý đề xuất breq_6943643b1410a6ea (Cơ sở Phố Xốm): APPROVED.",
            "Tổng công ty xử lý đề xuất của Cơ sở Phố Xốm: đã duyệt.",
        ),
        (
            "Cơ sở Phố Xốm gửi đề xuất nhập thêm hàng: Nhập thêm hàng: 1.200 gói mì.",
            "Cơ sở Phố Xốm gửi đề xuất nhập thêm hàng: 1.200 gói mì.",
        ),
    ],
)
def test_codes_are_put_into_words(written: str, shown: str) -> None:
    assert _in_words(written) == shown


def test_each_action_lands_under_its_topic() -> None:
    assert _topic("BRANCH_CLOSING_SUBMITTED") == "MONEY"
    assert _topic("BRANCH_REQUEST_DECIDED") == "DECISION"
    assert _topic("BRANCH_STAFF_CREATED") == "ACCOUNT"
    assert _topic("POLICY_DIRECTIVE_ISSUED") == "DECISION"
    assert _topic("STOCKTAKE_APPLIED") == "STOCK"
