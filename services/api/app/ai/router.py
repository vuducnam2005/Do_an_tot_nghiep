from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Response, status
from fastapi.responses import StreamingResponse

from app.ai.agent_schemas import (
    AgentActionDecisionResponse,
    AgentRunDetailResponse,
    AgentWorkspaceResponse,
    CancelAgentRunRequest,
    CreateAgentRunRequest,
    DecideAgentActionRequest,
)
from app.ai.agent_service import (
    approve_agent_action_proposal,
    cancel_agent_run,
    execute_agent_workflow_run,
    get_agent_run_detail,
    get_agent_workspace,
    reject_agent_action_proposal,
)
from app.ai.context_builder import build_ai_decision_context
from app.ai.conversational_schemas import (
    AssistantChatTurnRequest,
    AssistantChatTurnResponse,
    AssistantConversationDetailResponse,
    AssistantConversationListResponse,
    AssistantConversationSummaryItem,
    AssistantRetentionPolicyPublic,
    AssistantToolCatalogResponse,
    CreateAssistantConversationRequest,
    UpdateAssistantRetentionPolicyRequest,
)
from app.ai.conversational_service import (
    create_user_conversation,
    delete_user_conversation,
    execute_assistant_chat_turn,
    get_retention_policy,
    get_tool_catalog,
    get_user_conversation_detail,
    list_user_conversations,
    update_retention_policy,
)
from app.ai.live_stream import stream_assistant_turn
from app.ai.eval_suite import (
    execute_ai_eval_run,
    get_ai_eval_run_detail,
    review_ai_eval_case,
)
from app.ai.llmops_schemas import (
    ActivatePromptVersionRequest,
    AiEvalRunDetailResponse,
    AiGovernancePolicyPublic,
    AiLlmopsWorkspaceResponse,
    AiMessageFeedbackItem,
    AiModelPricingRateItem,
    AiOperationalSummaryResponse,
    AiPromptVersionItem,
    CreateModelPricingRateRequest,
    CreatePromptVersionRequest,
    PurgeAiCacheResponse,
    ReviewAiEvalCaseRequest,
    ReviewMessageFeedbackRequest,
    SubmitMessageFeedbackRequest,
    TriggerAiEvalRunRequest,
    UpdateAiGovernancePolicyRequest,
)
from app.ai.llmops_service import (
    activate_prompt_version,
    create_model_pricing_rate,
    create_prompt_version,
    get_ai_operational_summary,
    get_llmops_workspace,
    purge_ai_response_cache,
    review_message_feedback,
    submit_message_feedback,
    update_ai_governance_policy,
)
from app.ai.providers.base import AiProvider
from app.ai.providers.gemini import GeminiProvider
from app.ai.rate_limiter import LocalAiRateLimiter, get_ai_chat_rate_limiter, get_ai_rate_limiter
from app.ai.report_trend_schemas import (
    ReportTrendAiRequest,
    ReportTrendAiResponse,
)
from app.ai.report_trend_service import execute_report_trend_analysis
from app.ai.schemas import (
    AiDecisionContextSummary,
    AiDecisionForecastSummary,
    AiInsightRequest,
    AiInsightResponse,
    AiProviderStatus,
)
from app.ai.service import AiInsightService
from app.core.config import Settings, get_settings
from app.core.errors import LocationAccessDeniedError
from app.db.session import session_scope
from app.modules.analytics.reports_service import (
    build_report_preview,
    ensure_user_can_access_report,
)
from app.modules.analytics.repository import (
    repository_has_direct_location_ids,
    resolve_analytics_repository,
)
from app.modules.auth.dependencies import require_permission
from app.modules.auth.schemas import AuthUserPublic
from app.modules.organization.access import (
    assert_location_id_permitted,
    resolve_sales_channels_for_scope,
    resolve_user_location_scope,
)
from app.modules.recommendations.repository import (
    InventoryDecisionContext,
    load_inventory_decision_context,
)
from app.modules.recommendations.service import (
    build_forecast_context_summary,
    build_recommendations_overview,
)
from app.modules.sales.profiles import resolve_sales_source_profile

ai_router = APIRouter(
    prefix="/api/v1/ai",
    tags=["AI Insights & Conversational BI"],
    dependencies=[Depends(require_permission("assistant:use"))],
)


