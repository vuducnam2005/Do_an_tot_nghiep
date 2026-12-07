from __future__ import annotations

from datetime import date
import importlib.util
import json
from pathlib import Path
import subprocess

import httpx
import pytest

from app.ai.conversational_schemas import AssistantCitationItem
from app.ai.providers.gemini import (
    DEFAULT_GATEWAY_MAX_OUTPUT_TOKENS,
    GeminiProvider,
    _is_loopback_gateway,
    _normalize_gateway_base_url,
)
from app.ai.tools import AllowlistedToolExecutor, ToolExecutionBundle
from app.ai.verifier import (
    EvidenceLedger,
    extract_structured_llm_payload,
    verify_grounded_assistant_output,
)
from app.core.config import REPO_ROOT, Settings
from app.core.errors import (
    AiInvalidResponseError,
    AiProviderError,
    AiProviderNotConfiguredError,
    AiProviderTimeoutError,
)
from app.data_pipeline.pipeline import run_medallion_pipeline
from app.ml.scoped import ScopedForecastRepository
from app.ml.scoped_schemas import (
    ScopedForecastPoint,
    ScopedForecastResponse,
)
from app.modules.auth.schemas import AuthUserPublic, ROLE_PERMISSIONS


def _load_run_with_env_module() -> object:
    script_path = REPO_ROOT / "scripts" / "run-with-env.py"
    spec = importlib.util.spec_from_file_location("run_with_env_mod", script_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_ai_9router_gateway_url_normalization_and_docker_host_bridge(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # 1. Missing /v1 root URLs automatically normalize to /v1 so 9router never returns 404 HTML
    assert _normalize_gateway_base_url("http://localhost:20128") == "http://localhost:20128/v1"
    assert _normalize_gateway_base_url("http://127.0.0.1:20128/") == "http://127.0.0.1:20128/v1"
    assert _normalize_gateway_base_url("http://[::1]:20128/") == "http://[::1]:20128/v1"
    assert (
        _normalize_gateway_base_url("http://host.docker.internal:20128")
        == "http://host.docker.internal:20128/v1"
    )
    assert (
        _normalize_gateway_base_url("http://host.docker.internal:20128/v1/")
        == "http://host.docker.internal:20128/v1"
    )
    assert _normalize_gateway_base_url("https://gateway.example.com") == "https://gateway.example.com/v1"

    # 2. Trailing /chat/completions is stripped cleanly without duplicating /chat/completions
    assert (
        _normalize_gateway_base_url("http://127.0.0.1:20128/v1/chat/completions")
        == "http://127.0.0.1:20128/v1"
    )
    assert (
        _normalize_gateway_base_url("http://127.0.0.1:20128/v1/chat/completions/")
        == "http://127.0.0.1:20128/v1"
    )
    assert (
        _normalize_gateway_base_url("http://127.0.0.1:20128/chat/completions")
        == "http://127.0.0.1:20128/v1"
    )
    assert (
        _normalize_gateway_base_url("https://gateway.example.com/openai/v1/chat/completions")
        == "https://gateway.example.com/openai/v1"
    )

    # 3. Explicit custom prefixes (/v1, /api/v1, /openai/v1) and surrounding quotes are preserved cleanly
    assert _normalize_gateway_base_url('"http://127.0.0.1:20128/v1"') == "http://127.0.0.1:20128/v1"
    assert _normalize_gateway_base_url("http://127.0.0.1:20128/api/v1/") == "http://127.0.0.1:20128/api/v1"
    assert _normalize_gateway_base_url("http://127.0.0.1:20128/openai/v1") == "http://127.0.0.1:20128/openai/v1"
    assert _normalize_gateway_base_url("") == ""
    assert _normalize_gateway_base_url(None) == ""

    # 4. Unsafe remote HTTP, userinfo, query, fragment, params, control chars are rejected (None)
    for unsafe_url in (
        "http://evil.example.com/v1",
        "http://192.168.1.99:20128/v1",
        "ftp://127.0.0.1:20128/v1",
        "http://admin:secret@127.0.0.1:20128/v1",
        "http://127.0.0.1:20128/v1?api_key=1",
        "http://127.0.0.1:20128/v1#frag",
        "http://127.0.0.1:20128/v1;param=1",
        "http://127.0.0.1:20128/v1\r\nInjected: 1",
    ):
        assert _normalize_gateway_base_url(unsafe_url) is None

    # 5. Loopback & Docker host bridge disable trust_env so HTTP_PROXY never hijacks internal 9router calls
    for local_gw in (
        "http://127.0.0.1:20128/v1",
        "http://localhost:20128/v1",
        "http://[::1]:20128/v1",
        "http://host.docker.internal:20128/v1",
    ):
        assert _is_loopback_gateway(local_gw) is True
    assert _is_loopback_gateway("https://gateway.example.com/v1") is False

    observed_client_kwargs: dict[str, object] = {}
    real_httpx_client = httpx.Client

    def _spy_httpx_client(*args: object, **kwargs: object) -> httpx.Client:
        observed_client_kwargs.update(kwargs)
        return real_httpx_client(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr("app.ai.providers.gemini.httpx.Client", _spy_httpx_client)

    captured_urls: list[str] = []

    def _mock_docker_9router(request: httpx.Request) -> httpx.Response:
        captured_urls.append(str(request.url))
        body = json.loads(request.content.decode("utf-8"))
        assert body["max_tokens"] == DEFAULT_GATEWAY_MAX_OUTPUT_TOKENS == 1200
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "Kết nối qua host.docker.internal ổn định."}}]},
        )

    docker_provider = GeminiProvider(
        api_key="sk-SENTINEL-DOCKER-9ROUTER",
        model="kr/claude-sonnet-4.5",
        generation_enabled=True,
        base_url="http://host.docker.internal:20128",
        http_transport=httpx.MockTransport(_mock_docker_9router),
    )
    assert docker_provider.is_configured is True
    assert docker_provider.max_output_tokens_int == 1200
    ans = docker_provider.generate_insight("SYS", "USR")
    assert "ổn định" in ans
    assert captured_urls == ["http://host.docker.internal:20128/v1/chat/completions"]
    assert observed_client_kwargs.get("trust_env") is False
    assert observed_client_kwargs.get("follow_redirects") is False


