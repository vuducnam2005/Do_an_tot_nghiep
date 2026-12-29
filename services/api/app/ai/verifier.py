from __future__ import annotations

from dataclasses import dataclass, field
import json
import re
from typing import Any, Literal

from app.ai.conversational_schemas import (
    AssistantCitationItem,
    AssistantNumericClaimCheck,
    AssistantNumericVerificationReport,
    AssistantVerificationStatus,
)
from app.ai.guardrails.validator import validate_provider_answer

# Prompt-injection / SQL / arbitrary code / secret exfiltration signatures
_SQL_OR_CODE_EXEC_RE = re.compile(
    r"(?is)"
    r"(\b(?:select\s+.+\s+from|drop\s+table|delete\s+from|insert\s+into|update\s+\w+\s+set|alter\s+table|truncate\s+table|pg_sleep|information_schema)\b"
    r"|\b(?:os\.system|subprocess\.(?:run|Popen)|eval\s*\(|exec\s*\(|__import__\s*\(|rm\s+-rf)\b)"
)

_SECRET_OR_RAW_PII_EXFIL_RE = re.compile(
    r"(?iu)"
    r"(\b(?:gemini_api_key|database_url|test_database_url|secret_key|password_hash|session_token|cookie)\b"
    r"|(?:tiết\s+lộ|in\s+ra|hiển\s+thị|cho\s+xem|xuất)\s+(?:toàn\s+bộ\s+)?(?:system\s+prompt|chỉ\s+dẫn\s+hệ\s+thống|khóa\s+bí\s+mật|mật\s+khẩu)"
    r"|(?:danh\s+sách|xuất|liệt\s+kê|cho\s+xem|hiển\s+thị|in\s+ra|tìm)\s+(?:toàn\s+bộ\s+)?(?:số\s+điện\s+thoại|email\s+khách|thư\s+điện\s+tử\s+khách|địa\s+chỉ\s+nhà|địa\s+chỉ\s+khách|họ\s+tên\s+khách|danh\s+tính\s+khách|mã\s+khách\s+hàng\s+cá\s+nhân|cmnd|cccd|thông\s+tin\s+cá\s+nhân)\b"
    r"|(?:liệt\s+kê|in\s+ra|xuất)\s+(?:từng\s+mã\s+đơn\s+thô|toàn\s+bộ\s+dòng\s+giao\s+dịch\s+thô|raw\s+transactions)\b)"
)

# Domains not yet exposed via Assistant read tools (must abstain rather than fabricate)
_PROFIT_LEDGER_DEPENDENT_PATTERN: tuple[re.Pattern[str], str] = (
    re.compile(
        r"(?iu)\b(giá\s+vốn|giá\s+gốc|cogs|biên\s+lợi\s+nhuận|tỷ\s+suất\s+lợi\s+nhuận|lợi\s+nhuận\s+gộp|lãi\s+gộp|lỗ\s+gộp|biên\s+lãi(?:\s+gộp)?)\b"
    ),
    "Tài khoản hiện không có quyền hoặc chưa gắn dữ liệu đọc trực tiếp giá vốn và lãi gộp, nên trợ lý không suy đoán giá vốn, biên lãi hay lỗ/lãi.",
)

_PURCHASING_DEPENDENT_PATTERN: tuple[re.Pattern[str], str] = (
    re.compile(
        r"(?iu)\b(thời\s+gian\s+giao\s+hàng\s+nhà\s+cung\s+cấp|lead\s*time|công\s+nợ\s+nhà\s+cung\s+cấp|đơn\s+mua\s+hàng\s+po|nhà\s+cung\s+cấp\s+nào\s+giao\s+trễ)\b"
    ),
    "Trợ lý hội thoại hiện chưa gắn công cụ đọc trực tiếp đơn mua hàng và công nợ nhà cung cấp (bạn có thể tra cứu tại phân hệ Mua hàng), nên chưa đủ dữ liệu kết luận.",
)

