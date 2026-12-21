"""Authenticated Spring Boot REST API client for customer records."""

from __future__ import annotations

import logging
import os
from typing import Any, Optional

import httpx

logger = logging.getLogger(__name__)

SPRING_BOOT_BASE_URL = os.getenv("SPRING_BOOT_URL", "http://localhost:8080").rstrip("/")
INTERNAL_API_KEY = os.getenv("INTERNAL_API_KEY", "").strip()
HTTP_TIMEOUT_SECONDS = float(os.getenv("HTTP_TIMEOUT_SECONDS", "6.0"))


def _build_headers(advisor_role: str = "advisor", advisor_id: str = "default-advisor") -> dict[str, str]:
    headers = {
        "X-Advisor-Role": advisor_role,
        "X-Advisor-Id": advisor_id,
    }
    api_key = os.getenv("INTERNAL_API_KEY", INTERNAL_API_KEY).strip()
    if api_key:
        headers["X-Internal-Api-Key"] = api_key
    return headers


def get_customer_by_id(
    customer_id: int,
    advisor_role: str = "advisor",
    advisor_id: str = "default-advisor",
) -> Optional[dict[str, Any]]:
    """Call Spring Boot internal endpoint GET /internal/customers/{id}."""
    url = f"{SPRING_BOOT_BASE_URL}/internal/customers/{int(customer_id)}"
    last_exc: Exception | None = None

    for attempt in range(2):
        try:
            with httpx.Client(timeout=HTTP_TIMEOUT_SECONDS) as client:
                resp = client.get(url, headers=_build_headers(advisor_role, advisor_id))
            if resp.status_code == 404:
                return None
            if resp.status_code in (401, 403):
                raise PermissionError(f"Unauthorized access to customer {customer_id} (HTTP {resp.status_code}).")
            resp.raise_for_status()
            data = resp.json()
            return data if isinstance(data, dict) else None
        except PermissionError:
            raise
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            last_exc = exc
            logger.warning("Spring Boot GET %s attempt %d failed: %s", url, attempt + 1, exc)
            continue
    if last_exc:
        raise last_exc
    return None


def search_customers_by_name(
    name: str,
    advisor_role: str = "advisor",
    advisor_id: str = "default-advisor",
) -> list[dict[str, Any]]:
    """Call Spring Boot internal endpoint GET /internal/customers/search?name=..."""
    url = f"{SPRING_BOOT_BASE_URL}/internal/customers/search"
    last_exc: Exception | None = None

    for attempt in range(2):
        try:
            with httpx.Client(timeout=HTTP_TIMEOUT_SECONDS) as client:
                resp = client.get(
                    url,
                    params={"name": name},
                    headers=_build_headers(advisor_role, advisor_id),
                )
            if resp.status_code in (401, 403):
                raise PermissionError(f"Unauthorized customer search (HTTP {resp.status_code}).")
            resp.raise_for_status()
            data = resp.json()
            return data if isinstance(data, list) else []
        except PermissionError:
            raise
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            last_exc = exc
            logger.warning("Spring Boot GET %s attempt %d failed: %s", url, attempt + 1, exc)
            continue
    if last_exc:
        raise last_exc
    return []
