from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
import importlib.util
import json
import os
import re
import threading
import time
from typing import Literal
from urllib.parse import urlparse, urlunparse

import httpx

from app.ai.guardrails.validator import validate_provider_answer
from app.ai.schemas import AiProviderStatus, AiProviderStatusCode
from app.core.config import Settings, parse_bool_flag
from app.core.errors import (
    AiGenerationDisabledError,
    AiInvalidResponseError,
    AiProviderError,
    AiProviderNotConfiguredError,
    AiProviderTimeoutError,
    AiSdkMissingError,
    AppServiceError,
)

DEFAULT_GEMINI_TIMEOUT_SECONDS = 15.0
DEFAULT_MAX_OUTPUT_TOKENS = 600
DEFAULT_GATEWAY_TIMEOUT_SECONDS = 25.0
# OpenAI-compatible gateways (e.g. 9router) need extra headroom for structured Vietnamese JSON & reasoning tokens.
DEFAULT_GATEWAY_MAX_OUTPUT_TOKENS = 1200
# A streamed answer may keep arriving long after the per-read timeout; this caps the whole answer.
STREAM_TOTAL_SECONDS = 90.0
_CTRL_OR_WS_RE = re.compile(r"[\x00-\x20\x7f]")
_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1", "host.docker.internal"})


def _strip_optional_quotes(raw: str) -> str:
    trimmed = raw.strip()
    if len(trimmed) >= 2 and trimmed[0] == trimmed[-1] and trimmed[0] in ('"', "'"):
        return trimmed[1:-1].strip()
    return trimmed


def _is_loopback_gateway(base_url: str) -> bool:
    """Return True when normalized gateway URL targets local loopback or Docker host bridge."""
    if not base_url:
        return False
    return (urlparse(base_url).hostname or "").lower() in _LOOPBACK_HOSTS


def _normalize_gateway_base_url(raw_url: str | None) -> str | None:
    """Normalize an optional OpenAI-compatible gateway URL; allow HTTP only for local/host-bridge hosts."""
    if raw_url is None:
        return ""
    cleaned = _strip_optional_quotes(raw_url)
    if not cleaned:
        return ""
    if _CTRL_OR_WS_RE.search(cleaned):
        return None
    try:
        parsed = urlparse(cleaned)
        _ = parsed.port
    except ValueError:
        return None
    scheme = (parsed.scheme or "").lower()
    hostname = (parsed.hostname or "").lower()
    if (
        scheme not in ("http", "https")
        or not parsed.netloc
        or not hostname
        or (scheme == "http" and hostname not in _LOOPBACK_HOSTS)
        or parsed.username is not None
        or parsed.password is not None
        or parsed.params
        or parsed.query
        or parsed.fragment
    ):
        return None

    norm_path = parsed.path.rstrip("/")
    if norm_path.lower().endswith("/chat/completions"):
        norm_path = norm_path[: -len("/chat/completions")].rstrip("/")
    if not norm_path:
        norm_path = "/v1"
    return urlunparse((scheme, parsed.netloc, norm_path, "", "", ""))


def _extract_openai_message_text(payload: object) -> str:
    """Extract assistant text content safely from an OpenAI chat.completions payload."""
    if not isinstance(payload, dict):
        raise AiInvalidResponseError()
    choices = payload.get("choices")
    if not isinstance(choices, list) or not choices:
        raise AiInvalidResponseError()
    first = choices[0]
    if not isinstance(first, dict):
        raise AiInvalidResponseError()
    message = first.get("message")
    if not isinstance(message, dict):
        raise AiInvalidResponseError()
    content = message.get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, dict) and item.get("type") == "text":
                text_val = item.get("text")
                if isinstance(text_val, str):
                    parts.append(text_val)
        return "".join(parts)
    raise AiInvalidResponseError()


@dataclass(frozen=True)
class ProviderUsageTelemetry:
    """Observed upstream token telemetry (never estimated from max_output_tokens or char length)."""

    usage_status: Literal["REPORTED", "UNKNOWN"] = "UNKNOWN"
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None
    reasoning_tokens: int | None = None


def _is_nonneg_int(val: object) -> bool:
    return isinstance(val, int) and not isinstance(val, bool) and val >= 0


