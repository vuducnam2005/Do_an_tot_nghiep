"""Versioned FastAPI router `/api/v1/product-recommender/*` for Market Basket & Personalized Recommendations (RECOMMEND-63).

Strictly independent from `/api/v1/recommendations/*` (`DS-06` statistical business alert rules).
"""

from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Response, status

from app.core.config import Settings, get_settings
from app.core.errors import ErrorResponse
from app.db.session import session_scope
from app.modules.auth.dependencies import require_permission
from app.modules.auth.schemas import AuthUserPublic
from app.modules.product_recommender.schemas import (
    BasketSuggestionsRequest,
    BasketSuggestionsResponse,
    CreateMerchandisingRuleRequest,
    MerchandisingRulePublic,
    PersonalizedSuggestionsRequest,
    PersonalizedSuggestionsResponse,
    ProductRecommenderOverviewSummaryResponse,
    ProductRecommenderWorkspaceResponse,
    RecommenderEvaluationResponse,
    RecommenderFeedbackPublic,
    RecommenderPolicyPublic,
    SubmitRecommenderFeedbackRequest,
    TriggerRecommenderEvalRequest,
    UpdateMerchandisingRuleRequest,
    UpdateRecommenderPolicyRequest,
)
from app.modules.product_recommender.service import (
    compute_basket_suggestions,
    compute_personalized_suggestions,
    create_merchandising_rule,
    get_or_run_recommender_evaluation,
    get_product_recommender_overview_summary,
    get_product_recommender_workspace,
    submit_recommender_feedback,
    update_merchandising_rule,
    update_recommender_policy,
)

_require_recommender_view = require_permission("recommender:view")
_require_recommender_manage = require_permission("recommender:manage")

product_recommender_router = APIRouter(
    prefix="/api/v1/product-recommender",
    tags=["Product Recommender"],
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
)


def _set_no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "private, no-store"


@product_recommender_router.get(
    "/workspace",
    response_model=ProductRecommenderWorkspaceResponse,
    summary="Không gian quản trị gợi ý mua kèm, cá nhân hóa có đồng thuận và đánh giá tách mốc thời gian",
)
def read_product_recommender_workspace(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_recommender_view)],
    location_id: Annotated[str | None, Query(max_length=40)] = None,
    category: Annotated[str | None, Query(max_length=120)] = None,
    as_of_date: Annotated[date | None, Query()] = None,
    settings: Settings = Depends(get_settings),
) -> ProductRecommenderWorkspaceResponse:
    _set_no_store(response)
    with session_scope(settings) as session:
        result = get_product_recommender_workspace(
            session,
            settings=settings,
            current_user=current_user,
            location_id=location_id,
            category=category,
            as_of_date=as_of_date,
        )
        session.commit()
        return result


@product_recommender_router.get(
    "/overview-summary",
    response_model=ProductRecommenderOverviewSummaryResponse,
    summary="Tóm tắt luật mua kèm và chất lượng gợi ý theo phạm vi cho Bàn điều hành Tổng quan",
)
def read_product_recommender_overview_summary(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_recommender_view)],
    location_id: Annotated[str | None, Query(max_length=40)] = None,
    as_of_date: Annotated[date | None, Query()] = None,
    settings: Settings = Depends(get_settings),
) -> ProductRecommenderOverviewSummaryResponse:
    _set_no_store(response)
    with session_scope(settings) as session:
        result = get_product_recommender_overview_summary(
            session,
            settings=settings,
            current_user=current_user,
            location_id=location_id,
            as_of_date=as_of_date,
        )
        session.commit()
        return result


@product_recommender_router.post(
    "/basket-suggestions",
    response_model=BasketSuggestionsResponse,
    summary="Gợi ý mua kèm (Cross-sell) và nâng cấp giá trị (Up-sell) từ giỏ hàng không bắt buộc mã khách hàng",
)
def post_basket_suggestions(
    payload: BasketSuggestionsRequest,
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_recommender_view)],
    settings: Settings = Depends(get_settings),
) -> BasketSuggestionsResponse:
    _set_no_store(response)
    with session_scope(settings) as session:
        result = compute_basket_suggestions(
            session,
            settings=settings,
            current_user=current_user,
            payload=payload,
        )
        session.commit()
        return result


@product_recommender_router.post(
    "/personalized-suggestions",
    response_model=PersonalizedSuggestionsResponse,
    summary="Gợi ý sản phẩm cá nhân hóa (bắt buộc mã khách hàng hợp lệ và đã đồng thuận phân tích)",
)
def post_personalized_suggestions(
    payload: PersonalizedSuggestionsRequest,
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_recommender_view)],
    settings: Settings = Depends(get_settings),
) -> PersonalizedSuggestionsResponse:
    _set_no_store(response)
    with session_scope(settings) as session:
        result = compute_personalized_suggestions(
            session,
            settings=settings,
            current_user=current_user,
            payload=payload,
        )
        session.commit()
        return result


