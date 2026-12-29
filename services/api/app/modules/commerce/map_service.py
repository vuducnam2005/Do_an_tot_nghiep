"""Free OpenStreetMap + OpenFreeMap + OSRM map client (zero API keys required).

Services used (100% open & free):
- Vector map tiles (browser MapLibre GL): OpenFreeMap (`https://tiles.openfreemap.org/styles/liberty`).
- Address autocomplete (Backend): Photon (`https://photon.komoot.io/api/`) with Nominatim fallback.
- Place lookup & reverse geocoding (Backend): OpenStreetMap Nominatim (`https://nominatim.openstreetmap.org`) with polite rate guard.
- Road routing / directions (Backend): OSRM (`https://router.project-osrm.org/route/v1/driving/...`).

Privacy & reliability rules:
- Never logs raw customer street addresses or coordinates at INFO/ERROR level.
- Fails closed whenever upstream returns invalid/out-of-bounds data or times out (never fakes 0đ fees).
- Enforces strict WGS84 & Vietnam bounds before persisting or quoting delivery.
"""

from __future__ import annotations

from collections import OrderedDict
from datetime import datetime, timezone
import logging
import math
import re
import threading
import time
from typing import Any

import httpx

from app.core.config import Settings
from app.core.errors import AppServiceError
from app.modules.commerce.search_utils import normalize_vi

logger = logging.getLogger("app.commerce.maps")

_VN_LAT_MIN = 8.0
_VN_LAT_MAX = 24.0
_VN_LNG_MIN = 102.0
_VN_LNG_MAX = 110.5
_HANOI_BBOX_MIN_LNG = 105.35
_HANOI_BBOX_MIN_LAT = 20.55
_HANOI_BBOX_MAX_LNG = 106.08
_HANOI_BBOX_MAX_LAT = 21.40
_HANOI_DEFAULT_VIEW_CENTER_LNG_LAT = (105.819454, 21.028511)  # UI viewport default only; NEVER used for billing

_OSM_USER_AGENT = "RetailDecisionAI-Storefront/1.0 (https://shop.ducnamdev.site)"
_OSM_REF_RE = re.compile(r"^osm:([NWR]):(\d+)(?:@(-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?))?$")
_HNST_REF_RE = re.compile(r"^hnst:([a-z0-9-]+)(?::([^:]{1,48}))?$")
_HOUSE_NUM_RE = re.compile(
    r"^(?:(?:s[oố]|so)\s+)?(\d+[A-Za-z]?(?:[/\-]\d+[A-Za-z]?){0,3})(?:\s+(?:ng[oõ]|ngo)\s+\d+[A-Za-z]?)?[\s,]+(.+)$",
    re.IGNORECASE,
)

