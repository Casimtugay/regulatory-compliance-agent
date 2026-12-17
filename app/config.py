"""Application configuration and secret redaction helpers."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


REPO_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(REPO_ROOT / ".env", override=False)


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables or .env."""

    model_config = SettingsConfigDict(
        env_file=str(REPO_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    llm_provider: Literal["gemini", "anthropic", "mock"] = Field(default="mock")
    gemini_api_key: str = Field(default="")
    gemini_model: str = Field(default="gemini-2.5-flash")
    anthropic_api_key: str = Field(default="")
    anthropic_model: str = Field(default="claude-3-5-sonnet-latest")

    langchain_tracing_v2: bool = Field(default=False)
    langchain_api_key: str = Field(default="")
    langsmith_api_key: str = Field(default="")
    langchain_project: str = Field(default="regulatory-compliance-agent")

    default_mode: Literal["live", "offline", "mock"] = Field(default="offline")
    max_turns: int = Field(default=3, ge=1, le=10)
    max_retries: int = Field(default=2, ge=0, le=5)
    max_external_requests: int = Field(default=20, ge=1, le=100)
    http_timeout_s: int = Field(default=20, ge=1, le=60)
    enable_reflection: bool = Field(default=True)

    fixtures_dir: Path = Field(default=REPO_ROOT / "fixtures")
    cache_dir: Path = Field(default=REPO_ROOT / ".cache" / "eurlex")
    outputs_dir: Path = Field(default=REPO_ROOT / "outputs")

    def secret_values(self) -> list[str]:
        """Return non-empty secret strings for redaction."""
        candidates = [
            self.gemini_api_key,
            self.anthropic_api_key,
            self.langchain_api_key,
            self.langsmith_api_key,
        ]
        return [s for s in candidates if s and len(s) >= 6]

    def redact_secrets(self, text: str) -> str:
        """Mask configured API keys in logs, errors, or serialized outputs."""
        redacted = text
        for secret in self.secret_values():
            redacted = redacted.replace(secret, "[REDACTED]")
        return redacted


def get_settings() -> Settings:
    """Return a fresh Settings instance."""
    return Settings()
