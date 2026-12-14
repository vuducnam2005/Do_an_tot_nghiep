"""V5-P4 test suite: Multi-branch consolidated & profitability reports, 3-sheet XLSX, dynamic verifier, and embedded AI trend analysis."""

from __future__ import annotations

from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal
import io
import json
from pathlib import Path
import xml.etree.ElementTree as ET
import zipfile

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, pool, text
from sqlalchemy.orm import Session

from app.ai.providers.base import AiProvider
from app.ai.router import get_ai_provider
from app.ai.schemas import AiProviderStatus
from app.ai.verifier import evaluate_pre_generation_abstain
from app.core.config import get_settings
from app.main import app
from app.modules.analytics.reports_service import sanitize_csv_cell
from app.modules.auth.models import AuthUser
from app.modules.auth.service import hash_password
from app.modules.organization.branch_ops_models import BranchDailyClosing
from app.modules.organization.models import OrgLocation, UserLocationMembership
from app.modules.products.models import Product, ProductCategory
from app.modules.sales.models import (
    SalesImportBatch,
    SalesImportJob,
    SalesOrder,
    SalesOrderItem,
)
from app.modules.sales.profiles import resolve_sales_source_profile
from app.modules.sales.worker import SalesImportWorker
from tests.sales.test_sales_postgres_integration import (
    SalesPgTestContext,
    sales_pg_env,  # noqa: F401
)


class _CountingMockAiProvider(AiProvider):
    """Deterministic test double counting every LLM invocation."""

    def __init__(self, *, response_factory) -> None:  # type: ignore[no-untyped-def]
        self._response_factory = response_factory
        self.calls: list[tuple[str, str]] = []

    @property
    def provider_name(self) -> str:
        return "mock_gemini"

    @property
    def model_name(self) -> str:
        return "mock-gemini-v5p4"

    @property
    def is_configured(self) -> bool:
        return True

    def get_status(self) -> AiProviderStatus:
        return AiProviderStatus(
            provider="mock_gemini",
            configured=True,
            sdk_installed=True,
            model_configured=True,
            generation_enabled=True,
            can_generate=True,
            status="READY_WITH_API_KEY",
            message="Sẵn sàng (Mock)",
        )

    def generate_insight(self, system_prompt: str, user_prompt: str) -> str:
        self.calls.append((system_prompt, user_prompt))
        return str(self._response_factory(system_prompt, user_prompt))


def _login_token(client: TestClient, username: str, password: str) -> str:
    resp = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert resp.status_code == 200, f"Login failed for {username}: {resp.text}"
    return str(resp.json()["access_token"])