# Curated verified OpenStreetMap Hanoi major streets/corridors for Shopee-style instant Vietnamese prefix suggestions
# (slug, display_street, ward, district, lat, lng, aliases_tuple)
_HANOI_STREETS_INDEX: tuple[tuple[str, str, str, str, float, float, tuple[str, ...]], ...] = (
    ("pho-xom", "Phố Xốm", "Phường Phú Lương", "Quận Hà Đông", 20.94695, 105.75440, ("pho xom", "xom", "pho xo", "phu luong")),
    ("ba-la", "Đường Ba La", "Phường Phú La", "Quận Hà Đông", 20.95540, 105.76410, ("ba la", "duong ba la")),
    ("quang-trung-hd", "Đường Quang Trung", "Phường Quang Trung", "Quận Hà Đông", 20.96750, 105.77450, ("quang trung", "quang trung ha dong")),
    ("tran-phu-hd", "Đường Trần Phú", "Phường Mộ Lao", "Quận Hà Đông", 20.97920, 105.78650, ("tran phu ha dong", "tran phu")),
    ("to-huu", "Đường Tố Hữu", "Phường Vạn Phúc", "Quận Hà Đông", 20.98890, 105.77980, ("to huu", "van phuc")),
    ("le-trong-tan-hd", "Đường Lê Trọng Tấn", "Phường Dương Nội", "Quận Hà Đông", 20.97420, 105.74950, ("le trong tan", "duong noi")),
    ("van-phu", "Khu đô thị Văn Phú", "Phường Phú La", "Quận Hà Đông", 20.96280, 105.76760, ("van phu", "kdt van phu")),
    ("nguyen-trai", "Đường Nguyễn Trãi", "Phường Thanh Xuân Trung", "Quận Thanh Xuân", 20.99490, 105.80580, ("nguyen trai", "thanh xuan")),
    ("le-van-luong", "Đường Lê Văn Lương", "Phường Nhân Chính", "Quận Thanh Xuân", 21.00370, 105.80340, ("le van luong", "nhan chinh")),
    ("khuat-duy-tien", "Đường Khuất Duy Tiến", "Phường Thanh Xuân Bắc", "Quận Thanh Xuân", 20.99640, 105.79750, ("khuat duy tien",)),
    ("nguyen-xien", "Đường Nguyễn Xiển", "Phường Hạ Đình", "Quận Thanh Xuân", 20.98410, 105.80870, ("nguyen xien", "ha dinh")),
    ("vu-trong-phung", "Phố Vũ Trọng Phụng", "Phường Thanh Xuân Trung", "Quận Thanh Xuân", 20.99850, 105.80720, ("vu trong phung",)),
    ("nguyen-huy-tuong", "Phố Nguyễn Huy Tưởng", "Phường Thanh Xuân Trung", "Quận Thanh Xuân", 20.99720, 105.80290, ("nguyen huy tuong",)),
    ("khuong-trung", "Phố Khương Trung", "Phường Khương Trung", "Quận Thanh Xuân", 20.99750, 105.81850, ("khuong trung",)),
    ("tran-duy-hung", "Đường Trần Duy Hưng", "Phường Trung Hòa", "Quận Cầu Giấy", 21.01025, 105.79980, ("tran duy hung", "trung hoa", "yen hoa")),
    ("duong-cau-giay", "Đường Cầu Giấy", "Phường Quan Hoa", "Quận Cầu Giấy", 21.03150, 105.79970, ("cau giay", "duong cau giay", "quan hoa")),
    ("xuan-thuy", "Đường Xuân Thủy", "Phường Dịch Vọng Hậu", "Quận Cầu Giấy", 21.03680, 105.78620, ("xuan thuy", "dich vong hau")),
    ("ho-tung-mau", "Đường Hồ Tùng Mậu", "Phường Mai Dịch", "Quận Cầu Giấy", 21.03790, 105.77450, ("ho tung mau", "mai dich")),
    ("hoang-quoc-viet", "Đường Hoàng Quốc Việt", "Phường Nghĩa Đô", "Quận Cầu Giấy", 21.04620, 105.79540, ("hoang quoc viet", "nghia do")),
    ("pham-van-dong", "Đường Phạm Văn Đồng", "Phường Cổ Nhuế 1", "Quận Bắc Từ Liêm", 21.05750, 105.78190, ("pham van dong", "co nhue")),
    ("trung-kinh", "Phố Trung Kính", "Phường Yên Hòa", "Quận Cầu Giấy", 21.01790, 105.79320, ("trung kinh",)),
    ("nguyen-khanh-toan", "Đường Nguyễn Khánh Toàn", "Phường Quan Hoa", "Quận Cầu Giấy", 21.03640, 105.80120, ("nguyen khanh toan",)),
    ("duong-dinh-nghe", "Phố Dương Đình Nghệ", "Phường Yên Hòa", "Quận Cầu Giấy", 21.02180, 105.78850, ("duong dinh nghe",)),
    ("me-tri", "Đường Mễ Trì", "Phường Mễ Trì", "Quận Nam Từ Liêm", 21.01240, 105.77820, ("me tri", "my dinh")),
    ("le-duc-tho", "Đường Lê Đức Thọ", "Phường Mỹ Đình 2", "Quận Nam Từ Liêm", 21.02940, 105.76810, ("le duc tho", "my dinh 2")),
    ("huynh-thuc-khang", "Phố Huỳnh Thúc Kháng", "Phường Láng Hạ", "Quận Đống Đa", 21.01760, 105.81090, ("huynh thuc khang", "lang ha")),
    ("lang-ha", "Phố Láng Hạ", "Phường Láng Hạ", "Quận Đống Đa", 21.01490, 105.81320, ("lang ha", "pho lang ha")),
    ("duong-lang", "Đường Láng", "Phường Láng Thượng", "Quận Đống Đa", 21.01820, 105.80480, ("duong lang", "lang thuong")),
    ("nguyen-chi-thanh", "Đường Nguyễn Chí Thanh", "Phường Láng Thượng", "Quận Đống Đa", 21.02260, 105.80870, ("nguyen chi thanh",)),
    ("thai-ha", "Phố Thái Hà", "Phường Trung Liệt", "Quận Đống Đa", 21.01240, 105.82160, ("thai ha", "trung liet")),
    ("chua-boc", "Phố Chùa Bộc", "Phường Quang Trung", "Quận Đống Đa", 21.00810, 105.82710, ("chua boc",)),
    ("tay-son", "Phố Tây Sơn", "Phường Quang Trung", "Quận Đống Đa", 21.00940, 105.82450, ("tay son",)),
    ("xa-dan", "Phố Xã Đàn", "Phường Phương Liên", "Quận Đống Đa", 21.01140, 105.83420, ("xa dan", "phuong lien")),
    ("ton-duc-thang", "Phố Tôn Đức Thắng", "Phường Hàng Bột", "Quận Đống Đa", 21.02320, 105.83210, ("ton duc thang", "hang bot")),
    ("kham-thien", "Phố Khâm Thiên", "Phường Khâm Thiên", "Quận Đống Đa", 21.01850, 105.83640, ("kham thien",)),
    ("de-la-thanh", "Đường Đê La Thành", "Phường Ô Chợ Dừa", "Quận Đống Đa", 21.02290, 105.82350, ("de la thanh", "la thanh", "o cho dua")),
    ("giang-vo", "Phố Giảng Võ", "Phường Giảng Võ", "Quận Ba Đình", 21.02680, 105.82110, ("giang vo",)),
    ("kim-ma", "Phố Kim Mã", "Phường Kim Mã", "Quận Ba Đình", 21.03150, 105.82050, ("kim ma",)),
    ("lieu-giai", "Phố Liễu Giai", "Phường Liễu Giai", "Quận Ba Đình", 21.03460, 105.81410, ("lieu giai",)),
    ("dao-tan", "Phố Đào Tấn", "Phường Cống Vị", "Quận Ba Đình", 21.03320, 105.80910, ("dao tan", "cong vi")),
    ("nguyen-thai-hoc", "Phố Nguyễn Thái Học", "Phường Điện Biên", "Quận Ba Đình", 21.03040, 105.83550, ("nguyen thai hoc",)),
    ("minh-khai", "Phố Minh Khai", "Phường Vĩnh Tuy", "Quận Hai Bà Trưng", 20.99690, 105.86280, ("minh khai", "pho minh khai", "vinh tuy")),
    ("bach-mai", "Phố Bạch Mai", "Phường Bạch Mai", "Quận Hai Bà Trưng", 21.00280, 105.85090, ("bach mai",)),
    ("dai-la", "Đường Đại La", "Phường Trương Định", "Quận Hai Bà Trưng", 20.99640, 105.84710, ("dai la",)),
    ("truong-chinh", "Đường Trường Chinh", "Phường Khương Mai", "Quận Thanh Xuân", 20.99990, 105.83150, ("truong chinh",)),
    ("giai-phong", "Đường Giải Phóng", "Phường Phương Liệt", "Quận Thanh Xuân", 20.99120, 105.84140, ("giai phong",)),
    ("pho-hue", "Phố Huế", "Phường Phố Huế", "Quận Hai Bà Trưng", 21.01380, 105.85150, ("pho hue",)),
    ("ba-trieu", "Phố Bà Triệu", "Phường Lê Đại Hành", "Quận Hai Bà Trưng", 21.01750, 105.84890, ("ba trie", "ba trieu")),
    ("kim-nguu", "Phố Kim Ngưu", "Phường Thanh Lương", "Quận Hai Bà Trưng", 21.00310, 105.86120, ("kim nguu",)),
    ("lo-duc", "Phố Lò Đúc", "Phường Phạm Đình Hổ", "Quận Hai Bà Trưng", 21.01450, 105.85880, ("lo duc",)),
    ("tam-trinh", "Đường Tam Trinh", "Phường Mai Động", "Quận Hoàng Mai", 20.98540, 105.86390, ("tam trinh", "mai dong")),
    ("truong-dinh", "Đường Trương Định", "Phường Tương Mai", "Quận Hoàng Mai", 20.98820, 105.84820, ("truong dinh",)),
    ("tan-mai", "Phố Tân Mai", "Phường Tân Mai", "Quận Hoàng Mai", 20.98560, 105.85290, ("tan mai",)),
    ("nguyen-huu-tho", "Đường Nguyễn Hữu Thọ", "Phường Đại Kim", "Quận Hoàng Mai", 20.96980, 105.83390, ("nguyen huu tho", "linh dam")),
    ("hang-bai", "Phố Hàng Bài", "Phường Hàng Bài", "Quận Hoàn Kiếm", 21.02350, 105.85290, ("hang bai",)),
    ("trang-tien", "Phố Tràng Tiền", "Phường Tràng Tiền", "Quận Hoàn Kiếm", 21.02470, 105.85540, ("trang tien",)),
    ("hai-ba-trung", "Phố Hai Bà Trưng", "Phường Tràng Tiền", "Quận Hoàn Kiếm", 21.02580, 105.84920, ("hai ba trung",)),
    ("ly-thuong-kiet", "Phố Lý Thường Kiệt", "Phường Trần Hưng Đạo", "Quận Hoàn Kiếm", 21.02410, 105.84880, ("ly thuong kiet",)),
    ("tran-hung-dao", "Phố Trần Hưng Đạo", "Phường Trần Hưng Đạo", "Quận Hoàn Kiếm", 21.02210, 105.84980, ("tran hung dao",)),
    ("lac-long-quan", "Đường Lạc Long Quân", "Phường Xuân La", "Quận Tây Hồ", 21.06450, 105.81120, ("lac long quan", "xuan la")),
    ("vo-chi-cong", "Đường Võ Chí Công", "Phường Xuân La", "Quận Tây Hồ", 21.06680, 105.80650, ("vo chi cong",)),
    ("au-co", "Đường Âu Cơ", "Phường Quảng An", "Quận Tây Hồ", 21.06890, 105.82640, ("au co", "quang an")),
    ("nguyen-van-cu", "Đường Nguyễn Văn Cừ", "Phường Ngọc Lâm", "Quận Long Biên", 21.04520, 105.87580, ("nguyen van cu", "ngoc lam")),
    ("co-linh", "Đường Cổ Linh", "Phường Long Biên", "Quận Long Biên", 21.02550, 105.89980, ("co linh", "long bien")),
)

