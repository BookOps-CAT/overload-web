"""Application settings loaded from environment variables and logging config."""

from __future__ import annotations

import functools
from typing import Any

from pydantic import SecretStr, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Database and file storage settings.

    Field names map to environment variables case-insensitively, so
    `postgres_user` is read from `POSTGRES_USER`. Load them with
    `get_settings`, which reports missing values without exposing secrets.
    """

    model_config = SettingsConfigDict(extra="ignore")

    db_type: str = "postgresql+psycopg"
    postgres_user: str
    postgres_password: SecretStr
    postgres_host: str
    postgres_port: int
    postgres_db: str

    s3_bucket: str
    s3_prefix: str = "uploads"

    nsdrop_user: str
    nsdrop_password: SecretStr
    nsdrop_host: str
    nsdrop_port: int
    nsdrop_host_key: str
    nsdrop_host_key_type: str

    nypl_platform_client_key: str
    nypl_platform_secret: SecretStr
    nypl_platform_oauth: str
    nypl_platform_target: str

    bpl_solr_client_key: SecretStr
    bpl_solr_target: str

    nypl_worldcat_client_key: SecretStr
    nypl_worldcat_secret: SecretStr
    bpl_worldcat_client_key: SecretStr
    bpl_worldcat_secret: SecretStr

    google_sheet_token: SecretStr
    google_sheet_refresh_token: SecretStr
    google_sheet_client_key: SecretStr
    google_sheet_client_secret: SecretStr
    google_sheet_name: str
    google_sheet_id: str


class SettingsError(RuntimeError):
    """Raised when required settings are missing or invalid."""


@functools.cache
def get_settings() -> Settings:
    """Load the settings once and reuse them.

    Raises:
        SettingsError: naming the environment variables that are missing or
            invalid. The values themselves are left out of the message (and the
            original exception is suppressed) so secrets never reach the logs.

    """
    try:
        return Settings()
    except ValidationError as exc:
        names = sorted({str(err["loc"][0]).upper() for err in exc.errors()})
        raise SettingsError(
            f"Missing or invalid settings: {', '.join(names)}"
        ) from None


def get_log_config() -> dict[str, Any]:
    """Load logger configuration."""
    return {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {
            "basic": {
                "format": "%(app)s-%(asctime)s-%(filename)s-%(lineno)d-%(levelname)s-%(message)s",  # noqa: E501
                "defaults": {"app": "overload_web"},
            },
            "json": {
                "format": '{"app": "%(name)s", "asciTime": "%(asctime)s", "fileName": "%(name)s",  "lineNo":"%(lineno)d", "levelName": "%(levelname)s", "message": "%(message)s"}'  # noqa: E501
            },
        },
        "handlers": {
            "stream": {
                "class": "logging.StreamHandler",
                "formatter": "basic",
                "level": "DEBUG",
            }
        },
        "loggers": {
            "overload_web": {
                "handlers": ["stream"],
                "level": "DEBUG",
                "propagate": True,
            }
        },
    }
