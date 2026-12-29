"""Server-sent events for one assistant turn: status, delta, then done (or error)."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
import json
import logging
from typing import Any

from app.ai.conversational_schemas import AssistantChatTurnRequest
from app.ai.conversational_service import LiveTurn, execute_assistant_chat_turn
from app.ai.providers.base import AiProvider
from app.ai.rate_limiter import LocalAiRateLimiter
from app.core.config import Settings
from app.core.errors import AppServiceError
from app.modules.auth.schemas import AuthUserPublic

logger = logging.getLogger(__name__)

# Looking up the figures can take a few seconds; a comment line keeps proxies from closing a quiet connection
KEEP_ALIVE_SECONDS = 10.0


def _event(name: str, data: dict[str, Any]) -> str:
    return f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


async def stream_assistant_turn(
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    provider: AiProvider,
    rate_limiter: LocalAiRateLimiter,
    payload: AssistantChatTurnRequest,
) -> AsyncIterator[str]:
    loop = asyncio.get_running_loop()
    events: asyncio.Queue[str | None] = asyncio.Queue()

    def put(item: str | None) -> None:
        try:
            loop.call_soon_threadsafe(events.put_nowait, item)
        except RuntimeError:
            pass  # the server is shutting down and nobody is reading any more

    live = LiveTurn(emit=lambda name, data: put(_event(name, data)))

    def answer() -> None:
        try:
            execute_assistant_chat_turn(
                settings=settings,
                current_user=current_user,
                provider=provider,
                rate_limiter=rate_limiter,
                payload=payload,
                live=live,
            )
        except AppServiceError as exc:
            put(_event("error", {"error_code": exc.error_code, "message": exc.message}))
        except Exception:
            logger.exception("assistant stream failed")
            put(
                _event(
                    "error",
                    {
                        "error_code": "ASSISTANT_STREAM_FAILED",
                        "message": "Trợ lý chưa trả lời được câu hỏi này. Bạn thử gửi lại sau ít phút.",
                    },
                )
            )
        finally:
            put(None)

    worker = loop.run_in_executor(None, answer)
    try:
        while True:
            try:
                item = await asyncio.wait_for(events.get(), timeout=KEEP_ALIVE_SECONDS)
            except asyncio.TimeoutError:
                yield ": dang xu ly\n\n"
                continue
            if item is None:
                break
            yield item
        await worker
    finally:
        # The reader left or pressed stop: the model call ends at its next piece
        live.stopped.set()