_HANOI_STREETS_BY_SLUG = {row[0]: row for row in _HANOI_STREETS_INDEX}

# The wards of Hanoi since July 2025. Photon often drops the word "Phường"; the shop always writes it.
_HANOI_WARDS_BY_NORM = {
    normalize_vi(ward): f"Phường {ward}"
    for ward in (
        "Hoàn Kiếm", "Cửa Nam", "Ba Đình", "Ngọc Hà", "Giảng Võ", "Hai Bà Trưng", "Vĩnh Tuy", "Bạch Mai",
        "Đống Đa", "Kim Liên", "Văn Miếu - Quốc Tử Giám", "Láng", "Ô Chợ Dừa", "Hồng Hà", "Lĩnh Nam",
        "Hoàng Mai", "Vĩnh Hưng", "Tương Mai", "Định Công", "Hoàng Liệt", "Yên Sở", "Thanh Xuân",
        "Khương Đình", "Phương Liệt", "Cầu Giấy", "Nghĩa Đô", "Yên Hòa", "Tây Hồ", "Phú Thượng",
        "Tây Tựu", "Phú Diễn", "Xuân Đỉnh", "Đông Ngạc", "Thượng Cát", "Từ Liêm", "Xuân Phương",
        "Tây Mỗ", "Đại Mỗ", "Long Biên", "Bồ Đề", "Việt Hưng", "Phúc Lợi", "Hà Đông", "Dương Nội",
        "Yên Nghĩa", "Phú Lương", "Kiến Hưng", "Thanh Liệt", "Chương Mỹ", "Sơn Tây", "Tùng Thiện",
    )
}


def _parse_vi_house_and_street(raw_text: str) -> tuple[str | None, str]:
    """Extract optional leading house number ('13 phố Xo' -> ('13', 'phố Xo'))."""
    cleaned = re.sub(r"\s+", " ", (raw_text or "").strip())
    m = _HOUSE_NUM_RE.match(cleaned)
    if m:
        house = m.group(1).strip().upper()
        rest = m.group(2).strip(" ,.-")
        if rest:
            return house, rest
    return None, cleaned


def _match_hanoi_street_suggestions(raw_text: str, *, limit: int = 5) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    """Shopee-style instant Vietnamese prefix/unaccented matcher over verified Hanoi streets preserving house numbers."""
    house_no, street_part = _parse_vi_house_and_street(raw_text)
    norm_street = normalize_vi(street_part)
    norm_full = normalize_vi(raw_text)
    if len(norm_street) < 2 and len(norm_full) < 2:
        return []

    tokens = [t for t in norm_street.split() if t]
    # Strip generic leading Vietnamese road type words if user typed another word after them (e.g. 'pho xo' -> 'xo')
    core_tokens = [t for t in tokens if t not in ("pho", "duong", "phuong", "quan", "so", "ngo")] or tokens

    scored: list[tuple[int, tuple[str, str, str, str, float, float, tuple[str, ...]]]] = []
    for row in _HANOI_STREETS_INDEX:
        slug, display_st, ward, district, _lat, _lng, aliases = row
        st_norm = normalize_vi(display_st)
        ward_norm = normalize_vi(ward)
        dist_norm = normalize_vi(district)
        full_hay = f"{st_norm} {ward_norm} {dist_norm} {' '.join(aliases)}"

        score = 999
        if st_norm.startswith(norm_street) or any(a.startswith(norm_street) for a in aliases):
            score = 0
        elif norm_street in st_norm or any(norm_street in a for a in aliases):
            score = 1
        elif all(
            any(w.startswith(tok) for w in full_hay.split())
            for tok in core_tokens
        ):
            score = 2 if all(any(w.startswith(tok) for w in st_norm.split()) for tok in core_tokens) else 3
        elif all(tok in full_hay for tok in core_tokens):
            score = 4
        if score < 999:
            scored.append((score, row))

    scored.sort(key=lambda item: (item[0], len(item[1][1]), item[1][1]))
    results: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for _sc, row in scored[:limit]:
        slug, display_st, ward, district, lat, lng, _aliases = row
        if house_no:
            safe_house_token = re.sub(r"[^A-Za-z0-9/-]", "", house_no)[:24]
            ref_id = f"hnst:{slug}:{safe_house_token}"
            name = f"Số {house_no} {display_st}"
            street_line = f"Số {house_no} {display_st}"
        else:
            ref_id = f"hnst:{slug}"
            name = display_st
            street_line = display_st

        city = "Thành phố Hà Nội"
        addr_tail = f"{ward}, {district}, {city}"
        display = f"{street_line}, {addr_tail}"
        sugg = {
            "ref_id": ref_id,
            "name": name,
            "address": addr_tail,
            "display": display,
            "lat": lat,
            "lng": lng,
            "city": city,
            "district": district,
            "ward": ward,
            "street_address": street_line,
            "boundaries": [
                {"type": 2, "name": ward},
                {"type": 1, "name": district},
                {"type": 0, "name": city},
            ],
        }
        place = {
            "ref_id": ref_id,
            "display": display,
            "name": name,
            "hs_num": house_no or "",
            "street": display_st,
            "street_address": street_line,
            "ward": ward,
            "district": district,
            "city": city,
            "lat": lat,
            "lng": lng,
            "provider_verified": True,
        }
        results.append((sugg, place))
    return results


