"""The account script: one store per manager, connected to messaging, and nothing changes on a second run."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import sys

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import func, select

from app.db.session import session_scope
from app.main import app
from app.modules.auth.models import AuthUser
from app.modules.messaging.models import MsgPolicyDirective
from app.modules.organization.models import OrgLocation, UserLocationMembership
from tests.recommendations.test_policy_board import BOARD, NS, Q1, Q7, _seed
from tests.replenishment.test_replenish_34_plans_allocation_and_drafts import _login_headers, _override_settings
from tests.sales.test_sales_postgres_integration import SalesPgTestContext, sales_pg_env  # noqa: F401

pytestmark = pytest.mark.postgres_integration

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "provision_branch_managers.py"


def _load_script():
    spec = importlib.util.spec_from_file_location("provision_branch_managers", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_managers_get_one_store_working_passwords_and_their_channels(
    tmp_path: Path, sales_pg_env: SalesPgTestContext, monkeypatch, capsys  # noqa: F811
) -> None:
    settings = _seed(tmp_path, sales_pg_env)
    with session_scope(settings) as session:
        session.add(AuthUser(username="chu", display_name="Chủ", password_hash="x", role="admin", is_admin=True, is_active=True))
        session.commit()
    script = _load_script()
    monkeypatch.setattr(script, "MANAGERS", {"CS1": ("ql_caugiay", "Quản lý Cơ sở Cầu Giấy"), "CS2": ("ql_phoxom", "Quản lý Cơ sở Phố Xốm")})
    monkeypatch.setattr(script, "get_settings", lambda: settings)
    kept = tmp_path / "credentials.md"

    def run(*flags: str) -> dict:
        monkeypatch.setattr(sys, "argv", ["provision", *flags, "--credentials", str(kept)])
        script.main()
        printed = capsys.readouterr().out
        assert not any(secret in printed for secret in script.read_passwords(str(kept)).values()), "password in the log"
        return json.loads(printed)

    run("--dry-run")
    assert not kept.exists()
    assert run("--apply")["accounts"] == {"ql_caugiay": "tạo mới", "ql_phoxom": "tạo mới"}
    passwords = script.read_passwords(str(kept))
    for secret in passwords.values():
        assert len(secret) >= 12
        assert any(c.isupper() for c in secret) and any(c.islower() for c in secret)
        assert any(c.isdigit() for c in secret) and any(not c.isalnum() for c in secret)

    # Damage the account: a second store and a wider role
    with session_scope(settings) as session:
        user = session.scalar(select(AuthUser).where(AuthUser.username == "ql_phoxom"))
        user.role, user.location_access_mode = "manager", "ALL_LOCATIONS"
        other = session.scalar(select(OrgLocation.id).where(OrgLocation.public_id == Q1))
        session.add(UserLocationMembership(user_id=user.id, location_id=other, source_namespace=NS, is_active=True))
        session.commit()
    assert run("--apply")["accounts"] == {"ql_caugiay": "giữ nguyên", "ql_phoxom": "chuẩn hóa quyền"}
    assert script.read_passwords(str(kept)) == passwords
    with session_scope(settings) as session:
        assert session.scalar(select(func.count()).select_from(MsgPolicyDirective)) == 3, "one per store and one for the chain"

    with _override_settings(settings), TestClient(app) as client:
        headers = _login_headers(client, "ql_phoxom", passwords["ql_phoxom"])
        me = client.get("/api/v1/auth/me", headers=headers).json()
        assert (me.get("user") or me)["must_change_password"] is False
        assert client.get(BOARD, params={"location_id": Q1}, headers=headers).status_code == 403
        assert client.get(BOARD, params={"location_id": Q7}, headers=headers).status_code == 200
        inbox = client.get("/api/v1/messages/directives", headers=headers).json()
        assert inbox["total"] == 2 and inbox["counts"]["UNCONFIRMED"] == 2
        chats = client.get("/api/v1/messages/conversations", headers=headers).json()["items"]
        assert sorted(c["conversation_type"] for c in chats) == ["EXEC_GROUP", "STORE_GROUP"]


def test_old_login_names_move_to_the_new_ones_and_one_typed_password_works_for_all(
    tmp_path: Path, sales_pg_env: SalesPgTestContext, monkeypatch, capsys  # noqa: F811
) -> None:
    settings = _seed(tmp_path, sales_pg_env)
    with session_scope(settings) as session:
        session.add(AuthUser(username="chu", display_name="Chủ", password_hash="x", role="admin", is_admin=True, is_active=True))
        session.commit()
    script = _load_script()
    monkeypatch.setattr(script, "get_settings", lambda: settings)
    kept = tmp_path / "credentials.md"

    def run(*flags: str) -> dict:
        monkeypatch.setattr(sys, "argv", ["provision", *flags, "--credentials", str(kept)])
        script.main()
        return json.loads(capsys.readouterr().out)

    monkeypatch.setattr(script, "MANAGERS", {"CS1": ("ql_caugiay", "Quản lý Cơ sở Cầu Giấy"), "CS2": ("ql_phoxom", "Quản lý Cơ sở Phố Xốm")})
    run("--apply")
    old_password = script.read_passwords(str(kept))["ql_phoxom"]
    with session_scope(settings) as session:
        old_id = session.scalar(select(AuthUser.id).where(AuthUser.username == "ql_phoxom"))

    monkeypatch.setattr(script, "MANAGERS", {"CS1": ("caugiay", "Quản lý Cơ sở Cầu Giấy"), "CS2": ("xom", "Quản lý Cơ sở Phố Xốm")})
    with pytest.raises(SystemExit, match="--rename"):
        run("--set-password")
    assert run("--rename") == {"renamed": {"ql_caugiay": "caugiay", "ql_phoxom": "xom"}}
    assert run("--rename") == {"renamed": {}}
    with session_scope(settings) as session:
        assert session.scalar(select(AuthUser.id).where(AuthUser.username == "xom")) == old_id

    with _override_settings(settings), TestClient(app) as client:
        headers = _login_headers(client, "xom", old_password)
        typed = iter(["ngan", "mot-mat-khau-dai", "go-lai-khac-han", "mot-mat-khau-dai", "mot-mat-khau-dai"])
        monkeypatch.setattr(script, "getpass", lambda _prompt: next(typed))
        for _reason in ("too short", "typed differently"):
            with pytest.raises(SystemExit, match="Chưa đổi mật khẩu nào"):
                run("--set-password")
        assert client.get("/api/v1/auth/me", headers=headers).status_code == 200
        assert run("--set-password") == {"password_set_for": ["caugiay", "xom"]}
        assert client.get("/api/v1/auth/me", headers=headers).status_code == 401, "the old session must end"
        headers = _login_headers(client, "xom", "mot-mat-khau-dai")
        assert client.get(BOARD, params={"location_id": Q1}, headers=headers).status_code == 403
        assert client.get(BOARD, params={"location_id": Q7}, headers=headers).status_code == 200
