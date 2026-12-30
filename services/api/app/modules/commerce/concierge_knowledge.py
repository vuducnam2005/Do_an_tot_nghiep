"""What the shopping assistant may know, and how it reads a shopper's question.

Everything here comes from the public side of the shop: published products, stores, offers and policies.
Revenue, cost, profit, suppliers, staff and other customers are never loaded, so no wording of a question
can bring them out. Questions about them are recognised only to answer politely instead of guessing.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime
import math
import re
import unicodedata
from typing import Any, Literal

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.modules.commerce.bank_transfer_service import get_payment_methods_status
from app.modules.commerce.bundle_service import list_shoppable_bundles
from app.modules.commerce.catalog_service import list_public_stores
from app.modules.commerce.loyalty_service import EARN_STEP_VND, MAX_REDEEM_PCT, POINT_VALUE_VND
from app.modules.commerce.schemas import PublicProductCard
from app.modules.commerce.search_utils import normalize_vi
from app.modules.commerce.voucher_service import list_public_vouchers

CatalogEntry = tuple[PublicProductCard, int, datetime | None, tuple[int, int], int]
SortIntent = Literal["price_desc", "price_asc", "best_selling", "discount", "rating", "newest"]

INTERNAL_ANSWER_VI = (
    "Thông tin này là số liệu nội bộ của cửa hàng nên mình không chia sẻ được. "
    "Bạn cứ hỏi mình về sản phẩm, giá bán, khuyến mãi, cơ sở hoặc giao hàng nhé!"
)

# "gia nhập thành viên" (joining the club) is not "giá nhập" (purchase price).
_INTERNAL_RE = re.compile(
    r"\b(doanh thu|doanh so|loi nhuan|gia von|von nhap|nhap vao|nha cung cap|luong nhan vien|ban duoc bao nhieu|bao nhieu (don hang|khach)|gia nhap(?! (thanh|hoi) vien))\b"
)
# These need their accents: "lại", "lời khuyên" and "lai" are everyday words.
_INTERNAL_ACCENTED_RE = re.compile(r"\b(tiền lãi|lãi bao nhiêu|lãi được|lãi mấy|lời bao nhiêu|biên lãi)\b")

_SORT_PHRASES: tuple[tuple[SortIntent, tuple[str, ...]], ...] = (
    ("price_desc", ("dat tien nhat", "dat nhat", "mac nhat", "gia tri cao nhat", "gia cao nhat", "gia lon nhat", "nhieu tien nhat", "dat hon")),
    ("price_asc", ("re tien nhat", "re nhat", "gia thap nhat", "gia re", "it tien nhat", "re hon")),
    ("best_selling", ("ban chay nhat", "ban chay", "mua nhieu nhat", "nhieu nguoi mua", "pho bien nhat", "hot nhat")),
    ("discount", ("giam gia nhieu", "giam nhieu nhat", "giam sau", "khuyen mai", "dang giam gia", "dang sale", "sale")),
    ("rating", ("danh gia cao nhat", "danh gia cao", "danh gia tot", "nhieu sao")),
    ("newest", ("moi nhat", "hang moi", "moi ve", "moi ra mat")),
)

_STOPWORDS = frozenset(
    "a ai anh ban bao bi bot can cac cai cao chi chinh cho chua co con cua cung cu da dang dat dau day den di do doi du dung "
    "duoc duoi em gi gia giup hang hay hien hoi hon it k khac khach khoang khong kieu ko la lam loai mac may minh mon mot mua muon "
    "nao nay nen nha nhat nhe nhieu nhu nhung o on pham qua ra re roi san sao se shop tai tam tao tat ca tham the thi thich "
    "tien tim toi tong tra tren trong tu va vay ve vi voi vua xem y".split()
)
# Goods whose name without accents is an everyday word: "trà"/"trả", "cá"/"cả", "dầu"/"đâu", "bột"/"bớt".
_GOODS_WORDS = frozenset("trà cá cà dầu đậu dâu bột tỏi tăm lá bàn máy bí nến quà quả đỏ tất".split())
_GOODS_PAIRS = frozenset(
    ("nhat ban", "sua chua", "chua cay", "ca phe", "ca hop", "ca ngu", "ca hoi", "dau an", "dau goi", "dau xa", "dau phu", "dau nanh")
    + ("tra sua", "tra xanh", "tra dao", "bot giat", "bot ngot", "bot mi", "bot canh", "ban chai", "qua tet", "gio qua", "thanh cua")
)
_FOLLOW_UP_RE = re.compile(r"\b(thi sao|loai khac|cai khac|mon khac|cai do|loai do|mon do|cai nay|loai nay|mon nay|re hon|dat hon|con khong|con hang)\b")

_AMOUNT_RE = re.compile(
    r"(\d+(?:[.,]\d{1,2})?)\s*(triệu|trieu|tr|k|nghìn|nghin|ngàn|ngan)\b|(\d{1,3}(?:[.\s]\d{3})+)\s*(?:đ|₫|d|vnd|đồng|dong)?"
)
_ABOVE_RE = re.compile(r"\b(tren|hon|tu|toi thieu|it nhat)\s*$")


@dataclass(frozen=True)
class ShopperQuestion:
    """A question reduced to what the catalog can be asked."""

    is_internal: bool
    sort: SortIntent | None
    price_min: int | None
    price_max: int | None
    terms: tuple[str, ...]
    phrases: tuple[str, ...]
    spelled: tuple[str, ...] = ()
    """The terms as the shopper typed them, so "dầu" can be told from "đậu"."""


def _parse_amounts(message: str) -> list[tuple[int, str]]:
    """Money amounts of a message, each with the accent-free words in front of it."""
    low = message.lower()
    found: list[tuple[int, str]] = []
    for match in _AMOUNT_RE.finditer(low):
        if match.group(3):
            value = int(re.sub(r"\D", "", match.group(3)))
        else:
            unit = 1_000_000 if match.group(2).startswith("tr") else 1_000
            value = int(round(float(match.group(1).replace(",", ".")) * unit))
        if 1_000 <= value <= 50_000_000:
            found.append((value, normalize_vi(low[: match.start()])))
    return found


def parse_price_range(message: str) -> tuple[int | None, int | None]:
    """'dưới 50k' -> (None, 50000); 'trên 200k' -> (200000, None); 'từ 50k đến 100k' -> (50000, 100000)."""
    amounts = _parse_amounts(message)
    if not amounts:
        return None, None
    if len(amounts) >= 2 and re.search(r"\b(den|toi)$|\d+ ?k?$", amounts[1][1]):
        low, high = sorted((amounts[0][0], amounts[1][0]))
        return low, high
    value, before = amounts[0]
    return (value, None) if _ABOVE_RE.search(before) else (None, value)


def _terms_of(norm: str, goods: frozenset[str]) -> tuple[tuple[str, ...], tuple[str, ...]]:
    words = norm.split()
    is_term = [w in goods or (w not in _STOPWORDS and not w.isdigit() and len(w) >= 2) for w in words]
    for i in range(len(words) - 1):
        if f"{words[i]} {words[i + 1]}" in _GOODS_PAIRS:
            is_term[i] = is_term[i + 1] = True
    terms = tuple(dict.fromkeys(w for w, keep in zip(words, is_term) if keep))
    phrases = tuple(
        dict.fromkeys(f"{a} {b}" for i, (a, b) in enumerate(zip(words, words[1:])) if is_term[i] or is_term[i + 1])
    )
    return terms, phrases


def read_question(message: str, earlier_questions: Sequence[str] = ()) -> ShopperQuestion:
    """Read a message; a follow-up such as 'loại nào rẻ hơn?' borrows its subject from the question before it."""
    norm = normalize_vi(message)
    is_internal = bool(_INTERNAL_RE.search(norm) or _INTERNAL_ACCENTED_RE.search(message.lower()))
    sort: SortIntent | None = None
    rest = norm
    for intent, phrases in _SORT_PHRASES:
        for phrase in phrases:
            if re.search(rf"\b{phrase}\b", rest):
                sort = sort or intent
                rest = re.sub(rf"\b{phrase}\b", " ", rest)
    # Amounts are read separately; "50k" must not be searched for in names.
    rest = re.sub(r"\b\d+ ?(k|tr|trieu|nghin|ngan|dong|vnd|d)?\b", " ", rest)
    if re.search(r"\bnhật\b(?! bản)", message.lower()):
        rest += " nhat ban"
    typed = re.findall(r"\w+", unicodedata.normalize("NFC", message).lower())
    spelling = {normalize_vi(word): word for word in reversed(typed)}
    if "nhật" in typed:
        spelling |= {"nhat": "nhật", "ban": "bản"}
    terms, phrases_found = _terms_of(rest, frozenset(normalize_vi(word) for word in typed if word in _GOODS_WORDS))
    spelled = tuple(spelling.get(term, term) for term in terms)
    if not terms and _FOLLOW_UP_RE.search(norm):
        for earlier in reversed(earlier_questions):
            before = read_question(earlier)
            if before.terms:
                terms, phrases_found, spelled = before.terms, before.phrases, before.spelled
                break
    price_min, price_max = parse_price_range(message)
    return ShopperQuestion(is_internal, sort, price_min, price_max, terms, phrases_found, spelled)


class CatalogIndex:
    """Word index over the published names, so rare words count for more than 'gói' or 'hộp'."""

    def __init__(self, entries: Sequence[CatalogEntry]) -> None:
        self.names = [normalize_vi(entry[0].product_name) for entry in entries]
        self.groups = [normalize_vi(f"{entry[0].category or ''} {entry[0].brand_name or ''}") for entry in entries]
        self._name_words = [frozenset(name.split()) for name in self.names]
        self._group_words = [frozenset(group.split()) for group in self.groups]
        self._spelled_words = [
            frozenset(re.findall(r"\w+", unicodedata.normalize("NFC", f"{c.product_name} {c.category or ''} {c.brand_name or ''}").lower()))
            for c, *_ in entries
        ]
        seen = Counter(word for words, more in zip(self._name_words, self._group_words) for word in words | more)
        total = max(1, len(entries))
        self._weight: Callable[[str], float] = lambda word: math.log(1 + total / seen[word]) if seen[word] else 0.0

    def _match(self, i: int, term: str, spelled: str) -> float:
        """1 for the word as typed, 0.5 when only the letters without accents agree."""
        if term not in self._name_words[i] and term not in self._group_words[i]:
            return 0.0
        return 1.0 if spelled in self._spelled_words[i] else 0.5

    def coverage(self, i: int, question: ShopperQuestion) -> float:
        """How well this product answers to the words asked for."""
        return sum(self._match(i, term, spelled) for term, spelled in zip(question.terms, question.spelled))

    def has_all(self, i: int, question: ShopperQuestion) -> bool:
        return all(self._match(i, term, spelled) for term, spelled in zip(question.terms, question.spelled))

    def score(self, i: int, question: ShopperQuestion) -> float:
        total = 0.0
        for term, spelled in zip(question.terms, question.spelled):
            total += self._weight(term) * self._match(i, term, spelled) * (3 if term in self._name_words[i] else 1.5)
        padded = f" {self.names[i]} "
        total += sum(6.0 for phrase in question.phrases if f" {phrase} " in padded)
        # Vietnamese names begin with what the thing is: "gạo ST25" is rice, "bánh gạo" is not.
        if question.terms and self.names[i].startswith(question.terms[0]):
            total += 5.0
        return total


def sort_entries(entries: Iterable[CatalogEntry], sort: SortIntent) -> list[CatalogEntry]:
    """The entries that qualify for a ranking, best first."""
    rows = list(entries)
    if sort == "price_desc":
        return sorted(rows, key=lambda e: (-e[0].selling_price_vnd, e[0].sku))
    if sort == "price_asc":
        return sorted(rows, key=lambda e: (e[0].selling_price_vnd, e[0].sku))
    if sort == "best_selling":
        return sorted((e for e in rows if e[1] > 0), key=lambda e: (-e[1], e[0].sku))
    if sort == "discount":
        return sorted((e for e in rows if (e[0].promo_discount_pct or 0) > 0), key=lambda e: (-(e[0].promo_discount_pct or 0), e[0].sku))
    if sort == "rating":
        return sorted((e for e in rows if e[0].avg_rating), key=lambda e: (-(e[0].avg_rating or 0), -e[0].review_count, e[0].sku))
    return sorted((e for e in rows if e[2] is not None), key=lambda e: (-e[2].timestamp(), e[0].sku))  # type: ignore[union-attr]


def format_vnd(value: int) -> str:
    return f"{int(value):,} đ".replace(",", ".")


@dataclass(frozen=True)
class ShopFacts:
    """Public facts of the shop, one group of lines per topic."""

    store_name: str | None
    topics: dict[str, list[str]]


def _store_lines(stores: Sequence[Any]) -> list[str]:
    lines = [f"Cửa hàng có {len(stores)} cơ sở bán trực tuyến:"]
    for s in stores:
        phone = f", điện thoại {s.contact_phone}" if s.contact_phone else ""
        lines.append(f"- {s.location_name}: {s.address_line or s.district_name or ''}, mở cửa {s.open_time_hhmm}–{s.close_time_hhmm}{phone}")
    return lines


def _delivery_lines(stores: Sequence[Any]) -> list[str]:
    if not stores:
        return []
    s = stores[0]
    return [
        f"Phí giao hàng: {s.shipping_policy_summary_vi} Phạm vi giao tối đa khoảng {s.service_radius_km:g} km từ cơ sở.",
        f"Đơn đặt trước {s.order_cutoff_hhmm} được xử lý trong ngày; chuẩn bị khoảng {s.prep_time_minutes} phút.",
        f"Nhận tại quầy: không mất phí giao, hàng được giữ {s.pickup_hold_hours} giờ.",
    ]


def build_shop_facts(
    session: Session, *, settings: Settings, entries: Sequence[CatalogEntry], in_stock: Sequence[CatalogEntry], location_id: str | None
) -> ShopFacts:
    stores = list_public_stores(session, settings=settings)
    chosen = next((s for s in stores if s.location_id == location_id), None)
    vouchers = [v for v in list_public_vouchers(session, settings=settings, location_id=location_id).vouchers if not v.is_exhausted]
    bundles = list_shoppable_bundles(session, settings=settings, location_id=location_id).bundles
    methods = [m for m in get_payment_methods_status(settings).methods if m.enabled]

    by_category: dict[str, list[int]] = {}
    for card, *_ in in_stock:
        by_category.setdefault(card.category or "Khác", []).append(card.selling_price_vnd)
    sales: dict[str, list[PublicProductCard]] = {}
    for card, *_ in in_stock:
        if card.active_promo_label and card.promo_discount_pct:
            sales.setdefault(card.active_promo_label, []).append(card)

    return ShopFacts(
        store_name=chosen.location_name if chosen else None,
        topics={
            "stores": _store_lines(stores),
            "delivery": _delivery_lines([chosen] if chosen else stores),
            "payment": [f"Thanh toán: {m.label_vi}. {m.description_vi}" for m in methods],
            "vouchers": [f"Mã {v.coupon_code}: {v.title}. {v.condition_summary_vi}. Lưu tại trang Kho Voucher." for v in vouchers]
            or ["Hiện chưa có mã giảm giá nào đang mở."],
            "sale": [
                f"Khuyến mãi \"{label}\": {len(cards)} sản phẩm, giảm đến {max(c.promo_discount_pct or 0 for c in cards)}%"
                + (f", đến hết {min(ends):%d/%m/%Y}." if (ends := [c.promo_ends_at for c in cards if c.promo_ends_at]) else ".")
                for label, cards in sales.items()
            ]
            or ["Hiện chưa có sản phẩm nào đang giảm giá trực tiếp."],
            "combos": [f"Combo {b.title}: {format_vnd(b.total_price_vnd)}" for b in bundles],
            "loyalty": [
                f"Tích điểm: mỗi {format_vnd(int(EARN_STEP_VND))} tiền hàng được 1 điểm, 1 điểm = {format_vnd(int(POINT_VALUE_VND))}, "
                f"dùng điểm giảm tối đa {int(MAX_REDEEM_PCT * 100)}% tiền hàng mỗi đơn. Xem điểm trong trang Tài khoản."
            ],
            "returns": [
                "Đổi trả: khách kiểm hàng khi nhận; được đổi trả nếu bao bì rách, hàng lỗi hoặc giao nhầm. Gửi yêu cầu trong mục Đơn hàng.",
                "Theo dõi, hủy hoặc hỏi về một đơn cụ thể: mở mục Đơn hàng, hoặc nhắn nhân viên ở trang Hỗ trợ khách hàng.",
            ],
            "catalog": [
                f"Cửa hàng đang bán {len(entries)} sản phẩm, {len(in_stock)} sản phẩm còn hàng"
                + (f" tại {chosen.location_name}." if chosen else " trên toàn chuỗi.")
            ]
            + [
                f"- {name}: {len(prices)} sản phẩm, giá {format_vnd(min(prices))} đến {format_vnd(max(prices))}"
                for name, prices in sorted(by_category.items())
            ],
        },
    )


_TOPIC_TRIGGERS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("vouchers", ("voucher", "ma giam", "ma uu dai", "ma khuyen mai", "coupon")),
    ("delivery", ("giao hang", "phi ship", "ship", "van chuyen", "phi giao", "nhan tai quay")),
    ("payment", ("thanh toan", "chuyen khoan", "vnpay", "tien mat", "cod", "quet ma")),
    ("returns", ("doi tra", "tra hang", "hoan tien", "huy don", "don hang", "hang loi")),
    ("loyalty", ("tich diem", "diem thuong", "hoi vien", "thanh vien")),
    ("stores", ("co so", "chi nhanh", "dia chi", "mo cua", "dong cua", "may gio", "o dau", "so dien thoai", "hotline")),
    ("combos", ("combo", "tron bo")),
    ("sale", ("khuyen mai", "dang giam", "uu dai", "sale")),
    ("catalog", ("bao nhieu san pham", "bao nhieu mat hang", "ban nhung gi", "ban gi", "co nhung gi", "danh muc", "nhom hang")),
)


def topics_of(message: str) -> list[str]:
    """Shop topics a message is about, for answering without the language model."""
    padded = f" {normalize_vi(message)} "
    return [topic for topic, triggers in _TOPIC_TRIGGERS if any(f" {t} " in padded for t in triggers)]