def _resolve_hnst_ref(clean_ref: str) -> dict[str, Any] | None:
    m = _HNST_REF_RE.match(clean_ref)
    if not m:
        return None
    slug, house_no = m.group(1), m.group(2)
    row = _HANOI_STREETS_BY_SLUG.get(slug)
    if row is None:
        return None
    _s, display_st, ward, district, lat, lng, _aliases = row
    city = "Thành phố Hà Nội"
    street_line = f"Số {house_no} {display_st}" if house_no else display_st
    display = f"{street_line}, {ward}, {district}, {city}"
    return {
        "ref_id": clean_ref,
        "display": display,
        "name": street_line,
        "hs_num": house_no or "",
        "street": display_st,
        "street_address": street_line,
        "ward": ward,
        "district": district,
        "city": city,
        "lat": lat,
        "lng": lng,
        "provider_verified": True,
    }

_CACHE_LOCK = threading.Lock()
_NOMINATIM_RATE_LOCK = threading.Lock()
_LAST_NOMINATIM_MONO = 0.0
_AUTOCOMPLETE_CACHE: OrderedDict[tuple[str, str, int], tuple[float, list[dict[str, Any]]]] = OrderedDict()
_PLACE_CACHE: OrderedDict[str, tuple[float, dict[str, Any]]] = OrderedDict()
_REVERSE_CACHE: OrderedDict[tuple[str, str], tuple[float, dict[str, Any]]] = OrderedDict()
_ROUTE_CACHE: OrderedDict[tuple[str, str, str], tuple[float, dict[str, Any]]] = OrderedDict()

_TELEMETRY_STATE: dict[str, Any] = {
    "utc_day": "",
    "requests_today": 0,
    "last_error_code": None,
    "last_error_at": None,
}

_AUTOCOMPLETE_TTL_SEC = 600.0
_PLACE_TTL_SEC = 3600.0
_REVERSE_TTL_SEC = 600.0
_ROUTE_TTL_SEC = 600.0
_MAX_CACHE_ENTRIES = 800
_NOMINATIM_MIN_INTERVAL_SEC = 1.05


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def clear_map_runtime_caches() -> None:
    """Clear in-process map caches and daily counters (used in isolated tests)."""
    global _LAST_NOMINATIM_MONO
    with _CACHE_LOCK:
        _AUTOCOMPLETE_CACHE.clear()
        _PLACE_CACHE.clear()
        _REVERSE_CACHE.clear()
        _ROUTE_CACHE.clear()
        _TELEMETRY_STATE["utc_day"] = ""
        _TELEMETRY_STATE["requests_today"] = 0
        _TELEMETRY_STATE["last_error_code"] = None
        _TELEMETRY_STATE["last_error_at"] = None
    with _NOMINATIM_RATE_LOCK:
        _LAST_NOMINATIM_MONO = 0.0


def _cache_get(cache: OrderedDict[Any, tuple[float, Any]], key: Any) -> Any | None:
    now_mono = time.monotonic()
    with _CACHE_LOCK:
        entry = cache.get(key)
        if entry is None:
            return None
        expires_mono, val = entry
        if expires_mono <= now_mono:
            cache.pop(key, None)
            return None
        cache.move_to_end(key)
        return val


def _cache_set(cache: OrderedDict[Any, tuple[float, Any]], key: Any, value: Any, ttl_sec: float) -> None:
    expires_mono = time.monotonic() + ttl_sec
    with _CACHE_LOCK:
        cache[key] = (expires_mono, value)
        cache.move_to_end(key)
        while len(cache) > _MAX_CACHE_ENTRIES:
            cache.popitem(last=False)


def validate_wgs84_coords(lat: float, lng: float, *, require_vietnam_bounds: bool = True) -> tuple[float, float]:
    """Validate finite coordinates (and optional Vietnam bounds) before persisting or billing."""
    if not (math.isfinite(lat) and math.isfinite(lng)):
        raise AppServiceError(422, "MAP_INVALID_COORDINATES", "Tọa độ địa lý không hợp lệ.")
    if lat < -90.0 or lat > 90.0 or lng < -180.0 or lng > 180.0:
        raise AppServiceError(422, "MAP_INVALID_COORDINATES", "Tọa độ nằm ngoài phạm vi địa lý hợp lệ.")
    if require_vietnam_bounds and not (_VN_LAT_MIN <= lat <= _VN_LAT_MAX and _VN_LNG_MIN <= lng <= _VN_LNG_MAX):
        raise AppServiceError(
            422,
            "MAP_INVALID_COORDINATES",
            "Tọa độ nằm ngoài lãnh thổ Việt Nam nên không thể định vị giao hàng.",
        )
    return float(lat), float(lng)


def _check_and_increment_counter(settings: Settings) -> None:
    today_str = _utcnow().strftime("%Y-%m-%d")
    with _CACHE_LOCK:
        if _TELEMETRY_STATE["utc_day"] != today_str:
            _TELEMETRY_STATE["utc_day"] = today_str
            _TELEMETRY_STATE["requests_today"] = 0
        limit = max(100, int(settings.map_daily_quota_soft_limit or 10000))
        if int(_TELEMETRY_STATE["requests_today"]) >= limit:
            _TELEMETRY_STATE["last_error_code"] = "MAP_RATE_LIMITED"
            _TELEMETRY_STATE["last_error_at"] = _utcnow().isoformat()
            raise AppServiceError(
                429,
                "MAP_RATE_LIMITED",
                "Dịch vụ bản đồ tạm thời đạt giới hạn truy vấn trong ngày. Vui lòng thử lại sau hoặc chọn nhận tại cửa hàng.",
            )
        _TELEMETRY_STATE["requests_today"] = int(_TELEMETRY_STATE["requests_today"]) + 1


def _record_provider_error(code: str) -> None:
    with _CACHE_LOCK:
        _TELEMETRY_STATE["last_error_code"] = code
        _TELEMETRY_STATE["last_error_at"] = _utcnow().isoformat()


def _wait_nominatim_slot() -> None:
    global _LAST_NOMINATIM_MONO
    with _NOMINATIM_RATE_LOCK:
        now_m = time.monotonic()
        wait_s = _NOMINATIM_MIN_INTERVAL_SEC - (now_m - _LAST_NOMINATIM_MONO)
        if wait_s > 0:
            time.sleep(min(wait_s, 1.2))
        _LAST_NOMINATIM_MONO = time.monotonic()


