"""Separate public Storefront customer authentication, session, and address book (never uses auth_users)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import secrets
from typing import Annotated

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, Request
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import AppServiceError, AuthenticationRequiredError, InvalidCredentialsError
from app.db.session import session_scope
from app.modules.auth.rate_limiter import LocalLoginRateLimiter
from app.modules.commerce.models import StorefrontCustomerAccount, StorefrontCustomerSession
from app.modules.customers.models import CustomerPiiIdentity, CustomerProfile
from app.modules.sales.profiles import resolve_sales_source_profile
from app.modules.sources.security import encrypt_source_secret

_PH = PasswordHasher()
_DUMMY_HASH = _PH.hash("StorefrontDummy#TimingSafe2026")
_CUSTOMER_LIMITER = LocalLoginRateLimiter(max_failures=6, max_ip_failures=40, window_seconds=900.0)
CUSTOMER_SESSION_TTL = timedelta(days=7)


@dataclass(frozen=True)
class CustomerPrincipal:
    id: int
    public_id: str
    tenant_id: int | None
    source_namespace: str
    customer_profile_id: int | None
    email: str
    full_name: str
    phone: str | None
    status: str


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _blind_hash(value: str, settings: Settings) -> str:
    key = (settings.source_secret_key or "rdai-dev-blind-index-key").encode("utf-8")
    return hashlib.sha256(key + b":" + value.strip().lower().encode("utf-8")).hexdigest()


def get_customer_rate_limiter() -> LocalLoginRateLimiter:
    return _CUSTOMER_LIMITER


def register_customer_account(
    session: Session,
    *,
    settings: Settings,
    email: str,
    password: str,
    full_name: str,
    phone: str | None = None,
    client_ip: str = "unknown",
    user_agent: str | None = None,
) -> tuple[CustomerPrincipal, str, datetime]:
    profile = resolve_sales_source_profile(settings)
    ns = profile.source_namespace
    norm_email = email.strip().lower()
    norm_phone = "".join(ch for ch in (phone or "") if ch.isdigit()) or None
    existing = session.scalar(
        select(StorefrontCustomerAccount).where(
            StorefrontCustomerAccount.source_namespace == ns,
            StorefrontCustomerAccount.email_normalized == norm_email,
        )
    )
    if existing is not None:
        raise AppServiceError(
            409,
            "CUSTOMER_EMAIL_EXISTS",
            "Email này đã được đăng ký tài khoản mua hàng. Vui lòng đăng nhập hoặc dùng email khác.",
        )

    now = _now()
    tenant_id: int | None = None
    try:
        from app.modules.tenant.context import DEFAULT_TENANT_CODE
        from app.modules.tenant.models import Tenant

        default_tenant = session.scalar(select(Tenant).where(Tenant.tenant_code == DEFAULT_TENANT_CODE))
        tenant_id = int(default_tenant.id) if default_tenant is not None else None
    except Exception:
        tenant_id = None

    # Create a dedicated CRM CustomerProfile with profile_origin='ONLINE_STOREFRONT' (no internal AuthUser row!).
    crm_profile = CustomerProfile(
        public_id=f"cus_{secrets.token_hex(10)}",
        source_namespace=ns,
        customer_code=f"ONL-{secrets.token_hex(6).upper()}",
        external_customer_ref=f"sf_{secrets.token_hex(10)}",
        privacy_status="ACTIVE",
        consent_status="TRANSACTIONAL_ONLY",
        profile_origin="MANUAL_REGISTRATION",
        acquisition_channel="ONLINE_STOREFRONT",
        data_classification=profile.data_classification,
        created_at=now,
        updated_at=now,
    )
    session.add(crm_profile)
    session.flush()

    local_part, _, domain = norm_email.partition("@")
    masked_email = f"{local_part[:1]}***@{domain}" if domain else "***"
    masked_phone = f"***{norm_phone[-4:]}" if norm_phone and len(norm_phone) >= 4 else None
    session.add(
        CustomerPiiIdentity(
            customer_id=crm_profile.id,
            source_namespace=ns,
            full_name=full_name.strip()[:120],
            phone=norm_phone,
            phone_masked=masked_phone,
            email=norm_email,
            email_masked=masked_email,
            created_at=now,
            updated_at=now,
        )
    )

    account = StorefrontCustomerAccount(
        public_id=f"scus_{secrets.token_hex(10)}",
        tenant_id=tenant_id,
        source_namespace=ns,
        customer_profile_id=crm_profile.id,
        email_normalized=norm_email,
        phone_normalized=norm_phone,
        full_name=full_name.strip()[:120],
        password_hash=_PH.hash(password),
        email_verified=False,
        phone_verified=False,
        status="ACTIVE",
        last_login_at=now,
        created_at=now,
        updated_at=now,
    )
    session.add(account)
    session.flush()

    raw_token = f"csts_{secrets.token_urlsafe(32)}"
    expires_at = now + CUSTOMER_SESSION_TTL
    session.add(
        StorefrontCustomerSession(
            public_id=f"cses_{secrets.token_hex(10)}",
            customer_account_id=account.id,
            token_hash=_hash_token(raw_token),
            client_ip=(client_ip or "")[:64] or None,
            user_agent=(user_agent or "")[:250] or None,
            created_at=now,
            expires_at=expires_at,
            last_seen_at=now,
        )
    )
    session.commit()
    return _to_principal(account), raw_token, expires_at


def login_customer_account(
    session: Session,
    *,
    settings: Settings,
    email: str,
    password: str,
    client_ip: str = "unknown",
    user_agent: str | None = None,
) -> tuple[CustomerPrincipal, str, datetime]:
    profile = resolve_sales_source_profile(settings)
    ns = profile.source_namespace
    norm_email = email.strip().lower()
    _CUSTOMER_LIMITER.check_allowed(norm_email, client_ip)
    account = session.scalar(
        select(StorefrontCustomerAccount).where(
            StorefrontCustomerAccount.source_namespace == ns,
            StorefrontCustomerAccount.email_normalized == norm_email,
        )
    )
    if account is None or account.status != "ACTIVE":
        try:
            _PH.verify(_DUMMY_HASH, password)
        except VerifyMismatchError:
            pass
        _CUSTOMER_LIMITER.record_failure(norm_email, client_ip)
        raise InvalidCredentialsError("Email hoặc mật khẩu không chính xác.")

    try:
        _PH.verify(account.password_hash, password)
    except Exception:
        _CUSTOMER_LIMITER.record_failure(norm_email, client_ip)
        raise InvalidCredentialsError("Email hoặc mật khẩu không chính xác.") from None

    _CUSTOMER_LIMITER.clear_key(norm_email, client_ip)
    now = _now()
    account.last_login_at = now
    account.updated_at = now
    raw_token = f"csts_{secrets.token_urlsafe(32)}"
    expires_at = now + CUSTOMER_SESSION_TTL
    session.add(
        StorefrontCustomerSession(
            public_id=f"cses_{secrets.token_hex(10)}",
            customer_account_id=account.id,
            token_hash=_hash_token(raw_token),
            client_ip=(client_ip or "")[:64] or None,
            user_agent=(user_agent or "")[:250] or None,
            created_at=now,
            expires_at=expires_at,
            last_seen_at=now,
        )
    )
    session.commit()
    return _to_principal(account), raw_token, expires_at


def verify_customer_token(session: Session, *, raw_token: str) -> CustomerPrincipal:
    # Strictly reject staff tokens (never prefixed csts_).
    if not raw_token or not raw_token.startswith("csts_"):
        raise AuthenticationRequiredError("Phiên đăng nhập khách hàng không hợp lệ.")
    now = _now()
    token_hash = _hash_token(raw_token)
    row = session.execute(
        select(StorefrontCustomerSession, StorefrontCustomerAccount)
        .join(
            StorefrontCustomerAccount,
            StorefrontCustomerAccount.id == StorefrontCustomerSession.customer_account_id,
        )
        .where(StorefrontCustomerSession.token_hash == token_hash)
    ).first()
    if row is None:
        raise AuthenticationRequiredError("Phiên đăng nhập khách hàng không tồn tại hoặc đã hết hạn.")
    ses, acc = row
    exp = ses.expires_at.replace(tzinfo=timezone.utc) if ses.expires_at.tzinfo is None else ses.expires_at
    if ses.revoked_at is not None or exp <= now or acc.status != "ACTIVE":
        raise AuthenticationRequiredError("Phiên đăng nhập khách hàng đã kết thúc.")
    ses.last_seen_at = now
    session.commit()
    return _to_principal(acc)


def revoke_customer_token(session: Session, *, raw_token: str) -> None:
    if not raw_token or not raw_token.startswith("csts_"):
        return
    token_hash = _hash_token(raw_token)
    session.execute(
        update(StorefrontCustomerSession)
        .where(
            StorefrontCustomerSession.token_hash == token_hash,
            StorefrontCustomerSession.revoked_at.is_(None),
        )
        .values(revoked_at=_now())
    )
    session.commit()


def change_customer_password(
    session: Session,
    *,
    customer_id: int,
    current_password: str,
    new_password: str,
    client_ip: str = "unknown",
) -> tuple[CustomerPrincipal, str, datetime]:
    acc = session.get(StorefrontCustomerAccount, customer_id)
    if acc is None or acc.status != "ACTIVE":
        raise AuthenticationRequiredError("Tài khoản khách hàng không hợp lệ.")
    rl_key = f"cust_cpw:{acc.email_normalized}"
    _CUSTOMER_LIMITER.check_allowed(rl_key, client_ip)
    try:
        _PH.verify(acc.password_hash, current_password)
    except Exception:
        _CUSTOMER_LIMITER.record_failure(rl_key, client_ip)
        raise InvalidCredentialsError("Mật khẩu hiện tại không chính xác.") from None
    _CUSTOMER_LIMITER.clear_key(rl_key, client_ip)
    now = _now()
    acc.password_hash = _PH.hash(new_password)
    acc.updated_at = now
    session.execute(
        update(StorefrontCustomerSession)
        .where(
            StorefrontCustomerSession.customer_account_id == acc.id,
            StorefrontCustomerSession.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    raw_token = f"csts_{secrets.token_urlsafe(32)}"
    expires_at = now + CUSTOMER_SESSION_TTL
    session.add(
        StorefrontCustomerSession(
            public_id=f"cses_{secrets.token_hex(10)}",
            customer_account_id=acc.id,
            token_hash=_hash_token(raw_token),
            client_ip=(client_ip or "")[:64] or None,
            created_at=now,
            expires_at=expires_at,
            last_seen_at=now,
        )
    )
    session.commit()
    return _to_principal(acc), raw_token, expires_at


def _to_principal(acc: StorefrontCustomerAccount) -> CustomerPrincipal:
    return CustomerPrincipal(
        id=int(acc.id),
        public_id=acc.public_id,
        tenant_id=int(acc.tenant_id) if acc.tenant_id is not None else None,
        source_namespace=acc.source_namespace,
        customer_profile_id=int(acc.customer_profile_id) if acc.customer_profile_id is not None else None,
        email=acc.email_normalized,
        full_name=acc.full_name,
        phone=acc.phone_normalized,
        status=acc.status,
    )


def extract_customer_bearer(request: Request) -> str | None:
    raw = request.headers.get("authorization", "")
    if raw.lower().startswith("bearer "):
        tok = raw[7:].strip()
        return tok if tok.startswith("csts_") else None
    return None


def require_customer(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
) -> CustomerPrincipal:
    tok = extract_customer_bearer(request)
    if not tok:
        raise AuthenticationRequiredError("Vui lòng đăng nhập tài khoản khách hàng để tiếp tục.")
    with session_scope(settings) as session:
        return verify_customer_token(session, raw_token=tok)


def get_optional_customer(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
) -> CustomerPrincipal | None:
    """Return authenticated customer principal if a valid storefront bearer token is present, else None."""
    tok = extract_customer_bearer(request)
    if not tok:
        return None
    try:
        with session_scope(settings) as session:
            return verify_customer_token(session, raw_token=tok)
    except AuthenticationRequiredError:
        return None