def _extract_openai_usage(payload: object) -> ProviderUsageTelemetry:
    """Extract real token usage from OpenAI-compatible payload; return UNKNOWN if missing."""
    if not isinstance(payload, dict):
        return ProviderUsageTelemetry(usage_status="UNKNOWN")
    usage = payload.get("usage")
    if not isinstance(usage, dict):
        return ProviderUsageTelemetry(usage_status="UNKNOWN")
    in_tok = usage.get("prompt_tokens")
    out_tok = usage.get("completion_tokens")
    if not (_is_nonneg_int(in_tok) and _is_nonneg_int(out_tok)):
        return ProviderUsageTelemetry(usage_status="UNKNOWN")
    assert isinstance(in_tok, int) and isinstance(out_tok, int)
    raw_tot = usage.get("total_tokens")
    tot_tok = raw_tot if _is_nonneg_int(raw_tot) and isinstance(raw_tot, int) else (in_tok + out_tok)
    details = usage.get("completion_tokens_details")
    reas_tok: int | None = None
    if isinstance(details, dict):
        r_val = details.get("reasoning_tokens")
        if _is_nonneg_int(r_val) and isinstance(r_val, int):
            reas_tok = r_val
    return ProviderUsageTelemetry(
        usage_status="REPORTED",
        input_tokens=in_tok,
        output_tokens=out_tok,
        total_tokens=tot_tok,
        reasoning_tokens=reas_tok,
    )


def _extract_sdk_usage(response: object) -> ProviderUsageTelemetry:
    """Extract real token usage from google-genai SDK response; return UNKNOWN if missing."""
    meta = getattr(response, "usage_metadata", None)
    if meta is None:
        return ProviderUsageTelemetry(usage_status="UNKNOWN")
    in_tok = getattr(meta, "prompt_token_count", None)
    out_tok = getattr(meta, "candidates_token_count", None)
    if not (_is_nonneg_int(in_tok) and _is_nonneg_int(out_tok)):
        return ProviderUsageTelemetry(usage_status="UNKNOWN")
    assert isinstance(in_tok, int) and isinstance(out_tok, int)
    raw_tot = getattr(meta, "total_token_count", None)
    tot_tok = raw_tot if _is_nonneg_int(raw_tot) and isinstance(raw_tot, int) else (in_tok + out_tok)
    return ProviderUsageTelemetry(
        usage_status="REPORTED",
        input_tokens=in_tok,
        output_tokens=out_tok,
        total_tokens=tot_tok,
        reasoning_tokens=None,
    )


def read_provider_usage_telemetry(provider: object) -> ProviderUsageTelemetry:
    """Read last observed token telemetry from an AiProvider if supported, else UNKNOWN."""
    getter = getattr(provider, "get_last_usage_telemetry", None)
    if callable(getter):
        res = getter()
        if isinstance(res, ProviderUsageTelemetry):
            return res
    return ProviderUsageTelemetry(usage_status="UNKNOWN")


def _stream_delta_text(chunk: object) -> str:
    """Text carried by one OpenAI-compatible stream chunk; empty for role, usage and closing chunks."""
    if not isinstance(chunk, dict):
        return ""
    choices = chunk.get("choices")
    first = choices[0] if isinstance(choices, list) and choices else None
    delta = first.get("delta") if isinstance(first, dict) else None
    content = delta.get("content") if isinstance(delta, dict) else None
    return content if isinstance(content, str) else ""


def _is_timeout_exception(exc: Exception) -> bool:
    if isinstance(exc, (TimeoutError, httpx.TimeoutException)):
        return True
    status_code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    if status_code in (408, 504):
        return True
    return "timeout" in type(exc).__name__.lower()


