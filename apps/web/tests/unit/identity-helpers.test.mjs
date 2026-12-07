import assert from "node:assert/strict";
import test from "node:test";
import {
  getAbacActionLabelVi,
  getAbacDomainLabelVi,
  getAbacEffectMetaVi,
  getAccessRequestTypeLabelVi,
  getAccessStatusMetaVi,
  getAuthMethodLabelVi,
  getRecoveryModeLabelVi,
  getSelfRegModeLabelVi,
  validateEmailInputVi,
} from "../../src/components/settings/identity-helpers.ts";

test("IDENTITY-68 identity-helpers map policies, access statuses, ABAC rules, and auth methods cleanly", () => {
  assert.equal(getSelfRegModeLabelVi("APPROVAL_REQUIRED"), "Cho phép gửi đơn chờ duyệt");
  assert.equal(getSelfRegModeLabelVi("DISABLED_ADMIN_ONLY"), "Chỉ quản trị viên tạo tài khoản");

  assert.equal(getRecoveryModeLabelVi("SMTP_EMAIL_AND_ADMIN"), "Qua hộp thư cấu hình & quản trị viên");
  assert.equal(getRecoveryModeLabelVi("CONTROLLED_ADMIN_HANDOFF"), "Quản trị viên cấp mã một lần");

  assert.equal(getAccessRequestTypeLabelVi("ROLE_ELEVATION"), "Nâng cấp vai trò");
  assert.equal(getAccessRequestTypeLabelVi("LOCATION_SCOPE"), "Mở rộng phạm vi đơn vị");
  assert.equal(getAccessRequestTypeLabelVi("ABAC_EXCEPTION"), "Ngoại lệ quy tắc bảo mật");

  assert.deepEqual(getAccessStatusMetaVi("APPROVED"), { label: "Đã phê duyệt", variant: "success" });
  assert.deepEqual(getAccessStatusMetaVi("REJECTED"), { label: "Từ chối", variant: "danger" });
  assert.deepEqual(getAccessStatusMetaVi("REVOKED"), { label: "Đã thu hồi", variant: "neutral" });
  assert.deepEqual(getAccessStatusMetaVi("PENDING"), { label: "Chờ phê duyệt", variant: "warning" });

  assert.deepEqual(getAbacEffectMetaVi("ALLOW"), { label: "Cho phép", variant: "success" });
  assert.deepEqual(getAbacEffectMetaVi("DENY"), { label: "Chặn", variant: "danger" });
  assert.equal(getAbacDomainLabelVi("REPORTS_EXPORT"), "Xuất báo cáo & nhật ký");
  assert.equal(getAbacDomainLabelVi("SENSITIVE_PII"), "Thông tin liên hệ khách hàng");
  assert.equal(getAbacActionLabelVi("EXPORT"), "Xuất tệp");

  assert.equal(getAuthMethodLabelVi("OIDC_GOOGLE+MFA"), "Google + Xác thực hai bước");
  assert.equal(getAuthMethodLabelVi("OIDC_MICROSOFT"), "Đăng nhập Microsoft");
  assert.equal(getAuthMethodLabelVi("PASSWORD+MFA"), "Mật khẩu + Xác thực hai bước");
  assert.equal(getAuthMethodLabelVi("PASSWORD"), "Mật khẩu nội bộ");

  assert.equal(validateEmailInputVi(""), null);
  assert.equal(validateEmailInputVi("analyst@company.vn"), null);
  assert.equal(validateEmailInputVi("invalid-email"), "Địa chỉ thư điện tử không đúng định dạng.");
});
