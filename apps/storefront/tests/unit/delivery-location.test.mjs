import test from "node:test";
import assert from "node:assert/strict";
import {
  addressRowToDeliveryLocation,
  decideNearestAction,
  describeScanSourceVi,
  formatDistanceVi,
  pickDefaultVerifiedAddress,
  resolveActiveDeliveryAddress,
  sortStoresByDistance,
} from "../../src/lib/delivery-location.ts";

const SAVED_DEFAULT_VERIFIED = {
  address_id: "cadr_001",
  label: "Nhà riêng",
  recipient_name: "Nguyễn Văn A",
  recipient_phone: "0912345678",
  city_name: "Thành phố Hà Nội",
  district_name: "Quận Hà Đông",
  ward_name: "Phường Phú Lương",
  street_address: "Số 13 Phố Xốm",
  normalized_address: "Số 13 Phố Xốm, Phường Phú Lương, Quận Hà Đông, Thành phố Hà Nội",
  latitude: 20.94695,
  longitude: 105.7544,
  geo_verification_status: "VERIFIED",
  is_default: true,
};

const SAVED_UNVERIFIED = {
  address_id: "cadr_002",
  label: "Cơ quan",
  recipient_name: "Nguyễn Văn A",
  recipient_phone: "0912345678",
  city_name: "Thành phố Hà Nội",
  district_name: "Quận Cầu Giấy",
  ward_name: "Phường Yên Hòa",
  street_address: "88 Trần Duy Hưng",
  normalized_address: null,
  latitude: null,
  longitude: null,
  geo_verification_status: "UNVERIFIED",
  is_default: true,
};

const SAVED_NON_DEFAULT_VERIFIED = {
  address_id: "cadr_003",
  label: "Văn phòng",
  recipient_name: "Nguyễn Văn A",
  recipient_phone: "0912345678",
  city_name: "Thành phố Hà Nội",
  district_name: "Quận Cầu Giấy",
  ward_name: "Phường Trung Hòa",
  street_address: "110 Trần Duy Hưng",
  normalized_address: "110 Trần Duy Hưng, Phường Trung Hòa, Quận Cầu Giấy, Thành phố Hà Nội",
  latitude: 21.01025,
  longitude: 105.7998,
  geo_verification_status: "VERIFIED",
  is_default: false,
};

test("decideNearestAction asks for GPS confirmation when no delivery address exists", () => {
  const decision = decideNearestAction(null);
  assert.equal(decision.action, "ASK_GPS_CONFIRMATION");
});

test("decideNearestAction scans directly using entered delivery address when available", () => {
  const addr = addressRowToDeliveryLocation(SAVED_DEFAULT_VERIFIED);
  assert.ok(addr);
  const decision = decideNearestAction(addr);
  assert.equal(decision.action, "SCAN_DELIVERY_ADDRESS");
  assert.equal(decision.target.latitude, 20.94695);
  assert.equal(decision.target.longitude, 105.7544);
  assert.match(decision.target.display, /Phố Xốm/);
});

test("pickDefaultVerifiedAddress ignores unverified saved addresses and falls back to verified ones", () => {
  assert.equal(pickDefaultVerifiedAddress([SAVED_UNVERIFIED]), null);

  const picked = pickDefaultVerifiedAddress([SAVED_UNVERIFIED, SAVED_NON_DEFAULT_VERIFIED]);
  assert.ok(picked);
  assert.equal(picked.address_id, "cadr_003");
  assert.equal(picked.label, "Văn phòng");

  const pickedDefault = pickDefaultVerifiedAddress([
    SAVED_NON_DEFAULT_VERIFIED,
    SAVED_DEFAULT_VERIFIED,
  ]);
  assert.ok(pickedDefault);
  assert.equal(pickedDefault.address_id, "cadr_001");
});