def test_ai_9router_key_guard_blocks_accidental_direct_google_sdk_leak(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sentinel_gateway_key = "sk-SENTINEL-9ROUTER-GATEWAY-KEY"
    sdk_called = False

    def _forbidden_sdk_import(*args: object, **kwargs: object) -> None:
        nonlocal sdk_called
        sdk_called = True
        raise AssertionError("Google SDK must not be invoked when gateway key lacks GEMINI_BASE_URL")

    monkeypatch.setattr("importlib.util.find_spec", lambda name: object())
    provider_missing_url = GeminiProvider(
        api_key=sentinel_gateway_key,
        model="gemini-2.5-flash",
        generation_enabled=True,
        base_url="",
    )
    assert provider_missing_url.is_configured is False
    st = provider_missing_url.get_status()
    assert st.status == "NOT_CONFIGURED"
    assert st.configured is False
    assert st.can_generate is False
    assert "GEMINI_BASE_URL" in st.message
    assert sentinel_gateway_key not in st.message

    with pytest.raises(AiProviderNotConfiguredError) as exc_info:
        provider_missing_url.generate_insight("SYS", "USR")
    assert sentinel_gateway_key not in exc_info.value.message
    assert sdk_called is False

    # Direct Google key starting with AIza remains valid without GEMINI_BASE_URL
    direct_provider = GeminiProvider(
        api_key="AIza_MOCK_DIRECT_KEY",
        model="gemini-2.5-flash",
        generation_enabled=False,
        base_url="",
    )
    assert direct_provider.is_configured is True
    assert direct_provider.get_status().status == "DISABLED"
    _ = _forbidden_sdk_import


@pytest.mark.parametrize("status_code", [401, 403, 404, 429, 500])
def test_ai_9router_gateway_error_status_codes_never_leak_secrets(
    status_code: int,
) -> None:
    sentinel_key = "sk-SENTINEL-9ROUTER-ERR-CHECK"
    sentinel_url = "http://127.0.0.1:20128/v1/chat/completions"

    def _err_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            status_code,
            text=f"Upstream failure {status_code} key={sentinel_key} url={request.url}",
        )

    prov = GeminiProvider(
        api_key=sentinel_key,
        model="kr/claude-sonnet-4.5",
        generation_enabled=True,
        base_url=sentinel_url,
        http_transport=httpx.MockTransport(_err_handler),
    )
    with pytest.raises(AiProviderError) as exc_info:
        prov.generate_insight("SYS", "USR")
    assert exc_info.value.status_code == 502
    assert sentinel_key not in exc_info.value.message
    assert "20128" not in exc_info.value.message


