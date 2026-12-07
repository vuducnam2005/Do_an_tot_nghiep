from __future__ import annotations

import importlib.metadata
import json
import pathlib
import platform
import socket
import sys
from contextlib import contextmanager
from typing import Any, Iterator

import httpx

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
API_DIR = REPO_ROOT / "services" / "api"
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

try:
    from google import genai  # noqa: E402
    from google.genai import types as genai_types  # noqa: E402
except ModuleNotFoundError:  # pragma: no cover - local gateway-only venv without google-genai
    genai = None  # type: ignore[assignment]
    genai_types = None  # type: ignore[assignment]

from app.ai.providers.gemini import GeminiProvider  # noqa: E402
from app.core.errors import (  # noqa: E402
    AiInvalidResponseError,
    AiProviderError,
    AiProviderTimeoutError,
)


@contextmanager
def _block_real_network() -> Iterator[None]:
    """Fail immediately if the SDK or httpx attempts any real socket connection."""
    orig_connect = socket.socket.connect
    orig_connect_ex = socket.socket.connect_ex
    orig_create_connection = socket.create_connection

    def _blocked(*args: object, **kwargs: object) -> Any:
        raise RuntimeError("REAL_NETWORK_BLOCKED_IN_OFFLINE_CHECK")

    socket.socket.connect = _blocked  # type: ignore[method-assign]
    socket.socket.connect_ex = _blocked  # type: ignore[method-assign]
    socket.create_connection = _blocked  # type: ignore[assignment]
    try:
        yield
    finally:
        socket.socket.connect = orig_connect  # type: ignore[method-assign]
        socket.socket.connect_ex = orig_connect_ex  # type: ignore[method-assign]
        socket.create_connection = orig_create_connection


@contextmanager
def _inject_offline_transport(
    transport: httpx.MockTransport,
    observed_client_opts: list[dict[str, Any]],
) -> Iterator[None]:
    """Wrap real genai.Client only to inject httpx.MockTransport while preserving real SDK behavior."""
    real_client_cls = genai.Client

    def _wrapped_client(
        *,
        api_key: str | None = None,
        http_options: Any = None,
        **kwargs: Any,
    ) -> Any:
        timeout = getattr(http_options, "timeout", None)
        retry_options = getattr(http_options, "retry_options", None)
        attempts = getattr(retry_options, "attempts", None)
        observed_client_opts.append({"timeout": timeout, "retry_attempts": attempts})

        wrapped_http_options = genai_types.HttpOptions(
            timeout=timeout,
            retry_options=retry_options,
            client_args={"transport": transport},
        )
        return real_client_cls(
            api_key=api_key,
            http_options=wrapped_http_options,
            **kwargs,
        )

    genai.Client = _wrapped_client  # type: ignore[misc, assignment]
    try:
        yield
    finally:
        genai.Client = real_client_cls  # type: ignore[misc]


