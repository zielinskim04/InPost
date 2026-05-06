"""
HTTP integration with the InPost points API and the public OSRM routing service.

This module is intentionally free of any UI framework imports. It exposes plain
functions that return parsed data on success and raise typed exceptions on
failure. The UI layer is responsible for translating those exceptions into
user-facing messages.

Keeping the layer pure makes it trivially unit-testable with `responses` or
`requests-mock`, and lets the cache decorator live in the UI layer where it
belongs (caching depends on Streamlit's session lifecycle).
"""

from __future__ import annotations

import requests


# ==================== CONFIGURATION ====================

INPOST_API_URL = "https://api-global-points.easypack24.net/v1/points"
OSRM_BASE_URL = "http://router.project-osrm.org/route/v1/driving/"

REQUEST_TIMEOUT = 20  # seconds
INPOST_PER_PAGE = 500
INPOST_MAX_PAGES = 20  # safety net against runaway pagination


# ==================== EXCEPTIONS ====================


class APIError(Exception):
    """Base class for service-layer errors. Message is UI-friendly."""


class APITimeout(APIError):
    """Upstream did not respond within the timeout budget."""


class APIConnectionError(APIError):
    """Network-level failure (no internet, DNS, refused connection)."""


class APIHttpError(APIError):
    """Upstream returned a 4xx or 5xx status."""


class APIInvalidResponse(APIError):
    """Upstream responded but the body was missing, malformed, or unusable."""


# ==================== INPOST ====================


def fetch_paczkomaty(city: str) -> list[dict]:
    """
    Fetch operating InPost lockers for a given city.

    Args:
        city: City name in Polish (e.g. "Warszawa").

    Returns:
        List of locker dicts as returned by the API.

    Raises:
        APITimeout, APIConnectionError, APIHttpError, APIInvalidResponse.
    """
    try:
        all_points: list[dict] = []
        page = 1

        while page <= INPOST_MAX_PAGES:
            response = requests.get(
                INPOST_API_URL,
                params={
                    "city": city,
                    "per_page": INPOST_PER_PAGE,
                    "page": page,
                    "status": "Operating",
                },
                timeout=REQUEST_TIMEOUT,
            )
            response.raise_for_status()
            data = response.json()

            items = data.get("items", []) or []
            all_points.extend(items)

            total_pages = data.get("total_pages", 1) or 1
            if page >= total_pages or not items:
                break
            page += 1

        return all_points

    except requests.exceptions.Timeout as exc:
        raise APITimeout(
            "Przekroczono czas oczekiwania na odpowiedź API InPost."
        ) from exc
    except requests.exceptions.ConnectionError as exc:
        raise APIConnectionError(
            "Brak połączenia z API InPost. Sprawdź łącze internetowe."
        ) from exc
    except requests.exceptions.HTTPError as exc:
        raise APIHttpError(f"Błąd HTTP od API InPost: {exc}") from exc
    except ValueError as exc:
        raise APIInvalidResponse(
            "Niepoprawna odpowiedź z API InPost (błąd parsowania JSON)."
        ) from exc


# ==================== OSRM ====================


def fetch_osrm_route(coordinates: list[tuple[float, float]]) -> dict:
    """
    Fetch a driving route from the public OSRM demo server.

    Args:
        coordinates: List of (lat, lon) tuples in visiting order. Min length 2.

    Returns:
        Route dict with 'geometry' (encoded polyline), 'distance' (meters),
        'duration' (seconds), and other OSRM fields.

    Raises:
        ValueError: When fewer than 2 coordinates are passed.
        APITimeout, APIConnectionError, APIHttpError, APIInvalidResponse.
    """
    if len(coordinates) < 2:
        raise ValueError("OSRM wymaga co najmniej dwóch punktów.")

    # OSRM URL format: lon,lat;lon,lat;...
    coords_str = ";".join(f"{lon},{lat}" for lat, lon in coordinates)
    url = f"{OSRM_BASE_URL}{coords_str}"

    try:
        response = requests.get(
            url,
            params={
                "overview": "full",
                "geometries": "polyline",
                "steps": "false",
            },
            timeout=REQUEST_TIMEOUT,
        )
        response.raise_for_status()
        data = response.json()

        if data.get("code") != "Ok" or not data.get("routes"):
            raise APIInvalidResponse(
                f"OSRM nie zwrócił trasy: {data.get('message', 'brak danych')}"
            )

        return data["routes"][0]

    except requests.exceptions.Timeout as exc:
        raise APITimeout("Przekroczono czas oczekiwania na OSRM.") from exc
    except requests.exceptions.ConnectionError as exc:
        raise APIConnectionError("Brak połączenia z OSRM.") from exc
    except requests.exceptions.HTTPError as exc:
        raise APIHttpError(f"Błąd HTTP od OSRM: {exc}") from exc
    except ValueError as exc:
        # Re-raise our own APIInvalidResponse (which inherits from ValueError? no, from APIError -> Exception)
        # but plain JSON ValueError needs wrapping
        if isinstance(exc, APIError):
            raise
        raise APIInvalidResponse(
            "Niepoprawna odpowiedź z OSRM (błąd parsowania JSON)."
        ) from exc