test("resolveActiveDeliveryAddress prefers explicit manual address and recovers if saved address is deleted", () => {
  const manual = {
    display: "20 Huỳnh Thúc Kháng, Phường Láng Hạ, Quận Đống Đa, Thành phố Hà Nội",
    shortLabel: "20 Huỳnh Thúc Kháng, Phường Láng Hạ",
    street_address: "20 Huỳnh Thúc Kháng",
    ward_name: "Phường Láng Hạ",
    district_name: "Quận Đống Đa",
    city_name: "Thành phố Hà Nội",
    latitude: 21.0176,
    longitude: 105.8109,
    source: /** @type {const} */ ("MANUAL_INPUT"),
    address_id: null,
    label: null,
    ref_id: null,
  };

  const resolvedManual = resolveActiveDeliveryAddress({
    manualDeliveryAddress: manual,
    savedAddresses: [SAVED_DEFAULT_VERIFIED],
  });
  assert.equal(resolvedManual?.display, manual.display);

  // When a previously selected account address is deleted, falls back to remaining default saved address
  const deletedAccountAddr = addressRowToDeliveryLocation({
    ...SAVED_NON_DEFAULT_VERIFIED,
    address_id: "cadr_deleted",
  });
  const recovered = resolveActiveDeliveryAddress({
    manualDeliveryAddress: deletedAccountAddr,
    savedAddresses: [SAVED_DEFAULT_VERIFIED],
  });
  assert.equal(recovered?.address_id, "cadr_001");
});

test("sortStoresByDistance orders nearest stores first and preserves order without distances", () => {
  const stores = [
    { location_id: "loc_xom", location_name: "Cơ sở Phố Xốm" },
    { location_id: "loc_tdh", location_name: "Cơ sở Trần Duy Hưng" },
    { location_id: "loc_mk", location_name: "Cơ sở Minh Khai" },
  ];

  assert.deepEqual(
    sortStoresByDistance(stores, {}).map((s) => s.location_id),
    ["loc_xom", "loc_tdh", "loc_mk"],
  );

  const sorted = sortStoresByDistance(stores, {
    loc_xom: 5.1,
    loc_tdh: 4.5,
    loc_mk: 9.6,
  });
  assert.deepEqual(
    sorted.map((s) => s.location_id),
    ["loc_tdh", "loc_xom", "loc_mk"],
  );
});

test("formatDistanceVi and describeScanSourceVi produce unmistakable Vietnamese source labels", () => {
  assert.equal(formatDistanceVi(0.35), "~350 m");
  assert.equal(formatDistanceVi(4.52), "~4,5 km");
  assert.equal(formatDistanceVi(null), null);

  const deliveryCopy = describeScanSourceVi({
    kind: "DELIVERY_ADDRESS",
    display: "Số 13 Phố Xốm, Phường Phú Lương, Quận Hà Đông",
    shortLabel: "Số 13 Phố Xốm, Phường Phú Lương",
    label: "Nhà riêng",
    latitude: 20.94695,
    longitude: 105.7544,
    nearestStoreId: "loc_xom",
    scannedAt: "2026-12-28T02:30:00.000Z",
  });
  assert.equal(deliveryCopy.badgeLabel, "Đang quét từ địa chỉ nhận hàng");
  assert.equal(deliveryCopy.distanceCaption, "Từ địa chỉ nhận hàng");
  assert.match(deliveryCopy.detailText, /^Nhà riêng · Số 13 Phố Xốm/);

  const gpsCopy = describeScanSourceVi({
    kind: "CURRENT_GPS",
    display: "Đường Trần Duy Hưng, Phường Trung Hòa, Quận Cầu Giấy",
    shortLabel: "Đường Trần Duy Hưng, Phường Trung Hòa",
    label: null,
    latitude: 21.01025,
    longitude: 105.7998,
    nearestStoreId: "loc_tdh",
    scannedAt: "2026-12-28T02:30:00.000Z",
  });
  assert.equal(gpsCopy.badgeLabel, "Đang quét từ vị trí hiện tại (GPS)");
  assert.equal(gpsCopy.distanceCaption, "Từ vị trí hiện tại (GPS)");
  assert.match(gpsCopy.toastOriginLabel, /vị trí hiện tại GPS/);
});