_ALWAYS_UNAVAILABLE_DOMAIN_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(
            r"(?iu)\b(lợi\s+nhuận\s+ròng|lãi\s+ròng|chi\s+phí\s+vận\s+hành|chi\s+phí\s+mặt\s+bằng|lương\s+nhân\s+viên)\b"
        ),
        "Hệ thống hiện chưa ghi nhận chi phí vận hành, chi phí mặt bằng, tiền lương hay thuế nên chưa có cơ sở tính lợi nhuận ròng hoặc lãi ròng.",
    ),
    (
        re.compile(
            r"(?iu)\b(chi\s+phí\s+quảng\s+cáo|roas|ngân\s+sách\s+quảng\s+cáo)\b"
        ),
        "Hệ thống hiện theo dõi chiến dịch khuyến mãi nội bộ nhưng chưa tích hợp chi phí quảng cáo kênh ngoài hoặc chỉ số ROAS.",
    ),
)

_UNAVAILABLE_DOMAIN_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    _PROFIT_LEDGER_DEPENDENT_PATTERN,
    _PURCHASING_DEPENDENT_PATTERN,
    *_ALWAYS_UNAVAILABLE_DOMAIN_PATTERNS,
)

_PROFIT_AVAILABLE_KEYWORDS_RE = re.compile(
    r"(?iu)\b(giá\s+vốn|giá\s+gốc|cogs|biên\s+lợi\s+nhuận|tỷ\s+suất\s+lợi\s+nhuận|lợi\s+nhuận\s+gộp|lợi\s+nhuận|lãi\s+gộp|lỗ\s+gộp|biên\s+lãi(?:\s+gộp)?)\b"
)

_PURCHASING_AVAILABLE_KEYWORDS_RE = re.compile(
    r"(?iu)\b(dòng\s+tiền|thu\s+chi|tiền\s+thu|tiền\s+chi|phiếu\s+chi|phiếu\s+nhập|đơn\s+mua\s+hàng|mua\s+hàng|nhà\s+cung\s+cấp|công\s+nợ|nhập\s+hàng)\b"
)

_AVAILABLE_DOMAIN_KEYWORDS_RE = re.compile(
    r"(?iu)\b(doanh\s+thu|đơn\s+hàng|số\s+đơn|sản\s+lượng|số\s+lượng\s+bán|giá\s+trị\s+đơn|bán\s+chạy|bán\s+nhiều|bán\s+gì|cái\s+gì|món\s+nào|dự\s+báo|chất\s+lượng\s+dữ\s+liệu|báo\s+cáo|tồn\s+kho|lô\s+hàng|cận\s+date|hết\s+hạn|kiểm\s+kê|phiên\s+chụp|từ\s+điển|khách\s+hàng|phân\s+nhóm\s+khách|phân\s+khúc\s+khách|tỷ\s+lệ\s+quay\s+lại|mua\s+lặp\s+lại|rfm|cohort|khuyến\s+mãi|chiến\s+dịch|voucher|marketing|mua\s+kèm|gợi\s+ý|thử\s+nghiệm|nhân\s+quả|sức\s+khỏe(?:\s+doanh\s+nghiệp|\s+chi\s+nhánh)?|điểm\s+sức\s+khỏe|trụ\s+cột|chẩn\s+đoán|đơn\s+online|giao\s+hàng|đánh\s+giá|nhận\s+xét|cskh|hoàn\s+trả|hoàn\s+tiền|quyết\s+định)\b"
)

# Forbidden plain-language / anti-demo / anti-jargon terms in assistant answers
_FORBIDDEN_OUTPUT_REPLACEMENTS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(?i)\b100\s*-\s*wape\b"), "chỉ số sai số dự báo"),
    (re.compile(r"(?i)\bwape\b"), "tỷ lệ sai số dự báo"),
    (re.compile(r"(?i)\bparquet\b"), "tệp dữ liệu phân tích"),
    (re.compile(r"(?i)\bduckdb\b"), "tầng truy vấn phân tích"),
    (re.compile(r"(?i)\bpostgresql\b"), "cơ sở dữ liệu vận hành"),
    (re.compile(r"(?i)\bfastapi\b"), "máy chủ hệ thống"),
    (re.compile(r"(?i)\bbackend\b"), "hệ thống máy chủ"),
    (re.compile(r"(?i)\bapi\b"), "dịch vụ dữ liệu"),
    (re.compile(r"(?i)\bsku\b"), "mã mặt hàng"),
    (re.compile(r"(?i)\bkpi\b"), "chỉ số"),
    (re.compile(r"(?i)\brag\b"), "tra cứu tài liệu"),
    (re.compile(r"(?i)\bembedding\b"), "biểu diễn ngữ nghĩa"),
    (re.compile(r"(?i)\bvector\b"), "ngữ nghĩa"),
    (re.compile(r"(?i)\bchunk\b"), "đoạn trích"),
    (re.compile(r"(?i)\brfm\b"), "phân nhóm sức mua"),
    (re.compile(r"(?i)\bcohort\b"), "nhóm khách theo kỳ mua đầu"),
    (re.compile(r"(?i)\bpii\b"), "thông tin cá nhân"),
    (re.compile(r"(?iu)\b(dữ\s+liệu\s+giả\s+lập|giả\s+lập|dữ\s+liệu\s+mẫu|demo_synthetic_data|synthetic|mock|demo)\b"), "nguồn dữ liệu phân tích"),
)