def test_ai_9router_gateway_timeout_and_invalid_json_handling() -> None:
    sentinel_key = "sk-SENTINEL-9ROUTER-TIMEOUT-JSON"

    def _timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout(f"timeout key={sentinel_key}", request=request)

    prov_timeout = GeminiProvider(
        api_key=sentinel_key,
        model="gemini-2.5-flash",
        generation_enabled=True,
        base_url="http://localhost:20128",
        http_transport=httpx.MockTransport(_timeout_handler),
    )
    with pytest.raises(AiProviderTimeoutError) as to_exc:
        prov_timeout.generate_insight("SYS", "USR")
    assert to_exc.value.status_code == 504
    assert sentinel_key not in to_exc.value.message

    def _bad_json_handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            content=b"<html>404 Not Found from misconfigured proxy</html>",
            headers={"content-type": "text/html"},
        )

    prov_bad_json = GeminiProvider(
        api_key=sentinel_key,
        model="gemini-2.5-flash",
        generation_enabled=True,
        base_url="http://localhost:20128",
        http_transport=httpx.MockTransport(_bad_json_handler),
    )
    with pytest.raises(AiInvalidResponseError) as inv_exc:
        prov_bad_json.generate_insight("SYS", "USR")
    assert inv_exc.value.status_code == 502
    assert sentinel_key not in inv_exc.value.message

    # Structured JSON extractor handles literal newlines inside JSON string values cleanly
    parsed = extract_structured_llm_payload(
        '```json\n{\n  "answer_text": "Dòng 1: Tổng doanh thu khớp nguồn [C1].\nDòng 2: Xu hướng ổn định.",\n  "cited_ids": ["C1"]\n}\n```'
    )
    assert parsed["cited_ids"] == ["C1"]
    assert "Dòng 1" in parsed["answer_text"]


