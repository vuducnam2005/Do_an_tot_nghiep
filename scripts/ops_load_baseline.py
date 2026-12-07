"""Local ASGI/HTTP latency & error-rate load baseline probe (OPS-39)."""

from __future__ import annotations

import argparse
import asyncio
import json
import math
from pathlib import Path
import sys
import time
from typing import Any

from fastapi.testclient import TestClient
import httpx

REPO_ROOT = Path(__file__).resolve().parent.parent
API_DIR = REPO_ROOT / "services" / "api"
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))


def _pct(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    rank = (pct / 100.0) * (len(s) - 1)
    lo = int(math.floor(rank))
    hi = int(math.ceil(rank))
    if lo == hi:
        return round(s[lo], 2)
    return round(s[lo] + (rank - lo) * (s[hi] - s[lo]), 2)


async def _run_async_asgi_rounds(
    asgi_app: Any,
    *,
    rounds: int,
    routes: tuple[str, ...],
) -> tuple[list[float], int, int]:
    latencies_ms: list[float] = []
    status_2xx = 0
    status_5xx = 0
    transport = httpx.ASGITransport(app=asgi_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
        for idx in range(rounds):
            target = routes[idx % len(routes)]
            req_t0 = time.perf_counter()
            res = await client.get(target)
            dur_ms = (time.perf_counter() - req_t0) * 1000.0
            latencies_ms.append(dur_ms)
            if 200 <= res.status_code < 400:
                status_2xx += 1
            elif res.status_code >= 500:
                status_5xx += 1
    return latencies_ms, status_2xx, status_5xx


def run_load_baseline_probe(
    asgi_app: Any,
    *,
    rounds: int = 30,
    routes: tuple[str, ...] = ("/health", "/health/ready", "/openapi.json"),
    trigger_lifespan: bool = True,
) -> dict[str, Any]:
    """Execute bounded in-process load rounds measuring p50/p95/p99 latency, RPS, and zero 5xx rate."""
    bounded_rounds = max(5, min(int(rounds), 200))
    latencies_ms: list[float] = []
    status_2xx = 0
    status_5xx = 0

    t_start = time.perf_counter()
    if trigger_lifespan:
        with TestClient(asgi_app, raise_server_exceptions=False) as client:
            for idx in range(bounded_rounds):
                target = routes[idx % len(routes)]
                req_t0 = time.perf_counter()
                res = client.get(target)
                dur_ms = (time.perf_counter() - req_t0) * 1000.0
                latencies_ms.append(dur_ms)
                if 200 <= res.status_code < 400:
                    status_2xx += 1
                elif res.status_code >= 500:
                    status_5xx += 1
    else:
        latencies_ms, status_2xx, status_5xx = asyncio.run(
            _run_async_asgi_rounds(asgi_app, rounds=bounded_rounds, routes=routes)
        )

    total_elapsed_s = max(0.001, time.perf_counter() - t_start)
    p50 = _pct(latencies_ms, 50.0)
    p95 = _pct(latencies_ms, 95.0)
    p99 = _pct(latencies_ms, 99.0)
    avg = round(sum(latencies_ms) / len(latencies_ms), 2) if latencies_ms else 0.0
    rps = round(bounded_rounds / total_elapsed_s, 2)
    err_rate = round((status_5xx / bounded_rounds) * 100.0, 2)
    passed = (status_5xx == 0) and (p95 <= 500.0)

    return {
        "status": "PASSED" if passed else ("PARTIAL" if status_5xx == 0 else "FAILED"),
        "rounds": bounded_rounds,
        "routes_tested": list(routes),
        "success_2xx_count": status_2xx,
        "server_5xx_count": status_5xx,
        "error_5xx_rate_pct": err_rate,
        "latency_p50_ms": p50,
        "latency_p95_ms": p95,
        "latency_p99_ms": p99,
        "avg_latency_ms": avg,
        "throughput_rps": rps,
        "duration_ms": int(round(total_elapsed_s * 1000.0)),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Run local bounded ASGI latency/load baseline probe.")
    parser.add_argument("--rounds", type=int, default=30)
    args = parser.parse_args()

    from app.core.config import Settings, get_settings
    from app.main import app

    prev = app.dependency_overrides.get(get_settings)
    app.dependency_overrides[get_settings] = lambda: Settings(
        api_env="development",
        sales_worker_enabled=False,
        platform_job_worker_enabled=False,
    )
    try:
        res = run_load_baseline_probe(app, rounds=args.rounds, routes=("/health", "/openapi.json"))
    finally:
        if prev is None:
            app.dependency_overrides.pop(get_settings, None)
        else:
            app.dependency_overrides[get_settings] = prev

    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0 if res["status"] in ("PASSED", "PARTIAL") and res["server_5xx_count"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
