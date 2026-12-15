from __future__ import annotations

import math

import pytest

from ai.parser import AIResponseParser
from config.settings import Settings


@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf])
def test_settings_reject_non_finite_ai_temperature(value) -> None:
    with pytest.raises(ValueError, match="AI_TEMPERATURE"):
        Settings(ai_temperature=value)


@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf])
def test_ai_parser_rejects_non_finite_confidence(value) -> None:
    response = AIResponseParser().parse(
        '{"direction":"bullish","confidence":null}',
        provider="test",
        model="test",
    )
    assert response.confidence == 0.0

    assert AIResponseParser._normalize_confidence(value) == 0.0


def test_openai_provider_requires_bounded_positive_timeout():
    from ai.providers.openai_provider import OpenAIProvider

    provider = OpenAIProvider(
        api_key="test-key",
        model="test-model",
        timeout_seconds=12,
    )
    assert provider.timeout_seconds == 12

    with pytest.raises(ValueError, match="timeout_seconds"):
        OpenAIProvider(api_key="test-key", model="test-model", timeout_seconds=0)


def test_ai_prompt_builder_includes_requested_response_language():
    from ai.context import AIContextBuilder
    from ai.prompt_builder import AIPromptBuilder

    context = AIContextBuilder().build(
        symbol="EURUSD",
        timeframe="M15",
        market_regime="TRENDING",
        market_trend="bullish",
        volatility="normal",
        confluence_direction="BUY",
        confluence_confidence=0.7,
        confluence_agreement=0.8,
        bullish_score=0.8,
        bearish_score=0.1,
        neutral_score=0.1,
        risk_reward_ratio=2.0,
        metadata={"response_language": "Persian"},
    )

    prompt = AIPromptBuilder().build(context)
    assert "Respond in Persian." in prompt