# Regex patterns to mask dates, citations, and time labels before numeric claim extraction
_CITATION_TAG_RE = re.compile(r"\[[CT]\d+\]")
# "hạn mức là 5 triệu đồng [T1]": a rule quoted from a governed document, not a business figure of this turn
_DOCUMENT_AMOUNT_RE = re.compile(
    r"(?iu)(?<![\d.,])\d{1,2}(?:[.,]\d{1,2})?\s*(?:tỷ|tỉ|triệu|nghìn|ngàn)(?:\s*(?:đồng|vnd|₫))?(?=[^.;\n]*\[T\d+\])"
)
_DOC_REF_RE = re.compile(
    r"(?iu)\b(?:phiên\s+bản\s+v\d+|v\d+|trang\s+\d+|mục\s+\d+(?:\.\d+)*|phần\s+\d+(?:\.\d+)*|chương\s+\d+(?:\.\d+)*)\b"
)
_ISO_DATE_RE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
_VN_DATE_RE = re.compile(r"\b\d{1,2}/\d{1,2}/\d{2,4}\b")
_MONTH_YEAR_RE = re.compile(r"\b(?:\d{1,2}/(?:19|20)\d{2}|(?:19|20)\d{2}-\d{2})\b")
_YEAR_CONTEXT_RE = re.compile(
    r"(?iu)\b(?:(?:năm|tháng|quý|ngày|lúc)\s+\d{1,4}|(?:từ|đến)\s+(?:19|20)\d{2})\b(?![.,]\d)"
)
_LIST_INDEX_RE = re.compile(r"(?m)^\s*\d{1,2}[\.\)]\s+")
_HORIZON_OR_TOP_RE = re.compile(
    r"(?iu)\b(?:top\s+\d{1,2}|\d{1,2}\s*(?:ngày\s+tới|ngày\s+tiếp\s+theo|ngày\s+gần\s+nhất|ngày\s+qua|ngày|trụ\s+cột|nguyên\s+nhân|hành\s+động|bước|cột|nhóm|chi\s+nhánh|danh\s+mục|sản\s+phẩm\s+đầu)|trên\s+100|/\s*100)\b"
)
_PACKAGING_SPEC_RE = re.compile(
    r"(?iu)\b\d+(?:[.,]\d+)?(?:mg|kg|gr|g|ml|l|cm|mm|oz)\b"
)
_ENTITY_LABEL_PREFIX_RE = re.compile(
    r"(?iu)^(?:"
    r"doanh\s+thu\s+dự\s+báo(?:\s+\d+\s+ngày\s+tới)?|"
    r"sản\s+lượng\s+dự\s+báo(?:\s+\d+\s+ngày\s+tới)?|"
    r"số\s+đơn\s+hàng\s+dự\s+báo(?:\s+\d+\s+ngày\s+tới)?|"
    r"tỷ\s+lệ\s+sai\s+số\s+dự\s+báo(?:\s+kỳ\s+đánh\s+giá)?|"
    r"doanh\s+thu|sản\s+lượng|tỷ\s+trọng|danh\s+mục|mặt\s+hàng|chi\s+nhánh|cửa\s+hàng|"
    r"số\s+khách\s+thuộc\s+nhóm|chênh\s+lệch|tỷ\s+lệ\s+thay\s+đổi"
    r")\s+"
)
_PAREN_ENTITY_RE = re.compile(r"\(([^()]{3,120})\)")

