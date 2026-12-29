from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime, timezone
import gc
import secrets
import time
from typing import Annotated

from fastapi import Depends, FastAPI, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.ai.knowledge_router import knowledge_router
from app.ai.router import ai_router
from app.core.config import Settings, get_settings
from app.core.errors import register_exception_handlers
from app.ml.router import forecast_router
from app.modules.analytics.dashboard_router import dashboard_builder_router
from app.modules.analytics.lakehouse_router import lakehouse_router
from app.modules.analytics.reports_router import reports_router
from app.modules.analytics.router import business_analytics_router, router as analytics_router
from app.modules.alerts.router import alerts_router
from app.modules.anomalies.router import anomalies_router
from app.modules.audit.router import audit_router
from app.modules.identity.router import identity_router
from app.modules.metrics.router import metrics_router
from app.modules.analytics.schemas import HealthDependencyCheck, HealthResponse
from app.modules.ops.router import ops_router
from app.modules.ops.telemetry import (
    GLOBAL_OPS_TELEMETRY,
    emit_structured_http_log,
    evaluate_dependency_readiness,
    sanitize_request_id,
)
from app.modules.auth.router import auth_router
from app.modules.jobs.router import jobs_router
from app.modules.jobs.worker import PlatformJobWorker
from app.modules.lakehouse.router import lakehouse_catalog_router
from app.modules.inventory.router import stock_ledger_router
from app.modules.organization.branch_ops_router import branch_ops_router
from app.modules.messaging.router import messaging_router
from app.modules.organization.router import org_router
from app.modules.products.router import inventory_router, products_router
from app.modules.purchasing.router import purchasing_router
from app.modules.finance.router import finance_router
from app.modules.advisor.router import advisor_router
from app.modules.health.router import health_router
from app.modules.replenishment.router import replenishment_router
from app.modules.customers.router import customers_router
from app.modules.marketing.router import marketing_router
from app.modules.product_recommender.router import product_recommender_router
from app.modules.experiments.router import experiments_router
from app.modules.quality.router import quality_router
from app.modules.recommendations.decision_router import decisions_router
from app.modules.recommendations.policy_router import policy_board_router
from app.modules.recommendations.policy_warmer import PolicyBoardWarmer, note_visit
from app.modules.recommendations.router import recommendations_router
from app.modules.sales.router import sales_router
from app.modules.payments.router import payments_router
from app.modules.payments.access_logging import install_callback_log_filter
from app.modules.commerce.admin_router import commerce_admin_router
from app.modules.commerce.fulfillment_service import CommerceOutboxWorker
from app.modules.commerce.public_router import storefront_public_router
from app.modules.commerce.webhook_router import commerce_webhook_router
from app.modules.cskh.customer_router import cskh_customer_router
from app.modules.cskh.staff_router import cskh_staff_router
from app.modules.realtime.pulse_engine import emit_realtime_pulse_for_http_mutation
from app.modules.realtime.router import realtime_router, storefront_realtime_router
from app.modules.sales.worker import SalesImportWorker
from app.modules.scenarios.router import scenarios_router
from app.modules.simulation.router import simulation_router
from app.modules.sources.router import sources_router
from app.modules.tenant.context import enforce_request_tenant_headers
from app.modules.tenant.router import tenant_router
from app.modules.tenant.saas_router import billing_webhook_router, saas_router
from app.modules.mobile.router import mobile_router


def _settle_garbage_collector() -> None:
    """Stop re-scanning what never goes away.

    Reading the stock of the whole chain creates tens of thousands of short-lived objects, which made Python scan
    everything the application had loaded several times per request (a third of a second each).
    """
    if gc.get_freeze_count():
        return
    gc.collect()
    gc.freeze()
    gc.set_threshold(50_000, 20, 50)


@asynccontextmanager
async def _app_lifespan(application: FastAPI) -> AsyncIterator[None]:
    def _resolve_runtime_settings() -> Settings:
        override = application.dependency_overrides.get(get_settings)
        if override is not None:
            return override()
        return get_settings()

    worker = SalesImportWorker(_resolve_runtime_settings)
    platform_worker = PlatformJobWorker(
        _resolve_runtime_settings,
        wake_sales_worker=worker.wake,
    )
    commerce_worker = CommerceOutboxWorker(
        _resolve_runtime_settings,
        wake_sales_worker=worker.wake,
    )
    policy_warmer = PolicyBoardWarmer(_resolve_runtime_settings)
    application.state.sales_worker = worker
    application.state.platform_worker = platform_worker
    application.state.commerce_worker = commerce_worker
    worker.start()
    platform_worker.start()
    commerce_worker.start()
    _settle_garbage_collector()
    policy_warmer.start()
    try:
        yield
    finally:
        policy_warmer.stop(timeout=5.0)
        commerce_worker.stop(timeout=5.0)
        platform_worker.stop(timeout=5.0)
        worker.stop(timeout=5.0)
        application.state.commerce_worker = None
        application.state.platform_worker = None
        application.state.sales_worker = None