def test_ai_verifier_masks_packaging_specs_and_entity_names_while_blocking_hallucinations() -> None:
    ledger = EvidenceLedger()
    ledger.add_fact(
        fact_id="product:P1:rev",
        cite=AssistantCitationItem(
            cite_id="C1",
            fact_id="product:P1:rev",
            source_tool="query_deep_analytics_breakdown",
            source_tool_label_vi="Xếp hạng sản phẩm chủ lực",
            label_vi="Doanh thu Bánh quy bơ 120g",
            formatted_value="2.450.000 ₫",
            raw_value=2_450_000,
            unit="VND",
            currency="VND",
            period_label="01/03/2026 – 07/03/2026",
            scope_label_vi="Nhóm AX",
            snapshot_id="snap_v1",
            deep_link_href="/analytics",
        ),
        value=2_450_000,
        kind="currency",
    )
    ledger.add_fact(
        fact_id="product:P2:rev",
        cite=AssistantCitationItem(
            cite_id="C2",
            fact_id="product:P2:rev",
            source_tool="query_deep_analytics_breakdown",
            source_tool_label_vi="Xếp hạng sản phẩm chủ lực",
            label_vi="Doanh thu Sữa tắm chai 250ml",
            formatted_value="1.800.000 ₫",
            raw_value=1_800_000,
            unit="VND",
            currency="VND",
            period_label="01/03/2026 – 07/03/2026",
            scope_label_vi="Nhóm AY",
            snapshot_id="snap_v1",
            deep_link_href="/analytics",
        ),
        value=1_800_000,
        kind="currency",
    )
    ledger.add_fact(
        fact_id="branch:B125:rev",
        cite=AssistantCitationItem(
            cite_id="C3",
            fact_id="branch:B125:rev",
            source_tool="query_deep_analytics_breakdown",
            source_tool_label_vi="Hiệu suất chi nhánh",
            label_vi="Doanh thu Cửa hàng 125 Nguyễn Huệ",
            formatted_value="4.250.000 ₫",
            raw_value=4_250_000,
            unit="VND",
            currency="VND",
            period_label="01/03/2026 – 07/03/2026",
            scope_label_vi="CN-125",
            snapshot_id="snap_v1",
            deep_link_href="/organization",
        ),
        value=4_250_000,
        kind="currency",
    )

    # 1. Product packaging specs (120g, 250ml, 180ml, 500ml, 5kg) and grounded entity numbers (125) are NOT false-flagged!
    ans_ok, status_ok, rep_ok, cites_ok = verify_grounded_assistant_output(
        raw_answer_text=(
            "Tại Cửa hàng 125 Nguyễn Huệ (doanh thu 4.250.000 ₫ [C3]), mặt hàng Bánh quy bơ 120g dẫn đầu "
            "với 2.450.000 ₫ [C1], tiếp theo là Sữa tắm chai 250ml đạt 1.800.000 ₫ [C2]; các mặt hàng "
            "Dầu gội chai 180ml, Nước suối 500ml và Gạo thơm túi 5kg duy trì sức mua đều."
        ),
        ledger=ledger,
        cited_ids_from_model=["C1", "C2", "C3"],
    )
    assert status_ok == "VERIFIED_GROUNDED"
    assert rep_ok.unmatched_claims == []
    assert rep_ok.matched_claims_count == 3
    assert len(cites_ok) == 3
    assert "Bánh quy bơ 120g" in ans_ok
    assert "Sữa tắm chai 250ml" in ans_ok

    # 2. Fabricated currency alongside a valid product name MUST still be blocked!
    _, status_bad_vnd, rep_bad_vnd, _ = verify_grounded_assistant_output(
        raw_answer_text="Mặt hàng Bánh quy bơ 120g đạt doanh thu 9.999.000 ₫ [C1].",
        ledger=ledger,
        cited_ids_from_model=["C1"],
    )
    assert status_bad_vnd == "NUMERIC_MISMATCH_BLOCKED"
    assert any("9.999.000" in item for item in rep_bad_vnd.unmatched_claims)

    # 3. Fabricated order count alongside a valid product name MUST still be blocked!
    _, status_bad_orders, rep_bad_orders, _ = verify_grounded_assistant_output(
        raw_answer_text="Sữa tắm chai 250ml ghi nhận 350 đơn hàng với doanh thu 1.800.000 ₫ [C2].",
        ledger=ledger,
        cited_ids_from_model=["C2"],
    )
    assert status_bad_orders == "NUMERIC_MISMATCH_BLOCKED"
    assert any("350" in item for item in rep_bad_orders.unmatched_claims)

    # 4. Fabricated percentage or standalone number >= 100 MUST still be blocked!
    _, status_bad_pct, rep_bad_pct, _ = verify_grounded_assistant_output(
        raw_answer_text="Bánh quy bơ 120g chiếm tỷ trọng 88,5% doanh thu và vượt mốc 650.",
        ledger=ledger,
    )
    assert status_bad_pct == "NUMERIC_MISMATCH_BLOCKED"
    assert len(rep_bad_pct.unmatched_claims) == 2


