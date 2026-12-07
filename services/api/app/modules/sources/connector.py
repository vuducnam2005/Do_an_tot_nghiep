from __future__ import annotations

import csv
from dataclasses import dataclass
import io
import json
from typing import Callable

import httpx

from app.core.config import Settings
from app.core.errors import SourceSecurityError, SourceUpstreamError, SourceValidationError
from app.modules.sources.schemas import RestConnectorConfig
from app.modules.sources.security import DnsResolverFn, validate_connector_url

MAX_REST_RESPONSE_BYTES = 1_048_576
MAX_REST_PAGES_PER_SYNC = 5
MAX_ROWS_PER_SYNC = 2_000
REST_TIMEOUT_SECONDS = 10.0

CANONICAL_OUTPUT_COLUMNS = (
    "order_id",
    "order_date",
    "product_id",
    "product_name",
    "category",
    "quantity",
    "unit_price",
    "channel",
    "currency",
)

HttpClientFactory = Callable[..., httpx.Client]


@dataclass(frozen=True)
class RestProbeResult:
    http_status: int
    records_detected: int
    detected_fields: tuple[str, ...]


@dataclass(frozen=True)
class RestSyncFetchResult:
    rows: tuple[dict[str, object], ...]
    next_cursor: str | None


def _default_http_client_factory(
    *,
    timeout: float,
    follow_redirects: bool,
) -> httpx.Client:
    return httpx.Client(
        timeout=httpx.Timeout(timeout),
        follow_redirects=follow_redirects,
    )


def _extract_dotted_value(payload: object, dotted_path: str) -> object:
    current = payload
    for segment in dotted_path.split("."):
        key = segment.strip()
        if not key:
            continue
        if isinstance(current, dict) and key in current:
            current = current[key]
        else:
            return None
    return current