def create_app() -> FastAPI:
    """Create and configure the Modular Monolith FastAPI application."""
    settings = get_settings()
    install_callback_log_filter()

    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "Backend API hợp nhất (Modular Monolith) phục vụ Web App và Mobile App "
            "cho hệ thống phân tích dữ liệu bán lẻ Retail Decision AI."
        ),
        dependencies=[Depends(enforce_request_tenant_headers)],
        lifespan=_app_lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["*"],
        expose_headers=["X-Contract-Version", "X-Request-ID", "X-Response-Time-Ms"],
    )

    register_exception_handlers(application)

    @application.middleware("http")
    async def ops_observability_middleware(request: Request, call_next) -> Response:
        req_id = sanitize_request_id(request.headers.get("x-request-id")) or f"req_{secrets.token_hex(8)}"
        t0 = time.perf_counter()
        path = request.url.path
        from_a_person = path.startswith("/api/")
        if from_a_person:
            note_visit()
        response = await call_next(request)
        if from_a_person:
            note_visit()
        if (
            request.method in ("POST", "PUT", "PATCH", "DELETE")
            and 200 <= response.status_code < 300
            and path.startswith("/api/v1/")
        ):
            emit_realtime_pulse_for_http_mutation(path)
        duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        GLOBAL_OPS_TELEMETRY.record(
            path=path,
            status_code=response.status_code,
            duration_ms=duration_ms,
        )
        emit_structured_http_log(
            request_id=req_id,
            method=request.method,
            path=path,
            status_code=response.status_code,
            duration_ms=duration_ms,
        )
        response.headers.setdefault("X-Request-ID", req_id)
        response.headers["X-Response-Time-Ms"] = str(duration_ms)
        if path.startswith("/api/v1/"):
            response.headers.setdefault("X-Contract-Version", "v1")
        return response

    @application.get(
        "/health",
        response_model=HealthResponse,
        tags=["System"],
        summary="Kiểm tra trạng thái hoạt động & phụ thuộc của API",
    )
    def health_check(
        request: Request,
        response: Response,
        current_settings: Annotated[Settings, Depends(get_settings)],
    ) -> HealthResponse:
        response.headers["Cache-Control"] = "no-store"
        readiness = evaluate_dependency_readiness(
            current_settings,
            app_state=request.app.state,
        )
        return HealthResponse(
            status="ok",
            service=current_settings.app_name,
            version=current_settings.app_version,
            environment=current_settings.api_env,
            data_mode="DEMO_SYNTHETIC_DATA",
            auth_status="IMPLEMENTED",
            timestamp=datetime.now(timezone.utc),
            readiness_status=readiness.readiness_status,
            latency_ms=readiness.total_latency_ms,
            checks=[
                HealthDependencyCheck(
                    component=c.component,
                    label_vi=c.label_vi,
                    status=c.status,
                    latency_ms=c.latency_ms,
                    detail_vi=c.detail_vi,
                )
                for c in readiness.checks
            ],
        )

    @application.get(
        "/health/ready",
        response_model=HealthResponse,
        tags=["System"],
        summary="Kiểm tra readiness phụ thuộc (trả HTTP 503 khi mất kết nối CSDL bắt buộc)",
    )
    def readiness_check(
        request: Request,
        current_settings: Annotated[Settings, Depends(get_settings)],
    ) -> JSONResponse:
        readiness = evaluate_dependency_readiness(
            current_settings,
            app_state=request.app.state,
        )
        db_probe = next((c for c in readiness.checks if c.component == "operational_db"), None)
        is_ready = db_probe is not None and db_probe.status == "HEALTHY"
        payload = HealthResponse(
            status="ok" if is_ready else "degraded",
            service=current_settings.app_name,
            version=current_settings.app_version,
            environment=current_settings.api_env,
            data_mode="DEMO_SYNTHETIC_DATA",
            auth_status="IMPLEMENTED",
            timestamp=datetime.now(timezone.utc),
            readiness_status=readiness.readiness_status,
            latency_ms=readiness.total_latency_ms,
            checks=[
                HealthDependencyCheck(
                    component=c.component,
                    label_vi=c.label_vi,
                    status=c.status,
                    latency_ms=c.latency_ms,
                    detail_vi=c.detail_vi,
                )
                for c in readiness.checks
            ],
        )
        return JSONResponse(
            status_code=status.HTTP_200_OK if is_ready else status.HTTP_503_SERVICE_UNAVAILABLE,
            content=payload.model_dump(mode="json"),
            headers={"Cache-Control": "no-store"},
        )

    application.include_router(auth_router)
    application.include_router(org_router)
    application.include_router(branch_ops_router)
    application.include_router(messaging_router)
    application.include_router(analytics_router)
    application.include_router(dashboard_builder_router)
    application.include_router(business_analytics_router)
    application.include_router(metrics_router)
    application.include_router(reports_router)
    application.include_router(lakehouse_router)
    application.include_router(lakehouse_catalog_router)
    application.include_router(quality_router)
    application.include_router(ai_router)
    application.include_router(knowledge_router)
    application.include_router(forecast_router)
    application.include_router(anomalies_router)
    application.include_router(alerts_router)
    application.include_router(recommendations_router)
    application.include_router(decisions_router)
    application.include_router(policy_board_router)
    application.include_router(scenarios_router)
    application.include_router(simulation_router)
    application.include_router(sales_router)
    application.include_router(payments_router)
    application.include_router(storefront_public_router)
    application.include_router(storefront_realtime_router)
    application.include_router(commerce_webhook_router)
    application.include_router(commerce_admin_router)
    application.include_router(cskh_customer_router)
    application.include_router(cskh_staff_router)
    application.include_router(realtime_router)
    application.include_router(sources_router)
    application.include_router(jobs_router)
    application.include_router(products_router)
    application.include_router(stock_ledger_router)
    application.include_router(purchasing_router)
    application.include_router(finance_router)
    application.include_router(health_router)
    application.include_router(advisor_router)
    application.include_router(replenishment_router)
    application.include_router(customers_router)
    application.include_router(marketing_router)
    application.include_router(product_recommender_router)
    application.include_router(experiments_router)
    application.include_router(inventory_router)
    application.include_router(audit_router)
    application.include_router(ops_router)
    application.include_router(identity_router)
    application.include_router(tenant_router)
    application.include_router(saas_router)
    application.include_router(billing_webhook_router)
    application.include_router(mobile_router)
    return application


app = create_app()
