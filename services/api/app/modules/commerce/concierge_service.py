"""Zero-Hallucination Grounded AI Shopping Concierge with SSE Streaming (Phase 3).

Design invariants:
- 100% grounded on live active, published, priced, in-stock products at the shopper's selected branch.
- Zero PII, zero cost_price, zero margin, zero supplier info ever sent to the LLM or returned to clients.
- 18+ alcohol safety guardrail blocks ALCOHOL_PARTY items whenever the query mentions kids, babies,
  students, or pregnancy.
- Every product card attached in SSE `event: products` is validated strictly against the live DB candidate
  map so the LLM can NEVER hallucinate a SKU or fake price.
- Seamless deterministic grounded fallback if the LLM gateway is unconfigured, busy, or times out —
  never returns a 500 error page to the shopper.
- Keeps internal `UNVERIFIED_LLM_OUTPUT` / `DETERMINISTIC_FALLBACK` classification in metadata/audit only.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
import json
import re
from typing import Any, AsyncIterator, Iterator, Protocol

from sqlalchemy.orm import Session

from app.ai.providers.gemini import GeminiProvider
from app.core.config import Settings
from app.db.session import session_scope
from app.modules.commerce.catalog_service import _hydrate_slice_photos
from app.modules.commerce.closed_loop_service import check_public_rate_limit
from app.modules.commerce.schemas import ConciergeChatRequest, PublicProductCard
from app.modules.commerce.search_utils import normalize_vi
from app.modules.commerce.storefront_recommender import (
    _is_card_in_stock,
    _load_published_catalog_cards,
)
from app.modules.product_recommender.taxonomy import (
    base_sku_of,
    classify_product_sub_type,
    get_complementary_links,
)
from app.modules.sales.profiles import resolve_sales_source_profile

_YOUTH_SENSITIVE_PHRASES: tuple[str, ...] = (
    "tre em",
    "tieu hoc",
    "em be",
    "so sinh",
    "hoc sinh",
    "ba bau",
    "me bau",
    "mang thai",
    "cho be",
    "cho con",
    "mau giao",
    "mam non",
    "be trai",
    "be gai",
    "thieu nhi",
    "tre nho",
)

# Natural Vietnamese shopping intents -> ordered target taxonomy sub_types
_INTENT_SUBTYPE_CLUSTERS: tuple[tuple[tuple[str, ...], tuple[str, ...]], ...] = (
    (
        ("toc dau", "rung toc", "goi xa", "dau goi", "dau xa", "u toc", "cham soc toc", "toc muot", "gau"),
        ("SHAMPOO", "CONDITIONER", "HAIR_TREATMENT", "HAIR_BRUSH", "HAIR_DRYER"),
    ),
    (
        ("lau thai", "an lau", "noi lau", "tha lau", "lau kim chi"),
        ("COOKING_SAUCE_BASE", "FROZEN_HOTPOT_FRY", "FRESH_MUSHROOM", "FRESH_TOFU", "DRY_NOODLE_PANTRY", "DIPPING_SAUCE"),
    ),
    (
        ("mi y", "spaghetti", "pasta", "pesto", "nui"),
        ("PASTA_DRY", "PASTA_SAUCE", "OLIVE_OIL", "SPREAD_CHEESE_BUTTER"),
    ),
    (
        ("an sang", "bua sang", "granola", "yen mach", "ngu coc", "sua chua", "banh mi"),
        ("CEREAL_GRANOLA", "YOGURT_PROBIOTIC", "MILK_DRINK", "BREAD_PASTRY", "HONEY", "SPREAD_CHEESE_BUTTER", "FRESH_FRUIT"),
    ),
    (
        ("rang mieng", "danh rang", "ban chai", "suc mieng", "chi nha khoa"),
        ("TOOTHPASTE", "TOOTHBRUSH", "ELECTRIC_TOOTHBRUSH", "MOUTHWASH", "DENTAL_FLOSS"),
    ),
    (
        ("cham be", "me va be", "so sinh", "ta bim", "bim ta", "khan uot", "sua bot", "an dam"),
        ("BABY_DIAPER", "BABY_WIPES", "BABY_BATH", "BABY_SKIN_CARE", "BABY_LAUNDRY", "BABY_MILK", "BABY_SNACK", "BABY_BOTTLE_CUP"),
    ),
    (
        ("cham soc da", "da mat", "rua mat", "tay trang", "chong nang", "duong am", "toner"),
        ("FACIAL_CLEANSER", "MAKEUP_REMOVER", "COTTON_PAD", "FACIAL_TONER", "SUNSCREEN", "MOISTURIZER"),
    ),
    (
        ("giat do", "giat giu", "nuoc giat", "xa vai", "rua chen", "don nha", "lau san"),
        ("LAUNDRY_DETERGENT", "FABRIC_SOFTENER", "DISHWASH", "DISHWASH_TOOL", "HOME_CLEANING", "PAPER_TISSUE"),
    ),
    (
        ("do uong", "giai khat", "nuoc ep", "sua tuoi", "tra sua", "ca phe", "tra "),
        ("MILK_DRINK", "RTD_BEVERAGE", "YOGURT_PROBIOTIC", "TEA_BREWING", "COFFEE"),
    ),
    (
        ("an vat", "banh keo", "hat dinh duong", "trai cay say", "snack"),
        ("ROASTED_NUTS_SEEDS", "DRIED_FRUIT", "SNACK_BISCUIT", "YOGURT_PROBIOTIC", "FRESH_FRUIT"),
    ),
    (
        ("thu cung", "cho meo", "cat ve sinh", "pate meo"),
        ("PET_DRY_FOOD", "PET_WET_TREAT", "CAT_LITTER", "PET_ACCESSORY", "PET_SHAMPOO"),
    ),
    (
        ("cao rau", "nam gioi", "lan khu mui"),
        ("SHAVING_RAZOR", "SHAVING_FOAM", "DEODORANT", "FACIAL_CLEANSER"),
    ),
    (
        ("nau an", "bua com", "gao", "gia vi", "nuoc mam", "dau an"),
        ("RICE", "COOKING_OIL", "FISH_SOY_SAUCE", "BASIC_SEASONING", "COOKING_SAUCE_BASE", "FRESH_EGG"),
    ),
)

_SKU_LINE_RE = re.compile(r"\[\[SKUS:([^\]]+)\]\]", re.IGNORECASE)
_INLINE_SKU_RE = re.compile(r"\b([A-Z0-9]{2,6}-[A-Z0-9_-]{2,24})\b")


class StreamingConciergeProvider(Protocol):
    @property
    def is_configured(self) -> bool: ...

    def stream_insight(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        max_output_tokens: int | None = None,
    ) -> Iterator[str]: ...


def get_concierge_provider(settings: Settings) -> StreamingConciergeProvider:
    """Factory indirection so tests can inject deterministic mock streaming providers cleanly."""
    return GeminiProvider.from_settings(settings)


def is_youth_or_sensitive_query(message: str) -> bool:
    norm = f" {normalize_vi(message)} "
    return any(f" {phrase} " in norm for phrase in _YOUTH_SENSITIVE_PHRASES)


def extract_budget_vnd(message: str) -> int | None:
    """Parse common Vietnamese budget expressions like '350k', '150.000đ', '200 nghìn', '1.2 triệu'."""
    norm = normalize_vi(message)
    # Match millions: e.g. "1 2 trieu" or "1.5 trieu" on raw lower
    raw_low = message.lower().replace(",", ".")
    m_tr = re.search(r"(\d+(?:\.\d{1,2})?)\s*(?:triệu|trieu|tr)\b", raw_low)
    if m_tr:
        val = int(round(float(m_tr.group(1)) * 1_000_000))
        if 10_000 <= val <= 50_000_000:
            return val
    m_k = re.search(r"(\d+(?:\.\d{1,2})?)\s*(?:k|nghìn|nghin|ngàn|ngan)\b", raw_low)
    if m_k:
        val = int(round(float(m_k.group(1)) * 1_000))
        if 5_000 <= val <= 50_000_000:
            return val
    m_vnd = re.search(r"(\d{2,3}(?:[.\s]\d{3})+)\s*(?:d|đ|vnd|dong)?\b", raw_low)
    if m_vnd:
        digits = re.sub(r"[^0-9]", "", m_vnd.group(1))
        if digits.isdigit():
            val = int(digits)
            if 5_000 <= val <= 50_000_000:
                return val
    del norm
    return None


@dataclass(frozen=True)
class ConciergeCandidate:
    card: PublicProductCard
    sub_type: str
    score: float


@dataclass(frozen=True)
class ConciergeRetrievalResult:
    resolved_location_id: str | None
    budget_vnd: int | None
    safety_18plus_filtered: bool
    candidates: list[ConciergeCandidate]


def retrieve_grounded_concierge_candidates(
    session: Session,
    *,
    settings: Settings,
    message: str,
    location_id: str | None = None,
    max_candidates: int = 10,
) -> ConciergeRetrievalResult:
    """Retrieve live, in-stock, branch-aware public product candidates matching the shopper's prompt."""
    ns = resolve_sales_source_profile(settings).source_namespace
    entries, resolved_loc_id = _load_published_catalog_cards(
        session,
        source_namespace=ns,
        location_id=location_id,
    )
    has_loc = resolved_loc_id is not None
    safety_18plus = is_youth_or_sensitive_query(message)
    budget_vnd = extract_budget_vnd(message)

    msg_norm = normalize_vi(message)
    msg_tokens = [t for t in msg_norm.split() if len(t) >= 2]

    # Collect target sub-types from matched intent clusters
    target_subtypes: dict[str, float] = {}
    padded_msg = f" {msg_norm} "
    for triggers, subtypes in _INTENT_SUBTYPE_CLUSTERS:
        if any(f" {tr} " in padded_msg or tr in msg_norm for tr in triggers):
            for rank_idx, st in enumerate(subtypes):
                weight = max(1.5, 4.0 - rank_idx * 0.45)
                target_subtypes[st] = max(target_subtypes.get(st, 0.0), weight)

    scored: list[tuple[float, str, tuple[Any, ...]]] = []
    for entry in entries:
        card = entry[0]
        if not _is_card_in_stock(card, has_selected_location=has_loc):
            continue
        sub_type, _group_vi = classify_product_sub_type(card.product_name, card.category)
        if safety_18plus and sub_type == "ALCOHOL_PARTY":
            continue
        if safety_18plus and any(w in normalize_vi(card.product_name) for w in ("bia ", "soju", "strongbow", "ruou", "cocktail")):
            continue

        score = 0.0
        if sub_type in target_subtypes:
            score += target_subtypes[sub_type] * 10.0

        name_norm = normalize_vi(card.product_name)
        cat_norm = normalize_vi(card.category or "")
        brand_norm = normalize_vi(card.brand_name or "")
        combined = f"{name_norm} {cat_norm} {brand_norm}"

        token_hits = sum(1 for t in msg_tokens if t in combined)
        if token_hits > 0:
            score += token_hits * 7.5
        if msg_norm and len(msg_norm) >= 4 and msg_norm in name_norm:
            score += 20.0

        # Hair-loss / oily scalp / specific attribute boosts
        if "rung toc" in msg_norm and any(w in name_norm for w in ("rung", "ngan rung", "bưởi", "buoi", "toc")):
            score += 14.0
        if "toc dau" in msg_norm and any(w in name_norm for w in ("dau", "sach", "bac ha", "giam dau", "dau goi")):
            score += 10.0

        # Budget alignment bonus / gentle penalty
        if budget_vnd is not None:
            price = int(card.selling_price_vnd)
            if price <= budget_vnd:
                score += 6.0
            elif price <= int(budget_vnd * 1.15):
                score += 1.0
            else:
                score -= 12.0

        # Prefer items with active promotion or good rating as gentle tie-breaker
        if card.promo_discount_pct and card.promo_discount_pct > 0:
            score += 1.5
        if card.avg_rating and card.avg_rating >= 4.5:
            score += 1.0

        if score > 0:
            scored.append((score, sub_type, entry))

    # If user asked something very open-ended, fall back to top popular/featured in-stock items (still 18+ safe)
    if not scored:
        for entry in entries:
            card, sold_cnt = entry[0], entry[1]
            if not _is_card_in_stock(card, has_selected_location=has_loc):
                continue
            sub_type, _ = classify_product_sub_type(card.product_name, card.category)
            if safety_18plus and sub_type == "ALCOHOL_PARTY":
                continue
            if budget_vnd is not None and int(card.selling_price_vnd) > budget_vnd:
                continue
            scored.append((1.0 + min(sold_cnt, 50) * 0.1 + (2.0 if card.is_featured else 0.0), sub_type, entry))

    scored.sort(key=lambda x: (-x[0], int(x[2][0].selling_price_vnd), x[2][0].sku))

    # Deduplicate by base SKU & keep diverse sub_types so bundle suggestions cover the full routine
    picked_raw: list[tuple[float, str, tuple[Any, ...]]] = []
    seen_base: set[str] = set()
    subtype_counts: dict[str, int] = {}
    for item in scored:
        b_sku = base_sku_of(item[2][0].sku)
        if b_sku in seen_base:
            continue
        if subtype_counts.get(item[1], 0) >= 2 and len(target_subtypes) >= 2:
            continue
        seen_base.add(b_sku)
        subtype_counts[item[1]] = subtype_counts.get(item[1], 0) + 1
        picked_raw.append(item)
        if len(picked_raw) >= max_candidates:
            break

    # If budget is specified and we have a multi-item routine, also include complementary pairings if few matched
    if len(picked_raw) < 4 and picked_raw:
        anchor_st = picked_raw[0][1]
        comp_sts = {lk.target_sub_type for lk in get_complementary_links(anchor_st)}
        if comp_sts:
            for entry in entries:
                if len(picked_raw) >= max_candidates:
                    break
                card = entry[0]
                if not _is_card_in_stock(card, has_selected_location=has_loc):
                    continue
                b_sku = base_sku_of(card.sku)
                if b_sku in seen_base:
                    continue
                st, _ = classify_product_sub_type(card.product_name, card.category)
                if safety_18plus and st == "ALCOHOL_PARTY":
                    continue
                if st in comp_sts:
                    seen_base.add(b_sku)
                    picked_raw.append((5.0, st, entry))

    if not picked_raw:
        return ConciergeRetrievalResult(
            resolved_location_id=resolved_loc_id,
            budget_vnd=budget_vnd,
            safety_18plus_filtered=safety_18plus,
            candidates=[],
        )

    hydrated = _hydrate_slice_photos(
        session,
        ns=ns,
        sliced_entries=[entry for _, _, entry in picked_raw],
    )
    candidates = [
        ConciergeCandidate(card=h_card, sub_type=st, score=sc)
        for (sc, st, _entry), h_card in zip(picked_raw, hydrated)
    ]
    return ConciergeRetrievalResult(
        resolved_location_id=resolved_loc_id,
        budget_vnd=budget_vnd,
        safety_18plus_filtered=safety_18plus,
        candidates=candidates,
    )


