from __future__ import annotations

import json
import re
from typing import Iterable

from app.ai.providers.base import AiProvider
from app.ai.providers.gemini import GeminiProvider
from app.core.config import Settings
from app.modules.sales.parser import (
    ALLOWED_CANONICAL_FIELDS,
    CANONICAL_SALES_FIELD_SPECS,
    REQUIRED_SALES_COLUMNS,
    suggest_mapping_from_headers,
)
from app.modules.sales.schemas import SuggestMappingRequest, SuggestMappingResponse

_CTRL_RE = re.compile(r"[\x00-\x1f\x7f]")
_SYSTEM_INSTRUCTION = (
    "Bạn là trợ lý chuẩn hóa tên cột dữ liệu bán hàng. "
    "Nhiệm vụ duy nhất: ghép tên cột tiêu đề (header) vào danh sách trường chuẩn cho phép. "
    "KHÔNG suy đoán ngoài danh sách trường chuẩn, KHÔNG trả lời văn bản dài, chỉ trả về một JSON object duy nhất."
)


def _sanitize_header_list(raw_headers: Iterable[str]) -> list[str]:
    cleaned: list[str] = []
    seen_lower: set[str] = set()
    for raw in raw_headers:
        text = _CTRL_RE.sub("", str(raw)).strip()[:80]
        if not text:
            continue
        low = text.lower()
        if low in seen_lower:
            continue
        seen_lower.add(low)
        cleaned.append(text)
        if len(cleaned) >= 50:
            break
    return cleaned


def _extract_json_object(raw_text: str) -> dict[str, object] | None:
    stripped = (raw_text or "").strip()
    if not stripped:
        return None
    if stripped.startswith("```"):
        stripped = re.sub(r"^```(?:json)?\s*", "", stripped, flags=re.IGNORECASE)
        stripped = re.sub(r"\s*```$", "", stripped)
    start = stripped.find("{")
    end = stripped.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        parsed = json.loads(stripped[start : end + 1])
    except (ValueError, TypeError):
        return None
    return parsed if isinstance(parsed, dict) else None


def suggest_sales_column_mapping(
    payload: SuggestMappingRequest,
    *,
    settings: Settings,
    provider: AiProvider | None = None,
) -> SuggestMappingResponse:
    """Suggest column mappings from sanitized header strings ONLY, requiring explicit user confirmation."""
    headers = _sanitize_header_list(payload.headers)
    suggested, notes = suggest_mapping_from_headers(headers)

    remaining_headers = [h for h in headers if h not in suggested]
    used_targets = set(suggested.values())
    remaining_targets = [
        spec.field_name
        for spec in CANONICAL_SALES_FIELD_SPECS
        if spec.field_name not in used_targets
    ]

    ai_used = False
    provider_used = "rule_based_alias"
    active_provider = provider or GeminiProvider.from_settings(settings)

    if remaining_headers and remaining_targets:
        status = active_provider.get_status()
        if status.can_generate:
            allowed_desc = {
                spec.field_name: f"{spec.label} ({'bắt buộc' if spec.required else 'tùy chọn'})"
                for spec in CANONICAL_SALES_FIELD_SPECS
                if spec.field_name in remaining_targets
            }
            prompt_payload = {
                "file_format": payload.file_format,
                "unmapped_headers": remaining_headers,
                "available_canonical_fields": allowed_desc,
                "output_format": "JSON object mapping source_header -> canonical_field or null",
            }
            prompt_text = (
                "Hãy ghép các tên cột chưa ánh xạ sau vào danh sách trường chuẩn (không chứa dữ liệu dòng):\n"
                + json.dumps(prompt_payload, ensure_ascii=False)
            )
            try:
                raw_reply = active_provider.generate_insight(_SYSTEM_INSTRUCTION, prompt_text)
                parsed_json = _extract_json_object(raw_reply)
                if parsed_json:
                    header_lookup = {h.lower(): h for h in remaining_headers}
                    for raw_key, raw_val in parsed_json.items():
                        if not isinstance(raw_key, str) or not isinstance(raw_val, str):
                            continue
                        matched_header = header_lookup.get(_CTRL_RE.sub("", raw_key).strip().lower())
                        target_field = _CTRL_RE.sub("", raw_val).strip()
                        if (
                            matched_header
                            and target_field in ALLOWED_CANONICAL_FIELDS
                            and matched_header not in suggested
                            and target_field not in used_targets
                        ):
                            suggested[matched_header] = target_field
                            used_targets.add(target_field)
                            notes[matched_header] = "Gợi ý theo ngữ nghĩa tiêu đề cột (AI)"
                            ai_used = True
                    if ai_used:
                        provider_used = active_provider.provider_name
            except Exception:
                # Controlled fallback: never block CSV/XLSX import if AI provider fails or times out.
                ai_used = False
                provider_used = "rule_based_alias"

    missing_required = sorted(REQUIRED_SALES_COLUMNS - set(suggested.values()))
    if ai_used:
        msg = "Đã gợi ý ghép cột từ tiêu đề bằng từ điển + AI; vui lòng kiểm tra và xác nhận thủ công trước khi lưu."
    else:
        msg = "Đã gợi ý ghép cột từ từ điển tiêu đề chuẩn; vui lòng kiểm tra và xác nhận thủ công trước khi kiểm tra tệp."

    return SuggestMappingResponse(
        provider_used=provider_used,
        ai_assisted=ai_used,
        requires_confirmation=True,
        suggested_mapping=suggested,
        confidence_notes=notes,
        missing_required_fields=missing_required,
        message=msg,
    )