class GeminiProvider:
    """Google Gemini provider adapter (configured strictly via Backend environment variables)."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        generation_enabled: bool | None = None,
        timeout_seconds: float | None = None,
        max_output_tokens: int | None = None,
        *,
        base_url: str | None = None,
        http_transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._api_key = _strip_optional_quotes(
            api_key if api_key is not None else os.getenv("GEMINI_API_KEY", "")
        )
        self._model = _strip_optional_quotes(
            model if model is not None else os.getenv("GEMINI_MODEL", "")
        )
        raw_base_url = (
            base_url if base_url is not None else os.getenv("GEMINI_BASE_URL", "")
        )
        normalized_base_url = _normalize_gateway_base_url(raw_base_url)
        self._base_url_invalid = normalized_base_url is None
        self._base_url = normalized_base_url or ""
        self._generation_enabled = (
            bool(generation_enabled)
            if generation_enabled is not None
            else parse_bool_flag(os.getenv("GEMINI_GENERATION_ENABLED"))
        )
        self._timeout_seconds = (
            timeout_seconds
            if timeout_seconds is not None
            else (
                DEFAULT_GATEWAY_TIMEOUT_SECONDS
                if self._base_url
                else DEFAULT_GEMINI_TIMEOUT_SECONDS
            )
        )
        self._max_output_tokens = (
            max_output_tokens
            if max_output_tokens is not None
            else (
                DEFAULT_GATEWAY_MAX_OUTPUT_TOKENS
                if self._base_url
                else DEFAULT_MAX_OUTPUT_TOKENS
            )
        )
        self._http_transport = http_transport
        self._usage_local = threading.local()

    @property
    def timeout_seconds_int(self) -> int:
        return max(1, int(round(self._timeout_seconds)))

    @property
    def max_output_tokens_int(self) -> int:
        return max(1, int(self._max_output_tokens))

    def get_last_usage_telemetry(self) -> ProviderUsageTelemetry:
        obs = getattr(self._usage_local, "last_usage", None)
        if isinstance(obs, ProviderUsageTelemetry):
            return obs
        return ProviderUsageTelemetry(usage_status="UNKNOWN")

    @classmethod
    def from_settings(cls, settings: Settings) -> GeminiProvider:
        """Build provider from resolved Backend Settings without exposing secrets."""
        return cls(
            api_key=settings.gemini_api_key,
            model=settings.gemini_model,
            generation_enabled=settings.gemini_generation_enabled,
            base_url=settings.gemini_base_url,
        )

    @property
    def provider_name(self) -> str:
        return "google_gemini"

    @property
    def model_name(self) -> str:
        return self._model or "UNCONFIGURED"

    @property
    def uses_gateway(self) -> bool:
        return bool(self._base_url)

    @property
    def sdk_installed(self) -> bool:
        if self._base_url_invalid or self._base_url:
            # OpenAI-compatible local/remote gateway calls rely directly on core httpx.
            return not self._base_url_invalid
        try:
            return importlib.util.find_spec("google.genai") is not None
        except ModuleNotFoundError:
            return False

    @property
    def _requires_gateway_url_for_key(self) -> bool:
        """Prevent sending synthetic OpenAI-gateway keys directly to Google SDK when GEMINI_BASE_URL is omitted."""
        return (
            bool(self._api_key)
            and not self._base_url
            and not self._base_url_invalid
            and not self._api_key.startswith("AIza")
        )

    @property
    def is_configured(self) -> bool:
        return (
            not self._base_url_invalid
            and not self._requires_gateway_url_for_key
            and bool(self._api_key)
            and bool(self._model)
        )

    @property
    def generation_enabled(self) -> bool:
        return self._generation_enabled

    def get_status(self) -> AiProviderStatus:
        """Inspect local readiness flags only (never pings upstream over network)."""
        has_model = bool(self._model)
        configured = self.is_configured
        sdk_ok = self.sdk_installed
        gen_enabled = self._generation_enabled
        can_generate = configured and sdk_ok and gen_enabled

        status_code: AiProviderStatusCode
        if not configured:
            status_code = "NOT_CONFIGURED"
            if self._base_url_invalid:
                message = (
                    "Địa chỉ GEMINI_BASE_URL ở Backend không hợp lệ hoặc không an toàn "
                    "(chỉ chấp nhận HTTPS hoặc địa chỉ cổng kết nối nội bộ hợp lệ). "
                    "Các chức năng phân tích kinh doanh vẫn hoạt động bình thường."
                )
            elif self._requires_gateway_url_for_key:
                message = (
                    "Khóa xác thực hiện tại không thuộc định dạng khóa Google Gemini trực tiếp nên cần cấu hình "
                    "GEMINI_BASE_URL cho cổng kết nối tương thích OpenAI ở Backend."
                )
            else:
                message = (
                    "Tính năng Gemini AI chưa được cấu hình (cần GEMINI_API_KEY và GEMINI_MODEL ở Backend). "
                    "Các chức năng phân tích kinh doanh vẫn hoạt động bình thường."
                )
        elif not sdk_ok:
            status_code = "SDK_MISSING"
            message = (
                "Đã cấu hình khóa và model Gemini ở Backend, nhưng chưa cài đặt gói SDK tùy chọn "
                "(google-genai). Hệ thống chưa thể gọi Gemini."
            )
        elif not gen_enabled:
            status_code = "DISABLED"
            message = (
                "Đã cấu hình Gemini và SDK sẵn sàng, nhưng tính năng sinh diễn giải đang tắt "
                "bởi công tắc an toàn (GEMINI_GENERATION_ENABLED=false)."
            )
        else:
            status_code = "READY_WITH_API_KEY"
            message = (
                "Google Gemini AI đã sẵn sàng ở Backend để diễn giải các chỉ số phân tích tổng hợp "
                "(có giới hạn nội dung và hạn mức cục bộ)."
            )

        return AiProviderStatus(
            provider=self.provider_name,
            configured=configured,
            sdk_installed=sdk_ok,
            model_configured=has_model,
            generation_enabled=gen_enabled,
            can_generate=can_generate,
            status=status_code,
            message=message,
        )

    def _timeout_error(self) -> AiProviderTimeoutError:
        return AiProviderTimeoutError(
            f"Yêu cầu tới Google Gemini vượt quá thời gian chờ cho phép ({int(self._timeout_seconds)} giây)."
        )

    def _require_ready(self) -> None:
        if not self.is_configured:
            raise AiProviderNotConfiguredError()
        if not self.sdk_installed:
            raise AiSdkMissingError()
        if not self._generation_enabled:
            raise AiGenerationDisabledError()

    def stream_insight(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        max_output_tokens: int | None = None,
    ) -> Iterator[str]:
        """Yield the answer piece by piece as the model writes it; closing the iterator stops the call."""
        self._require_ready()
        self._usage_local.last_usage = ProviderUsageTelemetry(usage_status="UNKNOWN")
        budget = max_output_tokens if max_output_tokens and max_output_tokens > 0 else self._max_output_tokens
        pieces = (
            self._stream_via_gateway(system_prompt, user_prompt, budget)
            if self._base_url
            else self._stream_via_sdk(system_prompt, user_prompt, budget)
        )
        deadline = time.monotonic() + STREAM_TOTAL_SECONDS
        received = False
        try:
            for piece in pieces:
                if time.monotonic() > deadline:
                    raise self._timeout_error()
                if piece:
                    received = True
                    yield piece
        except AppServiceError:
            raise
        except Exception as exc:
            raise (
                self._timeout_error() if _is_timeout_exception(exc) else AiProviderError()
            ) from None
        if not received:
            raise AiInvalidResponseError()

    def _stream_via_gateway(self, system_prompt: str, user_prompt: str, budget: int) -> Iterator[str]:
        with httpx.Client(
            timeout=self._timeout_seconds,
            follow_redirects=False,
            trust_env=not _is_loopback_gateway(self._base_url),
            transport=self._http_transport,
        ) as client, client.stream(
            "POST",
            f"{self._base_url}/chat/completions",
            headers={
                "Authorization": f"Bearer {self._api_key}",
                "Content-Type": "application/json",
                "Accept": "text/event-stream",
            },
            json={
                "model": self._model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": 0.2,
                "max_tokens": budget,
                "stream": True,
                "stream_options": {"include_usage": True},
            },
        ) as response:
            if response.status_code in (408, 504):
                raise self._timeout_error()
            if response.status_code >= 400:
                raise AiProviderError()
            for line in response.iter_lines():
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    return
                try:
                    chunk = json.loads(data)
                except ValueError:
                    continue
                if isinstance(chunk, dict) and chunk.get("error"):
                    raise AiProviderError()
                usage = _extract_openai_usage(chunk)
                if usage.usage_status == "REPORTED":
                    self._usage_local.last_usage = usage
                yield _stream_delta_text(chunk)

    def _stream_via_sdk(self, system_prompt: str, user_prompt: str, budget: int) -> Iterator[str]:
        try:
            from google import genai
            from google.genai import types
        except ModuleNotFoundError:
            raise AiSdkMissingError() from None
        http_options = types.HttpOptions(
            timeout=int(self._timeout_seconds * 1000),
            retry_options=types.HttpRetryOptions(attempts=1),
        )
        client = genai.Client(api_key=self._api_key, http_options=http_options)
        try:
            for chunk in client.models.generate_content_stream(
                model=self._model,
                contents=user_prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system_prompt,
                    temperature=0.2,
                    max_output_tokens=budget,
                    http_options=http_options,
                ),
            ):
                usage = _extract_sdk_usage(chunk)
                if usage.usage_status == "REPORTED":
                    self._usage_local.last_usage = usage
                text = getattr(chunk, "text", None)
                yield text if isinstance(text, str) else ""
        finally:
            close = getattr(client, "close", None)
            if callable(close):
                close()

    def generate_insight(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        max_output_tokens: int | None = None,
    ) -> str:
        """Enforce kill switch, timeout, no-retry, output budget, and full error boundary."""
        self._require_ready()
        self._usage_local.last_usage = ProviderUsageTelemetry(usage_status="UNKNOWN")

        effective_max_tokens = (
            max_output_tokens
            if max_output_tokens is not None and max_output_tokens > 0
            else self._max_output_tokens
        )

        if self._base_url:
            return self._generate_via_gateway(
                system_prompt,
                user_prompt,
                max_output_tokens=effective_max_tokens,
            )

        try:
            from google import genai
            from google.genai import types
        except ModuleNotFoundError:
            raise AiSdkMissingError() from None
        except Exception:
            raise AiProviderError() from None

        client: object | None = None
        primary_error: AppServiceError | None = None
        answer_text: str | None = None

        try:
            http_options = types.HttpOptions(
                timeout=int(self._timeout_seconds * 1000),
                retry_options=types.HttpRetryOptions(attempts=1),
            )
            config = types.GenerateContentConfig(
                system_instruction=system_prompt,
                temperature=0.2,
                max_output_tokens=effective_max_tokens,
                http_options=http_options,
            )
            client = genai.Client(api_key=self._api_key, http_options=http_options)
            response = client.models.generate_content(  # type: ignore[attr-defined]
                model=self._model,
                contents=user_prompt,
                config=config,
            )
        except AppServiceError as exc:
            primary_error = exc
        except Exception as exc:
            primary_error = (
                self._timeout_error()
                if _is_timeout_exception(exc)
                else AiProviderError()
            )
        else:
            try:
                raw_text = getattr(response, "text", None)
                answer_text = validate_provider_answer(
                    raw_text if isinstance(raw_text, str) else ""
                )
                self._usage_local.last_usage = _extract_sdk_usage(response)
            except AppServiceError as exc:
                primary_error = exc
            except Exception as exc:
                primary_error = (
                    self._timeout_error()
                    if _is_timeout_exception(exc)
                    else AiInvalidResponseError()
                )
        finally:
            if client is not None:
                close_fn = getattr(client, "close", None)
                if callable(close_fn):
                    try:
                        close_fn()
                    except Exception:
                        if primary_error is None:
                            primary_error = AiProviderError()

        if primary_error is not None:
            raise primary_error from None
        assert answer_text is not None
        return answer_text

    def _generate_via_gateway(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        max_output_tokens: int | None = None,
    ) -> str:
        client: httpx.Client | None = None
        primary_error: AppServiceError | None = None
        answer_text: str | None = None
        token_budget = (
            max_output_tokens
            if max_output_tokens is not None and max_output_tokens > 0
            else self._max_output_tokens
        )

        try:
            client = httpx.Client(
                timeout=self._timeout_seconds,
                follow_redirects=False,
                trust_env=not _is_loopback_gateway(self._base_url),
                transport=self._http_transport,
            )
            response = client.post(
                f"{self._base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {self._api_key}",
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                },
                json={
                    "model": self._model,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    "temperature": 0.2,
                    "max_tokens": token_budget,
                    "stream": False,
                },
            )
        except AppServiceError as exc:
            primary_error = exc
        except Exception as exc:
            primary_error = (
                self._timeout_error()
                if _is_timeout_exception(exc)
                else AiProviderError()
            )
        else:
            if response.status_code in (408, 504):
                primary_error = self._timeout_error()
            elif response.status_code >= 400:
                primary_error = AiProviderError()
            else:
                try:
                    payload = response.json()
                    raw_text = _extract_openai_message_text(payload)
                    answer_text = validate_provider_answer(raw_text)
                    self._usage_local.last_usage = _extract_openai_usage(payload)
                except AppServiceError as exc:
                    primary_error = exc
                except Exception as exc:
                    primary_error = (
                        self._timeout_error()
                        if _is_timeout_exception(exc)
                        else AiInvalidResponseError()
                    )
        finally:
            if client is not None:
                try:
                    client.close()
                except Exception:
                    if primary_error is None:
                        primary_error = AiProviderError()

        if primary_error is not None:
            raise primary_error from None
        assert answer_text is not None
        return answer_text