def get_ai_provider(
    settings: Annotated[Settings, Depends(get_settings)],
) -> AiProvider:
    """Resolve the active AI provider from Backend settings."""
    return GeminiProvider.from_settings(settings)


@ai_router.get(
    "/status",
    response_model=AiProviderStatus,
    summary="Kiểm tra trạng thái cấu hình Gemini AI (Read-only)",
)
def get_ai_provider_status(
    provider: Annotated[AiProvider, Depends(get_ai_provider)],
) -> AiProviderStatus:
    """Report local readiness flags for Gemini AI without pinging Google or exposing secrets."""
    return provider.get_status()


@ai_router.get(
    "/operational-summary",
    response_model=AiOperationalSummaryResponse,
    summary="Tóm tắt sẵn sàng thực tế 24h, phiên bản bộ chỉ dẫn và hạn mức ngày (Read-only, 0 LLM call)",
)
def read_ai_operational_summary(
    current_user: Annotated[AuthUserPublic, Depends(require_permission("assistant:use"))],
    settings: Annotated[Settings, Depends(get_settings)],
    provider: Annotated[AiProvider, Depends(get_ai_provider)],
) -> AiOperationalSummaryResponse:
    return get_ai_operational_summary(settings, current_user, provider)


@ai_router.post(
    "/messages/{message_id}/feedback",
    response_model=AiMessageFeedbackItem,
    summary="Gửi phản hồi chất lượng câu trả lời thuộc cuộc trò chuyện của chủ sở hữu",
)
def post_assistant_message_feedback(
    message_id: str,
    payload: SubmitMessageFeedbackRequest,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("assistant:use"))],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AiMessageFeedbackItem:
    return submit_message_feedback(settings, current_user, message_id, payload)


@ai_router.get(
    "/llmops/workspace",
    response_model=AiLlmopsWorkspaceResponse,
    summary="Không gian vận hành phiên bản bộ chỉ dẫn, chi phí, hạn mức, bộ nhớ đệm & kiểm định AI",
)
def read_ai_llmops_workspace(
    current_user: Annotated[
        AuthUserPublic, Depends(require_permission("assistant:manage"))
    ],
    settings: Annotated[Settings, Depends(get_settings)],
    provider: Annotated[AiProvider, Depends(get_ai_provider)],
) -> AiLlmopsWorkspaceResponse:
    return get_llmops_workspace(settings, current_user, provider)


