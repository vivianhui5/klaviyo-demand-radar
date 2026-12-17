"""Print a new token encryption key: ``uv run python -m demand_radar.oauth.keygen``."""

from demand_radar.oauth.store import TokenStore

if __name__ == "__main__":
    print(TokenStore.generate_key())
