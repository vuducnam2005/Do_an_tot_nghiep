"""Command Line Interface for ML Training, Evaluation, and Forecasting."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from app.core.config import REPO_ROOT, get_settings
from app.ml.repository import ForecastRepository
from app.ml.schemas import IntervalStatus
from app.ml.training import run_training_pipeline


def _configure_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )


def _resolve_optional_path(raw: str | None) -> Path | None:
    if not raw:
        return None
    candidate = Path(raw)
    return candidate if candidate.is_absolute() else (REPO_ROOT / candidate)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m app.ml.cli",
        description="Retail Decision AI — Machine Learning Forecasting CLI",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    train_cmd = subparsers.add_parser("train", help="Huấn luyện mô hình dự báo và so sánh baseline")
    source_group = train_cmd.add_mutually_exclusive_group(required=True)
    source_group.add_argument("--active-snapshot", action="store_true", help="Pin snapshot Sales Gold đang hoạt động")
    train_cmd.add_argument("--calendar-pack", type=str, help="Bộ tệp chứng minh lịch quan sát, chỉ áp dụng cho snapshot đã pin")
    source_group.add_argument(
        "--source",
        type=str,
        default=None,
        help="Đường dẫn tệp CSV nguồn hoặc Gold daily_revenue.parquet",
    )
    train_cmd.add_argument(
        "--models-dir",
        type=str,
        default=None,
        help="Thư mục lưu artifact đầu ra (nếu bỏ qua sẽ dùng data/models mặc định)",
    )
    train_cmd.add_argument(
        "--model",
        type=str,
        choices=["auto", "hist_gradient_boosting", "ridge", "moving_average", "seasonal_naive", "naive"],
        default="auto",
        help="Mô hình mong muốn (mặc định: auto - chọn trên validation)",
    )
    train_cmd.add_argument(
        "--classification",
        type=str,
        choices=["DEMO_SYNTHETIC_DATA", "REAL_DATA", "EXTERNAL_RESEARCH_DATA"],
        default=None,
        help="Phân loại dữ liệu huấn luyện (tự nhận từ Parquet/manifest hoặc bộ demo chuẩn nếu bỏ qua)",
    )
    train_cmd.add_argument(
        "--currency",
        type=str,
        default=None,
        help="Tiền tệ kỳ vọng (tùy chọn, dùng xác nhận nguồn ngoài demo nếu tệp không có cột currency)",
    )
    train_cmd.add_argument(
        "--missing-day-policy",
        type=str,
        choices=["reject", "explicit_zero_fill"],
        default="reject",
        help="Chính sách xử lý ngày thiếu quan sát (mặc định: reject)",
    )
    train_cmd.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Random seed tái lập (mặc định: 42)",
    )

    for cmd_name, help_text in (
        ("evaluate", "Hiển thị kết quả đánh giá đối chứng mô hình hiện tại"),
        ("forecast", "Hiển thị dự báo 7 ngày tiếp theo từ mô hình đang kích hoạt"),
        ("status", "Kiểm tra trạng thái mô hình và dữ liệu"),
    ):
        sub = subparsers.add_parser(cmd_name, help=help_text)
        sub.add_argument(
            "--models-dir",
            type=str,
            default=None,
            help="Thư mục chứa model artifact/cache cần đọc",
        )

    return parser


def _format_wape(wape: float | None) -> str:
    return f"{wape:>6.2%}" if wape is not None else "   N/A"


def main(argv: list[str] | None = None) -> int:
    _configure_logging()
    parser = build_parser()
    args = parser.parse_args(argv)
    models_dir = _resolve_optional_path(getattr(args, "models_dir", None))

    if args.command == "train":
        settings = get_settings()
        snapshot = None
        calendar_evidence = None
        if args.active_snapshot:
            if models_dir is None:
                parser.error("--active-snapshot yêu cầu --models-dir tường minh")
            from app.ml.source import pin_active_snapshot, verify_calendar_pack
            try:
                snapshot = pin_active_snapshot(settings)
                source_path = snapshot.daily_parquet
                if args.calendar_pack:
                    calendar_evidence = verify_calendar_pack(snapshot, _resolve_optional_path(args.calendar_pack))
            except Exception as err:
                print(f"Không thể kiểm chứng nguồn: {err}", file=sys.stderr)
                return 1
            args.missing_day_policy = "explicit_zero_fill" if calendar_evidence else "reject"
        else:
            if args.calendar_pack:
                parser.error("--calendar-pack chỉ áp dụng cho --active-snapshot")
            source_path = _resolve_optional_path(args.source)
        assert source_path is not None

        if not source_path.exists():
            print(f"Lỗi: Không tìm thấy tệp nguồn {source_path}", file=sys.stderr)
            return 1

        try:
            result = run_training_pipeline(
                source_path=source_path,
                models_dir=models_dir,
                preferred_model=args.model,
                data_classification=args.classification,
                expected_currency=args.currency,
                missing_day_policy=args.missing_day_policy,
                seed=args.seed,
                source_snapshot=snapshot,
                calendar_evidence=calendar_evidence,
                settings=settings if snapshot is not None else None,
            )
        except Exception as err:
            print(f"Lỗi huấn luyện: {err}", file=sys.stderr)
            return 1
        print("\n=== KẾT QUẢ HUẤN LUYỆN MACHINE LEARNING ===")
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0

    repo = ForecastRepository(models_dir=models_dir)

    if args.command == "status":
        status_res = repo.get_status()
        print("\n=== TRẠNG THÁI DỰ BÁO VÀ MÔ HÌNH ===")
        print(json.dumps(status_res.model_dump(mode="json"), indent=2, ensure_ascii=False))
        return 0

    if args.command == "evaluate":
        try:
            eval_res = repo.get_evaluation_detail()
            print("\n=== BẢNG SO SÁNH ĐỐI CHỨNG VỚI BASELINE (HOLDOUT TEST) ===")
            for c in eval_res.comparison_table:
                champ_mark = " [CHAMPION]" if c.is_champion else ""
                imp_str = f"{c.mae_improvement_pct:+.1f}%" if c.mae_improvement_pct is not None else "Baseline chuẩn"
                print(
                    f"- {c.display_name:<42} | MAE: {c.mae:>10,.0f} đ | RMSE: {c.rmse:>10,.0f} đ "
                    f"| WAPE: {_format_wape(c.wape)} | Cải thiện: {imp_str}{champ_mark}"
                )
            print("\nSai số theo từng ngày (Horizon Step):")
            for sm in eval_res.step_metrics:
                wape_str = f"{sm.wape:.2%}" if sm.wape is not None else "Không xác định"
                print(f"  Ngày +{sm.step}: MAE = {sm.mae:,.0f} đ, RMSE = {sm.rmse:,.0f} đ, WAPE = {wape_str}")
            return 0
        except Exception as err:
            print(f"Lỗi: {err}", file=sys.stderr)
            return 1

    if args.command == "forecast":
        try:
            fc_res = repo.get_latest_forecast()
            print(f"\n=== DỰ BÁO DOANH THU {fc_res.forecast_horizon} NGÀY (Mô hình: {fc_res.model_display_name}) ===")
            print(f"Thời điểm cắt (Cutoff): {fc_res.cutoff_date}")
            print(f"Tổng doanh thu dự kiến: {fc_res.total_forecast_revenue:,.0f} {fc_res.currency}")
            print(f"Trạng thái khoảng tin cậy: {fc_res.interval_status.value}")
            print("\nChi tiết dự báo từng ngày:")
            for p in fc_res.predictions:
                if (
                    fc_res.interval_status == IntervalStatus.CALIBRATED
                    and p.lower_bound is not None
                    and p.upper_bound is not None
                    and p.confidence_level is not None
                ):
                    pct = round(p.confidence_level * 100)
                    interval_str = f"(Khoảng {pct}%: {p.lower_bound:,.0f} đ — {p.upper_bound:,.0f} đ)"
                else:
                    interval_str = "(Khoảng dự báo chưa khả dụng / chưa hiệu chuẩn)"
                print(f"  {p.date} (Ngày +{p.step}): {p.predicted_revenue:>10,.0f} đ {interval_str}")
            return 0
        except Exception as err:
            print(f"Lỗi: {err}", file=sys.stderr)
            return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