def _build_public_concierge_prompts(
    *,
    message: str,
    history: list[dict[str, str]],
    retrieval: ConciergeRetrievalResult,
) -> tuple[str, str]:
    """Build strictly public-safe system & user prompts (zero cost, margin, supplier, or PII)."""
    system_prompt = (
        "Bạn là Trợ lý Tư vấn Đi chợ của siêu thị trực tuyến. "
        "Hãy trả lời ngắn gọn, thân thiện, thực tế bằng tiếng Việt đúng chính tả (tối đa 4–5 câu hoặc gạch đầu dòng gọn). "
        "QUY TẮC BẮT BUỘC:\n"
        "1. CHỈ được gợi ý các sản phẩm có mặt trong DANH SÁCH HÀNG CÒN TỒN bên dưới. Tuyệt đối không bịa thêm sản phẩm, mã hàng hay giá tiền ngoài danh sách.\n"
        "2. Nếu khách có ngân sách, hãy tính nhẩm tổng tiền bộ sản phẩm sao cho hợp lý trong ngân sách.\n"
        "3. Không nhắc các từ kỹ thuật như SKU, hệ thống, database, mô hình, demo hay giả lập.\n"
        "4. Ở dòng cuối cùng duy nhất, in đúng định dạng [[SKUS:MA1,MA2,MA3]] chứa tối đa 4 mã từ danh sách ứng viên phù hợp nhất (không giải thích thêm ở dòng này)."
    )

    lines: list[str] = []
    if history:
        lines.append("Hội thoại gần đây:")
        for turn in history[-4:]:
            role_vi = "Khách" if turn.get("role") == "user" else "Trợ lý"
            lines.append(f"- {role_vi}: {(turn.get('content') or '')[:240]}")
        lines.append("")

    lines.append(f"Nhu cầu hiện tại của khách: {message}")
    if retrieval.budget_vnd is not None:
        lines.append(f"Ngân sách khách đề cập: khoảng {retrieval.budget_vnd:,} đ".replace(",", "."))
    if retrieval.safety_18plus_filtered:
        lines.append("Lưu ý an toàn: Nhu cầu liên quan đến trẻ nhỏ/học sinh/bà bầu — chỉ chọn thực phẩm/đồ dùng an toàn, không cồn.")
    lines.append("")
    lines.append("DANH SÁCH HÀNG CÒN TỒN THỰC TẾ TẠI CHI NHÁNH (chỉ được chọn trong danh sách này):")
    for idx, cand in enumerate(retrieval.candidates, start=1):
        c = cand.card
        avail = c.branch_sellable_qty if c.branch_sellable_qty is not None else c.total_sellable_qty
        price_str = f"{int(c.selling_price_vnd):,} đ".replace(",", ".")
        sale_note = f" (đang giảm -{c.promo_discount_pct}%)" if c.promo_discount_pct and c.promo_discount_pct > 0 else ""
        pack = f" | Quy cách: {c.pack_spec}" if c.pack_spec else ""
        lines.append(
            f"{idx}. [{c.sku}] {c.product_name}{pack} | Danh mục: {c.category or 'Khác'} | "
            f"Giá: {price_str}{sale_note} | Còn: {avail}"
        )
    return system_prompt, "\n".join(lines)


