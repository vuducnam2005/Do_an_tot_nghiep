"""Atomic PostgreSQL business product code allocator (SP0001, SP0002, ..., SP9999, SP10000)."""

from __future__ import annotations

from collections.abc import Iterable
import re

from sqlalchemy import select, text
from sqlalchemy.orm import Session

PRODUCT_CODE_RE = re.compile(r"^SP[0-9]{4,}$")


def format_product_code(seq_number: int) -> str:
    """Format a positive integer sequence into SP0001..SP9999..SP10000 (min 4 digits, no wrap)."""
    if seq_number < 1:
        raise ValueError("Product code sequence number must be >= 1.")
    return f"SP{seq_number:04d}"


def normalize_product_code_query(raw: str | None) -> str | None:
    """Normalize a user-entered SP code (e.g. 'sp0001' -> 'SP0001') if it matches format."""
    if not raw:
        return None
    cleaned = raw.strip().upper()
    if PRODUCT_CODE_RE.fullmatch(cleaned):
        return cleaned
    return None


def allocate_product_codes(
    session: Session,
    *,
    source_namespace: str,
    count: int = 1,
) -> list[str]:
    """Atomically allocate `count` monotonic SP codes for `source_namespace` via PostgreSQL upsert.

    Uses `INSERT ... ON CONFLICT DO UPDATE ... RETURNING last_number` so concurrent writers
    in the same namespace serialize cleanly at the counter row without ever colliding or reusing
    deleted/deactivated codes.
    """
    if count <= 0:
        return []
    row = session.execute(
        text(
            """
            INSERT INTO product_code_counters (source_namespace, last_number, updated_at)
            VALUES (:ns, :cnt, NOW())
            ON CONFLICT (source_namespace)
            DO UPDATE SET
                last_number = product_code_counters.last_number + EXCLUDED.last_number,
                updated_at = NOW()
            RETURNING last_number
            """
        ),
        {"ns": source_namespace, "cnt": int(count)},
    ).first()
    if row is None or row[0] is None:
        raise RuntimeError("Không thể cấp phát mã sản phẩm từ bộ đếm cơ sở dữ liệu.")
    end_num = int(row[0])
    start_num = end_num - int(count) + 1
    return [format_product_code(n) for n in range(start_num, end_num + 1)]


def load_product_code_lookup(
    session: Session,
    *,
    source_namespace: str,
    external_ids: Iterable[str] | None = None,
) -> dict[str, str]:
    """Return mapping `{external_product_id: product_code}` for products in `source_namespace`."""
    from app.modules.products.models import Product

    stmt = select(Product.external_product_id, Product.product_code).where(
        Product.source_namespace == source_namespace
    )
    if external_ids is not None:
        clean_ids = sorted({str(x).strip() for x in external_ids if x and str(x).strip()})
        if not clean_ids:
            return {}
        stmt = stmt.where(Product.external_product_id.in_(clean_ids))
    rows = session.execute(stmt).all()
    return {str(ext_id): str(code) for ext_id, code in rows if ext_id and code}


def load_external_id_by_product_code(
    session: Session,
    *,
    source_namespace: str,
    raw_ref: str,
) -> str | None:
    """Resolve a standardized SPxxxx code back to `external_product_id` for Gold/Sales filtering."""
    from app.modules.products.models import Product

    norm = normalize_product_code_query(raw_ref)
    if not norm:
        return None
    ext = session.scalar(
        select(Product.external_product_id).where(
            Product.source_namespace == source_namespace,
            Product.product_code == norm,
        )
    )
    return str(ext) if ext else None
