"""CLI for controlled, deterministic synthetic retail customer & order dataset generation.

Usage examples:
  # Preview & validate exact counts before touching DB
  python scripts/generate_synthetic_commerce_dataset.py --dry-run

  # Apply 150 customers & 4,500 orders in 200-order batches + publish Gold + train ML Forecast
  python scripts/generate_synthetic_commerce_dataset.py --apply --publish-gold --train-forecast

  # Reconcile existing dataset in DB
  python scripts/generate_synthetic_commerce_dataset.py --validate

  # Cleanly remove ONLY records created by this dataset_code (never touches outside records)
  python scripts/generate_synthetic_commerce_dataset.py --rollback-dataset --dataset-code THESIS150_4500_V1
"""

from __future__ import annotations

import argparse
from datetime import date
import json
from pathlib import Path
import sys
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
CONTAINER_APP_DIR = Path("/app")
API_ROOT = CONTAINER_APP_DIR if (CONTAINER_APP_DIR / "app").is_dir() else (REPO_ROOT / "services" / "api")
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

from app.core.config import get_settings  # noqa: E402
from app.db.session import session_scope  # noqa: E402
from app.modules.ops.synthetic_commerce_dataset import (  # noqa: E402
    DEFAULT_DATASET_CODE,
    DEFAULT_RUN_ID,
    DEFAULT_SEED,
    GeneratorConfig,
    apply_synthetic_dataset,
    build_synthetic_dataset_plan,
    reconcile_synthetic_dataset,
    rollback_synthetic_dataset,
    validate_dataset_plan,
)

# Register all ORM models before session queries
import app.modules.audit.models  # noqa: E401,E402,F401
import app.modules.auth.models  # noqa: E401,E402,F401
import app.modules.commerce.models  # noqa: E401,E402,F401
import app.modules.cskh.models  # noqa: E401,E402,F401
import app.modules.customers.models  # noqa: E401,E402,F401
import app.modules.finance.models  # noqa: E401,E402,F401
import app.modules.inventory.models  # noqa: E401,E402,F401
import app.modules.marketing.models  # noqa: E401,E402,F401
import app.modules.organization.models  # noqa: E401,E402,F401
import app.modules.product_recommender.models  # noqa: E401,E402,F401
import app.modules.products.models  # noqa: E401,E402,F401
import app.modules.replenishment.models  # noqa: E401,E402,F401
import app.modules.sales.models  # noqa: E401,E402,F401
import app.modules.simulation.models  # noqa: E401,E402,F401
import app.modules.tenant.models  # noqa: E401,E402,F401


def _parse_date(raw: str | None) -> date | None:
    if not raw:
        return None
    return date.fromisoformat(raw.strip())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Deterministic synthetic retail customers & paid orders generator.")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true", help="Plan and validate without writing to DB.")
    mode.add_argument("--apply", action="store_true", help="Idempotently import dataset in batches.")
    mode.add_argument("--validate", action="store_true", help="Reconcile existing dataset records in DB.")
    mode.add_argument("--rollback-dataset", action="store_true", help="Delete ONLY records tagged with dataset-code.")

    parser.add_argument("--namespace", default=None, help="Target source_namespace (default: settings.sales_default_namespace).")
    parser.add_argument("--dataset-code", default=DEFAULT_DATASET_CODE)
    parser.add_argument("--run-id", default=DEFAULT_RUN_ID)
    parser.add_argument("--customers", type=int, default=150)
    parser.add_argument("--orders", type=int, default=4500)
    parser.add_argument("--days", type=int, default=180)
    parser.add_argument("--end-date", default=None, help="ISO YYYY-MM-DD (default: yesterday Asia/Ho_Chi_Minh).")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--batch-size", type=int, default=200)
    parser.add_argument("--actor", default="admin_generator")
    parser.add_argument("--checkpoint", type=Path, default=None)
    parser.add_argument("--manifest", type=Path, default=None)
    parser.add_argument("--no-publish-gold", action="store_true", help="Skip Bronze->Silver->Gold publish after apply.")
    parser.add_argument("--train-forecast", action="store_true", help="Train ML forecast model from active Gold snapshot after publish.")
    args = parser.parse_args(argv)

    settings = get_settings()
    ns = args.namespace or settings.sales_default_namespace

    if args.rollback_dataset:
        res = rollback_synthetic_dataset(
            settings,
            source_namespace=ns,
            dataset_code=args.dataset_code,
            batch_size=args.batch_size,
        )
        print(json.dumps({"mode": "ROLLBACK", "result": res}, ensure_ascii=False, indent=2))
        return 0

    if args.validate:
        with session_scope(settings) as session:
            rep = reconcile_synthetic_dataset(
                session,
                source_namespace=ns,
                dataset_code=args.dataset_code,
                expected_customers=args.customers,
                expected_orders=args.orders,
            )
        print(json.dumps({"mode": "VALIDATE", "reconciliation": rep}, ensure_ascii=False, indent=2, default=str))
        return 0 if rep["ok"] else 1

    cfg = GeneratorConfig(
        source_namespace=ns,
        dataset_code=args.dataset_code,
        run_id=args.run_id,
        customer_count=args.customers,
        order_count=args.orders,
        window_days=args.days,
        end_date=_parse_date(args.end_date),
        seed=args.seed,
        batch_size=args.batch_size,
        actor_label=args.actor,
        checkpoint_path=args.checkpoint,
        manifest_path=args.manifest,
    )

    with session_scope(settings) as session:
        plan = build_synthetic_dataset_plan(session, config=cfg)
    violations = validate_dataset_plan(plan)

    if args.dry_run:
        out: dict[str, Any] = {
            "mode": "DRY_RUN",
            "valid": len(violations) == 0,
            "violations": violations[:20],
            "summary": plan.summary,
            "assumptions": plan.assumptions,
        }
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0 if not violations else 1

    if violations:
        print(json.dumps({"mode": "APPLY_ABORTED", "violations": violations[:20]}, ensure_ascii=False, indent=2))
        return 1

    apply_stats = apply_synthetic_dataset(
        settings,
        plan=plan,
        publish_gold=not args.no_publish_gold,
    )

    with session_scope(settings) as session:
        reconcile_rep = reconcile_synthetic_dataset(
            session,
            source_namespace=ns,
            dataset_code=args.dataset_code,
            expected_customers=args.customers,
            expected_orders=args.orders,
        )

    forecast_result: dict[str, Any] | None = None
    if args.train_forecast and apply_stats.get("gold_published"):
        from app.ml.source import pin_active_snapshot
        from app.ml.training import run_training_pipeline

        snapshot = pin_active_snapshot(settings)
        models_dir = Path(settings.forecast_models_dir)
        forecast_result = run_training_pipeline(
            source_path=snapshot.daily_parquet,
            models_dir=models_dir,
            preferred_model="auto",
            data_classification="DEMO_SYNTHETIC_DATA",
            expected_currency="VND",
            missing_day_policy="reject",
            seed=args.seed,
            source_snapshot=snapshot,
            settings=settings,
        )

    final_out = {
        "mode": "APPLY",
        "summary": plan.summary,
        "apply_stats": apply_stats,
        "reconciliation": reconcile_rep,
        "forecast_training": forecast_result,
    }
    print(json.dumps(final_out, ensure_ascii=False, indent=2, default=str))
    return 0 if reconcile_rep["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
