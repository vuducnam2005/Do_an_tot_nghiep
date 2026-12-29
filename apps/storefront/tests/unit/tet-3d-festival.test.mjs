import test from "node:test";
import assert from "node:assert/strict";
import {
  CAMERA_FOCAL,
  depthAlpha,
  faceSprite,
  fibonacciSphere,
  glintStrength,
  panForX,
  perspectiveScale,
  tiltedRing,
} from "../../src/lib/tet-3d-math.ts";
import { DINH_MUI_NEW_YEAR_MS, countdownToNewYear, twoDigits } from "../../src/lib/tet-lunar-new-year.ts";
import {
  LIXI_ENVELOPES,
  canStillClaim,
  envelopeAtFront,
  pickLuckyVoucher,
  ringAngleFor,
  settledRingAngle,
} from "../../src/lib/tet-lixi.ts";
import { tetStampFor } from "../../src/lib/tet-products.ts";

const near = (actual, expected, slack = 1e-9) => assert.ok(Math.abs(actual - expected) <= slack, `${actual} ~ ${expected}`);
const facing = (pitch, yaw, roll) => faceSprite(pitch, yaw, roll, { a: 0, b: 0, c: 0, d: 0, e: 0, f: 0, nz: 0 });

test("the camera shows near things larger and brighter, and never divides by zero", () => {
  near(perspectiveScale(0), 1);
  near(perspectiveScale(-220), 620 / 400);
  near(perspectiveScale(520), 620 / 1140);
  assert.ok(perspectiveScale(-CAMERA_FOCAL) < 6);
  assert.ok(perspectiveScale(-5000) > 0);
  assert.ok(depthAlpha(-200) > depthAlpha(0) && depthAlpha(0) > depthAlpha(300));
  assert.ok(depthAlpha(-600) <= 1 && depthAlpha(9000) >= 0.35);
});

test("firework sparks cover a whole ball evenly, not a flat circle", () => {
  const sphere = fibonacciSphere(60);
  assert.equal(sphere.length, 60);
  for (const v of sphere) near(Math.hypot(v.x, v.y, v.z), 1, 1e-9);
  for (const axis of ["x", "y", "z"]) near(sphere.reduce((sum, v) => sum + v[axis], 0) / 60, 0, 0.03);
  const towardsViewer = sphere.filter((v) => v.z < 0).length;
  assert.ok(towardsViewer >= 26 && towardsViewer <= 34, `${towardsViewer} of 60`);
});

test("the Saturn ring is a flat circle tipped by 32 degrees", () => {
  const tilt = (32 * Math.PI) / 180;
  const ring = tiltedRing(48, tilt, 0.2);
  for (const v of ring) near(Math.hypot(v.x, v.y, v.z), 1, 1e-9);
  // Without the lean, every point lies in the plane y * cos(tilt) = z * sin(tilt).
  for (const v of tiltedRing(48, tilt)) near(v.y * Math.cos(tilt) - v.z * Math.sin(tilt), 0, 1e-9);
});

test("a petal turns over: front, edge on, back", () => {
  const front = facing(0, 0, 0);
  assert.deepEqual([front.a, front.d, front.nz], [1, 1, 1]);
  near(facing(Math.PI / 2, 0, 0).nz, 0);
  near(facing(Math.PI, 0, 0).nz, -1);
  // The drawn area is the cosine of the angle to the viewer, whatever the rotation.
  for (const [pitch, yaw, roll] of [[0.4, 0.9, 1.2], [2.1, -0.7, 0.3], [-1.3, 2.6, -2]]) {
    const f = facing(pitch, yaw, roll);
    near(f.a * f.d - f.b * f.c, f.nz);
    near(f.nz, Math.cos(pitch) * Math.cos(yaw));
    near(f.e ** 2 + f.f ** 2 + f.nz ** 2, 1);
  }
});

test("sunlight glints only when a face looks at the viewer", () => {
  assert.equal(glintStrength(0.86), 0);
  assert.equal(glintStrength(-1), 0);
  assert.equal(glintStrength(1), 1);
  assert.ok(glintStrength(0.95) > glintStrength(0.9));
});

test("sound follows the place on screen and stays within 0.85 to each side", () => {
  near(panForX(0, 1440), -0.85);
  near(panForX(720, 1440), 0);
  near(panForX(1440, 1440), 0.85);
  assert.equal(panForX(9000, 1440), 0.85);
  assert.equal(panForX(100, 0), 0);
  assert.equal(panForX(Number.NaN, 1440), 0);
});

