from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Env(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"
    base_url: str = "http://127.0.0.1:8000"
    base_path: str = ""
    # Passkeys belong to this domain. Set it to a parent domain to keep them after a move to a subdomain.
    passkey_domain: str = ""
    app_secret_key: str
    app_encryption_key: str
    database_url: str
    media_root: Path = Path("data")

    @property
    def secure(self) -> bool:
        return self.base_url.startswith("https://")

    @property
    def public_url(self) -> str:
        return self.base_url.rstrip("/") + self.base_path


@lru_cache
def env() -> Env:
    return Env()  # type: ignore[call-arg]  # values come from the environment
