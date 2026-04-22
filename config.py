from functools import lru_cache
from urllib.parse import urlparse

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    target_domain: str = Field(default="", alias="target_domain")
    port: int = Field(default=8000, alias="port")
    timeout: float = Field(default=30.0, alias="timeout")
    log_traffic: bool = Field(default=True, alias="log_traffic")

    @field_validator("target_domain")
    @classmethod
    def validate_target_domain(cls, value: str) -> str:
        domain = value.strip()
        if not domain:
            raise ValueError("target_domain cannot be empty")

        if "://" not in domain:
            domain = f"https://{domain}"

        parsed = urlparse(domain)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError(
                "target_domain must be a valid domain or URL, e.g. https://example.com"
            )

        return domain.rstrip("/")


@lru_cache
def get_settings() -> Settings:
    return Settings()