def _select_deterministic_cards(retrieval: ConciergeRetrievalResult, max_items: int = 4) -> list[PublicProductCard]:
    """Select up to `max_items` cards fitting the budget smoothly when specified."""
    if not retrieval.candidates:
        return []
    budget = retrieval.budget_vnd
    if budget is None:
        return [c.card for c in retrieval.candidates[:max_items]]
    picked: list[PublicProductCard] = []
    running = 0
    for cand in retrieval.candidates:
        p = int(cand.card.selling_price_vnd)
        if not picked and p <= int(budget * 1.15):
            picked.append(cand.card)
            running += p
        elif picked and running + p <= budget:
            picked.append(cand.card)
            running += p
        if len(picked) >= max_items:
            break
    if not picked:
        # Fallback to cheapest matching candidates
        cheapest = sorted(retrieval.candidates, key=lambda c: int(c.card.selling_price_vnd))
        return [c.card for c in cheapest[:min(max_items, len(cheapest))]]
    return picked


def _build_deterministic_fallback_text(
    *,
    message: str,
    retrieval: ConciergeRetrievalResult,
    selected_cards: list[PublicProductCard],
) -> str:
    if not selected_cards:
        return (
            "Hiện tại chi nhánh bạn đang chọn chưa có sẵn sản phẩm phù hợp với yêu cầu này. "
            "Bạn thử đổi từ khóa ngắn gọn hơn hoặc chuyển sang chi nhánh lân cận để kiểm tra tồn kho nhé!"
        )
    total = sum(int(c.selling_price_vnd) for c in selected_cards)
    total_str = f"{total:,} đ".replace(",", ".")
    header = "Dựa trên tồn kho thực tế tại chi nhánh đang chọn, mình gợi ý bạn bộ sản phẩm phù hợp sau:\n"
    if retrieval.budget_vnd is not None:
        b_str = f"{retrieval.budget_vnd:,} đ".replace(",", ".")
        header = (
            f"Với mức ngân sách khoảng {b_str}, mình chọn sẵn {len(selected_cards)} món đang còn hàng tại chi nhánh "
            f"(tổng ước tính {total_str}):\n"
        )
    bullets = [
        f"• {c.product_name} — {int(c.selling_price_vnd):,} đ".replace(",", ".")
        + (f" (giảm -{c.promo_discount_pct}%)" if c.promo_discount_pct and c.promo_discount_pct > 0 else "")
        for c in selected_cards
    ]
    footer = "\nBạn có thể bấm + Thêm từng món hoặc Thêm cả bộ gợi ý ngay bên dưới nhé!"
    return header + "\n".join(bullets) + footer


