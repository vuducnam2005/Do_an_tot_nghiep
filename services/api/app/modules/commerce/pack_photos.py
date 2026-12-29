"""Find photos a pack merely borrowed from a smaller pack (the same image file on both products)."""

from __future__ import annotations

from collections.abc import Collection
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session, aliased

from app.modules.commerce.models import CommerceProductMedia
from app.modules.products.models import Product

PhotoStatus = Literal["OK", "MISSING", "WRONG_PACK"]


def borrowed_photo_ids(
    session: Session,
    *,
    source_namespace: str,
    product_ids: Collection[int] | None = None,
) -> dict[int, int]:
    """Return {media_db_id: product_db_id} for product photos that show a smaller pack.

    A product that has no purchase unit keeps its pack size in unit_conversion_factor ("Thùng 24 chai" -> 24).
    """
    if product_ids is not None and not product_ids:
        return {}
    pack, other_media, other = aliased(Product), aliased(CommerceProductMedia), aliased(Product)
    stmt = (
        select(CommerceProductMedia.id, CommerceProductMedia.product_id)
        .join(pack, pack.id == CommerceProductMedia.product_id)
        .where(
            CommerceProductMedia.source_namespace == source_namespace,
            CommerceProductMedia.variant_id.is_(None),
            pack.purchase_unit.is_(None),
            pack.unit_conversion_factor > 1,
            select(other_media.id)
            .join(other, other.id == other_media.product_id)
            .where(
                other_media.source_namespace == CommerceProductMedia.source_namespace,
                other_media.sha256_hex == CommerceProductMedia.sha256_hex,
                other_media.product_id != CommerceProductMedia.product_id,
                other_media.variant_id.is_(None),
                other.purchase_unit.is_(None),
                other.unit_conversion_factor < pack.unit_conversion_factor,
            )
            .exists(),
        )
    )
    if product_ids is not None:
        stmt = stmt.where(CommerceProductMedia.product_id.in_(sorted(product_ids)))
    return {int(media_id): int(product_id) for media_id, product_id in session.execute(stmt)}


def photo_status(has_photo: bool, *, borrowed: bool) -> PhotoStatus:
    if has_photo:
        return "OK"
    return "WRONG_PACK" if borrowed else "MISSING"
