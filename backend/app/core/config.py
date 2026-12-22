from functools import lru_cache

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEV_FALLBACK_JWT_SECRET = "dev-only-teamsource-hse-insecure-secret-change-in-production"


class Settings(BaseSettings):
    database_url: str
    environment: str = "development"
    jwt_secret_key: str = _DEV_FALLBACK_JWT_SECRET
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 60
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    # DEVELOPMENT ONLY: Opt-in flag to allow X-Organisation-Id / X-User-Id
    # fallback headers when no Bearer token is provided. Must remain False in production.
    allow_dev_headers: bool = False

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @model_validator(mode="after")
    def validate_production_secrets(self) -> "Settings":
        if self.environment.lower() == "production":
            if (
                not self.jwt_secret_key
                or self.jwt_secret_key == _DEV_FALLBACK_JWT_SECRET
                or len(self.jwt_secret_key) < 32
            ):
                raise ValueError(
                    "JWT_SECRET_KEY must be set to a strong random secret (>=32 chars) in production."
                )
            if self.allow_dev_headers:
                raise ValueError(
                    "ALLOW_DEV_HEADERS cannot be enabled in production."
                )
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [
            origin.strip()
            for origin in self.cors_origins.split(",")
            if origin.strip()
        ]


@lru_cache
def get_settings() -> Settings:
    return Settings()
