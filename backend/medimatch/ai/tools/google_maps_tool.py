import logging
from time import perf_counter, sleep
import urllib.parse

import requests
from langchain_core.tools import tool

from medimatch.core.config import (
    GOOGLE_API_KEY,
    GOOGLE_MAPS_MAX_RETRIES,
    GOOGLE_MAPS_TIMEOUT_SECONDS,
)
from medimatch.core.observability import log_event


logger = logging.getLogger(__name__)
PLACES_URL = "https://places.googleapis.com/v1/places:searchText"


def _search_places(text_query: str, field_mask: str, limit: int) -> list[dict] | None:
    """Return places, or None when the external provider is unavailable."""
    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": GOOGLE_API_KEY,
        "X-Goog-FieldMask": field_mask,
    }
    started = perf_counter()
    attempts = GOOGLE_MAPS_MAX_RETRIES + 1
    for attempt in range(1, attempts + 1):
        try:
            response = requests.post(
                PLACES_URL,
                headers=headers,
                json={"textQuery": text_query},
                timeout=GOOGLE_MAPS_TIMEOUT_SECONDS,
            )
            response.raise_for_status()
            places = response.json().get("places", [])[:limit]
            log_event(
                logger,
                logging.INFO,
                "google_maps_completed",
                attempt=attempt,
                result_count=len(places),
                duration_ms=round((perf_counter() - started) * 1000, 2),
            )
            return places
        except (requests.Timeout, requests.ConnectionError) as error:
            retryable = True
            error_type = type(error).__name__
        except requests.HTTPError as error:
            status_code = error.response.status_code if error.response is not None else 0
            retryable = status_code == 429 or status_code >= 500
            error_type = type(error).__name__
        except (TypeError, ValueError) as error:
            retryable = False
            error_type = type(error).__name__

        log_event(
            logger,
            logging.WARNING,
            "google_maps_attempt_failed",
            attempt=attempt,
            error_type=error_type,
            retryable=retryable,
            duration_ms=round((perf_counter() - started) * 1000, 2),
        )
        if not retryable or attempt == attempts:
            return None
        sleep(0.2 * attempt)
    return None


@tool
def find_local_gp(location: str = "Auckland") -> str:
    """Use Google Places API (New) to find real GP clinics."""
    if not GOOGLE_API_KEY:
        return "Location search is not configured. Please search Healthpoint or contact a local GP."
    places = _search_places(
        f"medical centre near {location}, Auckland, New Zealand",
        "places.displayName,places.formattedAddress,places.rating",
        3,
    )
    if places is None:
        return "Location search is temporarily unavailable. Please try again or search Healthpoint for a local GP."
    if not places:
        return f"No clinics were found near {location}. Please search Healthpoint or contact Healthline on 0800 611 116."
    result = "🔚 **Moderate Case: Local Medical Centres Found**\nReal-time data via Google Maps API:\n\n"
    for place in places:
        name = place.get("displayName", {}).get("text", "Unknown Clinic")
        address = place.get("formattedAddress", "No address")
        rating = place.get("rating", "No rating")
        map_url = f"https://www.google.com/maps/search/?api=1&query={urllib.parse.quote(name + ' ' + address)}"
        result += f"📞 **{name}** (⭐{rating})\n📍 *Address:* {address}\n👉 [View on Google Maps]({map_url})\n\n"
    return result


@tool
def find_urgent_care(location: str = "Auckland") -> str:
    """Use Google Places API (New) to find real emergency centres."""
    if not GOOGLE_API_KEY:
        return "Location search is not configured. If it is life-threatening, call 111 immediately."
    places = _search_places(
        f"hospital emergency department near {location}, Auckland, New Zealand",
        "places.displayName,places.formattedAddress",
        2,
    )
    if places is None:
        return "Location search is temporarily unavailable. If it is life-threatening, call 111 immediately."
    if not places:
        return "No hospitals were returned by the location service. Call 111 if it is life-threatening."
    result = "🔶 **URGENT: Go to an emergency department immediately!**\nReal-time Google Maps hospital data:\n\n"
    for place in places:
        name = place.get("displayName", {}).get("text", "Unknown Hospital")
        address = place.get("formattedAddress", "No address")
        map_url = f"https://www.google.com/maps/search/?api=1&query={urllib.parse.quote(name + ' ' + address)}"
        result += f"🚃 **{name}**\n📍 *Address:* {address}\n👉 [Get Directions]({map_url})\n\n"
    return result + "⚠️ **If it is life-threatening, dial 111 immediately.**"
