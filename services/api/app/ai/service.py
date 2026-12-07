from __future__ import annotations

from app.ai.context_builder import (
    build_ai_context_from_report_preview,
    build_ai_context_with_json,
)
from app.ai.guardrails.validator import (
    build_ai_disclaimer,
    sanitize_question,
    validate_provider_answer,
)
from app.ai.prompts.retail_assistant import (
    RETAIL_ASSISTANT_SYSTEM_INSTRUCTION,
    build_retail_insight_prompt,
)
from app.ai.providers.base import AiProvider
from app.ai.rate_limiter import LocalAiRateLimiter
from app.ai.schemas import AiDecisionContextSummary, AiDecisionForecastSummary, AiInsightResponse, AiProviderStatus
from app.core.errors import (
    AiGenerationDisabledError,
    AiProviderNotConfiguredError,
    AiSdkMissingError,
)
from app.modules.analytics.reports_schemas import ReportPreviewResponse
from app.modules.analytics.schemas import BusinessAnalyticsResponse


class AiInsightService:
    """Service coordinating grounded context building, guardrails, rate limit, and AiProvider."""

    def __init__(
        self,
        provider: AiProvider,
        rate_limiter: LocalAiRateLimiter | None = None,
    ) -> None:
        self._provider = provider
        self._rate_limiter = rate_limiter or LocalAiRateLimiter()

    def get_status(self) -> AiProviderStatus:
        return self._provider.get_status()

    def _ensure_provider_ready(self) -> None:
        provider_status = self._provider.get_status()
        if provider_status.status == "NOT_CONFIGURED":
            raise AiProviderNotConfiguredError()
        if provider_status.status == "SDK_MISSING":
            raise AiSdkMissingError()
        if provider_status.status == "DISABLED" or not provider_status.can_generate:
            raise AiGenerationDisabledError()

    def generate_grounded_insight(
        self,
        question: str,
        analytics: BusinessAnalyticsResponse,
        *,
        decision_summary: AiDecisionContextSummary | None = None,
        forecast_summary: AiDecisionForecastSummary | None = None,
    ) -> AiInsightResponse:
        sanitized = sanitize_question(question)
        context, context_json = build_ai_context_with_json(
            analytics,
            decision_summary=decision_summary,
            forecast_summary=forecast_summary,
        )
        self._ensure_provider_ready()

        prompt = build_retail_insight_prompt(
            sanitized,
            context,
            serialized_context=context_json,
        )
        with self._rate_limiter.acquire():
            raw_answer = self._provider.generate_insight(
                RETAIL_ASSISTANT_SYSTEM_INSTRUCTION,
                prompt,
            )

        answer_text = validate_provider_answer(raw_answer)
        return AiInsightResponse(
            provider=self._provider.provider_name,
            model=self._provider.model_name,
            data_classification=context.data_classification,
            disclaimer=build_ai_disclaimer(
                context.is_demo,
                context.data_classification,
            ),
            answer_text=answer_text,
            grounded_metrics=context,
        )

    def generate_grounded_report_insight(
        self,
        question: str,
        report_preview: ReportPreviewResponse,
    ) -> AiInsightResponse:
        sanitized = sanitize_question(question)
        context, context_json = build_ai_context_from_report_preview(report_preview)
        self._ensure_provider_ready()

        prompt = build_retail_insight_prompt(
            sanitized,
            context,
            serialized_context=context_json,
        )
        with self._rate_limiter.acquire():
            raw_answer = self._provider.generate_insight(
                RETAIL_ASSISTANT_SYSTEM_INSTRUCTION,
                prompt,
            )

        answer_text = validate_provider_answer(raw_answer)
        return AiInsightResponse(
            provider=self._provider.provider_name,
            model=self._provider.model_name,
            data_classification=context.data_classification,
            disclaimer=build_ai_disclaimer(
                context.is_demo,
                context.data_classification,
            ),
            answer_text=answer_text,
            grounded_metrics=context,
        )