def _read_bounded_json_response(resp: httpx.Response) -> object:
    if 300 <= resp.status_code < 400:
        raise SourceSecurityError(
            "Máy chủ nguồn trả về chuyển hướng (redirect) bị chặn bởi chính sách chống SSRF."
        )
    if resp.status_code in (401, 403):
        raise SourceUpstreamError(
            "Nguồn kết nối từ chối xác thực (401/403). Vui lòng kiểm tra khóa hoặc quyền truy cập.",
            status_code=502,
            error_code="SOURCE_UPSTREAM_AUTH_FAILED",
        )
    if resp.status_code >= 400:
        raise SourceUpstreamError(
            f"Nguồn kết nối trả về lỗi HTTP {resp.status_code}.",
            status_code=502,
            error_code="SOURCE_UPSTREAM_HTTP_ERROR",
        )

    content = resp.content
    if len(content) > MAX_REST_RESPONSE_BYTES:
        raise SourceUpstreamError(
            "Phản hồi từ nguồn ngoài vượt quá giới hạn an toàn 1 MiB.",
            status_code=502,
            error_code="SOURCE_PAYLOAD_TOO_LARGE",
        )
    ctype = (resp.headers.get("content-type") or "").split(";")[0].strip().lower()
    if ctype and "json" not in ctype:
        raise SourceUpstreamError(
            "Nguồn ngoài không trả về định dạng application/json hợp lệ.",
            status_code=502,
            error_code="SOURCE_INVALID_CONTENT_TYPE",
        )
    try:
        return json.loads(content.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SourceUpstreamError(
            "Không thể phân tích dữ liệu JSON từ nguồn kết nối.",
            status_code=502,
            error_code="SOURCE_INVALID_JSON",
        ) from exc


def _build_auth_headers(
    config: RestConnectorConfig,
    secret_plaintext: str | None,
) -> dict[str, str]:
    headers: dict[str, str] = {"Accept": "application/json"}
    if config.auth_scheme == "None" or not secret_plaintext:
        return headers
    if config.auth_scheme == "Bearer":
        headers[config.auth_header_name] = f"Bearer {secret_plaintext}"
    else:
        headers[config.auth_header_name] = secret_plaintext
    return headers


def probe_rest_read_connector(
    *,
    config: RestConnectorConfig,
    secret_plaintext: str | None,
    settings: Settings,
    dns_resolver: DnsResolverFn | None = None,
    http_client_factory: HttpClientFactory | None = None,
) -> RestProbeResult:
    """Issue one read-only bounded GET probe against the configured REST connector."""
    base_url = validate_connector_url(
        config.base_url,
        settings=settings,
        dns_resolver=dns_resolver,
    )
    target_url = f"{base_url}{config.endpoint_path}"
    headers = _build_auth_headers(config, secret_plaintext)
    factory = http_client_factory or _default_http_client_factory

    try:
        with factory(timeout=REST_TIMEOUT_SECONDS, follow_redirects=False) as client:
            resp = client.get(target_url, headers=headers)
    except httpx.TimeoutException as exc:
        raise SourceUpstreamError(
            "Kết nối tới nguồn ngoài vượt quá thời gian chờ cho phép (10 giây).",
            status_code=504,
            error_code="SOURCE_UPSTREAM_TIMEOUT",
        ) from exc
    except httpx.HTTPError as exc:
        raise SourceUpstreamError(
            "Không thể thiết lập kết nối tới nguồn ngoài.",
            status_code=502,
            error_code="SOURCE_UPSTREAM_UNREACHABLE",
        ) from exc

    parsed = _read_bounded_json_response(resp)
    if isinstance(parsed, list):
        items = parsed
    else:
        extracted = _extract_dotted_value(parsed, config.items_json_path)
        if not isinstance(extracted, list):
            raise SourceUpstreamError(
                f"Không tìm thấy mảng bản ghi tại trường '{config.items_json_path}'.",
                status_code=502,
                error_code="SOURCE_SCHEMA_MISMATCH",
            )
        items = extracted

    detected_fields: list[str] = []
    if items and isinstance(items[0], dict):
        detected_fields = [str(k) for k in list(items[0].keys())[:30]]

    return RestProbeResult(
        http_status=resp.status_code,
        records_detected=len(items),
        detected_fields=tuple(detected_fields),
    )


def fetch_rest_read_pages(
    *,
    config: RestConnectorConfig,
    secret_plaintext: str | None,
    settings: Settings,
    cursor: str | None,
    window_start: str | None,
    window_end: str | None,
    dns_resolver: DnsResolverFn | None = None,
    http_client_factory: HttpClientFactory | None = None,
) -> RestSyncFetchResult:
    """Fetch up to MAX_REST_PAGES_PER_SYNC GET pages deterministically without auto-redirects."""
    base_url = validate_connector_url(
        config.base_url,
        settings=settings,
        dns_resolver=dns_resolver,
    )
    target_url = f"{base_url}{config.endpoint_path}"
    headers = _build_auth_headers(config, secret_plaintext)
    factory = http_client_factory or _default_http_client_factory

    collected_rows: list[dict[str, object]] = []
    current_cursor = cursor
    final_next_cursor = cursor
    seen_cursors: set[str] = set()

    with factory(timeout=REST_TIMEOUT_SECONDS, follow_redirects=False) as client:
        for _page in range(MAX_REST_PAGES_PER_SYNC):
            params: dict[str, str] = {}
            if current_cursor:
                params[config.cursor_param] = current_cursor
            if window_start:
                params[config.from_param] = window_start
            if window_end:
                params[config.to_param] = window_end

            try:
                resp = client.get(target_url, headers=headers, params=params)
            except httpx.TimeoutException as exc:
                raise SourceUpstreamError(
                    "Đọc dữ liệu từ nguồn ngoài vượt quá thời gian chờ cho phép.",
                    status_code=504,
                    error_code="SOURCE_UPSTREAM_TIMEOUT",
                ) from exc
            except httpx.HTTPError as exc:
                raise SourceUpstreamError(
                    "Lỗi kết nối khi đọc trang dữ liệu từ nguồn ngoài.",
                    status_code=502,
                    error_code="SOURCE_UPSTREAM_UNREACHABLE",
                ) from exc

            parsed = _read_bounded_json_response(resp)
            if isinstance(parsed, list):
                items_obj = parsed
                page_next_cursor = None
            else:
                items_obj = _extract_dotted_value(parsed, config.items_json_path)
                if not isinstance(items_obj, list):
                    raise SourceUpstreamError(
                        f"Phản hồi thiếu mảng bản ghi tại '{config.items_json_path}'.",
                        status_code=502,
                        error_code="SOURCE_SCHEMA_MISMATCH",
                    )
                raw_next = (
                    _extract_dotted_value(parsed, config.next_cursor_json_path)
                    if config.next_cursor_json_path
                    else None
                )
                page_next_cursor = (
                    str(raw_next).strip()
                    if raw_next is not None and str(raw_next).strip()
                    else None
                )

            for item in items_obj:
                if not isinstance(item, dict):
                    raise SourceValidationError("Mỗi bản ghi từ nguồn ngoài phải là JSON object.")
                collected_rows.append(item)
                if len(collected_rows) > MAX_ROWS_PER_SYNC:
                    raise SourceUpstreamError(
                        f"Một đợt đồng bộ vượt quá giới hạn {MAX_ROWS_PER_SYNC} bản ghi.",
                        status_code=502,
                        error_code="SOURCE_SYNC_ROW_BUDGET_EXCEEDED",
                    )

            if page_next_cursor is not None:
                final_next_cursor = page_next_cursor

            if not page_next_cursor or page_next_cursor == current_cursor or page_next_cursor in seen_cursors:
                break
            seen_cursors.add(page_next_cursor)
            current_cursor = page_next_cursor

    return RestSyncFetchResult(
        rows=tuple(collected_rows),
        next_cursor=final_next_cursor,
    )


def records_to_canonical_csv(
    rows: tuple[dict[str, object], ...] | list[dict[str, object]],
    *,
    field_mapping: dict[str, str] | None = None,
) -> str:
    """Project incoming source JSON objects through explicit mapping into canonical Sales CSV."""
    if not rows:
        raise SourceValidationError("Không có bản ghi nào để đồng bộ.")

    reverse_map: dict[str, str] = {}
    if field_mapping:
        for src_col, dst_col in field_mapping.items():
            if dst_col in CANONICAL_OUTPUT_COLUMNS:
                reverse_map[dst_col] = src_col

    buf = io.StringIO(newline="")
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(list(CANONICAL_OUTPUT_COLUMNS))

    for row in rows:
        lower_row = {str(k).strip().lower(): v for k, v in row.items()}
        out_cells: list[str] = []
        for canonical in CANONICAL_OUTPUT_COLUMNS:
            src_key = reverse_map.get(canonical, canonical)
            val = row.get(src_key)
            if val is None:
                val = lower_row.get(src_key.lower())
            if val is None and src_key != canonical:
                val = row.get(canonical)
                if val is None:
                    val = lower_row.get(canonical.lower())
            if val is None:
                if canonical == "category":
                    out_cells.append("Chưa phân loại")
                elif canonical == "channel":
                    out_cells.append("Kết nối API")
                elif canonical == "currency":
                    out_cells.append("VND")
                else:
                    out_cells.append("")
            elif isinstance(val, bool):
                raise SourceValidationError(
                    f"Trường '{canonical}' có giá trị boolean không hợp lệ."
                )
            else:
                out_cells.append(str(val).strip())
        writer.writerow(out_cells)

    return buf.getvalue()
