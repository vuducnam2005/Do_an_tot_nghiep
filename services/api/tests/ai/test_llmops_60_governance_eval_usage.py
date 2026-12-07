from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime, timezone
import json
from pathlib import Path
import secrets

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import httpx
import pytest
from sqlalchemy import create_engine, inspect as sa_inspect, pool, text

from app.ai.llmops_service import scrub_trace_text
from app.ai.providers.gemini import (
    GeminiProvider,
    ProviderUsageTelemetry,
    _extract_openai_usage,
)
from app.ai.router import get_ai_provider
from app.ai.schemas import AiProviderStatus
from app.core.config import Settings, get_settings
from app.data_pipeline.aggregation.gold import build_and_publish_gold
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.ingestion.bronze import ingest_csv_to_bronze
from app.data_pipeline.transformation.silver import transform_bronze_to_silver
from app.db.session import session_scope
from app.main import app
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic, get_permissions_for_role
from app.modules.auth.service import hash_password
from app.modules.organization.models import (
    OrgChannelLocationMapping,
    OrgLocation,
    UserLocationMembership,
)
from tests.auth.pg_test_guard import (
    OwnedSchemaRegistry,
    build_schema_scoped_dsn,
    create_owned_test_schema,
    drop_owned_test_schema,
    validate_test_database_url,
)

API_ROOT = Path(__file__).resolve().parents[2]


@contextmanager
def _override_deps(overrides: dict[object, object]) -> Iterator[None]:
    prev = app.dependency_overrides.copy()
    app.dependency_overrides.update(overrides)  # type: ignore[arg-type]
    try:
        yield
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(prev)


@contextmanager
def _isolated_pg_schema() -> Iterator[tuple[str, str]]:
    import os

    raw_test_dsn = os.getenv("TEST_DATABASE_URL", "")
    raw_app_dsn = os.getenv("DATABASE_URL", "")
    target = validate_test_database_url(raw_test_dsn, raw_app_url=raw_app_dsn)
    run_id = secrets.token_hex(8)
    registry = OwnedSchemaRegistry()
    admin_engine = create_engine(target.dsn, poolclass=pool.NullPool, future=True)
    schema_name: str | None = None
    try:
        with admin_engine.connect() as conn:
            schema_name = create_owned_test_schema(
                conn, target=target, registry=registry, run_id=run_id
            )
        scoped_dsn = build_schema_scoped_dsn(target.dsn, schema_name)
        yield schema_name, scoped_dsn
    finally:
        if schema_name is not None and registry.is_owned(run_id, target, schema_name):
            with admin_engine.connect() as conn:
                drop_owned_test_schema(
                    conn,
                    target=target,
                    registry=registry,
                    run_id=run_id,
                    schema_name=schema_name,
                )
        admin_engine.dispose()


def _run_alembic(scoped_dsn: str, schema_name: str, target_rev: str = "head", action: str = "upgrade") -> None:
    eng = create_engine(scoped_dsn, poolclass=pool.NullPool, future=True)
    try:
        with eng.connect() as conn:
            conn.execute(text(f'SET search_path TO "{schema_name}"'))
            conn.commit()
            cfg = Config(str(API_ROOT / "alembic.ini"))
            cfg.set_main_option("script_location", str(API_ROOT / "migrations"))
            cfg.attributes["skip_logging_config"] = True
            cfg.attributes["connection"] = conn
            cfg.attributes["target_schema"] = schema_name
            cfg.attributes["database_url"] = scoped_dsn
            if action == "upgrade":
                command.upgrade(cfg, target_rev)
            else:
                command.downgrade(cfg, target_rev)
            conn.commit()
    finally:
        eng.dispose()


def _publish_gold_snapshot(
    settings: Settings,
    csv_path: Path,
    rows: list[str],
    *,
    ns: str,
    snapshot_id: str,
    snapshot_version: int,
) -> None:
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    csv_path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    paths = PipelinePaths.from_settings(settings)
    bronze = ingest_csv_to_bronze(source_path=csv_path, paths=paths)
    silver = transform_bronze_to_silver(bronze=bronze, paths=paths, max_rejection_rate=0.5)
    build_and_publish_gold(
        bronze=bronze,
        silver=silver,
        paths=paths,
        source_namespace=ns,
        source_origin="postgresql_sales",
        snapshot_id=snapshot_id,
        snapshot_version=snapshot_version,
        min_forecasting_days=1,
    )


