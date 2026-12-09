"""Runtime configuration. All values come from environment variables (see .env.example)."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

API_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = API_ROOT.parents[1]


DEV_SIGNING_KEY = "veridrift-dev-scenario-key-NOT-SECRET"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(REPO_ROOT / ".env", API_ROOT / ".env"), extra="ignore")

    app_env: str = Field(default="local", description="local | test | production")
    database_url: str = f"sqlite:///{(API_ROOT / 'var' / 'veridrift.db').as_posix()}"

    # Data locations
    official_data_dir: str = str(REPO_ROOT / "data" / "raw")
    fixture_dir: str = str(REPO_ROOT / "data" / "fixtures" / "synthetic_v1")
    outputs_dir: str = str(REPO_ROOT / "outputs")
    max_upload_bytes: int = 25 * 1024 * 1024
    max_feed_item_chars: int = 20_000

    # LLM provider: anthropic | openai_compat | none.  "mock" is only accepted when app_env == "test".
    llm_provider: str = "anthropic"
    llm_model: str = "claude-opus-5-5"
    llm_effort: str = "low"  # low | medium | high — cost control for the council
    llm_fallbacks: bool = True  # server-side refusal fallback (Anthropic)
    anthropic_api_key: str | None = None
    openai_api_key: str | None = None
    openai_base_url: str | None = None
    llm_timeout_seconds: float = 60.0
    llm_max_output_tokens: int = 1800
    llm_max_concurrency: int = 4
    # USD per million tokens (input, output) for cost tracking; leave 0 if unknown.
    llm_price_input_per_mtok: float | None = None  # None = use the known list price for the model, if any
    llm_price_output_per_mtok: float | None = None
    llm_rebuttal_round: bool = False  # optional second round; doubles analyst calls

    # Security
    require_auth: bool = False
    admin_token: str | None = None
    judge_token: str | None = None
    scenario_signing_key: str | None = None
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    mutation_rate_limit_per_minute: int = 30

    # Worker
    worker_threads: int = 2
    stale_job_seconds: int = 300

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def effective_signing_key(self) -> str | None:
        """Organiser scenario HMAC key. local/test fall back to a published dev key (flagged as insecure in /health)."""
        if self.scenario_signing_key:
            return self.scenario_signing_key
        return DEV_SIGNING_KEY if self.app_env in ("local", "development", "test") else None

    @property
    def llm_configured(self) -> bool:
        if self.llm_provider == "anthropic":
            return bool(self.anthropic_api_key)
        if self.llm_provider == "openai_compat":
            return bool(self.openai_base_url)
        if self.llm_provider == "mock":
            return self.app_env == "test"
        return False


@lru_cache
def get_settings() -> Settings:
    return Settings()