def _http_get_json(
    settings: Settings,
    *,
    url: str,
    params: dict[str, Any] | None = None,
    provider_label: str,
    polite_nominatim: bool = False,
) -> Any:
    _check_and_increment_counter(settings)
    if polite_nominatim:
        _wait_nominatim_slot()
    timeout_s = float(settings.map_timeout_seconds or 8.0)
    headers = {
        "Accept": "application/json",
        "Accept-Language": "vi",
        "User-Agent": _OSM_USER_AGENT,
    }
    try:
        with httpx.Client(timeout=timeout_s) as client:
            resp = client.get(url, params=params, headers=headers)
    except httpx.TimeoutException:
        _record_provider_error("MAP_TIMEOUT")
        logger.warning("%s timeout calling endpoint", provider_label)
        raise AppServiceError(
            503,
            "MAP_TIMEOUT",
            "Dịch vụ bản đồ phản hồi chậm. Vui lòng thử lại hoặc chọn nhận tại cửa hàng.",
        ) from None
    except httpx.RequestError:
        _record_provider_error("MAP_UNAVAILABLE")
        logger.warning("%s transport failure calling endpoint", provider_label)
        raise AppServiceError(
            503,
            "MAP_UNAVAILABLE",
            "Không thể kết nối tới dịch vụ bản đồ lúc này. Vui lòng thử lại sau.",
        ) from None

    if resp.status_code == 429:
        _record_provider_error("MAP_RATE_LIMITED")
        logger.warning("%s rate limited (429)", provider_label)
        raise AppServiceError(
            429,
            "MAP_RATE_LIMITED",
            "Hệ thống bản đồ đang quá tải tạm thời. Vui lòng thử lại sau ít giây.",
        )
    if resp.status_code >= 400:
        _record_provider_error(f"MAP_HTTP_{resp.status_code}")
        logger.warning("%s returned HTTP %s", provider_label, resp.status_code)
        raise AppServiceError(
            502,
            "MAP_UPSTREAM_ERROR",
            "Dịch vụ bản đồ trả về lỗi tạm thời. Vui lòng thử lại.",
        )
    try:
        return resp.json()
    except ValueError:
        _record_provider_error("MAP_INVALID_RESPONSE")
        raise AppServiceError(
            502,
            "MAP_INVALID_RESPONSE",
            "Dữ liệu phản hồi từ dịch vụ bản đồ không hợp lệ.",
        ) from None


def get_public_map_config(settings: Settings) -> dict[str, Any]:
    """Return free OpenFreeMap vector-map configuration (requires no browser API key)."""
    style_url = (settings.map_tile_style_url or "").strip() or "https://tiles.openfreemap.org/styles/liberty"
    return {
        "map_enabled": True,
        "autocomplete_enabled": True,
        "provider": "OPENFREEMAP_OSM",
        "style_url": style_url,
        "default_center_lng_lat": list(_HANOI_DEFAULT_VIEW_CENTER_LNG_LAT),
        "default_zoom": 12,
        "attribution_vi": "Bản đồ OpenFreeMap · Dữ liệu © OpenStreetMap · Lộ trình OSRM",
        "unavailable_reason_vi": None,
    }


def get_admin_map_status(settings: Settings) -> dict[str, Any]:
    """Return non-secret OpenStreetMap/OpenFreeMap/OSRM telemetry for Website Admin."""
    with _CACHE_LOCK:
        today_str = _utcnow().strftime("%Y-%m-%d")
        req_today = int(_TELEMETRY_STATE["requests_today"]) if _TELEMETRY_STATE["utc_day"] == today_str else 0
        last_err_code = _TELEMETRY_STATE["last_error_code"]
        last_err_at = _TELEMETRY_STATE["last_error_at"]
    return {
        "provider": "OPENFREEMAP_OSM",
        "map_ready": True,
        "geocoding_ready": True,
        "routing_ready": True,
        "tile_style_url": (settings.map_tile_style_url or "").strip() or "https://tiles.openfreemap.org/styles/liberty",
        "daily_quota_soft_limit": int(settings.map_daily_quota_soft_limit or 10000),
        "requests_today": req_today,
        "last_error_code": last_err_code,
        "last_error_at": last_err_at,
    }


def _osm_type_char(raw: Any) -> str:
    s = str(raw or "").strip().upper()
    if s in ("N", "NODE"):
        return "N"
    if s in ("W", "WAY"):
        return "W"
    if s in ("R", "RELATION"):
        return "R"
    return "N"


def _clean_vietnam_city(raw: str | None) -> str | None:
    s = (raw or "").strip()
    if not s:
        return None
    low = normalize_vi(s)
    if low in ("ha noi", "thanh pho ha noi", "tp ha noi", "hanoi"):
        return "Thành phố Hà Nội"
    return s


def _build_place_from_photon_feature(feature: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]] | None:
    geom = feature.get("geometry")
    props = feature.get("properties")
    if not isinstance(geom, dict) or not isinstance(props, dict):
        return None
    coords = geom.get("coordinates")
    if not isinstance(coords, (list, tuple)) or len(coords) < 2:
        return None
    try:
        lng = float(coords[0])
        lat = float(coords[1])
        v_lat, v_lng = validate_wgs84_coords(lat, lng, require_vietnam_bounds=True)
    except (TypeError, ValueError, AppServiceError):
        return None

    tchar = _osm_type_char(props.get("osm_type"))
    oid = str(props.get("osm_id") or "").strip()
    ref_id = f"osm:{tchar}:{oid}" if oid.isdigit() else f"osm:N:0@{v_lat:.7f},{v_lng:.7f}"

    name = str(props.get("name") or "").strip() or None
    hs_num = str(props.get("housenumber") or "").strip() or None
    street = str(props.get("street") or "").strip() or None
    ward = str(props.get("district") or props.get("locality") or "").strip() or None
    if ward:
        ward = _HANOI_WARDS_BY_NORM.get(normalize_vi(ward), ward)
    district = str(props.get("county") or "").strip() or None
    city = _clean_vietnam_city(str(props.get("city") or props.get("state") or "").strip() or None) or "Thành phố Hà Nội"

    street_line = " ".join(p for p in (hs_num, street) if p).strip()
    primary_label = name or street_line or ward or city
    addr_parts: list[str] = []
    for part in (street_line if name and street_line and normalize_vi(street_line) not in normalize_vi(name) else None, ward, district, city):
        if part and all(normalize_vi(part) != normalize_vi(existing) for existing in addr_parts):
            addr_parts.append(part)
    address_sub = ", ".join(addr_parts)
    display_parts = [primary_label, *addr_parts] if address_sub else [primary_label]
    dedup_display: list[str] = []
    for p in display_parts:
        if p and all(normalize_vi(p) != normalize_vi(ex) for ex in dedup_display):
            dedup_display.append(p)
    display = ", ".join(dedup_display)

    place = {
        "ref_id": ref_id,
        "display": display,
        "name": name,
        "hs_num": hs_num,
        "street": street,
        "ward": ward,
        "district": district or ward,
        "city": city,
        "lat": round(v_lat, 7),
        "lng": round(v_lng, 7),
    }
    suggestion = {
        "ref_id": ref_id,
        "name": primary_label,
        "address": address_sub,
        "display": display,
        "lat": place["lat"],
        "lng": place["lng"],
    }
    return suggestion, place