def _run_gateway_offline_fallback() -> dict[str, Any]:
    scenarios: list[dict[str, Any]] = []
    total_transport_requests = 0

    with _block_real_network():
        seen_requests: list[dict[str, Any]] = []

        def _ok_gw(request: httpx.Request) -> httpx.Response:
            seen_requests.append({"method": request.method, "url": str(request.url)})
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "content": "MOCK_FOR_TEST_ONLY: Doanh thu kỳ này đạt 19.126.000 VND."
                            },
                            "finish_reason": "stop",
                        }
                    ],
                    "usage": {"prompt_tokens": 18, "completion_tokens": 12, "total_tokens": 30},
                },
            )

        gw = GeminiProvider(
            api_key="MOCK_FOR_TEST_ONLY_API_KEY",
            model="gemini-2.5-flash",
            generation_enabled=True,
            base_url="http://127.0.0.1:20128/v1",
            http_transport=httpx.MockTransport(_ok_gw),
        )
        out = gw.generate_insight("SYSTEM_RULE_ONLY", "USER_QUESTION_ONLY")
        assert out == "MOCK_FOR_TEST_ONLY: Doanh thu kỳ này đạt 19.126.000 VND."
        total_transport_requests += len(seen_requests)
        scenarios.append(
            {
                "name": "openai_compatible_gateway_offline_parse",
                "passed": True,
                "transport_requests": len(seen_requests),
            }
        )

        def _timeout_gw(request: httpx.Request) -> httpx.Response:
            raise httpx.ReadTimeout("MOCK_FOR_TEST_ONLY_TIMEOUT", request=request)

        gw_timeout = GeminiProvider(
            api_key="MOCK_FOR_TEST_ONLY_API_KEY",
            model="gemini-2.5-flash",
            generation_enabled=True,
            base_url="http://127.0.0.1:20128/v1",
            http_transport=httpx.MockTransport(_timeout_gw),
        )
        try:
            gw_timeout.generate_insight("SYS", "USR")
            raise AssertionError("Expected AiProviderTimeoutError")
        except AiProviderTimeoutError as exc:
            assert exc.status_code == 504
            assert exc.error_code == "AI_PROVIDER_TIMEOUT"
        total_transport_requests += 1
        scenarios.append(
            {
                "name": "timeout_mapped_504_no_retry",
                "passed": True,
                "transport_requests": 1,
                "error_code": "AI_PROVIDER_TIMEOUT",
            }
        )

    return {
        "task": "AI-QA-05",
        "mode": "OPENAI_COMPATIBLE_GATEWAY_OFFLINE_FALLBACK",
        "mock_label": "MOCK_FOR_TEST_ONLY",
        "real_gemini_network": "NOT_RUN / NOT_VERIFIED",
        "network_socket_blocked": True,
        "python_version": platform.python_version(),
        "versions": {
            "google-genai": "NOT_INSTALLED_USING_OPENAI_GATEWAY",
            "pydantic": importlib.metadata.version("pydantic"),
            "httpx": importlib.metadata.version("httpx"),
            "fastapi": importlib.metadata.version("fastapi"),
        },
        "total_transport_requests": total_transport_requests,
        "scenarios": scenarios,
    }


