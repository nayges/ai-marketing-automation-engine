"""Application settings (environment variables / .env). Defaults are for the local demo only."""
from decimal import Decimal
from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "AI Marketing Automation Engine"
    # demo: open access on localhost, actor names typed in the UI, synthetic data, demo endpoints enabled.
    # production: every /api route except health/meta needs an API key; the key determines the actor and role.
    app_mode: Literal["demo", "production"] = "demo"
    database_url: str = "postgresql+psycopg://marketing:marketing_local_dev@localhost:5433/marketing"

    # Production identities: comma-separated "name:role:key" triples, role in {viewer, marketer, approver, admin}.
    api_keys: SecretStr | None = None
    webhook_secret: SecretStr | None = None  # for the n8n metrics-import webhook (X-Webhook-Secret)

    # Draft generation. "template" = deterministic mock generator (default, no network, labelled as such).
    # "openai" = optional OpenAI-compatible chat-completions endpoint; output is schema-checked and brand-checked like any draft.
    generator: Literal["template", "openai"] = "template"
    llm_base_url: str = "https://api.openai.com/v1"
    llm_api_key: SecretStr | None = None
    llm_model: str = "gpt-4o-mini"
    llm_timeout_seconds: float = Field(default=20.0, gt=0, le=120)
    llm_max_attempts: int = Field(default=2, ge=1, le=5)

    # Brand / UTM policy
    allowed_link_domains: str = "northwind-flow.example,www.northwind-flow.example"
    approval_lead_days: int = Field(default=2, ge=0, le=60)  # an asset must be approved this many days before its slot

    # Analytics
    confidence_level: float = Field(default=0.95, gt=0.5, lt=1.0)
    min_sample_per_variant: int = Field(default=1000, ge=1)  # impressions (CTR) or clicks (conversion) per variant

    # Capacity estimate (docs/METRICS.md). Estimates, not cash savings.
    manual_minutes_per_draft: float = Field(default=45.0, ge=0)
    review_minutes_per_draft: float = Field(default=10.0, ge=0)
    hourly_cost: float = Field(default=55.0, ge=0)

    sample_data_dir: str = ""
    max_upload_bytes: int = Field(default=5_000_000, ge=1024)
    cors_origins: str = "http://localhost:5230,http://127.0.0.1:5230"
    rate_limit_per_minute: int = Field(default=600, ge=1)

    @model_validator(mode="after")
    def _check(self):
        if self.app_mode == "production" and not (self.api_keys and self.api_keys.get_secret_value().strip()):
            raise ValueError("API_KEYS must be set in production mode")
        if self.generator == "openai" and not (self.llm_api_key and self.llm_api_key.get_secret_value().strip()):
            raise ValueError("LLM_API_KEY must be set when GENERATOR=openai")
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def link_domains(self) -> set[str]:
        return {d.strip().lower() for d in self.allowed_link_domains.split(",") if d.strip()}


@lru_cache
def get_settings() -> Settings:
    return Settings()


ZERO = Decimal("0")
