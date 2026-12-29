"""Vietnamese accent-folding search helpers, pack-spec parsing, LIKE escaping & scoped TTL cache."""

from __future__ import annotations

from collections import OrderedDict
import re
import threading
import time
from typing import Any
import unicodedata

_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")
_PACK_WITH_QTY_RE = re.compile(
    r"\b(?P<container>túi|gói|hộp|chai|lon|lốc|lọ|tuýp|vỉ|cuộn|ly|bánh|thanh|bình|bộ)"
    r"\s+(?P<qty>\d+(?:[.,]\d+)?)\s*(?P<unit>lít|miếng|chiếc|cuộn|viên|gói|hộp|đôi|que|tờ|kg|ml|g|l|m)"
    r"(?=$|[\s,.)/;-])",
    re.IGNORECASE,
)
_STANDALONE_SIZE_RE = re.compile(
    r"\b(?P<qty>\d+(?:[.,]\d+)?)\s*(?P<unit>lít|kg|ml|g|l)(?=$|[\s,.)/;-])",
    re.IGNORECASE,
)


def normalize_vi(value: str | None) -> str:
    """Fold Vietnamese diacritics (including đ/Đ) into lowercase ASCII alphanumeric words."""
    if not value:
        return ""
    text = value.replace("đ", "d").replace("Đ", "D")
    decomposed = unicodedata.normalize("NFD", text)
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    lowered = stripped.lower()
    collapsed = _NON_ALNUM_RE.sub(" ", lowered).strip()
    return collapsed


def escape_like(term: str) -> str:
    """Escape SQL LIKE metacharacters so user input is matched literally with ESCAPE '\\'."""
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def build_product_search_text(
    *,
    product_name: str,
    sku: str,
    product_code: str | None = None,
    category_name: str | None = None,
    brand_name: str | None = None,
    pack_spec: str | None = None,
    barcode: str | None = None,
) -> str:
    """Build normalized searchable text index string for a canonical Product row."""
    parts = [
        normalize_vi(product_code),
        normalize_vi(sku),
        normalize_vi(product_name),
        normalize_vi(brand_name),
        normalize_vi(pack_spec),
        normalize_vi(category_name),
        normalize_vi(barcode),
    ]
    return " ".join(p for p in parts if p)[:1000]


def extract_pack_spec_from_name(product_name: str, unit: str | None = None) -> str | None:
    """Derive truthful pack specification directly from product_name without inventing details."""
    fallback_unit = unit.strip().capitalize() if unit and unit.strip() else None
    if not product_name:
        return fallback_unit
    m = _PACK_WITH_QTY_RE.search(product_name)
    if m:
        container = m.group("container").strip()
        qty = m.group("qty").strip()
        raw_u = m.group("unit").strip().lower()
        norm_unit = "lít" if raw_u == "l" else raw_u
        return f"{container.capitalize()} {qty} {norm_unit}"
    size_m = _STANDALONE_SIZE_RE.search(product_name)
    if size_m:
        qty = size_m.group("qty").strip()
        raw_u = size_m.group("unit").strip().lower()
        norm_unit = "lít" if raw_u == "l" else raw_u
        prefix = f"{fallback_unit} " if fallback_unit else ""
        return f"{prefix}{qty} {norm_unit}".strip()
    return fallback_unit


class CatalogSearchCache:
    """Bounded thread-safe TTL cache strictly scoped by (source_namespace, location_id, ...)."""

    def __init__(self, *, max_entries: int = 256, ttl_seconds: float = 20.0) -> None:
        self._max_entries = max(16, int(max_entries))
        self._ttl_seconds = max(1.0, float(ttl_seconds))
        self._lock = threading.Lock()
        self._store: OrderedDict[tuple[Any, ...], tuple[float, Any]] = OrderedDict()

    def get(self, key: tuple[Any, ...]) -> Any | None:
        now = time.monotonic()
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                return None
            expires_at, value = entry
            if expires_at <= now:
                self._store.pop(key, None)
                return None
            self._store.move_to_end(key)
            return value

    def set(self, key: tuple[Any, ...], value: Any) -> None:
        expires_at = time.monotonic() + self._ttl_seconds
        with self._lock:
            if key in self._store:
                self._store.move_to_end(key)
            self._store[key] = (expires_at, value)
            while len(self._store) > self._max_entries:
                self._store.popitem(last=False)

    def invalidate_namespace(self, source_namespace: str) -> None:
        with self._lock:
            keys_to_drop = [k for k in self._store if k and k[0] == source_namespace]
            for k in keys_to_drop:
                self._store.pop(k, None)

    def clear(self) -> None:
        with self._lock:
            self._store.clear()


SUGGEST_SEARCH_CACHE = CatalogSearchCache(max_entries=512, ttl_seconds=60.0)
PUBLIC_CATALOG_CACHE = CatalogSearchCache(max_entries=256, ttl_seconds=45.0)
ADMIN_CATALOG_SUMMARY_CACHE = CatalogSearchCache(max_entries=96, ttl_seconds=20.0)


def invalidate_catalog_cache(source_namespace: str | None = None) -> None:
    """Invalidate storefront search/catalog, recommendation, bundle, admin/retail catalog summary & media caches after mutations."""
    from app.modules.commerce.bundle_service import invalidate_bundle_cache
    from app.modules.commerce.media_utils import invalidate_media_cache
    from app.modules.commerce.storefront_recommender import invalidate_storefront_recommendation_cache

    if source_namespace:
        SUGGEST_SEARCH_CACHE.invalidate_namespace(source_namespace)
        PUBLIC_CATALOG_CACHE.invalidate_namespace(source_namespace)
        ADMIN_CATALOG_SUMMARY_CACHE.invalidate_namespace(source_namespace)
        invalidate_media_cache(source_namespace=source_namespace)
        invalidate_storefront_recommendation_cache(source_namespace=source_namespace)
        invalidate_bundle_cache(source_namespace=source_namespace)
    else:
        SUGGEST_SEARCH_CACHE.clear()
        PUBLIC_CATALOG_CACHE.clear()
        ADMIN_CATALOG_SUMMARY_CACHE.clear()
        invalidate_media_cache()
        invalidate_storefront_recommendation_cache()
        invalidate_bundle_cache()