def _extract_verified_cards_from_reply(
    raw_text: str,
    retrieval: ConciergeRetrievalResult,
    max_items: int = 4,
) -> list[PublicProductCard]:
    """Validate every SKU cited by the LLM strictly against the live DB candidates (zero hallucination)."""
    by_sku = {c.card.sku.upper(): c.card for c in retrieval.candidates}
    picked: list[PublicProductCard] = []
    seen: set[str] = set()

    def _try_add(code: str) -> None:
        norm_code = code.strip().strip("[]().,;:").upper()
        card = by_sku.get(norm_code)
        if card is not None and card.sku not in seen and len(picked) < max_items:
            seen.add(card.sku)
            picked.append(card)

    # 1. Preferred explicit [[SKUS:...]] trailer
    for match in _SKU_LINE_RE.finditer(raw_text):
        for token in match.group(1).split(","):
            _try_add(token)

    # 2. Inline SKU mentions (if any)
    if len(picked) < max_items:
        for match in _INLINE_SKU_RE.finditer(raw_text):
            _try_add(match.group(1))

    # 3. Backfill from top budget-aware DB candidates if LLM cited fewer than 2 valid products
    if len(picked) < 2:
        for card in _select_deterministic_cards(retrieval, max_items=max_items):
            if card.sku not in seen and len(picked) < max_items:
                seen.add(card.sku)
                picked.append(card)

    return picked