test("the countdown ends at midnight of 6 February 2027 in Vietnam", () => {
  assert.equal(new Date(DINH_MUI_NEW_YEAR_MS).toISOString(), "2027-02-05T17:00:00.000Z");
  const local = new Intl.DateTimeFormat("vi-VN", {
    timeZone: "Asia/Ho_Chi_Minh",
    dateStyle: "short",
    timeStyle: "medium",
    hourCycle: "h23",
  }).format(DINH_MUI_NEW_YEAR_MS);
  assert.match(local, /00:00:00/);
  assert.match(local, /0?6\/0?2\/(20)?27/);

  const at = (days, hours, minutes, seconds) =>
    countdownToNewYear(DINH_MUI_NEW_YEAR_MS - ((days * 24 + hours) * 3600 + minutes * 60 + seconds) * 1000);
  assert.deepEqual(at(39, 8, 5, 9), { arrived: false, days: 39, hours: 8, minutes: 5, seconds: 9 });
  assert.deepEqual(at(0, 0, 0, 1), { arrived: false, days: 0, hours: 0, minutes: 0, seconds: 1 });
  // A fraction of a second is still time left; the year only begins at zero.
  assert.equal(countdownToNewYear(DINH_MUI_NEW_YEAR_MS - 1).seconds, 1);
  assert.equal(countdownToNewYear(DINH_MUI_NEW_YEAR_MS).arrived, true);
  assert.deepEqual(countdownToNewYear(DINH_MUI_NEW_YEAR_MS + 9e9), { arrived: true, days: 0, hours: 0, minutes: 0, seconds: 0 });
  assert.equal(twoDigits(7), "07");
  assert.equal(twoDigits(120), "120");
});

test("the ring always settles with one of the five envelopes in front", () => {
  assert.deepEqual(LIXI_ENVELOPES.map((e) => e.word), ["Phúc", "Lộc", "Thọ", "An", "Khang"]);
  assert.equal(envelopeAtFront(0), 0);
  assert.equal(envelopeAtFront(-72), 1);
  assert.equal(envelopeAtFront(72), 4);
  assert.equal(envelopeAtFront(-72 * 11), 1);
  assert.equal(settledRingAngle(-100), -72);
  assert.equal(settledRingAngle(-110), -144);
  for (let index = 0; index < 5; index++) {
    for (const from of [0, 50, -400, 1234]) {
      const angle = ringAngleFor(index, from);
      assert.equal(envelopeAtFront(angle), index);
      assert.ok(Math.abs(angle - from) <= 180, `${from} -> ${angle}`);
    }
  }
});

const NOW = Date.parse("2026-12-29T09:00:00Z");
const voucher = (coupon_code, extra = {}) => ({
  coupon_code,
  claim_state: "CAN_CLAIM",
  is_exhausted: false,
  ends_at: "2027-02-24T16:59:59Z",
  ...extra,
});

test("an envelope only ever holds a voucher that can really be claimed", () => {
  const list = [
    voucher("SAVED1", { claim_state: "SAVED" }),
    voucher("USED1", { claim_state: "USED" }),
    voucher("GONE", { is_exhausted: true }),
    voucher("OLD", { ends_at: "2026-12-29T08:59:59Z" }),
    voucher("GIAM15K"),
    voucher("GIAM10PCT"),
  ];
  assert.deepEqual(list.filter((v) => canStillClaim(v, NOW)).map((v) => v.coupon_code), ["GIAM15K", "GIAM10PCT"]);
  for (const roll of [0, 0.49, 0.5, 0.999, 1]) {
    assert.match(pickLuckyVoucher(list, NOW, null, () => roll).coupon_code, /^GIAM/);
  }
});

test("a second envelope brings another voucher while there is one", () => {
  const list = [voucher("GIAM15K"), voucher("GIAM10PCT")];
  for (const roll of [0, 0.7]) assert.equal(pickLuckyVoucher(list, NOW, "GIAM15K", () => roll).coupon_code, "GIAM10PCT");
  assert.equal(pickLuckyVoucher([voucher("GIAM15K")], NOW, "GIAM15K").coupon_code, "GIAM15K");
  assert.equal(pickLuckyVoucher([], NOW), null);
  assert.equal(pickLuckyVoucher([voucher("X", { claim_state: "SAVED" })], NOW), null);
});

test("Tet stamps go on gifts and treats, not on everything with the same word", () => {
  const stamp = (product_name, category) => tetStampFor({ product_name, category });
  assert.equal(stamp("Hộp Mứt Tết Cổ Truyền Bát Vị Xuân hộp 8 ngăn 500g", "Quà Tết & Đặc Sản Xuân"), "🧧 Quà Xuân");
  assert.equal(stamp("Kẹo sô cô la nhân hạt Ferrero Rocher hộp 150g", "Bánh kẹo"), "✿ Lộc Tết");
  assert.equal(stamp("Nước Trái Cây Lên Men Chill Cocktail Vị Đào lon 330ml", "Bia & Đồ uống tiệc"), "✿ Lộc Tết");
  assert.equal(stamp("Trà sen túi lọc Phúc Long hộp 20 túi", "Trà và cà phê"), "✿ Lộc Tết");
  assert.equal(stamp("Hạt Dẻ Cười Mỹ Rang Muối Tự Nhiên Wonderful túi 200g", "Trái cây sấy & Hạt dinh dưỡng"), "✿ Lộc Tết");
  assert.equal(stamp("Hạt nêm Knorr Thịt Thăn Xương Ống & Tủy gói 400g", "Gia vị"), null);
  assert.equal(stamp("Thức ăn hạt cho mèo Me-O vị cá ngừ túi 1.1kg", "Thú cưng & Văn phòng phẩm"), null);
  assert.equal(stamp("Tã quần Huggies Tràm Trà Tự Nhiên size XL gói 48 miếng", "Mẹ và Bé"), null);
  assert.equal(stamp("Cà phê hạt Arabica Highlands Coffee gói 250g", "Trà và cà phê"), null);
  assert.equal(stamp("Nước tinh khiết Aquafina chai 500ml", null), null);
});
