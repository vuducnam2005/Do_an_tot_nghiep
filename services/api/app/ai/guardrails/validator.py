from __future__ import annotations

from fastapi import HTTPException, status

from app.ai.schemas import normalize_question_text
from app.core.errors import AiInvalidResponseError
from app.data_pipeline.schemas import DataClassification

MAX_ANSWER_CHARS = 6_000


def sanitize_question(raw_question: str) -> str:
    """Validate and normalize user question before prompt assembly."""
    cleaned = normalize_question_text(raw_question)
    if len(cleaned) < 3 or len(cleaned) > 500:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Câu hỏi phân tích phải có độ dài từ 3 đến 500 ký tự.",
        )
    return cleaned


def validate_provider_answer(raw_answer: str) -> str:
    """Ensure provider output is non-empty plain text within safe length bounds."""
    cleaned = raw_answer.strip() if isinstance(raw_answer, str) else ""
    if not cleaned or len(cleaned) > MAX_ANSWER_CHARS:
        raise AiInvalidResponseError()
    return cleaned


def build_ai_disclaimer(
    is_demo: bool,
    data_classification: DataClassification | None = None,
) -> str:
    """Return mandatory Vietnamese disclaimer marking AI output as unverified."""
    if data_classification == "EXTERNAL_RESEARCH_DATA":
        return (
            "Diễn giải AI chưa được xác minh, dựa trên số liệu tổng hợp từ nguồn nghiên cứu; "
            "chỉ mang tính hỗ trợ tham khảo và không tự động thay đổi dữ liệu vận hành."
        )
    if is_demo:
        return (
            "Diễn giải AI chưa được xác minh, dựa trên số liệu phân tích tổng hợp; "
            "chỉ mang tính hỗ trợ tham khảo và cần người quản lý đối chiếu trước khi quyết định."
        )
    return (
        "Diễn giải AI chưa được xác minh, dựa trên số liệu tổng hợp đã kiểm chứng; "
        "chỉ mang tính hỗ trợ tham khảo, cần người quản lý xem xét trước khi quyết định."
    )
