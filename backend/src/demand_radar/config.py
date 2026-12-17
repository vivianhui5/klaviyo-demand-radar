"""Runtime settings, read from environment variables (or a local .env file).

Secrets are typed as ``SecretStr`` so they never appear in logs or reprs.
"""

from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="DEMAND_RADAR_",
        extra="ignore",
    )

    # Private API key for a single Klaviyo account (local development and the demo account).
    # The OAuth flow replaces this for connected accounts.
    klaviyo_api_key: SecretStr | None = None
    klaviyo_base_url: str = "https://a.klaviyo.com/api"
    # Klaviyo versions its API by date; pin it so responses don't change underneath us.
    klaviyo_revision: str = "2025-07-15"
    klaviyo_max_retries: int = 4
    klaviyo_timeout_seconds: float = 30.0


@lru_cache
def get_settings() -> Settings:
    return Settings()
