"""Fast loading of rows from PostgreSQL into a DuckDB table that lives for one request."""

from __future__ import annotations

from collections.abc import Sequence

import duckdb


def insert_rows(conn: duckdb.DuckDBPyConnection, table: str, rows: Sequence[Sequence[object]]) -> None:
    """Appends `rows` to `table`, whose columns stand in the same order as the values.

    Hands over whole columns in one statement: `executemany` runs one insert per row, which took more than
    half a second for a thousand sales lines, on every page that shows today's figures. `table` is always a
    name written in the code, never input.
    """
    if not rows:
        return
    columns = [list(column) for column in zip(*rows, strict=True)]
    conn.execute(f"INSERT INTO {table} SELECT {', '.join(['unnest(?)'] * len(columns))}", columns)
