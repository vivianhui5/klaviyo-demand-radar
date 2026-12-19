"""Runtime settings, read from environment variables (or a local .env file).

Secrets are typed as ``SecretStr`` so they never appear in logs or reprs.
"""

from functools import lru_cache
from typing import Literal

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

    # OAuth app credentials (Klaviyo > Manage apps). All three must be set to enable "Connect".
    klaviyo_client_id: str | None = None
    klaviyo_client_secret: SecretStr | None = None
    # Fernet key that encrypts stored tokens. Generate one with:
    #   uv run python -m demand_radar.oauth.keygen
    token_encryption_key: SecretStr | None = None
    # Through the frontend's origin (the dev server proxies /oauth), so the workspace
    # cookie the callback sets belongs to the site the app runs on.
    oauth_redirect_uri: str = "http://localhost:3000/oauth/callback"
    token_db_path: str = "tokens.sqlite"
    # Signs the cookie that ties a visitor to their workspace. Defaults to one derived
    # from token_encryption_key, so a deploy needs no extra secret.
    session_secret: SecretStr | None = None
    # Connected accounts kept loaded in memory at once (the demo store is always kept).
    max_loaded_accounts: int = 3
    # How long a request waits for a store that is still loading before answering 503
    # "store_loading" (the frontend retries). Below hosting proxies' request timeouts.
    store_wait_seconds: float = 20.0
    # Where the browser lands after connecting. Fixed here, never taken from the request.
    frontend_url: str = "http://localhost:3000"

    # Where store data comes from: a simulated demo store, or the Klaviyo account above.
    data_source: Literal["demo", "klaviyo"] = "demo"
    demo_seed: int = 7
    history_days: int = 180
    # Ingested Klaviyo events are kept here so a restart fetches only new days.
    # Holds profile ids, so it lives under the git-ignored .cache/. Empty disables it.
    event_cache_dir: str = ".cache/events"
    # Audit log of action runs. *.sqlite is git-ignored.
    audit_db_path: str = "audit.sqlite"
    # Browser origins allowed to call the API (the local frontend).
    cors_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]

    # Hosted demo: visitors must enter this code before the API answers. Unset locally.
    access_code: SecretStr | None = None
    # Built frontend to serve from the API (the Docker image sets it). Unset in development,
    # where Vite serves the frontend.
    static_dir: str | None = None

    @property
    def oauth_configured(self) -> bool:
        return bool(
            self.klaviyo_client_id and self.klaviyo_client_secret and self.token_encryption_key
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
