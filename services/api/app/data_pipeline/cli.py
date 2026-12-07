from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from app.core.config import REPO_ROOT, get_settings
from app.data_pipeline.aggregation.gold import DEFAULT_MIN_FORECASTING_DAYS
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.pipeline import run_medallion_pipeline
from app.data_pipeline.schemas import DataClassification


def _configure_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )


def _resolve_cli_source(raw_source: str | None) -> Path | None:
    if not raw_source:
        return None
    candidate = Path(raw_source)
    return candidate if candidate.is_absolute() else (REPO_ROOT / candidate)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m app.data_pipeline.cli",
        description="Retail Decision AI — Lightweight Medallion Lakehouse CLI",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    run_cmd = subparsers.add_parser(
        "run",
        help="Chạy batch pipeline Bronze -> Silver -> Gold",
    )
    run_cmd.add_argument(
        "--source",
        type=str,
        default=None,
        help="Đường dẫn file CSV nguồn (mặc định theo DATA_SOURCE_PATH / data/demo_sales.csv)",
    )
    run_cmd.add_argument(
        "--classification",
        type=str,
        choices=["REAL_DATA", "DEMO_SYNTHETIC_DATA", "EXTERNAL_RESEARCH_DATA"],
        default="DEMO_SYNTHETIC_DATA",
        help="Phân loại nguồn dữ liệu",
    )
    run_cmd.add_argument(
        "--force-new-batch",
        action="store_true",
        help="Luôn tạo batch Bronze mới ngay cả khi checksum trùng batch trước",
    )
    run_cmd.add_argument(
        "--max-rejection-rate",
        type=float,
        default=0.5,
        help="Ngưỡng tỷ lệ bản ghi lỗi tối đa cho phép publish Gold (mặc định: 0.5)",
    )
    run_cmd.add_argument(
        "--min-forecasting-days",
        type=int,
        default=DEFAULT_MIN_FORECASTING_DAYS,
        help=f"Số ngày tối thiểu để tạo Gold forecasting_dataset (mặc định: {DEFAULT_MIN_FORECASTING_DAYS})",
    )

    subparsers.add_parser(
        "status",
        help="Hiển thị trạng thái manifest Gold đã publish và báo cáo chất lượng gần nhất",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    _configure_logging()
    parser = build_parser()
    args = parser.parse_args(argv)
    settings = get_settings()
    paths = PipelinePaths.from_settings(settings)

    if args.command == "status":
        status_payload = {
            "published_gold_manifest": (
                json.loads(paths.published_gold_manifest_path.read_text(encoding="utf-8"))
                if paths.published_gold_manifest_path.is_file()
                else None
            ),
            "latest_quality_report": (
                json.loads(paths.latest_quality_report_path.read_text(encoding="utf-8"))
                if paths.latest_quality_report_path.is_file()
                else None
            ),
        }
        print(json.dumps(status_payload, ensure_ascii=False, indent=2))
        return 0

    if args.command == "run":
        classification: DataClassification = args.classification
        result = run_medallion_pipeline(
            source_path=_resolve_cli_source(args.source),
            settings=settings,
            data_classification=classification,
            force_new_batch=bool(args.force_new_batch),
            max_rejection_rate=float(args.max_rejection_rate),
            min_forecasting_days=int(args.min_forecasting_days),
        )
        print(result.model_dump_json(indent=2))
        return 0 if result.status == "SUCCEEDED" else 1

    return 1


if __name__ == "__main__":
    sys.exit(main())