def _build_place_from_nominatim_row(row: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]] | None:
    try:
        lat = float(row.get("lat"))  # type: ignore[arg-type]
        lng = float(row.get("lon"))  # type: ignore[arg-type]
        v_lat, v_lng = validate_wgs84_coords(lat, lng, require_vietnam_bounds=True)
    except (TypeError, ValueError, AppServiceError):
        return None

    tchar = _osm_type_char(row.get("osm_type"))
    oid = str(row.get("osm_id") or "").strip()
    ref_id = f"osm:{tchar}:{oid}" if oid.isdigit() else f"osm:N:0@{v_lat:.7f},{v_lng:.7f}"

    addr = row.get("address") if isinstance(row.get("address"), dict) else {}
    hs_num = str(addr.get("house_number") or "").strip() or None
    street = str(addr.get("road") or addr.get("pedestrian") or addr.get("footway") or "").strip() or None
    ward = (
        str(addr.get("suburb") or addr.get("quarter") or addr.get("neighbourhood") or addr.get("village") or "").strip()
        or None
    )
    district = str(addr.get("city_district") or addr.get("county") or addr.get("town") or "").strip() or None
    city = _clean_vietnam_city(str(addr.get("city") or addr.get("state") or "").strip() or None) or "Thành phố Hà Nội"
    name = str(row.get("name") or addr.get("amenity") or addr.get("building") or "").strip() or None

    street_line = " ".join(p for p in (hs_num, street) if p).strip()
    parts: list[str] = []
    for candidate in (name, street_line, ward, district, city):
        if candidate and all(normalize_vi(candidate) != normalize_vi(ex) for ex in parts):
            parts.append(candidate)
    display = ", ".join(parts) if parts else str(row.get("display_name") or "").strip()
    if not display:
        display = f"{v_lat:.5f}, {v_lng:.5f}"

    primary_label = parts[0] if parts else display
    address_sub = ", ".join(parts[1:]) if len(parts) > 1 else ""

    place = {
        "ref_id": ref_id,
        "display": display,
        "name": name,
        "hs_num": hs_num,
        "street": street,
        "ward": ward,
        "district": district or ward,
        "city": city,
        "lat": round(v_lat, 7),
        "lng": round(v_lng, 7),
    }
    suggestion = {
        "ref_id": ref_id,
        "name": primary_label,
        "address": address_sub,
        "display": display,
        "lat": place["lat"],
        "lng": place["lng"],
    }
    return suggestion, place


_ADMIN_DEDUP_WORDS = frozenset(
    {"phuong", "quan", "huyen", "thi", "xa", "thanh", "pho", "tp", "duong", "viet", "nam"}
)


def _dedup_address_signature(display: str) -> str:
    norm = normalize_vi(display)
    if not norm:
        return ""
    tokens = [tok for tok in norm.split() if tok not in _ADMIN_DEDUP_WORDS]
    return " ".join(tokens) or norm


def _street_house_signature(hs_num: Any, street: Any) -> tuple[str, str]:
    hs_clean = normalize_vi(str(hs_num or "").strip())
    st_clean = _dedup_address_signature(str(street or "").strip())
    return (hs_clean, st_clean)