@product_recommender_router.get(
    "/evaluation",
    response_model=RecommenderEvaluationResponse,
    summary="Xem kết quả đánh giá ngoại tuyến tách mốc thời gian Top-K (không rò rỉ tương lai)",
)
def read_recommender_evaluation(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_recommender_view)],
    location_id: Annotated[str | None, Query(max_length=40)] = None,
    top_k: Annotated[int, Query(ge=1, le=20)] = 5,
    as_of_date: Annotated[date | None, Query()] = None,
    settings: Settings = Depends(get_settings),
) -> RecommenderEvaluationResponse:
    _set_no_store(response)
    with session_scope(settings) as session:
        result = get_or_run_recommender_evaluation(
            session,
            settings=settings,
            current_user=current_user,
            location_id=location_id,
            top_k=top_k,
            as_of_date=as_of_date,
            persist_run=False,
        )
        session.commit()
        return result


@product_recommender_router.post(
    "/evaluate",
    response_model=RecommenderEvaluationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Chạy và lưu biên bản đánh giá ngoại tuyến tách mốc thời gian Top-K",
)
def trigger_recommender_evaluation(
    payload: TriggerRecommenderEvalRequest,
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_recommender_manage)],
    settings: Settings = Depends(get_settings),
) -> RecommenderEvaluationResponse:
    _set_no_store(response)
    with session_scope(settings) as session:
        result = get_or_run_recommender_evaluation(
            session,
            settings=settings,
            current_user=current_user,
            location_id=payload.location_id,
            top_k=payload.top_k,
            as_of_date=payload.as_of_date,
            persist_run=True,
        )
        session.commit()
        return result


@product_recommender_router.put(
    "/policy",
    response_model=RecommenderPolicyPublic,
    summary="Cập nhật ngưỡng luật mua kèm, tỷ lệ giá nâng cấp và độ đa dạng danh mục",
)
def put_recommender_policy(
    payload: UpdateRecommenderPolicyRequest,
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_recommender_manage)],
    settings: Settings = Depends(get_settings),
) -> RecommenderPolicyPublic:
    _set_no_store(response)
    with session_scope(settings) as session:
        result = update_recommender_policy(
            session,
            settings=settings,
            current_user=current_user,
            payload=payload,
        )
        session.commit()
        return result


@product_recommender_router.post(
    "/merchandising-rules",
    response_model=MerchandisingRulePublic,
    status_code=status.HTTP_201_CREATED,
    summary="Tạo quy tắc trưng bày ưu tiên hoặc chặn ghép cặp sản phẩm",
)
def post_merchandising_rule(
    payload: CreateMerchandisingRuleRequest,
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_recommender_manage)],
    settings: Settings = Depends(get_settings),
) -> MerchandisingRulePublic:
    _set_no_store(response)
    with session_scope(settings) as session:
        result = create_merchandising_rule(
            session,
            settings=settings,
            current_user=current_user,
            payload=payload,
        )
        session.commit()
        return result


@product_recommender_router.patch(
    "/merchandising-rules/{rule_id}",
    response_model=MerchandisingRulePublic,
    summary="Bật, tắt hoặc chỉnh sửa quy tắc trưng bày sản phẩm",
)
def patch_merchandising_rule(
    payload: UpdateMerchandisingRuleRequest,
    response: Response,
    rule_id: Annotated[str, Path(pattern=r"^rmrl_[0-9a-f]{16}$")],
    current_user: Annotated[AuthUserPublic, Depends(_require_recommender_manage)],
    settings: Settings = Depends(get_settings),
) -> MerchandisingRulePublic:
    _set_no_store(response)
    with session_scope(settings) as session:
        result = update_merchandising_rule(
            session,
            settings=settings,
            current_user=current_user,
            rule_id=rule_id,
            payload=payload,
        )
        session.commit()
        return result


@product_recommender_router.post(
    "/feedback",
    response_model=RecommenderFeedbackPublic,
    status_code=status.HTTP_201_CREATED,
    summary="Ghi nhận đánh giá mức độ phù hợp của nhân viên/quản lý đối với cặp gợi ý",
)
def post_recommender_feedback(
    payload: SubmitRecommenderFeedbackRequest,
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_recommender_view)],
    settings: Settings = Depends(get_settings),
) -> RecommenderFeedbackPublic:
    _set_no_store(response)
    with session_scope(settings) as session:
        result = submit_recommender_feedback(
            session,
            settings=settings,
            current_user=current_user,
            payload=payload,
        )
        session.commit()
        return result
