"""Request tracing, structured JSON logging, rolling HTTP latency/error collector, resources, and readiness probes (OPS-39)."""

from __future__ import annotations

from collections import deque
import ctypes
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import logging
import math
import os
from pathlib import Path
import re
import shutil
import sys
import threading
import time
from typing import Any

from sqlalchemy import create_engine, inspect, pool, text
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.gold_manifest import load_active_gold_snapshot
from app.db.session import normalize_postgres_dsn
from app.modules.audit.redaction import sanitize_audit_text
from app.modules.ops.schemas import (
    DependencyProbeItem,
    OpsReadinessResponse,
    OpsResourceMetrics,
    OpsRouteGroupStats,
    OpsTelemetrySummary,
    ReadinessStatus,
)

EXPECTED_ALEMBIC_HEAD = "20261216_0048"
_REQUEST_ID_SAFE_RE = re.compile(r"^[A-Za-z0-9._-]{8,64}$")
_SENSITIVE_LOG_QUERY_KEYS = ("token", "key", "secret", "password", "pass", "auth")
_HTTP_LOGGER = logging.getLogger("retail_ai.ops.http")


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def sanitize_request_id(raw: str | None) -> str | None:
    if not raw:
        return None
    trimmed = raw.strip()
    if _REQUEST_ID_SAFE_RE.fullmatch(trimmed):
        return trimmed
    return None


def classify_route_group(path: str) -> str:
    if path.startswith("/api/v1/auth") or path.startswith("/api/v1/audit"):
        return "AUTH"
    if path.startswith("/api/v1/analytics") or path.startswith("/api/v1/metrics") or path.startswith("/api/v1/reports") or path.startswith("/api/v1/dashboard"):
        return "ANALYTICS"
    if path.startswith("/api/v1/sales") or path.startswith("/api/v1/finance") or path.startswith("/api/v1/inventory") or path.startswith("/api/v1/purchasing"):
        return "SALES"
    if path.startswith("/api/v1/ai") or path.startswith("/api/v1/knowledge"):
        return "AI"
    if path.startswith("/health") or path.startswith("/api/v1/ops") or path.startswith("/api/v1/jobs") or path.startswith("/api/v1/sources"):
        return "SYSTEM"
    return "OPERATIONS"


@dataclass(frozen=True)
class _HttpSample:
    route_group: str
    status_code: int
    duration_ms: float


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return round(sorted_vals[0], 2)
    rank = (pct / 100.0) * (len(sorted_vals) - 1)
    lo = int(math.floor(rank))
    hi = int(math.ceil(rank))
    if lo == hi:
        return round(sorted_vals[lo], 2)
    frac = rank - lo
    return round(sorted_vals[lo] + frac * (sorted_vals[hi] - sorted_vals[lo]), 2)


class OpsTelemetryRegistry:
    """Thread-safe rolling buffer of recent HTTP latencies and status counters."""

    def __init__(self, max_samples: int = 2000) -> None:
        self._max_samples = max_samples
        self._lock = threading.Lock()
        self._samples: deque[_HttpSample] = deque(maxlen=max_samples)
        self._started_monotonic = time.monotonic()

    def uptime_seconds(self) -> float:
        return round(max(0.0, time.monotonic() - self._started_monotonic), 2)

    def record(self, *, path: str, status_code: int, duration_ms: float) -> None:
        grp = classify_route_group(path)
        sample = _HttpSample(
            route_group=grp,
            status_code=int(status_code),
            duration_ms=max(0.0, float(duration_ms)),
        )
        with self._lock:
            self._samples.append(sample)

    def snapshot(self) -> OpsTelemetrySummary:
        with self._lock:
            samples = list(self._samples)

        total = len(samples)
        c2 = sum(1 for s in samples if 200 <= s.status_code < 400)
        c4 = sum(1 for s in samples if 400 <= s.status_code < 500)
        c5 = sum(1 for s in samples if s.status_code >= 500)
        durs = sorted(s.duration_ms for s in samples)
        avg = round(sum(durs) / total, 2) if total else 0.0
        err5_rate = round((c5 / total) * 100.0, 2) if total else 0.0

        groups: dict[str, list[_HttpSample]] = {}
        for s in samples:
            groups.setdefault(s.route_group, []).append(s)

        by_group: list[OpsRouteGroupStats] = []
        for g_name in sorted(groups.keys()):
            gs = groups[g_name]
            gd = sorted(x.duration_ms for x in gs)
            n = len(gs)
            by_group.append(
                OpsRouteGroupStats(
                    route_group=g_name,
                    request_count=n,
                    success_2xx_count=sum(1 for x in gs if 200 <= x.status_code < 400),
                    client_4xx_count=sum(1 for x in gs if 400 <= x.status_code < 500),
                    server_5xx_count=sum(1 for x in gs if x.status_code >= 500),
                    latency_p50_ms=_percentile(gd, 50.0),
                    latency_p95_ms=_percentile(gd, 95.0),
                    latency_p99_ms=_percentile(gd, 99.0),
                    avg_latency_ms=round(sum(gd) / n, 2) if n else 0.0,
                )
            )

        return OpsTelemetrySummary(
            window_samples=total,
            buffer_capacity=self._max_samples,
            request_count=total,
            success_2xx_count=c2,
            client_4xx_count=c4,
            server_5xx_count=c5,
            error_5xx_rate_pct=err5_rate,
            latency_p50_ms=_percentile(durs, 50.0),
            latency_p95_ms=_percentile(durs, 95.0),
            latency_p99_ms=_percentile(durs, 99.0),
            avg_latency_ms=avg,
            by_group=by_group,
        )


