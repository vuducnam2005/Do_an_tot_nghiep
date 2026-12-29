"""CLI tool for dry-run, atomic revenue reset, reconciliation, and rollback.

Clears 100% recorded revenue (sales_orders, operational_sale_orders, commerce_orders,
revenue Gold snapshots, active ML pointers, and AI/report revenue caches) for a target
namespace while preserving 100% of products, prices, promotions, inventory balances,
stock ledger entries, branches, and customer accounts.

Never logs DSNs, tokens, secrets, or unmasked customer PII.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
CONTAINER_APP_DIR = Path("/app")
API_ROOT = (
    CONTAINER_APP_DIR
    if (CONTAINER_APP_DIR / "app").is_dir()
    else (REPO_ROOT / "services" / "api")
)
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

from app.core.config import get_settings  # noqa: E402
from app.db.session import session_scope  # noqa: E402
from app.modules.ops.revenue_reset import (  # noqa: E402
    CustomerOrgPreservationSnapshot,
    InventoryPreservationSnapshot,
    PreservationBundle,
    PricePromotionPreservationSnapshot,
    ProductPreservationSnapshot,
    apply_revenue_reset,
    capture_preservation_bundle,
    inspect_revenue_state,
    preview_revenue_reset,
    rollback_revenue_reset,
)
from app.modules.sales.profiles import resolve_sales_source_profile  # noqa: E402


def _bundle_from_dict(raw: dict[str, Any]) -> PreservationBundle:
    return PreservationBundle(
        source_namespace=str(raw["source_namespace"]),
        captured_at=str(raw["captured_at"]),
        products=ProductPreservationSnapshot(**raw["products"]),
        prices=PricePromotionPreservationSnapshot(**raw["prices"]),
        inventory=InventoryPreservationSnapshot(**raw["inventory"]),
        customers_org=CustomerOrgPreservationSnapshot(**raw["customers_org"]),
    )


def _run_reconcile(
    *,
    namespace: str | None,
    against_manifest: Path | None,
) -> tuple[int, dict[str, Any]]:
    settings = get_settings()
    profile = resolve_sales_source_profile(settings, None)
    ns = (namespace or profile.source_namespace).strip()
    with session_scope(settings) as session:
        cur_pres = capture_preservation_bundle(session, source_namespace=ns)
        cur_rev = inspect_revenue_state(session, settings=settings, source_namespace=ns)

    diffs: list[str] = []
    ref_run_id: str | None = None
    if against_manifest is not None:
        mf_data = json.loads(against_manifest.read_text(encoding="utf-8"))
        ref_run_id = mf_data.get("reset_run_id")
        ref_pres = _bundle_from_dict(mf_data["before_preservation"])
        diffs = ref_pres.parity_diffs(cur_pres)

    ok = cur_rev.is_clean_zero and not diffs
    payload = {
        "ok": ok,
        "mode": "RECONCILE",
        "source_namespace": ns,
        "against_reset_run_id": ref_run_id,
        "revenue_is_clean_zero": cur_rev.is_clean_zero,
        "preservation_parity_ok": len(diffs) == 0,
        "preservation_diffs": diffs,
        "current_revenue": asdict(cur_rev),
        "current_preservation": asdict(cur_pres),
    }
    return (0 if ok else 2), payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Reset recorded revenue to 0 while preserving 100% products, prices, and inventory."
    )
    mode_grp = parser.add_mutually_exclusive_group(required=True)
    mode_grp.add_argument("--dry-run", action="store_true", help="Preview exact counts without mutating DB.")
    mode_grp.add_argument("--apply", action="store_true", help="Archive and clear active revenue atomically.")
    mode_grp.add_argument("--rollback", action="store_true", help="Restore revenue from a completed run archive.")
    mode_grp.add_argument("--reconcile", action="store_true", help="Verify 0 revenue & SHA-256 preservation parity.")

    parser.add_argument("--namespace", type=str, default=None, help="Target source_namespace (defaults to active profile).")
    parser.add_argument("--backup-dir", type=Path, default=None, help="External directory to store archives (outside repo).")
    parser.add_argument("--run-dir", type=Path, default=None, help="Specific reset run directory for --rollback.")
    parser.add_argument("--against-manifest", type=Path, default=None, help="Pre-reset run_manifest.json for --reconcile.")
    parser.add_argument("--idempotency-key", type=str, default=None, help="Optional idempotency key for safe retries.")
    parser.add_argument("--actor", type=str, default="admin_cli", help="Actor username recorded in central audit log.")
    parser.add_argument("--json-out", type=Path, default=None, help="Optional file path to write JSON report.")
    args = parser.parse_args(argv)

    settings = get_settings()

    if args.dry_run:
        report = preview_revenue_reset(settings=settings, source_namespace=args.namespace)
        payload = asdict(report)
        exit_code = 0 if not report.before_revenue.get("constraint_blockers") else 2
    elif args.apply:
        if args.backup_dir is None:
            parser.error("--backup-dir is required when using --apply.")
        report = apply_revenue_reset(
            settings=settings,
            backup_root=args.backup_dir,
            source_namespace=args.namespace,
            idempotency_key=args.idempotency_key,
            actor_username=args.actor,
        )
        payload = asdict(report)
        exit_code = 0 if report.status == "SUCCEEDED" else 1
    elif args.rollback:
        if args.run_dir is None:
            parser.error("--run-dir is required when using --rollback.")
        report = rollback_revenue_reset(
            settings=settings,
            run_dir=args.run_dir,
            actor_username=args.actor,
        )
        payload = asdict(report)
        exit_code = 0 if report.status == "ROLLED_BACK" else 1
    else:
        exit_code, payload = _run_reconcile(
            namespace=args.namespace,
            against_manifest=args.against_manifest,
        )

    rendered = json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True)
    if args.json_out is not None:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