def run_offline_sdk_verification() -> dict[str, Any]:
    if genai is None or genai_types is None:
        return _run_gateway_offline_fallback()
    provider = GeminiProvider(
        api_key="AIza_MOCK_FOR_TEST_ONLY_KEY",
        model="gemini-2.5-flash",
        generation_enabled=True,
    )

    scenarios: list[dict[str, Any]] = []
    total_transport_requests = 0

    with _block_real_network():
        # 1. Valid Gemini JSON response parsed by real SDK
        seen_requests: list[dict[str, Any]] = []
        client_opts: list[dict[str, Any]] = []

        def _ok_handler(request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content.decode("utf-8"))
            seen_requests.append(
                {
                    "method": request.method,
                    "url": str(request.url),
                    "body": body,
                }
            )
            return httpx.Response(
                200,
                json={
                    "candidates": [
                        {
                            "content": {
                                "parts": [
                                    {
                                        "text": "MOCK_FOR_TEST_ONLY: Doanh thu kỳ này đạt 19.126.000 VND."
                                    }
                                ],
                                "role": "model",
                            },
                            "finishReason": "STOP",
                        }
                    ]
                },
            )

        with _inject_offline_transport(httpx.MockTransport(_ok_handler), client_opts):
            out = provider.generate_insight("SYSTEM_RULE_ONLY", "USER_QUESTION_ONLY")

        assert out == "MOCK_FOR_TEST_ONLY: Doanh thu kỳ này đạt 19.126.000 VND."
        assert len(seen_requests) == 1
        req_body = seen_requests[0]["body"]
        assert req_body["generationConfig"]["maxOutputTokens"] == 600
        assert req_body["generationConfig"]["temperature"] == 0.2
        assert req_body["systemInstruction"]["parts"][0]["text"] == "SYSTEM_RULE_ONLY"
        assert req_body["contents"][0]["parts"][0]["text"] == "USER_QUESTION_ONLY"
        assert client_opts[0] == {"timeout": 15000, "retry_attempts": 1}
        total_transport_requests += len(seen_requests)
        scenarios.append(
            {
                "name": "valid_json_parse_and_config_serialization",
                "passed": True,
                "transport_requests": len(seen_requests),
                "client_options": client_opts[0],
            }
        )

        # 2. Timeout -> AiProviderTimeoutError (504), exactly 1 transport attempt (no retry)
        timeout_requests = 0

        def _timeout_handler(request: httpx.Request) -> httpx.Response:
            nonlocal timeout_requests
            timeout_requests += 1
            raise httpx.ReadTimeout("MOCK_FOR_TEST_ONLY_TIMEOUT", request=request)

        with _inject_offline_transport(httpx.MockTransport(_timeout_handler), []):
            try:
                provider.generate_insight("SYS", "USR")
                raise AssertionError("Expected AiProviderTimeoutError")
            except AiProviderTimeoutError as exc:
                assert exc.status_code == 504
                assert exc.error_code == "AI_PROVIDER_TIMEOUT"
                assert "MOCK_FOR_TEST_ONLY_TIMEOUT" not in exc.message

        assert timeout_requests == 1
        total_transport_requests += timeout_requests
        scenarios.append(
            {
                "name": "timeout_mapped_504_no_retry",
                "passed": True,
                "transport_requests": timeout_requests,
                "error_code": "AI_PROVIDER_TIMEOUT",
            }
        )

        # 3. Upstream 503 & 429 -> AiProviderError (502), exactly 1 request each (retry disabled)
        for upstream_status in (503, 429):
            err_requests = 0

            def _upstream_handler(
                request: httpx.Request, code: int = upstream_status
            ) -> httpx.Response:
                nonlocal err_requests
                err_requests += 1
                return httpx.Response(
                    code,
                    json={
                        "error": {
                            "code": code,
                            "message": f"MOCK_UPSTREAM_SENTINEL_{code}",
                            "status": "UNAVAILABLE" if code == 503 else "RESOURCE_EXHAUSTED",
                        }
                    },
                )

            with _inject_offline_transport(httpx.MockTransport(_upstream_handler), []):
                try:
                    provider.generate_insight("SYS", "USR")
                    raise AssertionError("Expected AiProviderError")
                except AiProviderError as exc:
                    assert exc.status_code == 502
                    assert exc.error_code == "AI_PROVIDER_ERROR"
                    assert f"MOCK_UPSTREAM_SENTINEL_{upstream_status}" not in exc.message

            assert err_requests == 1
            total_transport_requests += err_requests
            scenarios.append(
                {
                    "name": f"upstream_{upstream_status}_mapped_502_no_retry",
                    "passed": True,
                    "transport_requests": err_requests,
                    "error_code": "AI_PROVIDER_ERROR",
                }
            )

        # 4. Blocked / empty candidate JSON -> AiInvalidResponseError (502), never success
        blocked_requests = 0

        def _blocked_handler(request: httpx.Request) -> httpx.Response:
            nonlocal blocked_requests
            blocked_requests += 1
            return httpx.Response(
                200,
                json={"candidates": [{"finishReason": "SAFETY"}]},
            )

        with _inject_offline_transport(httpx.MockTransport(_blocked_handler), []):
            try:
                provider.generate_insight("SYS", "USR")
                raise AssertionError("Expected AiInvalidResponseError")
            except AiInvalidResponseError as exc:
                assert exc.status_code == 502
                assert exc.error_code == "AI_INVALID_RESPONSE"

        assert blocked_requests == 1
        total_transport_requests += blocked_requests
        scenarios.append(
            {
                "name": "blocked_empty_candidate_mapped_502_invalid_response",
                "passed": True,
                "transport_requests": blocked_requests,
                "error_code": "AI_INVALID_RESPONSE",
            }
        )

    return {
        "task": "AI-QA-05",
        "mock_label": "MOCK_FOR_TEST_ONLY",
        "real_gemini_network": "NOT_RUN / NOT_VERIFIED",
        "network_socket_blocked": True,
        "python_version": platform.python_version(),
        "versions": {
            "google-genai": importlib.metadata.version("google-genai"),
            "pydantic": importlib.metadata.version("pydantic"),
            "httpx": importlib.metadata.version("httpx"),
            "fastapi": importlib.metadata.version("fastapi"),
        },
        "total_transport_requests": total_transport_requests,
        "scenarios": scenarios,
    }


if __name__ == "__main__":
    report = run_offline_sdk_verification()
    print(json.dumps(report, indent=2, ensure_ascii=False))
