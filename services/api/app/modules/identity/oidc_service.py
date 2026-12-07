"""OIDC (Google / Microsoft) provider governance, PKCE auth start, token verification, and SSO links (IDENTITY-68)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import secrets
from typing import Any
from urllib.parse import urlencode, urlparse

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import (
    IdentityConflictError,
    IdentityForbiddenError,
    IdentityNotFoundError,
    IdentityValidationError,
    OidcProviderNotConfiguredError,
)
from app.modules.audit.writer import record_central_audit_event_safe
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic, LoginResponse, MfaLoginChallengeResponse
from app.modules.identity.crypto import (
    b64url_encode,
    build_pkce_pair,
    hash_opaque_token,
    verify_oidc_id_token,
)
from app.modules.identity.models import (
    IdentityAuthChallenge,
    IdentityOidcProvider,
    IdentitySsoLink,
    IdentityUserProfile,
)
from app.modules.identity.schemas import (
    IdentityOidcProviderPublic,
    IdentitySsoLinkPublic,
    OidcProviderKey,
    OidcStartResponse,
    PublicOidcProviderSummary,
    UpsertOidcProviderRequest,
)
from app.modules.sources.security import (
    decrypt_source_secret,
    encrypt_source_secret,
    mask_secret,
    validate_connector_url,
)

_OIDC_PKCE_TTL = timedelta(minutes=10)
_DEFAULT_PROVIDER_META: dict[OidcProviderKey, dict[str, str]] = {
    "google": {
        "display_name": "Google Workspace",
        "issuer_url": "https://accounts.google.com",
        "authorization_endpoint": "https://accounts.google.com/o/oauth2/v2/auth",
        "token_endpoint": "https://oauth2.googleapis.com/token",
        "jwks_uri": "https://www.googleapis.com/oauth2/v3/certs",
    },
    "microsoft": {
        "display_name": "Microsoft Entra ID",
        "issuer_url": "https://login.microsoftonline.com/common/v2.0",
        "authorization_endpoint": "https://login.microsoftonline.com/common/oauth2/v2.0/authorize",
        "token_endpoint": "https://login.microsoftonline.com/common/oauth2/v2.0/token",
        "jwks_uri": "https://login.microsoftonline.com/common/discovery/v2.0/keys",
    },
}


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _gen_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(10)}"


def _resolve_effective_provider(
    session: Session,
    *,
    settings: Settings,
    provider_key: OidcProviderKey,
) -> dict[str, Any]:
    defaults = _DEFAULT_PROVIDER_META[provider_key]
    row = session.scalar(
        select(IdentityOidcProvider).where(IdentityOidcProvider.provider_key == provider_key)
    )
    if provider_key == "google":
        env_cid = settings.oidc_google_client_id
        env_sec = settings.oidc_google_client_secret
        env_redir = settings.oidc_google_redirect_uri
    else:
        env_cid = settings.oidc_microsoft_client_id
        env_sec = settings.oidc_microsoft_client_secret
        env_redir = settings.oidc_microsoft_redirect_uri

    client_id = (row.client_id if row and row.client_id else env_cid).strip()
    has_secret = bool(
        (row is not None and row.client_secret_encrypted) or env_sec
    )
    client_secret = (
        decrypt_source_secret(row.client_secret_encrypted, settings=settings)
        if row is not None and row.client_secret_encrypted
        else env_sec
    )
    redirect_uri = (row.redirect_uri if row and row.redirect_uri else env_redir).strip()
    issuer_url = (row.issuer_url if row and row.issuer_url else defaults["issuer_url"]).strip()
    auth_ep = (
        row.authorization_endpoint
        if row and row.authorization_endpoint
        else defaults["authorization_endpoint"]
    ).strip()
    token_ep = (
        row.token_endpoint if row and row.token_endpoint else defaults["token_endpoint"]
    ).strip()
    jwks_uri = (row.jwks_uri if row and row.jwks_uri else defaults["jwks_uri"]).strip()
    allowed_domains = [
        d.strip().lower()
        for d in ((row.allowed_domains_csv if row else "") or "").split(",")
        if d.strip()
    ]
    is_enabled = bool(row.is_enabled) if row is not None else bool(client_id and client_secret and redirect_uri)
    configured = bool(client_id and has_secret and redirect_uri and auth_ep and token_ep)
    return {
        "provider_key": provider_key,
        "display_name": row.display_name if row is not None else defaults["display_name"],
        "is_enabled": is_enabled,
        "configured": configured,
        "client_id": client_id,
        "client_secret": client_secret,
        "has_client_secret": has_secret,
        "issuer_url": issuer_url,
        "authorization_endpoint": auth_ep,
        "token_endpoint": token_ep,
        "jwks_uri": jwks_uri,
        "redirect_uri": redirect_uri,
        "allowed_domains": allowed_domains,
        "auto_link_by_verified_email": bool(row.auto_link_by_verified_email) if row else False,
    }


def list_public_oidc_providers(
    session: Session, *, settings: Settings
) -> list[PublicOidcProviderSummary]:
    items: list[PublicOidcProviderSummary] = []
    for pkey in ("google", "microsoft"):
        eff = _resolve_effective_provider(session, settings=settings, provider_key=pkey)
        items.append(
            PublicOidcProviderSummary(
                provider_key=pkey,
                display_name=eff["display_name"],
                configured=eff["configured"],
                enabled=eff["is_enabled"] and eff["configured"],
                live_verified=False,
            )
        )
    return items


def list_admin_oidc_providers(
    session: Session, *, settings: Settings
) -> list[IdentityOidcProviderPublic]:
    items: list[IdentityOidcProviderPublic] = []
    for pkey in ("google", "microsoft"):
        eff = _resolve_effective_provider(session, settings=settings, provider_key=pkey)
        cid = eff["client_id"]
        items.append(
            IdentityOidcProviderPublic(
                provider_key=pkey,
                display_name=eff["display_name"],
                is_enabled=eff["is_enabled"],
                configured=eff["configured"],
                client_id_preview=mask_secret(cid) if cid else None,
                has_client_secret=eff["has_client_secret"],
                issuer_url=eff["issuer_url"],
                authorization_endpoint=eff["authorization_endpoint"],
                token_endpoint=eff["token_endpoint"],
                jwks_uri=eff["jwks_uri"],
                redirect_uri=eff["redirect_uri"],
                allowed_domains=eff["allowed_domains"],
                auto_link_by_verified_email=eff["auto_link_by_verified_email"],
                live_verified=False,
            )
        )
    return items


def _validate_oidc_redirect_uri(raw_url: str, *, settings: Settings) -> str:
    """Validate browser OIDC callback URI (HTTPS in production, loopback HTTP allowed locally)."""
    cleaned = (raw_url or "").strip()
    if not cleaned or any(ch.isspace() for ch in cleaned):
        raise IdentityValidationError("Địa chỉ chuyển hướng liên kết (Redirect URI) không hợp lệ.")
    parsed = urlparse(cleaned)
    scheme = parsed.scheme.lower()
    host = (parsed.hostname or "").lower().rstrip(".")
    if (
        not parsed.netloc
        or not host
        or parsed.username is not None
        or parsed.password is not None
        or parsed.fragment
    ):
        raise IdentityValidationError("Địa chỉ chuyển hướng liên kết (Redirect URI) không hợp lệ.")
    if scheme == "https":
        return cleaned
    if (
        scheme == "http"
        and settings.api_env.strip().lower() != "production"
        and host in {"127.0.0.1", "localhost", "::1"}
    ):
        return cleaned
    raise IdentityValidationError(
        "Địa chỉ chuyển hướng liên kết phải dùng HTTPS (hoặc localhost/127.0.0.1 trong môi trường phát triển)."
    )


def upsert_oidc_provider_config(
    session: Session,
    *,
    settings: Settings,
    admin_user: AuthUserPublic,
    provider_key: OidcProviderKey,
    payload: UpsertOidcProviderRequest,
) -> IdentityOidcProviderPublic:
    """Create or update Google/Microsoft OIDC configuration with encrypted client_secret & SSRF URL checks."""
    now = _utc_now()
    for _url_label, raw_url in (
        ("issuer_url", payload.issuer_url),
        ("authorization_endpoint", payload.authorization_endpoint),
        ("token_endpoint", payload.token_endpoint),
        ("jwks_uri", payload.jwks_uri),
    ):
        if raw_url.strip():
            validate_connector_url(raw_url.strip(), settings=settings)
    if payload.redirect_uri.strip():
        _validate_oidc_redirect_uri(payload.redirect_uri.strip(), settings=settings)

    row = session.scalar(
        select(IdentityOidcProvider).where(IdentityOidcProvider.provider_key == provider_key)
    )
    defaults = _DEFAULT_PROVIDER_META[provider_key]
    if row is None:
        row = IdentityOidcProvider(
            provider_key=provider_key,
            display_name=payload.display_name.strip(),
        )
        session.add(row)

    row.display_name = payload.display_name.strip()
    row.is_enabled = bool(payload.is_enabled)
    row.client_id = payload.client_id.strip()
    if payload.client_secret is not None and payload.client_secret.strip():
        row.client_secret_encrypted = encrypt_source_secret(
            payload.client_secret.strip(), settings=settings
        )
    row.issuer_url = payload.issuer_url.strip() or defaults["issuer_url"]
    row.authorization_endpoint = (
        payload.authorization_endpoint.strip() or defaults["authorization_endpoint"]
    )
    row.token_endpoint = payload.token_endpoint.strip() or defaults["token_endpoint"]
    row.jwks_uri = payload.jwks_uri.strip() or defaults["jwks_uri"]
    row.redirect_uri = payload.redirect_uri.strip()
    row.allowed_domains_csv = ",".join(
        d.strip().lower() for d in payload.allowed_domains if d.strip()
    )
    row.auto_link_by_verified_email = bool(payload.auto_link_by_verified_email)
    row.updated_by_user_id = admin_user.id
    row.updated_at = now

    if row.is_enabled and (not row.client_id or not row.client_secret_encrypted or not row.redirect_uri):
        raise IdentityValidationError(
            "Không thể bật đăng nhập liên kết khi chưa cấu hình đủ Client ID, Client Secret và Redirect URI."
        )

    auth_ns = settings.sales_default_namespace.strip() or "default_retail"
    record_central_audit_event_safe(
        session,
        source_namespace=auth_ns,
        event_domain="ACCESS_CONTROL",
        event_action="OIDC_PROVIDER_UPDATED",
        severity="WARNING",
        actor_user_id=admin_user.id,
        actor_username=admin_user.username,
        actor_role=admin_user.role,
        target_type="OIDC_PROVIDER",
        target_id=provider_key,
        outcome="SUCCEEDED",
        summary_vi=f"Cập nhật cấu hình đăng nhập liên kết {provider_key} (bật={row.is_enabled}).",
        details={
            "provider_key": provider_key,
            "is_enabled": row.is_enabled,
            "auto_link_by_verified_email": row.auto_link_by_verified_email,
        },
        now=now,
    )
    session.commit()
    return [
        p for p in list_admin_oidc_providers(session, settings=settings) if p.provider_key == provider_key
    ][0]


def start_oidc_authorization(
    session: Session,
    *,
    settings: Settings,
    provider_key: OidcProviderKey,
    redirect_uri_override: str | None = None,
    client_ip: str | None = None,
) -> OidcStartResponse:
    """Fail-closed OIDC Authorization Code + PKCE S256 initiation returning signed state challenge."""
    eff = _resolve_effective_provider(session, settings=settings, provider_key=provider_key)
    if not eff["configured"] or not eff["is_enabled"]:
        raise OidcProviderNotConfiguredError(
            f"Đăng nhập liên kết {eff['display_name']} chưa được cấu hình hoặc đang tắt."
        )

    redirect_uri = (redirect_uri_override or eff["redirect_uri"]).strip()
    if redirect_uri != eff["redirect_uri"]:
        raise IdentityValidationError(
            "Địa chỉ chuyển hướng không khớp với cấu hình cho phép của nhà cung cấp."
        )

    now = _utc_now()
    expires_at = now + _OIDC_PKCE_TTL
    raw_state = f"oidc_{secrets.token_urlsafe(24)}"
    nonce = secrets.token_urlsafe(24)
    code_verifier, code_challenge = build_pkce_pair()

    bundle_json = json.dumps(
        {
            "nonce": nonce,
            "code_verifier": code_verifier,
            "redirect_uri": redirect_uri,
        },
        ensure_ascii=False,
    )
    challenge = IdentityAuthChallenge(
        public_id=_gen_id("chl"),
        challenge_type="OIDC_PKCE",
        token_hash=hash_opaque_token(raw_state),
        user_id=None,
        provider_key=provider_key,
        nonce_or_verifier_encrypted=encrypt_source_secret(bundle_json, settings=settings),
        client_ip=client_ip,
        attempt_count=0,
        expires_at=expires_at,
        consumed_at=None,
        created_at=now,
    )
    session.add(challenge)
    session.commit()

    query = urlencode(
        {
            "client_id": eff["client_id"],
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": "openid email profile",
            "state": raw_state,
            "nonce": nonce,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
        }
    )
    sep = "&" if "?" in eff["authorization_endpoint"] else "?"
    return OidcStartResponse(
        provider_key=provider_key,
        state=raw_state,
        authorize_url=f"{eff['authorization_endpoint']}{sep}{query}",
        expires_at=expires_at,
        live_verified=False,
    )


def complete_oidc_callback(
    session: Session,
    *,
    settings: Settings,
    provider_key: OidcProviderKey,
    state: str,
    code: str,
    client_ip: str | None = None,
    user_agent: str | None = None,
    transport: httpx.BaseTransport | None = None,
) -> LoginResponse | MfaLoginChallengeResponse:
    """Verify single-use PKCE state, exchange code at token endpoint, verify ID token, and resolve SSO user."""
    from app.modules.identity.service import issue_session_or_mfa_challenge_for_user

    eff = _resolve_effective_provider(session, settings=settings, provider_key=provider_key)
    if not eff["configured"] or not eff["is_enabled"]:
        raise OidcProviderNotConfiguredError(
            f"Đăng nhập liên kết {eff['display_name']} chưa được cấu hình hoặc đang tắt."
        )

    now = _utc_now()
    challenge = session.scalar(
        select(IdentityAuthChallenge)
        .where(
            IdentityAuthChallenge.token_hash == hash_opaque_token(state.strip()),
            IdentityAuthChallenge.challenge_type == "OIDC_PKCE",
            IdentityAuthChallenge.provider_key == provider_key,
        )
        .with_for_update()
    )
    if challenge is None or challenge.consumed_at is not None:
        raise IdentityForbiddenError(
            "Phiên chuyển hướng đăng nhập liên kết không hợp lệ hoặc đã được sử dụng.",
            error_code="OIDC_STATE_INVALID",
        )
    exp_dt = (
        challenge.expires_at.replace(tzinfo=timezone.utc)
        if challenge.expires_at.tzinfo is None
        else challenge.expires_at.astimezone(timezone.utc)
    )
    if exp_dt <= now:
        raise IdentityForbiddenError(
            "Phiên chuyển hướng đăng nhập liên kết đã hết hạn.",
            error_code="OIDC_STATE_EXPIRED",
        )

    challenge.consumed_at = now
    session.commit()

    bundle = json.loads(
        decrypt_source_secret(challenge.nonce_or_verifier_encrypted or "", settings=settings)
    )
    expected_nonce = str(bundle["nonce"])
    code_verifier = str(bundle["code_verifier"])
    redirect_uri = str(bundle["redirect_uri"])

    # Validate outbound URLs before connecting (unless an injected mock transport is supplied in tests).
    if transport is None:
        validate_connector_url(eff["token_endpoint"], settings=settings)
        if eff["jwks_uri"]:
            validate_connector_url(eff["jwks_uri"], settings=settings)

    try:
        with httpx.Client(timeout=10.0, follow_redirects=False, transport=transport) as client:
            tok_resp = client.post(
                eff["token_endpoint"],
                data={
                    "grant_type": "authorization_code",
                    "code": code.strip(),
                    "redirect_uri": redirect_uri,
                    "client_id": eff["client_id"],
                    "client_secret": eff["client_secret"],
                    "code_verifier": code_verifier,
                },
                headers={"Accept": "application/json"},
            )
            if tok_resp.status_code != 200:
                raise OidcProviderNotConfiguredError(
                    "Không thể đổi mã xác thực từ nhà cung cấp đăng nhập liên kết.",
                    error_code="OIDC_TOKEN_EXCHANGE_FAILED",
                )
            tok_data = dict(tok_resp.json())
            id_token = str(tok_data.get("id_token") or "")
            jwks_keys: list[dict[str, Any]] | None = None
            if eff["jwks_uri"]:
                jwks_resp = client.get(eff["jwks_uri"], headers={"Accept": "application/json"})
                if jwks_resp.status_code == 200:
                    jwks_keys = list(dict(jwks_resp.json()).get("keys") or [])
    except OidcProviderNotConfiguredError:
        raise
    except Exception as exc:
        raise OidcProviderNotConfiguredError(
            "Không thể kết nối tới máy chủ xác thực ngoài.",
            error_code="OIDC_PROVIDER_UNREACHABLE",
        ) from exc

    claims = verify_oidc_id_token(
        id_token,
        expected_issuer=eff["issuer_url"],
        expected_audience=eff["client_id"],
        expected_nonce=expected_nonce,
        jwks_keys=jwks_keys,
        shared_hs256_secret=eff["client_secret"] if transport is not None else None,
    )

    subject_id = str(claims["sub"]).strip()
    ext_email = str(claims.get("email") or "").strip().lower() or None
    email_verified = bool(claims.get("email_verified"))

    if eff["allowed_domains"]:
        domain_part = ext_email.split("@", 1)[1] if ext_email and "@" in ext_email else ""
        if domain_part not in eff["allowed_domains"]:
            raise IdentityForbiddenError(
                "Tên miền thư điện tử không thuộc danh sách được phép đăng nhập liên kết.",
                error_code="OIDC_DOMAIN_DENIED",
            )

    link = session.scalar(
        select(IdentitySsoLink).where(
            IdentitySsoLink.provider_key == provider_key,
            IdentitySsoLink.subject_id == subject_id,
        )
    )
    user: AuthUser | None = None
    if link is not None:
        user = session.scalar(select(AuthUser).where(AuthUser.id == link.user_id))
        link.last_login_at = now
        if ext_email:
            link.external_email = ext_email
    elif eff["auto_link_by_verified_email"] and email_verified and ext_email:
        profile = session.scalar(
            select(IdentityUserProfile).where(
                IdentityUserProfile.email == ext_email
            )
        )
        if profile is not None:
            candidate = session.scalar(select(AuthUser).where(AuthUser.id == profile.user_id))
            # Never auto-link a non-linked external subject into an admin account without explicit prior link.
            if candidate is not None and candidate.is_active and candidate.role != "admin":
                user = candidate
                new_link = IdentitySsoLink(
                    public_id=_gen_id("ssol"),
                    user_id=candidate.id,
                    provider_key=provider_key,
                    subject_id=subject_id,
                    external_email=ext_email,
                    linked_by_user_id=None,
                    last_login_at=now,
                    created_at=now,
                )
                session.add(new_link)

    if user is None or not user.is_active:
        raise IdentityForbiddenError(
            "Tài khoản liên kết chưa được gắn với thành viên đang hoạt động trong hệ thống.",
            error_code="SSO_ACCOUNT_NOT_LINKED",
        )

    auth_ns = settings.sales_default_namespace.strip() or "default_retail"
    record_central_audit_event_safe(
        session,
        source_namespace=auth_ns,
        event_domain="AUTH",
        event_action="OIDC_LOGIN_SUCCEEDED",
        severity="INFO",
        actor_user_id=user.id,
        actor_username=user.username,
        actor_role=user.role,
        target_type="OIDC_PROVIDER",
        target_id=provider_key,
        outcome="SUCCEEDED",
        client_ip=client_ip,
        summary_vi=f"Xác thực liên kết {provider_key} thành công cho {user.username}.",
        now=now,
    )
    session.commit()
    return issue_session_or_mfa_challenge_for_user(
        session,
        settings=settings,
        user=user,
        auth_method=f"OIDC_{provider_key.upper()}",
        client_ip=client_ip,
        user_agent=user_agent,
    )


def list_user_sso_links(
    session: Session, *, user_id: int
) -> list[IdentitySsoLinkPublic]:
    rows = list(
        session.scalars(
            select(IdentitySsoLink)
            .where(IdentitySsoLink.user_id == user_id)
            .order_by(IdentitySsoLink.created_at.desc())
        )
    )
    return [
        IdentitySsoLinkPublic(
            link_id=r.public_id,
            provider_key=r.provider_key,  # type: ignore[arg-type]
            display_name=_DEFAULT_PROVIDER_META.get(
                r.provider_key, {"display_name": r.provider_key}  # type: ignore[arg-type]
            )["display_name"],
            external_email=r.external_email,
            last_login_at=r.last_login_at,
            created_at=r.created_at,
        )
        for r in rows
    ]


def unlink_own_sso_link(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    provider_key: OidcProviderKey,
) -> None:
    row = session.scalar(
        select(IdentitySsoLink).where(
            IdentitySsoLink.user_id == current_user.id,
            IdentitySsoLink.provider_key == provider_key,
        )
    )
    if row is None:
        raise IdentityNotFoundError("Không tìm thấy liên kết đăng nhập này trên tài khoản của bạn.")
    session.delete(row)
    auth_ns = settings.sales_default_namespace.strip() or "default_retail"
    record_central_audit_event_safe(
        session,
        source_namespace=auth_ns,
        event_domain="AUTH",
        event_action="OIDC_LINK_REMOVED",
        severity="WARNING",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        target_type="OIDC_PROVIDER",
        target_id=provider_key,
        outcome="SUCCEEDED",
        summary_vi=f"Người dùng {current_user.username} đã gỡ liên kết đăng nhập {provider_key}.",
    )
    session.commit()


def link_user_sso_subject_admin(
    session: Session,
    *,
    settings: Settings,
    admin_user: AuthUserPublic,
    target_user_id: int,
    provider_key: OidcProviderKey,
    subject_id: str,
    external_email: str | None = None,
) -> IdentitySsoLinkPublic:
    """Explicit admin/controlled link between an internal AuthUser and an OIDC subject."""
    target = session.scalar(select(AuthUser).where(AuthUser.id == target_user_id))
    if target is None:
        raise IdentityNotFoundError("Không tìm thấy tài khoản thành viên để liên kết.")
    dup = session.scalar(
        select(IdentitySsoLink).where(
            IdentitySsoLink.provider_key == provider_key,
            IdentitySsoLink.subject_id == subject_id.strip(),
        )
    )
    if dup is not None:
        raise IdentityConflictError("Định danh nhà cung cấp ngoài này đã được liên kết với tài khoản khác.")

    now = _utc_now()
    existing = session.scalar(
        select(IdentitySsoLink).where(
            IdentitySsoLink.user_id == target_user_id,
            IdentitySsoLink.provider_key == provider_key,
        )
    )
    if existing is None:
        existing = IdentitySsoLink(
            public_id=_gen_id("ssol"),
            user_id=target_user_id,
            provider_key=provider_key,
            subject_id=subject_id.strip(),
            external_email=external_email.strip().lower() if external_email else None,
            linked_by_user_id=admin_user.id,
            created_at=now,
        )
        session.add(existing)
    else:
        existing.subject_id = subject_id.strip()
        existing.external_email = external_email.strip().lower() if external_email else None
        existing.linked_by_user_id = admin_user.id

    auth_ns = settings.sales_default_namespace.strip() or "default_retail"
    record_central_audit_event_safe(
        session,
        source_namespace=auth_ns,
        event_domain="ACCESS_CONTROL",
        event_action="OIDC_LINK_CREATED",
        severity="WARNING",
        actor_user_id=admin_user.id,
        actor_username=admin_user.username,
        actor_role=admin_user.role,
        target_type="AUTH_USER",
        target_id=target.username,
        outcome="SUCCEEDED",
        summary_vi=f"Liên kết đăng nhập {provider_key} cho thành viên {target.username}.",
    )
    session.commit()
    return IdentitySsoLinkPublic(
        link_id=existing.public_id,
        provider_key=provider_key,
        display_name=_DEFAULT_PROVIDER_META[provider_key]["display_name"],
        external_email=existing.external_email,
        last_login_at=existing.last_login_at,
        created_at=existing.created_at,
    )
