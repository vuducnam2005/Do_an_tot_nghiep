"""The assistant screen: question first, words as they are written, numbers checked before they are kept."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date
import json
from pathlib import Path

from fastapi.testclient import TestClient
import httpx
import pytest
from sqlalchemy import select

from app.ai.conversational_schemas import AssistantScopeState
from app.ai.models import AiConversation, AiConversationMessage
from app.ai.providers.gemini import GeminiProvider
from app.ai.question_scope import QuestionPlace, period_named_in, stores_named_in
from app.ai.rate_limiter import LocalAiRateLimiter, get_ai_chat_rate_limiter
from app.ai.router import get_ai_provider
from app.ai.tools import infer_scope_adjustments_from_question, plan_initial_tool_calls
from app.ai.verifier import EvidenceLedger, verify_grounded_assistant_output, without_unverified_lines
from app.core.config import Settings, get_settings
from app.core.errors import AiProviderError, AiProviderTimeoutError
from app.data_pipeline.aggregation.gold import build_and_publish_gold
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.ingestion.bronze import ingest_csv_to_bronze
from app.data_pipeline.transformation.silver import transform_bronze_to_silver
from app.db.session import session_scope
from app.main import app
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic
from app.modules.auth.service import hash_password
from app.modules.organization.models import OrgChannelLocationMapping, OrgLocation, UserLocationMembership
from tests.ai.test_assistant_35_conversational_bi import (
    _make_auth_user,
    _override_deps,
    _ScriptedAiProvider,
)
from tests.sales.test_sales_postgres_integration import SalesPgTestContext, sales_pg_env  # noqa: F401

_HN01 = "loc_live0000phoxom01"
_HN04 = "loc_live0000caugiay4"
_PLACES = [
    QuestionPlace(_HN01, "HN01", "Cơ sở Phố Xốm"),
    QuestionPlace(_HN04, "HN04", "Cơ sở Cầu Giấy"),
    QuestionPlace("loc_kho", "KHO-HN", "Kho trung tâm", is_store=False),
]
_LAST_DAY = date(2026, 12, 24)


class _StreamingProvider(_ScriptedAiProvider):
    """MOCK_FOR_TEST_ONLY: writes each scripted answer in small pieces."""

    def stream_insight(
        self, system_prompt: str, user_prompt: str, *, max_output_tokens: int | None = None
    ) -> Iterator[str]:
        answer = self.generate_insight(system_prompt, user_prompt, max_output_tokens=max_output_tokens)
        for start in range(0, len(answer), 7):
            yield answer[start : start + 7]


def _gateway(handler: object) -> GeminiProvider:
    return GeminiProvider(
        api_key="test-only-key",
        model="test-model",
        generation_enabled=True,
        base_url="http://127.0.0.1:9/v1",
        http_transport=httpx.MockTransport(handler),  # type: ignore[arg-type]
    )


def test_gateway_stream_yields_pieces_and_reports_usage() -> None:
    asked: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        asked.append(json.loads(request.content))
        chunks = [
            {"choices": [{"delta": {"role": "assistant"}}]},
            {"choices": [{"delta": {"content": "Doanh thu "}}]},
            {"choices": [{"delta": {"content": "tăng."}}]},
            {"choices": [{"delta": {}}], "usage": {"prompt_tokens": 11, "completion_tokens": 3, "total_tokens": 14}},
        ]
        body = "".join(f"data: {json.dumps(chunk, ensure_ascii=False)}\n\n" for chunk in chunks) + "data: [DONE]\n\n"
        return httpx.Response(200, headers={"content-type": "text/event-stream"}, content=body.encode())

    provider = _gateway(handler)
    assert list(provider.stream_insight("s", "u", max_output_tokens=50)) == ["Doanh thu ", "tăng."]
    assert asked[0]["stream"] is True and asked[0]["max_tokens"] == 50
    usage = provider.get_last_usage_telemetry()
    assert (usage.usage_status, usage.input_tokens, usage.output_tokens) == ("REPORTED", 11, 3)


@pytest.mark.parametrize(("status", "error"), [(500, AiProviderError), (504, AiProviderTimeoutError)])
def test_gateway_stream_failures_carry_no_upstream_detail(status: int, error: type[Exception]) -> None:
    provider = _gateway(lambda _request: httpx.Response(status, text="secret upstream detail"))
    with pytest.raises(error) as caught:
        list(provider.stream_insight("s", "u"))
    assert "secret" not in str(caught.value)


def test_store_and_period_are_read_from_the_question() -> None:
    def scope(question: str, base: AssistantScopeState | None = None) -> tuple[str | None, date | None, date | None]:
        found = infer_scope_adjustments_from_question(
            question, base or AssistantScopeState(), places=_PLACES, last_sales_day=_LAST_DAY
        )
        return found.location_id, found.start_date, found.end_date

    assert scope("Cơ sở Phố Xốm tuần qua lãi lỗ thế nào?") == (_HN01, date(2026, 12, 18), _LAST_DAY)
    assert scope("pho xom thang nay ban duoc bao nhieu") == (_HN01, date(2026, 12, 1), _LAST_DAY)
    assert scope("Doanh thu HN04 tháng 11") == (_HN04, date(2026, 11, 1), date(2026, 11, 30))
    # No period named: the last 30 days of sales, never the whole history
    assert scope("Doanh thu thế nào?") == (None, date(2026, 11, 25), _LAST_DAY)
    # The next question keeps the store until another one, or every store, is named
    kept = AssistantScopeState(location_id=_HN01, start_date=date(2026, 12, 18), end_date=_LAST_DAY)
    assert scope("Còn mặt hàng nào sắp hết?", kept) == (_HN01, date(2026, 12, 18), _LAST_DAY)
    assert scope("So sánh các cơ sở với nhau", kept)[0] is None
    assert scope("So sánh Phố Xốm và Cầu Giấy", kept)[0] is None

    assert period_named_in("14 ngày gần nhất", _LAST_DAY) == (date(2026, 12, 11), _LAST_DAY)
    assert period_named_in("tháng trước", _LAST_DAY) == (date(2026, 11, 1), date(2026, 11, 30))
    assert period_named_in("từ trước đến nay", _LAST_DAY) == (None, None)
    assert period_named_in("dự báo 7 ngày tới", _LAST_DAY) is None
    assert stores_named_in("Kho trung tâm còn bao nhiêu", _PLACES) == []


@pytest.mark.parametrize(
    ("question", "wanted", "unwanted"),
    [
        ("Cơ sở nào lãi nhiều nhất 30 ngày qua?", {"query_profitability_overview"}, {"query_deep_analytics_breakdown"}),
        ("So sánh 5 cơ sở giúp tôi", {"query_profitability_overview", "query_deep_analytics_breakdown"}, set()),
        ("Từng cửa hàng bán được bao nhiêu?", {"query_profitability_overview"}, set()),
        ("Lợi nhuận tháng này bao nhiêu?", {"query_profitability_overview"}, set()),
        ("Lãi suất ngân hàng là gì?", set(), {"query_profitability_overview"}),
        ("Doanh thu tuần qua?", {"query_semantic_metrics"}, {"query_profitability_overview"}),
    ],
)
def test_comparing_stores_reads_the_figures_of_each_store(question: str, wanted: set[str], unwanted: set[str]) -> None:
    planned = {
        call.tool_name
        for call in plan_initial_tool_calls(
            question=question, scope=AssistantScopeState(), origin_surface="assistant"
        )
    }
    assert wanted <= planned
    assert not unwanted & planned


def test_rounded_amounts_are_checked_too() -> None:
    ledger = EvidenceLedger()
    for value, kind in ((462_671_280, "currency"), (-12.3, "percent")):
        ledger.add_supporting_value(
            fact_id=f"f{value}", cite_id="C1", label_vi="Doanh thu", value=value, kind=kind, source_tool="t"  # type: ignore[arg-type]
        )

    def status(text: str) -> str:
        return verify_grounded_assistant_output(raw_answer_text=text, ledger=ledger)[1]

    assert status("Doanh thu khoảng 462,7 triệu đồng.") != "NUMERIC_MISMATCH_BLOCKED"
    assert status("Doanh thu khoảng 480 triệu đồng.") == "NUMERIC_MISMATCH_BLOCKED"
    assert status("Doanh thu khoảng 4,6 tỷ đồng.") == "NUMERIC_MISMATCH_BLOCKED"
    assert status("Doanh thu giảm 12,3% so với kỳ trước.") != "NUMERIC_MISMATCH_BLOCKED"

    text = "- Doanh thu **462.671.280 ₫**\n- Lợi nhuận 999.000 ₫"
    assert without_unverified_lines(text, ["999.000 ₫"]) == "- Doanh thu **462.671.280 ₫**"


def _events(body: str) -> list[tuple[str, dict[str, object]]]:
    found = []
    for block in body.split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines() if not line.startswith(":") and ": " in line)
        if "event" in lines:
            found.append((lines["event"], json.loads(lines["data"])))
    return found


@pytest.fixture()
def two_stores(
    tmp_path: Path, sales_pg_env: SalesPgTestContext  # noqa: F811
) -> tuple[Settings, AuthUserPublic, AuthUserPublic, AuthUserPublic]:
    ns = "ns_assistant_live"
    csv_path = tmp_path / "sales.csv"
    csv_path.write_text(
        "order_id,order_date,product_id,product_name,category,quantity,unit_price,channel,currency\n"
        "O-1,2026-03-01,P-01,Cà phê rang mộc,Đồ uống,3,100000,CH_1,VND\n"
        "O-2,2026-03-03,P-01,Cà phê rang mộc,Đồ uống,4,100000,CH_1,VND\n"
        "O-3,2026-03-04,P-03,Bánh quy bơ,Bánh ngọt,5,40000,CH_4,VND\n",
        encoding="utf-8",
    )
    settings = Settings(
        data_source_path=csv_path,
        analytics_source_mode="gold",
        lakehouse_dir=tmp_path / "lake",
        metadata_dir=tmp_path / "meta",
        quality_dir=tmp_path / "quality",
        forecast_models_dir=tmp_path / "models",
        sales_default_namespace=ns,
        sales_default_classification="DEMO_SYNTHETIC_DATA",
        database_url=sales_pg_env.scoped_dsn,
        sales_worker_enabled=False,
        platform_job_worker_enabled=False,
    )
    paths = PipelinePaths.from_settings(settings)
    bronze = ingest_csv_to_bronze(source_path=csv_path, paths=paths, force_new_batch=True)
    silver = transform_bronze_to_silver(bronze=bronze, paths=paths, max_rejection_rate=0.0)
    build_and_publish_gold(
        bronze=bronze,
        silver=silver,
        paths=paths,
        expected_totals=(900_000, 3, 12),
        source_namespace=ns,
        snapshot_id="snap_live_v1",
        snapshot_version=1,
        source_origin="postgresql_sales",
    )
    with session_scope(settings) as session:
        users = [
            AuthUser(
                username=name,
                display_name=name,
                password_hash=hash_password("OnlyForTests#2026"),
                role=role,
                is_admin=role == "admin",
                is_active=True,
                location_access_mode=mode,
                must_change_password=False,
            )
            for name, role, mode in (
                ("live_admin", "admin", "ALL_LOCATIONS"),
                ("live_phoxom", "branch_manager", "SCOPED"),
                ("live_other", "manager", "ALL_LOCATIONS"),
            )
        ]
        stores = [
            OrgLocation(
                public_id=public_id,
                source_namespace=ns,
                location_code=code,
                location_name=name,
                location_type="STORE",
                status="ACTIVE",
            )
            for public_id, code, name in ((_HN01, "HN01", "Cơ sở Phố Xốm"), (_HN04, "HN04", "Cơ sở Cầu Giấy"))
        ]
        session.add_all([*users, *stores])
        session.flush()
        session.add_all(
            [
                *(
                    OrgChannelLocationMapping(
                        public_id=f"map_live_{channel}",
                        source_namespace=ns,
                        legacy_channel=channel,
                        location_id=store.id,
                        mapping_status="VERIFIED",
                    )
                    for channel, store in zip(("CH_1", "CH_4"), stores, strict=True)
                ),
                UserLocationMembership(
                    user_id=users[1].id, location_id=stores[0].id, source_namespace=ns, is_active=True
                ),
            ]
        )
        public = (
            _make_auth_user(users[0].id, "live_admin", "admin"),
            _make_auth_user(users[1].id, "live_phoxom", "branch_manager", location_access_mode="SCOPED"),
            _make_auth_user(users[2].id, "live_other", "manager"),
        )
        session.commit()
    return settings, *public


@pytest.mark.postgres_integration
def test_streamed_turn_is_checked_stored_and_private(
    two_stores: tuple[Settings, AuthUserPublic, AuthUserPublic, AuthUserPublic],
) -> None:
    settings, admin, phoxom, other = two_stores
    provider = _StreamingProvider(
        [
            "Doanh thu toàn chuỗi đạt **900.000 ₫** từ 3 đơn hàng.",
            "Doanh thu Cơ sở Phố Xốm đạt **700.000 ₫**.\n- Dự kiến tháng sau đạt 99.000.000 ₫\n- Số đơn hàng: 2 đơn",
            "Doanh thu đạt 55.555.000 ₫.",
            AiProviderError(),
            "Doanh thu Cơ sở Phố Xốm đạt 700.000 ₫.",
            "Doanh thu Cơ sở Phố Xốm đạt 700.000 ₫.",
        ]
    )
    who = {"user": admin}
    limiter = LocalAiRateLimiter(max_attempts=50, max_concurrent=4)
    overrides: dict[object, object] = {
        get_settings: lambda: settings,
        get_current_user: lambda: who["user"],
        get_ai_provider: lambda: provider,
        get_ai_chat_rate_limiter: lambda: limiter,
    }

    with TestClient(app) as client, _override_deps(overrides):

        def ask(question: str, conversation: str = "new") -> list[tuple[str, dict[str, object]]]:
            response = client.post(
                f"/api/v1/ai/conversations/{conversation}/messages/stream", json={"question": question}
            )
            assert response.status_code == 200, response.text
            assert response.headers["content-type"].startswith("text/event-stream")
            assert response.headers["x-accel-buffering"] == "no"
            return _events(response.text)

        # A first question opens the conversation, and its id arrives before the first word
        events = ask("Doanh thu toàn chuỗi thế nào?")
        names = [name for name, _ in events]
        assert names[0] == "status" and names[-1] == "done" and names.count("delta") > 2
        conversation = str(events[0][1]["conversation_id"])
        written = "".join(str(data["text"]) for name, data in events if name == "delta")
        done = events[-1][1]
        assert written == "Doanh thu toàn chuỗi đạt **900.000 ₫** từ 3 đơn hàng." == done["message"]["content_text"]  # type: ignore[index]
        assert done["verification_status"] == "VERIFIED_GROUNDED"
        assert 2 <= len(done["follow_up_suggestions"]) <= 3  # type: ignore[arg-type]
        assert "đúng định dạng JSON" not in provider.prompts[0]

        # The line with an unknown number goes, the rest stays; the store came from the question
        done = ask("Cơ sở Phố Xốm bán được bao nhiêu doanh thu?", conversation)[-1][1]
        assert "99.000.000" not in done["message"]["content_text"]  # type: ignore[index]
        assert "700.000" in done["message"]["content_text"]  # type: ignore[index]
        assert _HN01 not in provider.prompts[1] and "Cơ sở Phố Xốm" in provider.prompts[1]

        # Nothing left to trust: the figures themselves are shown instead
        done = ask("Doanh thu toàn chuỗi tuần qua thế nào?", conversation)[-1][1]
        assert done["verification_status"] == "NUMERIC_MISMATCH_BLOCKED"
        assert "55.555.000" not in done["message"]["content_text"]  # type: ignore[index]
        assert "900.000" in done["message"]["content_text"]  # type: ignore[index]

        # A failed call reports an error and keeps the question; asking again does not repeat it
        assert ask("Doanh thu Phố Xốm 5 ngày qua?", conversation)[-1][0] == "error"
        assert ask("Doanh thu Phố Xốm 5 ngày qua?", conversation)[-1][0] == "done"
        with session_scope(settings) as session:
            stored = session.scalars(
                select(AiConversationMessage)
                .join(AiConversation, AiConversation.id == AiConversationMessage.conversation_id)
                .where(AiConversation.public_id == conversation)
                .order_by(AiConversationMessage.turn_index)
            ).all()
            assert [m.role for m in stored] == ["user", "assistant"] * 4
            assert [m.turn_index for m in stored] == list(range(1, 9))

        # A greeting costs no model call
        calls = provider.call_count
        assert "Chào bạn" in str(ask("Xin chào")[-1][1]["message"])
        assert provider.call_count == calls

        # Someone else's conversation does not exist for this account
        who["user"] = other
        events = ask("Doanh thu thế nào?", conversation)
        assert events == [("error", events[0][1])] and "delta" not in [name for name, _ in events]

        # A store manager cannot reach another store through a question, and the model is never asked
        who["user"] = phoxom
        done = ask("Doanh thu Cầu Giấy bao nhiêu?")[-1][1]
        assert done["verification_status"] == "ABSTAINED_INSUFFICIENT_EVIDENCE"
        assert "chỉ xem được số liệu của Cơ sở Phố Xốm" in done["message"]["content_text"]  # type: ignore[index]
        assert provider.call_count == calls

        # Asking about every store gets the own store, and the answer says what is missing
        done = ask("Doanh thu từng cơ sở thế nào?")[-1][1]
        assert done["message"]["content_text"].endswith("nên câu trả lời không có các cơ sở khác.")  # type: ignore[index]
        assert "Cầu Giấy" not in provider.prompts[-1]

        assert client.post("/api/v1/ai/conversations/bad!/messages/stream", json={"question": "abc"}).status_code == 422
