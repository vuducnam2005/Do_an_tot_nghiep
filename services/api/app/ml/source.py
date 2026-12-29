"""Pin immutable Sales snapshots and verify source-scoped observation calendars offline."""

from __future__ import annotations

from collections import Counter
from datetime import date, timedelta
import json
from pathlib import Path

import duckdb

from app.core.config import Settings
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.gold_manifest import (
    ResolvedGoldSnapshot, compute_file_sha256, load_active_gold_snapshot,
    resolve_safe_lakehouse_path,
)
from app.data_pipeline.validation.rules import validate_and_clean_bronze_csv


def snapshot_identity(snapshot: ResolvedGoldSnapshot) -> dict:
    m = snapshot.manifest
    daily = next(d for d in m.datasets if d.dataset_name == "daily_revenue")
    if not daily.sha256 or compute_file_sha256(snapshot.daily_parquet) != daily.sha256:
        raise ValueError("Daily revenue checksum mismatch")
    return {
        "gold_run_id": m.gold_run_id, "snapshot_id": m.snapshot_id,
        "snapshot_version": m.snapshot_version, "source_namespace": m.source_namespace,
        "data_fingerprint": m.data_fingerprint,
        "source_checksum_sha256": m.source_checksum_sha256,
        "daily_revenue_sha256": daily.sha256,
        "data_classification": m.data_classification, "currency": m.currency,
        "period_start": m.period_start.isoformat() if m.period_start else None,
        "period_end": m.period_end.isoformat() if m.period_end else None,
    }


# Change on every publish, even when the sales are the same (the daily file also carries the publish id).
_PUBLISH_ONLY_KEYS = {"gold_run_id", "snapshot_id", "snapshot_version", "daily_revenue_sha256"}


def is_same_sales(a: dict, b: dict) -> bool:
    """True when two publishes hold the same sales, for example one that only added returns."""
    return {k: v for k, v in a.items() if k not in _PUBLISH_ONLY_KEYS} == {
        k: v for k, v in b.items() if k not in _PUBLISH_ONLY_KEYS
    }


def pin_active_snapshot(settings: Settings) -> ResolvedGoldSnapshot:
    snapshot = load_active_gold_snapshot(PipelinePaths.from_settings(settings), verify_checksums=True)
    if snapshot.version_dir is None or not snapshot.manifest.data_fingerprint:
        raise ValueError("Forecast refresh requires an immutable versioned Gold snapshot")
    if snapshot.manifest.source_namespace != settings.sales_default_namespace:
        raise ValueError("Active Sales namespace mismatch")
    snapshot_identity(snapshot)
    return snapshot


def assert_snapshot_unchanged(settings: Settings, identity: dict) -> None:
    if snapshot_identity(pin_active_snapshot(settings)) != identity:
        raise ValueError("SOURCE_MISMATCH: active snapshot changed during training")