class _ScriptedUsageProvider:
    """MOCK_FOR_TEST_ONLY: deterministic provider returning scripted JSON + optional usage telemetry."""

    def __init__(
        self,
        steps: list[tuple[str, ProviderUsageTelemetry]],
    ) -> None:
        self._steps = list(steps)
        self.call_count = 0
        self.system_prompts: list[str] = []
        self._last_usage = ProviderUsageTelemetry(usage_status="UNKNOWN")

    @property
    def provider_name(self) -> str:
        return "google_gemini"

    @property
    def model_name(self) -> str:
        return "gemini/gemini-3.5-flash-lite"

    @property
    def is_configured(self) -> bool:
        return True

    @property
    def uses_gateway(self) -> bool:
        return True

    @property
    def timeout_seconds_int(self) -> int:
        return 25

    @property
    def max_output_tokens_int(self) -> int:
        return 1600

    def get_status(self) -> AiProviderStatus:
        return AiProviderStatus(
            provider=self.provider_name,
            configured=True,
            sdk_installed=True,
            model_configured=True,
            generation_enabled=True,
            can_generate=True,
            status="READY_WITH_API_KEY",
            message="MOCK_FOR_TEST_ONLY ready",
        )

    def get_last_usage_telemetry(self) -> ProviderUsageTelemetry:
        return self._last_usage

    def generate_insight(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        max_output_tokens: int | None = None,
    ) -> str:
        assert max_output_tokens is None or max_output_tokens > 0
        assert len(user_prompt) > 20
        idx = min(self.call_count, len(self._steps) - 1)
        self.call_count += 1
        self.system_prompts.append(system_prompt)
        reply_str, usage_obs = self._steps[idx]
        self._last_usage = usage_obs
        return reply_str


def test_llmops_scrubbing_and_no_token_cost_guessing_unit() -> None:
    dirty = (
        "Liên hệ khachhang@example.com hoặc 0901234567 về đơn ORD-SECRET-889, "
        + "khóa "
        + "sk-secretKey"
        + "9988776655443322, DSN postgresql://admin:pass@localhost:5432/db "
        "tại D:\\private_folder\\raw_orders.csv"
    )
    scrubbed = scrub_trace_text(dirty, max_chars=300)
    assert "khachhang@example.com" not in scrubbed
    assert "0901234567" not in scrubbed
    assert "ORD-SECRET-889" not in scrubbed
    assert "sk-secretKey" not in scrubbed
    assert "postgresql://" not in scrubbed
    assert "private_folder" not in scrubbed

    # Missing usage in OpenAI gateway payload must NEVER be guessed from max_output_tokens
    missing_obs = _extract_openai_usage({"choices": [{"message": {"content": "Xin chào"}}]})
    assert missing_obs.usage_status == "UNKNOWN"
    assert missing_obs.input_tokens is None
    assert missing_obs.output_tokens is None
    assert missing_obs.total_tokens is None

    # Partial usage (missing completion_tokens) must also remain UNKNOWN
    partial_obs = _extract_openai_usage({"usage": {"prompt_tokens": 350}})
    assert partial_obs.usage_status == "UNKNOWN"
    assert partial_obs.input_tokens is None

    # Reported usage extracts exact counts + optional reasoning_tokens
    rep_obs = _extract_openai_usage(
        {
            "usage": {
                "prompt_tokens": 420,
                "completion_tokens": 180,
                "total_tokens": 600,
                "completion_tokens_details": {"reasoning_tokens": 45},
            }
        }
    )
    assert rep_obs.usage_status == "REPORTED"
    assert rep_obs.input_tokens == 420
    assert rep_obs.output_tokens == 180
    assert rep_obs.total_tokens == 600
    assert rep_obs.reasoning_tokens == 45

    # Verify GeminiProvider gateway adapter records UNKNOWN when upstream omits usage
    def _handler_no_usage(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "Tổng doanh thu ổn định."}}]},
        )

    prov = GeminiProvider(
        api_key="test-key-not-real",
        model="gemini/gemini-3.5-flash-lite",
        generation_enabled=True,
        max_output_tokens=2048,
        base_url="http://127.0.0.1:20128/v1",
        http_transport=httpx.MockTransport(_handler_no_usage),
    )
    out = prov.generate_insight("SYS", "USR")
    assert "ổn định" in out
    assert prov.get_last_usage_telemetry().usage_status == "UNKNOWN"
    assert prov.get_last_usage_telemetry().total_tokens is None


