"""Overload Web Jinja2Templates for use in all API routers."""

from __future__ import annotations

import html
import logging
from pathlib import Path
from typing import Any

from fastapi.templating import Jinja2Templates

BASE_DIR = Path(__file__).resolve().parent.parent

logger = logging.getLogger(__name__)


def safe_html(template: str, **kwargs: Any) -> str:
    """Escapes all kwargs and formats them into the template string."""
    escaped_kwargs = {key: html.escape(str(value)) for key, value in kwargs.items()}
    return template.format(**escaped_kwargs)


templates = Jinja2Templates(directory=BASE_DIR / "templates")
