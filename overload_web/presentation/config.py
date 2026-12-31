"""Router to check health used by the load balancer and ECS.

The endpoint only confirms that the app process is running and can answer
requests. It deliberately does not check the database or external services: if
it did, a brief database outage would make ECS treat every container as
unhealthy and restart all of them at once.
"""

from __future__ import annotations

from fastapi import APIRouter

config_router = APIRouter(tags=["config"])


@config_router.get("/health", include_in_schema=False)
def health_check() -> dict[str, str]:
    """Report that the application is running."""
    return {"status": "ok"}