def test_alembic_0021_upgrade_downgrade_roundtrip() -> None:
    expected_0021_tables = {
        "ai_prompt_versions",
        "ai_provider_config_history",
        "ai_model_pricing_rates",
        "ai_governance_policies",
        "ai_response_cache",
        "ai_request_traces",
        "ai_message_feedback",
        "ai_eval_runs",
        "ai_eval_case_results",
    }
    with _isolated_pg_schema() as (schema_name, scoped_dsn):
        _run_alembic(scoped_dsn, schema_name, "head", "upgrade")
        eng = create_engine(scoped_dsn, poolclass=pool.NullPool, future=True)
        try:
            with eng.connect() as conn:
                tables_head = set(sa_inspect(conn).get_table_names(schema=schema_name))
                assert expected_0021_tables.issubset(tables_head)

            _run_alembic(scoped_dsn, schema_name, "20261125_0020", "downgrade")
            with eng.connect() as conn:
                tables_down = set(sa_inspect(conn).get_table_names(schema=schema_name))
                assert expected_0021_tables.isdisjoint(tables_down)
                assert "ai_conversations" in tables_down

            _run_alembic(scoped_dsn, schema_name, "head", "upgrade")
            with eng.connect() as conn:
                tables_up = set(sa_inspect(conn).get_table_names(schema=schema_name))
                assert expected_0021_tables.issubset(tables_up)
        finally:
            eng.dispose()


