"""Comprehensive tests for IDENTITY-68: self-profile, controlled recovery, MFA TOTP anti-replay,
OIDC PKCE/RS256, session limits, access request approvals/revocations, ABAC runtime, and backup isolation."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import gzip
import hashlib
import hmac
import json
import os
from pathlib import Path
import random
import secrets
import time
from typing import Iterator

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import httpx
import pytest
from sqlalchemy import create_engine, inspect, pool, select, text
from sqlalchemy.engine import make_url

from app.core.config import Settings, get_settings
from app.core.errors import MfaVerificationError, OidcProviderNotConfiguredError
from app.db.session import normalize_postgres_dsn, session_scope
from app.main import app
from app.modules.audit.models import CentralAuditEvent
from app.modules.auth.models import AuthSession, AuthUser
from app.modules.auth.service import bootstrap_admin_user, hash_password
from app.modules.identity.crypto import (
    b64url_encode,
    compute_totp_code,
    verify_oidc_id_token,
    verify_totp_code_with_step,
)
from app.modules.identity.models import IdentitySsoLink
from app.modules.identity.oidc_service import complete_oidc_callback
from tests.auth.pg_test_guard import build_schema_scoped_dsn, validate_test_database_url

_SHA256_DIGEST_INFO_PREFIX = bytes.fromhex("3031300d060960864801650304020105000420")


@contextmanager
def isolated_postgres_schema() -> Iterator[tuple[str, str, str]]:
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
        yield scoped_dsn, schema, norm_base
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


def _is_probable_prime(n: int, rng: random.Random) -> bool:
    if n < 2 or n % 2 == 0:
        return n == 2
    for p in (3, 5, 7, 11, 13, 17, 19, 23, 29, 31):
        if n % p == 0:
            return n == p
    d = n - 1
    r = 0
    while d % 2 == 0:
        d //= 2
        r += 1
    for _ in range(12):
        a = rng.randrange(2, n - 1)
        x = pow(a, d, n)
        if x in (1, n - 1):
            continue
        for _ in range(r - 1):
            x = pow(x, 2, n)
            if x == n - 1:
                break
        else:
            return False
    return True


def _generate_test_rsa_keypair(seed: int = 20261127) -> tuple[int, int, int]:
    rng = random.Random(seed)
    primes: list[int] = []
    for _ in range(2):
        while True:
            cand = rng.getrandbits(512) | (1 << 511) | 1
            if _is_probable_prime(cand, rng):
                primes.append(cand)
                break
    p, q = primes[0], primes[1]
    n = p * q
    phi = (p - 1) * (q - 1)
    e = 65537
    d = pow(e, -1, phi)
    return n, e, d


def _sign_rs256_jwt(header: dict[str, object], claims: dict[str, object], *, n: int, d: int) -> str:
    h_b64 = b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    p_b64 = b64url_encode(json.dumps(claims, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{h_b64}.{p_b64}".encode("ascii")
    k = (n.bit_length() + 7) // 8
    t = _SHA256_DIGEST_INFO_PREFIX + hashlib.sha256(signing_input).digest()
    ps = b"\xff" * (k - len(t) - 3)
    em = b"\x00\x01" + ps + b"\x00" + t
    sig_int = pow(int.from_bytes(em, "big"), d, n)
    sig_b64 = b64url_encode(sig_int.to_bytes(k, "big"))
    return f"{h_b64}.{p_b64}.{sig_b64}"


def _login_bearer(client: TestClient, username: str, password: str) -> dict[str, str]:
    res = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200, res.text
    body = res.json()
    assert "access_token" in body
    return {"Authorization": f"Bearer {body['access_token']}"}


def test_identity_68_totp_anti_replay_and_oidc_rsa_verification_unit() -> None:
    """Verify RFC 6238 TOTP step anti-replay and pure-Python RS256 JWKS verification."""
    secret = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
    now_ts = 1_795_000_020
    step_now = now_ts // 30
    code_now = compute_totp_code(secret, for_step=step_now)

    verified_step = verify_totp_code_with_step(secret, code_now, now_ts=now_ts)
    assert verified_step == step_now

    # Same step cannot be replayed twice!
    with pytest.raises(MfaVerificationError) as exc_replay:
        verify_totp_code_with_step(
            secret,
            code_now,
            now_ts=now_ts + 5,
            last_verified_step=verified_step,
        )
    assert exc_replay.value.error_code == "MFA_CODE_REPLAY_BLOCKED"

    # Next 30s window succeeds cleanly.
    next_ts = now_ts + 30
    next_code = compute_totp_code(secret, for_step=next_ts // 30)
    assert verify_totp_code_with_step(
        secret, next_code, now_ts=next_ts, last_verified_step=verified_step
    ) == (next_ts // 30)

    # Pure-Python RS256 JWKS signature + claim verification
    n, e, d = _generate_test_rsa_keypair()
    n_bytes = n.to_bytes((n.bit_length() + 7) // 8, "big")
    e_bytes = e.to_bytes((e.bit_length() + 7) // 8, "big")
    jwk = {
        "kty": "RSA",
        "alg": "RS256",
        "kid": "k_test_1",
        "n": b64url_encode(n_bytes),
        "e": b64url_encode(e_bytes),
    }
    now_epoch = int(time.time())
    id_tok = _sign_rs256_jwt(
        {"alg": "RS256", "typ": "JWT", "kid": "k_test_1"},
        {
            "iss": "https://accounts.google.com",
            "aud": "client_123",
            "sub": "sub_google_99",
            "nonce": "nonce_abc",
            "email": "user@company.vn",
            "email_verified": True,
            "exp": now_epoch + 600,
        },
        n=n,
        d=d,
    )
    claims = verify_oidc_id_token(
        id_tok,
        expected_issuer="https://accounts.google.com",
        expected_audience="client_123",
        expected_nonce="nonce_abc",
        jwks_keys=[jwk],
        now_ts=now_epoch,
    )
    assert claims["sub"] == "sub_google_99"

    # Tampered nonce fails cleanly
    with pytest.raises(OidcProviderNotConfiguredError) as exc_nonce:
        verify_oidc_id_token(
            id_tok,
            expected_issuer="https://accounts.google.com",
            expected_audience="client_123",
            expected_nonce="wrong_nonce",
            jwks_keys=[jwk],
            now_ts=now_epoch,
        )
    assert exc_nonce.value.error_code == "OIDC_CLAIMS_MISMATCH"


def test_identity_68_alembic_0039_upgrade_downgrade_roundtrip() -> None:
    """Ensure migration 20261127_0039 adds 11 tables safely and downgrades without breaking auth tables."""
    with isolated_postgres_schema() as (scoped_dsn, schema, _):
        _run_alembic(scoped_dsn, schema, "upgrade", "20261127_0038")
        eng = create_engine(scoped_dsn, poolclass=pool.NullPool, future=True)
        try:
            insp = inspect(eng)
            tables_38 = set(insp.get_table_names(schema=schema))
            assert "auth_users" in tables_38
            assert "identity_mfa_credentials" not in tables_38

            _run_alembic(scoped_dsn, schema, "upgrade", "20261127_0039")
            insp = inspect(eng)
            tables_39 = set(insp.get_table_names(schema=schema))
            expected_new = {
                "identity_user_profiles",
                "identity_security_policies",
                "identity_registration_requests",
                "identity_recovery_tokens",
                "identity_mfa_credentials",
                "identity_auth_challenges",
                "identity_session_metadata",
                "identity_oidc_providers",
                "identity_sso_links",
                "identity_access_requests",
                "identity_abac_policies",
            }
            assert expected_new.issubset(tables_39)

            _run_alembic(scoped_dsn, schema, "downgrade", "20261127_0038")
            insp = inspect(eng)
            tables_back = set(insp.get_table_names(schema=schema))
            assert expected_new.isdisjoint(tables_back)
            assert "auth_users" in tables_back

            _run_alembic(scoped_dsn, schema, "upgrade", "20261127_0039")
        finally:
            eng.dispose()


def test_identity_68_end_to_end_flows_mfa_recovery_oidc_abac_and_backup(tmp_path: Path) -> None:
    """Exercise full E2E PostgreSQL + FastAPI contracts for profile, recovery, MFA, OIDC, sessions, grants & ABAC."""
    with isolated_postgres_schema() as (scoped_dsn, schema, _):
        _run_alembic(scoped_dsn, schema, "upgrade", "head")
        lake_dir = tmp_path / "lake"
        meta_dir = tmp_path / "metadata"
        qual_dir = tmp_path / "quality"
        lake_dir.mkdir()
        meta_dir.mkdir()
        qual_dir.mkdir()

        settings = Settings(
            api_env="development",
            database_url=scoped_dsn,
            lakehouse_dir=lake_dir,
            metadata_dir=meta_dir,
            quality_dir=qual_dir,
            source_secret_key="identity68-local-test-master-secret-key",
            sales_worker_enabled=False,
            platform_job_worker_enabled=False,
        )

        with session_scope(settings) as session:
            bootstrap_admin_user(
                session,
                username="id_admin",
                password="IdAdminPass#2026!",
                display_name="Quản trị viên Identity",
            )
            now_dt = datetime.now(timezone.utc)
            for uname, disp, role, mode, pw in (
                ("id_mgr", "Quản lý Chi nhánh", "manager", "ALL_LOCATIONS", "IdMgrPass#2026!"),
                ("id_analyst", "Phân tích viên", "analyst", "SCOPED", "IdAnalystPass#2026!"),
                ("id_viewer", "Người xem", "viewer", "SCOPED", "IdViewerPass#2026!"),
            ):
                u = AuthUser(
                    username=uname,
                    display_name=disp,
                    password_hash=hash_password(pw),
                    is_active=True,
                    is_admin=False,
                    role=role,
                    location_access_mode=mode,
                    must_change_password=False,
                    created_at=now_dt,
                    updated_at=now_dt,
                )
                session.add(u)
            session.commit()

            # Make admin active without forced initial password rotation for clean API test
            adm = session.scalar(select(AuthUser).where(AuthUser.username == "id_admin"))
            assert adm is not None
            adm.must_change_password = False
            mgr_id = session.scalar(select(AuthUser.id).where(AuthUser.username == "id_mgr"))
            analyst_id = session.scalar(select(AuthUser.id).where(AuthUser.username == "id_analyst"))
            viewer_id = session.scalar(select(AuthUser.id).where(AuthUser.username == "id_viewer"))
            session.commit()

        assert mgr_id and analyst_id and viewer_id

        prev_settings = app.dependency_overrides.get(get_settings)
        app.dependency_overrides[get_settings] = lambda: settings
        try:
            with TestClient(app) as client:
                # 1. Public auth options fail-closed: registration disabled, OIDC unconfigured -> 503
                pub_res = client.get("/api/v1/auth/public-options")
                assert pub_res.status_code == 200
                assert pub_res.json()["self_registration_mode"] == "DISABLED_ADMIN_ONLY"
                assert all(not p["configured"] for p in pub_res.json()["oidc_providers"])

                reg_blocked = client.post(
                    "/api/v1/auth/register",
                    json={
                        "username": "outside_user",
                        "display_name": "Outside",
                        "password": "StrongOutsidePassword#2026",
                    },
                )
                assert reg_blocked.status_code == 403
                assert reg_blocked.json()["error_code"] == "REGISTRATION_DISABLED"

                oidc_unconf = client.post("/api/v1/auth/oidc/google/start", json={})
                assert oidc_unconf.status_code == 503
                assert oidc_unconf.json()["error_code"] == "OIDC_PROVIDER_NOT_CONFIGURED"

                # 2. Authenticate admin & non-admin users cleanly
                admin_h = _login_bearer(client, "id_admin", "IdAdminPass#2026!")
                mgr_h = _login_bearer(client, "id_mgr", "IdMgrPass#2026!")
                analyst_h = _login_bearer(client, "id_analyst", "IdAnalystPass#2026!")
                viewer_h = _login_bearer(client, "id_viewer", "IdViewerPass#2026!")

                # 3. Non-admin cannot access admin identity endpoints
                assert client.get("/api/v1/identity/admin/workspace", headers=mgr_h).status_code == 403
                assert client.get("/api/v1/identity/admin/workspace", headers=viewer_h).status_code == 403

                # 4. Self-profile edit works & blocks privilege escalation fields (extra='forbid' -> 422)
                esc_res = client.patch(
                    "/api/v1/identity/me/profile",
                    json={"display_name": "Hacker", "role": "admin"},
                    headers=viewer_h,
                )
                assert esc_res.status_code == 422

                prof_ok = client.patch(
                    "/api/v1/identity/me/profile",
                    json={
                        "display_name": "Người xem Đã cập nhật",
                        "email": "viewer@company.vn",
                        "department": "Kinh doanh",
                        "preferred_locale": "vi-VN",
                    },
                    headers=viewer_h,
                )
                assert prof_ok.status_code == 200
                assert prof_ok.json()["email"] == "viewer@company.vn"
                assert prof_ok.json()["role"] == "viewer"

                # 5. Last-admin MFA lockout guard: cannot require MFA for admin before any admin enables MFA
                lockout_res = client.put(
                    "/api/v1/identity/admin/policy",
                    json={
                        "self_registration_mode": "DISABLED_ADMIN_ONLY",
                        "default_registration_role": "viewer",
                        "recovery_mode": "CONTROLLED_ADMIN_HANDOFF",
                        "recovery_token_ttl_minutes": 15,
                        "session_max_ttl_hours": 8,
                        "max_concurrent_sessions_per_user": 5,
                        "require_mfa_for_roles": ["admin"],
                        "lock_on_ip_change": False,
                        "abac_enforced": True,
                    },
                    headers=admin_h,
                )
                assert lockout_res.status_code == 409
                assert lockout_res.json()["error_code"] == "LAST_ADMIN_MFA_LOCKOUT_GUARD"

                # 6. Admin enrolls TOTP MFA -> receives 8 backup codes -> mandatory admin MFA policy now succeeds
                enroll_start = client.post("/api/v1/identity/mfa/enroll/start", headers=admin_h)
                assert enroll_start.status_code == 200
                secret_b32 = enroll_start.json()["manual_secret_base32"]
                current_step = int(time.time()) // 30
                totp_first = compute_totp_code(secret_b32, for_step=current_step - 1)

                enroll_confirm = client.post(
                    "/api/v1/identity/mfa/enroll/confirm",
                    json={"code": totp_first, "factor_label": "Điện thoại Quản trị"},
                    headers=admin_h,
                )
                assert enroll_confirm.status_code == 200, enroll_confirm.text
                backup_codes = enroll_confirm.json()["recovery_codes_once"]
                assert len(backup_codes) == 8

                # Admin login now triggers MFA challenge WITHOUT creating an active session beforehand!
                with session_scope(settings) as s_check:
                    before_sessions = s_check.query(AuthSession).filter(AuthSession.user_id == adm.id).count()
                mfa_login = client.post(
                    "/api/v1/auth/login",
                    json={"username": "id_admin", "password": "IdAdminPass#2026!"},
                )
                assert mfa_login.status_code == 200
                chl_body = mfa_login.json()
                assert chl_body["mfa_required"] is True
                chl_tok = chl_body["challenge_token"]
                with session_scope(settings) as s_check:
                    after_chl_sessions = s_check.query(AuthSession).filter(AuthSession.user_id == adm.id).count()
                assert after_chl_sessions == before_sessions

                # Wrong OTP fails
                bad_mfa = client.post(
                    "/api/v1/identity/mfa/verify-login",
                    json={"challenge_token": chl_tok, "code": "000000"},
                )
                assert bad_mfa.status_code == 401

                # Valid backup recovery code succeeds & cannot be reused
                good_mfa = client.post(
                    "/api/v1/identity/mfa/verify-login",
                    json={"challenge_token": chl_tok, "code": backup_codes[0]},
                )
                assert good_mfa.status_code == 200, good_mfa.text
                mfa_admin_h = {"Authorization": f"Bearer {good_mfa.json()['access_token']}"}

                # Replay of same challenge token fails 401
                replay_chl = client.post(
                    "/api/v1/identity/mfa/verify-login",
                    json={"challenge_token": chl_tok, "code": backup_codes[1]},
                )
                assert replay_chl.status_code == 401

                # Reusing backup_codes[0] in a fresh challenge also fails 401!
                mfa_login_2 = client.post(
                    "/api/v1/auth/login",
                    json={"username": "id_admin", "password": "IdAdminPass#2026!"},
                )
                chl2 = mfa_login_2.json()["challenge_token"]
                reuse_rc = client.post(
                    "/api/v1/identity/mfa/verify-login",
                    json={"challenge_token": chl2, "code": backup_codes[0]},
                )
                assert reuse_rc.status_code == 401

                # Now setting mandatory MFA for admin succeeds AND blocks admin from disabling MFA!
                pol_res = client.put(
                    "/api/v1/identity/admin/policy",
                    json={
                        "self_registration_mode": "APPROVAL_REQUIRED",
                        "default_registration_role": "viewer",
                        "recovery_mode": "CONTROLLED_ADMIN_HANDOFF",
                        "recovery_token_ttl_minutes": 15,
                        "session_max_ttl_hours": 8,
                        "max_concurrent_sessions_per_user": 2,
                        "require_mfa_for_roles": ["admin"],
                        "lock_on_ip_change": False,
                        "abac_enforced": True,
                    },
                    headers=mfa_admin_h,
                )
                assert pol_res.status_code == 200
                dis_blocked = client.post(
                    "/api/v1/identity/mfa/disable",
                    json={"current_password": "IdAdminPass#2026!", "code": backup_codes[1]},
                    headers=mfa_admin_h,
                )
                assert dis_blocked.status_code == 409
                assert dis_blocked.json()["error_code"] == "MFA_REQUIRED_BY_POLICY"

                # 7. Anti-enumeration recovery + single-use reset revoking all sessions
                rec_unknown = client.post(
                    "/api/v1/auth/recovery/request", json={"identifier": "does_not_exist_99"}
                )
                rec_known = client.post(
                    "/api/v1/auth/recovery/request", json={"identifier": "id_analyst"}
                )
                assert rec_unknown.status_code == 202 and rec_known.status_code == 202
                assert rec_unknown.json() == rec_known.json()

                handoff = client.post(
                    f"/api/v1/identity/admin/users/{analyst_id}/recovery-handoff",
                    headers=mfa_admin_h,
                )
                assert handoff.status_code == 201
                rec_code = handoff.json()["one_time_recovery_code"]

                # Wrong recovery code rejected
                assert (
                    client.post(
                        "/api/v1/auth/recovery/confirm",
                        json={
                            "username": "id_analyst",
                            "recovery_token": "kp-000000-111111",
                            "new_password": "NewAnalystPass#2026!",
                        },
                    ).status_code
                    == 401
                )

                # Confirm valid recovery rotates password and invalidates old analyst session!
                conf_rec = client.post(
                    "/api/v1/auth/recovery/confirm",
                    json={
                        "username": "id_analyst",
                        "recovery_token": rec_code,
                        "new_password": "NewAnalystPass#2026!",
                    },
                )
                assert conf_rec.status_code == 200
                assert conf_rec.json()["revoked_sessions_count"] >= 1
                assert client.get("/api/v1/auth/me", headers=analyst_h).status_code == 401

                # Replaying same recovery code fails with 409 RECOVERY_TOKEN_REUSED!
                replay_rec = client.post(
                    "/api/v1/auth/recovery/confirm",
                    json={
                        "username": "id_analyst",
                        "recovery_token": rec_code,
                        "new_password": "AnotherAnalystPass#2026!",
                    },
                )
                assert replay_rec.status_code == 409
                assert replay_rec.json()["error_code"] == "RECOVERY_TOKEN_REUSED"

                # 8. Self-registration approval & concurrent session limit (max=2)
                reg1 = client.post(
                    "/api/v1/auth/register",
                    json={
                        "username": "new_member_1",
                        "display_name": "Thành viên Mới",
                        "email": "new1@company.vn",
                        "requested_reason": "Xem báo cáo bán hàng",
                        "password": "NewMemberPass#2026!",
                    },
                )
                reg_dup = client.post(
                    "/api/v1/auth/register",
                    json={
                        "username": "id_admin",
                        "display_name": "Fake Admin",
                        "password": "NewMemberPass#2026!",
                    },
                )
                assert reg1.status_code == 202 and reg_dup.status_code == 202
                assert reg1.json() == reg_dup.json()

                adm_ws = client.get("/api/v1/identity/admin/workspace", headers=mfa_admin_h).json()
                pending_regs = [r for r in adm_ws["registration_requests"] if r["username"] == "new_member_1"]
                assert len(pending_regs) == 1
                dec_reg = client.post(
                    f"/api/v1/identity/admin/registrations/{pending_regs[0]['request_id']}/decide",
                    json={"decision": "APPROVE", "assigned_role": "viewer"},
                    headers=mfa_admin_h,
                )
                assert dec_reg.status_code == 200
                assert dec_reg.json()["status"] == "APPROVED"

                # Concurrent session eviction (max=2)
                toks = []
                for _ in range(3):
                    r = client.post(
                        "/api/v1/auth/login",
                        json={"username": "new_member_1", "password": "NewMemberPass#2026!"},
                    )
                    assert r.status_code == 200
                    toks.append(r.json()["access_token"])
                assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {toks[0]}"}).status_code == 401
                assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {toks[2]}"}).status_code == 200

                # 9. Access request grant -> revoke + self-approval blocked + admin escalation blocked
                esc_422 = client.post(
                    "/api/v1/identity/access-requests",
                    json={
                        "request_type": "ROLE_ELEVATION",
                        "requested_role": "admin",
                        "justification": "Try escalate",
                    },
                    headers=viewer_h,
                )
                assert esc_422.status_code == 422

                acc_create = client.post(
                    "/api/v1/identity/access-requests",
                    json={
                        "request_type": "ROLE_ELEVATION",
                        "requested_role": "analyst",
                        "justification": "Cần quyền xem phân tích dự báo",
                    },
                    headers=viewer_h,
                )
                assert acc_create.status_code == 201
                acc_id = acc_create.json()["request_id"]

                # Self-approval / requester == reviewer denied if admin tried approving own request
                self_req = client.post(
                    "/api/v1/identity/access-requests",
                    json={
                        "request_type": "LOCATION_SCOPE",
                        "requested_location_mode": "ALL_LOCATIONS",
                        "justification": "Test self approval guard",
                    },
                    headers=mfa_admin_h,
                )
                assert self_req.status_code == 201
                self_dec = client.post(
                    f"/api/v1/identity/access-requests/{self_req.json()['request_id']}/decide",
                    json={"decision": "APPROVE"},
                    headers=mfa_admin_h,
                )
                assert self_dec.status_code == 403
                assert self_dec.json()["error_code"] == "SELF_APPROVAL_FORBIDDEN"

                # Admin approves viewer -> analyst elevation, then revokes it (revoking active viewer sessions!)
                acc_ok = client.post(
                    f"/api/v1/identity/access-requests/{acc_id}/decide",
                    json={"decision": "APPROVE", "review_note": "Đồng ý nâng tạm thời"},
                    headers=mfa_admin_h,
                )
                assert acc_ok.status_code == 200
                # A new role takes effect on a fresh sign-in: the session opened under the old role is closed
                assert client.get("/api/v1/auth/me", headers=viewer_h).status_code == 401
                viewer_h = _login_bearer(client, "id_viewer", "IdViewerPass#2026!")
                assert client.get("/api/v1/auth/me", headers=viewer_h).json()["role"] == "analyst"

                acc_rev = client.post(
                    f"/api/v1/identity/access-requests/{acc_id}/revoke",
                    json={"review_note": "Hết thời hạn sử dụng"},
                    headers=mfa_admin_h,
                )
                assert acc_rev.status_code == 200
                assert acc_rev.json()["status"] == "REVOKED"
                assert client.get("/api/v1/auth/me", headers=viewer_h).status_code == 401

                # 10. ABAC runtime policy blocks Audit CSV export without MFA-verified session, allows MFA session!
                abac_res = client.post(
                    "/api/v1/identity/admin/abac/policies",
                    json={
                        "policy_name": "Require MFA for Audit Export",
                        "effect": "DENY",
                        "resource_domain": "REPORTS_EXPORT",
                        "action_scope": "EXPORT",
                        "condition_require_mfa": True,
                        "priority": 10,
                        "is_active": True,
                    },
                    headers=mfa_admin_h,
                )
                assert abac_res.status_code == 201

                mgr_export_denied = client.get("/api/v1/audit/events/export", headers=mgr_h)
                assert mgr_export_denied.status_code == 403
                assert mgr_export_denied.json()["error_code"] == "ABAC_POLICY_DENIED"

                adm_export_ok = client.get("/api/v1/audit/events/export", headers=mfa_admin_h)
                assert adm_export_ok.status_code == 200

                # 11. OIDC PKCE start + callback with RS256 JWKS + state single-use replay protection
                n_rsa, e_rsa, d_rsa = _generate_test_rsa_keypair()
                n_b = n_rsa.to_bytes((n_rsa.bit_length() + 7) // 8, "big")
                e_b = e_rsa.to_bytes((e_rsa.bit_length() + 7) // 8, "big")
                jwks_doc = {
                    "keys": [
                        {
                            "kty": "RSA",
                            "alg": "RS256",
                            "kid": "k_test_rsa",
                            "n": b64url_encode(n_b),
                            "e": b64url_encode(e_b),
                        }
                    ]
                }
                prov_res = client.put(
                    "/api/v1/identity/admin/oidc/providers/google",
                    json={
                        "display_name": "Google Workspace",
                        "is_enabled": True,
                        "client_id": "google-client-test-id",
                        "client_secret": "google-test-secret-xyz",
                        "issuer_url": "https://accounts.google.com",
                        "authorization_endpoint": "https://accounts.google.com/o/oauth2/v2/auth",
                        "token_endpoint": "https://oauth2.googleapis.com/token",
                        "jwks_uri": "https://www.googleapis.com/oauth2/v3/certs",
                        "redirect_uri": "http://127.0.0.1:3000/login",
                        "allowed_domains": ["company.vn"],
                        "auto_link_by_verified_email": False,
                    },
                    headers=mfa_admin_h,
                )
                assert prov_res.status_code == 200
                # Secret must never be leaked back in JSON!
                assert "google-test-secret-xyz" not in prov_res.text
                assert prov_res.json()["has_client_secret"] is True

                link_res = client.post(
                    "/api/v1/identity/admin/oidc/links",
                    json={
                        "user_id": analyst_id,
                        "provider_key": "google",
                        "subject_id": "g_sub_analyst_1",
                        "external_email": "analyst@company.vn",
                    },
                    headers=mfa_admin_h,
                )
                assert link_res.status_code == 201

                oidc_start = client.post("/api/v1/auth/oidc/google/start", json={})
                assert oidc_start.status_code == 200
                state_val = oidc_start.json()["state"]
                assert "code_challenge_method=S256" in oidc_start.json()["authorize_url"]

                # Read saved nonce from DB so our MockTransport signs valid ID token matching nonce
                with session_scope(settings) as s_oidc:
                    from app.modules.identity.crypto import hash_opaque_token
                    from app.modules.identity.models import IdentityAuthChallenge
                    from app.modules.sources.security import decrypt_source_secret

                    chl_row = s_oidc.scalar(
                        select(IdentityAuthChallenge).where(
                            IdentityAuthChallenge.token_hash == hash_opaque_token(state_val)
                        )
                    )
                    assert chl_row is not None
                    nonce_val = json.loads(
                        decrypt_source_secret(chl_row.nonce_or_verifier_encrypted or "", settings=settings)
                    )["nonce"]

                now_ep = int(time.time())
                signed_id_token = _sign_rs256_jwt(
                    {"alg": "RS256", "typ": "JWT", "kid": "k_test_rsa"},
                    {
                        "iss": "https://accounts.google.com",
                        "aud": "google-client-test-id",
                        "sub": "g_sub_analyst_1",
                        "nonce": nonce_val,
                        "email": "analyst@company.vn",
                        "email_verified": True,
                        "exp": now_ep + 300,
                    },
                    n=n_rsa,
                    d=d_rsa,
                )

                def _mock_oidc_transport(req: httpx.Request) -> httpx.Response:
                    if str(req.url) == "https://oauth2.googleapis.com/token":
                        return httpx.Response(200, json={"id_token": signed_id_token})
                    if str(req.url) == "https://www.googleapis.com/oauth2/v3/certs":
                        return httpx.Response(200, json=jwks_doc)
                    return httpx.Response(404)

                with session_scope(settings) as s_cb:
                    cb_login = complete_oidc_callback(
                        s_cb,
                        settings=settings,
                        provider_key="google",
                        state=state_val,
                        code="mock_auth_code_123",
                        client_ip="127.0.0.1",
                        user_agent="Mozilla/5.0 Chrome/130",
                        transport=httpx.MockTransport(_mock_oidc_transport),
                    )
                    assert cb_login.user.username == "id_analyst"

                # State replay is strictly blocked!
                replay_cb = client.post(
                    "/api/v1/auth/oidc/google/callback",
                    json={"state": state_val, "code": "mock_auth_code_123"},
                )
                assert replay_cb.status_code == 403
                assert replay_cb.json()["error_code"] == "OIDC_STATE_INVALID"

                # 12. Backup exclusion check: no MFA/OIDC/recovery secrets serialized into business_tables.json.gz
                bk_res = client.post(
                    "/api/v1/audit/backups",
                    json={"bundle_scope": "FULL_SYSTEM_CONSISTENT", "include_auth_partition": True},
                    headers=mfa_admin_h,
                )
                assert bk_res.status_code == 201, bk_res.text
                bk_dir = lake_dir.parent / bk_res.json()["bundle_relpath"]
                with gzip.open(bk_dir / "business_tables.json.gz", "rt", encoding="utf-8") as gz:
                    bk_doc = json.loads(gz.read())
                exported_names = set(bk_doc["table_order"])
                for forbidden_tbl in (
                    "identity_mfa_credentials",
                    "identity_recovery_tokens",
                    "identity_auth_challenges",
                    "identity_oidc_providers",
                    "identity_registration_requests",
                ):
                    assert forbidden_tbl not in exported_names
                assert "google-test-secret-xyz" not in json.dumps(bk_doc)
        finally:
            if prev_settings is None:
                app.dependency_overrides.pop(get_settings, None)
            else:
                app.dependency_overrides[get_settings] = prev_settings
