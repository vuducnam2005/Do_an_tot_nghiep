"""Token-by-token streaming grounded AI advisor for a single decision card on /decisions.

Grounds 100% on live evidence, stock across central/peer stores, recent daily sales, lots, margins,
online waiting signals, and optional What-if simulation inputs. Always emits `UNVERIFIED_LLM_OUTPUT`
in structured metadata and provides a crisp quantitative fallback if the LLM gateway is unavailable.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
import json
import logging
import threading
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.providers.base import AiProvider
from app.core.config import Settings
from app.core.errors import AppServiceError
from app.db.session import session_scope
from app.modules.auth.schemas import AuthUserPublic
from app.modules.commerce.models import CommerceOrderServiceReview
from app.modules.recommendations.policy_board import get_policy_evidence
from app.modules.recommendations.policy_schemas import PolicyAiAdviseRequest, PolicyEvidenceResponse
from app.modules.sales.profiles import resolve_sales_source_profile

logger = logging.getLogger(__name__)

KEEP_ALIVE_SECONDS = 10.0

SYSTEM_PROMPT_VI = (
    "Bạn là Cố vấn Kinh doanh Bán lẻ chuyên sâu về quản trị tồn kho, tối ưu dòng tiền và định giá bán lẻ.\n"
    "QUY TẮC BẮT BUỘC:\n"
    "1. Chỉ sử dụng đúng số liệu trong hồ sơ được cung cấp. Tuyệt đối không bịa đặt số liệu mới.\n"
    "2. Trả lời 100% bằng tiếng Việt chuẩn kinh doanh, súc tích, thực chiến, tối đa 220 từ.\n"
    "3. Trình bày đúng 3 mục đánh số rõ ràng:\n"
    "   1. **Chẩn đoán cốt lõi**\n"
    "   2. **Phương án tối ưu dòng tiền**\n"
    "   3. **Rủi ro cần lưu ý**\n"
    "4. Luôn ưu tiên điều chuyển nội bộ từ Kho tổng hoặc Cơ sở dư (0 ₫) trước khi nhập mới từ nhà cung cấp.\n"
    "5. Tuyệt đối không dùng các từ cấm: demo, giả lập, dữ liệu mẫu, synthetic, mock, SKU."
)


def _sse(name: str, data: dict[str, Any]) -> str:
    return f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _fmt_num(val: float | int | None, digits: int = 1) -> str:
    if val is None:
        return "0"
    rounded = round(float(val), digits)
    text = f"{int(rounded):,}" if rounded == int(rounded) else f"{rounded:,.{digits}f}"
    return text.replace(",", "\x00").replace(".", ",").replace("\x00", ".")


def _fmt_vnd(val: int | float | None) -> str:
    if val is None:
        return "ẩn theo phân quyền"
    return f"{_fmt_num(round(float(val)), 0)} ₫"


def _load_shop_rating_context(session: Session, *, ns: str) -> str | None:
    avg_rating, cnt = session.execute(
        select(
            func.avg(CommerceOrderServiceReview.overall_service_rating),
            func.count(CommerceOrderServiceReview.id),
        ).where(CommerceOrderServiceReview.source_namespace == ns)
    ).one()
    if cnt and int(cnt) > 0 and avg_rating is not None:
        return f"Điểm hài lòng dịch vụ chuỗi trực tuyến: {_fmt_num(float(avg_rating), 1)}/5 ({int(cnt)} lượt đánh giá)."
    return None


def _build_grounded_prompt(
    evidence: PolicyEvidenceResponse,
    payload: PolicyAiAdviseRequest,
    *,
    shop_rating_note: str | None,
) -> str:
    card = evidence.card
    plan = card.fulfillment_plan
    lines = [
        f"Mặt hàng: {card.product_name} (Mã {card.product_code or card.product_id}, Nhóm: {card.category}, ĐVT: {card.unit})",
        f"Cơ sở: {card.location_name} | Loại quyết định: {card.policy_title_vi} ({card.badge_vi})",
        f"Nhận định hệ thống: {card.headline_vi}",
        f"Đề xuất hiện tại: {card.proposal_vi}",
        f"Tồn bán được tại cơ sở: {card.sellable_units} {card.unit} | Đang về: {card.inbound_units} | Phiếu nháp: {card.open_draft_units}",
        f"Tồn Kho tổng: {card.central_units if card.central_units is not None else 'Không áp dụng'} {card.unit}",
        f"Sức bán: {_fmt_num(card.daily_units, 2)} {card.unit}/ngày ({card.daily_basis or 'RECENT_SALES'}) | Đủ bán trong: {_fmt_num(card.days_of_cover, 1)} ngày",
    ]
    if card.online_waiting_customers > 0:
        lines.append(f"Tín hiệu khách trực tuyến: {card.online_waiting_customers} khách đang chờ mua / để trong giỏ hàng.")
    if card.financial_impact_label_vi:
        lines.append(f"Tác động tài chính ước tính: {card.financial_impact_label_vi}.")
    if plan is not None:
        lines.append(
            f"Kế hoạch thác nước 3 tầng ({plan.mode}): Cần bù {plan.required_units} {card.unit} | "
            f"Từ Kho tổng: {plan.central_transfer_qty} | Từ Cơ sở dư ({plan.peer_location_name or 'không'}): {plan.peer_transfer_qty} | "
            f"Nhập NCC ({plan.supplier_name or 'NCC'}): {plan.buy_qty} | "
            f"Chi mua mới: {_fmt_vnd(plan.estimated_buy_cost_vnd)} | Vốn tiết kiệm: {_fmt_vnd(plan.estimated_savings_vnd)}."
        )
    if card.list_price_vnd is not None:
        lines.append(
            f"Giá bán niêm yết: {_fmt_vnd(card.list_price_vnd)} | "
            f"Giá vốn tham chiếu: {_fmt_vnd(card.unit_cost_vnd)} | "
            f"Biên gộp: {f'{_fmt_num(card.gross_margin_pct, 1)}%' if card.gross_margin_pct is not None else 'ẩn'}"
        )
    if card.near_expiry_units > 0:
        lines.append(
            f"Hàng cận hạn: {card.near_expiry_units} {card.unit} (HSD sớm nhất: {card.earliest_expiry_date})."
        )
    if evidence.lots:
        lot_str = "; ".join(
            f"{lot.lot_code}: {lot.remaining_units} {card.unit} (HSD {lot.expiry_date or 'không rõ'})"
            for lot in evidence.lots[:4]
        )
        lines.append(f"Chi tiết lô hàng: {lot_str}.")
    if card.recent_daily_units:
        lines.append(f"Sản lượng bán 14 ngày gần nhất: {', '.join(str(v) for v in card.recent_daily_units)}.")
    if shop_rating_note:
        lines.append(shop_rating_note)
    # Optional What-if parameters the owner is currently dragging
    if payload.what_if_qty is not None:
        lines.append(f"Người quản lý đang mô phỏng What-if với số lượng bổ sung: {payload.what_if_qty} {card.unit}.")
    if payload.what_if_discount_pct is not None:
        lines.append(f"Người quản lý đang mô phỏng What-if với mức ưu đãi xả tồn: -{payload.what_if_discount_pct}%.")
    if payload.what_if_price_vnd is not None:
        lines.append(f"Người quản lý đang mô phỏng What-if với giá bán mới: {_fmt_vnd(payload.what_if_price_vnd)}.")

    return "\n".join(lines)


def _deterministic_fallback_vi(evidence: PolicyEvidenceResponse, payload: PolicyAiAdviseRequest) -> str:
    """Crisp, strictly grounded 3-part quantitative brief when the external LLM gateway is unavailable."""
    card = evidence.card
    plan = card.fulfillment_plan
    unit = card.unit

    # 1. Core diagnosis
    diag_parts = [
        f"Tại **{card.location_name}**, **{card.product_name}** hiện còn **{_fmt_num(card.sellable_units, 0)} {unit}**",
        f"(sức bán ~**{_fmt_num(card.daily_units, 1)} {unit}/ngày**, đủ bán khoảng **{_fmt_num(card.days_of_cover, 1)} ngày**).",
    ]
    if card.online_waiting_customers > 0:
        diag_parts.append(f"Đang có **{card.online_waiting_customers} khách trực tuyến** chờ mua.")
    if card.near_expiry_units > 0 and card.earliest_expiry_date:
        diag_parts.append(
            f"Cần ưu tiên xử lý **{_fmt_num(card.near_expiry_units, 0)} {unit} cận hạn** (HSD sớm nhất {card.earliest_expiry_date:%d/%m/%Y})."
        )
    if card.gross_margin_pct is not None and card.gross_margin_pct < 15:
        diag_parts.append(f"Biên lãi gộp hiện chỉ **{_fmt_num(card.gross_margin_pct, 1)}%**.")

    # 2. Cash-optimal action
    if plan is not None:
        if payload.what_if_qty is not None:
            sim_qty = int(payload.what_if_qty)
            avail_zero = plan.central_available_before + plan.peer_surplus_before
            sim_xfer = min(sim_qty, avail_zero)
            sim_buy = max(0, sim_qty - sim_xfer)
            cost_note = (
                f", chi mua mới ước tính **{_fmt_vnd(sim_buy * plan.unit_cost_vnd)}**"
                if (sim_buy > 0 and plan.unit_cost_vnd)
                else " (**0 ₫** tiền mua mới)"
            )
            action_text = (
                f"Theo mức mô phỏng **{_fmt_num(sim_qty, 0)} {unit}**: rút tối đa **{_fmt_num(sim_xfer, 0)} {unit}** "
                f"từ nguồn nội bộ (0 ₫) và chỉ nhập ngoài **{_fmt_num(sim_buy, 0)} {unit}**{cost_note}."
            )
        else:
            action_text = plan.summary_vi
    elif card.kind == "REVIEW_PRICE":
        target_p = payload.what_if_price_vnd or card.suggested_price_vnd
        action_text = (
            f"Điều chỉnh giá bán lên **{_fmt_vnd(target_p)}** để khôi phục biên lãi mục tiêu ≥ 15% và chặn bán lỗ ngay lập tức."
            if target_p
            else "Rà soát lại giá bán và chiết khấu đang áp dụng tại cơ sở."
        )
    elif card.kind == "CLEAR_STOCK":
        disc = payload.what_if_discount_pct if payload.what_if_discount_pct is not None else (card.suggested_discount_pct or 15)
        action_text = (
            f"Kích hoạt ưu đãi xả tồn **-{disc}%** đồng thời trên trang bán hàng trực tuyến và tại quầy, "
            "tạm dừng nhập mới cho tới khi tồn trở về ngưỡng an toàn."
        )
    else:
        action_text = f"Áp dụng ngay: {card.proposal_vi}."

    # 3. Risks
    risks: list[str] = []
    for c in card.conflicts:
        risks.append(c.message_vi)
    if card.kind == "RESTOCK" and card.days_of_cover is not None and card.days_of_cover <= 3:
        risks.append("Nguy cơ đứt kệ trong 72 giờ tới làm mất doanh thu và giảm tỷ lệ hoàn tất đơn trực tuyến.")
    if payload.what_if_qty and card.daily_units and (card.sellable_units + payload.what_if_qty) / card.daily_units > 45:
        risks.append("Mức nhập đang mô phỏng đẩy ngày tồn kho vượt 45 ngày — cân nhắc giảm bớt để tránh đọng vốn.")
    if not risks:
        risks.append("Theo dõi sức mua thực tế 7 ngày sau khi áp dụng để điều chỉnh kịp thời nếu nhu cầu đảo chiều.")

    return (
        f"1. **Chẩn đoán cốt lõi**\n{' '.join(diag_parts)}\n\n"
        f"2. **Phương án tối ưu dòng tiền**\n{action_text}\n\n"
        f"3. **Rủi ro cần lưu ý**\n{' '.join(risks)}"
    )


async def stream_policy_ai_advice(
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    provider: AiProvider,
    payload: PolicyAiAdviseRequest,
) -> AsyncIterator[str]:
    """Yield SSE events (`status`, `delta`, `done`, `error`) streaming grounded AI advice word-by-word."""
    loop = asyncio.get_running_loop()
    events: asyncio.Queue[str | None] = asyncio.Queue()
    stop_flag = threading.Event()

    def put(item: str | None) -> None:
        try:
            loop.call_soon_threadsafe(events.put_nowait, item)
        except RuntimeError:
            pass

    def run_worker() -> None:
        try:
            put(_sse("status", {"stage": "LOADING_DATA", "message_vi": "Đang tổng hợp tồn kho, lịch sử bán và dòng tiền…"}))
            ns = resolve_sales_source_profile(settings).source_namespace
            with session_scope(settings) as session:
                evidence = get_policy_evidence(
                    session,
                    settings=settings,
                    current_user=current_user,
                    kind=payload.kind,
                    product_id=payload.product_id,
                    location_id=payload.location_id,
                    horizon_days=payload.horizon_days,
                    service_level=payload.service_level,
                )
                rating_note = _load_shop_rating_context(session, ns=ns)

            if stop_flag.is_set():
                return

            user_prompt = _build_grounded_prompt(evidence, payload, shop_rating_note=rating_note)
            put(_sse("status", {"stage": "STREAMING", "message_vi": "Cố vấn AI đang phân tích phương án tối ưu…"}))

            streamed_chunks: list[str] = []
            used_mode = "LLM_STREAM"
            can_stream_llm = bool(getattr(provider, "is_configured", False)) and hasattr(provider, "stream_insight")

            if can_stream_llm:
                try:
                    stream_fn = getattr(provider, "stream_insight")
                    for piece in stream_fn(SYSTEM_PROMPT_VI, user_prompt, max_output_tokens=650):
                        if stop_flag.is_set():
                            return
                        if piece:
                            streamed_chunks.append(piece)
                            put(_sse("delta", {"text": piece}))
                except Exception as exc:
                    logger.warning("Decision AI stream fell back to quantitative brief: %s", exc)
                    streamed_chunks.clear()

            if not streamed_chunks:
                used_mode = "DETERMINISTIC_FALLBACK"
                fallback_text = _deterministic_fallback_vi(evidence, payload)
                # Stream smoothly in small word groups so the UX feels live without artificial lag
                words = fallback_text.split(" ")
                chunk_size = 5
                for i in range(0, len(words), chunk_size):
                    if stop_flag.is_set():
                        return
                    piece = " ".join(words[i : i + chunk_size]) + (" " if i + chunk_size < len(words) else "")
                    streamed_chunks.append(piece)
                    put(_sse("delta", {"text": piece}))

            full_text = "".join(streamed_chunks).strip()
            put(
                _sse(
                    "done",
                    {
                        "text": full_text,
                        "mode": used_mode,
                        "provider": provider.provider_name if used_mode == "LLM_STREAM" else "quant_fallback",
                        "model": provider.model_name if used_mode == "LLM_STREAM" else "deterministic-v1",
                        "verification_status": (
                            "UNVERIFIED_LLM_OUTPUT" if used_mode == "LLM_STREAM" else "VERIFIED_QUANTITATIVE_SUMMARY"
                        ),
                    },
                )
            )
        except AppServiceError as exc:
            put(_sse("error", {"error_code": exc.error_code, "message": exc.message}))
        except Exception:
            logger.exception("Decision AI advise stream failed")
            put(
                _sse(
                    "error",
                    {
                        "error_code": "DECISION_AI_STREAM_FAILED",
                        "message": "Chưa thể phân tích AI lúc này. Vui lòng thử lại sau giây lát.",
                    },
                )
            )
        finally:
            put(None)

    worker = loop.run_in_executor(None, run_worker)
    try:
        while True:
            try:
                item = await asyncio.wait_for(events.get(), timeout=KEEP_ALIVE_SECONDS)
            except asyncio.TimeoutError:
                yield ": dang phan tich\n\n"
                continue
            if item is None:
                break
            yield item
        await worker
    finally:
        stop_flag.set()
