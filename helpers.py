"""
Pure helper functions used by the UI layer.

Everything here is deterministic, side-effect-free, and trivially unit-testable.
"""

from __future__ import annotations


def build_google_maps_url(stops: list[tuple[float, float]]) -> str:
    """
    Build a Google Maps directions URL through every point in order.

    Args:
        stops: List of (lat, lon) tuples in visiting order.

    Returns:
        URL string in the format
        ``https://www.google.com/maps/dir/lat1,lon1/lat2,lon2/...``.
        Coordinates are formatted to 6 decimal places (~10cm precision).
    """
    base = "https://www.google.com/maps/dir/"
    parts = [f"{lat:.6f},{lon:.6f}" for lat, lon in stops]
    return base + "/".join(parts)


def get_address(point: dict) -> str:
    """
    Extract a readable address string from a locker dict.

    Handles missing fields, None values, and whitespace-only entries gracefully.
    Joins ``line1`` and ``line2`` with a comma.
    """
    addr = point.get("address") or {}
    if isinstance(addr, dict):
        line1 = (addr.get("line1") or "").strip()
        line2 = (addr.get("line2") or "").strip()
        return ", ".join(filter(None, [line1, line2]))
    return str(addr) if addr else ""


def get_description(point: dict) -> str:
    """
    Extract location description from a locker dict.

    Tries ``location_description`` first, then falls back to
    ``location_description_1``. Returns "" when neither is present.
    """
    return (
        point.get("location_description")
        or point.get("location_description_1")
        or ""
    )
