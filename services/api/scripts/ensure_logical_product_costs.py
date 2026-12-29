"""CLI script to normalize and synchronize logical product cost prices and uncosted inventory balances.

Usage:
    python scripts/ensure_logical_product_costs.py [--namespace student_retail_v2_1] [--skip-stock-declarations] [--dry-run]
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

# Ensure services/api is on sys.path when executed directly
_API_ROOT = Path(__file__).resolve().parents[1]
if str(_API_ROOT) not in sys.path:
    sys.path.insert(0, str(_API_ROOT))

from app.core.config import get_settings
from app.db.session import session_scope
from app.modules.purchasing.cost_sync import ensure_logical_product_costs
from app.modules.sales.profiles import resolve_sales_source_profile


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Chuẩn hóa đồng bộ Giá nhập – Giá bán hợp lý và giá vốn xác thực cho 100% sản phẩm."
    )
    parser.add_argument(
        "--namespace",
        default=None,
        help="source_namespace cần đồng bộ (mặc định dùng SALES_DEFAULT_NAMESPACE).",
    )
    parser.add_argument(
        "--skip-stock-declarations",
        action="store_true",
        help="Chỉ chuẩn hóa Product.cost_price & SupplierProductTerm, bỏ qua khai báo StockCostDeclaration cho tồn đầu kỳ.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Chỉ kiểm tra và in thống kê, không ghi vào cơ sở dữ liệu.",
    )
    args = parser.parse_args()

    settings = get_settings()
    ns = args.namespace or resolve_sales_source_profile(settings, None).source_namespace

    with session_scope(settings) as session:
        report = ensure_logical_product_costs(
            session,
            source_namespace=ns,
            declare_uncosted_stock=not args.skip_stock_declarations,
            dry_run=args.dry_run,
        )

    mode_label = "DRY-RUN" if args.dry_run else "APPLIED"
    print(f"[{mode_label}] source_namespace={report.source_namespace}")
    print(f"  products_checked              = {report.products_checked}")
    print(f"  products_cost_updated         = {report.products_cost_updated}")
    print(f"  terms_created                 = {report.terms_created}")
    print(f"  terms_updated                 = {report.terms_updated}")
    print(f"  declarations_created          = {report.declarations_created}")
    print(f"  balances_costed               = {report.balances_costed}")
    print(f"  uncosted_units_declared       = {report.uncosted_units_declared}")
    print(f"  skipped_missing_selling_price = {report.skipped_missing_selling_price}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
