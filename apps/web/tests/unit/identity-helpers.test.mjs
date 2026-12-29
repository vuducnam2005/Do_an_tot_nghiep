import assert from "node:assert/strict";
import test from "node:test";
import { validateEmailInputVi } from "../../src/components/settings/identity-helpers.ts";

test("an email is checked before it is sent, and an empty box is allowed", () => {
  assert.equal(validateEmailInputVi(""), null);
  assert.equal(validateEmailInputVi("analyst@company.vn"), null);
  assert.equal(validateEmailInputVi("invalid-email"), "Email không đúng định dạng.");
});
