"""Tests for self-profile updates, safe avatar upload/retrieval/removal, privilege-escalation blocks,
password rotation, and Alembic 20261220_0053 roundtrip."""

from __future__ import annotations

from contextlib import contextmanager
from io import BytesIO
import os
from pathlib import Path
import secrets
from typing import Iterator

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from PIL import Image
import pytest
from sqlalchemy import create_engine, inspect, pool, select, text

from app.core.config import Settings, get_settings
from app.db.session import normalize_postgres_dsn, session_scope
from app.main import app
from app.modules.auth.models import AuthUser
from app.modules.auth.service import bootstrap_admin_user, hash_password
from tests.auth.pg_test_guard import build_schema_scoped_dsn, validate_test_database_url


@contextmanager
def _isolated_schema() -> Iterator[tuple[str, str]]:
    raw_base = os.getenv("TEST_DATABASE_URL", "").strip()
    if not raw_base:
        pytest.skip("TEST_DATABASE_URL not configured")
    norm_base = normalize_postgres_dsn(raw_base)
    validate_test_database_url(norm_base)
    schema = f"auth_test_{secrets.token_hex(8)}"
    eng = create_engine(norm_base, poolclass=pool.NullPool, future=True)
    with eng.connect() as conn:
        conn.execute(text(f"CREATE SCHEMA {schema}"))
        conn.commit()
    scoped_dsn = build_schema_scoped_dsn(norm_base, schema)
    try:
        yield scoped_dsn, schema
    finally:
        with eng.connect() as conn:
            conn.execute(text(f"DROP SCHEMA IF EXISTS {schema} CASCADE"))
            conn.commit()
        eng.dispose()


