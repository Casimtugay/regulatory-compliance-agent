"""Swappable LLM adapter supporting Gemini 2.5 Flash, Anthropic Claude, and Mock mode."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

from app.config import Settings


@dataclass
class SimpleResponse:
    """Minimal response object matching LangChain AIMessage.content."""

    content: str


class MockChatModel:
    """Deterministic zero-cost LLM stub for offline unit tests and CI."""

    model_name: str = "mock-compliance-llm"

    def invoke(self, messages: Any) -> SimpleResponse:
        text = str(messages)
        if "plan" in text.lower() and "json" in text.lower():
            return SimpleResponse(
                content=(
                    '{"queries": ["2014/35/EU", "2014/30/EU", "2011/65/EU"], '
                    '"focus": "EU low-voltage industrial electrical equipment compliance"}'
                )
            )
        if "critique" in text.lower() or "evaluate" in text.lower():
            return SimpleResponse(
                content='{"passed": true, "notes": "Evidence and citations verified."}'
            )
        return SimpleResponse(
            content="Compliance analysis synthesized strictly from verified official sources."
        )


def get_llm(settings: Settings) -> Any:
    """Instantiate configured LLM provider with automatic safe fallback to Mock."""
    provider = settings.llm_provider.lower()

    if provider == "gemini" and settings.gemini_api_key and not settings.gemini_api_key.startswith("your-"):
        from langchain_google_genai import ChatGoogleGenerativeAI

        return ChatGoogleGenerativeAI(
            model=settings.gemini_model,
            google_api_key=settings.gemini_api_key,
            temperature=0.0,
            max_retries=2,
        )

    if provider == "anthropic" and settings.anthropic_api_key:
        from langchain_anthropic import ChatAnthropic

        return ChatAnthropic(
            model=settings.anthropic_model,
            api_key=settings.anthropic_api_key,
            temperature=0.0,
            max_retries=2,
        )

    return MockChatModel()


def invoke_with_backoff(llm: Any, messages: Any, max_attempts: int = 3) -> str:
    """Invoke LLM with bounded exponential backoff for 429/transient errors."""
    last_error: Exception | None = None
    for attempt in range(max_attempts):
        try:
            response = llm.invoke(messages)
            content = getattr(response, "content", str(response))
            if isinstance(content, list):
                return "\n".join(str(part) for part in content)
            return str(content)
        except Exception as exc:  # noqa: BLE001
            last_error = exc
            if attempt < max_attempts - 1:
                time.sleep(min(2**attempt, 4))
    raise RuntimeError(f"LLM invocation failed after {max_attempts} attempts: {last_error}")
