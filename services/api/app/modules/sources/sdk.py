"""Connector SDK & multi-provider read-only incremental implementations (CONNECT-71)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date, datetime, timezone
import hashlib
import importlib.util
import json
import time
from typing import Any, Callable

import httpx
import psycopg
from psycopg import sql as pg_sql

from app.core.config import Settings
from app.core.errors import (
    SourceSecurityError,
    SourceUpstreamError,
    SourceValidationError,
)
from app.modules.sources.connector import (
    CANONICAL_OUTPUT_COLUMNS,
    MAX_REST_PAGES_PER_SYNC,
    MAX_REST_RESPONSE_BYTES,
    MAX_ROWS_PER_SYNC,
    REST_TIMEOUT_SECONDS,
    HttpClientFactory,
    _extract_dotted_value,
    _read_bounded_json_response,
    fetch_rest_read_pages,
    probe_rest_read_connector,
)
from app.modules.sources.schemas import (
    ConnectorCatalogEntry,
    DatabaseConnectorConfig,
    PosErpConnectorConfig,
    RestConnectorConfig,
    SchemaDriftStatus,
    SourceSchemaColumn,
    SourceSchemaDriftSummary,
    SyncModeType,
)
from app.modules.sources.security import (
    DnsResolverFn,
    validate_connector_host_policy,
    validate_connector_url,
    validate_safe_proxy_url,
    validate_sql_identifier,
)

DbConnectionFactory = Callable[..., Any]

REQUIRED_CANONICAL_SALES_FIELDS: tuple[str, ...] = (
    "order_id",
    "order_date",
    "product_id",
    "product_name",
    "quantity",
    "unit_price",
)


@dataclass(frozen=True)
class ConnectorDiscoveryResult:
    scope_label: str
    observed_latency_ms: int
    records_sampled: int
    columns: tuple[SourceSchemaColumn, ...]
    http_status: int | None = None


@dataclass(frozen=True)
class ConnectorFetchResult:
    rows: tuple[dict[str, object], ...]
    next_cursor: str | None
    watermark_value: str | None
    tiebreaker_value: str | None
    observed_latency_ms: int
    max_source_event_ts: datetime | None
    detected_columns: tuple[SourceSchemaColumn, ...]
    source_record_count_estimate: int | None = None


def _driver_installed(module_name: str) -> bool:
    return importlib.util.find_spec(module_name) is not None


def _coerce_utc_datetime(raw: object) -> datetime | None:
    if raw is None:
        return None
    if isinstance(raw, datetime):
        return raw.astimezone(timezone.utc) if raw.tzinfo else raw.replace(tzinfo=timezone.utc)
    if isinstance(raw, date):
        return datetime(raw.year, raw.month, raw.day, tzinfo=timezone.utc)
    if isinstance(raw, str):
        cleaned = raw.strip()
        if not cleaned:
            return None
        try:
            parsed = datetime.fromisoformat(cleaned.replace("Z", "+00:00"))
            return parsed.astimezone(timezone.utc) if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
        except ValueError:
            try:
                d = date.fromisoformat(cleaned[:10])
                return datetime(d.year, d.month, d.day, tzinfo=timezone.utc)
            except ValueError:
                return None
    return None


def _infer_columns_from_rows(rows: list[dict[str, object]] | tuple[dict[str, object], ...]) -> tuple[SourceSchemaColumn, ...]:
    col_types: dict[str, set[str]] = {}
    col_nullable: dict[str, bool] = {}
    for row in rows[:50]:
        if not isinstance(row, dict):
            continue
        for k, v in row.items():
            key = str(k)
            col_types.setdefault(key, set())
            if v is None:
                col_nullable[key] = True
            else:
                col_nullable.setdefault(key, False)
                if isinstance(v, bool):
                    col_types[key].add("boolean")
                elif isinstance(v, int):
                    col_types[key].add("integer")
                elif isinstance(v, float):
                    col_types[key].add("number")
                elif isinstance(v, (dict, list)):
                    col_types[key].add("object")
                else:
                    col_types[key].add("string")
    result: list[SourceSchemaColumn] = []
    for name in sorted(col_types.keys()):
        types = sorted(col_types[name])
        dtype = types[0] if len(types) == 1 else ("mixed:" + ",".join(types) if types else "unknown")
        result.append(
            SourceSchemaColumn(
                name=name,
                data_type=dtype,
                nullable=col_nullable.get(name, True),
            )
        )
    return tuple(result)


def compute_schema_fingerprint(columns: list[SourceSchemaColumn] | tuple[SourceSchemaColumn, ...]) -> str:
    canonical = [
        {"name": c.name.lower(), "data_type": c.data_type.lower(), "nullable": bool(c.nullable)}
        for c in sorted(columns, key=lambda item: item.name.lower())
    ]
    blob = json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()


def classify_schema_drift(
    *,
    previous_columns: list[SourceSchemaColumn] | None,
    current_columns: list[SourceSchemaColumn] | tuple[SourceSchemaColumn, ...],
    field_mapping: dict[str, str] | None = None,
) -> tuple[SchemaDriftStatus, SourceSchemaDriftSummary]:
    curr_map = {c.name.lower(): c.data_type.lower() for c in current_columns}
    reverse_map: dict[str, str] = {}
    if field_mapping:
        for src_col, dst_col in field_mapping.items():
            reverse_map[dst_col.lower()] = src_col.lower()

    missing_required: list[str] = []
    if curr_map:
        for req in REQUIRED_CANONICAL_SALES_FIELDS:
            expected_src = reverse_map.get(req, req)
            if expected_src not in curr_map and req not in curr_map:
                missing_required.append(expected_src)

    if previous_columns is None:
        return (
            "BREAKING" if missing_required else "INITIAL",
            SourceSchemaDriftSummary(missing_required_fields=missing_required),
        )

    prev_map = {c.name.lower(): c.data_type.lower() for c in previous_columns}
    added = sorted(set(curr_map.keys()) - set(prev_map.keys()))
    removed = sorted(set(prev_map.keys()) - set(curr_map.keys()))
    type_changed = sorted(
        col for col in (set(curr_map.keys()) & set(prev_map.keys()))
        if curr_map[col] != prev_map[col]
    )

    summary = SourceSchemaDriftSummary(
        added_columns=added,
        removed_columns=removed,
        type_changed_columns=type_changed,
        missing_required_fields=missing_required,
    )
    if removed or type_changed or missing_required:
        return "BREAKING", summary
    if added:
        return "ADDITIVE", summary
    return "UNCHANGED", summary


def _make_safe_http_client(
    *,
    timeout: float,
    proxy_url: str | None,
    http_client_factory: HttpClientFactory | None,
) -> httpx.Client:
    if http_client_factory is not None:
        return http_client_factory(timeout=timeout, follow_redirects=False)
    kwargs: dict[str, Any] = {
        "timeout": httpx.Timeout(timeout),
        "follow_redirects": False,
        "verify": True,
        "trust_env": False,
    }
    if proxy_url:
        kwargs["proxy"] = proxy_url
    return httpx.Client(**kwargs)


def _validate_db_tls_policy(cfg: DatabaseConnectorConfig, *, settings: Settings) -> None:
    is_prod = settings.api_env.strip().lower() == "production"
    if cfg.tls_mode == "PREFER_DEV_LOOPBACK":
        allow_loopback = (
            settings.source_allow_loopback_http
            and not is_prod
            and cfg.host.strip().lower() in {"127.0.0.1", "localhost", "::1"}
        )
        if not allow_loopback:
            raise SourceSecurityError(
                "Chính sách bảo mật bắt buộc mã hóa TLS (REQUIRE/VERIFY_CA/VERIFY_FULL) cho kết nối CSDL nguồn."
            )


class BaseIncrementalConnector(ABC):
    """Documented Connector SDK contract shared by all real incremental pull providers."""

    connector_type: str
    driver_package: str | None = None
    sync_mode: SyncModeType = "BATCH_INCREMENTAL"

    @abstractmethod
    def catalog_entry(self) -> ConnectorCatalogEntry:
        raise NotImplementedError

    @abstractmethod
    def validate_config(
        self,
        raw_config: dict[str, Any],
        *,
        settings: Settings,
        dns_resolver: DnsResolverFn | None = None,
    ) -> dict[str, Any]:
        raise NotImplementedError

    @abstractmethod
    def probe_and_discover(
        self,
        raw_config: dict[str, Any],
        *,
        secret_plaintext: str | None,
        settings: Settings,
        dns_resolver: DnsResolverFn | None = None,
        http_client_factory: HttpClientFactory | None = None,
        db_connection_factory: DbConnectionFactory | None = None,
    ) -> ConnectorDiscoveryResult:
        raise NotImplementedError

    @abstractmethod
    def fetch_incremental(
        self,
        raw_config: dict[str, Any],
        *,
        secret_plaintext: str | None,
        settings: Settings,
        cursor: str | None,
        watermark_value: str | None,
        tiebreaker_value: str | None,
        window_start: str | None,
        window_end: str | None,
        is_backfill: bool = False,
        dns_resolver: DnsResolverFn | None = None,
        http_client_factory: HttpClientFactory | None = None,
        db_connection_factory: DbConnectionFactory | None = None,
    ) -> ConnectorFetchResult:
        raise NotImplementedError


class RestReadConnector(BaseIncrementalConnector):
    connector_type = "REST_API_READ"
    driver_package = "httpx"

    def catalog_entry(self) -> ConnectorCatalogEntry:
        return ConnectorCatalogEntry(
            connector_type="REST_API_READ",
            title="Đầu nối đọc trực tuyến HTTPS (chỉ đọc)",
            status="READY",
            driver_package="httpx",
            driver_installed=True,
            sync_mode="BATCH_INCREMENTAL",
            supports_cursor=True,
            supports_time_window=True,
            supports_cdc=False,
            supports_schema_discovery=True,
            supports_backfill=True,
            read_only_enforced=True,
            documented_contract_summary="HTTPS GET chỉ đọc, khóa SSRF/redirect/proxy, phân trang con trỏ + khung ngày.",
            description="Đọc dữ liệu bán hàng một chiều qua HTTPS GET, lưu dấu trang bền vững sau giao dịch thành công.",
        )

    def validate_config(
        self,
        raw_config: dict[str, Any],
        *,
        settings: Settings,
        dns_resolver: DnsResolverFn | None = None,
    ) -> dict[str, Any]:
        cfg = RestConnectorConfig.model_validate(raw_config)
        normalized_url = validate_connector_url(
            cfg.base_url,
            settings=settings,
            dns_resolver=dns_resolver,
        )
        safe_proxy = validate_safe_proxy_url(
            cfg.proxy_url,
            settings=settings,
            dns_resolver=dns_resolver,
        )
        return cfg.model_copy(update={"base_url": normalized_url, "proxy_url": safe_proxy}).model_dump(mode="json")

    def probe_and_discover(
        self,
        raw_config: dict[str, Any],
        *,
        secret_plaintext: str | None,
        settings: Settings,
        dns_resolver: DnsResolverFn | None = None,
        http_client_factory: HttpClientFactory | None = None,
        db_connection_factory: DbConnectionFactory | None = None,
    ) -> ConnectorDiscoveryResult:
        cfg = RestConnectorConfig.model_validate(raw_config)
        safe_proxy = validate_safe_proxy_url(cfg.proxy_url, settings=settings, dns_resolver=dns_resolver)
        t0 = time.perf_counter()
        factory = http_client_factory or (
            lambda **kw: _make_safe_http_client(
                timeout=float(kw.get("timeout", REST_TIMEOUT_SECONDS)),
                proxy_url=safe_proxy,
                http_client_factory=None,
            )
        )
        probe = probe_rest_read_connector(
            config=cfg,
            secret_plaintext=secret_plaintext,
            settings=settings,
            dns_resolver=dns_resolver,
            http_client_factory=factory,
        )
        elapsed_ms = max(1, int((time.perf_counter() - t0) * 1000))
        cols = tuple(
            SourceSchemaColumn(name=field, data_type="string", nullable=True)
            for field in probe.detected_fields
        )
        return ConnectorDiscoveryResult(
            scope_label=f"{cfg.base_url}{cfg.endpoint_path}",
            observed_latency_ms=elapsed_ms,
            records_sampled=probe.records_detected,
            columns=cols,
            http_status=probe.http_status,
        )

    def fetch_incremental(
        self,
        raw_config: dict[str, Any],
        *,
        secret_plaintext: str | None,
        settings: Settings,
        cursor: str | None,
        watermark_value: str | None,
        tiebreaker_value: str | None,
        window_start: str | None,
        window_end: str | None,
        is_backfill: bool = False,
        dns_resolver: DnsResolverFn | None = None,
        http_client_factory: HttpClientFactory | None = None,
        db_connection_factory: DbConnectionFactory | None = None,
    ) -> ConnectorFetchResult:
        cfg = RestConnectorConfig.model_validate(raw_config)
        safe_proxy = validate_safe_proxy_url(cfg.proxy_url, settings=settings, dns_resolver=dns_resolver)
        t0 = time.perf_counter()
        factory = http_client_factory or (
            lambda **kw: _make_safe_http_client(
                timeout=float(kw.get("timeout", REST_TIMEOUT_SECONDS)),
                proxy_url=safe_proxy,
                http_client_factory=None,
            )
        )
        res = fetch_rest_read_pages(
            config=cfg,
            secret_plaintext=secret_plaintext,
            settings=settings,
            cursor=None if is_backfill else cursor,
            window_start=window_start,
            window_end=window_end,
            dns_resolver=dns_resolver,
            http_client_factory=factory,
        )
        elapsed_ms = max(1, int((time.perf_counter() - t0) * 1000))
        cols = _infer_columns_from_rows(res.rows)
        return ConnectorFetchResult(
            rows=res.rows,
            next_cursor=res.next_cursor,
            watermark_value=res.next_cursor,
            tiebreaker_value=None,
            observed_latency_ms=elapsed_ms,
            max_source_event_ts=None,
            detected_columns=cols,
            source_record_count_estimate=len(res.rows),
        )


class PostgresIncrementalConnector(BaseIncrementalConnector):
    """Real PostgreSQL read-only incremental connector using psycopg with strict identifier quoting."""

    connector_type = "POSTGRES_READ"
    driver_package = "psycopg"

    def catalog_entry(self) -> ConnectorCatalogEntry:
        return ConnectorCatalogEntry(
            connector_type="POSTGRES_READ",
            title="Cơ sở dữ liệu PostgreSQL (đọc tăng dần chỉ đọc)",
            status="READY",
            driver_package="psycopg",
            driver_installed=_driver_installed("psycopg"),
            sync_mode="BATCH_INCREMENTAL",
            supports_cursor=True,
            supports_time_window=True,
            supports_cdc=False,
            supports_schema_discovery=True,
            supports_backfill=True,
            read_only_enforced=True,
            documented_contract_summary="Khóa phạm vi 1 schema + 1 bảng, ép SET TRANSACTION READ ONLY, đọc tăng dần theo (watermark, tiebreaker) với TLS bắt buộc.",
            description="Kết nối trực tiếp cơ sở dữ liệu PostgreSQL chỉ đọc theo đúng bảng được cấp phép, hỗ trợ phát hiện đổi cấu trúc cột và kéo bù kỳ cũ.",
        )

    def validate_config(
        self,
        raw_config: dict[str, Any],
        *,
        settings: Settings,
        dns_resolver: DnsResolverFn | None = None,
    ) -> dict[str, Any]:
        cfg = DatabaseConnectorConfig.model_validate(raw_config)
        normalized_host = validate_connector_host_policy(
            cfg.host,
            cfg.port,
            settings=settings,
            dns_resolver=dns_resolver,
        )
        _validate_db_tls_policy(cfg, settings=settings)
        return cfg.model_copy(update={"host": normalized_host}).model_dump(mode="json")

    def _open_connection(
        self,
        cfg: DatabaseConnectorConfig,
        *,
        secret_plaintext: str | None,
        db_connection_factory: DbConnectionFactory | None,
    ) -> Any:
        sslmode_map = {
            "REQUIRE": "require",
            "VERIFY_CA": "verify-ca",
            "VERIFY_FULL": "verify-full",
            "PREFER_DEV_LOOPBACK": "prefer",
        }
        conn_kwargs: dict[str, Any] = {
            "host": cfg.host,
            "port": cfg.port,
            "dbname": cfg.database_name,
            "user": cfg.username,
            "password": secret_plaintext or "",
            "sslmode": sslmode_map[cfg.tls_mode],
            "connect_timeout": cfg.connect_timeout_seconds,
            "autocommit": False,
        }
        if db_connection_factory is not None:
            return db_connection_factory("POSTGRES_READ", cfg, conn_kwargs)
        try:
            return psycopg.connect(**conn_kwargs)
        except psycopg.Error as exc:
            raise SourceUpstreamError(
                "Không thể kết nối chỉ đọc tới máy chủ cơ sở dữ liệu nguồn. Vui lòng kiểm tra địa chỉ, TLS và tài khoản chỉ đọc.",
                status_code=502,
                error_code="SOURCE_DB_CONNECT_FAILED",
            ) from exc

    def probe_and_discover(
        self,
        raw_config: dict[str, Any],
        *,
        secret_plaintext: str | None,
        settings: Settings,
        dns_resolver: DnsResolverFn | None = None,
        http_client_factory: HttpClientFactory | None = None,
        db_connection_factory: DbConnectionFactory | None = None,
    ) -> ConnectorDiscoveryResult:
        cfg = DatabaseConnectorConfig.model_validate(raw_config)
        validate_connector_host_policy(cfg.host, cfg.port, settings=settings, dns_resolver=dns_resolver)
        _validate_db_tls_policy(cfg, settings=settings)
        t0 = time.perf_counter()
        conn = self._open_connection(
            cfg,
            secret_plaintext=secret_plaintext,
            db_connection_factory=db_connection_factory,
        )
        try:
            with conn.cursor() as cur:
                cur.execute("SET TRANSACTION READ ONLY")
                cur.execute(
                    pg_sql.SQL("SET LOCAL statement_timeout = {}").format(
                        pg_sql.Literal(f"{int(cfg.statement_timeout_ms)}ms")
                    )
                )
                cur.execute(
                    "SELECT column_name, data_type, is_nullable "
                    "FROM information_schema.columns "
                    "WHERE table_schema = %s AND table_name = %s "
                    "ORDER BY ordinal_position ASC",
                    (cfg.allowed_schema, cfg.source_table),
                )
                col_rows = cur.fetchall()
                if not col_rows:
                    raise SourceUpstreamError(
                        f"Không tìm thấy bảng '{cfg.allowed_schema}.{cfg.source_table}' trong phạm vi được cấp.",
                        status_code=502,
                        error_code="SOURCE_TABLE_NOT_FOUND",
                    )
                columns = tuple(
                    SourceSchemaColumn(
                        name=str(r[0]),
                        data_type=str(r[1]),
                        nullable=(str(r[2]).upper() == "YES"),
                    )
                    for r in col_rows
                )
                col_names = {c.name.lower() for c in columns}
                if cfg.watermark_column.lower() not in col_names:
                    raise SourceValidationError(
                        f"Cột mốc tăng dần '{cfg.watermark_column}' không tồn tại trong bảng nguồn."
                    )
                if cfg.tiebreaker_column.lower() not in col_names:
                    raise SourceValidationError(
                        f"Cột định danh phá hòa '{cfg.tiebreaker_column}' không tồn tại trong bảng nguồn."
                    )

                sample_query = pg_sql.SQL(
                    "SELECT COUNT(*) FROM (SELECT 1 FROM {}.{} LIMIT 500) AS _rdai_probe"
                ).format(
                    pg_sql.Identifier(cfg.allowed_schema),
                    pg_sql.Identifier(cfg.source_table),
                )
                cur.execute(sample_query)
                sample_count = int((cur.fetchone() or [0])[0])
            conn.rollback()
        except (SourceUpstreamError, SourceValidationError, SourceSecurityError):
            conn.rollback()
            raise
        except Exception as exc:  # noqa: BLE001
            conn.rollback()
            raise SourceUpstreamError(
                "Lỗi truy vấn chỉ đọc khi kiểm tra cấu trúc bảng nguồn.",
                status_code=502,
                error_code="SOURCE_DB_QUERY_FAILED",
            ) from exc
        finally:
            conn.close()

        elapsed_ms = max(1, int((time.perf_counter() - t0) * 1000))
        return ConnectorDiscoveryResult(
            scope_label=f"{cfg.database_name}.{cfg.allowed_schema}.{cfg.source_table}",
            observed_latency_ms=elapsed_ms,
            records_sampled=sample_count,
            columns=columns,
        )

    def fetch_incremental(
        self,
        raw_config: dict[str, Any],
        *,
        secret_plaintext: str | None,
        settings: Settings,
        cursor: str | None,
        watermark_value: str | None,
        tiebreaker_value: str | None,
        window_start: str | None,
        window_end: str | None,
        is_backfill: bool = False,
        dns_resolver: DnsResolverFn | None = None,
        http_client_factory: HttpClientFactory | None = None,
        db_connection_factory: DbConnectionFactory | None = None,
    ) -> ConnectorFetchResult:
        cfg = DatabaseConnectorConfig.model_validate(raw_config)
        validate_connector_host_policy(cfg.host, cfg.port, settings=settings, dns_resolver=dns_resolver)
        _validate_db_tls_policy(cfg, settings=settings)
        t0 = time.perf_counter()
        conn = self._open_connection(
            cfg,
            secret_plaintext=secret_plaintext,
            db_connection_factory=db_connection_factory,
        )
        try:
            with conn.cursor() as cur:
                cur.execute("SET TRANSACTION READ ONLY")
                cur.execute(
                    pg_sql.SQL("SET LOCAL statement_timeout = {}").format(
                        pg_sql.Literal(f"{int(cfg.statement_timeout_ms)}ms")
                    )
                )
                cur.execute(
                    "SELECT column_name, data_type, is_nullable "
                    "FROM information_schema.columns "
                    "WHERE table_schema = %s AND table_name = %s "
                    "ORDER BY ordinal_position ASC",
                    (cfg.allowed_schema, cfg.source_table),
                )
                col_rows = cur.fetchall()
                if not col_rows:
                    raise SourceUpstreamError(
                        f"Không tìm thấy bảng '{cfg.allowed_schema}.{cfg.source_table}'.",
                        status_code=502,
                        error_code="SOURCE_TABLE_NOT_FOUND",
                    )
                columns = tuple(
                    SourceSchemaColumn(
                        name=str(r[0]),
                        data_type=str(r[1]),
                        nullable=(str(r[2]).upper() == "YES"),
                    )
                    for r in col_rows
                )
                col_names = [c.name for c in columns]
                lower_set = {n.lower() for n in col_names}
                if cfg.watermark_column.lower() not in lower_set or cfg.tiebreaker_column.lower() not in lower_set:
                    raise SourceValidationError("Thiếu cột watermark hoặc tiebreaker trên bảng nguồn.")

                where_parts: list[pg_sql.Composable] = []
                params: list[object] = []
                wm_ident = pg_sql.Identifier(cfg.watermark_column)
                tb_ident = pg_sql.Identifier(cfg.tiebreaker_column)
                date_ident = pg_sql.Identifier(cfg.order_date_column)

                if not is_backfill and watermark_value:
                    if tiebreaker_value:
                        where_parts.append(
                            pg_sql.SQL(
                                "(CAST({wm} AS TEXT) > %s OR (CAST({wm} AS TEXT) = %s AND CAST({tb} AS TEXT) > %s))"
                            ).format(wm=wm_ident, tb=tb_ident)
                        )
                        params.extend([watermark_value, watermark_value, tiebreaker_value])
                    else:
                        where_parts.append(pg_sql.SQL("CAST({wm} AS TEXT) > %s").format(wm=wm_ident))
                        params.append(watermark_value)

                if window_start and cfg.order_date_column.lower() in lower_set:
                    where_parts.append(pg_sql.SQL("CAST({dt} AS DATE) >= %s").format(dt=date_ident))
                    params.append(window_start[:10])
                if window_end and cfg.order_date_column.lower() in lower_set:
                    where_parts.append(pg_sql.SQL("CAST({dt} AS DATE) <= %s").format(dt=date_ident))
                    params.append(window_end[:10])

                select_cols = pg_sql.SQL(", ").join(pg_sql.Identifier(n) for n in col_names)
                stmt = pg_sql.SQL("SELECT {cols} FROM {sch}.{tbl}").format(
                    cols=select_cols,
                    sch=pg_sql.Identifier(cfg.allowed_schema),
                    tbl=pg_sql.Identifier(cfg.source_table),
                )
                if where_parts:
                    stmt = stmt + pg_sql.SQL(" WHERE ") + pg_sql.SQL(" AND ").join(where_parts)
                stmt = stmt + pg_sql.SQL(" ORDER BY {wm} ASC, {tb} ASC LIMIT %s").format(
                    wm=wm_ident,
                    tb=tb_ident,
                )
                limit_val = min(int(cfg.batch_size), MAX_ROWS_PER_SYNC)
                params.append(limit_val)

                cur.execute(stmt, tuple(params))
                fetched = cur.fetchall()

                rows: list[dict[str, object]] = []
                max_wm: str | None = watermark_value
                max_tb: str | None = tiebreaker_value
                max_ts: datetime | None = None
                for raw_row in fetched:
                    row_dict: dict[str, object] = {}
                    for idx, cname in enumerate(col_names):
                        val = raw_row[idx]
                        if isinstance(val, datetime):
                            row_dict[cname] = val.astimezone(timezone.utc).isoformat() if val.tzinfo else val.replace(tzinfo=timezone.utc).isoformat()
                        elif isinstance(val, date):
                            row_dict[cname] = val.isoformat()
                        else:
                            row_dict[cname] = val
                    rows.append(row_dict)
                    wm_raw = raw_row[col_names.index(next(n for n in col_names if n.lower() == cfg.watermark_column.lower()))]
                    tb_raw = raw_row[col_names.index(next(n for n in col_names if n.lower() == cfg.tiebreaker_column.lower()))]
                    if wm_raw is not None:
                        max_wm = (
                            wm_raw.astimezone(timezone.utc).isoformat()
                            if isinstance(wm_raw, datetime) and wm_raw.tzinfo
                            else (wm_raw.replace(tzinfo=timezone.utc).isoformat() if isinstance(wm_raw, datetime) else str(wm_raw))
                        )
                        cand_ts = _coerce_utc_datetime(wm_raw)
                        if cand_ts is not None and (max_ts is None or cand_ts > max_ts):
                            max_ts = cand_ts
                    if tb_raw is not None:
                        max_tb = str(tb_raw)
            conn.rollback()
        except (SourceUpstreamError, SourceValidationError, SourceSecurityError):
            conn.rollback()
            raise
        except Exception as exc:  # noqa: BLE001
            conn.rollback()
            raise SourceUpstreamError(
                "Lỗi khi đọc dữ liệu tăng dần từ bảng PostgreSQL nguồn.",
                status_code=502,
                error_code="SOURCE_DB_QUERY_FAILED",
            ) from exc
        finally:
            conn.close()

        elapsed_ms = max(1, int((time.perf_counter() - t0) * 1000))
        next_cursor = f"{max_wm}|{max_tb}" if max_wm and max_tb else max_wm
        return ConnectorFetchResult(
            rows=tuple(rows),
            next_cursor=next_cursor,
            watermark_value=max_wm,
            tiebreaker_value=max_tb,
            observed_latency_ms=elapsed_ms,
            max_source_event_ts=max_ts,
            detected_columns=columns,
            source_record_count_estimate=len(rows),
        )


class MysqlIncrementalConnector(BaseIncrementalConnector):
    """Documented MySQL read-only incremental connector (uses pymysql when installed or injected DB-API factory)."""

    connector_type = "MYSQL_READ"
    driver_package = "pymysql"

    def catalog_entry(self) -> ConnectorCatalogEntry:
        installed = _driver_installed("pymysql")
        return ConnectorCatalogEntry(
            connector_type="MYSQL_READ",
            title="Cơ sở dữ liệu MySQL (đọc tăng dần chỉ đọc)",
            status="READY" if installed else "OPTIONAL_DRIVER_MISSING",
            driver_package="pymysql",
            driver_installed=installed,
            sync_mode="BATCH_INCREMENTAL",
            supports_cursor=True,
            supports_time_window=True,
            supports_cdc=False,
            supports_schema_discovery=True,
            supports_backfill=True,
            read_only_enforced=True,
            documented_contract_summary="Khóa phạm vi 1 CSDL + 1 bảng, ép SET SESSION TRANSACTION READ ONLY, giới hạn MAX_EXECUTION_TIME, yêu cầu gói pymysql khi kết nối live.",
            description=(
                "Đầu nối đọc tăng dần cho MySQL theo đúng bảng được cấp phép và mốc thời gian cập nhật."
                if installed
                else "Đã hoàn thiện hợp đồng kết nối chỉ đọc và sinh truy vấn an toàn; cần cài đặt trình điều khiển tùy chọn pymysql trên máy chủ để kết nối trực tiếp."
            ),
        )

    def validate_config(
        self,
        raw_config: dict[str, Any],
        *,
        settings: Settings,
        dns_resolver: DnsResolverFn | None = None,
    ) -> dict[str, Any]:
        cfg = DatabaseConnectorConfig.model_validate(raw_config)
        normalized_host = validate_connector_host_policy(
            cfg.host,
            cfg.port,
            settings=settings,
            dns_resolver=dns_resolver,
        )
        _validate_db_tls_policy(cfg, settings=settings)
        return cfg.model_copy(update={"host": normalized_host}).model_dump(mode="json")

    def _open_connection(
        self,
        cfg: DatabaseConnectorConfig,
        *,
        secret_plaintext: str | None,
        db_connection_factory: DbConnectionFactory | None,
    ) -> Any:
        conn_kwargs: dict[str, Any] = {
            "host": cfg.host,
            "port": cfg.port,
            "database": cfg.database_name,
            "user": cfg.username,
            "password": secret_plaintext or "",
            "connect_timeout": cfg.connect_timeout_seconds,
            "read_timeout": max(2, int(cfg.statement_timeout_ms / 1000)),
            "ssl": {"ssl_mode": cfg.tls_mode} if cfg.tls_mode != "PREFER_DEV_LOOPBACK" else None,
            "autocommit": False,
        }
        if db_connection_factory is not None:
            return db_connection_factory("MYSQL_READ", cfg, conn_kwargs)
        if not _driver_installed("pymysql"):
            raise SourceUpstreamError(
                "Trình điều khiển MySQL (pymysql) chưa được cài đặt trên máy chủ; không thể mở kết nối trực tiếp.",
                status_code=503,
                error_code="CONNECTOR_DRIVER_NOT_INSTALLED",
            )
        import pymysql  # type: ignore[import-not-found]

        return pymysql.connect(**{k: v for k, v in conn_kwargs.items() if v is not None})

    def probe_and_discover(
        self,
        raw_config: dict[str, Any],
        *,
        secret_plaintext: str | None,
        settings: Settings,
        dns_resolver: DnsResolverFn | None = None,
        http_client_factory: HttpClientFactory | None = None,
        db_connection_factory: DbConnectionFactory | None = None,
    ) -> ConnectorDiscoveryResult:
        cfg = DatabaseConnectorConfig.model_validate(raw_config)
        validate_connector_host_policy(cfg.host, cfg.port, settings=settings, dns_resolver=dns_resolver)
        _validate_db_tls_policy(cfg, settings=settings)
        t0 = time.perf_counter()
        conn = self._open_connection(cfg, secret_plaintext=secret_plaintext, db_connection_factory=db_connection_factory)
        try:
            with conn.cursor() as cur:
                cur.execute("SET SESSION TRANSACTION READ ONLY")
                cur.execute(
                    "SELECT COLUMN_NAME, DATA_TYPE, IS_NULLABLE "
                    "FROM information_schema.COLUMNS "
                    "WHERE TABLE_SCHEMA = %s AND TABLE_NAME = %s "
                    "ORDER BY ORDINAL_POSITION ASC",
                    (cfg.database_name, cfg.source_table),
                )
                col_rows = cur.fetchall()
                if not col_rows:
                    raise SourceUpstreamError(
                        f"Không tìm thấy bảng MySQL '{cfg.database_name}.{cfg.source_table}'.",
                        status_code=502,
                        error_code="SOURCE_TABLE_NOT_FOUND",
                    )
                columns = tuple(
                    SourceSchemaColumn(
                        name=str(r[0]),
                        data_type=str(r[1]),
                        nullable=(str(r[2]).upper() == "YES"),
                    )
                    for r in col_rows
                )
                db_id = validate_sql_identifier(cfg.database_name, label="database_name")
                tbl_id = validate_sql_identifier(cfg.source_table, label="source_table")
                cur.execute(
                    f"SELECT /*+ MAX_EXECUTION_TIME({int(cfg.statement_timeout_ms)}) */ COUNT(*) "
                    f"FROM (SELECT 1 FROM `{db_id}`.`{tbl_id}` LIMIT 500) AS _rdai_probe"
                )
                sample_count = int((cur.fetchone() or [0])[0])
            conn.rollback()
        finally:
            conn.close()
        elapsed_ms = max(1, int((time.perf_counter() - t0) * 1000))
        return ConnectorDiscoveryResult(
            scope_label=f"{cfg.database_name}.{cfg.source_table}",
            observed_latency_ms=elapsed_ms,
            records_sampled=sample_count,
            columns=columns,
        )

    def fetch_incremental(
        self,
        raw_config: dict[str, Any],
        *,
        secret_plaintext: str | None,
        settings: Settings,
        cursor: str | None,
        watermark_value: str | None,
        tiebreaker_value: str | None,
        window_start: str | None,
        window_end: str | None,
        is_backfill: bool = False,
        dns_resolver: DnsResolverFn | None = None,
        http_client_factory: HttpClientFactory | None = None,
        db_connection_factory: DbConnectionFactory | None = None,
    ) -> ConnectorFetchResult:
        cfg = DatabaseConnectorConfig.model_validate(raw_config)
        validate_connector_host_policy(cfg.host, cfg.port, settings=settings, dns_resolver=dns_resolver)
        _validate_db_tls_policy(cfg, settings=settings)
        t0 = time.perf_counter()
        conn = self._open_connection(cfg, secret_plaintext=secret_plaintext, db_connection_factory=db_connection_factory)
        try:
            with conn.cursor() as cur:
                cur.execute("SET SESSION TRANSACTION READ ONLY")
                cur.execute(
                    "SELECT COLUMN_NAME, DATA_TYPE, IS_NULLABLE "
                    "FROM information_schema.COLUMNS "
                    "WHERE TABLE_SCHEMA = %s AND TABLE_NAME = %s "
                    "ORDER BY ORDINAL_POSITION ASC",
                    (cfg.database_name, cfg.source_table),
                )
                col_rows = cur.fetchall()
                columns = tuple(
                    SourceSchemaColumn(name=str(r[0]), data_type=str(r[1]), nullable=(str(r[2]).upper() == "YES"))
                    for r in col_rows
                )
                col_names = [validate_sql_identifier(c.name, label="column") for c in columns]
                db_id = validate_sql_identifier(cfg.database_name, label="database_name")
                tbl_id = validate_sql_identifier(cfg.source_table, label="source_table")
                wm_id = validate_sql_identifier(cfg.watermark_column, label="watermark_column")
                tb_id = validate_sql_identifier(cfg.tiebreaker_column, label="tiebreaker_column")
                dt_id = validate_sql_identifier(cfg.order_date_column, label="order_date_column")

                where_parts: list[str] = []
                params: list[object] = []
                if not is_backfill and watermark_value:
                    if tiebreaker_value:
                        where_parts.append(f"(`{wm_id}` > %s OR (`{wm_id}` = %s AND `{tb_id}` > %s))")
                        params.extend([watermark_value, watermark_value, tiebreaker_value])
                    else:
                        where_parts.append(f"`{wm_id}` > %s")
                        params.append(watermark_value)
                if window_start and dt_id.lower() in {n.lower() for n in col_names}:
                    where_parts.append(f"DATE(`{dt_id}`) >= %s")
                    params.append(window_start[:10])
                if window_end and dt_id.lower() in {n.lower() for n in col_names}:
                    where_parts.append(f"DATE(`{dt_id}`) <= %s")
                    params.append(window_end[:10])

                select_sql = ", ".join(f"`{c}`" for c in col_names)
                where_sql = f" WHERE {' AND '.join(where_parts)}" if where_parts else ""
                sql_text = (
                    f"SELECT /*+ MAX_EXECUTION_TIME({int(cfg.statement_timeout_ms)}) */ {select_sql} "
                    f"FROM `{db_id}`.`{tbl_id}`{where_sql} "
                    f"ORDER BY `{wm_id}` ASC, `{tb_id}` ASC LIMIT %s"
                )
                params.append(min(int(cfg.batch_size), MAX_ROWS_PER_SYNC))
                cur.execute(sql_text, tuple(params))
                fetched = cur.fetchall()
            conn.rollback()
        finally:
            conn.close()

        rows: list[dict[str, object]] = []
        max_wm = watermark_value
        max_tb = tiebreaker_value
        max_ts: datetime | None = None
        for raw_row in fetched:
            row_dict = {cname: raw_row[i] for i, cname in enumerate(col_names)}
            rows.append(row_dict)
            if row_dict.get(cfg.watermark_column) is not None:
                max_wm = str(row_dict[cfg.watermark_column])
                cand_ts = _coerce_utc_datetime(row_dict[cfg.watermark_column])
                if cand_ts is not None and (max_ts is None or cand_ts > max_ts):
                    max_ts = cand_ts
            if row_dict.get(cfg.tiebreaker_column) is not None:
                max_tb = str(row_dict[cfg.tiebreaker_column])

        elapsed_ms = max(1, int((time.perf_counter() - t0) * 1000))
        return ConnectorFetchResult(
            rows=tuple(rows),
            next_cursor=f"{max_wm}|{max_tb}" if max_wm and max_tb else max_wm,
            watermark_value=max_wm,
            tiebreaker_value=max_tb,
            observed_latency_ms=elapsed_ms,
            max_source_event_ts=max_ts,
            detected_columns=columns,
            source_record_count_estimate=len(rows),
        )


class SqlServerIncrementalConnector(BaseIncrementalConnector):
    """Documented SQL Server read-only incremental connector (uses pyodbc/pytds or injected DB-API factory)."""

    connector_type = "SQLSERVER_READ"
    driver_package = "pyodbc"

    def catalog_entry(self) -> ConnectorCatalogEntry:
        installed = _driver_installed("pyodbc") or _driver_installed("pytds")
        return ConnectorCatalogEntry(
            connector_type="SQLSERVER_READ",
            title="Cơ sở dữ liệu SQL Server (đọc tăng dần chỉ đọc)",
            status="READY" if installed else "OPTIONAL_DRIVER_MISSING",
            driver_package="pyodbc",
            driver_installed=installed,
            sync_mode="BATCH_INCREMENTAL",
            supports_cursor=True,
            supports_time_window=True,
            supports_cdc=False,
            supports_schema_discovery=True,
            supports_backfill=True,
            read_only_enforced=True,
            documented_contract_summary="Khóa phạm vi 1 schema + 1 bảng, ép ApplicationIntent=ReadOnly + Encrypt=yes, đọc TOP (?) tăng dần theo watermark, yêu cầu pyodbc/pytds khi kết nối live.",
            description=(
                "Đầu nối đọc tăng dần cho SQL Server theo đúng bảng được cấp phép và mốc thời gian cập nhật."
                if installed
                else "Đã hoàn thiện hợp đồng kết nối chỉ đọc và sinh truy vấn an toàn; cần cài đặt trình điều khiển tùy chọn pyodbc/pytds trên máy chủ để kết nối trực tiếp."
            ),
        )

    def validate_config(
        self,
        raw_config: dict[str, Any],
        *,
        settings: Settings,
        dns_resolver: DnsResolverFn | None = None,
    ) -> dict[str, Any]:
        cfg = DatabaseConnectorConfig.model_validate(raw_config)
        normalized_host = validate_connector_host_policy(
            cfg.host,
            cfg.port,
            settings=settings,
            dns_resolver=dns_resolver,
        )
        _validate_db_tls_policy(cfg, settings=settings)
        return cfg.model_copy(update={"host": normalized_host}).model_dump(mode="json")

    def _open_connection(
        self,
        cfg: DatabaseConnectorConfig,
        *,
        secret_plaintext: str | None,
        db_connection_factory: DbConnectionFactory | None,
    ) -> Any:
        conn_kwargs: dict[str, Any] = {
            "host": cfg.host,
            "port": cfg.port,
            "database": cfg.database_name,
            "user": cfg.username,
            "password": secret_plaintext or "",
            "application_intent": "ReadOnly",
            "encrypt": cfg.tls_mode != "PREFER_DEV_LOOPBACK",
            "timeout": cfg.connect_timeout_seconds,
        }
        if db_connection_factory is not None:
            return db_connection_factory("SQLSERVER_READ", cfg, conn_kwargs)
        if not (_driver_installed("pyodbc") or _driver_installed("pytds")):
            raise SourceUpstreamError(
                "Trình điều khiển SQL Server (pyodbc/pytds) chưa được cài đặt trên máy chủ; không thể mở kết nối trực tiếp.",
                status_code=503,
                error_code="CONNECTOR_DRIVER_NOT_INSTALLED",
            )
        import pyodbc  # type: ignore[import-not-found]

        enc = "yes" if cfg.tls_mode != "PREFER_DEV_LOOPBACK" else "no"
        conn_str = (
            f"DRIVER={{ODBC Driver 18 for SQL Server}};"
            f"SERVER={cfg.host},{cfg.port};DATABASE={cfg.database_name};"
            f"UID={cfg.username};PWD={secret_plaintext or ''};"
            f"Encrypt={enc};TrustServerCertificate=no;ApplicationIntent=ReadOnly;"
        )
        return pyodbc.connect(conn_str, timeout=cfg.connect_timeout_seconds, autocommit=False)

    def probe_and_discover(
        self,
        raw_config: dict[str, Any],
        *,
        secret_plaintext: str | None,
        settings: Settings,
        dns_resolver: DnsResolverFn | None = None,
        http_client_factory: HttpClientFactory | None = None,
        db_connection_factory: DbConnectionFactory | None = None,
    ) -> ConnectorDiscoveryResult:
        cfg = DatabaseConnectorConfig.model_validate(raw_config)
        validate_connector_host_policy(cfg.host, cfg.port, settings=settings, dns_resolver=dns_resolver)
        _validate_db_tls_policy(cfg, settings=settings)
        t0 = time.perf_counter()
        conn = self._open_connection(cfg, secret_plaintext=secret_plaintext, db_connection_factory=db_connection_factory)
        try:
            with conn.cursor() as cur:
                cur.execute("SET TRANSACTION ISOLATION LEVEL READ COMMITTED")
                cur.execute(
                    "SELECT COLUMN_NAME, DATA_TYPE, IS_NULLABLE "
                    "FROM INFORMATION_SCHEMA.COLUMNS "
                    "WHERE TABLE_SCHEMA = ? AND TABLE_NAME = ? "
                    "ORDER BY ORDINAL_POSITION ASC",
                    (cfg.allowed_schema, cfg.source_table),
                )
                col_rows = cur.fetchall()
                if not col_rows:
                    raise SourceUpstreamError(
                        f"Không tìm thấy bảng SQL Server '{cfg.allowed_schema}.{cfg.source_table}'.",
                        status_code=502,
                        error_code="SOURCE_TABLE_NOT_FOUND",
                    )
                columns = tuple(
                    SourceSchemaColumn(name=str(r[0]), data_type=str(r[1]), nullable=(str(r[2]).upper() == "YES"))
                    for r in col_rows
                )
                sch_id = validate_sql_identifier(cfg.allowed_schema, label="allowed_schema")
                tbl_id = validate_sql_identifier(cfg.source_table, label="source_table")
                cur.execute(
                    f"SELECT COUNT(*) FROM (SELECT TOP (500) 1 AS _v FROM [{sch_id}].[{tbl_id}]) AS _rdai_probe"
                )
                sample_count = int((cur.fetchone() or [0])[0])
            conn.rollback()
        finally:
            conn.close()
        elapsed_ms = max(1, int((time.perf_counter() - t0) * 1000))
        return ConnectorDiscoveryResult(
            scope_label=f"{cfg.database_name}.{cfg.allowed_schema}.{cfg.source_table}",
            observed_latency_ms=elapsed_ms,
            records_sampled=sample_count,
            columns=columns,
        )

    def fetch_incremental(
        self,
        raw_config: dict[str, Any],
        *,
        secret_plaintext: str | None,
        settings: Settings,
        cursor: str | None,
        watermark_value: str | None,
        tiebreaker_value: str | None,
        window_start: str | None,
        window_end: str | None,
        is_backfill: bool = False,
        dns_resolver: DnsResolverFn | None = None,
        http_client_factory: HttpClientFactory | None = None,
        db_connection_factory: DbConnectionFactory | None = None,
    ) -> ConnectorFetchResult:
        cfg = DatabaseConnectorConfig.model_validate(raw_config)
        validate_connector_host_policy(cfg.host, cfg.port, settings=settings, dns_resolver=dns_resolver)
        _validate_db_tls_policy(cfg, settings=settings)
        t0 = time.perf_counter()
        conn = self._open_connection(cfg, secret_plaintext=secret_plaintext, db_connection_factory=db_connection_factory)
        try:
            with conn.cursor() as cur:
                cur.execute("SET TRANSACTION ISOLATION LEVEL READ COMMITTED")
                cur.execute(
                    "SELECT COLUMN_NAME, DATA_TYPE, IS_NULLABLE "
                    "FROM INFORMATION_SCHEMA.COLUMNS "
                    "WHERE TABLE_SCHEMA = ? AND TABLE_NAME = ? "
                    "ORDER BY ORDINAL_POSITION ASC",
                    (cfg.allowed_schema, cfg.source_table),
                )
                col_rows = cur.fetchall()
                columns = tuple(
                    SourceSchemaColumn(name=str(r[0]), data_type=str(r[1]), nullable=(str(r[2]).upper() == "YES"))
                    for r in col_rows
                )
                col_names = [validate_sql_identifier(c.name, label="column") for c in columns]
                sch_id = validate_sql_identifier(cfg.allowed_schema, label="allowed_schema")
                tbl_id = validate_sql_identifier(cfg.source_table, label="source_table")
                wm_id = validate_sql_identifier(cfg.watermark_column, label="watermark_column")
                tb_id = validate_sql_identifier(cfg.tiebreaker_column, label="tiebreaker_column")
                dt_id = validate_sql_identifier(cfg.order_date_column, label="order_date_column")

                where_parts: list[str] = []
                params: list[object] = [min(int(cfg.batch_size), MAX_ROWS_PER_SYNC)]
                if not is_backfill and watermark_value:
                    if tiebreaker_value:
                        where_parts.append(f"([{wm_id}] > ? OR ([{wm_id}] = ? AND [{tb_id}] > ?))")
                        params.extend([watermark_value, watermark_value, tiebreaker_value])
                    else:
                        where_parts.append(f"[{wm_id}] > ?")
                        params.append(watermark_value)
                if window_start and dt_id.lower() in {n.lower() for n in col_names}:
                    where_parts.append(f"CAST([{dt_id}] AS DATE) >= ?")
                    params.append(window_start[:10])
                if window_end and dt_id.lower() in {n.lower() for n in col_names}:
                    where_parts.append(f"CAST([{dt_id}] AS DATE) <= ?")
                    params.append(window_end[:10])

                select_sql = ", ".join(f"[{c}]" for c in col_names)
                where_sql = f" WHERE {' AND '.join(where_parts)}" if where_parts else ""
                sql_text = (
                    f"SELECT TOP (?) {select_sql} "
                    f"FROM [{sch_id}].[{tbl_id}]{where_sql} "
                    f"ORDER BY [{wm_id}] ASC, [{tb_id}] ASC"
                )
                cur.execute(sql_text, tuple(params))
                fetched = cur.fetchall()
            conn.rollback()
        finally:
            conn.close()

        rows: list[dict[str, object]] = []
        max_wm = watermark_value
        max_tb = tiebreaker_value
        max_ts: datetime | None = None
        for raw_row in fetched:
            row_dict = {cname: raw_row[i] for i, cname in enumerate(col_names)}
            rows.append(row_dict)
            if row_dict.get(cfg.watermark_column) is not None:
                max_wm = str(row_dict[cfg.watermark_column])
                cand_ts = _coerce_utc_datetime(row_dict[cfg.watermark_column])
                if cand_ts is not None and (max_ts is None or cand_ts > max_ts):
                    max_ts = cand_ts
            if row_dict.get(cfg.tiebreaker_column) is not None:
                max_tb = str(row_dict[cfg.tiebreaker_column])

        elapsed_ms = max(1, int((time.perf_counter() - t0) * 1000))
        return ConnectorFetchResult(
            rows=tuple(rows),
            next_cursor=f"{max_wm}|{max_tb}" if max_wm and max_tb else max_wm,
            watermark_value=max_wm,
            tiebreaker_value=max_tb,
            observed_latency_ms=elapsed_ms,
            max_source_event_ts=max_ts,
            detected_columns=columns,
            source_record_count_estimate=len(rows),
        )


def _flatten_pos_erp_documents(
    docs: list[object],
    *,
    cfg: PosErpConnectorConfig,
) -> tuple[list[dict[str, object]], datetime | None]:
    """Flatten nested POS invoices / ERP sales documents with line items into canonical row dicts."""
    excluded = {s.strip().upper() for s in cfg.exclude_statuses if s.strip()}
    flattened: list[dict[str, object]] = []
    max_ts: datetime | None = None

    for doc in docs:
        if not isinstance(doc, dict):
            raise SourceValidationError("Mỗi chứng từ từ nguồn POS/ERP phải là đối tượng JSON hợp lệ.")
        raw_status = doc.get(cfg.status_field)
        if raw_status is not None and str(raw_status).strip().upper() in excluded:
            continue

        for ts_key in ("updated_at", "modified_at", "modifiedDate", "purchaseDate", "order_date", "doc_date"):
            cand_ts = _coerce_utc_datetime(doc.get(ts_key))
            if cand_ts is not None and (max_ts is None or cand_ts > max_ts):
                max_ts = cand_ts

        lines_val = _extract_dotted_value(doc, cfg.lines_json_path) if cfg.lines_json_path else None
        if isinstance(lines_val, list) and lines_val:
            header = {k: v for k, v in doc.items() if k != cfg.lines_json_path and not isinstance(v, (list, dict))}
            for line in lines_val:
                if not isinstance(line, dict):
                    continue
                merged: dict[str, object] = dict(header)
                merged.update(line)
                merged.setdefault("channel", cfg.default_channel)
                merged.setdefault("currency", "VND")
                flattened.append(merged)
        else:
            row_copy: dict[str, object] = dict(doc)
            row_copy.setdefault("channel", cfg.default_channel)
            row_copy.setdefault("currency", "VND")
            flattened.append(row_copy)

        if len(flattened) > MAX_ROWS_PER_SYNC:
            raise SourceUpstreamError(
                f"Đợt đồng bộ POS/ERP vượt quá giới hạn an toàn {MAX_ROWS_PER_SYNC} dòng.",
                status_code=502,
                error_code="SOURCE_SYNC_ROW_BUDGET_EXCEEDED",
            )

    return flattened, max_ts


class _BasePosErpHttpConnector(BaseIncrementalConnector):
    driver_package = "httpx"
    _allowed_profiles: tuple[str, ...] = ()

    def validate_config(
        self,
        raw_config: dict[str, Any],
        *,
        settings: Settings,
        dns_resolver: DnsResolverFn | None = None,
    ) -> dict[str, Any]:
        cfg = PosErpConnectorConfig.model_validate(raw_config)
        if self._allowed_profiles and cfg.provider_profile not in self._allowed_profiles:
            raise SourceValidationError(
                f"Hồ sơ nhà cung cấp '{cfg.provider_profile}' không hợp lệ cho loại đầu nối {self.connector_type}."
            )
        normalized_url = validate_connector_url(
            cfg.base_url,
            settings=settings,
            dns_resolver=dns_resolver,
        )
        safe_proxy = validate_safe_proxy_url(
            cfg.proxy_url,
            settings=settings,
            dns_resolver=dns_resolver,
        )
        return cfg.model_copy(update={"base_url": normalized_url, "proxy_url": safe_proxy}).model_dump(mode="json")

    def _build_headers(self, cfg: PosErpConnectorConfig, secret_plaintext: str | None) -> dict[str, str]:
        headers = {"Accept": "application/json"}
        if cfg.auth_scheme == "None" or not secret_plaintext:
            return headers
        if cfg.auth_scheme == "Bearer":
            headers[cfg.auth_header_name] = f"Bearer {secret_plaintext}"
        else:
            headers[cfg.auth_header_name] = secret_plaintext
        return headers

    def probe_and_discover(
        self,
        raw_config: dict[str, Any],
        *,
        secret_plaintext: str | None,
        settings: Settings,
        dns_resolver: DnsResolverFn | None = None,
        http_client_factory: HttpClientFactory | None = None,
        db_connection_factory: DbConnectionFactory | None = None,
    ) -> ConnectorDiscoveryResult:
        cfg = PosErpConnectorConfig.model_validate(raw_config)
        base_url = validate_connector_url(cfg.base_url, settings=settings, dns_resolver=dns_resolver)
        safe_proxy = validate_safe_proxy_url(cfg.proxy_url, settings=settings, dns_resolver=dns_resolver)
        target_url = f"{base_url}{cfg.endpoint_path}"
        headers = self._build_headers(cfg, secret_plaintext)
        t0 = time.perf_counter()
        try:
            with _make_safe_http_client(
                timeout=REST_TIMEOUT_SECONDS,
                proxy_url=safe_proxy,
                http_client_factory=http_client_factory,
            ) as client:
                resp = client.get(target_url, headers=headers)
        except httpx.TimeoutException as exc:
            raise SourceUpstreamError(
                "Kết nối tới hệ thống POS/ERP vượt quá thời gian chờ cho phép.",
                status_code=504,
                error_code="SOURCE_UPSTREAM_TIMEOUT",
            ) from exc
        except httpx.HTTPError as exc:
            raise SourceUpstreamError(
                "Không thể kết nối tới điểm đọc dữ liệu POS/ERP.",
                status_code=502,
                error_code="SOURCE_UPSTREAM_UNREACHABLE",
            ) from exc

        parsed = _read_bounded_json_response(resp)
        raw_items = parsed if isinstance(parsed, list) else _extract_dotted_value(parsed, cfg.items_json_path)
        if not isinstance(raw_items, list):
            raise SourceUpstreamError(
                f"Phản hồi POS/ERP thiếu danh sách bản ghi tại trường '{cfg.items_json_path}'.",
                status_code=502,
                error_code="SOURCE_SCHEMA_MISMATCH",
            )
        flattened, _ = _flatten_pos_erp_documents(raw_items, cfg=cfg)
        cols = _infer_columns_from_rows(flattened)
        elapsed_ms = max(1, int((time.perf_counter() - t0) * 1000))
        return ConnectorDiscoveryResult(
            scope_label=f"{cfg.provider_profile} ({target_url})",
            observed_latency_ms=elapsed_ms,
            records_sampled=len(flattened),
            columns=cols,
            http_status=resp.status_code,
        )

    def fetch_incremental(
        self,
        raw_config: dict[str, Any],
        *,
        secret_plaintext: str | None,
        settings: Settings,
        cursor: str | None,
        watermark_value: str | None,
        tiebreaker_value: str | None,
        window_start: str | None,
        window_end: str | None,
        is_backfill: bool = False,
        dns_resolver: DnsResolverFn | None = None,
        http_client_factory: HttpClientFactory | None = None,
        db_connection_factory: DbConnectionFactory | None = None,
    ) -> ConnectorFetchResult:
        cfg = PosErpConnectorConfig.model_validate(raw_config)
        base_url = validate_connector_url(cfg.base_url, settings=settings, dns_resolver=dns_resolver)
        safe_proxy = validate_safe_proxy_url(cfg.proxy_url, settings=settings, dns_resolver=dns_resolver)
        target_url = f"{base_url}{cfg.endpoint_path}"
        headers = self._build_headers(cfg, secret_plaintext)
        t0 = time.perf_counter()

        collected_rows: list[dict[str, object]] = []
        current_cursor = None if is_backfill else (cursor or watermark_value)
        final_next_cursor = current_cursor
        seen_cursors: set[str] = set()
        max_ts: datetime | None = None

        with _make_safe_http_client(
            timeout=REST_TIMEOUT_SECONDS,
            proxy_url=safe_proxy,
            http_client_factory=http_client_factory,
        ) as client:
            for _page in range(MAX_REST_PAGES_PER_SYNC):
                params: dict[str, str] = {}
                if current_cursor:
                    params[cfg.cursor_param] = current_cursor
                if window_start:
                    params[cfg.from_param] = window_start
                if window_end:
                    params[cfg.to_param] = window_end
                try:
                    resp = client.get(target_url, headers=headers, params=params)
                except httpx.TimeoutException as exc:
                    raise SourceUpstreamError(
                        "Đọc dữ liệu từ nguồn POS/ERP vượt quá thời gian chờ.",
                        status_code=504,
                        error_code="SOURCE_UPSTREAM_TIMEOUT",
                    ) from exc
                except httpx.HTTPError as exc:
                    raise SourceUpstreamError(
                        "Lỗi kết nối khi đọc trang dữ liệu POS/ERP.",
                        status_code=502,
                        error_code="SOURCE_UPSTREAM_UNREACHABLE",
                    ) from exc

                parsed = _read_bounded_json_response(resp)
                if isinstance(parsed, list):
                    raw_items = parsed
                    page_next_cursor = None
                else:
                    raw_items = _extract_dotted_value(parsed, cfg.items_json_path)
                    if not isinstance(raw_items, list):
                        raise SourceUpstreamError(
                            f"Phản hồi POS/ERP thiếu danh sách tại '{cfg.items_json_path}'.",
                            status_code=502,
                            error_code="SOURCE_SCHEMA_MISMATCH",
                        )
                    raw_next = (
                        _extract_dotted_value(parsed, cfg.next_cursor_json_path)
                        if cfg.next_cursor_json_path
                        else None
                    )
                    page_next_cursor = (
                        str(raw_next).strip()
                        if raw_next is not None and str(raw_next).strip()
                        else None
                    )

                page_rows, page_max_ts = _flatten_pos_erp_documents(raw_items, cfg=cfg)
                if page_max_ts is not None and (max_ts is None or page_max_ts > max_ts):
                    max_ts = page_max_ts
                collected_rows.extend(page_rows)
                if len(collected_rows) > MAX_ROWS_PER_SYNC:
                    raise SourceUpstreamError(
                        f"Đợt đồng bộ vượt quá giới hạn {MAX_ROWS_PER_SYNC} dòng.",
                        status_code=502,
                        error_code="SOURCE_SYNC_ROW_BUDGET_EXCEEDED",
                    )

                if page_next_cursor is not None:
                    final_next_cursor = page_next_cursor
                if not page_next_cursor or page_next_cursor == current_cursor or page_next_cursor in seen_cursors:
                    break
                seen_cursors.add(page_next_cursor)
                current_cursor = page_next_cursor

        elapsed_ms = max(1, int((time.perf_counter() - t0) * 1000))
        cols = _infer_columns_from_rows(collected_rows)
        return ConnectorFetchResult(
            rows=tuple(collected_rows),
            next_cursor=final_next_cursor,
            watermark_value=final_next_cursor or (max_ts.isoformat() if max_ts else None),
            tiebreaker_value=None,
            observed_latency_ms=elapsed_ms,
            max_source_event_ts=max_ts,
            detected_columns=cols,
            source_record_count_estimate=len(collected_rows),
        )


class PosHttpIncrementalConnector(_BasePosErpHttpConnector):
    connector_type = "POS_HTTP_READ"
    _allowed_profiles = ("KIOTVIET_V1", "SAPO_POS_V1", "HARAVAN_POS_V1", "GENERIC_POS_V1")

    def catalog_entry(self) -> ConnectorCatalogEntry:
        return ConnectorCatalogEntry(
            connector_type="POS_HTTP_READ",
            title="Đầu nối phần mềm bán hàng tại quầy (POS)",
            status="READY",
            driver_package="httpx",
            driver_installed=True,
            sync_mode="BATCH_INCREMENTAL",
            supports_cursor=True,
            supports_time_window=True,
            supports_cdc=False,
            supports_schema_discovery=True,
            supports_backfill=True,
            read_only_enforced=True,
            documented_contract_summary="Hỗ trợ hồ sơ KIOTVIET_V1 / SAPO_POS_V1 / HARAVAN_POS_V1 / GENERIC_POS_V1; tách dòng hóa đơn lồng nhau, lọc đơn hủy, HTTPS GET chỉ đọc.",
            description="Đọc hóa đơn bán hàng tại quầy tăng dần qua giao thức bảo mật, tự tách chi tiết dòng sản phẩm và chống trùng đơn.",
        )


class ErpHttpIncrementalConnector(_BasePosErpHttpConnector):
    connector_type = "ERP_HTTP_READ"
    _allowed_profiles = ("MISA_AMIS_V1", "ODOO_REST_V1", "SAP_ODATA_READ_V1", "GENERIC_ERP_V1")

    def catalog_entry(self) -> ConnectorCatalogEntry:
        return ConnectorCatalogEntry(
            connector_type="ERP_HTTP_READ",
            title="Đầu nối hệ thống kế toán / hoạch định (ERP)",
            status="READY",
            driver_package="httpx",
            driver_installed=True,
            sync_mode="BATCH_INCREMENTAL",
            supports_cursor=True,
            supports_time_window=True,
            supports_cdc=False,
            supports_schema_discovery=True,
            supports_backfill=True,
            read_only_enforced=True,
            documented_contract_summary="Hỗ trợ hồ sơ MISA_AMIS_V1 / ODOO_REST_V1 / SAP_ODATA_READ_V1 / GENERIC_ERP_V1; đọc chứng từ bán hàng chỉ đọc có con trỏ và đối soát.",
            description="Đọc chứng từ bán hàng từ hệ thống kế toán/ERP một chiều chỉ đọc theo dấu trang và khung ngày đối soát.",
        )


class ConnectorRegistry:
    """Registry for documented Connector SDK pull implementations."""

    def __init__(self) -> None:
        self._connectors: dict[str, BaseIncrementalConnector] = {}

    def register(self, connector: BaseIncrementalConnector) -> None:
        self._connectors[connector.connector_type] = connector

    def get(self, connector_type: str) -> BaseIncrementalConnector:
        if connector_type not in self._connectors:
            raise SourceValidationError(
                f"Loại đầu nối '{connector_type}' không hỗ trợ kéo dữ liệu chủ động."
            )
        return self._connectors[connector_type]

    def has(self, connector_type: str) -> bool:
        return connector_type in self._connectors

    def catalog_entries(self) -> list[ConnectorCatalogEntry]:
        return [conn.catalog_entry() for conn in self._connectors.values()]


CONNECTOR_REGISTRY = ConnectorRegistry()
CONNECTOR_REGISTRY.register(RestReadConnector())
CONNECTOR_REGISTRY.register(PostgresIncrementalConnector())
CONNECTOR_REGISTRY.register(MysqlIncrementalConnector())
CONNECTOR_REGISTRY.register(SqlServerIncrementalConnector())
CONNECTOR_REGISTRY.register(PosHttpIncrementalConnector())
CONNECTOR_REGISTRY.register(ErpHttpIncrementalConnector())
