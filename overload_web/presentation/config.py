"""Application config settings."""

from __future__ import annotations

from typing import Any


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