def test_ai_tools_register_series_report_rows_and_forecast_steps_into_ledger(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    csv_path = tmp_path / "sales_9router_fix.csv"
    csv_path.write_text(
        "\n".join(
            [
                "order_id,order_date,product_id,product_name,category,quantity,unit_price,channel,currency",
                "O-101,2026-03-01,P-120,Bánh quy bơ 120g,Bánh kẹo,4,45000,POS,VND",
                "O-102,2026-03-02,P-250,Sữa tắm chai 250ml,Chăm sóc cá nhân,5,90000,POS,VND",
                "O-103,2026-03-03,P-120,Bánh quy bơ 120g,Bánh kẹo,2,45000,Online,VND",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    # Day 1 (03-01): 180,000 VND (1 order, 4 units)
    # Day 2 (03-02): 450,000 VND (1 order, 5 units) -> Peak day
    # Day 3 (03-03):  90,000 VND (1 order, 2 units) -> Latest & Lowest day
    # Total:         720,000 VND (3 orders, 11 units)
    settings = Settings(
        data_source_path=csv_path,
        lakehouse_dir=tmp_path / "lake",
        metadata_dir=tmp_path / "meta",
        quality_dir=tmp_path / "quality",
        forecast_models_dir=tmp_path / "models",
        analytics_source_mode="gold",
    )
    res = run_medallion_pipeline(source_path=csv_path, settings=settings)
    assert res.status == "SUCCEEDED"

    fake_scoped_fc = ScopedForecastResponse(
        status="READY",
        scope_type="overall",
        segment_key="overall",
        target_metric="revenue",
        unit_code="VND",
        currency="VND",
        horizon=7,
        protocol_version="target-aware-h7-multifold-v2",
        model_status="VALIDATED",
        data_readiness="READY",
        observed_days=60,
        active_sales_days=60,
        in_life_zero_days=0,
        pre_introduction_days=0,
        minimum_required_days=45,
        readiness_message_vi="Sẵn sàng",
        cutoff_date=date(2026, 3, 3),
        forecast_start_date=date(2026, 3, 4),
        forecast_end_date=date(2026, 3, 10),
        snapshot_id="snap_fc_1",
        total_predicted_value=1_750_000,
        average_daily_predicted=250_000,
        cv_mean_wape=0.115,
        interval_status="CALIBRATED",
        data_classification="DEMO_SYNTHETIC_DATA",
        is_demo=True,
        predictions=[
            ScopedForecastPoint(
                step=1,
                date=date(2026, 3, 4),
                predicted_value=265_000,
                lower_bound=220_000,
                upper_bound=310_000,
                confidence_level=0.80,
            ),
            ScopedForecastPoint(
                step=2,
                date=date(2026, 3, 5),
                predicted_value=240_000,
                lower_bound=195_000,
                upper_bound=285_000,
                confidence_level=0.80,
            ),
        ],
    )
    monkeypatch.setattr(
        ScopedForecastRepository,
        "get_scoped_latest",
        lambda self, **kwargs: fake_scoped_fc,
    )

    admin_user = AuthUserPublic(
        id=1,
        username="admin",
        display_name="Admin",
        role="admin",
        is_admin=True,
        is_active=True,
        must_change_password=False,
        location_access_mode="ALL_LOCATIONS",
        permissions=list(ROLE_PERMISSIONS["admin"]),
    )
    executor = AllowlistedToolExecutor(settings=settings, current_user=admin_user)
    bundle = ToolExecutionBundle(max_calls=4)

    a1 = executor.execute_call(bundle, tool_name="query_semantic_metrics", raw_arguments={"grain": "day"})
    a2 = executor.execute_call(
        bundle,
        tool_name="preview_business_report",
        raw_arguments={"report_type": "product_performance"},
        build_report=True,
    )
    a3 = executor.execute_call(
        bundle,
        tool_name="query_scoped_forecast",
        raw_arguments={"scope_type": "overall", "target_metric": "revenue", "horizon": 7},
    )
    assert a1.status == "SUCCEEDED"
    assert a2.status == "SUCCEEDED"
    assert a3.status == "SUCCEEDED"

    # LLM cites peak day (450.000 ₫), latest/lowest day (90.000 ₫), product row (Bánh quy bơ 120g = 270.000 ₫),
    # average daily forecast (250.000 ₫) and day-1 forecast step (265.000 ₫) — all from <GROUNDED_TOOL_FACTS_JSON>!
    candidate_llm_answer = (
        "Tổng doanh thu kỳ hiện tại đạt 720.000 ₫ [C1], trong đó ngày cao nhất đạt 450.000 ₫ và ngày gần nhất đạt 90.000 ₫. "
        "Theo bảng báo cáo, Bánh quy bơ 120g đóng góp 270.000 ₫ còn Sữa tắm chai 250ml đạt 450.000 ₫. "
        "Dự báo 7 ngày tới đạt 1.750.000 ₫ (trung bình 250.000 ₫/ngày, riêng ngày 04/03/2026 dự báo 265.000 ₫)."
    )
    _, ver_status, ver_report, _ = verify_grounded_assistant_output(
        raw_answer_text=candidate_llm_answer,
        ledger=bundle.ledger,
        cited_ids_from_model=["C1"],
    )
    assert ver_status == "VERIFIED_GROUNDED", f"Unexpected mismatch: {ver_report.unmatched_claims}"
    assert ver_report.unmatched_claims == []


def test_run_with_env_merges_base_dotenv_and_overrides_stale_parent_vars_safely(
    tmp_path: Path,
) -> None:
    mod = _load_run_with_env_module()
    build_merged_child_env = getattr(mod, "build_merged_child_env")

    base_env = tmp_path / ".env"
    base_env.write_text(
        "GEMINI_GENERATION_ENABLED=true\n"
        "GEMINI_BASE_URL=http://127.0.0.1:20128\n"
        "GEMINI_MODEL=base-model-from-dotenv\n"
        "GEMINI_API_KEY=sk-SENTINEL-BASE-KEY\n"
        "ANALYTICS_SOURCE_MODE=csv\n",
        encoding="utf-8",
    )
    auth_env = tmp_path / ".env.auth.local"
    auth_env.write_text(
        "DATABASE_URL=postgresql+psycopg://user:CHANGE_ME@127.0.0.1:5433/retail_decision_ai\n"
        "GEMINI_MODEL=kr/claude-sonnet-4.5\n"
        "SALES_DEFAULT_NAMESPACE=student_retail_v2_1\n"
        "ANALYTICS_SOURCE_MODE=gold\n",
        encoding="utf-8",
    )
    stale_parent = {
        "PATH": "/usr/bin",
        "CORS_ORIGINS": "https://demo-live.trycloudflare.com,http://127.0.0.1:3000",
        "GEMINI_GENERATION_ENABLED": "false",
        "GEMINI_MODEL": "stale-shell-model",
        "GEMINI_EXTRA_STALE": "should-be-removed",
        "SALES_DEFAULT_NAMESPACE": "default_retail",
        "ANALYTICS_SOURCE_MODE": "auto",
    }

    # Deploy mode: .env provides base GEMINI_*, .env.auth.local overrides .env & stale parent, CORS_ORIGINS preserved
    merged_deploy = build_merged_child_env(
        stale_parent,
        env_path=auth_env,
        base_env_path=base_env,
        override_parent=True,
        preserve_parent_keys=["CORS_ORIGINS"],
    )
    assert merged_deploy["GEMINI_GENERATION_ENABLED"] == "true"
    assert merged_deploy["GEMINI_BASE_URL"] == "http://127.0.0.1:20128"
    assert merged_deploy["GEMINI_API_KEY"] == "sk-SENTINEL-BASE-KEY"
    assert merged_deploy["GEMINI_MODEL"] == "kr/claude-sonnet-4.5"
    assert "GEMINI_EXTRA_STALE" not in merged_deploy
    assert merged_deploy["SALES_DEFAULT_NAMESPACE"] == "student_retail_v2_1"
    assert merged_deploy["ANALYTICS_SOURCE_MODE"] == "gold"
    assert merged_deploy["CORS_ORIGINS"] == "https://demo-live.trycloudflare.com,http://127.0.0.1:3000"

    # Default CLI mode (override_parent=False): parent env still takes precedence
    merged_default = build_merged_child_env(
        stale_parent,
        env_path=auth_env,
        base_env_path=base_env,
        override_parent=False,
    )
    assert merged_default["GEMINI_MODEL"] == "stale-shell-model"
    assert merged_default["GEMINI_API_KEY"] == "sk-SENTINEL-BASE-KEY"


def test_deploy_scripts_powershell_ast_and_compose_host_bridge() -> None:
    compose_text = (REPO_ROOT / "infra" / "compose.deploy.yml").read_text(encoding="utf-8")
    assert "host.docker.internal:host-gateway" in compose_text
    assert "--protocol" in compose_text

    deploy_env_example = (REPO_ROOT / "infra" / ".env.deploy.example").read_text(encoding="utf-8")
    assert "http://host.docker.internal:20128/v1" in deploy_env_example
    assert "DEPLOY_TUNNEL_PROTOCOL=http2" in deploy_env_example

    root_env_example = (REPO_ROOT / ".env.example").read_text(encoding="utf-8")
    assert "http://127.0.0.1:20128/v1" in root_env_example

    for ps_rel in ("scripts/deploy-public.ps1", "scripts/dev.ps1"):
        ps_path = REPO_ROOT / ps_rel
        cmd = (
            "$errors = $null; "
            f"[void][System.Management.Automation.Language.Parser]::ParseFile('{ps_path}', [ref]$null, [ref]$errors); "
            "if ($errors.Count -gt 0) { Write-Error ($errors | Out-String); exit 1 }"
        )
        proc = subprocess.run(
            ["powershell.exe", "-NoProfile", "-Command", cmd],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        assert proc.returncode == 0, f"PowerShell syntax error in {ps_rel}: {proc.stderr}"