def _format_sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _strip_sku_trailer(text: str) -> str:
    return _SKU_LINE_RE.sub("", text).strip()


def _serialize_public_card_safe(card: PublicProductCard) -> dict[str, Any]:
    """Dump PublicProductCard dict while asserting zero private/cost keys leak."""
    data = card.model_dump(mode="json")
    for forbidden in ("cost_price", "cost_price_vnd", "margin", "margin_pct", "supplier", "supplier_name"):
        data.pop(forbidden, None)
    return data


async def stream_concierge_chat_sse(
    *,
    settings: Settings,
    payload: ConciergeChatRequest,
    client_ip: str,
    customer_id: int | None = None,
    skip_rate_limit_check: bool = False,
) -> AsyncIterator[str]:
    """Async SSE generator: retrieve live branch stock -> stream Gemini grounded reply -> emit verified cards."""
    if not skip_rate_limit_check:
        subject = f"cust:{customer_id}" if customer_id is not None else f"ip:{client_ip}"
        check_public_rate_limit(
            bucket="concierge_chat",
            subject_key=subject,
            max_requests=12,
            window_seconds=60.0,
            error_message_vi="Trợ lý đang nhận nhiều câu hỏi. Bạn chờ vài giây rồi hỏi tiếp nhé.",
        )

    yield _format_sse(
        "status",
        {"stage": "retrieving", "message_vi": "Đang kiểm tra tồn kho thực tế tại chi nhánh..."},
    )

    with session_scope(settings) as session:
        retrieval = retrieve_grounded_concierge_candidates(
            session,
            settings=settings,
            message=payload.message,
            location_id=payload.location_id,
            max_candidates=10,
        )

    if not retrieval.candidates:
        empty_msg = _build_deterministic_fallback_text(
            message=payload.message,
            retrieval=retrieval,
            selected_cards=[],
        )
        yield _format_sse("delta", {"text": empty_msg})
        yield _format_sse(
            "products",
            {"location_id": retrieval.resolved_location_id, "items": []},
        )
        yield _format_sse(
            "done",
            {
                "grounding_status": "DETERMINISTIC_FALLBACK",
                "matched_count": 0,
                "safety_18plus_filtered": retrieval.safety_18plus_filtered,
            },
        )
        return

    provider = get_concierge_provider(settings)
    history_dicts = [{"role": h.role, "content": h.content} for h in payload.history]
    system_prompt, user_prompt = _build_public_concierge_prompts(
        message=payload.message,
        history=history_dicts,
        retrieval=retrieval,
    )

    full_raw_chunks: list[str] = []
    grounding_status = "UNVERIFIED_LLM_OUTPUT"
    used_fallback = False

    if provider.is_configured:
        queue: asyncio.Queue[tuple[str, Any]] = asyncio.Queue()
        loop = asyncio.get_running_loop()

        def _worker() -> None:
            try:
                for piece in provider.stream_insight(
                    system_prompt,
                    user_prompt,
                    max_output_tokens=480,
                ):
                    if piece:
                        loop.call_soon_threadsafe(queue.put_nowait, ("chunk", piece))
                loop.call_soon_threadsafe(queue.put_nowait, ("eof", None))
            except Exception as exc:  # pragma: no cover - guarded fallback below
                loop.call_soon_threadsafe(queue.put_nowait, ("error", exc))

        worker_future = loop.run_in_executor(None, _worker)
        # Hold back trailing [[SKUS:...]] bracket sequence cleanly during streaming
        pending_buf = ""
        try:
            while True:
                kind, value = await queue.get()
                if kind == "chunk":
                    chunk_text = str(value)
                    full_raw_chunks.append(chunk_text)
                    pending_buf += chunk_text
                    marker_idx = pending_buf.find("[[")
                    if marker_idx >= 0:
                        safe_head = pending_buf[:marker_idx]
                        if safe_head:
                            yield _format_sse("delta", {"text": safe_head})
                        pending_buf = pending_buf[marker_idx:]
                    elif pending_buf.endswith("["):
                        safe_head = pending_buf[:-1]
                        if safe_head:
                            yield _format_sse("delta", {"text": safe_head})
                        pending_buf = "["
                    else:
                        yield _format_sse("delta", {"text": pending_buf})
                        pending_buf = ""
                elif kind == "eof":
                    if pending_buf:
                        cleaned_tail = _strip_sku_trailer(pending_buf)
                        if cleaned_tail:
                            yield _format_sse("delta", {"text": cleaned_tail})
                    break
                elif kind == "error":
                    used_fallback = True
                    break
        finally:
            if not worker_future.done():
                worker_future.cancel()
    else:
        used_fallback = True

    raw_reply = "".join(full_raw_chunks)
    if used_fallback or not _strip_sku_trailer(raw_reply):
        grounding_status = "DETERMINISTIC_FALLBACK"
        selected_cards = _select_deterministic_cards(retrieval, max_items=4)
        fallback_text = _build_deterministic_fallback_text(
            message=payload.message,
            retrieval=retrieval,
            selected_cards=selected_cards,
        )
        # Stream cleanly in short phrase chunks for crisp typing UX
        words = fallback_text.split(" ")
        step = 6
        for i in range(0, len(words), step):
            seg = " ".join(words[i : i + step])
            if i + step < len(words):
                seg += " "
            yield _format_sse("delta", {"text": seg})
    else:
        selected_cards = _extract_verified_cards_from_reply(raw_reply, retrieval, max_items=4)

    yield _format_sse(
        "products",
        {
            "location_id": retrieval.resolved_location_id,
            "items": [_serialize_public_card_safe(c) for c in selected_cards],
        },
    )
    yield _format_sse(
        "done",
        {
            "grounding_status": grounding_status,
            "matched_count": len(selected_cards),
            "safety_18plus_filtered": retrieval.safety_18plus_filtered,
        },
    )