def autocomplete_address(
    settings: Settings,
    *,
    text: str,
    focus_lat: float | None = None,
    focus_lng: float | None = None,
    limit: int = 8,
) -> list[dict[str, Any]]:
    """Query OpenStreetMap autocomplete via Photon (primary) with Hanoi street supplement & Nominatim fallback."""
    cleaned = " ".join((text or "").strip().split())
    if len(cleaned) < 2:
        return []
    safe_limit = max(1, min(10, int(limit)))

    bias_lat = _HANOI_DEFAULT_VIEW_CENTER_LNG_LAT[1]
    bias_lng = _HANOI_DEFAULT_VIEW_CENTER_LNG_LAT[0]
    focus_bucket = "hanoi"
    if focus_lat is not None and focus_lng is not None:
        v_lat, v_lng = validate_wgs84_coords(focus_lat, focus_lng, require_vietnam_bounds=False)
        bias_lat, bias_lng = v_lat, v_lng
        focus_bucket = f"{v_lat:.2f},{v_lng:.2f}"

    cache_key = (normalize_vi(cleaned), focus_bucket, safe_limit)
    cached = _cache_get(_AUTOCOMPLETE_CACHE, cache_key)
    if cached is not None:
        return cached

    items: list[dict[str, Any]] = []
    fuzzy_photon_candidates: list[tuple[dict[str, Any], dict[str, Any]]] = []
    seen_refs: set[str] = set()
    seen_displays: set[str] = set()
    seen_street_houses: set[tuple[str, str]] = set()
    photon_err: AppServiceError | None = None
    house_no, street_part = _parse_vi_house_and_street(cleaned)
    raw_street_tokens = [t for t in normalize_vi(street_part).split() if t]
    core_street_tokens = [
        t for t in raw_street_tokens if t not in ("pho", "duong", "phuong", "quan", "so", "ngo")
    ] or raw_street_tokens

    # 1. Primary live OSM: Photon (real house-level coordinates prioritized when street tokens match)
    photon_base = (settings.map_photon_base_url or "https://photon.komoot.io").rstrip("/")
    try:
        raw_photon = _http_get_json(
            settings,
            url=f"{photon_base}/api/",
            params={
                "q": cleaned,
                # Photon has no Vietnamese; without this it answers in English ("Phu Luong Ward").
                "lang": "default",
                "limit": min(12, safe_limit + 4),
                "lat": f"{bias_lat:.5f}",
                "lon": f"{bias_lng:.5f}",
                "bbox": f"{_HANOI_BBOX_MIN_LNG},{_HANOI_BBOX_MIN_LAT},{_HANOI_BBOX_MAX_LNG},{_HANOI_BBOX_MAX_LAT}",
            },
            provider_label="Photon",
        )
        feats = raw_photon.get("features") if isinstance(raw_photon, dict) else None
        if isinstance(feats, list):
            for feat in feats:
                if not isinstance(feat, dict):
                    continue
                built = _build_place_from_photon_feature(feat)
                if built is None:
                    continue
                sugg, place = built
                raw_osm_hs = str((feat.get("properties") or {}).get("housenumber") or "").strip()
                # Preserve user-typed house number if OSM feature only returned the street name!
                if house_no and not place.get("hs_num") and place.get("street"):
                    prefixed = f"Số {house_no} {place['street']}"
                    if not normalize_vi(sugg["display"]).startswith(normalize_vi(prefixed)):
                        sugg = {
                            **sugg,
                            "name": prefixed,
                            "display": f"{prefixed}, {sugg['address']}" if sugg.get("address") else prefixed,
                            "street_address": prefixed,
                            "lat": place["lat"],
                            "lng": place["lng"],
                        }
                        place = {
                            **place,
                            "name": prefixed,
                            "hs_num": house_no,
                            "street_address": prefixed,
                            "display": sugg["display"],
                        }
                else:
                    sugg = {**sugg, "lat": place["lat"], "lng": place["lng"]}

                street_hay = normalize_vi(f"{place.get('street') or ''} {place.get('name') or ''}")
                street_words = street_hay.split() if street_hay else normalize_vi(sugg["display"]).split()
                matches_core_street = (
                    bool(core_street_tokens)
                    and all(any(w.startswith(tok) for w in street_words) for tok in core_street_tokens)
                    and (not house_no or normalize_vi(raw_osm_hs) == normalize_vi(house_no))
                )
                if not matches_core_street:
                    fuzzy_photon_candidates.append((sugg, place))
                    continue

                disp_norm = _dedup_address_signature(sugg["display"])
                if sugg["ref_id"] in seen_refs or disp_norm in seen_displays:
                    continue
                seen_refs.add(sugg["ref_id"])
                seen_displays.add(disp_norm)
                sh_sig = _street_house_signature(place.get("hs_num"), place.get("street"))
                if sh_sig[1]:
                    seen_street_houses.add(sh_sig)
                _cache_set(_PLACE_CACHE, sugg["ref_id"], place, _PLACE_TTL_SEC)
                items.append(sugg)
                if len(items) >= safe_limit:
                    break
    except AppServiceError as exc:
        photon_err = exc

    # 2. Supplement Hanoi curated street prefix matches ahead of partial-token Photon noise when Photon is healthy
    if photon_err is None and len(items) < safe_limit:
        for sugg, place in _match_hanoi_street_suggestions(cleaned, limit=min(5, safe_limit)):
            disp_norm = _dedup_address_signature(sugg["display"])
            sh_sig = _street_house_signature(place.get("hs_num"), place.get("street"))
            if (
                sugg["ref_id"] in seen_refs
                or disp_norm in seen_displays
                or (sh_sig[1] and sh_sig in seen_street_houses)
            ):
                continue
            seen_refs.add(sugg["ref_id"])
            seen_displays.add(disp_norm)
            if sh_sig[1]:
                seen_street_houses.add(sh_sig)
            _cache_set(_PLACE_CACHE, sugg["ref_id"], place, _PLACE_TTL_SEC)
            items.append(sugg)
            if len(items) >= safe_limit:
                break

    # 2b. Append remaining fuzzy Photon matches if slots remain
    if photon_err is None and len(items) < safe_limit:
        for sugg, place in fuzzy_photon_candidates:
            disp_norm = _dedup_address_signature(sugg["display"])
            sh_sig = _street_house_signature(place.get("hs_num"), place.get("street"))
            if (
                sugg["ref_id"] in seen_refs
                or disp_norm in seen_displays
                or (sh_sig[1] and sh_sig in seen_street_houses)
            ):
                continue
            seen_refs.add(sugg["ref_id"])
            seen_displays.add(disp_norm)
            if sh_sig[1]:
                seen_street_houses.add(sh_sig)
            _cache_set(_PLACE_CACHE, sugg["ref_id"], place, _PLACE_TTL_SEC)
            items.append(sugg)
            if len(items) >= safe_limit:
                break

    # 2. Fallback: Nominatim when both Hanoi index & Photon return zero results
    if not items:
        nom_base = (settings.map_nominatim_base_url or "https://nominatim.openstreetmap.org").rstrip("/")
        query_hn = cleaned if "ha noi" in normalize_vi(cleaned) or "hanoi" in normalize_vi(cleaned) else f"{cleaned}, Hà Nội"
        try:
            raw_nom = _http_get_json(
                settings,
                url=f"{nom_base}/search",
                params={
                    "q": query_hn,
                    "format": "jsonv2",
                    "countrycodes": "vn",
                    "addressdetails": 1,
                    "limit": safe_limit,
                    "viewbox": f"{_HANOI_BBOX_MIN_LNG},{_HANOI_BBOX_MAX_LAT},{_HANOI_BBOX_MAX_LNG},{_HANOI_BBOX_MIN_LAT}",
                    "bounded": 1,
                },
                provider_label="Nominatim",
                polite_nominatim=True,
            )
            if isinstance(raw_nom, list):
                for row in raw_nom:
                    if not isinstance(row, dict):
                        continue
                    built = _build_place_from_nominatim_row(row)
                    if built is None:
                        continue
                    sugg, place = built
                    sugg = {**sugg, "lat": place["lat"], "lng": place["lng"]}
                    disp_norm = _dedup_address_signature(sugg["display"])
                    if sugg["ref_id"] in seen_refs or disp_norm in seen_displays:
                        continue
                    seen_refs.add(sugg["ref_id"])
                    seen_displays.add(disp_norm)
                    _cache_set(_PLACE_CACHE, sugg["ref_id"], place, _PLACE_TTL_SEC)
                    items.append(sugg)
                    if len(items) >= safe_limit:
                        break
        except AppServiceError as nom_err:
            if photon_err is not None:
                raise nom_err from None
            raise

    _cache_set(_AUTOCOMPLETE_CACHE, cache_key, items, _AUTOCOMPLETE_TTL_SEC)
    return items