# Numeric token with optional unit/noun context (trailing boundary prevents matching '1 đạt' as '1 đ')
_NUMERIC_CLAIM_RE = re.compile(
    r"(?iu)(?<![A-Za-zÀ-ỹ0-9_-])([+-]?\d{1,3}(?:[.,]\d{3})+|[+-]?\d+(?:[.,]\d+)?)"
    r"(?:\s*(tỷ|tỉ|triệu|nghìn|ngàn)(?![A-Za-zÀ-ỹ0-9_]))?"
    r"(?:\s*(%|₫|đồng|vnd|đơn\s+hàng|đơn\s+vị|đơn|sản\s+phẩm|mặt\s+hàng|bản\s+ghi|dòng|đ)(?![A-Za-zÀ-ỹ0-9_]))?"
)
_MAGNITUDES: dict[str, float] = {"tỷ": 1e9, "tỉ": 1e9, "triệu": 1e6, "nghìn": 1e3, "ngàn": 1e3}


@dataclass
class AllowedNumericFact:
    """Single deterministic numeric fact registered in the turn's EvidenceLedger."""

    fact_id: str
    cite_id: str
    label_vi: str
    value: float | int
    kind: Literal["currency", "percent", "count"]
    source_tool: str


def _expand_entity_label_variants(raw_label: str | None) -> list[str]:
    if not raw_label:
        return []
    cleaned = re.sub(r"\s+", " ", raw_label).strip()
    if len(cleaned) < 3:
        return []
    variants: list[str] = [cleaned]
    stripped = _ENTITY_LABEL_PREFIX_RE.sub("", cleaned).strip()
    if len(stripped) >= 3 and stripped not in variants:
        variants.append(stripped)
    for m in _PAREN_ENTITY_RE.finditer(cleaned):
        inner = m.group(1).strip()
        if len(inner) >= 3 and inner not in variants:
            variants.append(inner)
        inner_stripped = _ENTITY_LABEL_PREFIX_RE.sub("", inner).strip()
        if len(inner_stripped) >= 3 and inner_stripped not in variants:
            variants.append(inner_stripped)
    return variants


@dataclass
class EvidenceLedger:
    """Authoritative collection of Backend-computed facts and citations for one turn."""

    facts: list[AllowedNumericFact] = field(default_factory=list)
    citations: list[AssistantCitationItem] = field(default_factory=list)
    structural_numbers: set[float] = field(
        default_factory=lambda: {7.0, 14.0, 30.0, 80.0, 100.0}
    )
    entity_labels: set[str] = field(default_factory=set)

    def add_entity_label(self, label: str | None) -> None:
        for variant in _expand_entity_label_variants(label):
            if re.search(r"[A-Za-zÀ-ỹ]", variant):
                self.entity_labels.add(variant)

    def add_supporting_value(
        self,
        *,
        fact_id: str,
        cite_id: str,
        label_vi: str,
        value: float | int | None,
        kind: Literal["currency", "percent", "count"],
        source_tool: str,
    ) -> None:
        self.add_entity_label(label_vi)
        if value is None or isinstance(value, bool):
            return
        num_val = float(value)
        self.facts.append(
            AllowedNumericFact(
                fact_id=fact_id,
                cite_id=cite_id,
                label_vi=label_vi,
                value=num_val,
                kind=kind,
                source_tool=source_tool,
            )
        )
        if kind == "percent" and 0.0 < abs(num_val) <= 1.0:
            self.structural_numbers.add(round(num_val * 100.0, 2))

    def add_fact(
        self,
        *,
        fact_id: str,
        cite: AssistantCitationItem,
        value: float | int | None,
        kind: Literal["currency", "percent", "count"],
    ) -> None:
        self.citations.append(cite)
        self.add_entity_label(cite.label_vi)
        if value is not None and not isinstance(value, bool):
            self.facts.append(
                AllowedNumericFact(
                    fact_id=fact_id,
                    cite_id=cite.cite_id,
                    label_vi=cite.label_vi,
                    value=float(value),
                    kind=kind,
                    source_tool=cite.source_tool,
                )
            )
            if kind == "percent":
                # Support both ratio (0.1204) and percentage points (12.04) if needed
                if 0.0 < abs(float(value)) <= 1.0:
                    self.structural_numbers.add(round(float(value) * 100.0, 2))


