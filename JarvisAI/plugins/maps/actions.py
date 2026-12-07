import threading
import time
from pathlib import Path

import requests
from sunday.config import SundayConfig

from sunday.plugins.registry import ToolError, ToolRegistry, ToolSpec


NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
OSRM_URL = "https://router.project-osrm.org/route/v1/driving"
OVERPASS_URL = "https://overpass-api.de/api/interpreter"
_nominatim_lock = threading.Lock()
_last_nominatim_request = 0.0
_MIN_NOMINATIM_INTERVAL = 1.0
_BASE_DIR = Path(__file__).resolve().parents[2]
_CONTACT_EMAIL = SundayConfig.load(_BASE_DIR).environ.get(
    "SUNDAY_CONTACT_EMAIL", ""
).strip()

_NEARBY_TAGS = {
    "cafe": ("amenity", "cafe"),
    "restaurant": ("amenity", "restaurant"),
    "pharmacy": ("amenity", "pharmacy"),
    "hospital": ("amenity", "hospital"),
    "atm": ("amenity", "atm"),
    "fuel": ("amenity", "fuel"),
    "park": ("leisure", "park"),
}


def _user_agent() -> str:
    agent = "SundayAssistant/1.0 (https://github.com/Majenayu/ai)"
    return f"{agent}; contact: {_CONTACT_EMAIL}" if _CONTACT_EMAIL else agent


def _get_json(url: str, *, params: dict, timeout: int = 20) -> dict | list:
    try:
        response = requests.get(
            url,
            params=params,
            headers={"User-Agent": _user_agent()},
            timeout=timeout,
        )
        response.raise_for_status()
        return response.json()
    except requests.RequestException as e:
        raise ToolError(f"Map service request failed: {e}") from e
    except ValueError as e:
        raise ToolError("Map service returned invalid JSON.") from e


def _nominatim_search(query: str) -> dict:
    global _last_nominatim_request

    with _nominatim_lock:
        elapsed = time.monotonic() - _last_nominatim_request
        if _last_nominatim_request and elapsed < _MIN_NOMINATIM_INTERVAL:
            time.sleep(_MIN_NOMINATIM_INTERVAL - elapsed)
        _last_nominatim_request = time.monotonic()
        results = _get_json(
            NOMINATIM_URL,
            params={"q": query, "format": "jsonv2", "limit": 1},
        )

    if not isinstance(results, list) or not results:
        raise ToolError(f"Couldn't find a location for: {query}")
    try:
        return {
            "lat": float(results[0]["lat"]),
            "lon": float(results[0]["lon"]),
            "name": results[0].get("display_name", query),
        }
    except (KeyError, TypeError, ValueError) as e:
        raise ToolError("Map service returned an invalid location.") from e


def geocode(place: str) -> str:
    location = _nominatim_search(place)
    return (
        f"{location['name']}. Coordinates: "
        f"{location['lat']:.5f}, {location['lon']:.5f}."
    )


def directions(origin: str, destination: str) -> str:
    start = _nominatim_search(origin)
    end = _nominatim_search(destination)
    route = _get_json(
        f"{OSRM_URL}/{start['lon']},{start['lat']};{end['lon']},{end['lat']}",
        params={"overview": "false", "steps": "false"},
    )
    if not isinstance(route, dict) or route.get("code") != "Ok":
        raise ToolError("No driving route was found.")
    try:
        best_route = route["routes"][0]
        kilometers = best_route["distance"] / 1000
        minutes = round(best_route["duration"] / 60)
    except (KeyError, IndexError, TypeError, ZeroDivisionError) as e:
        raise ToolError("Map service returned an invalid route.") from e
    return f"The driving route is about {kilometers:.1f} kilometers and {minutes} minutes."


def nearby_search(place: str, category: str, radius_m: int = 1000) -> str:
    if category not in _NEARBY_TAGS:
        raise ToolError(f"Unsupported nearby-search category: {category}")
    if not 100 <= radius_m <= 5000:
        raise ToolError("Nearby-search radius must be between 100 and 5000 meters.")
    location = _nominatim_search(place)
    tag_key, tag_value = _NEARBY_TAGS[category]
    query = (
        "[out:json][timeout:20];"
        f"nwr(around:{radius_m},{location['lat']},{location['lon']})"
        f"[{tag_key}={tag_value}];out center 5;"
    )
    try:
        response = requests.post(
            OVERPASS_URL,
            data={"data": query},
            headers={"User-Agent": _user_agent()},
            timeout=25,
        )
        response.raise_for_status()
        data = response.json()
    except requests.RequestException as e:
        raise ToolError(f"Nearby search failed: {e}") from e
    except ValueError as e:
        raise ToolError("Nearby search returned invalid JSON.") from e

    elements = data.get("elements", []) if isinstance(data, dict) else []
    names = [
        item.get("tags", {}).get("name")
        for item in elements
        if item.get("tags", {}).get("name")
    ]
    if not names:
        return f"I couldn't find nearby {category}s near {location['name']}."
    return f"Nearby {category}s: " + ", ".join(names[:5]) + "."


def register_map_tools(registry: ToolRegistry) -> None:
    registry.register(ToolSpec(
        name="geocode_location",
        description="Find the coordinates and full address of a named place.",
        parameters={
            "type": "object",
            "properties": {
                "place": {"type": "string", "minLength": 1, "maxLength": 300}
            },
            "required": ["place"],
            "additionalProperties": False,
        },
        run=geocode,
    ))
    registry.register(ToolSpec(
        name="get_directions",
        description="Get approximate driving distance and duration between two places.",
        parameters={
            "type": "object",
            "properties": {
                "origin": {"type": "string", "minLength": 1, "maxLength": 300},
                "destination": {"type": "string", "minLength": 1, "maxLength": 300},
            },
            "required": ["origin", "destination"],
            "additionalProperties": False,
        },
        run=directions,
    ))
    registry.register(ToolSpec(
        name="find_nearby",
        description="Search for common named amenities or parks near a place.",
        parameters={
            "type": "object",
            "properties": {
                "place": {"type": "string", "minLength": 1, "maxLength": 300},
                "category": {"type": "string", "enum": list(_NEARBY_TAGS)},
                "radius_m": {
                    "type": "integer",
                    "minimum": 100,
                    "maximum": 5000,
                },
            },
            "required": ["place", "category"],
            "additionalProperties": False,
        },
        run=nearby_search,
    ))
