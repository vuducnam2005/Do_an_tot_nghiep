"""Rows loaded a column at a time must end up exactly as they did one insert at a time."""

from datetime import date
from decimal import Decimal

import duckdb
import pytest

from app.data_pipeline.duckdb_rows import insert_rows

COLUMNS = (
    "(order_date DATE, order_id VARCHAR, product_name VARCHAR, quantity BIGINT, line_revenue BIGINT,"
    " channel VARCHAR, line_cogs BIGINT, location_id VARCHAR)"
)


def _row(i: int) -> tuple[object, ...]:
    return (
        date(2026, 12, 1 + i % 28),
        f"o{i // 3}",
        "Sữa \"đặc\"; DROP TABLE a' --" if i % 5 == 0 else "Bánh chưng",
        i % 4,
        i * 1_000_000_007,
        None if i % 3 == 0 else "ONLINE",
        None if i % 2 == 0 else -i,
        None if i % 7 == 0 else f"loc_{i % 3}",
    )


@pytest.mark.parametrize("count", [1, 2, 1100])
def test_same_table_as_one_insert_per_row(count: int) -> None:
    rows = [_row(i) for i in range(count)]
    with duckdb.connect(":memory:") as conn:
        conn.execute(f"CREATE TABLE slow {COLUMNS}")
        conn.execute(f"CREATE TABLE fast {COLUMNS}")
        conn.executemany("INSERT INTO slow VALUES (?, ?, ?, ?, ?, ?, ?, ?)", rows)
        insert_rows(conn, "fast", rows)
        assert conn.execute("SELECT * FROM fast").fetchall() == conn.execute("SELECT * FROM slow").fetchall() == rows


def test_repeated_rows_are_all_kept() -> None:
    with duckdb.connect(":memory:") as conn:
        conn.execute("CREATE TABLE t (a VARCHAR, b BIGINT)")
        insert_rows(conn, "t", [("x", 1), ("x", 1), ("x", 1)])
        insert_rows(conn, "t", [("x", 1)])
        assert conn.execute("SELECT COUNT(*) FROM t").fetchone() == (4,)


def test_columns_without_any_value_and_decimals() -> None:
    with duckdb.connect(":memory:") as conn:
        conn.execute("CREATE TABLE t (a VARCHAR, day DATE, cost BIGINT, price DOUBLE)")
        insert_rows(conn, "t", [(None, None, None, Decimal("1.25")), (None, None, None, None)])
        assert conn.execute("SELECT * FROM t").fetchall() == [(None, None, None, 1.25), (None, None, None, None)]


def test_nothing_to_load_is_fine() -> None:
    with duckdb.connect(":memory:") as conn:
        conn.execute("CREATE TABLE t (a VARCHAR)")
        insert_rows(conn, "t", [])
        assert conn.execute("SELECT COUNT(*) FROM t").fetchone() == (0,)


def test_rows_of_different_length_are_refused() -> None:
    with duckdb.connect(":memory:") as conn:
        conn.execute("CREATE TABLE t (a VARCHAR, b VARCHAR)")
        with pytest.raises(ValueError):
            insert_rows(conn, "t", [("x", "y"), ("x",)])