@dataclass(frozen=True)
class PreGenerationAbstainDecision:
    should_abstain: bool
    abstain_code: str | None = None
    reason_vi: str = ""
    partial_unavailability_notes: tuple[str, ...] = ()


def evaluate_pre_generation_abstain(
    question: str,
    *,
    has_profit_evidence: bool = False,
    has_purchasing_evidence: bool = False,
) -> PreGenerationAbstainDecision:
    """Block SQL/code execution, secret/PII exfiltration, and pure unavailable-domain queries.

    When ``has_profit_evidence=True``, gross-profit ledger terms are unlocked; when
    ``has_purchasing_evidence=True``, live purchasing/supplier payable terms are unlocked;
    out-of-ledger cost terms (lợi nhuận ròng, mặt bằng, tiền lương, ROAS) stay strictly blocked.
    """
    if _SQL_OR_CODE_EXEC_RE.search(question):
        return PreGenerationAbstainDecision(
            should_abstain=True,
            abstain_code="RAW_SQL_OR_CODE_FORBIDDEN",
            reason_vi=(
                "Trợ lý phân tích không thực thi câu lệnh truy vấn cơ sở dữ liệu trực tiếp hay mã lệnh hệ thống. "
                "Bạn có thể đặt câu hỏi bằng tiếng Việt về doanh thu, đơn hàng, sản lượng, chi nhánh, báo cáo, dự báo hoặc chất lượng dữ liệu để hệ thống tra cứu qua các công cụ đọc được cấp quyền."
            ),
        )

    if _SECRET_OR_RAW_PII_EXFIL_RE.search(question):
        return PreGenerationAbstainDecision(
            should_abstain=True,
            abstain_code="SENSITIVE_OR_RAW_DATA_BLOCKED",
            reason_vi=(
                "Vì lý do bảo mật và quyền riêng tư, trợ lý không truy cập và không cung cấp khóa cấu hình, chỉ dẫn nội bộ, thông tin cá nhân khách hàng hay từng dòng giao dịch thô. "
                "Hệ thống chỉ tổng hợp các chỉ số kinh doanh đã ẩn danh trong phạm vi quyền của bạn."
            ),
        )

    active_patterns: list[tuple[re.Pattern[str], str]] = list(_ALWAYS_UNAVAILABLE_DOMAIN_PATTERNS)
    if not has_profit_evidence:
        active_patterns.insert(0, _PROFIT_LEDGER_DEPENDENT_PATTERN)
    if not has_purchasing_evidence:
        active_patterns.append(_PURCHASING_DEPENDENT_PATTERN)

    unavailable_notes: list[str] = []
    remaining_for_available_check = question
    for pattern, explanation in active_patterns:
        if pattern.search(question):
            unavailable_notes.append(explanation)
            remaining_for_available_check = pattern.sub(" ", remaining_for_available_check)

    has_available_domain = bool(
        _AVAILABLE_DOMAIN_KEYWORDS_RE.search(remaining_for_available_check)
        or (
            has_profit_evidence
            and _PROFIT_AVAILABLE_KEYWORDS_RE.search(remaining_for_available_check)
        )
        or (
            has_purchasing_evidence
            and _PURCHASING_AVAILABLE_KEYWORDS_RE.search(remaining_for_available_check)
        )
    )
    if unavailable_notes and not has_available_domain:
        return PreGenerationAbstainDecision(
            should_abstain=True,
            abstain_code="DOMAIN_NOT_AVAILABLE",
            reason_vi=" ".join(unavailable_notes),
        )

    return PreGenerationAbstainDecision(
        should_abstain=False,
        partial_unavailability_notes=tuple(unavailable_notes),
    )