def _hdr(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


# ---------------------------------------------------------------------------
# Unit tests (no DB needed)
# ---------------------------------------------------------------------------


def test_dynamic_verifier_profit_unlock_and_out_of_ledger_guard() -> None:
    """Gross-profit keywords unlock ONLY when has_profit_evidence=True; out-of-ledger costs always abstain."""
    # Backward compatibility: default has_profit_evidence=False blocks gross-profit queries
    dec_default = evaluate_pre_generation_abstain(
        "Biên lợi nhuận gộp và giá vốn tháng này là bao nhiêu?"
    )
    assert dec_default.should_abstain is True
    assert dec_default.abstain_code == "DOMAIN_NOT_AVAILABLE"

    # Dynamic unlock: has_profit_evidence=True permits gross-profit / COGS queries
    dec_unlocked = evaluate_pre_generation_abstain(
        "Biên lợi nhuận gộp và giá vốn chi nhánh nào tốt nhất?",
        has_profit_evidence=True,
    )
    assert dec_unlocked.should_abstain is False

    # Out-of-ledger cost metrics MUST STILL abstain even with has_profit_evidence=True
    for blocked_q in (
        "Cho biết lợi nhuận ròng sau thuế tháng này?",
        "Chi phí mặt bằng và lương nhân viên chi nhánh An Bình là bao nhiêu?",
        "Lãi ròng sau khi trừ chi phí vận hành là bao nhiêu?",
        "Chỉ số ROAS và chi phí quảng cáo tháng này?",
    ):
        dec_blocked = evaluate_pre_generation_abstain(
            blocked_q,
            has_profit_evidence=True,
        )
        assert dec_blocked.should_abstain is True, f"Should have abstained: {blocked_q}"
        assert dec_blocked.abstain_code == "DOMAIN_NOT_AVAILABLE"


def test_csv_formula_injection_sanitization() -> None:
    """CSV formula prefixes (=, +, -, @, leading tab/CR) must be neutralized."""
    assert sanitize_csv_cell("=CMD|' /C calc'!A0").startswith("'")
    assert sanitize_csv_cell("+1+1").startswith("'")
    assert sanitize_csv_cell("-2+3").startswith("'")
    assert sanitize_csv_cell("@SUM(A1:A2)").startswith("'")
    assert sanitize_csv_cell("\t=1+1").startswith("'")
    assert sanitize_csv_cell("Cửa hàng An Bình") == "Cửa hàng An Bình"


# ---------------------------------------------------------------------------
# Full PostgreSQL + Gold Parquet integration tests
# ---------------------------------------------------------------------------


@pytest.mark.postgres_integration
def test_multi_branch_reports_xlsx_and_embedded_ai_trend_v5(
    sales_pg_env: SalesPgTestContext,
    tmp_path: Path,
) -> None:
    """End-to-end Gate 4 verification: reports, 0 VND reconciliation, RBAC/RLS, 3-sheet XLSX, and grounded AI trend."""
    ns = "student_retail_v2_1"
    test_settings = replace(
        sales_pg_env.settings,
        sales_default_namespace=ns,
        lakehouse_dir=tmp_path / "lake_v5p4",
        metadata_dir=tmp_path / "meta_v5p4",
        quality_dir=tmp_path / "quality_v5p4",
        analytics_source_mode="gold",
    )
    app.dependency_overrides[get_settings] = lambda: test_settings

    today = date.today()
    d_prev = today - timedelta(days=10)
    d_cur1 = today - timedelta(days=3)
    d_cur2 = today - timedelta(days=1)

    engine = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)
    try:
        with Session(engine) as s:
            s.execute(text(f'SET search_path TO "{sales_pg_env.schema_name}"'))

            admin_user = AuthUser(
                username="v5p4_admin",
                display_name="Quản trị V5P4",
                role="admin",
                is_admin=True,
                password_hash=hash_password("AdminPass#2026"),
                is_active=True,
                must_change_password=False,
                location_access_mode="ALL_LOCATIONS",
            )
            bm_cn1 = AuthUser(
                username="v5p4_bm1",
                display_name="Quản lý An Bình",
                role="branch_manager",
                is_admin=False,
                password_hash=hash_password("ManagerPass#2026"),
                is_active=True,
                must_change_password=False,
                location_access_mode="SCOPED",
            )
            staff_cn1 = AuthUser(
                username="v5p4_staff1",
                display_name="Nhân viên An Bình",
                role="branch_staff",
                is_admin=False,
                password_hash=hash_password("StaffPass#2026"),
                is_active=True,
                must_change_password=False,
                location_access_mode="SCOPED",
            )
            viewer_user = AuthUser(
                username="v5p4_viewer",
                display_name="Người xem báo cáo",
                role="viewer",
                is_admin=False,
                password_hash=hash_password("ViewerPass#2026"),
                is_active=True,
                must_change_password=False,
                location_access_mode="ALL_LOCATIONS",
            )
            s.add_all([admin_user, bm_cn1, staff_cn1, viewer_user])
            s.flush()

            loc_cn1 = OrgLocation(
                public_id="loc_v5p4_cn1_00001",
                source_namespace=ns,
                location_code="CN-ANBINH",
                location_name="Cửa hàng An Bình",
                location_type="STORE",
                status="ACTIVE",
                is_system_unknown=False,
                legacy_inventory_location="Cửa hàng An Bình",
            )
            loc_cn2 = OrgLocation(
                public_id="loc_v5p4_cn2_00002",
                source_namespace=ns,
                location_code="CN-BINHMINH",
                location_name="Cửa hàng Bình Minh",
                location_type="STORE",
                status="ACTIVE",
                is_system_unknown=False,
                legacy_inventory_location="Cửa hàng Bình Minh",
            )
            s.add_all([loc_cn1, loc_cn2])
            s.flush()

            s.add_all(
                [
                    UserLocationMembership(
                        user_id=bm_cn1.id,
                        location_id=loc_cn1.id,
                        source_namespace=ns,
                        is_active=True,
                        granted_by_user_id=admin_user.id,
                    ),
                    UserLocationMembership(
                        user_id=staff_cn1.id,
                        location_id=loc_cn1.id,
                        source_namespace=ns,
                        is_active=True,
                        granted_by_user_id=admin_user.id,
                    ),
                ]
            )

            cat = ProductCategory(
                public_id="cat_v5p4_000000001",
                source_namespace=ns,
                name="Đồ uống",
                normalized_name="do uong",
            )
            s.add(cat)
            s.flush()

            # High-margin product (50%) and thin-margin product (8%)
            p_high = Product(
                public_id="prd_v5p4_high_0001",
                source_namespace=ns,
                external_product_id="SP-HIGH",
                product_name="Cà phê rang xay đặc biệt",
                category_id=cat.id,
                unit="Gói",
                selling_price=Decimal("200000.00"),
                cost_price=Decimal("100000.00"),
                currency="VND",
                status="ACTIVE",
                data_classification="DEMO_SYNTHETIC_DATA",
            )
            p_low = Product(
                public_id="prd_v5p4_low_00002",
                source_namespace=ns,
                external_product_id="SP-LOW",
                product_name="Nước suối thùng 24 chai",
                category_id=cat.id,
                unit="Thùng",
                selling_price=Decimal("100000.00"),
                cost_price=Decimal("92000.00"),
                currency="VND",
                status="ACTIVE",
                data_classification="DEMO_SYNTHETIC_DATA",
            )
            s.add_all([p_high, p_low])
            s.flush()

            profile = resolve_sales_source_profile(test_settings, None)
            batch = SalesImportBatch(
                public_id="imp_v5p4_seed_00001",
                source_namespace=profile.source_namespace,
                source_profile=profile.profile_id,
                data_classification=profile.data_classification,
                currency=profile.currency,
                original_filename="v5p4_seed.csv",
                file_checksum_sha256="a" * 64,
                file_size_bytes=1024,
                raw_artifact_relpath="bronze/v5p4_seed.csv",
                import_status="COMMITTED",
                publish_status="PENDING",
                created_by_user_id=admin_user.id,
            )
            s.add(batch)
            s.flush()

            # CN1: prev period 400k; cur period 2 orders = 600k + 300k = 900k (COGS 300k + 276k = 576k -> GP 324k)
            # CN2: cur period 1 order = 400k (COGS 200k -> GP 200k)
            orders_spec = [
                ("ORD-PREV-CN1", d_prev, loc_cn1.id, "Cửa hàng", "SP-HIGH", "Cà phê rang xay đặc biệt", 2, 200000, 100000),
                ("ORD-CUR1-CN1", d_cur1, loc_cn1.id, "Cửa hàng", "SP-HIGH", "Cà phê rang xay đặc biệt", 3, 200000, 100000),
                ("ORD-CUR2-CN1", d_cur2, loc_cn1.id, "Cửa hàng", "SP-LOW", "Nước suối thùng 24 chai", 3, 100000, 92000),
                ("ORD-CUR1-CN2", d_cur2, loc_cn2.id, "Cửa hàng", "SP-HIGH", "Cà phê rang xay đặc biệt", 2, 200000, 100000),
            ]
            for idx_o, (oid, od, lid, ch, pid, pname, qty, up, cp) in enumerate(
                orders_spec, start=1
            ):
                rev = qty * up
                cogs = qty * cp
                ord_row = SalesOrder(
                    public_id=f"ord_v5p4_{idx_o:012x}",
                    source_namespace=ns,
                    external_order_id=oid,
                    order_date=od,
                    channel=ch,
                    location_id=lid,
                    branch_attribution_basis="EXPLICIT_ORDER",
                    currency="VND",
                    data_classification="DEMO_SYNTHETIC_DATA",
                    item_count=1,
                    total_quantity=qty,
                    total_revenue=Decimal(rev),
                    content_hash_sha256=f"{idx_o:064x}",
                    import_batch_id=batch.id,
                )
                s.add(ord_row)
                s.flush()
                s.add(
                    SalesOrderItem(
                        order_id=ord_row.id,
                        product_id=pid,
                        product_name=pname,
                        category="Đồ uống",
                        quantity=qty,
                        unit_price=Decimal(up),
                        line_revenue=Decimal(rev),
                        unit_cost_snapshot=Decimal(cp),
                        line_cogs=Decimal(cogs),
                        line_gross_profit=Decimal(rev - cogs),
                        cost_basis_source="CATALOG_REFERENCE_COST",
                        source_row_number=idx_o + 1,
                    )
                )

            # Seed one VERIFIED daily closing for CN1
            s.add(
                BranchDailyClosing(
                    public_id="bdc_v5p4_cn1_00001",
                    source_namespace=ns,
                    location_id=loc_cn1.id,
                    closing_date=d_cur2,
                    system_orders_count=1,
                    system_gross_revenue_vnd=Decimal("300000"),
                    system_returns_amount_vnd=Decimal("0"),
                    system_net_revenue_vnd=Decimal("300000"),
                    declared_cash_vnd=Decimal("300000"),
                    declared_transfer_vnd=Decimal("0"),
                    variance_vnd=Decimal("0"),
                    status="VERIFIED",
                    submitted_by_user_id=bm_cn1.id,
                    reviewed_by_user_id=admin_user.id,
                )
            )
            s.add(
                SalesImportJob(
                    public_id="job_v5p4_pub_00001",
                    batch_id=batch.id,
                    job_type="PUBLISH_ONLY",
                    status="QUEUED",
                    checkpoint="DB_COMMITTED",
                )
            )
            s.commit()

        # Publish Gold Parquet snapshot from PostgreSQL
        worker = SalesImportWorker(lambda: test_settings)
        assert worker.run_once(test_settings) is True

        # Prepare mock AI provider that reads exact numbers from prompt facts
        mock_mode = {"hallucinate": False}

        def _smart_mock_response(_sys: str, user_content: str) -> str:
            if mock_mode["hallucinate"]:
                return json.dumps(
                    {
                        "headline_vi": "Doanh thu toàn chuỗi bùng nổ lên 999.888.777 ₫ trong kỳ [C1].",
                        "key_trends": ["Tăng trưởng vượt trội 88,88% [C1]."],
                        "branch_highlights": [],
                        "margin_and_risk_notes": [],
                        "recommended_actions": [],
                        "cited_ids": ["C1"],
                    },
                    ensure_ascii=False,
                )
            start_tag = "<GROUNDED_REPORT_FACTS_JSON>\n"
            end_tag = "\n</GROUNDED_REPORT_FACTS_JSON>"
            raw_json = user_content.split(start_tag, 1)[1].split(end_tag, 1)[0]
            facts = json.loads(raw_json)
            summary = facts["summary"]
            rows = facts["rows"]
            rev_str = summary.get("total_revenue", "0 ₫")
            gm_str = summary.get("gross_margin_pct")
            gp_str = summary.get("total_gross_profit")
            top_branch = rows[0] if rows else {}
            b_name = top_branch.get("location_name", "Chi nhánh dẫn đầu")
            b_rev = top_branch.get("revenue", rev_str)
            b_cite = top_branch.get("cite_id", "C1")

            margin_line = (
                f"Tổng lợi nhuận gộp đạt {gp_str} với biên lợi nhuận gộp {gm_str} [C1]."
                if gp_str and gm_str
                else "Báo cáo tập trung theo dõi doanh thu và số lượng đơn hàng [C1]."
            )
            return json.dumps(
                {
                    "headline_vi": f"Tổng doanh thu báo cáo đạt {rev_str}, dẫn đầu là {b_name} với {b_rev} [{b_cite}].",
                    "key_trends": [
                        f"Tổng doanh thu ghi nhận {rev_str} trong giai đoạn đang lọc [C1].",
                    ],
                    "branch_highlights": [
                        f"{b_name} đóng góp {b_rev} [{b_cite}].",
                    ],
                    "margin_and_risk_notes": [margin_line],
                    "recommended_actions": [
                        "Theo dõi sát nhóm sản phẩm biên mỏng và tối ưu cơ cấu trưng bày tại chi nhánh.",
                    ],
                    "cited_ids": ["C1", b_cite],
                },
                ensure_ascii=False,
            )

        mock_provider = _CountingMockAiProvider(response_factory=_smart_mock_response)
        app.dependency_overrides[get_ai_provider] = lambda: mock_provider

        with TestClient(app) as client:
            tok_admin = _login_token(client, "v5p4_admin", "AdminPass#2026")
            tok_bm1 = _login_token(client, "v5p4_bm1", "ManagerPass#2026")
            tok_staff1 = _login_token(client, "v5p4_staff1", "StaffPass#2026")
            tok_viewer = _login_token(client, "v5p4_viewer", "ViewerPass#2026")

            # 1. multi_branch_consolidated (Admin): 0 VND reconciliation + cost visible + closing status
            r_mb = client.get(
                "/api/v1/reports/preview",
                params={
                    "report_type": "multi_branch_consolidated",
                    "start_date": d_cur1.isoformat(),
                    "end_date": d_cur2.isoformat(),
                    "compare_mode": "previous_period",
                },
                headers=_hdr(tok_admin),
            )
            assert r_mb.status_code == 200, r_mb.text
            mb_data = r_mb.json()
            assert mb_data["report_type"] == "multi_branch_consolidated"
            assert mb_data["summary"]["cost_visibility"] == "VISIBLE"
            assert mb_data["summary"]["total_revenue"] == 1_300_000
            assert mb_data["summary"]["total_cogs"] == 776_000
            assert mb_data["summary"]["total_gross_profit"] == 524_000
            assert mb_data["summary"]["reconciliation_delta_vnd"] == 0
            assert sum(r["revenue"] for r in mb_data["rows"]) == mb_data["summary"]["total_revenue"]
            cn1_row = next(r for r in mb_data["rows"] if r["location_id"] == "loc_v5p4_cn1_00001")
            assert cn1_row["revenue"] == 900_000
            assert cn1_row["gross_profit"] == 324_000
            assert cn1_row["latest_closing_status"] == "Đã đối soát khớp"
            snap_token = mb_data["snapshot_token"]

            # 2. multi_branch_consolidated (branch_manager): scoped to CN1 + 403 on CN2
            r_bm_ok = client.get(
                "/api/v1/reports/preview",
                params={
                    "report_type": "multi_branch_consolidated",
                    "start_date": d_cur1.isoformat(),
                    "end_date": d_cur2.isoformat(),
                },
                headers=_hdr(tok_bm1),
            )
            assert r_bm_ok.status_code == 200, r_bm_ok.text
            assert [r["location_id"] for r in r_bm_ok.json()["rows"]] == ["loc_v5p4_cn1_00001"]
            assert r_bm_ok.json()["summary"]["cost_visibility"] == "VISIBLE"

            r_bm_403 = client.get(
                "/api/v1/reports/preview",
                params={
                    "report_type": "multi_branch_consolidated",
                    "location_id": "loc_v5p4_cn2_00002",
                },
                headers=_hdr(tok_bm1),
            )
            assert r_bm_403.status_code == 403

            # 3. multi_branch_consolidated (viewer without finance:view_cost): RESTRICTED hides COGS & profit
            r_viewer_mb = client.get(
                "/api/v1/reports/preview",
                params={
                    "report_type": "multi_branch_consolidated",
                    "start_date": d_cur1.isoformat(),
                    "end_date": d_cur2.isoformat(),
                },
                headers=_hdr(tok_viewer),
            )
            assert r_viewer_mb.status_code == 200, r_viewer_mb.text
            viewer_mb = r_viewer_mb.json()
            assert viewer_mb["summary"]["cost_visibility"] == "RESTRICTED"
            assert viewer_mb["summary"]["total_cogs"] is None
            assert viewer_mb["summary"]["total_gross_profit"] is None
            assert all(r["cogs"] is None and r["gross_profit"] is None for r in viewer_mb["rows"])

            # viewer without finance:view_cost gets 403 on branch_profitability; branch_staff gets 403 on both
            r_viewer_bp_403 = client.get(
                "/api/v1/reports/preview",
                params={"report_type": "branch_profitability"},
                headers=_hdr(tok_viewer),
            )
            assert r_viewer_bp_403.status_code == 403

            r_staff_mb_403 = client.get(
                "/api/v1/reports/preview",
                params={"report_type": "multi_branch_consolidated"},
                headers=_hdr(tok_staff1),
            )
            assert r_staff_mb_403.status_code == 403

            # 4. branch_profitability: Admin + margin_band filter + BM isolation + Staff 403
            r_bp = client.get(
                "/api/v1/reports/preview",
                params={
                    "report_type": "branch_profitability",
                    "start_date": d_cur1.isoformat(),
                    "end_date": d_cur2.isoformat(),
                },
                headers=_hdr(tok_admin),
            )
            assert r_bp.status_code == 200, r_bp.text
            bp_rows = r_bp.json()["rows"]
            assert len(bp_rows) == 3  # CN1 SP-HIGH, CN1 SP-LOW, CN2 SP-HIGH

            r_bp_low = client.get(
                "/api/v1/reports/preview",
                params={
                    "report_type": "branch_profitability",
                    "start_date": d_cur1.isoformat(),
                    "end_date": d_cur2.isoformat(),
                    "margin_band": "LOW_MARGIN",
                },
                headers=_hdr(tok_admin),
            )
            assert r_bp_low.status_code == 200, r_bp_low.text
            assert [r["product_id"] for r in r_bp_low.json()["rows"]] == ["SP-LOW"]

            r_bp_bm = client.get(
                "/api/v1/reports/preview",
                params={
                    "report_type": "branch_profitability",
                    "start_date": d_cur1.isoformat(),
                    "end_date": d_cur2.isoformat(),
                },
                headers=_hdr(tok_bm1),
            )
            assert r_bp_bm.status_code == 200
            assert all(r["location_id"] == "loc_v5p4_cn1_00001" for r in r_bp_bm.json()["rows"])

            r_bp_bm_403 = client.get(
                "/api/v1/reports/preview",
                params={
                    "report_type": "branch_profitability",
                    "location_id": "loc_v5p4_cn2_00002",
                },
                headers=_hdr(tok_bm1),
            )
            assert r_bp_bm_403.status_code == 403

            r_bp_staff_403 = client.get(
                "/api/v1/reports/preview",
                params={"report_type": "branch_profitability"},
                headers=_hdr(tok_staff1),
            )
            assert r_bp_staff_403.status_code == 403

            # 5. Multi-sheet XLSX export (3 sheets) + Snapshot Pinning 409 + CSV export
            r_xlsx = client.get(
                "/api/v1/reports/export.xlsx",
                params={
                    "report_type": "multi_branch_consolidated",
                    "start_date": d_cur1.isoformat(),
                    "end_date": d_cur2.isoformat(),
                    "compare_mode": "previous_period",
                    "expected_snapshot_token": snap_token,
                },
                headers=_hdr(tok_admin),
            )
            assert r_xlsx.status_code == 200, r_xlsx.text
            assert r_xlsx.content[:4] == b"PK\x03\x04"
            with zipfile.ZipFile(io.BytesIO(r_xlsx.content), "r") as zf:
                names = set(zf.namelist())
                assert "xl/worksheets/sheet1.xml" in names
                assert "xl/worksheets/sheet2.xml" in names
                assert "xl/worksheets/sheet3.xml" in names
                wb_root = ET.fromstring(zf.read("xl/workbook.xml"))
                sheet_names = [
                    elem.attrib["name"]
                    for elem in wb_root.iter()
                    if elem.tag.endswith("}sheet")
                ]
                assert sheet_names == [
                    "Tong_Hop_Chuoi",
                    "Chi_Tiet_Chi_Nhanh",
                    "Xu_Huong_Theo_Ky",
                ]

            r_xlsx_409 = client.get(
                "/api/v1/reports/export.xlsx",
                params={
                    "report_type": "multi_branch_consolidated",
                    "start_date": d_cur1.isoformat(),
                    "end_date": d_cur2.isoformat(),
                    "expected_snapshot_token": "stale_snapshot_token_000",
                },
                headers=_hdr(tok_admin),
            )
            assert r_xlsx_409.status_code == 409

            r_csv = client.get(
                "/api/v1/reports/export.csv",
                params={
                    "report_type": "branch_profitability",
                    "start_date": d_cur1.isoformat(),
                    "end_date": d_cur2.isoformat(),
                },
                headers=_hdr(tok_admin),
            )
            assert r_csv.status_code == 200
            assert "Cà phê rang xay đặc biệt" in r_csv.content.decode("utf-8-sig")

            # 6. Embedded AI Report Trend Analysis: VERIFIED_GROUNDED + Cache Hit + Abstain + NO_DATA + Mismatch Block + RBAC
            ai_payload = {
                "report_type": "multi_branch_consolidated",
                "start_date": d_cur1.isoformat(),
                "end_date": d_cur2.isoformat(),
                "compare_mode": "previous_period",
                "analysis_mode": "margin_drivers",
            }
            r_ai_1 = client.post(
                "/api/v1/ai/report-trend-analysis",
                json=ai_payload,
                headers=_hdr(tok_admin),
            )
            assert r_ai_1.status_code == 200, r_ai_1.text
            ai1 = r_ai_1.json()
            assert ai1["status"] == "OK"
            assert ai1["analysis_surface"] == "REPORT_TREND_AI"
            assert ai1["verification_status"] == "VERIFIED_GROUNDED"
            assert ai1["cached"] is False
            assert len(ai1["citations"]) >= 1
            assert len(mock_provider.calls) == 1

            # 2nd identical call -> cache hit, ZERO extra LLM call!
            r_ai_2 = client.post(
                "/api/v1/ai/report-trend-analysis",
                json=ai_payload,
                headers=_hdr(tok_admin),
            )
            assert r_ai_2.status_code == 200, r_ai_2.text
            ai2 = r_ai_2.json()
            assert ai2["status"] == "OK"
            assert ai2["cached"] is True
            assert ai2["verification_status"] == "VERIFIED_GROUNDED"
            assert len(mock_provider.calls) == 1

            # Out-of-ledger net profit question -> ABSTAINED with ZERO LLM call
            r_ai_abstain = client.post(
                "/api/v1/ai/report-trend-analysis",
                json={
                    "report_type": "multi_branch_consolidated",
                    "start_date": d_cur1.isoformat(),
                    "end_date": d_cur2.isoformat(),
                    "analysis_mode": "custom",
                    "custom_question": "Cho tôi biết lợi nhuận ròng sau thuế và chi phí mặt bằng tháng này?",
                },
                headers=_hdr(tok_admin),
            )
            assert r_ai_abstain.status_code == 200, r_ai_abstain.text
            assert r_ai_abstain.json()["status"] == "ABSTAINED"
            assert r_ai_abstain.json()["verification_status"] == "ABSTAINED_INSUFFICIENT_EVIDENCE"
            assert len(mock_provider.calls) == 1

            # Empty date range -> NO_DATA with ZERO LLM call
            r_ai_empty = client.post(
                "/api/v1/ai/report-trend-analysis",
                json={
                    "report_type": "multi_branch_consolidated",
                    "start_date": "2099-01-01",
                    "end_date": "2099-01-05",
                    "analysis_mode": "trend_overview",
                },
                headers=_hdr(tok_admin),
            )
            assert r_ai_empty.status_code == 200, r_ai_empty.text
            assert r_ai_empty.json()["status"] == "NO_DATA"
            assert len(mock_provider.calls) == 1

            # Cross-branch AI trend request by branch_manager -> 403 (0 LLM call)
            r_ai_403 = client.post(
                "/api/v1/ai/report-trend-analysis",
                json={
                    "report_type": "multi_branch_consolidated",
                    "location_id": "loc_v5p4_cn2_00002",
                    "analysis_mode": "trend_overview",
                },
                headers=_hdr(tok_bm1),
            )
            assert r_ai_403.status_code == 403
            assert len(mock_provider.calls) == 1

            # branch_staff lacks assistant:use -> 403 (0 LLM call)
            r_ai_staff_403 = client.post(
                "/api/v1/ai/report-trend-analysis",
                json={
                    "report_type": "multi_branch_consolidated",
                    "analysis_mode": "trend_overview",
                },
                headers=_hdr(tok_staff1),
            )
            assert r_ai_staff_403.status_code == 403
            assert len(mock_provider.calls) == 1

            # Hallucinated numeric claim -> NUMERIC_MISMATCH_BLOCKED (and NOT cached!)
            mock_mode["hallucinate"] = True
            r_ai_mismatch = client.post(
                "/api/v1/ai/report-trend-analysis",
                json={
                    "report_type": "multi_branch_consolidated",
                    "start_date": d_cur1.isoformat(),
                    "end_date": d_cur2.isoformat(),
                    "analysis_mode": "executive_pdf_brief",
                },
                headers=_hdr(tok_admin),
            )
            assert r_ai_mismatch.status_code == 200, r_ai_mismatch.text
            assert r_ai_mismatch.json()["verification_status"] == "NUMERIC_MISMATCH_BLOCKED"
            assert len(mock_provider.calls) == 2
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