def verify_calendar_pack(snapshot: ResolvedGoldSnapshot, pack_dir: Path) -> dict:
    """Verify checksums, every A+B transaction and the exact declared zero-sales dates.

    This proof applies only to the pinned fingerprint, namespace and daily file;
    it does not authorize filling gaps in any other source.
    """
    manifest = json.loads((pack_dir / "manifest.json").read_text(encoding="utf-8"))
    checksums: dict[str, str] = {}
    for line in (pack_dir / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines():
        digest, name = line.split(maxsplit=1)
        name = name.lstrip("*")
        path = resolve_safe_lakehouse_path(pack_dir, name)
        if compute_file_sha256(path) != digest:
            raise ValueError("Calendar pack checksum mismatch")
        checksums[name] = digest
    if checksums.get("manifest.json") != compute_file_sha256(pack_dir / "manifest.json"):
        raise ValueError("Calendar pack manifest is not checksummed")
    for name, entry in manifest["checksums"].items():
        path = resolve_safe_lakehouse_path(pack_dir, name)
        if checksums.get(name) != entry["sha256"] or path.stat().st_size != entry["size_bytes"]:
            raise ValueError("Calendar pack manifest checksum/size mismatch")
    for required in ("sales_valid_batch_a.csv", "sales_valid_batch_b.csv", "expected_results.json", "generate_dataset.py"):
        if required not in checksums or required not in manifest["checksums"]:
            raise ValueError("Calendar pack lacks complete observation evidence")
    m = snapshot.manifest
    if m.data_classification != "DEMO_SYNTHETIC_DATA" or manifest["data_classification"] != m.data_classification:
        raise ValueError("Synthetic calendar evidence cannot authorize another classification")
    expected = json.loads((pack_dir / "expected_results.json").read_text(encoding="utf-8"))["sales_date_range"]
    start = date.fromisoformat(manifest["date_range"]["start"])
    end = date.fromisoformat(manifest["date_range"]["end"])
    if (start, end) != (m.period_start, m.period_end) or (start.isoformat(), end.isoformat()) != (expected["fixture_start"], expected["fixture_end"]):
        raise ValueError("Observation range does not match pinned snapshot")
    if snapshot.silver_valid_parquet is None:
        raise ValueError("Missing Silver transaction evidence")
    columns = ("order_id", "order_date", "product_id", "product_name", "category", "channel", "currency", "quantity", "unit_price", "line_revenue", "data_classification")
    expected_rows: Counter = Counter()
    for name in ("sales_valid_batch_a.csv", "sales_valid_batch_b.csv"):
        parsed = validate_and_clean_bronze_csv(pack_dir / name, "calendar_verification", m.data_classification, default_currency=m.currency)
        if parsed.rejected_rows or parsed.missing_columns:
            raise ValueError("Calendar evidence contains rejected transactions")
        expected_rows.update(tuple(getattr(r, col) for col in columns) for r in parsed.valid_rows)
    with duckdb.connect(":memory:") as conn:
        rows = conn.execute(f"SELECT {', '.join(columns)} FROM read_parquet(?)", [str(snapshot.silver_valid_parquet)]).fetchall()
        if Counter(rows) != expected_rows:
            raise ValueError("Calendar A+B transactions do not exactly match pinned Silver snapshot")
        actual_daily = conn.execute("SELECT date, revenue, order_count, quantity_sold FROM read_parquet(?) ORDER BY date", [str(snapshot.daily_parquet)]).fetchall()
        silver_daily = conn.execute("SELECT order_date, sum(line_revenue)::BIGINT, count(DISTINCT order_id), sum(quantity)::BIGINT FROM read_parquet(?) GROUP BY order_date ORDER BY order_date", [str(snapshot.silver_valid_parquet)]).fetchall()
    if actual_daily != silver_daily:
        raise ValueError("Gold daily revenue does not reconcile with transaction evidence")
    observed_dates = {row[0] for row in actual_daily}
    missing = [start + timedelta(days=i) for i in range((end-start).days+1) if start + timedelta(days=i) not in observed_dates]
    declared = [date.fromisoformat(s) for s in expected["days_without_a_or_b_orders"]]
    if missing != declared or len(missing) != expected["missing_day_count"]:
        raise ValueError("Zero-sales dates do not exactly match observation evidence")
    return {
        "policy": "explicit_zero_fill", "verification": "checksum_and_exact_transactions_v1",
        "source_identity": snapshot_identity(snapshot),
        "observation_start": start.isoformat(), "observation_end": end.isoformat(),
        "zero_sales_dates": [d.isoformat() for d in missing],
        "pack_checksums": checksums, "transaction_rows": len(rows),
        "silver_sha256": compute_file_sha256(snapshot.silver_valid_parquet),
    }


def validate_calendar_scope(evidence: dict, identity: dict, dates: list[date]) -> None:
    if (
        evidence.get("policy") != "explicit_zero_fill"
        or evidence.get("verification") != "checksum_and_exact_transactions_v1"
        or evidence.get("source_identity") != identity
        or evidence.get("observation_start") != identity["period_start"]
        or evidence.get("observation_end") != identity["period_end"]
    ):
        raise ValueError("Calendar evidence does not authorize this source")
    start, end = date.fromisoformat(identity["period_start"]), date.fromisoformat(identity["period_end"])
    observed = set(dates)
    if not observed or min(observed) < start or max(observed) > end:
        raise ValueError("Observations outside verified calendar")
    missing = [(start + timedelta(days=i)).isoformat() for i in range((end-start).days+1) if start + timedelta(days=i) not in observed]
    if missing != evidence.get("zero_sales_dates"):
        raise ValueError("Calendar evidence zero dates mismatch")