@ai_router.post(
    "/llmops/prompts",
    response_model=AiPromptVersionItem,
    status_code=status.HTTP_201_CREATED,
    summary="Tạo phiên bản bộ chỉ dẫn mới có kiểm soát quyền",
)
def post_ai_prompt_version(
    payload: CreatePromptVersionRequest,
    current_user: Annotated[
        AuthUserPublic, Depends(require_permission("assistant:manage"))
    ],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AiPromptVersionItem:
    return create_prompt_version(settings, current_user, payload)


@ai_router.post(
    "/llmops/prompts/{version_id}/activate",
    response_model=AiPromptVersionItem,
    summary="Kích hoạt hoặc khôi phục phiên bản bộ chỉ dẫn",
)
def post_activate_ai_prompt_version(
    version_id: str,
    payload: ActivatePromptVersionRequest,
    current_user: Annotated[
        AuthUserPublic, Depends(require_permission("assistant:manage"))
    ],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AiPromptVersionItem:
    return activate_prompt_version(settings, current_user, version_id, payload)


@ai_router.post(
    "/llmops/pricing",
    response_model=AiModelPricingRateItem,
    status_code=status.HTTP_201_CREATED,
    summary="Thêm biểu giá dịch vụ theo ngày hiệu lực",
)
def post_ai_model_pricing_rate(
    payload: CreateModelPricingRateRequest,
    current_user: Annotated[
        AuthUserPublic, Depends(require_permission("assistant:manage"))
    ],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AiModelPricingRateItem:
    return create_model_pricing_rate(settings, current_user, payload)


@ai_router.put(
    "/llmops/policy",
    response_model=AiGovernancePolicyPublic,
    summary="Cập nhật chính sách hạn mức, ngân sách ngày và bộ nhớ đệm",
)
def put_ai_governance_policy(
    payload: UpdateAiGovernancePolicyRequest,
    current_user: Annotated[
        AuthUserPublic, Depends(require_permission("assistant:manage"))
    ],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AiGovernancePolicyPublic:
    return update_ai_governance_policy(settings, current_user, payload)


@ai_router.post(
    "/llmops/cache/purge",
    response_model=PurgeAiCacheResponse,
    summary="Làm sạch bộ nhớ đệm phản hồi của trợ lý phân tích",
)
def post_purge_ai_cache(
    current_user: Annotated[
        AuthUserPublic, Depends(require_permission("assistant:manage"))
    ],
    settings: Annotated[Settings, Depends(get_settings)],
) -> PurgeAiCacheResponse:
    return purge_ai_response_cache(settings, current_user)


@ai_router.post(
    "/llmops/feedback/{feedback_id}/review",
    response_model=AiMessageFeedbackItem,
    summary="Cập nhật trạng thái xử lý phản hồi chất lượng từ người dùng",
)
def post_review_ai_feedback(
    feedback_id: str,
    payload: ReviewMessageFeedbackRequest,
    current_user: Annotated[
        AuthUserPublic, Depends(require_permission("assistant:manage"))
    ],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AiMessageFeedbackItem:
    return review_message_feedback(settings, current_user, feedback_id, payload)


@ai_router.post(
    "/llmops/eval-runs",
    response_model=AiEvalRunDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Thực thi bộ tình huống kiểm định tiếng Việt theo thang 4 tiêu chí",
)
def post_trigger_ai_eval_run(
    payload: TriggerAiEvalRunRequest,
    current_user: Annotated[
        AuthUserPublic, Depends(require_permission("assistant:manage"))
    ],
    settings: Annotated[Settings, Depends(get_settings)],
    provider: Annotated[AiProvider, Depends(get_ai_provider)],
    rate_limiter: Annotated[LocalAiRateLimiter, Depends(get_ai_rate_limiter)],
) -> AiEvalRunDetailResponse:
    return execute_ai_eval_run(
        settings=settings,
        current_user=current_user,
        provider=provider,
        rate_limiter=rate_limiter,
        execution_mode=payload.execution_mode,
    )


@ai_router.get(
    "/llmops/eval-runs/{eval_run_id}",
    response_model=AiEvalRunDetailResponse,
    summary="Xem chi tiết kết quả từng tình huống kiểm định và trạng thái duyệt mẫu",
)
def get_ai_eval_run(
    eval_run_id: str,
    current_user: Annotated[
        AuthUserPublic, Depends(require_permission("assistant:manage"))
    ],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AiEvalRunDetailResponse:
    return get_ai_eval_run_detail(settings, current_user, eval_run_id)


@ai_router.post(
    "/llmops/eval-cases/{case_result_id}/review",
    response_model=AiEvalRunDetailResponse,
    summary="Người quản lý duyệt mẫu kết quả tình huống kiểm định (Đạt yêu cầu / Cần chỉnh sửa)",
)
def post_review_ai_eval_case(
    case_result_id: str,
    payload: ReviewAiEvalCaseRequest,
    current_user: Annotated[
        AuthUserPublic, Depends(require_permission("assistant:manage"))
    ],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AiEvalRunDetailResponse:
    return review_ai_eval_case(settings, current_user, case_result_id, payload)


@ai_router.get(
    "/tools",
    response_model=AssistantToolCatalogResponse,
    summary="Danh mục công cụ đọc chỉ định và JSON Schema của trợ lý phân tích",
)
def list_assistant_allowlisted_tools(
    current_user: Annotated[AuthUserPublic, Depends(require_permission("assistant:use"))],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AssistantToolCatalogResponse:
    return get_tool_catalog(settings, current_user)


@ai_router.get(
    "/retention-policy",
    response_model=AssistantRetentionPolicyPublic,
    summary="Xem chính sách thời hạn lưu trữ hội thoại của trợ lý phân tích",
)
def read_assistant_retention_policy(
    current_user: Annotated[AuthUserPublic, Depends(require_permission("assistant:use"))],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AssistantRetentionPolicyPublic:
    return get_retention_policy(settings, current_user)


@ai_router.put(
    "/retention-policy",
    response_model=AssistantRetentionPolicyPublic,
    summary="Cập nhật chính sách thời hạn lưu trữ hội thoại trợ lý phân tích",
)
def put_assistant_retention_policy(
    payload: UpdateAssistantRetentionPolicyRequest,
    current_user: Annotated[
        AuthUserPublic, Depends(require_permission("assistant:manage"))
    ],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AssistantRetentionPolicyPublic:
    return update_retention_policy(settings, current_user, payload)


@ai_router.get(
    "/conversations",
    response_model=AssistantConversationListResponse,
    summary="Danh sách cuộc trò chuyện của người dùng hiện tại",
)
def get_assistant_conversations(
    current_user: Annotated[AuthUserPublic, Depends(require_permission("assistant:use"))],
    settings: Annotated[Settings, Depends(get_settings)],
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
) -> AssistantConversationListResponse:
    return list_user_conversations(settings, current_user, limit=limit)


@ai_router.post(
    "/conversations",
    response_model=AssistantConversationSummaryItem,
    status_code=status.HTTP_201_CREATED,
    summary="Khởi tạo cuộc trò chuyện phân tích mới gắn phạm vi dữ liệu",
)
def post_assistant_conversation(
    payload: CreateAssistantConversationRequest,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("assistant:use"))],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AssistantConversationSummaryItem:
    return create_user_conversation(settings, current_user, payload)


@ai_router.get(
    "/conversations/{conversation_id}",
    response_model=AssistantConversationDetailResponse,
    summary="Xem chi tiết lịch sử lượt hỏi–đáp và dẫn chứng của cuộc trò chuyện",
)
def get_assistant_conversation(
    conversation_id: str,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("assistant:use"))],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AssistantConversationDetailResponse:
    return get_user_conversation_detail(settings, current_user, conversation_id)


@ai_router.delete(
    "/conversations/{conversation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Xóa cuộc trò chuyện của chủ sở hữu hiện tại",
)
def remove_assistant_conversation(
    conversation_id: str,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("assistant:use"))],
    settings: Annotated[Settings, Depends(get_settings)],
) -> Response:
    delete_user_conversation(settings, current_user, conversation_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@ai_router.post(
    "/chat",
    response_model=AssistantChatTurnResponse,
    summary="Gửi câu hỏi hội thoại có công cụ đọc, dẫn chứng số liệu và hậu kiểm",
)
def post_assistant_chat_turn(
    payload: AssistantChatTurnRequest,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("assistant:use"))],
    settings: Annotated[Settings, Depends(get_settings)],
    provider: Annotated[AiProvider, Depends(get_ai_provider)],
    rate_limiter: Annotated[LocalAiRateLimiter, Depends(get_ai_rate_limiter)],
) -> AssistantChatTurnResponse:
    return execute_assistant_chat_turn(
        settings=settings,
        current_user=current_user,
        provider=provider,
        rate_limiter=rate_limiter,
        payload=payload,
    )


@ai_router.post(
    "/conversations/{conversation_id}/messages",
    response_model=AssistantChatTurnResponse,
    summary="Gửi câu hỏi nối tiếp trong cuộc trò chuyện hiện có",
)
def post_assistant_conversation_message(
    conversation_id: str,
    payload: AssistantChatTurnRequest,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("assistant:use"))],
    settings: Annotated[Settings, Depends(get_settings)],
    provider: Annotated[AiProvider, Depends(get_ai_provider)],
    rate_limiter: Annotated[LocalAiRateLimiter, Depends(get_ai_rate_limiter)],
) -> AssistantChatTurnResponse:
    merged_payload = payload.model_copy(update={"conversation_id": conversation_id})
    return execute_assistant_chat_turn(
        settings=settings,
        current_user=current_user,
        provider=provider,
        rate_limiter=rate_limiter,
        payload=merged_payload,
    )


@ai_router.post(
    "/conversations/{conversation_id}/messages/stream",
    summary="Gửi câu hỏi và nhận câu trả lời dạng luồng chữ (SSE); conversation_id = new để mở cuộc trò chuyện mới",
)
async def stream_assistant_conversation_message(
    conversation_id: Annotated[str, Path(pattern=r"^(new|aconv_[0-9a-zA-Z]{8,40})$")],
    payload: AssistantChatTurnRequest,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("assistant:use"))],
    settings: Annotated[Settings, Depends(get_settings)],
    provider: Annotated[AiProvider, Depends(get_ai_provider)],
    rate_limiter: Annotated[LocalAiRateLimiter, Depends(get_ai_chat_rate_limiter)],
) -> StreamingResponse:
    turn = payload.model_copy(
        update={"conversation_id": None if conversation_id == "new" else conversation_id}
    )
    return StreamingResponse(
        stream_assistant_turn(
            settings=settings,
            current_user=current_user,
            provider=provider,
            rate_limiter=rate_limiter,
            payload=turn,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@ai_router.get(
    "/agents/workspace",
    response_model=AgentWorkspaceResponse,
    summary="Không gian quy trình tự động đa bước trong sản phẩm (Read-only, 0 LLM call)",
)
def read_agent_workflows_workspace(
    current_user: Annotated[
        AuthUserPublic, Depends(require_permission("agent_workflows:use"))
    ],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AgentWorkspaceResponse:
    return get_agent_workspace(settings, current_user)


@ai_router.post(
    "/agents/runs",
    response_model=AgentRunDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Khởi chạy quy trình tự động đa bước có giới hạn, bàn giao theo DAG và bản xem trước chờ duyệt",
)
def post_create_agent_workflow_run(
    payload: CreateAgentRunRequest,
    current_user: Annotated[
        AuthUserPublic, Depends(require_permission("agent_workflows:use"))
    ],
    settings: Annotated[Settings, Depends(get_settings)],
    provider: Annotated[AiProvider, Depends(get_ai_provider)],
    rate_limiter: Annotated[LocalAiRateLimiter, Depends(get_ai_rate_limiter)],
) -> AgentRunDetailResponse:
    return execute_agent_workflow_run(
        settings=settings,
        current_user=current_user,
        provider=provider,
        rate_limiter=rate_limiter,
        payload=payload,
    )


@ai_router.get(
    "/agents/runs/{run_id}",
    response_model=AgentRunDetailResponse,
    summary="Xem chi tiết nhật ký bước chạy, bàn giao ngữ cảnh và tác vụ chờ phê duyệt",
)
def read_agent_workflow_run_detail(
    run_id: str,
    current_user: Annotated[
        AuthUserPublic, Depends(require_permission("agent_workflows:use"))
    ],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AgentRunDetailResponse:
    return get_agent_run_detail(settings, current_user, run_id)


@ai_router.post(
    "/agents/runs/{run_id}/cancel",
    response_model=AgentRunDetailResponse,
    summary="Hủy lượt chạy quy trình tự động hoặc làm hết hiệu lực các đề xuất chưa duyệt",
)
def post_cancel_agent_workflow_run(
    run_id: str,
    payload: CancelAgentRunRequest,
    current_user: Annotated[
        AuthUserPublic, Depends(require_permission("agent_workflows:use"))
    ],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AgentRunDetailResponse:
    return cancel_agent_run(settings, current_user, run_id, payload)


@ai_router.post(
    "/agents/actions/{action_id}/approve",
    response_model=AgentActionDecisionResponse,
    summary="Phê duyệt và thực thi tác vụ đã xem trước từ quy trình tự động (idempotent)",
)
def post_approve_agent_action(
    action_id: str,
    payload: DecideAgentActionRequest,
    current_user: Annotated[
        AuthUserPublic, Depends(require_permission("agent_workflows:approve_actions"))
    ],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AgentActionDecisionResponse:
    return approve_agent_action_proposal(settings, current_user, action_id, payload)


@ai_router.post(
    "/agents/actions/{action_id}/reject",
    response_model=AgentActionDecisionResponse,
    summary="Từ chối đề xuất tác vụ từ quy trình tự động mà không thay đổi dữ liệu",
)
def post_reject_agent_action(
    action_id: str,
    payload: DecideAgentActionRequest,
    current_user: Annotated[
        AuthUserPublic, Depends(require_permission("agent_workflows:approve_actions"))
    ],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AgentActionDecisionResponse:
    return reject_agent_action_proposal(settings, current_user, action_id, payload)


@ai_router.post(
    "/report-trend-analysis",
    response_model=ReportTrendAiResponse,
    summary="Phân tích xu hướng AI nhúng trực tiếp trong trang Báo cáo (có dẫn chứng & hậu kiểm số liệu)",
)
def post_ai_report_trend_analysis(
    payload: ReportTrendAiRequest,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("assistant:use"))],
    settings: Annotated[Settings, Depends(get_settings)],
    provider: Annotated[AiProvider, Depends(get_ai_provider)],
    rate_limiter: Annotated[LocalAiRateLimiter, Depends(get_ai_rate_limiter)],
) -> ReportTrendAiResponse:
    """Analyze active report trends, branch performance, and gross margin drivers with full verification."""
    return execute_report_trend_analysis(
        settings=settings,
        current_user=current_user,
        provider=provider,
        rate_limiter=rate_limiter,
        payload=payload,
    )


@ai_router.post(
    "/insights",
    response_model=AiInsightResponse,
    summary="Diễn giải chỉ số phân tích kinh doanh có căn cứ qua Gemini AI",
)
def generate_ai_insight(
    payload: AiInsightRequest,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("assistant:use"))],
    settings: Annotated[Settings, Depends(get_settings)],
    provider: Annotated[AiProvider, Depends(get_ai_provider)],
    rate_limiter: Annotated[LocalAiRateLimiter, Depends(get_ai_rate_limiter)],
) -> AiInsightResponse:
    """Compute filtered analytics once, enforce guardrails/limits, and generate AI insight."""
    import time
    from datetime import datetime, timezone
    from app.ai.llmops_service import (
        check_quota_and_budget_in_tx,
        ensure_default_prompts_and_governance_in_tx,
        record_request_trace_in_tx,
    )
    from app.ai.providers.gemini import read_provider_usage_telemetry
    from app.core.errors import AiQuotaExceededError
    from app.modules.tenant.context import enforce_tenant_quota, resolve_execution_tenant_context

    t_insight_start = time.perf_counter()
    gov_ns = resolve_sales_source_profile(settings).source_namespace
    gov_prompt = None
    if settings.database_url.strip():
        try:
            with session_scope(settings) as session:
                t_ctx = resolve_execution_tenant_context(
                    session,
                    settings=settings,
                    current_user=current_user,
                )
                enforce_tenant_quota(
                    session,
                    tenant_ctx=t_ctx,
                    resource_kind="ai_request",
                )
                p_map, g_pol = ensure_default_prompts_and_governance_in_tx(
                    session,
                    source_namespace=gov_ns,
                    provider=provider,
                    actor_user_id=current_user.id,
                )
                gov_prompt = p_map.get("CONVERSATIONAL_BI")
                allowed_q, q_reason = check_quota_and_budget_in_tx(
                    session,
                    source_namespace=gov_ns,
                    owner_user_id=current_user.id,
                    policy=g_pol,
                    now=datetime.now(timezone.utc),
                )
                if not allowed_q:
                    session.commit()
                    raise AiQuotaExceededError(q_reason)
                session.commit()
        except AiQuotaExceededError:
            raise
        except Exception as exc:
            from app.core.errors import AppServiceError

            if isinstance(exc, AppServiceError):
                raise

    def _record_legacy_insight_trace(resp_obj: AiInsightResponse, snap_id: str | None) -> AiInsightResponse:
        if settings.database_url.strip():
            try:
                with session_scope(settings) as session:
                    p_map, _ = ensure_default_prompts_and_governance_in_tx(
                        session,
                        source_namespace=gov_ns,
                        provider=provider,
                        actor_user_id=current_user.id,
                    )
                    record_request_trace_in_tx(
                        session,
                        source_namespace=gov_ns,
                        owner_user_id=current_user.id,
                        surface="CONVERSATIONAL_BI",
                        conversation_public_id=None,
                        prompt_version=p_map["CONVERSATIONAL_BI"],
                        provider_name=provider.provider_name,
                        model_name=provider.model_name,
                        snapshot_id=snap_id,
                        raw_question=payload.question,
                        outcome_status="ANSWERED",
                        provider_called=True,
                        latency_ms=max(1, int(round((time.perf_counter() - t_insight_start) * 1000))),
                        tool_calls_count=1,
                        telemetry=read_provider_usage_telemetry(provider),
                    )
                    session.commit()
            except Exception:
                pass
        return resp_obj

    if payload.context_scope == "reports":
        assert payload.report_type is not None
        ensure_user_can_access_report(current_user, payload.report_type)
        preview = build_report_preview(
            settings,
            report_type=payload.report_type,
            start_date=payload.start_date,
            end_date=payload.end_date,
            category=payload.category,
            channel=payload.report_channel,
            product_id=payload.report_product_id,
            location_id=payload.report_location_id,
            location=payload.report_location,
            grain=payload.report_grain,
            compare_mode=payload.report_compare_mode or "none",
            stock_level=payload.report_stock_level or "ALL",
            status=payload.report_status or "ALL",
            q=payload.report_q,
            page=1,
            page_size=7,
            include_all_rows=False,
            current_user=current_user,
        )
        service = AiInsightService(provider=provider, rate_limiter=rate_limiter)
        out_rep = service.generate_grounded_report_insight(payload.question, preview)
        return _record_legacy_insight_trace(out_rep, getattr(preview, "snapshot_id", None))

    repository = resolve_analytics_repository(settings)
    profile = resolve_sales_source_profile(settings)
    scope = resolve_user_location_scope(
        settings,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    req_loc = (
        payload.location_id.strip()
        if payload.location_id and payload.location_id.strip()
        else None
    )
    if req_loc:
        assert_location_id_permitted(scope, req_loc)

    is_scoped_restricted = scope.enforced and not scope.has_all_access
    has_direct_loc = repository_has_direct_location_ids(repository)
    allowed_location_ids = (
        scope.allowed_location_public_ids if is_scoped_restricted else None
    )
    if has_direct_loc:
        if is_scoped_restricted and not scope.allowed_location_ids:
            raise LocationAccessDeniedError()
        allowed_channels = None
    else:
        allowed_channels = resolve_sales_channels_for_scope(
            scope,
            settings=settings,
            source_namespace=profile.source_namespace,
            requested_location_id=req_loc,
        )
    decision_summary: AiDecisionContextSummary | None = None

    if payload.context_scope == "decisions":
        inventory_ctx: InventoryDecisionContext | None = None
        if settings.database_url.strip():
            with session_scope(settings) as session:
                inventory_ctx = load_inventory_decision_context(
                    session,
                    source_namespace=profile.source_namespace,
                    allowed_inventory_location_names=(
                        scope.allowed_inventory_location_names
                        if is_scoped_restricted
                        else None
                    ),
                )
        overview = build_recommendations_overview(
            repository,
            window_days=payload.window_days or 7,
            as_of_date=payload.end_date,
            category=payload.category,
            inventory_ctx=inventory_ctx,
            settings=settings,
            location_id=req_loc if has_direct_loc else None,
            allowed_channels=allowed_channels,
            allowed_location_ids=allowed_location_ids if has_direct_loc else None,
        )
        decision_summary = build_ai_decision_context(overview)
        analytics = repository.get_business_analytics(
            start_date=payload.start_date or overview.current_period.start_date,
            end_date=payload.end_date or overview.current_period.end_date,
            category=payload.category,
            location_id=req_loc if has_direct_loc else None,
            allowed_channels=allowed_channels,
            allowed_location_ids=allowed_location_ids if has_direct_loc else None,
        )
    else:
        analytics = repository.get_business_analytics(
            start_date=payload.start_date,
            end_date=payload.end_date,
            category=payload.category,
            location_id=req_loc if has_direct_loc else None,
            allowed_channels=allowed_channels,
            allowed_location_ids=allowed_location_ids if has_direct_loc else None,
        )

    forecast_summary = None
    if (
        decision_summary is None
        and not is_scoped_restricted
        and not (payload.category or payload.start_date or payload.end_date)
    ):
        fc = build_forecast_context_summary(
            settings,
            analytics_data_mode=analytics.data_mode,
            analytics_currency=analytics.currency,
            analytics_source_fingerprint=analytics.source_fingerprint,
        )
        forecast_summary = AiDecisionForecastSummary(
            status=fc.status,
            forecast_horizon=fc.forecast_horizon if fc.status == "READY" else None,
            forecast_start_date=fc.forecast_start_date if fc.status == "READY" else None,
            forecast_end_date=fc.forecast_end_date if fc.status == "READY" else None,
            total_forecast_revenue=fc.total_forecast_revenue if fc.status == "READY" else None,
            currency=fc.currency if fc.status == "READY" else None,
        )
    service = AiInsightService(provider=provider, rate_limiter=rate_limiter)
    out_ins = service.generate_grounded_insight(
        payload.question,
        analytics,
        decision_summary=decision_summary,
        forecast_summary=forecast_summary,
    )
    return _record_legacy_insight_trace(out_ins, getattr(analytics, "snapshot_id", None))