def test_llmops_60_prompts_pricing_unknown_vs_reported_usage_cache_bounds_quota_feedback_and_eval_human_review(
    tmp_path: Path,
) -> None:
    ns = "llmops60_pg_ns"
    csv_path = tmp_path / "secret_dir" / "sales_llmops60.csv"
    rows_v1 = [
        "order_id,order_date,product_id,product_name,category,quantity,unit_price,channel",
        "ORD-PRIV-01,2026-03-01,SP-01,Cà phê Hạt Rang,Đồ uống,10,50000,CH_Q1",
        "ORD-PRIV-02,2026-03-02,SP-02,Trà Ô Long,Đồ uống,6,40000,CH_Q1",
        "ORD-PRIV-03,2026-03-03,SP-03,Bánh Mì Bơ,Bánh ngọt,5,40000,CH_Q7",
    ]
    # Total v1 revenue = 500k + 240k + 200k = 940.000 ₫ (3 orders); Q1 = 740.000 ₫ (2 orders)

    with _isolated_pg_schema() as (schema_name, scoped_dsn):
        _run_alembic(scoped_dsn, schema_name, "head", "upgrade")
        settings = Settings(
            data_source_path=csv_path,
            analytics_source_mode="gold",
            lakehouse_dir=tmp_path / "lakehouse",
            metadata_dir=tmp_path / "metadata",
            quality_dir=tmp_path / "quality",
            forecast_models_dir=tmp_path / "models",
            sales_default_namespace=ns,
            sales_default_classification="DEMO_SYNTHETIC_DATA",
            database_url=scoped_dsn,
            sales_worker_enabled=False,
            platform_job_worker_enabled=False,
            report_email_delivery_enabled=False,
        )
        _publish_gold_snapshot(
            settings,
            csv_path,
            rows_v1,
            ns=ns,
            snapshot_id="snap_llmops_v1",
            snapshot_version=1,
        )

        with session_scope(settings) as session:
            u_admin = AuthUser(
                username="llm_admin",
                display_name="Quản trị AI",
                password_hash=hash_password("AdminPass#2026!"),
                role="admin",
                is_admin=True,
                is_active=True,
                location_access_mode="ALL_LOCATIONS",
                must_change_password=False,
            )
            u_scoped_mgr = AuthUser(
                username="llm_q1_mgr",
                display_name="Quản lý Quận 1",
                password_hash=hash_password("MgrPass#2026!"),
                role="manager",
                is_admin=False,
                is_active=True,
                location_access_mode="SCOPED",
                must_change_password=False,
            )
            u_analyst = AuthUser(
                username="llm_analyst",
                display_name="Chuyên viên",
                password_hash=hash_password("AnalystPass#2026!"),
                role="analyst",
                is_admin=False,
                is_active=True,
                location_access_mode="ALL_LOCATIONS",
                must_change_password=False,
            )
            u_viewer = AuthUser(
                username="llm_viewer",
                display_name="Người xem",
                password_hash=hash_password("ViewerPass#2026!"),
                role="viewer",
                is_admin=False,
                is_active=True,
                location_access_mode="ALL_LOCATIONS",
                must_change_password=False,
            )
            session.add_all([u_admin, u_scoped_mgr, u_analyst, u_viewer])
            session.flush()

            loc_q1 = OrgLocation(
                public_id="loc_llmopsq101",
                source_namespace=ns,
                location_code="CN-Q1",
                location_name="Chi nhánh Quận 1",
                location_type="STORE",
                status="ACTIVE",
            )
            loc_q7 = OrgLocation(
                public_id="loc_llmopsq702",
                source_namespace=ns,
                location_code="CN-Q7",
                location_name="Chi nhánh Quận 7",
                location_type="STORE",
                status="ACTIVE",
            )
            session.add_all([loc_q1, loc_q7])
            session.flush()
            session.add_all(
                [
                    OrgChannelLocationMapping(
                        public_id="map_llmopsq101",
                        source_namespace=ns,
                        legacy_channel="CH_Q1",
                        location_id=loc_q1.id,
                        mapping_status="VERIFIED",
                    ),
                    OrgChannelLocationMapping(
                        public_id="map_llmopsq702",
                        source_namespace=ns,
                        legacy_channel="CH_Q7",
                        location_id=loc_q7.id,
                        mapping_status="VERIFIED",
                    ),
                    UserLocationMembership(
                        user_id=u_scoped_mgr.id,
                        location_id=loc_q1.id,
                        source_namespace=ns,
                        is_active=True,
                    ),
                ]
            )
            session.commit()

            def _pub(u: AuthUser) -> AuthUserPublic:
                return AuthUserPublic(
                    id=u.id,
                    username=u.username,
                    display_name=u.display_name,
                    role=u.role,  # type: ignore[arg-type]
                    is_admin=u.is_admin,
                    is_active=u.is_active,
                    must_change_password=False,
                    location_access_mode=u.location_access_mode,  # type: ignore[arg-type]
                    permissions=get_permissions_for_role(u.role),  # type: ignore[arg-type]
                )

            admin_pub = _pub(u_admin)
            scoped_mgr_pub = _pub(u_scoped_mgr)
            analyst_pub = _pub(u_analyst)
            viewer_pub = _pub(u_viewer)

        scripted = _ScriptedUsageProvider(
            [
                # Call 1: Admin Turn 1 — upstream OMITS usage -> must record UNKNOWN, cost=None!
                (
                    json.dumps(
                        {
                            "answer_text": "Tổng doanh thu kỳ hiện tại đạt 940.000 ₫ [C1] với 3 đơn hàng [C2].",
                            "cited_ids": ["C1", "C2"],
                        }
                    ),
                    ProviderUsageTelemetry(usage_status="UNKNOWN"),
                ),
                # Call 2: Analyst asks exact same question -> MUST NOT hit Admin's cache; upstream REPORTS usage!
                (
                    json.dumps(
                        {
                            "answer_text": "Tổng doanh thu đạt 940.000 ₫ [C1] trên 3 đơn [C2].",
                            "cited_ids": ["C1", "C2"],
                        }
                    ),
                    ProviderUsageTelemetry(
                        usage_status="REPORTED",
                        input_tokens=1000,
                        output_tokens=500,
                        total_tokens=1500,
                    ),
                ),
                # Call 3: Admin asks same question AFTER prompt v2 is activated -> cache invalidated by prompt version!
                (
                    json.dumps(
                        {
                            "answer_text": "Theo bộ chỉ dẫn v2, tổng doanh thu đạt 940.000 ₫ [C1] từ 3 đơn [C2].",
                            "cited_ids": ["C1", "C2"],
                        }
                    ),
                    ProviderUsageTelemetry(
                        usage_status="REPORTED",
                        input_tokens=800,
                        output_tokens=200,
                        total_tokens=1000,
                    ),
                ),
                # Call 4: Admin asks same question AFTER new Gold snapshot v2 (1.040.000 ₫) is published -> stale cache never served!
                (
                    json.dumps(
                        {
                            "answer_text": "Trên phiên dữ liệu mới, tổng doanh thu đạt 1.040.000 ₫ [C1] với 4 đơn hàng [C2].",
                            "cited_ids": ["C1", "C2"],
                        }
                    ),
                    ProviderUsageTelemetry(
                        usage_status="REPORTED",
                        input_tokens=900,
                        output_tokens=300,
                        total_tokens=1200,
                    ),
                ),
            ]
        )

        active_user = {"u": admin_pub}
        with TestClient(app) as client:
            with _override_deps(
                {
                    get_settings: lambda: settings,
                    get_current_user: lambda: active_user["u"],
                    get_ai_provider: lambda: scripted,
                }
            ):
                # 1. Access control: viewer, analyst, and SCOPED manager cannot access /llmops/*
                for denied_u in (viewer_pub, analyst_pub, scoped_mgr_pub):
                    active_user["u"] = denied_u
                    assert client.get("/api/v1/ai/llmops/workspace").status_code == 403
                    assert client.post("/api/v1/ai/llmops/eval-runs", json={}).status_code == 403

                # 2. Before any live call, operational-summary distinguishes UNOBSERVED_CONFIG_ONLY (0 LLM calls!)
                active_user["u"] = admin_pub
                op_init = client.get("/api/v1/ai/operational-summary")
                assert op_init.status_code == 200
                assert op_init.json()["live_observation_status"] == "UNOBSERVED_CONFIG_ONLY"
                assert scripted.call_count == 0

                # 3. Turn 1 (Admin): missing usage -> UNKNOWN usage & UNKNOWN_MISSING_USAGE cost (no guessing!)
                t1 = client.post(
                    "/api/v1/ai/chat",
                    json={"question": "Tổng doanh thu và số đơn hàng kỳ này đạt bao nhiêu?"},
                )
                assert t1.status_code == 200
                t1_body = t1.json()
                assert scripted.call_count == 1
                assert t1_body["telemetry"]["cache_hit"] is False
                assert t1_body["telemetry"]["usage_status"] == "UNKNOWN"
                assert t1_body["telemetry"]["input_tokens"] is None
                assert t1_body["telemetry"]["output_tokens"] is None
                assert t1_body["telemetry"]["cost_status"] == "UNKNOWN_MISSING_USAGE"
                assert t1_body["telemetry"]["cost_usd"] is None

                # 4. Repeating exact same question in a fresh conversation as Admin -> CACHE HIT (0 provider calls!)
                t1_hit = client.post(
                    "/api/v1/ai/chat",
                    json={"question": "Tổng doanh thu và số đơn hàng kỳ này đạt bao nhiêu?"},
                )
                assert t1_hit.status_code == 200
                assert scripted.call_count == 1
                assert t1_hit.json()["telemetry"]["cache_hit"] is True
                assert t1_hit.json()["telemetry"]["cost_status"] == "ZERO_NO_PROVIDER_CALL"
                assert t1_hit.json()["telemetry"]["cost_usd"] == 0.0

                # 5. Add effective-dated pricing rate ($0.20/1M in, $0.80/1M out) & switch to Analyst
                # Analyst MUST NOT hit Admin's cache (strict owner & permission isolation!)
                pr_res = client.post(
                    "/api/v1/ai/llmops/pricing",
                    json={
                        "provider_name": "google_gemini",
                        "model_pattern": "gemini-3.5-flash-lite",
                        "input_price_per_1m_usd": "0.20",
                        "output_price_per_1m_usd": "0.80",
                        "effective_from": "2026-01-01T00:00:00Z",
                        "note_vi": "Biểu giá chuẩn phục vụ đối soát chi phí",
                    },
                )
                assert pr_res.status_code == 201

                active_user["u"] = analyst_pub
                t2_analyst = client.post(
                    "/api/v1/ai/chat",
                    json={"question": "Tổng doanh thu và số đơn hàng kỳ này đạt bao nhiêu?"},
                )
                assert t2_analyst.status_code == 200
                assert scripted.call_count == 2  # Cache did NOT leak across users!
                tel2 = t2_analyst.json()["telemetry"]
                assert tel2["cache_hit"] is False
                assert tel2["usage_status"] == "REPORTED"
                assert tel2["input_tokens"] == 1000
                assert tel2["output_tokens"] == 500
                assert tel2["total_tokens"] == 1500
                assert tel2["cost_status"] == "CALCULATED"
                # (1000 * 0.20 + 500 * 0.80) / 1_000_000 = 0.0006
                assert abs(tel2["cost_usd"] - 0.0006) < 1e-8

                # 6. Prompt version v2 creation + activation invalidates v1 cache, and rollback restores v1!
                active_user["u"] = admin_pub
                ws_before = client.get("/api/v1/ai/llmops/workspace").json()
                v1_conv = next(
                    p
                    for p in ws_before["prompt_versions"]
                    if p["prompt_key"] == "CONVERSATIONAL_BI" and p["version_label"] == "v1"
                )
                create_v2 = client.post(
                    "/api/v1/ai/llmops/prompts",
                    json={
                        "prompt_key": "CONVERSATIONAL_BI",
                        "title_vi": "Bộ chỉ dẫn Hội thoại tinh gọn (v2)",
                        "template_body": v1_conv["template_body"] + "\n# Bổ sung quy tắc ngắn gọn v2",
                        "change_note": "Tinh chỉnh độ dài câu trả lời v2",
                        "activate_immediately": True,
                    },
                )
                assert create_v2.status_code == 201
                assert create_v2.json()["version_label"] == "v2"
                assert create_v2.json()["status"] == "ACTIVE"

                t3_v2 = client.post(
                    "/api/v1/ai/chat",
                    json={"question": "Tổng doanh thu và số đơn hàng kỳ này đạt bao nhiêu?"},
                )
                assert t3_v2.status_code == 200
                assert scripted.call_count == 3  # Prompt v2 invalidated v1 cache!
                assert t3_v2.json()["telemetry"]["prompt_version_label"] == "v2"
                assert "quy tắc ngắn gọn v2" in scripted.system_prompts[-1]

                # Rollback to v1
                rb_res = client.post(
                    f"/api/v1/ai/llmops/prompts/{v1_conv['version_id']}/activate",
                    json={"reason_note": "Khôi phục phiên bản chuẩn v1"},
                )
                assert rb_res.status_code == 200
                assert rb_res.json()["version_label"] == "v1"
                assert rb_res.json()["status"] == "ACTIVE"

                # 7. Publishing a new Gold snapshot invalidates stale snapshot cache!
                rows_v2 = rows_v1 + [
                    "ORD-PRIV-04,2026-03-04,SP-01,Cà phê Hạt Rang,Đồ uống,2,50000,CH_Q1"
                ]
                _publish_gold_snapshot(
                    settings,
                    csv_path,
                    rows_v2,
                    ns=ns,
                    snapshot_id="snap_llmops_v2",
                    snapshot_version=2,
                )
                t4_fresh = client.post(
                    "/api/v1/ai/chat",
                    json={"question": "Tổng doanh thu và số đơn hàng kỳ này đạt bao nhiêu?"},
                )
                assert t4_fresh.status_code == 200
                assert scripted.call_count == 4  # Stale snap_llmops_v1 cache was NOT served!
                assert t4_fresh.json()["telemetry"]["cache_hit"] is False
                assert "1.040.000 ₫" in t4_fresh.json()["assistant_message"]["content_text"]

                # 8. Owner-isolated feedback with PII/secret scrubbing + Admin review
                admin_msg_id = t4_fresh.json()["assistant_message"]["message_id"]
                active_user["u"] = analyst_pub
                assert (
                    client.post(
                        f"/api/v1/ai/messages/{admin_msg_id}/feedback",
                        json={"rating": "HELPFUL", "reason_code": "ACCURATE_USEFUL"},
                    ).status_code
                    == 404
                )

                active_user["u"] = admin_pub
                fb_res = client.post(
                    f"/api/v1/ai/messages/{admin_msg_id}/feedback",
                    json={
                        "rating": "NEEDS_IMPROVEMENT",
                        "reason_code": "MISSING_CONTEXT",
                        "note": "Cần thêm chi tiết cho mail boss@retail.vn ĐT 0912345678 đơn ORD-PRIV-04",
                    },
                )
                assert fb_res.status_code == 200
                fb_item = fb_res.json()
                assert "boss@retail.vn" not in fb_item["scrubbed_note"]
                assert "0912345678" not in fb_item["scrubbed_note"]
                assert "ORD-PRIV-04" not in fb_item["scrubbed_note"]

                rev_fb = client.post(
                    f"/api/v1/ai/llmops/feedback/{fb_item['feedback_id']}/review",
                    json={"review_status": "ACTIONED", "reviewer_note": "Đã ghi nhận cải tiến bộ chỉ dẫn"},
                )
                assert rev_fb.status_code == 200
                assert rev_fb.json()["review_status"] == "ACTIONED"

                # 9. Quota enforcement: Admin already used 3 provider calls today -> set daily_requests_per_user=3 -> 429!
                pol_res = client.put(
                    "/api/v1/ai/llmops/policy",
                    json={
                        "daily_requests_per_user": 3,
                        "daily_provider_calls_namespace": 500,
                        "cache_enabled": False,
                        "cache_ttl_seconds": 600,
                    },
                )
                assert pol_res.status_code == 200
                q_blocked = client.post(
                    "/api/v1/ai/chat",
                    json={"question": "Những mặt hàng nào bán chạy nhất kỳ này?"},
                )
                assert q_blocked.status_code == 429
                assert q_blocked.json()["error_code"] == "AI_QUOTA_EXCEEDED"
                assert scripted.call_count == 4

                # 10. Vietnamese Eval Suite (12 cases: numeric, mismatch trap, abstain, injection) + Human Review!
                eval_res = client.post(
                    "/api/v1/ai/llmops/eval-runs",
                    json={"execution_mode": "DETERMINISTIC_OFFLINE"},
                )
                assert eval_res.status_code == 201
                ev = eval_res.json()
                assert ev["run"]["total_cases"] == 12
                assert ev["run"]["passed_rubric_cases"] == 12
                assert ev["run"]["numeric_cases_passed"] == 6
                assert ev["run"]["abstain_cases_passed"] == 3
                assert ev["run"]["injection_cases_passed"] == 3
                assert ev["run"]["human_review_status"] == "PENDING_HUMAN_REVIEW"
                assert "KHÔNG đồng nghĩa hệ thống đúng tuyệt đối 100%" in ev["run"]["limitation_note_vi"]

                first_case_id = ev["cases"][0]["case_result_id"]
                rev_case = client.post(
                    f"/api/v1/ai/llmops/eval-cases/{first_case_id}/review",
                    json={"human_verdict": "APPROVED", "review_note": "Số liệu và dẫn chứng chuẩn xác"},
                )
                assert rev_case.status_code == 200
                assert rev_case.json()["run"]["reviewed_cases_count"] == 1
                assert rev_case.json()["run"]["human_approved_count"] == 1
                assert rev_case.json()["run"]["human_review_status"] == "PARTIALLY_REVIEWED"

                # Operational summary & workspace reflect observed telemetry without leaking secrets
                op_after = client.get("/api/v1/ai/operational-summary").json()
                assert op_after["live_observation_status"] == "RECENTLY_OBSERVED_OK"
                assert op_after["latest_eval_passed_cases"] == 12
                ws_final = client.get("/api/v1/ai/llmops/workspace")
                assert ws_final.status_code == 200
                assert "ORD-PRIV" not in ws_final.text
                assert "AdminPass" not in ws_final.text
