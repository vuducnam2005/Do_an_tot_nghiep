"""Reproducible synthetic research dataset generator for Causal Experimentation & Impact Evaluation (CAUSAL-64).

Strictly labeled `DEMO_SYNTHETIC_DATA` (`is_demo = True`, `randomization_provenance = 'SYNTHETIC_SEEDED_RESEARCH'`).
Refuses to overwrite non-empty directories and refuses protected canonical namespaces (`student_retail_v2_1`, `default_retail`).
"""

from __future__ import annotations

import argparse
import csv
from datetime import date, timedelta
import hashlib
import json
import math
from pathlib import Path
import random
from typing import Any

PROTECTED_NAMESPACES = frozenset({"student_retail_v2_1", "default_retail"})


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def generate_causal_research_pack(
    output_dir: Path,
    *,
    seed: int = 42,
    source_namespace: str = "research_causal_v1",
    ab_units_count: int = 240,
    did_days_per_period: int = 21,
    obs_units_count: int = 300,
) -> dict[str, Any]:
    clean_ns = source_namespace.strip()
    if not clean_ns or clean_ns in PROTECTED_NAMESPACES:
        raise ValueError(
            f"Forbidden source_namespace '{source_namespace}': canonical namespaces cannot be backfilled."
        )

    output_dir = output_dir.resolve()
    if output_dir.exists() and any(output_dir.iterdir()):
        raise FileExistsError(f"Output directory '{output_dir}' must be empty or not yet created.")
    output_dir.mkdir(parents=True, exist_ok=True)

    rng = random.Random(seed)

    # 1. Randomized A/B Customer Experiment (50/50 split, true ATE ~ +45,000 VND, heterogeneous CATE by segment)
    segments = (
        ("CHAMPIONS_LOYAL", 360_000, 85_000, 4),
        ("REGULAR_ACTIVE", 220_000, 42_000, 2),
        ("AT_RISK_HIBERNATING", 110_000, 6_000, 1),
    )
    locations = ("loc_causal_q1", "loc_causal_q7")
    ab_rows: list[dict[str, Any]] = []
    for idx in range(1, ab_units_count + 1):
        seg_key, base_pre, true_cate, base_orders = segments[(idx - 1) % len(segments)]
        loc_id = locations[(idx - 1) % len(locations)]
        arm = "TREATMENT" if rng.random() < 0.50 else "CONTROL"
        is_treat = arm == "TREATMENT"
        exposed = (rng.random() < 0.90) if is_treat else False

        pre_rev = max(20_000, int(round(rng.gauss(base_pre, 35_000))))
        pre_orders = max(1, base_orders + rng.choice((0, 0, 1)))
        pre_units = pre_orders * rng.choice((2, 3))
        pre_recency = rng.randint(4, 75)

        # Post-period outcome correlated with pre_rev (enabling CUPED variance reduction) + true CATE
        baseline_post = int(round(0.85 * pre_rev + rng.gauss(30_000, 22_000)))
        lift_vnd = int(round(rng.gauss(true_cate, 10_000))) if is_treat else 0
        gross_post = max(0, baseline_post + lift_vnd)
        returned_vnd = int(round(gross_post * 0.04)) if rng.random() < 0.12 else 0
        net_post = max(0, gross_post - returned_vnd)
        verified_gp = int(round(net_post * 0.36))
        camp_cost = 14_000 if is_treat else 0
        post_orders = max(1 if net_post > 0 else 0, pre_orders + (1 if is_treat and true_cate > 25_000 else 0))
        post_units = post_orders * 2

        ab_rows.append(
            {
                "unit_key": f"AB-CUST-{idx:04d}",
                "arm": arm,
                "assigned_propensity": "0.5000",
                "exposed": "true" if exposed else "false",
                "location_public_id": loc_id,
                "segment_key": seg_key,
                "observed_date": "",
                "pre_net_revenue_vnd": pre_rev,
                "pre_orders_count": pre_orders,
                "pre_units_sold": pre_units,
                "pre_recency_days": pre_recency,
                "post_net_revenue_vnd": net_post,
                "post_verified_gross_profit_vnd": verified_gp,
                "post_orders_count": post_orders,
                "post_units_sold": post_units,
                "post_returned_vnd": returned_vnd,
                "campaign_cost_allocated_vnd": camp_cost,
                "unit_price_vnd": "",
            }
        )

    ab_path = output_dir / "ab_randomized_units.csv"
    with ab_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(ab_rows[0].keys()))
        writer.writeheader()
        writer.writerows(ab_rows)

    # 2. Difference-in-Differences Store-Day Panel (parallel pre-trends, true DiD = +1,200,000 VND/day)
    did_rows: list[dict[str, Any]] = []
    pre_start = date(2026, 1, 5)
    total_days = did_days_per_period * 2
    for d_idx in range(total_days):
        cur_d = pre_start + timedelta(days=d_idx)
        is_post = d_idx >= did_days_per_period
        dow_boost = 450_000 if cur_d.weekday() in (5, 6) else 0
        common_trend = d_idx * 25_000

        for store_code, loc_pub, arm, base_level in (
            ("CN-Q1", "loc_causal_q1", "TREATMENT", 6_500_000),
            ("CN-Q7", "loc_causal_q7", "CONTROL", 5_400_000),
        ):
            did_effect = 1_200_000 if (arm == "TREATMENT" and is_post) else 0
            noise = int(round(rng.gauss(0, 110_000)))
            rev = max(500_000, base_level + common_trend + dow_boost + did_effect + noise)
            orders = max(5, int(round(rev / 145_000)))
            units = orders * 3
            did_rows.append(
                {
                    "unit_key": f"{store_code}:{cur_d.isoformat()}",
                    "arm": arm,
                    "assigned_propensity": "",
                    "exposed": "true" if (arm == "TREATMENT" and is_post) else "false",
                    "location_public_id": loc_pub,
                    "segment_key": "STORE_PANEL",
                    "observed_date": cur_d.isoformat(),
                    "pre_net_revenue_vnd": 0,
                    "pre_orders_count": 0,
                    "pre_units_sold": 0,
                    "pre_recency_days": "",
                    "post_net_revenue_vnd": rev,
                    "post_verified_gross_profit_vnd": int(round(rev * 0.34)),
                    "post_orders_count": orders,
                    "post_units_sold": units,
                    "post_returned_vnd": int(round(rev * 0.02)),
                    "campaign_cost_allocated_vnd": 180_000 if (arm == "TREATMENT" and is_post) else 0,
                    "unit_price_vnd": "",
                }
            )

    did_path = output_dir / "did_store_panel.csv"
    with did_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(did_rows[0].keys()))
        writer.writeheader()
        writer.writerows(did_rows)

    # 3. Confounded Observational Customer Study (Naive overestimates; Doubly Robust AIPW recovers true +40,000 VND)
    obs_rows: list[dict[str, Any]] = []
    for idx in range(1, obs_units_count + 1):
        pre_rev = max(40_000, int(round(rng.gauss(240_000, 95_000))))
        pre_orders = max(1, int(round(pre_rev / 80_000)))
        pre_recency = max(2, int(round(90 - (pre_rev / 6_000) + rng.gauss(0, 8))))
        z_logit = -1.1 + 0.0000048 * (pre_rev - 200_000) + 0.12 * (pre_orders - 2)
        true_p = max(0.12, min(0.88, 1.0 / (1.0 + math.exp(-z_logit))))
        is_treat = rng.random() < true_p
        arm = "TREATMENT" if is_treat else "CONTROL"
        seg_key = "CHAMPIONS_LOYAL" if pre_rev >= 280_000 else ("REGULAR_ACTIVE" if pre_rev >= 170_000 else "AT_RISK_HIBERNATING")

        post_rev = max(
            0,
            int(round(0.75 * pre_rev + 12_000 * pre_orders + (40_000 if is_treat else 0) + rng.gauss(0, 18_000))),
        )
        obs_rows.append(
            {
                "unit_key": f"OBS-CUST-{idx:04d}",
                "arm": arm,
                "assigned_propensity": "",
                "exposed": "true" if is_treat else "false",
                "location_public_id": locations[idx % 2],
                "segment_key": seg_key,
                "observed_date": "",
                "pre_net_revenue_vnd": pre_rev,
                "pre_orders_count": pre_orders,
                "pre_units_sold": pre_orders * 2,
                "pre_recency_days": pre_recency,
                "post_net_revenue_vnd": post_rev,
                "post_verified_gross_profit_vnd": int(round(post_rev * 0.35)),
                "post_orders_count": max(1, int(round(post_rev / 95_000))),
                "post_units_sold": max(1, int(round(post_rev / 48_000))),
                "post_returned_vnd": 0,
                "campaign_cost_allocated_vnd": 12_000 if is_treat else 0,
                "unit_price_vnd": "",
            }
        )

    obs_path = output_dir / "observational_confounded_units.csv"
    with obs_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(obs_rows[0].keys()))
        writer.writeheader()
        writer.writerows(obs_rows)

    # 4. Price Elasticity Panel (true log-log elasticity ~ -1.35)
    elast_rows: list[dict[str, Any]] = []
    base_d = date(2026, 1, 5)
    price_schedule = (120_000, 114_000, 108_000, 102_000, 126_000, 132_000)
    for d_idx in range(42):
        cur_d = base_d + timedelta(days=d_idx)
        is_post = d_idx >= 21
        p_vnd = price_schedule[(d_idx // 7) % len(price_schedule)]
        is_promo = p_vnd <= 108_000
        dow_mult = 1.18 if cur_d.weekday() in (5, 6) else 1.0
        expected_q = 65.0 * dow_mult * ((p_vnd / 120_000.0) ** (-1.35)) * (1.08 if is_promo else 1.0)
        qty = max(4, int(round(expected_q + rng.gauss(0, 2.2))))
        rev = qty * p_vnd
        elast_rows.append(
            {
                "unit_key": f"SKU-CF-01:{cur_d.isoformat()}",
                "arm": "TREATMENT" if is_promo else "CONTROL",
                "assigned_propensity": "",
                "exposed": "true" if is_promo else "false",
                "location_public_id": "loc_causal_q1",
                "segment_key": "COFFEE_CORE",
                "observed_date": cur_d.isoformat() if is_post else (base_d + timedelta(days=d_idx)).isoformat(),
                "pre_net_revenue_vnd": 0,
                "pre_orders_count": 0,
                "pre_units_sold": 0,
                "pre_recency_days": "",
                "post_net_revenue_vnd": rev,
                "post_verified_gross_profit_vnd": qty * (p_vnd - 68_000),
                "post_orders_count": max(2, qty // 2),
                "post_units_sold": qty,
                "post_returned_vnd": 0,
                "campaign_cost_allocated_vnd": qty * 2_000 if is_promo else 0,
                "unit_price_vnd": p_vnd,
            }
        )

    elast_path = output_dir / "price_elasticity_panel.csv"
    with elast_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(elast_rows[0].keys()))
        writer.writeheader()
        writer.writerows(elast_rows)

    manifest = {
        "pack_version": "causal-research-pack-v1.0",
        "seed": seed,
        "source_namespace": clean_ns,
        "data_classification": "DEMO_SYNTHETIC_DATA",
        "is_demo": True,
        "randomization_provenance": "SYNTHETIC_SEEDED_RESEARCH",
        "ground_truth_parameters": {
            "ab_true_ate_approx_vnd": 44333,
            "ab_segment_cates_vnd": {
                "CHAMPIONS_LOYAL": 85000,
                "REGULAR_ACTIVE": 42000,
                "AT_RISK_HIBERNATING": 6000,
            },
            "did_true_daily_effect_vnd": 1200000,
            "observational_true_ate_vnd": 40000,
            "price_elasticity_true_beta": -1.35,
        },
        "files": {
            "ab_randomized_units.csv": {
                "rows": len(ab_rows),
                "sha256": _sha256_file(ab_path),
            },
            "did_store_panel.csv": {
                "rows": len(did_rows),
                "sha256": _sha256_file(did_path),
            },
            "observational_confounded_units.csv": {
                "rows": len(obs_rows),
                "sha256": _sha256_file(obs_path),
            },
            "price_elasticity_panel.csv": {
                "rows": len(elast_rows),
                "sha256": _sha256_file(elast_path),
            },
        },
    }
    manifest_path = output_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate reproducible CAUSAL-64 synthetic research dataset.")
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--namespace", type=str, default="research_causal_v1")
    args = parser.parse_args()
    manifest = generate_causal_research_pack(
        args.output_dir,
        seed=args.seed,
        source_namespace=args.namespace,
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