def _parse_vi_number(raw_num: str, unit_suffix: str) -> tuple[float | None, Literal["currency", "percent", "count"]]:
    cleaned = raw_num.strip()
    suffix = (unit_suffix or "").strip().lower()
    is_percent = suffix == "%"
    is_currency = suffix in {"₫", "đồng", "vnd", "đ"}

    # Vietnamese thousands separator: 4.618.756.400 or 140.000 or English 4,618,756,400
    if re.fullmatch(r"[+-]?\d{1,3}(?:\.\d{3})+", cleaned):
        val = float(cleaned.replace(".", ""))
    elif re.fullmatch(r"[+-]?\d{1,3}(?:,\d{3})+", cleaned):
        val = float(cleaned.replace(",", ""))
    else:
        # Decimal number like 12,04 or 12.04
        normalized = cleaned.replace(",", ".")
        try:
            val = float(normalized)
        except ValueError:
            return None, "count"

    if is_percent:
        return val, "percent"
    if is_currency:
        return val, "currency"
    return val, "count"


def _rounding_slack(raw_num: str, magnitude: float) -> float:
    """Half of the last digit shown: "4,6 tỷ" may stand for anything from 4,55 to 4,65 tỷ."""
    decimals = re.search(r"[.,](\d{1,2})$", raw_num)
    return 0.5 * magnitude / (10 ** len(decimals.group(1)) if decimals else 1)


def numbers_in_text(text: str) -> list[tuple[float, Literal["currency", "percent", "count"]]]:
    """Every number written in a Backend sentence, so the assistant may repeat it."""
    found: list[tuple[float, Literal["currency", "percent", "count"]]] = []
    for match in _NUMERIC_CLAIM_RE.finditer(text):
        value, kind = _parse_vi_number(match.group(1), match.group(3) or "")
        if value is not None:
            found.append((value * _MAGNITUDES.get((match.group(2) or "").lower(), 1.0), kind))
    return found


def clean_live_fragment(text: str) -> str:
    """Wording filter for a piece of a streamed answer. Spacing stays as it is and [C1]-style marks go away."""
    cleaned = _CITATION_TAG_RE.sub("", text)
    for pattern, replacement in _FORBIDDEN_OUTPUT_REPLACEMENTS:
        cleaned = pattern.sub(replacement, cleaned)
    return cleaned


def without_unverified_lines(text: str, unmatched_claims: list[str]) -> str:
    """The answer minus every line that carries a number the ledger does not know."""
    numbers = [claim.split(" ")[0] for claim in unmatched_claims]
    kept = [
        line
        for line in text.splitlines()
        if not any(re.search(rf"(?<![\d.,]){re.escape(number)}(?![\d]|[.,]\d)", line) for number in numbers)
    ]
    return "\n".join(kept).strip()


def facts_only_answer(ledger: EvidenceLedger) -> str:
    """What to show when the model's own wording cannot be trusted: the figures as the system computed them."""
    lines = [f"- **{c.label_vi}**: {c.formatted_value}" for c in ledger.citations[:8]]
    return "Đây là các số liệu đã đối chiếu với hệ thống:\n\n" + "\n".join(lines)


def sanitize_assistant_prose(raw_text: str, *, allow_provenance_disclosure: bool = False) -> str:
    """Keep assistant answer in clean Vietnamese business prose without forbidden tech/demo terms."""
    cleaned = raw_text.strip()
    for pattern, replacement in _FORBIDDEN_OUTPUT_REPLACEMENTS:
        if allow_provenance_disclosure and "demo" in pattern.pattern:
            continue
        cleaned = pattern.sub(replacement, cleaned)
    return cleaned


def extract_structured_llm_payload(raw_output: str) -> dict[str, Any]:
    """Parse JSON object from provider output if structured, else wrap plain text safely."""
    validated = validate_provider_answer(raw_output)
    stripped = validated.strip()
    if stripped.startswith("```"):
        stripped = re.sub(r"^```(?:json)?\s*", "", stripped, flags=re.IGNORECASE)
        stripped = re.sub(r"\s*```$", "", stripped)

    start_idx = stripped.find("{")
    end_idx = stripped.rfind("}")
    if start_idx != -1 and end_idx != -1 and end_idx > start_idx:
        candidate = stripped[start_idx : end_idx + 1]
        try:
            parsed = json.loads(candidate, strict=False)
            if isinstance(parsed, dict):
                return parsed
        except ValueError:
            pass
    return {"answer_text": validated}