def get_place_details(settings: Settings, *, refid: str) -> dict[str, Any]:
    """Resolve an OSM reference ID (`osm:W:973215954`) or curated Hanoi street ref (`hnst:pho-xom:13`)."""
    clean_ref = (refid or "").strip()
    if not clean_ref or len(clean_ref) > 255:
        raise AppServiceError(422, "INVALID_REF_ID", "Mã tham chiếu địa điểm không hợp lệ.")
    cached = _cache_get(_PLACE_CACHE, clean_ref)
    if cached is not None:
        return cached

    hnst_place = _resolve_hnst_ref(clean_ref)
    if hnst_place is not None:
        _cache_set(_PLACE_CACHE, clean_ref, hnst_place, _PLACE_TTL_SEC)
        return hnst_place

    m = _OSM_REF_RE.match(clean_ref)
    if not m:
        raise AppServiceError(404, "MAP_ADDRESS_NOT_FOUND", "Không tìm thấy thông tin địa điểm đã chọn. Vui lòng chọn lại.")

    tchar, oid, inline_lat, inline_lng = m.groups()
    if oid == "0" and inline_lat and inline_lng:
        return reverse_geocode(settings, lat=float(inline_lat), lng=float(inline_lng))

    nom_base = (settings.map_nominatim_base_url or "https://nominatim.openstreetmap.org").rstrip("/")
    raw = _http_get_json(
        settings,
        url=f"{nom_base}/lookup",
        params={"osm_ids": f"{tchar}{oid}", "format": "jsonv2", "addressdetails": 1},
        provider_label="Nominatim",
        polite_nominatim=True,
    )
    if not isinstance(raw, list) or not raw or not isinstance(raw[0], dict):
        raise AppServiceError(404, "MAP_ADDRESS_NOT_FOUND", "Không xác định được tọa độ của địa điểm đã chọn.")
    built = _build_place_from_nominatim_row(raw[0])
    if built is None:
        raise AppServiceError(502, "MAP_INVALID_COORDINATES", "Địa điểm có tọa độ nằm ngoài phạm vi hỗ trợ.")
    _, place = built
    _cache_set(_PLACE_CACHE, clean_ref, place, _PLACE_TTL_SEC)
    return place


def reverse_geocode(settings: Settings, *, lat: float, lng: float) -> dict[str, Any]:
    """Convert verified (lat, lng) into nearest OpenStreetMap address via Nominatim `/reverse`."""
    v_lat, v_lng = validate_wgs84_coords(lat, lng, require_vietnam_bounds=True)
    cache_key = (f"{v_lat:.5f}", f"{v_lng:.5f}")
    cached = _cache_get(_REVERSE_CACHE, cache_key)
    if cached is not None:
        return cached

    nom_base = (settings.map_nominatim_base_url or "https://nominatim.openstreetmap.org").rstrip("/")
    raw = _http_get_json(
        settings,
        url=f"{nom_base}/reverse",
        params={
            "lat": f"{v_lat:.7f}",
            "lon": f"{v_lng:.7f}",
            "format": "jsonv2",
            "addressdetails": 1,
            "zoom": 18,
        },
        provider_label="Nominatim",
        polite_nominatim=True,
    )
    if not isinstance(raw, dict) or raw.get("error"):
        raise AppServiceError(
            404,
            "MAP_ADDRESS_NOT_FOUND",
            "Không xác định được địa chỉ cụ thể tại vị trí đã chọn. Hãy kéo ghim ra gần mặt đường hoặc nhập địa chỉ.",
        )

    built = _build_place_from_nominatim_row({**raw, "lat": v_lat, "lon": v_lng})
    if built is None:
        raise AppServiceError(
            404,
            "MAP_ADDRESS_NOT_FOUND",
            "Không xác định được địa chỉ hợp lệ tại vị trí này.",
        )
    _, place = built
    # Preserve the exact pin/GPS coordinates supplied by the customer so billing matches the chosen point.
    place["lat"] = round(v_lat, 7)
    place["lng"] = round(v_lng, 7)
    _cache_set(_REVERSE_CACHE, cache_key, place, _REVERSE_TTL_SEC)
    return place


def get_route_directions(
    settings: Settings,
    *,
    origin_lat: float,
    origin_lng: float,
    dest_lat: float,
    dest_lng: float,
    vehicle: str = "motorcycle",
) -> dict[str, Any]:
    """Fetch road directions via OSRM (`{lng},{lat};{lng},{lat}`), strictly separate from billing distance."""
    o_lat, o_lng = validate_wgs84_coords(origin_lat, origin_lng, require_vietnam_bounds=True)
    d_lat, d_lng = validate_wgs84_coords(dest_lat, dest_lng, require_vietnam_bounds=True)
    safe_vehicle = vehicle if vehicle in ("motorcycle", "car") else "motorcycle"

    cache_key = (f"{o_lat:.5f},{o_lng:.5f}", f"{d_lat:.5f},{d_lng:.5f}", safe_vehicle)
    cached = _cache_get(_ROUTE_CACHE, cache_key)
    if cached is not None:
        return cached

    osrm_base = (settings.map_osrm_base_url or "https://router.project-osrm.org").rstrip("/")
    raw = _http_get_json(
        settings,
        url=f"{osrm_base}/route/v1/driving/{o_lng:.7f},{o_lat:.7f};{d_lng:.7f},{d_lat:.7f}",
        params={"overview": "full", "geometries": "geojson"},
        provider_label="OSRM",
    )
    routes = raw.get("routes") if isinstance(raw, dict) else None
    if not isinstance(routes, list) or not routes:
        raise AppServiceError(
            404,
            "MAP_ROUTE_NOT_FOUND",
            "Không tìm thấy tuyến đường di chuyển giữa hai vị trí này.",
        )
    primary = routes[0]
    try:
        road_distance_m = max(0, int(round(float(primary["distance"]))))
        duration_sec = max(1, int(round(float(primary["duration"]))))
    except (KeyError, TypeError, ValueError):
        raise AppServiceError(
            502,
            "MAP_INVALID_RESPONSE",
            "Dữ liệu tuyến đường trả về không hợp lệ.",
        ) from None

    geom = primary.get("geometry")
    coords: list[list[float]] = []
    if isinstance(geom, dict) and isinstance(geom.get("coordinates"), list):
        for pair in geom["coordinates"]:
            if isinstance(pair, (list, tuple)) and len(pair) >= 2:
                try:
                    c_lng = float(pair[0])
                    c_lat = float(pair[1])
                    if math.isfinite(c_lng) and math.isfinite(c_lat):
                        coords.append([c_lng, c_lat])
                except (TypeError, ValueError):
                    continue

    result = {
        "basis": "OSRM_OSM_ROAD",
        "vehicle": safe_vehicle,
        "road_distance_m": road_distance_m,
        "road_distance_km": round(road_distance_m / 1000.0, 2),
        "duration_seconds": duration_sec,
        "geometry_type": "LineString",
        "coordinates_lng_lat": coords,
    }
    _cache_set(_ROUTE_CACHE, cache_key, result, _ROUTE_TTL_SEC)
    return result