GLOBAL_OPS_TELEMETRY = OpsTelemetryRegistry()


def emit_structured_http_log(
    *,
    request_id: str,
    method: str,
    path: str,
    status_code: int,
    duration_ms: float,
) -> dict[str, Any]:
    """Build and log a redacted single-line JSON HTTP trace record without secret leakage."""
    clean_path, _ = sanitize_audit_text(path.split("?", 1)[0])
    payload = {
        "ts": _utc_now().isoformat(),
        "level": "ERROR" if status_code >= 500 else ("WARNING" if status_code >= 400 else "INFO"),
        "request_id": request_id,
        "method": method.upper(),
        "path": clean_path or "/",
        "route_group": classify_route_group(path),
        "status": int(status_code),
        "duration_ms": round(max(0.0, float(duration_ms)), 2),
    }
    _HTTP_LOGGER.debug(json.dumps(payload, ensure_ascii=False))
    return payload


def _read_process_rss_mb() -> float:
    if sys.platform == "win32":
        try:
            from ctypes import wintypes

            class _PROCESS_MEMORY_COUNTERS(ctypes.Structure):
                _fields_ = [
                    ("cb", wintypes.DWORD),
                    ("PageFaultCount", wintypes.DWORD),
                    ("PeakWorkingSetSize", ctypes.c_size_t),
                    ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t),
                    ("PeakPagefileUsage", ctypes.c_size_t),
                ]

            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel32.GetCurrentProcess.restype = wintypes.HANDLE
            psapi = ctypes.WinDLL("psapi", use_last_error=True)
            psapi.GetProcessMemoryInfo.argtypes = [
                wintypes.HANDLE,
                ctypes.POINTER(_PROCESS_MEMORY_COUNTERS),
                wintypes.DWORD,
            ]
            psapi.GetProcessMemoryInfo.restype = wintypes.BOOL

            counters = _PROCESS_MEMORY_COUNTERS()
            counters.cb = ctypes.sizeof(counters)
            handle = kernel32.GetCurrentProcess()
            if psapi.GetProcessMemoryInfo(
                handle, ctypes.byref(counters), counters.cb
            ):
                return round(counters.WorkingSetSize / (1024.0 * 1024.0), 2)
        except Exception:  # noqa: BLE001
            pass
    try:
        import resource

        rss_kb = float(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
        if sys.platform == "darwin":
            return round(rss_kb / (1024.0 * 1024.0), 2)
        return round(rss_kb / 1024.0, 2)
    except Exception:  # noqa: BLE001
        return 0.0


def get_process_resource_metrics(settings: Settings) -> OpsResourceMetrics:
    """Measure process memory (RSS MB), CPU seconds, threads, and disk space cleanly."""
    disk_target = settings.lakehouse_dir if settings.lakehouse_dir.exists() else Path(".")
    try:
        usage = shutil.disk_usage(disk_target)
        free_mb = round(usage.free / (1024.0 * 1024.0), 1)
        used_pct = round((usage.used / usage.total) * 100.0, 2) if usage.total > 0 else 0.0
    except Exception:  # noqa: BLE001
        free_mb = 0.0
        used_pct = 0.0

    return OpsResourceMetrics(
        process_rss_mb=_read_process_rss_mb(),
        process_cpu_seconds=round(time.process_time(), 2),
        uptime_seconds=GLOBAL_OPS_TELEMETRY.uptime_seconds(),
        active_threads=threading.active_count(),
        disk_free_mb=free_mb,
        disk_used_pct=used_pct,
    )


def evaluate_dependency_readiness(
    settings: Settings,
    *,
    app_state: Any = None,
    session: Session | None = None,
) -> OpsReadinessResponse:
    """Probe PostgreSQL, Alembic schema alignment, analytics store, and workers without leaking secrets/paths."""
    start = time.perf_counter()
    checks: list[DependencyProbeItem] = []

    db_ok = False
    db_configured = bool(settings.database_url.strip())
    schema_ok = False

    if not db_configured:
        checks.append(
            DependencyProbeItem(
                component="operational_db",
                label_vi="Cơ sở dữ liệu vận hành",
                status="NOT_CONFIGURED",
                latency_ms=None,
                detail_vi="Chưa cấu hình chuỗi kết nối cơ sở dữ liệu vận hành.",
            )
        )
        checks.append(
            DependencyProbeItem(
                component="schema_alignment",
                label_vi="Phiên bản lược đồ dữ liệu",
                status="NOT_CONFIGURED",
                latency_ms=None,
                detail_vi="Bỏ qua kiểm tra lược đồ khi chưa nối cơ sở dữ liệu.",
            )
        )
    else:
        db_t0 = time.perf_counter()
        own_engine = None
        try:
            if session is not None:
                session.execute(text("SELECT 1"))
                conn_or_session = session
            else:
                dsn = normalize_postgres_dsn(settings.database_url)
                own_engine = create_engine(dsn, poolclass=pool.NullPool, future=True)
                conn_or_session = own_engine.connect()
                conn_or_session.execute(text("SELECT 1"))
            db_ms = round((time.perf_counter() - db_t0) * 1000.0, 2)
            db_ok = True
            checks.append(
                DependencyProbeItem(
                    component="operational_db",
                    label_vi="Cơ sở dữ liệu vận hành",
                    status="HEALTHY",
                    latency_ms=db_ms,
                    detail_vi="Kết nối cơ sở dữ liệu vận hành ổn định.",
                )
            )

            sc_t0 = time.perf_counter()
            insp_target = conn_or_session.connection() if isinstance(conn_or_session, Session) else conn_or_session
            insp = inspect(insp_target)
            has_alembic = insp.has_table("alembic_version")
            if has_alembic:
                rev = conn_or_session.execute(text("SELECT version_num FROM alembic_version LIMIT 1")).scalar()
                if str(rev or "") == EXPECTED_ALEMBIC_HEAD:
                    schema_ok = True
                    checks.append(
                        DependencyProbeItem(
                            component="schema_alignment",
                            label_vi="Phiên bản lược đồ dữ liệu",
                            status="HEALTHY",
                            latency_ms=round((time.perf_counter() - sc_t0) * 1000.0, 2),
                            detail_vi="Lược đồ dữ liệu đồng bộ đúng phiên bản hiện hành.",
                        )
                    )
                else:
                    checks.append(
                        DependencyProbeItem(
                            component="schema_alignment",
                            label_vi="Phiên bản lược đồ dữ liệu",
                            status="DEGRADED",
                            latency_ms=round((time.perf_counter() - sc_t0) * 1000.0, 2),
                            detail_vi="Phiên bản lược đồ chưa khớp mốc nâng cấp mới nhất.",
                        )
                    )
            else:
                checks.append(
                    DependencyProbeItem(
                        component="schema_alignment",
                        label_vi="Phiên bản lược đồ dữ liệu",
                        status="DEGRADED",
                        latency_ms=round((time.perf_counter() - sc_t0) * 1000.0, 2),
                        detail_vi="Chưa ghi nhận bảng quản lý nâng cấp lược đồ.",
                    )
                )
            if own_engine is not None and conn_or_session is not session:
                conn_or_session.close()
        except Exception:  # noqa: BLE001
            db_ms = round((time.perf_counter() - db_t0) * 1000.0, 2)
            checks.append(
                DependencyProbeItem(
                    component="operational_db",
                    label_vi="Cơ sở dữ liệu vận hành",
                    status="UNHEALTHY",
                    latency_ms=db_ms,
                    detail_vi="Không thể kết nối tới cơ sở dữ liệu vận hành.",
                )
            )
            checks.append(
                DependencyProbeItem(
                    component="schema_alignment",
                    label_vi="Phiên bản lược đồ dữ liệu",
                    status="UNHEALTHY",
                    latency_ms=None,
                    detail_vi="Không thể kiểm tra lược đồ do mất kết nối cơ sở dữ liệu.",
                )
            )
        finally:
            if own_engine is not None:
                own_engine.dispose()

    # Probe 3: Analytics store (Gold manifest or fallback CSV readable)
    an_t0 = time.perf_counter()
    try:
        paths = PipelinePaths.from_settings(settings)
        if paths.published_gold_manifest_path.is_file():
            load_active_gold_snapshot(paths, verify_checksums=False)
            checks.append(
                DependencyProbeItem(
                    component="analytics_store",
                    label_vi="Kho dữ liệu phân tích",
                    status="HEALTHY",
                    latency_ms=round((time.perf_counter() - an_t0) * 1000.0, 2),
                    detail_vi="Bản tổng hợp phân tích đang sẵn sàng phục vụ truy vấn.",
                )
            )
        elif settings.data_source_path.is_file():
            checks.append(
                DependencyProbeItem(
                    component="analytics_store",
                    label_vi="Kho dữ liệu phân tích",
                    status="DEGRADED",
                    latency_ms=round((time.perf_counter() - an_t0) * 1000.0, 2),
                    detail_vi="Chưa có bản tổng hợp đã xuất bản; đang dùng tệp nguồn dự phòng.",
                )
            )
        else:
            checks.append(
                DependencyProbeItem(
                    component="analytics_store",
                    label_vi="Kho dữ liệu phân tích",
                    status="DEGRADED",
                    latency_ms=round((time.perf_counter() - an_t0) * 1000.0, 2),
                    detail_vi="Chưa phát hiện dữ liệu phân tích đã xuất bản trong không gian hiện tại.",
                )
            )
    except Exception:  # noqa: BLE001
        checks.append(
            DependencyProbeItem(
                component="analytics_store",
                label_vi="Kho dữ liệu phân tích",
                status="UNHEALTHY",
                latency_ms=round((time.perf_counter() - an_t0) * 1000.0, 2),
                detail_vi="Không thể đọc siêu dữ liệu bản tổng hợp phân tích.",
            )
        )

    # Probe 4: Background workers
    sales_w = getattr(app_state, "sales_worker", None) if app_state is not None else None
    plat_w = getattr(app_state, "platform_worker", None) if app_state is not None else None
    sales_thread = getattr(sales_w, "_thread", None)
    plat_thread = getattr(plat_w, "_thread", None)
    if settings.sales_worker_enabled or settings.platform_job_worker_enabled:
        s_ok = (not settings.sales_worker_enabled) or (sales_thread is not None and sales_thread.is_alive())
        p_ok = (not settings.platform_job_worker_enabled) or (plat_thread is not None and plat_thread.is_alive())
        if sales_w is None and plat_w is None:
            checks.append(
                DependencyProbeItem(
                    component="background_workers",
                    label_vi="Luồng xử lý nền",
                    status="DEGRADED",
                    latency_ms=0.0,
                    detail_vi="Tiến trình kiểm tra trực tiếp không gắn vòng đời luồng nền.",
                )
            )
        elif s_ok and p_ok:
            checks.append(
                DependencyProbeItem(
                    component="background_workers",
                    label_vi="Luồng xử lý nền",
                    status="HEALTHY",
                    latency_ms=0.0,
                    detail_vi="Các luồng đồng bộ nhập liệu và tác vụ định kỳ đang hoạt động.",
                )
            )
        else:
            checks.append(
                DependencyProbeItem(
                    component="background_workers",
                    label_vi="Luồng xử lý nền",
                    status="DEGRADED",
                    latency_ms=0.0,
                    detail_vi="Một số luồng xử lý nền chưa ở trạng thái chạy liên tục.",
                )
            )
    else:
        checks.append(
            DependencyProbeItem(
                component="background_workers",
                label_vi="Luồng xử lý nền",
                status="DEGRADED",
                latency_ms=0.0,
                detail_vi="Luồng xử lý nền được tắt có chủ đích theo cấu hình môi trường.",
            )
        )

    statuses = {c.status for c in checks}
    if db_configured and not db_ok:
        overall: ReadinessStatus = "NOT_READY"
    elif "UNHEALTHY" in statuses or "DEGRADED" in statuses or "NOT_CONFIGURED" in statuses:
        overall = "DEGRADED"
    else:
        overall = "READY"

    return OpsReadinessResponse(
        readiness_status=overall,
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.api_env,
        checked_at=_utc_now(),
        total_latency_ms=round((time.perf_counter() - start) * 1000.0, 2),
        checks=checks,
    )