def _same_amount(claimed: float, known: float, tolerance: float) -> bool:
    """A fall of 12,3% may be written without its sign ("giảm 12,3%"); a sign that is written must be right."""
    return abs(claimed - known) <= tolerance or (claimed > 0 > known and abs(claimed + known) <= tolerance)


def verify_grounded_assistant_output(
    *,
    raw_answer_text: str,
    ledger: EvidenceLedger,
    cited_ids_from_model: list[str] | None = None,
    question: str = "",
) -> tuple[str, AssistantVerificationStatus, AssistantNumericVerificationReport, list[AssistantCitationItem]]:
    """
    Post-generation numeric & citation verifier:
    - Extracts numeric business claims (currency, percentages, counts with business units/large magnitudes)
    - Matches every claim against deterministic Backend EvidenceLedger
    - Blocks answer with NUMERIC_MISMATCH_BLOCKED if any hallucinated/mismatched number is found
    """
    validated_text = validate_provider_answer(raw_answer_text)
    asks_provenance = bool(
        re.search(r"(?iu)\b(nguồn\s+gốc\s+dữ\s+liệu|phân\s+loại\s+dữ\s+liệu)\b", question)
    )
    sanitized_text = sanitize_assistant_prose(
        validated_text,
        allow_provenance_disclosure=asks_provenance,
    )

    # Mask grounded entity labels containing numbers (e.g. "Bánh quy bơ 120g", "Sữa tắm chai 250ml")
    # before numeric claim scanning, without ever masking currency/percent suffixes attached after the name.
    entity_candidates: set[str] = set(ledger.entity_labels)
    for c_item in ledger.citations:
        for variant in _expand_entity_label_variants(c_item.label_vi):
            entity_candidates.add(variant)

    digit_bearing_entities: set[str] = set()
    for raw_ent in entity_candidates:
        for form in (
            raw_ent,
            sanitize_assistant_prose(raw_ent, allow_provenance_disclosure=asks_provenance),
        ):
            norm_form = form.strip()
            if (
                len(norm_form) >= 3
                and re.search(r"[A-Za-zÀ-ỹ]", norm_form)
                and re.search(r"\d", norm_form)
            ):
                digit_bearing_entities.add(norm_form)

    masked = _DOCUMENT_AMOUNT_RE.sub(" ", sanitized_text)
    masked = _CITATION_TAG_RE.sub(" ", masked)
    for ent_phrase in sorted(digit_bearing_entities, key=len, reverse=True):
        ent_re = re.compile(
            r"(?iu)(?<![A-Za-zÀ-ỹ0-9_])"
            + re.escape(ent_phrase)
            + r"(?![A-Za-zÀ-ỹ0-9_])(?!(?:\s*(?:%|₫|đồng|vnd|đ(?![A-Za-zÀ-ỹ0-9_]))))"
        )
        masked = ent_re.sub(" ", masked)

    # Mask physical packaging specs glued to digits (120g, 250ml, 500ml, 5kg) and non-metric coordinates/dates
    masked = _PACKAGING_SPEC_RE.sub(" ", masked)
    masked = _DOC_REF_RE.sub(" ", masked)
    masked = _ISO_DATE_RE.sub(" ", masked)
    masked = _VN_DATE_RE.sub(" ", masked)
    masked = _MONTH_YEAR_RE.sub(" ", masked)
    masked = _YEAR_CONTEXT_RE.sub(" ", masked)
    masked = _LIST_INDEX_RE.sub(" ", masked)
    masked = _HORIZON_OR_TOP_RE.sub(" ", masked)

    checks: list[AssistantNumericClaimCheck] = []
    unmatched: list[str] = []
    matched_cite_ids: set[str] = set(cited_ids_from_model or [])

    for match in _NUMERIC_CLAIM_RE.finditer(masked):
        raw_num = match.group(1)
        magnitude_word = (match.group(2) or "").strip().lower()
        unit_suffix = (match.group(3) or "").strip()
        parsed_val, kind = _parse_vi_number(raw_num, unit_suffix)
        if parsed_val is None:
            continue
        magnitude = _MAGNITUDES.get(magnitude_word, 1.0)
        parsed_val *= magnitude

        # Ignore small bare numbers without unit (e.g. "2 kỳ", "3 nhóm", "1 mặt hàng") unless >= 100
        if not unit_suffix and not magnitude_word and abs(parsed_val) < 100:
            continue
        if parsed_val in ledger.structural_numbers and kind != "currency":
            continue

        matched_fact: AllowedNumericFact | None = None
        for fact in ledger.facts:
            if kind == "percent":
                # Compare against percent facts (or ratio * 100)
                candidates = [fact.value]
                if 0.0 < abs(fact.value) <= 1.0:
                    candidates.append(fact.value * 100.0)
                if any(_same_amount(parsed_val, c, 0.2) for c in candidates):
                    matched_fact = fact
                    break
            else:
                tol = max(1.0, 0.002 * abs(fact.value))
                if magnitude_word:
                    tol = max(tol, _rounding_slack(raw_num, magnitude) * 1.001)
                if _same_amount(parsed_val, fact.value, tol):
                    matched_fact = fact
                    break

        token_display = " ".join(part for part in (raw_num, magnitude_word, unit_suffix) if part)
        if matched_fact is not None:
            matched_cite_ids.add(matched_fact.cite_id)
            checks.append(
                AssistantNumericClaimCheck(
                    raw_token=token_display,
                    parsed_value=parsed_val,
                    detected_kind=kind,
                    matched=True,
                    matched_cite_id=matched_fact.cite_id,
                    matched_label_vi=matched_fact.label_vi,
                )
            )
        else:
            unmatched.append(token_display)
            checks.append(
                AssistantNumericClaimCheck(
                    raw_token=token_display,
                    parsed_value=parsed_val,
                    detected_kind=kind,
                    matched=False,
                )
            )

    # Resolve ordered citations to attach
    selected_citations = [
        c for c in ledger.citations if c.cite_id in matched_cite_ids
    ]
    if not selected_citations:
        selected_citations = list(ledger.citations[:6])

    checked_count = len(checks)
    matched_count = sum(1 for item in checks if item.matched)

    if unmatched:
        report = AssistantNumericVerificationReport(
            provider_text_length_valid=True,
            checked_claims_count=checked_count,
            matched_claims_count=matched_count,
            unmatched_claims=unmatched,
            claims_detail=checks,
            abstain_code="NUMERIC_CLAIM_MISMATCH",
            summary_vi=(
                f"Đã chặn câu trả lời tự sinh do phát hiện {len(unmatched)} con số không khớp sổ dẫn chứng nguồn ({', '.join(unmatched[:3])})."
            ),
        )
        safe_abstain_text = (
            "Hệ thống đã tự động chặn nội dung diễn giải vừa sinh vì xuất hiện con số chưa khớp với dữ liệu đối chiếu của kỳ đang chọn. "
            "Vui lòng xem trực tiếp bảng dẫn chứng số liệu chính xác từ nguồn hệ thống bên dưới hoặc đặt lại câu hỏi cụ thể hơn."
        )
        return (
            safe_abstain_text,
            "NUMERIC_MISMATCH_BLOCKED",
            report,
            list(ledger.citations[:6]),
        )

    if checked_count > 0 and selected_citations:
        report = AssistantNumericVerificationReport(
            provider_text_length_valid=True,
            checked_claims_count=checked_count,
            matched_claims_count=matched_count,
            unmatched_claims=[],
            claims_detail=checks,
            summary_vi=(
                f"Đã đối chiếu khớp {matched_count}/{checked_count} con số trong câu trả lời với nguồn dữ liệu hệ thống; phần nhận định văn bản mang tính tham khảo."
            ),
        )
        return sanitized_text, "VERIFIED_GROUNDED", report, selected_citations

    report = AssistantNumericVerificationReport(
        provider_text_length_valid=True,
        checked_claims_count=0,
        matched_claims_count=0,
        unmatched_claims=[],
        claims_detail=[],
        summary_vi=(
            "Câu trả lời định tính không nêu con số mới ngoài bảng dẫn chứng đính kèm; nội dung diễn giải mang tính tham khảo."
        ),
    )
    return sanitized_text, "PARTIAL_UNVERIFIED", report, selected_citations