def _run_alembic(dsn: str, schema: str, op_name: str, target: str) -> None:
    api_dir = Path(__file__).resolve().parents[2]
    cfg = Config(str(api_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(api_dir / "migrations"))
    cfg.attributes["database_url"] = dsn
    cfg.attributes["target_schema"] = schema
    cfg.attributes["skip_logging_config"] = True
    if op_name == "upgrade":
        command.upgrade(cfg, target)
    else:
        command.downgrade(cfg, target)


def _make_png_bytes(color: tuple[int, int, int] = (36, 87, 214), size: tuple[int, int] = (400, 300)) -> bytes:
    buf = BytesIO()
    Image.new("RGB", size, color=color).save(buf, format="PNG")
    return buf.getvalue()


def _make_jpeg_with_exif(color: tuple[int, int, int] = (15, 118, 110)) -> bytes:
    img = Image.new("RGB", (320, 320), color=color)
    exif = img.getexif()
    exif[0x010E] = "Sensitive Camera Note"
    buf = BytesIO()
    img.save(buf, format="JPEG", exif=exif.tobytes())
    return buf.getvalue()


def _login_headers(client: TestClient, username: str, password: str) -> dict[str, str]:
    res = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_alembic_0053_identity_user_avatars_roundtrip() -> None:
    """Migration 20261220_0053 creates and removes identity_user_avatars cleanly."""
    with _isolated_schema() as (scoped_dsn, schema):
        _run_alembic(scoped_dsn, schema, "upgrade", "20261219_0052")
        eng = create_engine(scoped_dsn, poolclass=pool.NullPool, future=True)
        try:
            assert "identity_user_avatars" not in set(inspect(eng).get_table_names(schema=schema))
            _run_alembic(scoped_dsn, schema, "upgrade", "20261220_0053")
            assert "identity_user_avatars" in set(inspect(eng).get_table_names(schema=schema))
            _run_alembic(scoped_dsn, schema, "downgrade", "20261219_0052")
            assert "identity_user_avatars" not in set(inspect(eng).get_table_names(schema=schema))
            _run_alembic(scoped_dsn, schema, "upgrade", "head")
            assert "identity_user_avatars" in set(inspect(eng).get_table_names(schema=schema))
        finally:
            eng.dispose()


def test_self_profile_avatar_isolation_validation_and_security(tmp_path: Path) -> None:
    """Verify self-profile validation, field clearing, privilege-escalation blocks,
    safe avatar upload/serving/removal, cross-user isolation, and password rotation."""
    with _isolated_schema() as (scoped_dsn, schema):
        _run_alembic(scoped_dsn, schema, "upgrade", "head")
        avatar_dir = tmp_path / "avatars"
        test_settings = Settings(
            api_env="development",
            database_url=scoped_dsn,
            avatar_storage_dir=avatar_dir,
            source_secret_key="a" * 64,
            sales_worker_enabled=False,
            platform_job_worker_enabled=False,
            commerce_worker_enabled=False,
        )

        with session_scope(test_settings) as s:
            admin, _ = bootstrap_admin_user(
                s,
                username="admin_acct",
                password="AdminStrongPassword#2026",
                display_name="Quản trị viên",
            )
            admin.must_change_password = False
            user_a = AuthUser(
                username="mgr_alpha",
                display_name="Quản lý Alpha",
                password_hash=hash_password("AlphaInitialPass#2026"),
                is_active=True,
                is_admin=False,
                role="viewer",
                location_access_mode="SCOPED",
                must_change_password=False,
            )
            user_b = AuthUser(
                username="mgr_beta",
                display_name="Quản lý Beta",
                password_hash=hash_password("BetaInitialPass#2026"),
                is_active=True,
                is_admin=False,
                role="viewer",
                location_access_mode="SCOPED",
                must_change_password=False,
            )
            s.add_all([user_a, user_b])
            s.commit()

        app.dependency_overrides[get_settings] = lambda: test_settings
        try:
            with TestClient(app) as client:
                # 1) Unauthenticated requests rejected
                assert client.get("/api/v1/identity/me/avatar").status_code == 401
                assert client.post(
                    "/api/v1/identity/me/avatar",
                    files={"file": ("a.png", _make_png_bytes(), "image/png")},
                ).status_code == 401
                assert client.delete("/api/v1/identity/me/avatar").status_code == 401
                assert client.patch(
                    "/api/v1/identity/me/profile",
                    json={"display_name": "Anon"},
                ).status_code == 401

                headers_a = _login_headers(client, "mgr_alpha", "AlphaInitialPass#2026")
                headers_b = _login_headers(client, "mgr_beta", "BetaInitialPass#2026")

                # 2) Privilege escalation & forbidden fields rejected with 422
                for bad_payload in (
                    {"display_name": "Escalated", "role": "admin"},
                    {"display_name": "Escalated", "is_admin": True},
                    {"display_name": "Escalated", "location_access_mode": "ALL_LOCATIONS"},
                    {"display_name": "Escalated", "user_id": 1},
                    {"display_name": "Escalated", "tenant_id": "other"},
                ):
                    esc = client.patch("/api/v1/identity/me/profile", json=bad_payload, headers=headers_a)
                    assert esc.status_code == 422, f"Expected 422 for {bad_payload}, got {esc.status_code}"

                # Blank display_name rejected
                blank_res = client.patch(
                    "/api/v1/identity/me/profile",
                    json={"display_name": "   "},
                    headers=headers_a,
                )
                assert blank_res.status_code == 422

                # 3) Valid profile update + clearing optional contact fields
                upd = client.patch(
                    "/api/v1/identity/me/profile",
                    json={
                        "display_name": "Nguyễn Minh Anh",
                        "email": "minhanh@retail.vn",
                        "phone_masked": "090***1234",
                        "department": "Kinh doanh",
                        "job_title": "Trưởng cửa hàng",
                    },
                    headers=headers_a,
                )
                assert upd.status_code == 200, upd.text
                body = upd.json()
                assert body["display_name"] == "Nguyễn Minh Anh"
                assert body["email"] == "minhanh@retail.vn"
                assert body["role"] == "viewer"
                assert body["location_access_mode"] == "SCOPED"

                # Duplicate email taken by User A cannot be claimed by User B
                dup_email = client.patch(
                    "/api/v1/identity/me/profile",
                    json={"email": "MINHANH@retail.vn"},
                    headers=headers_b,
                )
                assert dup_email.status_code == 409

                # Clearing optional fields works cleanly while display_name stays intact
                cleared = client.patch(
                    "/api/v1/identity/me/profile",
                    json={"phone_masked": "", "department": "", "job_title": ""},
                    headers=headers_a,
                )
                assert cleared.status_code == 200, cleared.text
                assert cleared.json()["display_name"] == "Nguyễn Minh Anh"
                assert cleared.json()["phone_masked"] is None
                assert cleared.json()["department"] is None
                assert cleared.json()["job_title"] is None

                # /auth/me reflects updated display_name and no avatar yet
                me_a = client.get("/api/v1/auth/me", headers=headers_a)
                assert me_a.status_code == 200
                assert me_a.json()["display_name"] == "Nguyễn Minh Anh"
                assert me_a.json()["avatar_url"] is None
                assert client.get("/api/v1/identity/me/avatar", headers=headers_a).status_code == 404

                # 4) Reject unsafe / corrupt / oversized avatar files
                svg_res = client.post(
                    "/api/v1/identity/me/avatar",
                    files={"file": ("evil.svg", b"<svg onload=alert(1)></svg>", "image/svg+xml")},
                    headers=headers_a,
                )
                assert svg_res.status_code == 415

                fake_png_res = client.post(
                    "/api/v1/identity/me/avatar",
                    files={"file": ("fake.png", b"<html><script>alert(1)</script></html>", "image/png")},
                    headers=headers_a,
                )
                assert fake_png_res.status_code == 415

                corrupt_png = client.post(
                    "/api/v1/identity/me/avatar",
                    files={"file": ("broken.png", b"\x89PNG\r\n\x1a\n" + b"broken-bytes", "image/png")},
                    headers=headers_a,
                )
                assert corrupt_png.status_code == 422

                huge_res = client.post(
                    "/api/v1/identity/me/avatar",
                    files={"file": ("huge.png", b"\x89PNG\r\n\x1a\n" + (b"\x00" * (2 * 1024 * 1024 + 32)), "image/png")},
                    headers=headers_a,
                )
                assert huge_res.status_code == 413

                # 5) Valid JPEG upload with EXIF -> strips EXIF, serves WebP securely, isolates User B
                up_a = client.post(
                    "/api/v1/identity/me/avatar",
                    files={"file": ("portrait.jpg", _make_jpeg_with_exif(), "image/jpeg")},
                    headers=headers_a,
                )
                assert up_a.status_code == 200, up_a.text
                avatar_url_1 = up_a.json()["avatar_url"]
                assert avatar_url_1 and avatar_url_1.startswith("/api/v1/identity/me/avatar?v=avt_")

                me_a_after = client.get("/api/v1/auth/me", headers=headers_a)
                assert me_a_after.status_code == 200
                assert me_a_after.json()["avatar_url"] == avatar_url_1

                # User A fetches own avatar
                img_res_a = client.get("/api/v1/identity/me/avatar", headers=headers_a)
                assert img_res_a.status_code == 200
                assert img_res_a.headers["content-type"].startswith("image/webp")
                assert img_res_a.headers["x-content-type-options"] == "nosniff"
                assert "no-store" in img_res_a.headers["cache-control"]
                assert b"Sensitive Camera Note" not in img_res_a.content
                with Image.open(BytesIO(img_res_a.content)) as out_img:
                    assert out_img.size == (256, 256)

                # User B cannot access User A's avatar (scoped strictly to authenticated caller)
                assert client.get("/api/v1/identity/me/avatar", headers=headers_b).status_code == 404
                assert client.get("/api/v1/auth/me", headers=headers_b).json()["avatar_url"] is None

                # Replacing avatar rotates version and cleans up previous file
                files_before = list(avatar_dir.rglob("*.webp"))
                assert len(files_before) == 1
                up_a_2 = client.post(
                    "/api/v1/identity/me/avatar",
                    files={"file": ("new.png", _make_png_bytes(), "image/png")},
                    headers=headers_a,
                )
                assert up_a_2.status_code == 200
                assert up_a_2.json()["avatar_url"] != avatar_url_1
                files_after = list(avatar_dir.rglob("*.webp"))
                assert len(files_after) == 1

                # Deleting avatar clears DB & file
                del_a = client.delete("/api/v1/identity/me/avatar", headers=headers_a)
                assert del_a.status_code == 200
                assert del_a.json()["avatar_url"] is None
                assert client.get("/api/v1/auth/me", headers=headers_a).json()["avatar_url"] is None
                assert client.get("/api/v1/identity/me/avatar", headers=headers_a).status_code == 404
                assert list(avatar_dir.rglob("*.webp")) == []

                # 6) Password change revokes old session & logout revokes new session
                bad_pw = client.post(
                    "/api/v1/auth/change-password",
                    json={"current_password": "WrongPassword#123", "new_password": "NewStrongPassword#2026"},
                    headers=headers_a,
                )
                assert bad_pw.status_code == 401

                ok_pw = client.post(
                    "/api/v1/auth/change-password",
                    json={"current_password": "AlphaInitialPass#2026", "new_password": "AlphaRotatedPass#2026"},
                    headers=headers_a,
                )
                assert ok_pw.status_code == 200, ok_pw.text
                new_headers_a = {"Authorization": f"Bearer {ok_pw.json()['access_token']}"}
                # Old token revoked
                assert client.get("/api/v1/auth/me", headers=headers_a).status_code == 401
                # New token works
                assert client.get("/api/v1/auth/me", headers=new_headers_a).status_code == 200
                # Logout revokes new token
                out = client.post("/api/v1/auth/logout", headers=new_headers_a)
                assert out.status_code == 200
                assert client.get("/api/v1/auth/me", headers=new_headers_a).status_code == 401

                # Verify DB role never escalated
                with session_scope(test_settings) as s:
                    refreshed = s.scalar(select(AuthUser).where(AuthUser.username == "mgr_alpha"))
                    assert refreshed is not None
                    assert refreshed.role == "viewer"
                    assert refreshed.is_admin is False
                    assert refreshed.location_access_mode == "SCOPED"
        finally:
            app.dependency_overrides.pop(get_settings, None)
