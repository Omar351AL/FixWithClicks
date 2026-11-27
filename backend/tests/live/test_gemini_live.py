"""Opt-in smoke test against the real Gemini API.

Skipped unless both variables are set (never in CI by default):

* ``FWC_LIVE_GEMINI_API_KEY`` - your own key (never commit it)
* ``FWC_LIVE_GEMINI_MODEL``   - a model id available to that key (see model discovery)

It makes one metadata call and one small tool-calling request (a few hundred tokens).
"""

from __future__ import annotations

import os

import pytest

from app.ai.providers.base import GenerationRequest, Message, MessageRole
from app.ai.providers.gemini import GeminiProvider
from app.ai.tools.registry import get_tool_registry
from fwc_instruments import MeasurementFunction

KEY = os.environ.get("FWC_LIVE_GEMINI_API_KEY")
MODEL = os.environ.get("FWC_LIVE_GEMINI_MODEL")

pytestmark = [
    pytest.mark.live_gemini,
    pytest.mark.skipif(not (KEY and MODEL), reason="live Gemini credentials not provided"),
]


async def test_live_connection_and_tool_call() -> None:
    assert KEY and MODEL
    provider = GeminiProvider(KEY, timeout_seconds=60)
    try:
        result = await provider.test_connection(MODEL)
        assert result.ok, result.message
        specs = get_tool_registry().specs_for(frozenset(MeasurementFunction))
        response = await provider.generate(
            GenerationRequest(
                model=MODEL,
                system_prompt="You are testing tool calling. Call request_technician_action to "
                "ask the technician to connect power. Do not answer in text.",
                messages=[Message(MessageRole.USER, text="Start the test.")],
                tools=specs,
                max_output_tokens=1024,
                temperature=0.0,
            )
        )
        assert response.tool_calls, response.text
        assert response.tool_calls[0].name in {s.name for s in specs}
    finally:
        await provider.aclose()
